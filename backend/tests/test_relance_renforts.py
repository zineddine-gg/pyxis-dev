"""OC-13 C3 (D39) : renfort sans réponse relancé (5 min pour « immédiat », 15 min sinon), puis signalé au PCF du module
demandé et à celui de la Protection civile ; refus porté à leur connaissance (RG-O49). Depuis L1, la demande du PCO est
d'abord validée par son PCF (relance au PCF : test_circuit_renfort_pcf.py) ; les délais ci-dessous partent de la
transmission au module demandé. Depuis L4 (11/12), la demande transmise va au PCF du module demandé, qui décide et
envoie ses agents : c'est lui qui est relancé (circuit de PCF à PCF : test_circuit_pcf_a_pcf.py).

Feu de forêt à El Kseur : la Protection civile demande le module 2 (sécurité) et le module 3."""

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
from app.modules.renforts import relance
from app.modules.renforts.relance import RELANCES_MAX, RelanceRenfortService
from tests.conftest import auth, territoire_id
from tests.renfort_validation import demander_et_valider, envoyer_renfort, refuser_renfort

MISSION = [{"texte": "Fermez la route et déviez la circulation."}]
PCO_M2, PCF_M2, PCF_PC = "resp.m2.elkseur", "pcf.m2.elkseur", "pcf.elkseur"
# Listes des alertes sonores, côté front (sirène, bip).
ORSEC_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "domain" / "orsec.ts"


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _intervention(client, demo) -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Le feu avance vers les maisons du village.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
    })
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    pc = auth(demo("resp.m1.elkseur"))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=pc,
                      json={"signalement_id": sid, "agents": [_id(client, demo("agent.m1.elkseur"))]})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _demander(client, demo, iid, numero=2, urgence="immediat") -> int:
    with database.new_session() as s:
        module_id = s.scalar(select(Module.id).where(Module.numero == numero))
    res = demander_et_valider(client, demo("resp.m1.elkseur"), demo(PCF_PC), iid, {
        "renforts": [{"module_id": module_id, "missions": MISSION}], "urgence": urgence,
    })
    assert res.status_code == 200, res.text
    return next(a["id"] for a in res.json()["appuis"] if a["module"]["numero"] == numero)


def _depart(db, aid):
    db.expire_all()
    return _aware(db.get(DemandeAppui, aid).depart_le)


def _journal(db, aid, *actions):
    db.expire_all()
    rows = db.scalars(select(Journal).where(Journal.action.in_(actions)).order_by(Journal.id))
    return [j.action for j in rows if j.details.get("renfort") == aid]


def _desactiver(db, *emails, actif=False):
    for email in emails:
        db.scalar(select(User).where(User.email == f"{email}@cadm.dz")).actif = actif
    db.commit()


# ------------------------------------------------------------------ délais et relances


def test_renfort_immediat_relance_apres_5_minutes_une_fois_par_delai(client, demo, db):
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    service = RelanceRenfortService(db)

    assert service.rappeler(now=t0 + timedelta(minutes=4, seconds=59)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=5)) == [(aid, "relance")]
    # Une seule relance par délai.
    assert service.rappeler(now=t0 + timedelta(minutes=5, seconds=30)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=9, seconds=59)) == []

    relances = _notifs(client, demo(PCF_M2), "RELANCE_RENFORT")
    assert len(relances) == 1 and "Relance n° 1" in relances[0]["message"] and "IMMÉDIAT" in relances[0]["message"]
    # Le PCF du module demandé ne lit pas l'intervention de la Protection civile : la relance n'ouvre rien.
    assert relances[0]["objet_type"] is None
    assert _notifs(client, demo(PCO_M2), "RELANCE_RENFORT") == []
    appui = db.get(DemandeAppui, aid)
    assert appui.relances == 1 and _aware(appui.derniere_relance_le) == t0 + timedelta(minutes=5)
    assert appui.remontee_le is None
    assert _journal(db, aid, "RENFORT_RELANCE") == ["RENFORT_RELANCE"]
    # Pas encore de remontée.
    assert _notifs(client, demo(PCF_M2), "RENFORT_SANS_REPONSE") == []
    assert _notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE") == []
    # L'état est visible dans la demande (écran de la Protection civile et du module).
    recu = next(r for r in client.get("/api/demandes-renfort/a-decider", headers=auth(demo(PCF_M2))).json() if r["id"] == aid)
    assert recu["relances"] == 1 and recu["derniere_relance_le"] and recu["remontee_le"] is None


def test_autre_renfort_relance_apres_15_minutes(client, demo, db):
    aid = _demander(client, demo, _intervention(client, demo), numero=3, urgence="des_que_possible")
    t0 = _depart(db, aid)
    service = RelanceRenfortService(db)
    assert service.rappeler(now=t0 + timedelta(minutes=14)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=15)) == [(aid, "relance")]
    assert len(_notifs(client, demo("pcf.m3.elkseur"), "RELANCE_RENFORT")) == 1
    assert "IMMÉDIAT" not in _notifs(client, demo("pcf.m3.elkseur"), "RELANCE_RENFORT")[0]["message"]
    # Remontée au délai suivant (30 min), pas avant.
    assert service.rappeler(now=t0 + timedelta(minutes=29)) == []
    assert sorted(service.rappeler(now=t0 + timedelta(minutes=30))) == [(aid, "relance"), (aid, "remontee")]
    assert len(_notifs(client, demo("pcf.m3.elkseur"), "RENFORT_SANS_REPONSE")) == 1


def test_remontee_unique_aux_deux_pcf_au_delai_suivant(client, demo, db):
    iid = _intervention(client, demo)
    aid = _demander(client, demo, iid)
    t0 = _depart(db, aid)
    service = RelanceRenfortService(db)

    assert service.rappeler(now=t0 + timedelta(minutes=5)) == [(aid, "relance")]
    assert sorted(service.rappeler(now=t0 + timedelta(minutes=10))) == [(aid, "relance"), (aid, "remontee")]
    pcf_module = _notifs(client, demo(PCF_M2), "RENFORT_SANS_REPONSE")
    pcf_pc = _notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE")
    assert len(pcf_module) == 1 and len(pcf_pc) == 1
    assert "module 2" in pcf_pc[0]["message"] and "malgré 2 relance(s)" in pcf_pc[0]["message"]
    assert "reste adressée au PCF du module" in pcf_pc[0]["message"]
    # Le PCF de la Protection civile ouvre l'intervention ; celui du module ne la voit pas : sa notification n'ouvre rien.
    assert (pcf_pc[0]["objet_type"], pcf_pc[0]["objet_id"]) == ("intervention", iid)
    assert pcf_module[0]["objet_type"] is None
    # Les PCF des autres modules ne sont pas prévenus.
    assert _notifs(client, demo("pcf.m3.elkseur"), "RENFORT_SANS_REPONSE") == []

    # Une seule remontée ; les relances continuent au plus RELANCES_MAX fois.
    assert service.rappeler(now=t0 + timedelta(minutes=15)) == [(aid, "relance")]
    assert service.rappeler(now=t0 + timedelta(minutes=20)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=60)) == []
    assert len(_notifs(client, demo(PCF_M2), "RENFORT_SANS_REPONSE")) == 1
    assert len(_notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE")) == 1
    assert len(_notifs(client, demo(PCF_M2), "RELANCE_RENFORT")) == RELANCES_MAX
    assert _journal(db, aid, "RENFORT_RELANCE", "RENFORT_SANS_REPONSE") == [
        "RENFORT_RELANCE", "RENFORT_RELANCE", "RENFORT_SANS_REPONSE", "RENFORT_RELANCE",
    ]


def test_passage_tardif_relance_et_remontee_ensemble(client, demo, db):
    """La tâche n'est pas passée pendant 12 min : la relance et la remontée partent au même passage."""
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    assert sorted(RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=12))) == [
        (aid, "relance"), (aid, "remontee"),
    ]
    assert "malgré 1 relance(s)" in _notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE")[0]["message"]


# ------------------------------------------------------------------ réponses


def test_refus_porte_aux_deux_pcf(client, demo, db):
    iid = _intervention(client, demo)
    aid = _demander(client, demo, iid)
    motif = "Toutes nos patrouilles sont engagées sur un accident de la RN 26."
    # L4 : c'est le PCF du module 2 qui refuse ; il n'est pas prévenu de son propre refus.
    res = refuser_renfort(client, demo(PCF_M2), aid, "moyens_engages_ailleurs", motif)
    assert res.status_code == 200, res.text
    notes = _notifs(client, demo(PCF_PC), "RENFORT_REFUSE")
    assert len(notes) == 1 and motif in notes[0]["message"] and "module 2" in notes[0]["message"]
    assert _notifs(client, demo(PCF_M2), "RENFORT_REFUSE") == []
    assert _notifs(client, demo("pcf.m3.elkseur"), "RENFORT_REFUSE") == []
    # La Protection civile reçoit toujours la réponse du module (OC-11).
    assert any(motif in n["message"] for n in _notifs(client, demo("resp.m1.elkseur"), "RENFORT_REPONSE"))
    db.expire_all()
    refus = db.scalar(select(Journal).where(Journal.action == "RENFORT_REFUSE").order_by(Journal.id.desc()))
    assert refus.details["pcf"] == [_id(client, demo(PCF_PC))]
    # Une demande refusée n'est ni relancée ni remontée.
    t0 = _depart(db, aid)
    assert RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=30)) == []
    assert _notifs(client, demo(PCF_M2), "RELANCE_RENFORT") == []


def test_reponse_arrivee_entre_temps(client, demo, db):
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    service = RelanceRenfortService(db)
    assert service.rappeler(now=t0 + timedelta(minutes=5)) == [(aid, "relance")]
    res = envoyer_renfort(client, demo(PCF_M2), aid, [_id(client, demo("agent.m2.elkseur"))])
    assert res.status_code == 200, res.text
    db.expire_all()
    assert service.rappeler(now=t0 + timedelta(minutes=10)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=60)) == []
    assert len(_notifs(client, demo(PCF_M2), "RELANCE_RENFORT")) == 1
    # Accepté avant la remontée : pas de « sans réponse » ; le PCF de la Protection civile apprend l'envoi (L4).
    assert _notifs(client, demo(PCF_M2), "RENFORT_SANS_REPONSE") == []
    notes = _notifs(client, demo(PCF_PC), "RENFORT_REPONSE")
    assert len(notes) == 1 and "accepté par le PCF" in notes[0]["message"]


def test_acceptation_apres_remontee_annoncee_aux_pcf(client, demo, db):
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=10))
    assert len(_notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE")) == 1
    res = envoyer_renfort(client, demo(PCF_M2), aid, [_id(client, demo("agent.m2.elkseur"))])
    assert res.status_code == 200, res.text
    # Le PCF de la Protection civile l'apprend une fois ; le PCF du module, qui accepte, n'est pas prévenu.
    notes = _notifs(client, demo(PCF_PC), "RENFORT_REPONSE")
    assert len(notes) == 1 and "finalement accepté" in notes[0]["message"]
    assert _notifs(client, demo(PCF_M2), "RENFORT_REPONSE") == []


def test_intervention_close_plus_de_relance(client, demo, db):
    iid = _intervention(client, demo)
    aid = _demander(client, demo, iid)
    t0 = _depart(db, aid)
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(demo("resp.m1.elkseur"))).status_code == 200
    db.expire_all()
    assert db.get(DemandeAppui, aid).etat == "annulee"
    assert RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=30)) == []
    # Jamais signalé sans réponse : les PCF n'ont rien à apprendre de l'annulation.
    assert _notifs(client, demo(PCF_PC), "RENFORT_REPONSE") == []


def test_renfort_signale_puis_annule_annonce_aux_pcf(client, demo, db):
    iid = _intervention(client, demo)
    aid = _demander(client, demo, iid)
    t0 = _depart(db, aid)
    assert (aid, "remontee") in RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=10))
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(demo("resp.m1.elkseur"))).status_code == 200
    for compte in (PCF_M2, PCF_PC):
        notes = _notifs(client, demo(compte), "RENFORT_REPONSE")
        assert len(notes) == 1 and "Renfort annulé" in notes[0]["message"], compte
    db.expire_all()
    assert RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=60)) == []


# ------------------------------------------------------------------ envoi réel seulement


def test_rien_compte_sans_destinataire(client, demo, db):
    """L4 : plus aucun PCF du module 2 joignable (commune et wilaya) après la transmission : pas de relance comptée ;
    la remontée part quand même (elle dit que le responsable n'a pas pu être relancé). Sans aucun PCF joignable, rien
    n'est noté, et on réessaie au passage suivant."""
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    service = RelanceRenfortService(db)
    _desactiver(db, PCF_M2, "directeur.m2")
    assert service.rappeler(now=t0 + timedelta(minutes=5)) == []
    assert db.get(DemandeAppui, aid).relances == 0 and db.get(DemandeAppui, aid).derniere_relance_le is None

    _desactiver(db, PCF_PC, "directeur.m1")
    assert service.rappeler(now=t0 + timedelta(minutes=10)) == []
    assert db.get(DemandeAppui, aid).remontee_le is None
    assert _journal(db, aid, "RENFORT_RELANCE", "RENFORT_SANS_REPONSE") == []

    _desactiver(db, PCF_PC, actif=True)
    assert service.rappeler(now=t0 + timedelta(minutes=11)) == [(aid, "remontee")]
    note = _notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE")
    assert len(note) == 1 and "n'a pas pu être relancé" in note[0]["message"]
    assert _journal(db, aid, "RENFORT_RELANCE", "RENFORT_SANS_REPONSE") == ["RENFORT_SANS_REPONSE"]


def test_reponse_pendant_la_tache_aucune_relance(client, demo, db, monkeypatch):
    """La demande est acceptée (L4 : par le PCF du module) pendant que la tâche la traite : la mise à jour
    conditionnelle échoue, rien ne part ni n'est compté."""
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    original = relance.RelanceRenfortService.pcf_du_module
    appels = []

    def pendant_la_tache(self, *args, **kwargs):
        appels.append(1)
        with database.new_session() as autre:
            autre.get(DemandeAppui, aid).etat = "acceptee"
            autre.commit()
        return original(self, *args, **kwargs)

    monkeypatch.setattr(relance.RelanceRenfortService, "pcf_du_module", pendant_la_tache)
    assert RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=5)) == []
    assert appels == [1]  # la demande a bien été lue sans réponse, puis acceptée avant la mise à jour
    db.expire_all()
    assert db.get(DemandeAppui, aid).relances == 0
    assert _notifs(client, demo(PCF_M2), "RELANCE_RENFORT") == []
    assert _journal(db, aid, "RENFORT_RELANCE") == []


def test_deux_planificateurs_une_seule_relance(client, demo, db):
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    with database.new_session() as autre:
        assert RelanceRenfortService(autre).rappeler(now=t0 + timedelta(minutes=10)) != []
    # Le second planificateur a lu la demande avant la mise à jour du premier.
    assert RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=10)) == []
    assert len(_notifs(client, demo(PCF_M2), "RELANCE_RENFORT")) == 1
    assert len(_notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE")) == 1


def _remontee_par_la_tache(aid, t0):
    """La tâche périodique, dans sa propre session, signale le renfort sans réponse et valide."""
    with database.new_session() as autre:
        assert (aid, "remontee") in RelanceRenfortService(autre).rappeler(now=t0 + timedelta(minutes=10))


def test_acceptation_pendant_la_remontee_annoncee_aux_pcf(client, demo, db, monkeypatch):
    """Course : le PCF du module ouvre l'acceptation (la demande est chargée sans remontée), la tâche signale alors le
    renfort sans réponse aux PCF, puis l'acceptation se poursuit. Le PCF de la Protection civile doit apprendre que le
    renfort est accepté (une seule fois)."""
    from app.modules.renforts.service import RenfortService

    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    original = RenfortService._a_decider
    appels = []

    def pendant_l_acceptation(self, renfort_id, user):
        appui = original(self, renfort_id, user)
        assert appui.remontee_le is None  # lu avant la remontée
        appels.append(1)
        _remontee_par_la_tache(aid, t0)
        return appui

    monkeypatch.setattr(RenfortService, "_a_decider", pendant_l_acceptation)
    res = envoyer_renfort(client, demo(PCF_M2), aid, [_id(client, demo("agent.m2.elkseur"))])
    assert res.status_code == 200, res.text
    assert appels == [1]
    for compte in (PCF_M2, PCF_PC):
        assert len(_notifs(client, demo(compte), "RENFORT_SANS_REPONSE")) == 1, compte
    notes = _notifs(client, demo(PCF_PC), "RENFORT_REPONSE")
    assert len(notes) == 1 and "finalement accepté" in notes[0]["message"]
    db.expire_all()
    appui = db.get(DemandeAppui, aid)
    assert appui.etat == "acceptee" and appui.remontee_le is not None


def test_cloture_pendant_la_remontee_annoncee_aux_pcf(client, demo, db, monkeypatch):
    """Même course à la clôture : les renforts de l'intervention sont chargés avant la remontée validée par la tâche ;
    les PCF doivent quand même apprendre que le renfort est annulé."""
    from app.modules.interventions.service import InterventionService

    iid = _intervention(client, demo)
    aid = _demander(client, demo, iid)
    t0 = _depart(db, aid)
    original = InterventionService._retour_experience
    appels = []

    def pendant_la_cloture(self, intervention, avis, commentaire):
        original(self, intervention, avis, commentaire)  # charge `intervention.appuis`
        appui = next(a for a in intervention.appuis if a.id == aid)
        assert appui.remontee_le is None
        appels.append(1)
        _remontee_par_la_tache(aid, t0)

    monkeypatch.setattr(InterventionService, "_retour_experience", pendant_la_cloture)
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(demo("resp.m1.elkseur"))).status_code == 200
    assert appels == [1]
    for compte in (PCF_M2, PCF_PC):
        assert len(_notifs(client, demo(compte), "RENFORT_SANS_REPONSE")) == 1, compte
        notes = _notifs(client, demo(compte), "RENFORT_REPONSE")
        assert len(notes) == 1 and "Renfort annulé" in notes[0]["message"], compte
    db.expire_all()
    assert db.get(DemandeAppui, aid).etat == "annulee"


# ------------------------------------------------------------------ alertes sonores côté front


@pytest.mark.skipif(not ORSEC_TS.exists(), reason="front absent")
def test_relances_et_remontees_sonnent_cote_front():
    """Une relance doit réveiller le PCO qui n'a pas réagi à la sirène de la demande : sirène, comme la demande de
    renfort immédiat (option la plus stricte). Remontée et refus : bip chez les PCF."""
    texte = ORSEC_TS.read_text(encoding="utf-8")

    def liste(nom):
        bloc = re.search(rf"export const {nom} = \[(.*?)\];", texte, re.S)
        assert bloc, nom
        return set(re.findall(r'"([A-Z_]+)"', bloc.group(1)))

    sirene, bip = liste("EVENEMENTS_SIRENE"), liste("EVENEMENTS_BIP")
    assert "RELANCE_RENFORT" in sirene
    assert {"RENFORT_SANS_REPONSE", "RENFORT_REFUSE"} <= bip
    assert not {"RELANCE_RENFORT", "RENFORT_SANS_REPONSE", "RENFORT_REFUSE"} & (sirene & bip)


# ------------------------------------------------------------------ circuit de l'OC-11 inchangé


def test_circuit_de_pcf_a_pcf(client, demo, db):
    """L4 (11/12) : la demande transmise va au PCF du module demandé, qui décide ; ni le PCO de ce module ni le PCF de
    la Protection civile ne reçoivent la demande ou sa relance, et ils ne peuvent pas y répondre à sa place."""
    aid = _demander(client, demo, _intervention(client, demo))
    t0 = _depart(db, aid)
    RelanceRenfortService(db).rappeler(now=t0 + timedelta(minutes=10))
    for compte in (PCO_M2, PCF_PC):
        token = demo(compte)
        for evenement in ("DEMANDE_APPUI", "RENFORT_IMMEDIAT", "RELANCE_RENFORT", "RENFORT_A_DECIDER"):
            assert _notifs(client, token, evenement) == [], (compte, evenement)
        assert client.get("/api/demandes-renfort/recus", headers=auth(token)).json() == []
        assert client.post(f"/api/demandes-renfort/{aid}/refuser", headers=auth(token),
                           json={"motif": "Je refuse à la place du PCF."}).status_code in (403, 404, 409)
    assert [r["id"] for r in client.get("/api/demandes-renfort/a-decider", headers=auth(demo(PCF_M2))).json()] == [aid]
    db.expire_all()
    assert db.get(DemandeAppui, aid).etat == "envoyee"
    # La relance ne va qu'au PCF du module demandé, pas à la Protection civile ni à un autre module.
    assert len(_notifs(client, demo(PCF_M2), "RELANCE_RENFORT")) == 1
    assert _notifs(client, demo("resp.m1.elkseur"), "RELANCE_RENFORT") == []
    assert _notifs(client, demo("pcf.m3.elkseur"), "RELANCE_RENFORT") == []


# ------------------------------------------------------------------ réglage par l'administrateur


def test_delais_reglables_par_l_administrateur(client, demo, db, admin_token):
    params = client.get("/api/admin/parametres", headers=auth(admin_token)).json()
    assert (params["relance_renfort_immediat_minutes"], params["relance_renfort_minutes"]) == (5, 15)
    for valeurs in ({"relance_renfort_immediat_minutes": 0}, {"relance_renfort_minutes": 241}):
        assert client.patch("/api/admin/parametres", headers=auth(admin_token), json=valeurs).status_code == 422
    assert client.patch("/api/admin/parametres", headers=auth(demo("pcf.elkseur")),
                        json={"relance_renfort_immediat_minutes": 1}).status_code == 403
    res = client.patch("/api/admin/parametres", headers=auth(admin_token),
                       json={"relance_renfort_immediat_minutes": 2, "relance_renfort_minutes": 20})
    assert res.status_code == 200 and res.json()["relance_renfort_immediat_minutes"] == 2
    assert res.json()["point_situation_minutes"] == 30 and res.json()["delai_relance_minutes"] == 15

    iid = _intervention(client, demo)
    immediat = _demander(client, demo, iid)
    autre = _demander(client, demo, iid, numero=3, urgence="des_que_possible")
    t0 = _depart(db, immediat)
    service = RelanceRenfortService(db)
    assert service.rappeler(now=t0 + timedelta(minutes=2)) == [(immediat, "relance")]
    assert sorted(service.rappeler(now=t0 + timedelta(minutes=20, seconds=5))) == [
        (immediat, "relance"), (immediat, "remontee"), (autre, "relance"),
    ]
