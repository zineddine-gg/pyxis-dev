"""Suite 3, tâche 19 : audit de conformité (docs-projet/AUDIT_CONFORMITE.md).

1. l'audit existe et couvre les articles utiles des trois textes, avec un état pour chaque ligne ;
2. chaque citation « … » de la colonne « Article » se trouve mot pour mot dans le texte de references/textes/ ;
3. le décret 25-63 ne contient pas le mot ORSEC, et l'audit le dit ;
4. les commentaires et textes corrigés ne présentent plus un choix de l'application comme une règle du texte.
"""

from __future__ import annotations

import re
import statistics
import unicodedata
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
AUDIT = RACINE / "docs-projet" / "AUDIT_CONFORMITE.md"
TEXTES = RACINE / "references" / "textes"
ETATS = ("conforme", "choix de l'application", "manque", "hors périmètre")


def _colonnes(texte: str) -> str:
    """Remet dans l'ordre de lecture un texte extrait en mode « layout » (deux colonnes côte à côte par page)."""
    pages = []
    for page in texte.split("\f"):
        lignes = page.split("\n")
        debuts = []
        for ligne in lignes:
            for m in re.finditer(r"\S(\s{3,})(?=\S)", ligne):
                if m.end() > 40:
                    debuts.append(m.end())
                    break
        if not debuts:
            pages.append(page)
            continue
        borne = int(statistics.median(debuts))
        gauche, droite = [], []
        for ligne in lignes:
            coupe = borne
            if len(ligne) > borne and ligne[borne - 1] != " ":
                m = re.search(r"\s{2,}\S", ligne[borne - 15:borne + 15])
                coupe = borne - 15 + m.end() - 1 if m else borne
            gauche.append(ligne[:coupe])
            droite.append(ligne[coupe:])
        pages.append("\n".join(gauche) + "\n" + "\n".join(droite))
    return "\n".join(pages)


def _norm(texte: str) -> str:
    texte = unicodedata.normalize("NFKC", texte).replace("’", "'").replace(" ", " ")
    texte = re.sub(r"-\n\s*", "", texte)
    texte = re.sub(r"[—–•]", " ", texte)
    texte = re.sub(r"\s+", " ", texte)
    texte = re.sub(r" ?([;:,.]) ?", r"\1 ", texte)
    texte = texte.replace("( ", "(").replace(" )", ")")
    return re.sub(r"\s+", " ", texte).strip().lower()


@pytest.fixture(scope="module")
def audit() -> str:
    assert AUDIT.exists(), "docs-projet/AUDIT_CONFORMITE.md manque"
    return AUDIT.read_text(encoding="utf-8")


def _section(audit: str, titre: str) -> str:
    debut = audit.index(titre)
    suite = audit.find("\n## ", debut + 1)
    return audit[debut:suite if suite != -1 else None]


def test_audit_couvre_les_articles_utiles(audit):
    attendus = {
        "## 1. Décret exécutif n° 19-59": [
            "Art. 8", "Art. 9", "Art. 10", "Art. 15", "Art. 16", "Art. 17", "Art. 18", "Art. 21", "Art. 27",
            "Art. 28", "Art. 29 et 36", "Art. 30 et 37", "Art. 31 et 38", "Art. 32 et 39", "Art. 33 et 40",
            "Art. 34 et 35", "Art. 42", "Art. 43", "Art. 46 al. 1 et 2", "Art. 46 al. 3", "Art. 47", "Art. 48",
        ],
        "## 2. Loi n° 24-04": ["Art. 2", "Art. 10", "Art. 21", "Art. 67", "Art. 69", "Art. 73 à 76", "Art. 80",
                                "Art. 83", "Art. 89"],
        "## 3. Loi n° 25-11": ["Art. 7", "Art. 9 e", "Art. 11", "Art. 12 à 14", "Art. 18", "Art. 32", "Art. 34",
                               "Art. 35", "Art. 38", "Art. 43", "Art. 44, 45"],
    }
    for titre, articles in attendus.items():
        section = _section(audit, titre)
        lignes = [ligne for ligne in section.split("\n") if ligne.startswith("| Art. ")]
        for article in articles:
            assert any(ligne.startswith(f"| {article} ") for ligne in lignes), f"{titre} : ligne {article} absente"
        for ligne in lignes:
            cellules = [c.strip() for c in ligne.strip("|").split("|")]
            assert len(cellules) == 4, ligne[:80]
            assert any(etat in cellules[3] for etat in ETATS) or cellules[3] == "—", ligne[:80]
    assert "## Points à faire valider" in audit


def test_citations_de_l_audit_sont_dans_les_textes(audit):
    noms = ("decret_19-59", "loi_24-04", "loi_18-07", "loi_25-11")
    textes = _norm(" ".join(_colonnes((TEXTES / f"{n}.txt").read_text(encoding="utf-8")) for n in noms))
    absentes = []
    for ligne in audit.split("\n"):
        if not ligne.startswith("| Art. "):
            continue
        article = ligne.split("|")[1]
        for citation in re.findall(r"«\s*([^»]+?)\s*»", article):
            for morceau in re.split(r"…|—", citation):
                morceau = morceau.strip(" ;:,")
                if len(morceau) > 3 and _norm(morceau) not in textes:
                    absentes.append(morceau)
    assert not absentes, absentes
    # Le contrôle refuse bien une phrase qui n'est pas dans les textes.
    assert _norm("le plan entre en vigueur au visa du wali") not in textes


def test_decret_25_63_ne_traite_pas_des_plans_orsec(audit):
    decret = (TEXTES / "decret_25-63.txt").read_text(encoding="utf-8")
    assert "ORSEC" not in decret.upper()
    assert "plans internes" in _norm(_colonnes(decret))
    assert "Le décret exécutif n° 25-63 ne traite pas des plans ORSEC" in audit


@pytest.mark.parametrize("chemin, interdit", [
    ("backend/app/modules/moyens/controle.py", "art. 46 al. 3 : contrôle des moyens"),
    ("backend/app/modules/plans/models.py", "art. 46 al. 3 (contrôle des moyens)"),
    ("frontend/src/presentation/pro/pages/ConsultationPlanPage.tsx", "art. 46 al. 3) demande le contrôle"),
    ("backend/app/modules/redaction/service.py", "le plan entre en vigueur (ou"),
    ("backend/app/modules/plans/rappels.py", "qui reprend les comptes rendus des modules"),
    ("backend/app/modules/plans/alerte_autorite.py", "information de la population sur les risques et les consignes"),
    ("backend/app/modules/plans/service.py", "passe en alerte quand la même catastrophe touche plusieurs"),
    ("frontend/src/application/i18n/postes.ts", "(traçabilité, loi 25-11)"),
])
def test_choix_de_l_application_plus_presente_comme_la_loi(chemin, interdit):
    assert interdit not in (RACINE / chemin).read_text(encoding="utf-8")


def test_entree_en_vigueur_au_visa_marquee_comme_choix():
    texte = re.sub(r"\s+", " ", (RACINE / "backend/app/modules/redaction/models.py").read_text(encoding="utf-8"))
    for m in re.finditer(r"entre alors en vigueur", texte):
        assert "choix de l'application" in texte[m.start():m.start() + 200]
    assert "« Le plan ORSEC communal est visé par le wali »" in texte


def test_aucun_nom_de_personne_cite_comme_choix_de_l_application():
    fichiers = [
        "backend/app/modules/plans/models.py", "backend/app/modules/plans/points_superieurs.py",
        "backend/app/modules/plans/schemas.py", "backend/app/modules/plans/points_situation.py",
        "backend/app/modules/hebergement/models.py", "backend/app/core/messages_ar.py",
        "frontend/src/domain/suiviPlan.ts", "frontend/src/application/i18n/pointsSuperieurs.ts",
    ]
    for chemin in fichiers:
        texte = re.sub(r"\s+", " ", (RACINE / chemin).read_text(encoding="utf-8"))
        assert not re.search(r"nom de personne \(loi 25-11\)", texte), chemin
        assert not re.search(r"noms? de personnes?[^.()]{0,40}\(loi 25-11\)", texte), chemin
