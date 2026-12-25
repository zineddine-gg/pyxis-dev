"""Suite 4, tâche 30 (TESTS_DE_CHARGE.md, § 7, point 3) : une seule lecture de la base par tour pour tous les flux
temps réel ouverts du processus, au lieu d'une lecture par flux. Les événements envoyés ne changent pas."""

import asyncio
import threading

import pytest

from app.core import database
from app.modules.auth.repository import UserRepository
from app.modules.notifications import flux
from tests.conftest import register


@pytest.fixture(autouse=True)
def flux_court(monkeypatch):
    monkeypatch.setattr(flux, "INTERVALLE_S", 0.05)
    monkeypatch.setattr(flux, "DUREE_MAX_S", 1.0)
    monkeypatch.setattr(flux, "MAINTIEN_S", 10.0)
    # La base des tests est une seule connexion SQLite en mémoire : les flux ouverts ensemble y lisent l'un après
    # l'autre (sur PostgreSQL, chaque lecture a sa connexion).
    verrou = threading.Lock()
    original = flux.territoires_du_suivi

    def territoires(user_id):
        with verrou:
            return original(user_id)

    monkeypatch.setattr(flux, "territoires_du_suivi", territoires)
    monkeypatch.setattr(flux, "_verrou_essai", verrou, raising=False)
    yield
    flux._ouverts.clear()


def _serialise(fonction):
    def appel(*args):
        with flux._verrou_essai:
            return fonction(*args)

    return appel


class _Requete:
    async def is_disconnected(self) -> bool:
        return False


def _id(email: str) -> int:
    with database.new_session() as session:
        return UserRepository(session).get_by_email(email).id


async def _ouvrir_ensemble(ids: list[int]) -> tuple[list[list[str]], flux.LecteurCommun]:
    async def lire(uid: int) -> list[str]:
        return [morceau async for morceau in flux.evenements(_Requete(), uid)]

    resultats = await asyncio.gather(*(lire(u) for u in ids))
    return resultats, flux.lecteur()


def _comptes(client, prefixe: str, n: int) -> list[int]:
    for i in range(n):
        register(client, f"{prefixe}{i}@test.dz")
    return [_id(f"{prefixe}{i}@test.dz") for i in range(n)]


def test_trois_flux_une_seule_lecture_par_tour(client, monkeypatch):
    ids = _comptes(client, "commun.a", 3)
    appels: list[list[int]] = []
    original = flux.lire_tour

    def compte(user_ids, suivis):
        appels.append(sorted(user_ids))
        return original(user_ids, suivis)

    monkeypatch.setattr(flux, "lire_tour", _serialise(compte))
    resultats, lecteur = asyncio.run(_ouvrir_ensemble(ids))

    # Chaque flux a reçu son état à l'ouverture, comme avant.
    for texte in resultats:
        assert any(m.startswith("event: notifications") for m in texte)
    ouvertures = [a for a in appels if len(a) == 1]
    tours = [a for a in appels if len(a) > 1]
    assert sorted(a[0] for a in ouvertures) == sorted(ids)  # une lecture par flux à l'ouverture seulement
    assert any(a == sorted(ids) for a in tours)  # puis une lecture commune pour les trois comptes
    # Une lecture par tour : au plus une par intervalle pendant la vie des flux (et non trois).
    assert len(tours) <= flux.DUREE_MAX_S / flux.INTERVALLE_S + 3
    assert lecteur.lectures == len(tours)
    # Fin des flux : plus d'abonné, plus de place prise.
    assert lecteur.comptes == {} and lecteur.suivis == {}
    assert all(flux.flux_ouverts(u) == 0 for u in ids)


def test_une_lecture_commune_ratee_ne_coupe_pas_les_flux(client, monkeypatch):
    # Une seconde ne suffit pas toujours à une machine chargée pour un tour raté puis un tour réussi (CI du 24/12).
    monkeypatch.setattr(flux, "DUREE_MAX_S", 4.0)
    ids = _comptes(client, "commun.b", 2)
    original = flux.lire_tour
    appels = {"n": 0}

    def parfois(user_ids, suivis):
        appels["n"] += 1
        if len(user_ids) > 1 and appels["n"] <= 3:
            raise RuntimeError("base indisponible")
        return original(user_ids, suivis)

    monkeypatch.setattr(flux, "lire_tour", _serialise(parfois))
    resultats, lecteur = asyncio.run(_ouvrir_ensemble(ids))
    for texte in resultats:
        assert any(m.startswith("event: notifications") for m in texte)
        assert not any("compte_inactif" in m for m in texte)
    assert lecteur.lectures >= 1  # les tours suivants ont repris


def test_etats_des_comptes_lit_plusieurs_comptes_en_une_fois(client):
    ids = _comptes(client, "commun.c", 2)
    with database.new_session() as session:
        UserRepository(session).get(ids[1]).actif = False
        session.commit()
    etats = flux.etats_des_comptes(ids + [999_999])
    assert etats[ids[0]] == flux.etat_du_compte(ids[0])
    assert etats[ids[0]] is not None and etats[ids[1]] is None and etats[999_999] is None
