"""L1 (11/12) : la demande de renfort passe par le PCF (décret 19-59, art. 32 et 39 : le PCO formule ses besoins au PCF).

Feu de forêt à El Kseur : le PCO de la Protection civile (resp.m1.elkseur) demande au module 2 de fermer la route ; son
PCF (pcf.elkseur, directeur de la Protection civile de la commune) valide ou refuse avec un motif prédéfini ; validée,
la demande est transmise au module 2 (son PCO et son PCF sont prévenus) et le circuit de l'OC-11 continue."""

import re
from datetime import UTC, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.interventions.models import DemandeAppui
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.renforts.relance import RELANCES_MAX, RelanceRenfortService
from tests.conftest import auth, territoire_id

PCO_PC, PCF_PC, PCO_M2, PCF_M2 = "resp.m1.elkseur", "pcf.elkseur", "resp.m2.elkseur", "pcf.m2.elkseur"
ROUTE = [{"texte": "Fermez la route et déviez la circulation."}]


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _notifs(client, token, evenement=None) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token)).json()
    return [n for n in rows if evenement is None or n["evenement"] == evenement]


def _intervention(client, demo) -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Le feu avance vers la route nationale.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
    })
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    pc = auth(demo(PCO_PC))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": sid, "agents": [_id(client, demo("agent.m1.elkseur"))]})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _demander(client, demo, iid, compte=PCO_PC, numero=2, urgence="immediat"):
    with database.new_session() as db:
        module_id = db.scalar(select(Module.id).where(Module.numero == numero))
    return client.post(f"/api/interventions/{iid}/renforts", headers=auth(demo(compte)),
                       json={"renforts": [{"module_id": module_id, "missions": ROUTE}], "urgence": urgence})


def _appui(res, numero=2) -> dict:
    assert res.status_code == 200, res.text
    return next(a for a in res.json()["appuis"] if a["module"]["numero"] == numero)


def _a_valider(client, token) -> list[dict]:
    res = client.get("/api/demandes-renfort/a-valider", headers=auth(token))
    assert res.status_code == 200, res.text
    return res.json()


def _journal(*actions) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action.in_(actions)).order_by(Journal.id)))


# ------------------------------------------------------------------ la demande attend le PCF


def test_la_demande_du_pco_attend_la_validation_de_son_pcf(client, demo):
    iid = _intervention(client, demo)
    appui = _appui(_demander(client, demo, iid))
    assert appui["etat"] == "a_valider" and appui["validation"] is None and appui["transmise_le"] is None
    # Le module 2 n'en sait rien tant que le PCF n'a pas validé (fermeture de route : même circuit).
    assert client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json() == []
    assert _notifs(client, demo(PCO_M2), "RENFORT_IMMEDIAT") == []
    assert _notifs(client, demo(PCF_M2), "RENFORT_TRANSMIS") == []
    # Le PCF de la Protection civile de la commune la reçoit, une seule fois pour l'envoi.
    notes = _notifs(client, demo(PCF_PC), "RENFORT_A_VALIDER")
    assert len(notes) == 1 and "IMMÉDIAT" in notes[0]["message"] and notes[0]["objet_id"] == iid
    assert [a["id"] for a in _a_valider(client, demo(PCF_PC))] == [appui["id"]]
    # Ni le PCF de la wilaya (la commune a le sien), ni le PCF du module demandé, ni le PCO.
    for compte in ("directeur.m1", PCF_M2, PCO_PC):
        assert _a_valider(client, demo(compte)) == [], compte
    # Une deuxième demande au même module attend la première.
    assert _demander(client, demo, iid).status_code == 409
    (ligne,) = [j for j in _journal("RENFORT_DEMANDE") if j.details.get("renfort") == appui["id"]]
    assert ligne.details["etat"] == "a_valider"


def test_validation_transmet_au_module_et_previent_son_pcf(client, demo):
    iid = _intervention(client, demo)
    aid = _appui(_demander(client, demo, iid))["id"]
    res = client.post(f"/api/demandes-renfort/{aid}/valider", headers=auth(demo(PCF_PC)))
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["etat"] == "envoyee" and corps["validation"] == "pcf" and corps["transmise_le"]
    assert corps["valide_par"]["id"] == _id(client, demo(PCF_PC))
    # Le PCO du module 2 reçoit la demande (validée par le PCF), son PCF en est informé, la Protection civile aussi.
    recu = client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json()
    assert [r["id"] for r in recu] == [aid]
    alerte = _notifs(client, demo(PCO_M2), "RENFORT_IMMEDIAT")
    assert len(alerte) == 1 and "validé par son PCF" in alerte[0]["message"]
    assert len(_notifs(client, demo(PCF_M2), "RENFORT_TRANSMIS")) == 1
    assert "transmis au module 2" in _notifs(client, demo(PCO_PC), "RENFORT_TRANSMIS")[0]["message"]
    assert _a_valider(client, demo(PCF_PC)) == []
    assert [j.details["renfort"] for j in _journal("RENFORT_VALIDE")] == [aid]
    # Déjà validée : pas deux fois, pas de refus après coup.
    assert client.post(f"/api/demandes-renfort/{aid}/valider", headers=auth(demo(PCF_PC))).status_code == 409
    assert client.post(f"/api/demandes-renfort/{aid}/rejeter", headers=auth(demo(PCF_PC)),
                       json={"motif_code": "moyens_suffisants"}).status_code == 409
    # La suite du circuit ne change pas : le module 2 accepte et envoie ses agents.
    res = client.post(f"/api/demandes-renfort/{aid}/accepter", headers=auth(demo(PCO_M2)),
                      json={"agents": [_id(client, demo("agent.m2.elkseur"))]})
    assert res.status_code == 200 and res.json()["etat"] == "acceptee", res.text


def test_refus_motive_du_pcf(client, demo):
    iid = _intervention(client, demo)
    aid = _appui(_demander(client, demo, iid))["id"]
    url = f"/api/demandes-renfort/{aid}/rejeter"
    pcf = auth(demo(PCF_PC))
    # Motif prédéfini obligatoire ; « autre » exige une précision.
    assert client.post(url, headers=pcf, json={}).status_code == 422
    assert client.post(url, headers=pcf, json={"motif_code": "inconnu"}).status_code == 422
    assert client.post(url, headers=pcf, json={"motif_code": "autre", "precision": "  "}).status_code == 400
    assert client.post(url, headers=pcf, json={"motif_code": "moyens_suffisants", "precision": "x" * 501}).status_code == 422
    res = client.post(url, headers=pcf, json={"motif_code": "moyens_suffisants", "precision": "Deux camions sur place."})
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["etat"] == "rejetee" and corps["rejet_code"] == "moyens_suffisants"
    assert corps["motif_rejet"] == "Les moyens déjà engagés suffisent : Deux camions sur place."
    # Le PCO qui a demandé le sait ; le module 2 n'a jamais rien reçu.
    note = _notifs(client, demo(PCO_PC), "RENFORT_REJETE")
    assert len(note) == 1 and "Deux camions" in note[0]["message"]
    assert client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json() == []
    assert _notifs(client, demo(PCO_M2)) and not any(n["evenement"] in ("RENFORT_IMMEDIAT", "DEMANDE_APPUI")
                                                     for n in _notifs(client, demo(PCO_M2)))
    (ligne,) = _journal("RENFORT_REJETE")
    assert ligne.details["motif_code"] == "moyens_suffisants" and "Deux camions" not in str(ligne.details)
    # Après un refus, le PCO peut redemander.
    res = _demander(client, demo, iid)
    assert res.status_code == 200, res.text
    assert [a["etat"] for a in res.json()["appuis"]] == ["rejetee", "a_valider"]


def test_seul_le_pcf_du_module_demandeur_et_du_territoire_valide(client, demo):
    iid = _intervention(client, demo)
    aid = _appui(_demander(client, demo, iid))["id"]
    url = f"/api/demandes-renfort/{aid}/valider"
    # Le PCO lui-même, le PCF du module demandé, le PCF de la wilaya (la commune a le sien), le PCF d'une autre
    # commune, le président de l'APC : refusés.
    for compte in (PCO_PC, PCF_M2, "directeur.m1", "pcf.bejaia", "apc.elkseur"):
        assert client.post(url, headers=auth(demo(compte))).status_code == 403, compte
    assert client.post("/api/demandes-renfort/999999/valider", headers=auth(demo(PCF_PC))).status_code == 404
    # Un citoyen n'a même pas le droit de lire les interventions.
    assert client.post(url, headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert client.post(url, headers=auth(demo(PCF_PC))).status_code == 200


def test_le_pcf_qui_demande_lui_meme_valide_implicitement(client, demo):
    iid = _intervention(client, demo)
    appui = _appui(_demander(client, demo, iid, compte=PCF_PC))
    assert appui["etat"] == "envoyee" and appui["validation"] == "implicite"
    assert appui["demandeur"]["id"] == _id(client, demo(PCF_PC))
    assert [r["id"] for r in client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json()] == [appui["id"]]
    # Le PCF de la wilaya n'est pas celui de cette commune : il ne demande pas à sa place.
    assert _demander(client, demo, iid, compte="directeur.m1", numero=3).status_code == 403


def test_sans_pcf_joignable_la_demande_part_directement(client, demo):
    with database.new_session() as db:
        for email in ("pcf.elkseur@cadm.dz", "directeur.m1@cadm.dz"):
            db.scalar(select(User).where(User.email == email)).actif = False
        db.commit()
    iid = _intervention(client, demo)
    appui = _appui(_demander(client, demo, iid))
    assert appui["etat"] == "envoyee" and appui["validation"] == "sans_pcf"
    assert len(_notifs(client, demo(PCO_M2), "RENFORT_IMMEDIAT")) == 1


# ------------------------------------------------------------------ relances (D39 adapté)


def test_demande_a_valider_relancee_au_pcf_puis_transmise_relancee_au_module(client, demo, db):
    iid = _intervention(client, demo)
    aid = _appui(_demander(client, demo, iid))["id"]
    t0 = db.get(DemandeAppui, aid).cree_le
    t0 = t0 if t0.tzinfo else t0.replace(tzinfo=UTC)
    service = RelanceRenfortService(db)
    assert service.rappeler(now=t0 + timedelta(minutes=4)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=5)) == [(aid, "relance_pcf")]
    assert service.rappeler(now=t0 + timedelta(minutes=6)) == []  # une par délai
    relance = _notifs(client, demo(PCF_PC), "RELANCE_VALIDATION_RENFORT")
    assert len(relance) == 1 and "Relance n° 1" in relance[0]["message"] and relance[0]["objet_id"] == iid
    # Le module demandé n'est ni relancé ni signalé : il ne sait rien encore.
    assert _notifs(client, demo(PCO_M2), "RELANCE_RENFORT") == []
    assert _notifs(client, demo(PCF_M2), "RENFORT_SANS_REPONSE") == []
    for n in range(2, RELANCES_MAX + 1):
        assert service.rappeler(now=t0 + timedelta(minutes=5 * n)) == [(aid, "relance_pcf")]
    # Pas au-delà du maximum ; un délai après la dernière relance, la demande partirait d'office (test suivant).
    assert service.rappeler(now=t0 + timedelta(minutes=5 * RELANCES_MAX + 4)) == []
    db.expire_all()
    assert db.get(DemandeAppui, aid).relances_pcf == RELANCES_MAX
    assert len(_journal("RENFORT_RELANCE_PCF")) == RELANCES_MAX
    # Validée : les délais repartent de la transmission, c'est le PCO du module 2 qui est relancé.
    assert client.post(f"/api/demandes-renfort/{aid}/valider", headers=auth(demo(PCF_PC))).status_code == 200
    db.expire_all()
    depart = db.get(DemandeAppui, aid).transmise_le
    depart = depart if depart.tzinfo else depart.replace(tzinfo=UTC)
    assert service.rappeler(now=depart + timedelta(minutes=4)) == []
    assert service.rappeler(now=depart + timedelta(minutes=5)) == [(aid, "relance")]
    assert len(_notifs(client, demo(PCO_M2), "RELANCE_RENFORT")) == 1


def test_pcf_muet_apres_ses_relances_la_demande_part_d_office(client, demo, db):
    """Relecture L1 : la chaîne ne s'arrête jamais. Un délai après la dernière relance restée sans réponse, la demande
    est transmise au module demandé sans la validation du PCF ; le PCO et le PCF muet en sont prévenus."""
    iid = _intervention(client, demo)
    aid = _appui(_demander(client, demo, iid))["id"]
    t0 = db.get(DemandeAppui, aid).cree_le
    t0 = t0 if t0.tzinfo else t0.replace(tzinfo=UTC)
    service = RelanceRenfortService(db)
    for n in range(1, RELANCES_MAX + 1):
        assert service.rappeler(now=t0 + timedelta(minutes=5 * n)) == [(aid, "relance_pcf")]
    assert service.rappeler(now=t0 + timedelta(minutes=5 * RELANCES_MAX + 4)) == []
    fin = t0 + timedelta(minutes=5 * (RELANCES_MAX + 1))
    assert service.rappeler(now=fin) == [(aid, "transmise")]
    assert service.rappeler(now=fin + timedelta(minutes=1)) == []  # une seule fois
    db.expire_all()
    appui = db.get(DemandeAppui, aid)
    assert (appui.etat, appui.validation, appui.valide_par_id) == ("envoyee", "sans_reponse", None)
    transmise = appui.transmise_le if appui.transmise_le.tzinfo else appui.transmise_le.replace(tzinfo=UTC)
    assert transmise == fin
    # Le module 2 la reçoit, son PCF est informé ; le PCO qui a demandé et le PCF muet le savent.
    assert [r["id"] for r in client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json()] == [aid]
    alerte = _notifs(client, demo(PCO_M2), "RENFORT_IMMEDIAT")
    assert len(alerte) == 1 and "son PCF n'a pas répondu" in alerte[0]["message"]
    assert len(_notifs(client, demo(PCF_M2), "RENFORT_TRANSMIS")) == 1
    assert any("d'office" in n["message"] for n in _notifs(client, demo(PCO_PC), "RENFORT_TRANSMIS"))
    assert any("sans votre validation" in n["message"] for n in _notifs(client, demo(PCF_PC), "RENFORT_TRANSMIS"))
    (ligne,) = _journal("RENFORT_TRANSMIS_D_OFFICE")
    assert ligne.details["validation"] == "sans_reponse" and ligne.details["relances"] == RELANCES_MAX
    # Le PCF ne peut plus la valider ni la refuser après coup ; le PCO n'est plus bloqué par un 409 « à valider ».
    assert client.post(f"/api/demandes-renfort/{aid}/valider", headers=auth(demo(PCF_PC))).status_code == 409
    assert _a_valider(client, demo(PCF_PC)) == []
    # La suite suit les règles D39, comptées depuis la transmission : le PCO du module 2 est relancé.
    assert service.rappeler(now=fin + timedelta(minutes=4)) == []
    assert service.rappeler(now=fin + timedelta(minutes=5)) == [(aid, "relance")]
    # La main courante a un titre pour cette action de la plateforme.
    from app.modules.plans.main_courante import TITRES

    assert "RENFORT_TRANSMIS_D_OFFICE" in TITRES
    # Le module 2 accepte : circuit normal.
    res = client.post(f"/api/demandes-renfort/{aid}/accepter", headers=auth(demo(PCO_M2)),
                      json={"agents": [_id(client, demo("agent.m2.elkseur"))]})
    assert res.status_code == 200 and res.json()["etat"] == "acceptee", res.text


def test_pcf_devenu_injoignable_la_demande_part_au_premier_delai(client, demo, db):
    """Relecture L1 : le PCF de la création n'est plus joignable (compte désactivé, pas de PCF de wilaya) : la demande
    n'attend pas une validation impossible, elle part au premier délai, comme à la création sans PCF."""
    iid = _intervention(client, demo)
    aid = _appui(_demander(client, demo, iid))["id"]
    with database.new_session() as autre:
        for email in ("pcf.elkseur@cadm.dz", "directeur.m1@cadm.dz"):
            autre.scalar(select(User).where(User.email == email)).actif = False
        autre.commit()
    t0 = db.get(DemandeAppui, aid).cree_le
    t0 = t0 if t0.tzinfo else t0.replace(tzinfo=UTC)
    service = RelanceRenfortService(db)
    assert service.rappeler(now=t0 + timedelta(minutes=4)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=5)) == [(aid, "transmise")]
    db.expire_all()
    appui = db.get(DemandeAppui, aid)
    assert (appui.etat, appui.validation) == ("envoyee", "sans_pcf")
    assert len(_notifs(client, demo(PCO_M2), "RENFORT_IMMEDIAT")) == 1
    (ligne,) = _journal("RENFORT_TRANSMIS_D_OFFICE")
    assert ligne.details["validation"] == "sans_pcf" and ligne.details["pcf"] == []


def test_cloture_annule_une_demande_encore_a_valider(client, demo):
    iid = _intervention(client, demo)
    aid = _appui(_demander(client, demo, iid))["id"]
    res = client.post(f"/api/interventions/{iid}/cloturer", headers=auth(demo(PCO_PC)))
    assert res.status_code == 200, res.text
    assert next(a for a in res.json()["appuis"] if a["id"] == aid)["etat"] == "annulee"
    assert _a_valider(client, demo(PCF_PC)) == []
    assert client.post(f"/api/demandes-renfort/{aid}/valider", headers=auth(demo(PCF_PC))).status_code == 409
    assert _notifs(client, demo(PCO_M2), "RENFORT_REPONSE") == []


ORSEC_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "domain" / "orsec.ts"
SUIVI_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "application" / "i18n" / "suivi.ts"


@pytest.mark.skipif(not ORSEC_TS.exists(), reason="front absent")
def test_le_front_sonne_et_titre_les_nouveaux_evenements():
    """Renfort à valider et sa relance : sirène chez le PCF (il est sur le chemin du renfort) ; refus, transmission,
    engagement et mise en attente : bip. Chaque nouvel événement a un titre en français et en arabe."""
    texte = ORSEC_TS.read_text(encoding="utf-8")

    def liste(nom):
        bloc = re.search(rf"export const {nom} = \[(.*?)\];", texte, re.S)
        assert bloc, nom
        return set(re.findall(r'"([A-Z_]+)"', bloc.group(1)))

    sirene, bip = liste("EVENEMENTS_SIRENE"), liste("EVENEMENTS_BIP")
    assert {"RENFORT_A_VALIDER", "RELANCE_VALIDATION_RENFORT"} <= sirene
    assert {"RENFORT_REJETE", "RENFORT_TRANSMIS", "MODULE_ENGAGE", "MODULE_EN_ATTENTE"} <= bip
    assert not sirene & bip
    i18n = SUIVI_TS.read_text(encoding="utf-8")
    for evenement in ("RENFORT_A_VALIDER", "RENFORT_REJETE", "RENFORT_TRANSMIS", "RELANCE_VALIDATION_RENFORT",
                      "MODULE_ENGAGE", "MODULE_EN_ATTENTE"):
        assert i18n.count(f'"alerte.titre.{evenement}"') == 2, evenement
