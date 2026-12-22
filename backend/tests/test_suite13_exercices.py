"""Suite 13, tâche 102 (décret 19-59, art. 47 et 48) : tout exercice fini laisse un rapport, même sans plan ; les
territoires sans exercice dans l'année sont prévenus en janvier et en octobre ; le wali voit les communes sans exercice."""

import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.exercices.models import MOTIFS_INTERRUPTION, ExerciceProgramme
from app.modules.exercices.programme import AvisSansExercice, prevenir_sans_exercice
from app.modules.exercices.rapport import RapportExercice, rapport_exercice_pdf
from app.modules.exercices.service import ExerciceService
from app.modules.territoires.models import Territoire
from tests.conftest import auth
from tests.test_relecture_lots_0_1 import (
    APC, EX, SG, _circuit_jusqu_au_plan, _exercice_lance, _lever, _notifs, _signalement_exercice)

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _rapport(client, token, ex_id):
    return client.get(f"{EX}/{ex_id}/rapport", headers=auth(token))


# ---------------------------------------------------------------------- 1. rapport de chaque exercice


def test_exercice_termine_sans_plan_laisse_un_rapport(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    _signalement_exercice(client, demo, ex_id)
    assert _rapport(client, demo(SG), ex_id).status_code == 409  # pas avant la fin
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG))).status_code == 200
    r = _rapport(client, demo(SG), ex_id).json()
    c = r["contenu"]
    assert r["reference"].startswith("REX-") and r["fin"] == "terminee" and c["plans"] == []
    assert c["note"]["note"] == r["note"] and 0 <= r["note"] <= 20 and "Aucun plan" in c["note"]["commentaire_fr"]
    titres = [e["titre_fr"] for e in c["deroulement"]]
    assert "Exercice lancé par le pilote" in titres and "Exercice terminé par le pilote" in titres
    assert all(re.search(r"[؀-ۿ]", e["titre_ar"]) for e in c["deroulement"])
    # Relecture du 22/12 : le rapport figé disait « - » à la place de qui a terminé l'exercice.
    assert c["termine_par"] == client.get("/api/auth/me", headers=auth(demo(SG))).json()["nom_complet"]
    assert (r["destinataire_role"], r["destinataire_territoire"]) == ("wali", "Béjaïa")
    assert c["signalements"] == 1 and c["raison_fr"] and c["raison_ar"]
    # Art. 48 : adressé au wali, qui l'ouvre ; un autre territoire et un citoyen, non.
    recu = [n for n in _notifs(client, demo("wali"), "EXERCICE_TERMINE") if n["objet_type"] == "rapport_exercice"]
    assert len(recu) == 1 and recu[0]["objet_id"] == ex_id and r["a_transmettre"] is False
    assert r["destinataire"] == "Wali — Béjaïa" and _rapport(client, demo("wali"), ex_id).status_code == 200
    for compte in ("apc.bejaia", "sg.bejaia", "citoyen.bejaia", "pcf.m7.elkseur"):
        assert _rapport(client, demo(compte), ex_id).status_code == 404, compte
    assert [x["exercice_id"] for x in client.get(f"{EX}/rapports", headers=auth(demo("wali"))).json()] == [ex_id]
    pdf = client.get(f"{EX}/{ex_id}/rapport/pdf", headers=auth(demo("wali")))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


@pytest.mark.parametrize(("corps", "raison"), [
    (None, "le réel passe d'abord"), ({"motif": "securite"}, "sécurité des participants"),
    ({"motif": "autre", "precision": "Route coupée par des travaux."}, "autre motif")])
def test_exercice_interrompu_garde_la_raison_de_l_arret(client, demo, jour, corps, raison):
    ex_id = _exercice_lance(client, demo, jour)
    res = client.post(f"{EX}/{ex_id}/interrompre", headers=auth(demo(APC)), **({"json": corps} if corps else {}))
    assert res.status_code == 200, res.text
    r = _rapport(client, demo(APC), ex_id).json()
    assert r["fin"] == "interrompue" and raison in r["contenu"]["raison_fr"]
    assert r["contenu"]["precision_fin"] == (corps or {}).get("precision", "") and r["contenu"]["note"]
    assert any(raison in n["message"] for n in _notifs(client, demo(SG), "EXERCICE_TERMINE"))


def test_motif_de_l_interruption_controle(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    url = f"{EX}/{ex_id}/interrompre"
    assert client.post(url, headers=auth(demo(APC)), json={"motif": "inconnu"}).status_code == 422
    res = client.post(url, headers=auth(demo(APC)), json={"motif": "autre"})
    assert res.status_code == 422 and "Précisez" in res.json()["detail"] and "سبب" in res.json()["detail_ar"]


def test_exercice_avec_plan_cite_le_rapport_de_levee(client, demo, jour):
    ex_id, _, _, pid = _circuit_jusqu_au_plan(client, demo, jour)
    _lever(client, demo, pid)
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG))).status_code == 200
    (plan,) = _rapport(client, demo(SG), ex_id).json()["contenu"]["plans"]
    assert plan["rapport"].startswith("RAP-")
    # Le pilote recalcule la note : le rapport la reprend, le déroulement ne bouge pas.
    avant = _rapport(client, demo(SG), ex_id).json()["contenu"]
    assert client.post(f"{EX}/{ex_id}/bilan/recalculer", headers=auth(demo(SG))).status_code == 200
    apres = _rapport(client, demo(SG), ex_id).json()["contenu"]
    assert apres["deroulement"] == avant["deroulement"]
    assert apres["note"]["calculee_le"] != avant["note"]["calculee_le"]


def test_sans_compte_du_wali_l_autorite_transmet(client, demo, jour, db):
    ex_id = _exercice_lance(client, demo, jour)
    for wali in db.scalars(select(User).where(User.role_code == "wali")):
        wali.actif = False
    db.commit()
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG))).status_code == 200
    assert _rapport(client, demo(APC), ex_id).json()["a_transmettre"] is True
    assert any("à transmettre par vos canaux" in n["message"] for n in _notifs(client, demo(APC), "EXERCICE_TERMINE"))


def test_exercice_fini_avant_cette_tache_a_son_rapport_a_la_lecture(client, demo, jour, db):
    ex_id = _exercice_lance(client, demo, jour)
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG))).status_code == 200
    db.delete(db.scalar(select(RapportExercice)))
    db.commit()
    nombre = len(_notifs(client, demo("wali"), "EXERCICE_TERMINE"))
    r = _rapport(client, demo(SG), ex_id)
    assert r.status_code == 200 and r.json()["contenu"]["note"] and r.json()["a_transmettre"] is False
    assert len(_notifs(client, demo("wali"), "EXERCICE_TERMINE")) == nombre


def test_un_defaut_de_la_note_n_empeche_pas_la_fin(client, demo, jour, monkeypatch):
    from app.modules.exercices.bilan import BilanService

    ex_id = _exercice_lance(client, demo, jour)

    def casse(*_):
        raise RuntimeError("note impossible")

    monkeypatch.setattr(BilanService, "calculer", casse)
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG))).status_code == 200
    r = _rapport(client, demo(SG), ex_id).json()
    assert r["note"] is None and rapport_exercice_pdf(r["contenu"], r["reference"], r["destinataire"]).startswith(b"%PDF")


# ---------------------------------------------------------------------- 2. aucun exercice dans l'année


def _prevenir() -> set[str]:
    with database.new_session() as db:
        return {t.nom for t in prevenir_sans_exercice(db)}


def _avis(client, token) -> list[str]:
    return [n["message"] for n in _notifs(client, token, "EXERCICE_RAPPEL") if "Aucun exercice" in n["message"]]


def test_avis_en_janvier_et_en_octobre_une_seule_fois(client, demo, jour):
    jour(date(2027, 1, 4))
    assert "El Kseur" in _prevenir()
    assert _prevenir() == set()
    jour(date(2027, 3, 4))
    assert _prevenir() == set()  # hors janvier et octobre
    jour(date(2027, 10, 1))
    assert "El Kseur" in _prevenir() and _prevenir() == set()
    for compte in (APC, SG, "wali", "sg.wilaya"):
        messages = _avis(client, demo(compte))
        assert len(messages) == 2 and all("2027" in m for m in messages), compte
    with database.new_session() as db:
        assert {a.mois for a in db.scalars(select(AvisSansExercice))} == {1, 10}


def _exercice(statut="prevu", jour_=date(2027, 11, 15), fin=None) -> None:
    from datetime import UTC, datetime

    with database.new_session() as db:
        commune = db.scalar(select(Territoire).where(Territoire.nom == "El Kseur"))
        auteur = db.scalar(select(User).where(User.role_code == "president_apc", User.territoire_id == commune.id))
        db.add(ExerciceProgramme(territoire_id=commune.id, annee=2027, date_prevue=jour_, type_code="C4", statut=statut,
                                 cree_par_id=auteur.id, fin=fin,
                                 termine_le=datetime(2027, 5, 2, tzinfo=UTC) if fin else None))
        db.commit()


@pytest.mark.parametrize(("exercice", "prevenu"), [
    ({}, False),                                                                   # programmé, date à venir
    ({"statut": "lance", "jour_": date(2027, 5, 2), "fin": "terminee"}, False),   # terminé
    ({"statut": "lance", "jour_": date(2027, 5, 2), "fin": "interrompue"}, True),  # interrompu
    ({"statut": "annule"}, True),
    ({"jour_": date(2027, 5, 2)}, True),                                           # date passée, jamais lancé
])
def test_ce_qui_compte_comme_un_exercice_de_l_annee(client, demo, jour, exercice, prevenu):
    jour(date(2027, 10, 1))
    _exercice(**exercice)
    assert ("El Kseur" in _prevenir()) is prevenu


def test_le_wali_voit_les_communes_sans_exercice(client, demo, jour):
    jour(date(2027, 10, 1))
    url = f"{EX}/communes-sans-exercice"
    avant = client.get(url, headers=auth(demo("wali"))).json()
    assert avant["annee"] == 2027 and "El Kseur" in {c["nom"] for c in avant["communes"]}
    _exercice()
    apres = {c["nom"] for c in client.get(url, headers=auth(demo("wali"))).json()["communes"]}
    assert "El Kseur" not in apres and len(apres) == len(avant["communes"]) - 1
    assert client.get(url, headers=auth(demo("sg.wilaya"))).status_code == 200
    for compte in (APC, SG):
        assert client.get(url, headers=auth(demo(compte))).status_code == 403


def test_la_tache_periodique_envoie_aussi_ces_avis(client, demo, jour):
    from app.tasks import rappeler_exercices

    jour(date(2027, 1, 4))
    rappeler_exercices()
    assert len(_avis(client, demo(APC))) == 1
    assert ExerciceService  # le rappel des exercices programmés reste dans la même tâche


# ---------------------------------------------------------------------- 3. textes


def test_motifs_et_textes_de_l_ecran_dans_les_deux_langues():
    fr, ar = (FRONT / "application/i18n/suite13Exercices.ts").read_text(encoding="utf-8").split("export const S13E_AR")
    cles = [set(re.findall(r'^  "([^"]+)":', bloc, re.M)) for bloc in (fr, ar)]
    assert cles[0] == cles[1]
    assert {f"s13.ex.motif.{m}" for m in MOTIFS_INTERRUPTION} <= cles[0]
