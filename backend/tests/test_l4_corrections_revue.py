"""L4 (EQ02-454) : corrections de la relecture du lot (un test par correction).

1. Carte de la situation : les postes d'un plan d'exercice sont marqués (`exercice`).
2. Le PCO de la Protection civile qui tient une tente ne la laisse pas vide pour en rejoindre une autre.
3. L'annulation d'une demande interne à la clôture de l'intervention est journalisée (main courante comprise).
4. Un PCO du module demandé, hors du territoire de l'incident, reçoit 404 (pas 409) sur un renfort décidé par un PCF.
5. « Rejoindre la tente » par le plan : droits contrôlés avant de dire s'il y a une tente.
6. Le plan dit au compte s'il lit le fil des PCF (`peut_lire_messages_pcf`) : l'onglet n'est montré qu'à lui.
7. Fiche 09 : moyens à signaler calculés (et datés) seulement pour un plan en rédaction ou en vigueur.
8. Écran des moyens : types et états traduits (fr et ar), réserve de la wilaya comprise.
"""

import re
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.journal.models import Journal
from app.modules.redaction.models import PlanOrsec
from app.modules.redaction.service import RedactionService
from app.modules.auth.repository import UserRepository
from tests.conftest import EVAC_DECL, auth
from tests.test_circuit_pcf_a_pcf import (
    PCO_PC,
    _demande_interne,
    _plan,
    _renfort_valide,
    _signalement_et_intervention,
)

ICI = {"latitude": 36.684, "longitude": 4.851, "source": "carte"}  # El Kseur
BEJAIA = {"latitude": 36.751, "longitude": 5.057, "source": "carte"}  # Béjaïa (commune)


def _installer(client, token, pid, position=ICI):
    return client.post(f"/api/plans/{pid}/postes/tentes", headers=auth(token),
                       json={"position": position, "emplacement": "place_publique", "precision": ""})


def _plan_wilaya(client, demo) -> int:
    res = client.post("/api/plans", headers=auth(demo("wali")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur plusieurs communes."})
    assert res.status_code == 201, res.text
    return res.json()["id"]


# 1 -------------------------------------------------------------------------------------------------------------


def test_carte_marque_les_postes_d_un_exercice(client, demo):
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Exercice feux de forêt.", "exercice": True})
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    assert _installer(client, demo("resp.m1.elkseur"), pid).status_code == 201
    carte = client.get("/api/postes-commandement", headers=auth(demo("apc.elkseur"))).json()
    assert [(c["plan_id"], c["exercice"]) for c in carte] == [(pid, True)]


# 2 -------------------------------------------------------------------------------------------------------------


def test_le_pco_qui_tient_une_tente_ne_la_laisse_pas_vide(client, demo):
    pid = _plan_wilaya(client, demo)
    tente_elkseur = _installer(client, demo("resp.m1.elkseur"), pid)
    assert tente_elkseur.status_code == 201, tente_elkseur.text
    tente_bejaia = _installer(client, demo("resp.m1.bejaia"), pid, position=BEJAIA)
    assert tente_bejaia.status_code == 201, tente_bejaia.text
    res = client.post(f"/api/postes-commandement/{tente_elkseur.json()['id']}/rejoindre",
                      headers=auth(demo("resp.m1.bejaia")))
    assert res.status_code == 409, res.text
    assert "Vous tenez la tente de Béjaïa" in res.text
    # Sa tente garde son chef présent.
    lecture = client.get(f"/api/plans/{pid}/postes", headers=auth(demo("wali"))).json()
    bejaia = next(t for t in lecture["tentes"] if t["id"] == tente_bejaia.json()["id"])
    assert [p["module_numero"] for p in bejaia["presences"] if p["depart_le"] is None] == [1]


# 3 -------------------------------------------------------------------------------------------------------------


def test_annulation_d_une_demande_interne_journalisee(client, demo):
    pid = _plan(client, demo)
    iid = _signalement_et_intervention(client, demo)
    did = _demande_interne(client, demo(PCO_PC), iid).json()["id"]
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(demo(PCO_PC))).status_code == 200
    with database.new_session() as s:
        lignes = list(s.scalars(select(Journal).where(
            Journal.objet_type == "intervention", Journal.objet_id == iid,
            Journal.action.like("DEMANDE_INTERNE_%")).order_by(Journal.id)))
    assert [j.action for j in lignes] == ["DEMANDE_INTERNE_CREEE", "DEMANDE_INTERNE_ANNULEE"]
    assert lignes[1].details["demande"] == did and lignes[1].details["module"] == 1
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo("apc.elkseur")),
                    params={"categorie": "renfort"}).json()["entrees"]
    assert any("est annulée : l'intervention est close." in e["libelle"] for e in mc), [e["libelle"] for e in mc]


# 4 -------------------------------------------------------------------------------------------------------------


def test_pco_d_une_autre_commune_recoit_404(client, demo):
    _plan(client, demo)
    iid = _signalement_et_intervention(client, demo)
    aid = _renfort_valide(client, demo, iid)
    url = f"/api/demandes-renfort/{aid}/accepter"
    # Hors du territoire de l'incident : la demande n'existe pas pour lui.
    res = client.post(url, headers=auth(demo("resp.m2.bejaia")), json={"agents": []})
    assert res.status_code == 404, res.text
    # Le PCO concerné garde son 409 explicite.
    assert client.post(url, headers=auth(demo("resp.m2.elkseur")), json={"agents": []}).status_code == 409


# 5 -------------------------------------------------------------------------------------------------------------


def test_rejoindre_par_le_plan_droits_avant_la_tente(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/postes/rejoindre"
    # Avant comme après l'installation : citoyen et autorité refusés (403), sans savoir s'il y a une tente.
    for qui in ("citoyen.elkseur", "apc.elkseur"):
        res = client.post(url, headers=auth(demo(qui)))
        assert res.status_code == 403, (qui, res.text)
    # Hors du territoire : 404.
    assert client.post(url, headers=auth(demo("citoyen.bejaia"))).status_code == 404
    # Le PCO de la Protection civile apprend, lui, qu'aucune tente n'est installée.
    assert client.post(url, headers=auth(demo("resp.m1.elkseur"))).status_code == 409
    assert _installer(client, demo("resp.m1.elkseur"), pid).status_code == 201
    for qui in ("citoyen.elkseur", "apc.elkseur"):
        assert client.post(url, headers=auth(demo(qui))).status_code == 403, qui
    # Plan réel : la carte ne le marque pas comme exercice.
    carte = client.get("/api/postes-commandement", headers=auth(demo("apc.elkseur"))).json()
    assert [c["exercice"] for c in carte] == [False]


# 6 -------------------------------------------------------------------------------------------------------------


def test_le_plan_dit_qui_lit_le_fil_des_pcf(client, demo):
    pid = _plan_wilaya(client, demo)
    fil = f"/api/plans/{pid}/messages-pcf"
    for qui, lit in (("pcf.m2.elkseur", False), ("directeur.m2", True), ("wali", True), ("resp.m2.elkseur", False)):
        plan = client.get(f"/api/plans/{pid}", headers=auth(demo(qui)))
        assert plan.status_code == 200, (qui, plan.text)
        assert plan.json()["peut_lire_messages_pcf"] is lit, qui
        assert client.get(fil, headers=auth(demo(qui))).status_code == (200 if lit else 403), qui
    # La liste des plans porte la même information.
    liste = client.get("/api/plans", headers=auth(demo("pcf.m2.elkseur"))).json()
    assert next(p for p in liste if p["id"] == pid)["peut_lire_messages_pcf"] is False


# 7 -------------------------------------------------------------------------------------------------------------


def test_fiche_09_seulement_pour_un_plan_en_redaction_ou_en_vigueur(client, demo, db):
    sg = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    plan = RedactionService(db).ouvrir(sg)
    db.commit()
    url = f"/api/plans-orsec/{plan.id}/document"
    corps = client.get(url, headers=auth(demo("sg.bejaia"))).json()
    assert corps["moyens_calcules_le"] is not None and corps["moyens_a_signaler"]
    for etat in ("approuve", "archive"):
        db.execute(PlanOrsec.__table__.update().where(PlanOrsec.id == plan.id).values(etat=etat))
        db.commit()
        corps = client.get(url, headers=auth(demo("sg.bejaia"))).json()
        assert corps["moyens_calcules_le"] is None and corps["moyens_a_signaler"] == [], etat
    db.execute(PlanOrsec.__table__.update().where(PlanOrsec.id == plan.id).values(etat="en_vigueur"))
    db.commit()
    corps = client.get(url, headers=auth(demo("sg.bejaia"))).json()
    assert corps["moyens_calcules_le"] is not None and corps["moyens_a_signaler"]


# 8 -------------------------------------------------------------------------------------------------------------


FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"
REQ_TS = FRONT / "application" / "i18n" / "requisitions.ts"
MOYENS_TSX = FRONT / "presentation" / "pro" / "pages" / "MoyensPage.tsx"


@pytest.mark.skipif(not REQ_TS.exists(), reason="front absent")
def test_ecran_des_moyens_traduit_types_et_etats():
    texte = REQ_TS.read_text(encoding="utf-8")
    fr, ar = texte.split("export const REQ_AR", 1)
    for cle in ("vehicule", "engin", "materiel", "equipe", "medical", "reserve"):
        assert f'"moy.type.{cle}"' in fr and f'"moy.type.{cle}"' in ar, cle
    for cle in ("disponible", "engage", "indisponible"):
        assert f'"moy.etat.{cle}"' in fr and f'"moy.etat.{cle}"' in ar, cle
    assert '"moy.type.reserve": "احتياطي الولاية"' in ar
    page = MOYENS_TSX.read_text(encoding="utf-8")
    # Plus aucun libellé français affiché directement depuis les constantes du domaine.
    assert not re.search(r"\{TYPES_MOYEN\[|\{ETATS_MOYEN\[|\? TYPES_MOYEN\[|\$\{ETATS_MOYEN\[", page)
