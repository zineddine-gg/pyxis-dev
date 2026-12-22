"""Visa du wali sur le plan ORSEC communal (décret 19-59, art. 10) et verrou du plan approuvé.

« Les plans ORSEC de wilaya et de la commune sont approuvés, selon le cas, par le wali après délibération de l'APW,
ou par le P/APC après délibération de l'APC. Le plan ORSEC communal est visé par le wali. » Demande du chef de projet
(09/12) : un plan approuvé par le P/APC puis visé par le wali n'est plus modifiable, par personne.
"""

import pytest

from app.core.exceptions import ConflictError
from app.modules.auth.repository import UserRepository
from app.modules.journal.models import Journal
from app.modules.redaction.models import PlanOrsec
from app.modules.redaction.service import RedactionService
from tests.conftest import auth
from tests.plan_orsec_l5 import DELIBERATION, deposer_scan, joindre_deliberation, rendre_pret


def _plan_soumis(db, sg_email="sg.bejaia@cadm.dz") -> int:
    """Plan ouvert par le SG puis passé « soumis » (les contrôles et la commission sont testés ailleurs)."""
    plan = RedactionService(db).ouvrir(UserRepository(db).get_by_email(sg_email))
    plan.etat = "soumis"
    db.commit()
    return plan.id


def _approuver(client, demo, pid, autorite="apc.bejaia"):
    """L5 : l'autorité dépose le scan du plan signé et donne la délibération ; si le plan attend ensuite le visa, le
    wali dépose le scan du plan visé (le visa lui-même reste à faire par le test)."""
    rendre_pret(pid)
    deposer_scan(client, demo(autorite), pid)
    joindre_deliberation(client, demo(autorite), pid)
    res = client.post(f"/api/plans-orsec/{pid}/decision", headers=auth(demo(autorite)),
                      json={"approuver": True, "arrete_numero": "12/2026", **DELIBERATION})
    if res.status_code == 200 and res.json()["etat"] == "vise_attente":
        assert deposer_scan(client, demo("wali"), pid, "visa").status_code == 200
    return res


def _evenements(client, token) -> list[str]:
    return [n["evenement"] for n in client.get("/api/notifications", headers=auth(token)).json()]


def test_le_pacp_approuve_puis_le_wali_vise_et_le_plan_entre_en_vigueur(client, demo, db):
    pid = _plan_soumis(db)
    res = _approuver(client, demo, pid)
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["etat"] == "vise_attente" and corps["vise_le"] is None and not corps["verrouille"]
    assert "PLAN_A_VISER" in _evenements(client, demo("wali"))
    # Seul le wali voit le bouton « Viser ».
    assert client.get(f"/api/plans-orsec/{pid}", headers=auth(demo("wali"))).json()["peut_viser"] is True
    assert client.get(f"/api/plans-orsec/{pid}", headers=auth(demo("apc.bejaia"))).json()["peut_viser"] is False
    res = client.post(f"/api/plans-orsec/{pid}/visa", headers=auth(demo("wali")), json={"viser": True})
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["etat"] == "en_vigueur" and corps["vise_par"] and corps["vise_le"] and corps["verrouille"]
    assert corps["decide_par"]  # l'approbation du P/APC reste inscrite
    actions = {j.action for j in db.query(Journal).filter(Journal.objet_id == pid, Journal.objet_type == "plan_orsec")}
    assert {"PLAN_ORSEC_APPROUVE_APC", "PLAN_ORSEC_VISE"} <= actions
    assert "PLAN_APPROUVE" in _evenements(client, demo("sg.bejaia"))
    assert "PLAN_APPROUVE" in _evenements(client, demo("apc.bejaia"))


def test_seul_le_wali_de_la_wilaya_vise(client, demo, db):
    pid = _plan_soumis(db)
    _approuver(client, demo, pid)
    url = f"/api/plans-orsec/{pid}/visa"
    for qui in ("apc.bejaia", "sg.bejaia"):
        assert client.post(url, headers=auth(demo(qui)), json={"viser": True}).status_code in (403, 404), qui
    # Le P/APC d'une autre commune ne voit même pas le plan.
    assert client.post(url, headers=auth(demo("apc.elkseur")), json={"viser": True}).status_code == 404
    assert db.get(PlanOrsec, pid).etat == "vise_attente"


def test_le_wali_ne_vise_pas_un_plan_qui_n_attend_pas_son_visa(client, demo, db):
    pid = _plan_soumis(db)
    url = f"/api/plans-orsec/{pid}/visa"
    assert client.post(url, headers=auth(demo("wali")), json={"viser": True}).status_code == 409  # encore « soumis »
    _approuver(client, demo, pid)
    assert client.post(url, headers=auth(demo("wali")), json={"viser": True}).status_code == 200
    assert client.post(url, headers=auth(demo("wali")), json={"viser": True}).status_code == 409  # déjà visé


def test_le_wali_vise_sans_pouvoir_refuser(client, demo, db):
    """Visa sans refus (art. 10, OC-15) : un corps « viser: false » est rejeté et ne vaut surtout pas visa ;
    le corps est facultatif."""
    pid = _plan_soumis(db)
    _approuver(client, demo, pid)
    url = f"/api/plans-orsec/{pid}/visa"
    wali = auth(demo("wali"))
    for corps in ({"viser": False}, {"viser": False, "motif_code": "autre", "precision": "x"}):
        assert client.post(url, headers=wali, json=corps).status_code == 422
    db.expire_all()
    assert db.get(PlanOrsec, pid).etat == "vise_attente"  # rien n'a bougé
    res = client.post(url, headers=wali)  # sans corps
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "en_vigueur" and res.json()["vise_le"] is not None


def test_plan_de_wilaya_approuve_par_le_wali_sans_visa(client, demo, db):
    pid = _plan_soumis(db, "sg.wilaya@cadm.dz")
    res = _approuver(client, demo, pid, "wali")
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "en_vigueur" and res.json()["vise_le"] is None and res.json()["verrouille"]
    assert client.post(f"/api/plans-orsec/{pid}/visa", headers=auth(demo("wali")), json={"viser": True}).status_code == 403


def test_plan_vise_n_est_plus_modifiable_par_personne(client, demo, db):
    pid = _plan_soumis(db)
    _approuver(client, demo, pid)
    client.post(f"/api/plans-orsec/{pid}/visa", headers=auth(demo("wali")), json={"viser": True})
    db.expire_all()
    plan = db.get(PlanOrsec, pid)
    fiche = plan.fiches[0]
    service = RedactionService(db)
    sg = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    # Rédaction de la fiche par son PCF, revue et relance par le SG, nouvelle soumission : refusées.
    if fiche.redacteur is not None:
        with pytest.raises(ConflictError, match="plus modifiable"):
            service.modifier_fiche(fiche.redacteur, fiche.id, {"missions": ["Autre mission"]})
    with pytest.raises(ConflictError, match="plus modifiable"):
        service.soumettre(sg, pid)
    res = client.post(f"/api/fiches/{fiche.id}/revue", headers=auth(demo("sg.bejaia")), json={"valider": True})
    assert res.status_code in (403, 409), res.text
    # Ni le P/APC ni le wali ne peuvent revenir sur la décision.
    assert _approuver(client, demo, pid).status_code == 409
    url = f"/api/plans-orsec/{pid}/visa"
    assert client.post(url, headers=auth(demo("wali")), json={"viser": True}).status_code == 409  # déjà visé
    db.expire_all()
    assert db.get(PlanOrsec, pid).etat == "en_vigueur"
    # La révision passe par une nouvelle version.
    v = client.post("/api/plans-orsec", headers=auth(demo("sg.bejaia")), json={})
    assert v.status_code == 201 and v.json()["etat"] == "en_redaction"
