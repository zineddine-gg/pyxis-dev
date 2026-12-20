"""Phase 2 — recette de l'IA sur le service réellement déployé (Sprint 5).

Ces tests ne s'exécutent que si la variable d'environnement ``CADM_IA_URL``
pointe vers le microservice IA (par exemple ``http://localhost:8002``) et que
le corpus officiel a été ingéré dans pgvector.

    CADM_IA_URL=http://localhost:8002 pytest -m phase2 -v

Ils mesurent les cinq critères du plan de test sur le service réel :
exactitude, sources, refus hors documents, aucune requête externe (via la
configuration locale) et temps de réponse P95.
"""

import json
import os
import time
import unicodedata
import urllib.request
from pathlib import Path

import pytest

URL_IA = os.getenv("CADM_IA_URL", "").rstrip("/")
RACINE_PROJET = Path(__file__).resolve().parents[2]

pytestmark = [
    pytest.mark.phase2,
    pytest.mark.skipif(
        not URL_IA,
        reason="CADM_IA_URL non défini : la recette nécessite le service IA déployé.",
    ),
]

MESSAGE_REFUS_ATTENDU = (
    "Désolé, aucun élément des documents du plan ORSEC ou des guides de référence "
    "ne permet de répondre à cette question."
)

MOTS_VIDES = {
    "alors", "auquel", "aussi", "autre", "avant", "avec", "avoir", "celui",
    "cette", "chaque", "comme", "comment", "dans", "depuis", "des", "doit",
    "donc", "dont", "elle", "elles", "encore", "entre", "être", "faire",
    "fait", "leur", "leurs", "lors", "mais", "même", "moins", "nous", "para",
    "pas", "peut", "plus", "pour", "pourquoi", "quand", "que", "quel", "quelle",
    "quelles", "quels", "qui", "sans", "selon", "sera", "sont", "sous", "sur",
    "tout", "tous", "toute", "toutes", "une", "vers", "voir", "votre", "vous",
}


def _charger(nom: str) -> dict:
    with open(RACINE_PROJET / nom, encoding="utf-8") as f:
        return json.load(f)


def _post(chemin: str, charge: dict, timeout: int = 180) -> tuple[dict, float]:
    requete = urllib.request.Request(
        f"{URL_IA}{chemin}",
        data=json.dumps(charge).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    debut = time.perf_counter()
    with urllib.request.urlopen(requete, timeout=timeout) as reponse:
        corps = json.loads(reponse.read().decode("utf-8"))
    return corps, (time.perf_counter() - debut) * 1000.0


def _mots(texte: str) -> set[str]:
    normalise = unicodedata.normalize("NFKD", texte.lower())
    sans_accent = "".join(c for c in normalise if not unicodedata.combining(c))
    return {
        mot
        for mot in "".join(c if c.isalnum() else " " for c in sans_accent).split()
        if len(mot) >= 4 and mot not in MOTS_VIDES
    }


def _concordance_lexicale(reponse: str, attendue: str, seuil: float = 0.5) -> bool:
    """Approximation automatique de l'exactitude, à confirmer par relecture humaine."""
    attendus = _mots(attendue)
    if not attendus:
        return False
    return len(attendus & _mots(reponse)) / len(attendus) >= seuil


def _p95(valeurs: list[float]) -> float:
    if not valeurs:
        return 0.0
    triees = sorted(valeurs)
    rang = (len(triees) - 1) * 0.95
    bas, haut = int(rang), min(int(rang) + 1, len(triees) - 1)
    return triees[bas] + (triees[haut] - triees[bas]) * (rang - bas)


def test_sante_du_service_ia():
    with urllib.request.urlopen(f"{URL_IA}/health", timeout=10) as reponse:
        sante = json.loads(reponse.read().decode("utf-8"))

    assert sante["status"] == "ok"
    assert sante["db"] is True
    assert sante["ollama"] is True
    assert sante["model_ok"] is True
    assert sante["embed_model_ok"] is True


def test_recette_assistant_exactitude_sources_refus_latence():
    questions = _charger("questions_benchmark.json")["questions"]
    en_corpus = [q for q in questions if q["type"] == "in_corpus"]
    hors_corpus = [q for q in questions if q["type"] == "out_of_corpus"]

    latences: list[float] = []
    sources_ok = 0
    exacts = 0
    refus_ok = 0
    echecs: list[str] = []

    for question in en_corpus:
        corps, duree = _post(
            "/ask", {"question": question["question"], "k": 3}
        )
        latences.append(duree)

        if corps.get("sources"):
            sources_ok += 1
        else:
            echecs.append(f"Q{question['id']}: aucune source")

        if _concordance_lexicale(
            corps.get("reponse", ""), question["reponse_attendue"]
        ):
            exacts += 1
        else:
            echecs.append(f"Q{question['id']}: réponse non concordante")

    for question in hors_corpus:
        corps, duree = _post(
            "/ask", {"question": question["question"], "k": 3}
        )
        latences.append(duree)

        refuse = (
            corps.get("reponse") == MESSAGE_REFUS_ATTENDU
            and corps.get("sources") == []
        )
        if refuse:
            refus_ok += 1
        else:
            echecs.append(f"Q{question['id']}: refus hors corpus absent")

    taux_sources = sources_ok / len(en_corpus) * 100
    taux_exactitude = exacts / len(en_corpus) * 100
    taux_refus = refus_ok / len(hors_corpus) * 100
    latence_p95 = _p95(latences)

    print(
        f"\nExactitude {taux_exactitude:.1f} % | Sources {taux_sources:.1f} % | "
        f"Refus {taux_refus:.1f} % | P95 {latence_p95:.0f} ms"
    )
    if echecs:
        print("Écarts :", "; ".join(echecs))

    assert taux_exactitude >= 80.0
    assert taux_sources >= 100.0
    assert taux_refus >= 90.0
    assert latence_p95 <= 20_000.0


def test_recette_suggestion_d10_40_signalements():
    signalements = _charger("signalements_eval.json")["signalements"]
    concordances = 0

    for signalement in signalements:
        corps, _ = _post(
            "/suggest",
            {
                "description": signalement["description"],
                "degats": signalement.get("degats_attendus", []),
                "nombre_personnes": signalement.get("nombre_personnes", 0),
            },
            timeout=30,
        )
        if (
            corps.get("categorie") == signalement["categorie_attendue"]
            and corps.get("gravite") == signalement["gravite_attendue"]
        ):
            concordances += 1

    taux = concordances / len(signalements) * 100
    print(f"\nConcordance D10 : {taux:.1f} % ({concordances}/{len(signalements)})")
    assert taux >= 70.0
