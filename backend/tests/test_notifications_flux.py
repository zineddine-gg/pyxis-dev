"""Suite tâche 7 : flux en temps réel des notifications (GET /api/notifications/flux, Server-Sent Events).

Mêmes droits que la lecture des notifications : le compte connecté, quel que soit son rôle, et seulement ses propres
notifications. Les délais du flux sont raccourcis pour que chaque test lise un flux complet en moins d'une seconde.
"""

import json

import pytest

from app.core import database
from app.modules.auth.repository import UserRepository
from app.modules.notifications import flux
from app.modules.notifications.models import Notification
from tests.conftest import auth, register

URL = "/api/notifications/flux"


@pytest.fixture(autouse=True)
def flux_court(monkeypatch):
    monkeypatch.setattr(flux, "INTERVALLE_S", 0.02)
    monkeypatch.setattr(flux, "DUREE_MAX_S", 0.3)
    monkeypatch.setattr(flux, "MAINTIEN_S", 0.1)
    yield
    flux._ouverts.clear()


def _id(email: str) -> int:
    with database.new_session() as session:
        return UserRepository(session).get_by_email(email).id


def _notifier(user_id: int, message: str = "Essai", lue: bool = False) -> None:
    from datetime import UTC, datetime

    with database.new_session() as session:
        session.add(Notification(destinataire_id=user_id, evenement="NOUVEAU_SIGNALEMENT", message=message,
                                 lu_le=datetime.now(UTC) if lue else None))
        session.commit()


def _evenements(texte: str) -> list[tuple[str, dict]]:
    """(nom, données) de chaque événement nommé du flux, dans l'ordre."""
    sortie = []
    for bloc in texte.split("\n\n"):
        lignes = dict(ligne.split(": ", 1) for ligne in bloc.splitlines() if ligne.startswith(("event: ", "data: ")))
        if "event" in lignes:
            sortie.append((lignes["event"], json.loads(lignes.get("data", "{}"))))
    return sortie


def test_flux_refuse_sans_jeton_ou_jeton_invalide(client):
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=auth("pas-un-jeton")).status_code == 401


def test_flux_ne_compte_que_les_notifications_du_compte(client):
    jeton = register(client, "flux.a@test.dz")
    register(client, "flux.b@test.dz")
    a, b = _id("flux.a@test.dz"), _id("flux.b@test.dz")
    _notifier(a)
    _notifier(a, lue=True)
    _notifier(b)
    _notifier(b)
    with database.new_session() as session:
        dernier_a = max(n.id for n in session.query(Notification).filter_by(destinataire_id=a))

    res = client.get(URL, headers=auth(jeton))
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.headers["cache-control"] == "no-cache"
    assert res.headers["x-accel-buffering"] == "no"
    assert res.text.startswith(f"retry: {flux.REOUVERTURE_MS}")
    evts = _evenements(res.text)
    # Le compteur seulement, jamais le texte des notifications.
    assert evts[0] == ("notifications", {"non_lues": 1, "dernier_id": dernier_a})
    assert "Essai" not in res.text
    assert flux.flux_ouverts(a) == 0  # place rendue à la fermeture


def test_flux_previent_quand_une_notification_arrive(client, monkeypatch):
    jeton = register(client, "flux.c@test.dz")
    c = _id("flux.c@test.dz")
    original = flux.etats_des_comptes
    appels = {"n": 0}

    # Suite 4, tâche 30 : les flux lisent par la lecture commune (`etats_des_comptes`).
    def etat(user_ids, db=None):
        appels["n"] += 1
        if appels["n"] == 3:  # une notification créée pendant que le flux est ouvert
            _notifier(c, "Arrivée")
        return original(user_ids, db)

    monkeypatch.setattr(flux, "etats_des_comptes", etat)
    evts = _evenements(client.get(URL, headers=auth(jeton)).text)
    comptes = [d["non_lues"] for nom, d in evts if nom == "notifications"]
    assert comptes == [0, 1]  # un événement à l'ouverture, un seul à l'arrivée (pas de répétition sans changement)


def test_flux_envoie_des_lignes_de_maintien(client):
    jeton = register(client, "flux.d@test.dz")
    assert ": maintien" in client.get(URL, headers=auth(jeton)).text


def test_flux_se_ferme_quand_le_compte_est_desactive(client, monkeypatch):
    jeton = register(client, "flux.e@test.dz")
    e = _id("flux.e@test.dz")
    original = flux.etats_des_comptes
    appels = {"n": 0}

    def etat(user_ids, db=None):
        appels["n"] += 1
        if appels["n"] == 2:
            with database.new_session() as session:
                UserRepository(session).get(e).actif = False
                session.commit()
        return original(user_ids, db)

    monkeypatch.setattr(flux, "etats_des_comptes", etat)
    evts = _evenements(client.get(URL, headers=auth(jeton)).text)
    assert evts[-1] == ("fin", {"raison": "compte_inactif"})
    assert flux.flux_ouverts(e) == 0
    # Une fois désactivé, le compte ne peut plus rouvrir de flux.
    assert client.get(URL, headers=auth(jeton)).status_code == 401


def test_flux_refuse_au_dela_de_la_limite_par_compte(client):
    jeton = register(client, "flux.f@test.dz")
    f = _id("flux.f@test.dz")
    flux._ouverts[f] = flux.MAX_FLUX_PAR_COMPTE
    res = client.get(URL, headers=auth(jeton))
    assert res.status_code == 409
    assert "fermez un onglet" in res.json()["detail"]
    # Un autre compte n'est pas touché par la limite du premier.
    autre = register(client, "flux.g@test.dz")
    assert client.get(URL, headers=auth(autre)).status_code == 200


def test_place_prise_puis_rendue(client):
    assert flux._prendre(42)
    assert flux.flux_ouverts(42) == 1
    flux._rendre(42)
    assert flux.flux_ouverts(42) == 0
    for _ in range(flux.MAX_FLUX_PAR_COMPTE):
        assert flux._prendre(42)
    assert not flux._prendre(42)
