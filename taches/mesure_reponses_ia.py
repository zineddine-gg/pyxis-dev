"""Mesure de la longueur et du temps des réponses de « CADM IA » (suite 7, tâche 52).

Pose les mêmes questions au service IA (route `POST /ask` d'ai-service), une à une, et écrit pour chacune : le nombre
de mots de la réponse, le nombre de lignes de liste, le temps d'attente, et si la question demande une liste (même
règle simple que le correctif `patch_ai_service_reponses_courtes.md`). On le lance une fois AVANT le correctif, une
fois APRÈS, puis `--comparer` met les deux côte à côte.

Seule la bibliothèque standard de Python est utilisée : le script tourne avec n'importe quel Python 3.10+ du PC.
Il ne touche à aucun fichier d'ai-service.

Exemple (PC, service IA lancé sur le port 8004, celui de docker-compose.yml) :

    python taches/mesure_reponses_ia.py --url http://localhost:8004 --role responsable_module --sortie avant.json
    (appliquer le correctif, redémarrer ai-service)
    python taches/mesure_reponses_ia.py --url http://localhost:8004 --role responsable_module --sortie apres.json
    python taches/mesure_reponses_ia.py --comparer avant.json apres.json

`--questions fichier.txt` remplace les 10 questions par défaut (une question par ligne). Les questions par défaut
sont des questions générales sur le plan ORSEC : elles ne supposent aucune donnée des autorités.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from statistics import median

# Choix de l'application : 10 questions, 7 sans liste et 3 qui en demandent une, pour mesurer les deux budgets.
QUESTIONS_PAR_DEFAUT = [
    "Quel est le rôle du poste de commandement opérationnel ?",
    "Qui déclenche le plan ORSEC communal ?",
    "Que doit faire le PCO quand un signalement est confirmé ?",
    "Quelle est la différence entre la phase d'urgence et la phase de relèvement ?",
    "Qui valide une demande de renfort vers un autre module ?",
    "À quoi sert le visa du wali sur le plan communal ?",
    "Comment se termine une intervention ?",
    "Quelles sont les étapes d'une évacuation ?",
    "Liste les missions du module de secours et sauvetage.",
    "Quels sont les modules alertés pour une inondation ?",
]

# Mêmes mots que la fonction `demande_une_liste` du correctif (garder les deux pareils).
MOTS_LISTE = (
    "liste",
    "énumère",
    "enumere",
    "étapes",
    "etapes",
    "quels sont",
    "quelles sont",
    "lesquels",
    "lesquelles",
    "قائمة",
    "ما هي",
    "ماهي",
    "خطوات",
    "مراحل",
    "اذكر",
)

LIGNE_DE_LISTE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


def demande_une_liste(question: str) -> bool:
    q = " ".join(question.lower().split())
    return any(mot in q for mot in MOTS_LISTE)


def budget(question: str) -> int:
    """Nombre de jetons que le correctif laisse au modèle pour cette question."""
    return 320 if demande_une_liste(question) else 160


def compter_mots(texte: str) -> int:
    return len(re.findall(r"\w+", texte, flags=re.UNICODE))


def compter_lignes_de_liste(texte: str) -> int:
    return sum(1 for ligne in texte.splitlines() if LIGNE_DE_LISTE.match(ligne))


def envoyer_http(url: str, role: str, delai: float) -> Callable[[str], str]:
    def envoyer(question: str) -> str:
        corps = json.dumps({"question": question, "k": 4, "owner_role": role}).encode("utf-8")
        demande = urllib.request.Request(
            url.rstrip("/") + "/ask", data=corps, headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(demande, timeout=delai) as resp:
            donnees = json.loads(resp.read().decode("utf-8"))
        return str(donnees.get("reponse", ""))

    return envoyer


def mesurer(questions: list[str], envoyer: Callable[[str], str], horloge=time.perf_counter) -> list[dict]:
    lignes: list[dict] = []
    for question in questions:
        debut = horloge()
        try:
            reponse, erreur = envoyer(question), None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            reponse, erreur = "", str(exc)
        duree = horloge() - debut
        lignes.append(
            {
                "question": question,
                "demande_une_liste": demande_une_liste(question),
                "budget": budget(question),
                "mots": compter_mots(reponse),
                "lignes_de_liste": compter_lignes_de_liste(reponse),
                "secondes": round(duree, 2),
                "erreur": erreur,
                "reponse": reponse,
            }
        )
    return lignes


def resume(lignes: list[dict]) -> dict:
    bonnes = [ligne for ligne in lignes if not ligne["erreur"]]
    if not bonnes:
        return {"questions": len(lignes), "erreurs": len(lignes)}
    return {
        "questions": len(lignes),
        "erreurs": len(lignes) - len(bonnes),
        "mots_mediane": median(ligne["mots"] for ligne in bonnes),
        "mots_max": max(ligne["mots"] for ligne in bonnes),
        "secondes_mediane": round(median(ligne["secondes"] for ligne in bonnes), 2),
        "secondes_max": max(ligne["secondes"] for ligne in bonnes),
    }


def comparer(avant: list[dict], apres: list[dict]) -> str:
    par_question = {ligne["question"]: ligne for ligne in apres}
    sortie = ["| Question | Mots avant | Mots après | Secondes avant | Secondes après |", "|---|---|---|---|---|"]
    for ligne in avant:
        autre = par_question.get(ligne["question"])
        if autre is None:
            continue
        sortie.append(
            f"| {ligne['question']} | {ligne['mots']} | {autre['mots']} | {ligne['secondes']} | {autre['secondes']} |"
        )
    ra, rb = resume(avant), resume(apres)
    sortie.append("")
    for cle in ("mots_mediane", "mots_max", "secondes_mediane", "secondes_max", "erreurs"):
        sortie.append(f"- {cle} : {ra.get(cle, '-')} → {rb.get(cle, '-')}")
    return "\n".join(sortie)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--url", default="http://localhost:8004", help="adresse du service IA (ai-service)")
    p.add_argument("--role", default="responsable_module", help="rôle dont les documents sont lus")
    p.add_argument("--questions", type=Path, help="fichier texte, une question par ligne")
    p.add_argument("--sortie", type=Path, help="fichier JSON des résultats")
    p.add_argument("--delai", type=float, default=180.0, help="attente maximale par question, en secondes")
    p.add_argument("--comparer", nargs=2, type=Path, metavar=("AVANT", "APRES"))
    args = p.parse_args(argv)

    if args.comparer:
        avant, apres = (json.loads(f.read_text(encoding="utf-8"))["lignes"] for f in args.comparer)
        print(comparer(avant, apres))
        return 0

    questions = QUESTIONS_PAR_DEFAUT
    if args.questions:
        questions = [q.strip() for q in args.questions.read_text(encoding="utf-8").splitlines() if q.strip()]
    lignes = mesurer(questions, envoyer_http(args.url, args.role, args.delai))
    for ligne in lignes:
        etat = ligne["erreur"] or f"{ligne['mots']} mots, {ligne['secondes']} s"
        print(f"- {ligne['question']} → {etat}")
    print(json.dumps(resume(lignes), ensure_ascii=False))
    if args.sortie:
        args.sortie.write_text(
            json.dumps({"lignes": lignes, "resume": resume(lignes)}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
