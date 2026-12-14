"""Tâche 6 de la suite : la documentation des lots L1 à L6 (`docs-technique/LOTS_L1_L6.md`) reste exacte.

Chaque route, table, colonne ajoutée, événement de notification, droit et tâche périodique cité dans le document doit
exister dans le code ; les routes des modules ajoutés par un lot doivent toutes y figurer. Une route ou un événement
renommé sans mettre le document à jour fait échouer ce test.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.routing import APIRoute

from app import tasks
from app.core import database
from app.core.access.permissions import Perm
from app.modules.notifications.service import Evenement

DOC = Path(__file__).resolve().parents[2] / "docs-technique" / "LOTS_L1_L6.md"
LIGNE_ROUTE = re.compile(r"^\| (GET|POST|PUT|PATCH|DELETE) \| (/\S+) \|", re.M)
ENTRE_ACCENTS = re.compile(r"`([^`]+)`")

# Routeurs ajoutés en entier par un lot : chacune de leurs routes doit être documentée.
MODULES_DES_LOTS = (
    "app.modules.delegations.",
    "app.modules.postes_commandement.",
    "app.modules.demandes_pcf.",
    "app.modules.requisitions.",
    "app.modules.exercices.",
    "app.modules.veille.",
    "app.modules.hebergement.",
    "app.modules.releve.",
    "app.modules.plans.alertes_autorite_router",
    "app.modules.suivi_gps.",
)


def _texte() -> str:
    return DOC.read_text(encoding="utf-8")


def _routes_app(app) -> dict[tuple[str, str], str]:
    routes: dict[tuple[str, str], str] = {}

    def parcourir(liste, prefixe: str) -> None:
        for r in liste:
            if isinstance(r, APIRoute):
                chemin = r.path if r.path.startswith(prefixe) else prefixe + r.path
                for methode in r.methods - {"HEAD", "OPTIONS"}:
                    routes[(methode, chemin)] = r.endpoint.__module__
            elif hasattr(r, "original_router"):
                parcourir(r.original_router.routes, prefixe + (r.original_router.prefix or ""))
            elif hasattr(r, "routes"):
                parcourir(r.routes, prefixe)

    parcourir(app.routes, "")
    return routes


def _bloc(texte: str, titre: str) -> list[str]:
    """Noms entre accents graves des listes qui commencent par `titre` : la liste va de cette ligne à la première ligne
    qui finit par un point (fin de la phrase), pour ne pas prendre les lignes qui la suivent (index, journal…)."""
    noms: list[str] = []
    lignes = texte.splitlines()
    for i, ligne in enumerate(lignes):
        if not ligne.startswith(titre):
            continue
        for suite in lignes[i:]:
            if suite.startswith("**") and suite is not ligne:
                break
            noms += ENTRE_ACCENTS.findall(suite)
            if suite.rstrip().endswith("."):
                break
    return noms


def test_routes_documentees_existent(client):
    routes = _routes_app(client.app)
    citees = LIGNE_ROUTE.findall(_texte())
    assert len(citees) > 80
    absentes = [f"{m} {p}" for m, p in citees if (m, p) not in routes]
    assert absentes == []
    # Route retirée par L1 (module supplémentaire, OC-13 C6).
    assert ("POST", "/api/plans/{plan_id}/modules") not in routes


def test_routes_des_modules_ajoutes_toutes_documentees(client):
    citees = set(LIGNE_ROUTE.findall(_texte()))
    oubliees = [
        f"{m} {p}" for (m, p), module in _routes_app(client.app).items()
        if module.startswith(MODULES_DES_LOTS) and (m, p) not in citees
    ]
    assert oubliees == []


def test_evenements_documentes_existent():
    noms = _bloc(_texte(), "**Événements de notification**")
    assert len(noms) >= 36
    assert [n for n in noms if n not in Evenement.__members__] == []


def test_evenements_du_journal_documentes_existent():
    """Les actions du journal citées (L5) sont écrites telles quelles dans le code (`journaliser(..., "ACTION", ...)`)."""
    noms = _bloc(_texte(), "Événements du journal")
    assert noms
    code = "\n".join(p.read_text(encoding="utf-8") for p in (Path(__file__).resolve().parents[1] / "app").rglob("*.py"))
    assert [n for n in noms if f'"{n}"' not in code] == []


def test_tables_et_colonnes_documentees_existent(client):
    texte = _texte()
    tables = _bloc(texte, "**Tables**")
    assert tables and [t for t in tables if t not in database.Base.metadata.tables] == []
    colonnes = _bloc(texte, "**Colonnes ajoutées**")
    assert len(colonnes) > 40
    manquantes = []
    for nom in colonnes:
        table, _, colonne = nom.partition(".")
        if colonne not in database._ADDED_COLUMNS.get(table, {}):
            manquantes.append(nom)
    assert manquantes == []


def test_droits_et_taches_documentes_existent():
    texte = _texte()
    valeurs = {p.value for p in Perm}
    droits = [d for d in ENTRE_ACCENTS.findall(texte) if re.fullmatch(r"[a-z_]+:[a-z_]+", d)]
    assert droits and [d for d in droits if d not in valeurs] == []
    for tache in _bloc(texte, "**Tâche périodique**"):
        assert callable(getattr(tasks, tache, None)), tache
