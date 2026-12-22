"""Suite 13, tâche 103 (décret 19-59, art. 33, 40 et 48) : un rapport de levée que personne ne peut recevoir est signalé à
l'autorité, qui note quand elle l'a transmis ; le représentant du destinataire reçoit aussi le rapport."""

import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.models import Journal
from app.modules.rapports.models import RapportLevee
from app.modules.rapports.pdf import transmission_pdf
from tests.conftest import auth
from tests.test_sprint3 import _plan_leve

APC, WALI, SGW, SG = "apc.elkseur", "wali", "sg.wilaya", "sg.elkseur"
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _aujourdhui() -> date:
    return (datetime.now(UTC) + timedelta(hours=1)).date()


def _notifs(client, token, evenement="RAPPORT_LEVEE") -> list[dict]:
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _deleguer(client, demo, db, delegue: str) -> None:
    res = client.post("/api/delegations", headers=auth(demo(WALI)), json={
        "delegue_id": UserRepository(db).get_by_email(f"{delegue}@cadm.dz").id, "motif": "deplacement",
        "fin": (datetime.now(UTC) + timedelta(days=2)).isoformat()})
    assert res.status_code == 201, res.text


@pytest.fixture
def sans_wali(client, demo, db):
    """Le wali n'a pas de compte actif ; un plan communal est levé."""
    jeton = demo(APC)
    for wali in db.scalars(select(User).where(User.role_code == "wali")):
        wali.actif = False
    db.commit()
    plan = _plan_leve(client, demo)
    return next(r for r in client.get("/api/rapports", headers=auth(jeton)).json() if r["plan_id"] == plan["id"])


def test_sans_compte_du_wali_l_autorite_est_prevenue(client, demo, db, sans_wali):
    r = sans_wali
    assert r["sans_destinataire"] and r["transmis_le"] is None and r["peut_noter_transmission"]
    message = _notifs(client, demo(APC))[0]
    assert "à transmettre par vos canaux" in message["message"] and message["objet_id"] == r["id"]
    # Le secrétaire général voit où en est le rapport, sans noter à la place de l'autorité.
    vu = client.get(f"/api/rapports/{r['id']}", headers=auth(demo(SG))).json()
    assert vu["sans_destinataire"] and vu["peut_noter_transmission"] is False
    pdf = client.get(f"/api/rapports/{r['id']}/pdf", headers=auth(demo(APC)))
    assert pdf.status_code == 200 and "transmettre par l'autorité" in transmission_pdf(db.get(RapportLevee, r["id"]))


def test_la_date_de_transmission_est_gardee_et_se_corrige(client, demo, db, sans_wali):
    url = f"/api/rapports/{sans_wali['id']}/transmission"
    apc, jour = auth(demo(APC)), _aujourdhui()
    for mauvais, texte in ((jour + timedelta(days=1), "futur"), (jour - timedelta(days=1), "avant le rapport")):
        res = client.put(url, headers=apc, json={"transmis_le": mauvais.isoformat()})
        assert res.status_code == 422 and texte in res.json()["detail"]
        assert re.search(r"[؀-ۿ]", res.json()["detail_ar"])
    assert client.put(url, headers=auth(demo(SG)), json={"transmis_le": jour.isoformat()}).status_code == 403
    res = client.put(url, headers=apc, json={"transmis_le": jour.isoformat()})
    assert res.status_code == 200 and res.json()["transmis_le"] == jour.isoformat() and res.json()["transmis_par"]
    assert client.put(url, headers=apc, json={"transmis_le": jour.isoformat()}).status_code == 200
    lignes = db.scalars(select(Journal).where(Journal.action == "RAPPORT_TRANSMIS")).all()
    assert len(lignes) == 2 and lignes[0].details["date"] == jour.isoformat()
    pdf = client.get(f"/api/rapports/{sans_wali['id']}/pdf", headers=apc)
    db.expire_all()
    ligne = transmission_pdf(db.get(RapportLevee, sans_wali["id"]))
    assert pdf.status_code == 200 and f"le {jour.strftime('%d/%m/%Y')}" in ligne


def test_rapport_recu_rien_a_transmettre(client, demo, db):
    plan = _plan_leve(client, demo)
    rapport = db.scalar(select(RapportLevee).where(RapportLevee.plan_id == plan["id"]))
    assert rapport.destinataires_prevenus == 1 and not rapport.sans_destinataire
    assert not _notifs(client, demo(APC)) and len(_notifs(client, demo(WALI))) == 1
    res = client.put(f"/api/rapports/{rapport.id}/transmission", headers=auth(demo(APC)),
                     json={"transmis_le": _aujourdhui().isoformat()})
    assert res.status_code == 409


def test_un_rapport_d_avant_n_est_pas_dit_a_transmettre(client, demo, db):
    """Colonne vide : on ne sait pas qui a été prévenu, donc rien n'est affirmé."""
    plan = _plan_leve(client, demo)
    rapport = db.scalar(select(RapportLevee).where(RapportLevee.plan_id == plan["id"]))
    rapport.destinataires_prevenus = None
    db.commit()
    assert client.get(f"/api/rapports/{rapport.id}", headers=auth(demo(APC))).json()["sans_destinataire"] is False


def test_le_representant_du_wali_recoit_et_ouvre_le_rapport(client, demo, db):
    _deleguer(client, demo, db, SGW)
    plan = _plan_leve(client, demo)
    recu = _notifs(client, demo(SGW))
    assert len(recu) == 1 and len(_notifs(client, demo(WALI))) == 1
    lu = client.get(f"/api/rapports/{recu[0]['objet_id']}", headers=auth(demo(SGW)))
    assert lu.status_code == 200 and lu.json()["plan_id"] == plan["id"]
    # Un autre compte de la wilaya, sans délégation, ne le lit pas.
    assert client.get(f"/api/rapports/{recu[0]['objet_id']}", headers=auth(demo("sg.bejaia"))).status_code == 404


def test_le_representant_ne_lit_que_les_rapports_de_sa_periode(client, demo, db):
    ancien = _plan_leve(client, demo)
    avant = db.scalar(select(RapportLevee).where(RapportLevee.plan_id == ancien["id"]))
    avant.cree_le = datetime.now(UTC) - timedelta(days=1)
    db.commit()
    url = f"/api/rapports/{avant.id}"
    _deleguer(client, demo, db, SGW)
    assert client.get(url, headers=auth(demo(SGW))).status_code == 404
    assert client.get(url + "/pdf", headers=auth(demo(SGW))).status_code == 404
    nouveau = _plan_leve(client, demo)
    assert [r["plan_id"] for r in client.get("/api/rapports", headers=auth(demo(SGW))).json()] == [nouveau["id"]]
    # Le wali et le secrétaire général de la commune (de droit) lisent toujours l'ancien.
    for compte in (WALI, SG):
        assert client.get(url, headers=auth(demo(compte))).status_code == 200


def test_textes_de_l_ecran_dans_les_deux_langues():
    fr, ar = (FRONT / "application/i18n/suite13Rapports.ts").read_text(encoding="utf-8").split("export const S13R_AR")
    cles = [set(re.findall(r'^  "([^"]+)":', bloc, re.M)) for bloc in (fr, ar)]
    assert cles[0] == cles[1] and len(cles[0]) == 9
