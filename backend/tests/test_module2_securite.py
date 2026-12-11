"""OC-12 C5 (D31) : le module 2 « Sécurité et ordre public » associé à chaque alerte confirmée, fil d'échange avec le
PCO de la Protection civile et périmètre de sécurité partagé (choix de l'application, BF45). Depuis l'élargissement
à tous les modules engagés, voir aussi `test_coordination_intervention.py`."""

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select, update

from app.core import database
from app.core.access.permissions import RoleCode
from app.core.database import Base
from app.modules.auth.models import User
from app.modules.coordination_securite.association import associer_module_securite, coordination_de
from app.modules.coordination_securite.models import CoordinationSecurite, MessageSecurite
from app.modules.interventions.service import InterventionService
from app.modules.journal.models import Journal
from app.modules.organismes.models import ModuleParType
from app.modules.organismes.repository import ModuleRepository
from app.modules.signalements.models import Routage, Signalement
from tests.conftest import auth, territoire_id
from tests.renfort_validation import envoyer_renfort, renforts_a_decider, valider_renforts

URL = "/api/interventions/securite"
PC, M2 = "resp.m1.elkseur", "resp.m2.elkseur"
# PCF des modules 1 et 2 (commune et wilaya) et autorités du territoire : lecteurs possibles de la coordination.
LECTEURS = ("pcf.elkseur", "pcf.m2.elkseur", "directeur.m1", "directeur.m2", "apc.elkseur", "wali", "ministre")


def _signaler(client, demo, commune="El Kseur", lat="36.68", lng="4.85", categorie="incendie_foret") -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": categorie, "description": "Le feu avance vers les maisons du village.",
        "commune_id": str(territoire_id(client, citoyen, commune)), "latitude": lat, "longitude": lng,
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _confirmer(client, demo, sid, compte=PC):
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(compte)), json={"gravite": 3})
    assert res.status_code == 200, res.text
    return res.json()


def _notifs(client, token, evenement=None) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token)).json()
    return [n for n in rows if evenement is None or n["evenement"] == evenement]


def _agent_id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _journal(action: str, sid: int) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action, Journal.objet_id == sid)))


def _message(client, demo, sid, compte, texte="Bouclez le carrefour de la RN26."):
    return client.post(f"{URL}/{sid}/messages", headers=auth(demo(compte)), json={"texte": texte})


def _lancer(client, demo, sid) -> int:
    """La Protection civile d'El Kseur part sur l'alerte."""
    res = client.post("/api/interventions", headers=auth(demo(PC)),
                      json={"signalement_id": sid, "agents": [_agent_id(client, demo("agent.m1.elkseur"))]})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _renfort_m2(client, demo, iid) -> int:
    """La Protection civile demande un renfort au module 2, qui l'accepte (OC-11) : intervention du module 2."""
    with database.new_session() as db:
        m2 = ModuleRepository(db).by_numero(2).id
    res = client.post(f"/api/interventions/{iid}/renforts", headers=auth(demo(PC)),
                      json={"renforts": [{"module_id": m2, "missions": [{"texte": "Fermez la route."}]}]})
    assert res.status_code == 200, res.text
    valider_renforts(client, demo("pcf.elkseur"), iid)  # L1 : le PCF de la Protection civile valide
    agent = _agent_id(client, demo("agent.m2.elkseur"))
    recus = client.get("/api/demandes-renfort/recus", headers=auth(demo(M2))).json()
    if recus:
        # Repli (aucun PCF du module 2 joignable) : son PCO répond, comme dans l'OC-11.
        res = client.post(f"/api/demandes-renfort/{recus[0]['id']}/accepter", headers=auth(demo(M2)),
                          json={"agents": [agent]})
    else:
        # L4 : le PCF du module 2 accepte en envoyant ses agents.
        pcf = demo("pcf.m2.elkseur")
        res = envoyer_renfort(client, pcf, renforts_a_decider(client, pcf)[0]["id"], [agent])
    assert res.status_code == 200, res.text
    return res.json()["intervention_renfort_id"]


def _interventions_vues(client, token, sid) -> list[int]:
    """Interventions de l'alerte que la règle existante montre au compte (`GET /api/interventions`)."""
    res = client.get("/api/interventions", headers=auth(token))
    assert res.status_code == 200, res.text
    return sorted(i["id"] for i in res.json() if i["signalement"]["id"] == sid)


def _lit(client, demo, compte, sid) -> bool:
    """Le compte lit-il la coordination ? Le détail et la liste doivent dire la même chose ; jamais d'écriture."""
    token = demo(compte)
    detail = client.get(f"{URL}/{sid}", headers=auth(token))
    assert detail.status_code in (200, 404), (compte, detail.text)
    liste = [r["signalement"]["id"] for r in client.get(URL, headers=auth(token)).json()]
    assert (detail.status_code == 200) == (sid in liste), compte
    if detail.status_code == 200:
        assert (detail.json()["mon_role"], detail.json()["peut_ecrire"]) == ("lecture", False), compte
    return detail.status_code == 200


# ------------------------------------------------------------------ 1. association à la confirmation


def test_module2_is_associated_once_when_civil_protection_confirms(client, demo):
    sid = _signaler(client, demo)
    # Avant la confirmation : rien à coordonner.
    assert client.get(f"{URL}/{sid}", headers=auth(demo(PC))).status_code == 404
    confirme = _confirmer(client, demo, sid)
    assert 2 in confirme["modules_alertes"]

    with database.new_session() as db:
        coordinations = list(db.scalars(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == sid)))
        routages_m2 = list(db.scalars(select(Routage).join(Routage.module).where(
            Routage.signalement_id == sid, Routage.module.has(numero=2))))
    assert len(coordinations) == 1
    # Le module 2 est dans la case « Intervention » des feux : un seul routage, une seule notification.
    assert [r.motif for r in routages_m2] == ["confirmation"]
    notifs = _notifs(client, demo(M2))
    assert [n["evenement"] for n in notifs] == ["ALERTE_CONFIRMEE"]
    assert _notifs(client, demo(M2), "MODULE_SECURITE_ASSOCIE") == []
    entree = _journal("MODULE_SECURITE_ASSOCIE", sid)
    assert len(entree) == 1 and entree[0].details["deja_alerte"] is True

    detail = client.get(f"{URL}/{sid}", headers=auth(demo(M2)))
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert (body["mon_role"], body["peut_ecrire"], body["peut_definir_perimetre"]) == ("securite", True, False)
    assert body["module_securite"]["numero"] == 2 and body["associe_le"] is not None
    assert [p["nom_complet"] for p in body["pco_securite"]] == ["PCO module 2 — El Kseur (démo)"]
    assert [p["nom_complet"] for p in body["pco_secours"]] == ["PCO module 1 — El Kseur (démo)"]
    assert body["perimetre"] is None and body["fil"] == []
    # Pas l'identité du citoyen dans la coordination.
    assert "auteur" not in body["signalement"] and "telephone" not in str(body)

    # Une seconde association ne crée rien de plus.
    with database.new_session() as db:
        signalement = db.get(Signalement, sid)
        assert associer_module_securite(db, signalement).id == coordinations[0].id
        db.commit()
        assert len(list(db.scalars(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == sid)))) == 1
    assert len(_notifs(client, demo(M2))) == 1


def test_module2_outside_the_intervention_box_is_still_associated_and_notified_once(client, demo, db):
    """Si la table « type → modules » ne prévoyait pas le module 2, il serait quand même associé (et prévenu une fois)."""
    modules = ModuleRepository(db)
    db.execute(delete(ModuleParType).where(
        ModuleParType.type_code == "C4", ModuleParType.etape == "urgence",
        ModuleParType.module_id == modules.by_numero(2).id,
    ))
    db.commit()
    sid = _signaler(client, demo)
    confirme = _confirmer(client, demo, sid)
    assert 2 in confirme["modules_alertes"]
    notifs = _notifs(client, demo(M2))
    assert [n["evenement"] for n in notifs] == ["MODULE_SECURITE_ASSOCIE"]
    assert notifs[0]["objet_type"] == "signalement" and notifs[0]["objet_id"] == sid
    with database.new_session() as session:
        motifs = [r.motif for r in session.scalars(select(Routage).where(
            Routage.signalement_id == sid, Routage.module_id == modules.by_numero(2).id))]
    assert motifs == ["securite"]
    # Le module 2 voit l'alerte dans ses alertes, mais ne part pas seul (circuit de l'OC-11 inchangé).
    assert sid in [s["id"] for s in client.get("/api/module/alertes", headers=auth(demo(M2))).json()]
    res = client.post("/api/interventions", headers=auth(demo(M2)),
                      json={"signalement_id": sid, "agents": [_agent_id(client, demo("agent.m2.elkseur"))]})
    assert res.status_code == 409 and "renfort" in res.json()["detail"]


def test_no_association_when_the_alert_is_rejected(client, demo):
    sid = _signaler(client, demo)
    res = client.post(f"/api/signalements/{sid}/rejeter", headers=auth(demo(PC)), json={"motif": "Simple barbecue."})
    assert res.status_code == 200
    with database.new_session() as db:
        assert db.scalar(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == sid)) is None
    assert _notifs(client, demo(M2)) == []
    assert _journal("MODULE_SECURITE_ASSOCIE", sid) == []
    assert client.get(f"{URL}/{sid}", headers=auth(demo(PC))).status_code == 404
    assert _message(client, demo, sid, PC).status_code == 404


def test_commune_without_module2_falls_back_to_the_nearest_pco_of_the_wilaya(client, demo):
    """Commune B (test) n'a pas de PCO du module 2 : celui de la commune A, la plus proche, est associé."""
    sid = _signaler(client, demo, commune="Commune B (test)", lat="36.50", lng="4.99")
    _confirmer(client, demo, sid, compte="resp.m1.b")
    m2a = demo("resp.m2.a")
    body = client.get(f"{URL}/{sid}", headers=auth(m2a)).json()
    assert body["mon_role"] == "securite"
    assert [p["nom_complet"] for p in body["pco_securite"]] == ["Responsable module 2 — Commune A (test)"]
    # Les PCO du module 2 d'El Kseur, plus loin, ne sont pas associés.
    assert client.get(f"{URL}/{sid}", headers=auth(demo(M2))).status_code == 404
    assert _message(client, demo, sid, "resp.m1.b", "Le carrefour nord est bloqué.").status_code == 201
    assert len(_notifs(client, m2a, "MESSAGE_SECURITE")) == 1
    assert _message(client, demo, sid, "resp.m2.a", "Bien reçu, une patrouille part.").status_code == 201
    assert len(_notifs(client, demo("resp.m1.b"), "MESSAGE_SECURITE")) == 1


def test_without_any_module2_pco_the_coordination_exists_and_the_gap_is_logged(client, demo, db):
    m2 = ModuleRepository(db).by_numero(2)
    db.execute(update(User).where(User.module_id == m2.id, User.role_code == RoleCode.RESPONSABLE_MODULE).values(actif=False))
    db.commit()
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    entree = _journal("MODULE_SECURITE_ASSOCIE", sid)
    assert len(entree) == 1 and entree[0].details["sans_responsable"] is True
    body = client.get(f"{URL}/{sid}", headers=auth(demo(PC))).json()
    assert body["pco_securite"] == [] and body["module_securite"]["numero"] == 2
    # La Protection civile pose quand même le périmètre ; personne à prévenir.
    assert client.put(f"{URL}/{sid}/perimetre", headers=auth(demo(PC)), json={"rayon_m": 200}).status_code == 200


# ------------------------------------------------------------------ 2. fil d'échange


def test_exchange_thread_both_ways_with_notifications(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    res = _message(client, demo, sid, PC, "Bouclez le carrefour de la RN26,\nles engins arrivent par le nord.  ")
    assert res.status_code == 201, res.text
    assert res.json()["fil"][0]["texte"] == "Bouclez le carrefour de la RN26,\nles engins arrivent par le nord."
    notif = _notifs(client, demo(M2), "MESSAGE_SECURITE")
    assert len(notif) == 1 and notif[0]["objet_id"] == sid and "RN26" in notif[0]["message"]
    assert _notifs(client, demo(PC), "MESSAGE_SECURITE") == []  # l'auteur n'est pas prévenu de son propre message

    res = _message(client, demo, sid, M2, "Carrefour bouclé, deux patrouilles sur place.")
    assert res.status_code == 201
    fil = res.json()["fil"]
    assert [(m["cote"], m["auteur"]["nom_complet"]) for m in fil] == [
        ("secours", "PCO module 1 — El Kseur (démo)"), ("securite", "PCO module 2 — El Kseur (démo)"),
    ]
    assert fil[1]["cote_libelle"].startswith("PCO du module 2")
    assert len(_notifs(client, demo(PC), "MESSAGE_SECURITE")) == 1
    assert len(_notifs(client, demo(M2), "MESSAGE_SECURITE")) == 1
    # Fil commun : les autres modules engagés (case « Intervention » des feux, dont le module 3) reçoivent les deux
    # messages ; un module non engagé (le 5 pour les feux) ne reçoit rien.
    assert len(_notifs(client, demo("resp.m3.elkseur"), "MESSAGE_SECURITE")) == 2
    assert _notifs(client, demo("resp.m5.elkseur"), "MESSAGE_SECURITE") == []

    resume = client.get(URL, headers=auth(demo(M2))).json()
    assert [(r["signalement"]["id"], r["messages"]) for r in resume] == [(sid, 2)]
    # Le journal garde le fait, pas le texte.
    entrees = _journal("MESSAGE_SECURITE", sid)
    assert len(entrees) == 2 and all("texte" not in e.details and "RN26" not in str(e.details) for e in entrees)
    with database.new_session() as db:
        assert db.scalar(select(MessageSecurite).where(MessageSecurite.cote == "securite")).texte.startswith("Carrefour")


def test_message_text_is_checked_by_the_server(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    assert _message(client, demo, sid, PC, "").status_code == 422
    assert _message(client, demo, sid, PC, "   \n  ").status_code == 422
    assert _message(client, demo, sid, PC, "x" * 1001).status_code == 422
    assert client.post(f"{URL}/{sid}/messages", headers=auth(demo(PC)), json={}).status_code == 422
    assert _message(client, demo, sid, PC, "x" * 1000).status_code == 201


# ------------------------------------------------------------------ 3. droits


def test_other_modules_communes_and_roles_are_refused(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    # Modules non engagés sur un feu de forêt (5, 6 : hors de la case « Intervention » du type), autres communes, PCF
    # d'un module sans intervention : rien.
    for compte in ("resp.m5.elkseur", "resp.m6.elkseur", "resp.m2.bejaia", "resp.m1.bejaia", "directeur.m3", "pcf.m3.elkseur"):
        assert client.get(f"{URL}/{sid}", headers=auth(demo(compte))).status_code == 404, compte
    for compte in ("resp.m5.elkseur", "resp.m2.bejaia", "resp.m1.bejaia"):
        assert _message(client, demo, sid, compte).status_code == 404, compte
        assert client.put(f"{URL}/{sid}/perimetre", headers=auth(demo(compte)), json={"rayon_m": 300}).status_code == 404
    assert client.get(URL, headers=auth(demo("resp.m5.elkseur"))).json() == []
    # Un module engagé (le 3, dans la case du type) prend part au fil, mais ne pose pas le périmètre.
    assert client.put(f"{URL}/{sid}/perimetre", headers=auth(demo("resp.m3.elkseur")), json={"rayon_m": 300}).status_code == 403
    # Citoyen et secrétaire général : pas la permission.
    assert client.get(f"{URL}/{sid}", headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert client.get(f"{URL}/{sid}", headers=auth(demo("sg.elkseur"))).status_code == 403
    # PCF des modules 1 et 2 et autorité du territoire : rien tant qu'aucune intervention ne leur est montrée.
    for compte in LECTEURS:
        assert client.get(f"{URL}/{sid}", headers=auth(demo(compte))).status_code == 404, compte
        assert client.get(URL, headers=auth(demo(compte))).json() == [], compte
    # La Protection civile part : son PCF et l'autorité du territoire voient l'intervention ; lecture seule.
    _lancer(client, demo, sid)
    for compte in ("pcf.elkseur", "directeur.m1", "apc.elkseur", "wali"):
        res = client.get(f"{URL}/{sid}", headers=auth(demo(compte)))
        assert res.status_code == 200 and res.json()["mon_role"] == "lecture", compte
        assert res.json()["peut_ecrire"] is False
        assert _message(client, demo, sid, compte).status_code == 403, compte
    assert client.get(f"{URL}/{sid}", headers=auth(demo("apc.bejaia"))).status_code == 404
    assert [r["signalement"]["id"] for r in client.get(URL, headers=auth(demo("apc.elkseur"))).json()] == [sid]
    # Le périmètre est réservé à la Protection civile.
    res = client.put(f"{URL}/{sid}/perimetre", headers=auth(demo(M2)), json={"rayon_m": 300})
    assert res.status_code == 403 and "Protection civile" in res.json()["detail"]


def test_pcf_and_authorities_read_only_when_the_intervention_rules_already_show_them_the_situation(client, demo):
    """La coordination est d'abord un échange entre les deux PCO. Un PCF ou une autorité ne la lit que si la règle des
    interventions (`InterventionService.list_for`) lui montre déjà une intervention sur l'alerte."""
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    assert _message(client, demo, sid, PC, "Le feu longe la RN26.").status_code == 201
    # Alerte seulement confirmée : ni le signalement ni une intervention ne leur sont montrés ; la coordination non plus.
    for compte in LECTEURS:
        token = demo(compte)
        assert client.get(f"/api/signalements/{sid}", headers=auth(token)).status_code == 404, compte
        assert _interventions_vues(client, token, sid) == [], compte
        assert not _lit(client, demo, compte, sid), compte
    # Les deux PCO lisent et écrivent toujours.
    assert _message(client, demo, sid, M2, "Bien reçu, une patrouille part.").status_code == 201
    assert client.put(f"{URL}/{sid}/perimetre", headers=auth(demo(PC)), json={"rayon_m": 300}).status_code == 200

    # La Protection civile part : son PCF (commune, wilaya) et les autorités voient l'intervention, donc la coordination
    # (fil compris) ; le PCF du module 2 ne voit pas une intervention du module 1 : toujours rien pour lui.
    iid = _lancer(client, demo, sid)
    attendu = {"pcf.elkseur": True, "directeur.m1": True, "apc.elkseur": True, "wali": True, "ministre": True,
               "pcf.m2.elkseur": False, "directeur.m2": False}
    for compte, lit in attendu.items():
        assert (_interventions_vues(client, demo(compte), sid) == [iid]) is lit, compte
        assert _lit(client, demo, compte, sid) is lit, compte
    body = client.get(f"{URL}/{sid}", headers=auth(demo("apc.elkseur"))).json()
    assert [m["texte"] for m in body["fil"]] == ["Le feu longe la RN26.", "Bien reçu, une patrouille part."]
    assert [i["id"] for i in body["interventions"]] == [iid] and body["perimetre"]["rayon_m"] == 300
    assert not _lit(client, demo, "apc.bejaia", sid)
    # Hors de contrôle : le PCF de la Protection civile, saisi, lit toujours ; rien de plus pour le module 2.
    res = client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(demo(PC)), json={"motif": "Le feu gagne."})
    assert res.status_code == 200, res.text
    assert _lit(client, demo, "pcf.elkseur", sid)
    assert not _lit(client, demo, "pcf.m2.elkseur", sid) and not _lit(client, demo, "directeur.m2", sid)

    # Le module 2 part en renfort : son PCF voit son intervention, donc la coordination, mais pas celle du module 1.
    iid2 = _renfort_m2(client, demo, iid)
    for compte in ("pcf.m2.elkseur", "directeur.m2"):
        assert _interventions_vues(client, demo(compte), sid) == [iid2], compte
        assert _lit(client, demo, compte, sid), compte
        assert [i["id"] for i in client.get(f"{URL}/{sid}", headers=auth(demo(compte))).json()["interventions"]] == [iid2]
    # Le PCF de la Protection civile ne voit pas l'intervention du module 2 (elle ne lui est pas remontée).
    assert _interventions_vues(client, demo("pcf.elkseur"), sid) == [iid]
    assert [i["id"] for i in client.get(f"{URL}/{sid}", headers=auth(demo("pcf.elkseur"))).json()["interventions"]] == [iid]
    # L'autorité voit les deux ; les deux PCO aussi, et ils écrivent toujours.
    for compte in ("apc.elkseur", PC, M2):
        detail = client.get(f"{URL}/{sid}", headers=auth(demo(compte))).json()
        assert sorted(i["id"] for i in detail["interventions"]) == sorted([iid, iid2]), compte
    assert _message(client, demo, sid, PC, "Le barrage nord tient ?").status_code == 201
    assert _message(client, demo, sid, M2, "Oui.").status_code == 201
    for compte in LECTEURS:
        assert _message(client, demo, sid, compte).status_code == 403, compte


def test_module2_intervention_escalated_to_the_civil_protection_pcf_becomes_visible_to_him(client, demo, db):
    """Sans PCF du module 2, sa situation hors de contrôle remonte au PCF de la Protection civile (`pcf_de`,
    `pcf_saisi_le`) : la coordination lui montre alors cette intervention, comme `GET /api/interventions`, pas avant."""
    m2 = ModuleRepository(db).by_numero(2)
    db.execute(update(User).where(User.module_id == m2.id, User.role_code == RoleCode.DIRECTEUR_MODULE).values(actif=False))
    db.commit()
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    iid = _lancer(client, demo, sid)
    iid2 = _renfort_m2(client, demo, iid)
    pcf = demo("pcf.elkseur")

    def vues_dans_la_coordination() -> list[int]:
        return sorted(i["id"] for i in client.get(f"{URL}/{sid}", headers=auth(pcf)).json()["interventions"])

    assert _interventions_vues(client, pcf, sid) == vues_dans_la_coordination() == [iid]
    res = client.post(f"/api/interventions/{iid2}/hors-controle", headers=auth(demo(M2)),
                      json={"motif": "La foule force le barrage."})
    assert res.status_code == 200, res.text
    assert _interventions_vues(client, pcf, sid) == vues_dans_la_coordination() == sorted([iid, iid2])


def test_what_a_reader_already_sees_is_computed_once_per_request(client, demo, monkeypatch):
    """Le détail lu par un PCF ou une autorité s'appuie deux fois sur la règle des interventions (son rôle, puis les
    interventions qu'on lui montre) : elle n'est calculée qu'une fois par requête. Un PCO n'en a pas besoin."""
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    iid = _lancer(client, demo, sid)
    iid2 = _renfort_m2(client, demo, iid)
    comptes = ("pcf.elkseur", "directeur.m1", "pcf.m2.elkseur", "apc.elkseur", "wali", "ministre", "apc.bejaia", PC, M2)
    tokens = {compte: demo(compte) for compte in comptes}
    appels: list[int] = []
    list_for = InterventionService.list_for

    def compter(self, user, *args, **kwargs):
        appels.append(user.id)
        return list_for(self, user, *args, **kwargs)

    monkeypatch.setattr(InterventionService, "list_for", compter)

    def detail(compte):
        appels.clear()
        return client.get(f"{URL}/{sid}", headers=auth(tokens[compte]))

    attendu = {"pcf.elkseur": [iid], "directeur.m1": [iid], "pcf.m2.elkseur": [iid2],
               "apc.elkseur": sorted([iid, iid2]), "wali": sorted([iid, iid2]), "ministre": sorted([iid, iid2])}
    for compte, vues in attendu.items():
        res = detail(compte)
        assert res.status_code == 200 and res.json()["mon_role"] == "lecture", compte
        assert sorted(i["id"] for i in res.json()["interventions"]) == vues, compte
        assert len(appels) == 1, (compte, appels)
    # Lecteur à qui rien n'est montré : un seul calcul aussi, puis 404.
    assert detail("apc.bejaia").status_code == 404 and len(appels) == 1
    # Les deux PCO prennent part à la coordination : la règle des interventions n'est pas consultée.
    for compte in (PC, M2):
        res = detail(compte)
        assert res.status_code == 200 and sorted(i["id"] for i in res.json()["interventions"]) == sorted([iid, iid2])
        assert appels == [], compte
    # La liste : un seul calcul pour un lecteur.
    appels.clear()
    assert [r["signalement"]["id"] for r in client.get(URL, headers=auth(tokens["wali"])).json()] == [sid]
    assert len(appels) == 1


def test_list_route_is_not_taken_for_an_intervention_id(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    res = client.get(URL, headers=auth(demo(PC)))
    assert res.status_code == 200 and [r["signalement"]["id"] for r in res.json()] == [sid]
    assert res.json()[0]["mon_role"] == "secours" and res.json()[0]["peut_definir_perimetre"] is True


# ------------------------------------------------------------------ 4. périmètre partagé


def test_perimeter_set_and_changed_by_civil_protection_notifies_module2(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    pc = auth(demo(PC))
    res = client.put(f"{URL}/{sid}/perimetre", headers=pc, json={"rayon_m": 300, "consigne": "Aucun véhicule civil."})
    assert res.status_code == 200, res.text
    perimetre = res.json()["perimetre"]
    # Centre par défaut : le lieu du signalement (comme pour les renforts).
    assert (perimetre["lat"], perimetre["lng"], perimetre["rayon_m"]) == (36.68, 4.85, 300)
    assert perimetre["consigne"] == "Aucun véhicule civil."
    assert perimetre["maj_par"]["nom_complet"] == "PCO module 1 — El Kseur (démo)"
    notif = _notifs(client, demo(M2), "PERIMETRE_SECURITE")
    assert len(notif) == 1 and "défini" in notif[0]["message"] and "300 m" in notif[0]["message"]

    res = client.put(f"{URL}/{sid}/perimetre", headers=pc, json={"rayon_m": 800, "lat": 36.69, "lng": 4.86})
    assert res.status_code == 200
    assert res.json()["perimetre"] | {"maj_le": None, "maj_par": None} == {
        "lat": 36.69, "lng": 4.86, "rayon_m": 800, "consigne": None, "maj_le": None, "maj_par": None,
    }
    notif = _notifs(client, demo(M2), "PERIMETRE_SECURITE")
    assert len(notif) == 2 and "modifié" in notif[0]["message"] and "800 m" in notif[0]["message"]
    # Le module 2 lit le périmètre.
    assert client.get(f"{URL}/{sid}", headers=auth(demo(M2))).json()["perimetre"]["rayon_m"] == 800
    # Même périmètre renvoyé : personne n'est dérangé une seconde fois.
    assert client.put(f"{URL}/{sid}/perimetre", headers=pc, json={"rayon_m": 800, "lat": 36.69, "lng": 4.86}).status_code == 200
    assert len(_notifs(client, demo(M2), "PERIMETRE_SECURITE")) == 2
    assert len(_journal("PERIMETRE_SECURITE", sid)) == 2


def test_bad_perimeters_are_refused(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    pc = auth(demo(PC))
    for body in ({"rayon_m": 10}, {"rayon_m": 20_000}, {"rayon_m": 300, "lat": 36.7}, {"rayon_m": 300, "lat": 99, "lng": 4.8},
                 {"rayon_m": 300, "consigne": "x" * 301}, {}):
        assert client.put(f"{URL}/{sid}/perimetre", headers=pc, json=body).status_code == 422, body
    assert _notifs(client, demo(M2), "PERIMETRE_SECURITE") == []


def test_coordination_ends_when_the_situation_is_under_control(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    pc = auth(demo(PC))
    res = client.post("/api/interventions", headers=pc,
                      json={"signalement_id": sid, "agents": [_agent_id(client, demo("agent.m1.elkseur"))]})
    assert res.status_code == 201
    iid = res.json()["id"]
    detail = client.get(f"{URL}/{sid}", headers=auth(demo(M2))).json()
    assert [(i["id"], i["module_numero"]) for i in detail["interventions"]] == [(iid, 1)]
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=pc).status_code == 200
    # Lecture gardée ; plus d'écriture.
    detail = client.get(f"{URL}/{sid}", headers=auth(demo(M2))).json()
    assert detail["peut_ecrire"] is False and detail["signalement"]["statut"] == "maitrise"
    assert _message(client, demo, sid, M2).status_code == 409
    assert client.put(f"{URL}/{sid}/perimetre", headers=pc, json={"rayon_m": 300}).status_code == 409


# ------------------------------------------------------------------ 5. remise à zéro de la démonstration


def _vider_activite():
    """Le script `scripts/vider_activite.py`, chargé sans être lancé (rien n'est écrit)."""
    chemin = Path(__file__).resolve().parents[1] / "scripts" / "vider_activite.py"
    spec = importlib.util.spec_from_file_location("vider_activite", chemin)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_demo_reset_empties_the_thread_then_the_coordination_before_the_alerts():
    activite = _vider_activite().ACTIVITE
    ordre = {table: rang for rang, table in enumerate(activite)}
    assert ordre["messages_securite"] < ordre["coordinations_securite"] < ordre["routages"] < ordre["signalements"]
    # Chaque table de la coordination est vidée avant les tables d'activité qu'elle référence (enfant, puis parent).
    for nom in ("messages_securite", "coordinations_securite"):
        cibles = {fk.column.table.name for fk in Base.metadata.tables[nom].foreign_keys} & set(ordre)
        assert cibles, nom
        for cible in cibles:
            assert ordre[nom] < ordre[cible], (nom, cible)


def test_a_coordination_left_by_a_deleted_alert_is_not_given_to_a_new_alert(client, demo):
    """Défense : une remise à zéro qui n'aurait pas vidé la coordination en laisse un reste (SQLite ne vérifie pas les
    clés étrangères) et l'identifiant du signalement supprimé est repris. La nouvelle alerte n'hérite de rien."""
    ancien = _signaler(client, demo)
    _confirmer(client, demo, ancien)
    assert _message(client, demo, ancien, PC, "Message de l'ancienne alerte.").status_code == 201
    assert client.put(f"{URL}/{ancien}/perimetre", headers=auth(demo(PC)), json={"rayon_m": 300}).status_code == 200
    with database.new_session() as db:
        reste = db.scalar(select(CoordinationSecurite.id).where(CoordinationSecurite.signalement_id == ancien))
        # Remise à zéro d'avant la correction : routages et signalements vidés, pas la coordination.
        db.execute(delete(Routage).where(Routage.signalement_id == ancien))
        db.execute(delete(Signalement).where(Signalement.id == ancien))
        db.commit()

    sid = _signaler(client, demo)
    assert sid == ancien  # identifiant repris par SQLite
    with database.new_session() as db:
        assert coordination_de(db, db.get(Signalement, sid)) is None
    _confirmer(client, demo, sid)
    for compte in (PC, M2):
        body = client.get(f"{URL}/{sid}", headers=auth(demo(compte))).json()
        assert body["fil"] == [] and body["perimetre"] is None and body["messages"] == 0, compte
    with database.new_session() as db:
        coordinations = list(db.scalars(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == sid)))
        assert len(coordinations) == 1 and coordinations[0].perimetre_rayon_m is None
        assert list(db.scalars(select(MessageSecurite))) == []
    entrees = sorted(_journal("MODULE_SECURITE_ASSOCIE", sid), key=lambda e: e.id)
    assert entrees[-1].details["coordination_retiree"] == reste
    # La coordination de la nouvelle alerte fonctionne normalement.
    assert _message(client, demo, sid, M2, "Patrouille en route.").status_code == 201
    assert [m["texte"] for m in client.get(f"{URL}/{sid}", headers=auth(demo(PC))).json()["fil"]] == ["Patrouille en route."]


def test_a_coordination_is_never_taken_for_a_leftover_when_the_clock_goes_back(client, demo):
    """Horloge du serveur reculée entre la création de l'alerte et sa confirmation : la coordination n'est jamais
    datée d'avant l'alerte, donc jamais retirée (le fil est gardé)."""
    sid = _signaler(client, demo)
    with database.new_session() as db:
        db.execute(update(Signalement).where(Signalement.id == sid).values(cree_le=datetime.now(UTC) + timedelta(hours=1)))
        db.commit()
    _confirmer(client, demo, sid)
    assert _message(client, demo, sid, PC, "Premier message.").status_code == 201
    assert _message(client, demo, sid, M2, "Second message.").status_code == 201
    fil = client.get(f"{URL}/{sid}", headers=auth(demo(PC))).json()["fil"]
    assert [m["texte"] for m in fil] == ["Premier message.", "Second message."]
    assert all("coordination_retiree" not in e.details for e in _journal("MODULE_SECURITE_ASSOCIE", sid))
