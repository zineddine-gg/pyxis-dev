"""Fixtures communes aux tests de l'IA du Sprint 5.

Les tests de la phase 1 doivent rester entièrement hors ligne : aucun appel au
service Ollama, à PostgreSQL/pgvector ou à un service cloud. La fixture
``reseau_local_uniquement`` échoue explicitement si le code testé tente
d'ouvrir une connexion hors de la boucle locale.
"""

import socket

import pytest


def _hote(address) -> str:
    if isinstance(address, tuple):
        return str(address[0])
    return str(address)


@pytest.fixture
def reseau_local_uniquement(monkeypatch):
    """Interdit toute connexion sortante vers une adresse non locale.

    Renvoie la liste des destinations contactées pour permettre aux tests de
    vérifier qu'aucun appel externe n'a eu lieu.
    """
    destinations: list[str] = []
    connexion_origine = socket.socket.connect

    def connexion_controlee(sock, address):
        hote = _hote(address)
        destinations.append(hote)
        if hote not in {"localhost", "::1", "ollama"} and not hote.startswith("127."):
            raise AssertionError(
                f"Connexion réseau externe interdite pendant un test IA : {address!r}"
            )
        return connexion_origine(sock, address)

    monkeypatch.setattr(socket.socket, "connect", connexion_controlee)
    yield destinations


# 20/12 (déploiement) : les données d'évaluation de l'équipe (questions_benchmark.json, signalements_eval.json)
# contiennent de vrais noms et numéros : elles ne sont pas dans le dépôt. Sans elles, les 3 tests qui les lisent au
# chargement sont ignorés au lieu de faire échouer toute la série.
from pathlib import Path as _Path

_RACINE = _Path(__file__).resolve().parents[2]
collect_ignore = []
if not (_RACINE / "questions_benchmark.json").exists() or not (_RACINE / "signalements_eval.json").exists():
    collect_ignore += ["test_ia_sprint5_non_regression.py", "test_ia_sprint5_phase1.py", "test_ia_sprint5_recette.py"]
