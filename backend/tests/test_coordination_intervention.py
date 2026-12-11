"""OC-12 C5 (D31) élargi : la coordination de l'intervention réunit la Protection civile et TOUS les modules engagés
(modules alertés de la case « Intervention » du type, module 2 associé, modules en renfort), et non plus le seul
module 2. Fil commun avec type de message prédéfini et destinataires ciblés ; périmètre posé par la Protection civile
et notifié à tous les modules engagés. Choix de l'application (aucun texte ne décrit cette coordination)."""

from sqlalchemy import delete, select

from app.core import database
from app.modules.auth.repository import UserRepository
from app.modules.coordination_securite.models import CoordinationSecurite, MessageSecurite
from app.modules.organismes.repository import ModuleRepository
from app.modules.signalements.models import Routage
from tests.conftest import auth
from tests.renfort_validation import valider_renforts
from tests.test_module2_securite import PC, M2, _agent_id, _confirmer, _journal, _lancer, _notifs, _signaler

URL = "/api/interventions/coordination"
ANCIEN = "/api/interventions/securite"
M3, M5, M7 = "resp.m3.elkseur", "resp.m5.elkseur", "resp.m7.elkseur"
# Case « Intervention » des feux de forêt (C4, fiche 02) : modules alertés à la confirmation.
MODULES_C4 = [1, 2, 3, 4, 7, 8, 10, 12, 13]


def _ecrire(client, demo, sid, compte, texte="Point de regroupement au stade communal.", **extra):
    return client.post(f"{URL}/{sid}/messages", headers=auth(demo(compte)), json={"texte": texte, **extra})


def _detail(client, demo, sid, compte):
    res = client.get(f"{URL}/{sid}", headers=auth(demo(compte)))
    assert res.status_code == 200, (compte, res.text)
    return res.json()


def _renfort(client, demo, iid, numero) -> int:
    """La Protection civile demande un renfort au module `numero`, dont le PCO d'El Kseur l'accepte (OC-11)."""
    with database.new_session() as db:
        module_id = ModuleRepository(db).by_numero(numero).id
    res = client.post(f"/api/interventions/{iid}/renforts", headers=auth(demo(PC)),
                      json={"renforts": [{"module_id": module_id, "missions": [{"texte": "Venez en appui."}]}]})
    assert res.status_code == 200, res.text
    valider_renforts(client, demo("pcf.elkseur"), iid)  # L1 : le PCF de la Protection civile valide
    pco = auth(demo(f"resp.m{numero}.elkseur"))
    rid = next(r["id"] for r in client.get("/api/demandes-renfort/recus", headers=pco).json() if r["etat"] == "envoyee")
    res = client.post(f"/api/demandes-renfort/{rid}/accepter", headers=pco,
                      json={"agents": [_agent_id(client, demo(f"agent.m{numero}.elkseur"))]})
    assert res.status_code == 200, res.text
    return res.json()["intervention_renfort_id"]


# ------------------------------------------------------------------ 1. qui prend part


def test_participants_are_civil_protection_and_every_alerted_module_of_the_type(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    body = _detail(client, demo, sid, PC)
    engages = [(m["module"]["numero"], m["motif"]) for m in body["modules_engages"]]
    # Calculés à partir des alertes envoyées : la Protection civile, puis les modules de la case du type.
    assert engages == [(1, "secours")] + [(n, "type") for n in MODULES_C4 if n != 1]
    assert body["modules_engages_nb"] == len(MODULES_C4)
    pco = {m["module"]["numero"]: [p["nom_complet"] for p in m["pco"]] for m in body["modules_engages"]}
    assert pco[3] == ["PCO module 3 — El Kseur (démo)"] and pco[1] == ["PCO module 1 — El Kseur (démo)"]

    # Un 3e module engagé (le 3, prise en charge médicale) lit et écrit ; il ne pose pas le périmètre.
    m3 = _detail(client, demo, sid, M3)
    assert (m3["mon_role"], m3["peut_ecrire"], m3["peut_definir_perimetre"]) == ("module", True, False)
    assert m3["mon_module"]["numero"] == 3
    assert [r["signalement"]["id"] for r in client.get(URL, headers=auth(demo(M3))).json()] == [sid]
    res = client.put(f"{URL}/{sid}/perimetre", headers=auth(demo(M3)), json={"rayon_m": 300})
    assert res.status_code == 403 and "Protection civile" in res.json()["detail"]

    # Un module non engagé (le 5 n'est pas dans la case des feux) : rien, comme une alerte inconnue.
    assert client.get(f"{URL}/{sid}", headers=auth(demo(M5))).status_code == 404
    assert _ecrire(client, demo, sid, M5).status_code == 404
    assert client.get(URL, headers=auth(demo(M5))).json() == []


def test_a_third_module_writes_to_all_engaged_modules_and_civil_protection_is_notified(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    res = _ecrire(client, demo, sid, M3, "Il nous faut deux ambulances de plus au nord.", categorie="besoin_appui")
    assert res.status_code == 201, res.text
    message = res.json()["fil"][0]
    assert (message["cote"], message["module_numero"], message["module"]["numero"]) == ("module", 3, 3)
    assert message["cote_libelle"].startswith("PCO du module 3")
    assert (message["categorie"], message["categorie_libelle"], message["destinataires"]) == (
        "besoin_appui", "Besoin d'appui", [])
    # Tous les PCO engagés sont prévenus (la Protection civile, le module 2, le module 7…), pas l'auteur ni le module 5.
    for compte in (PC, M2, M7):
        notif = _notifs(client, demo(compte), "MESSAGE_SECURITE")
        assert len(notif) == 1 and "Besoin d'appui" in notif[0]["message"] and "module 3" in notif[0]["message"], compte
    assert _notifs(client, demo(M3), "MESSAGE_SECURITE") == []
    assert _notifs(client, demo(M5), "MESSAGE_SECURITE") == []
    # Tous les modules engagés le lisent.
    for compte in (PC, M2, M7):
        assert [m["texte"] for m in _detail(client, demo, sid, compte)["fil"]] == [
            "Il nous faut deux ambulances de plus au nord."], compte
    entree = _journal("MESSAGE_SECURITE", sid)
    assert len(entree) == 1 and entree[0].details["module"] == 3 and entree[0].details["categorie"] == "besoin_appui"
    assert "ambulances" not in str(entree[0].details)


def test_targeted_message_reaches_and_is_read_only_by_the_targeted_modules(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    # La Protection civile vise le module 3 seul.
    res = _ecrire(client, demo, sid, PC, "Fermez la piste forestière nord.", categorie="fermeture_route", destinataires=[3])
    assert res.status_code == 201, res.text
    assert res.json()["fil"][0]["destinataires"] == [3]
    assert len(_notifs(client, demo(M3), "MESSAGE_SECURITE")) == 1
    assert "(ciblé)" in _notifs(client, demo(M3), "MESSAGE_SECURITE")[0]["message"]
    assert _notifs(client, demo(M2), "MESSAGE_SECURITE") == []
    assert _notifs(client, demo(M7), "MESSAGE_SECURITE") == []
    # Le module 7 visé à son tour par le module 3 ; la Protection civile, qui coordonne, est prévenue aussi.
    res = _ecrire(client, demo, sid, M3, "Accueil des blessés légers au gymnase.", categorie="point_regroupement",
                  destinataires=[7])
    assert res.status_code == 201, res.text
    assert len(_notifs(client, demo(M7), "MESSAGE_SECURITE")) == 1
    assert len(_notifs(client, demo(PC), "MESSAGE_SECURITE")) == 1
    assert _notifs(client, demo(M2), "MESSAGE_SECURITE") == []
    # Message à tous, pour comparer.
    assert _ecrire(client, demo, sid, M2, "Patrouilles en place.", categorie="information").status_code == 201

    def fil(compte):
        body = _detail(client, demo, sid, compte)
        assert body["messages"] == len(body["fil"])
        return [m["texte"] for m in body["fil"]]

    tous = ["Fermez la piste forestière nord.", "Accueil des blessés légers au gymnase.", "Patrouilles en place."]
    assert fil(PC) == tous  # la Protection civile lit tout
    assert fil(M3) == tous  # visé par le premier, auteur du deuxième
    assert fil(M7) == ["Accueil des blessés légers au gymnase.", "Patrouilles en place."]
    assert fil(M2) == ["Patrouilles en place."]
    # La liste compte aussi seulement les messages lisibles.
    assert [r["messages"] for r in client.get(URL, headers=auth(demo(M2))).json()] == [1]
    # L'autorité, une fois l'intervention lancée, lit tout.
    _lancer(client, demo, sid)
    assert fil("apc.elkseur") == tous


def test_message_type_and_recipients_are_checked_by_the_server(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    assert _ecrire(client, demo, sid, PC, categorie="inconnue").status_code == 422
    # Module non engagé (5), numéro hors référentiel, ou seulement son propre module : refusés.
    res = _ecrire(client, demo, sid, PC, destinataires=[5])
    assert res.status_code == 422 and "non engagé" in res.json()["detail"]
    assert _ecrire(client, demo, sid, PC, destinataires=[99]).status_code == 422
    assert _ecrire(client, demo, sid, PC, destinataires=[0]).status_code == 422
    res = _ecrire(client, demo, sid, PC, destinataires=[1])
    assert res.status_code == 422 and "autre que le vôtre" in res.json()["detail"]
    assert _ecrire(client, demo, sid, PC, texte="").status_code == 422
    with database.new_session() as db:
        assert list(db.scalars(select(MessageSecurite))) == []
    # Sans type : « information » ; liste vide de destinataires : tous.
    res = _ecrire(client, demo, sid, PC, destinataires=[])
    assert res.status_code == 201 and res.json()["fil"][0]["categorie"] == "information"
    assert res.json()["fil"][0]["destinataires"] == []


# ------------------------------------------------------------------ 2. renfort et périmètre


def test_a_module_accepted_as_reinforcement_becomes_engaged(client, demo):
    """Module 3 sans alerte à la confirmation (aucun routage) : pas engagé ; il le devient quand il accepte le renfort
    demandé par la Protection civile."""
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    with database.new_session() as db:
        m3 = ModuleRepository(db).by_numero(3).id
        db.execute(delete(Routage).where(Routage.signalement_id == sid, Routage.module_id == m3))
        db.commit()
    assert client.get(f"{URL}/{sid}", headers=auth(demo(M3))).status_code == 404
    assert 3 not in [m["module"]["numero"] for m in _detail(client, demo, sid, PC)["modules_engages"]]
    iid = _lancer(client, demo, sid)
    iid3 = _renfort(client, demo, iid, 3)
    body = _detail(client, demo, sid, M3)
    assert body["mon_role"] == "module" and body["peut_ecrire"] is True
    motifs = {m["module"]["numero"]: m["motif"] for m in body["modules_engages"]}
    assert motifs[3] == "renfort" and motifs[1] == "secours"
    assert sorted(i["id"] for i in body["interventions"]) == sorted([iid, iid3])
    assert _ecrire(client, demo, sid, M3, "Équipe médicale sur place.", categorie="point_terrain").status_code == 201
    # Le PCF du module 3 voit son intervention, donc la coordination, en lecture seule.
    pcf = _detail(client, demo, sid, "pcf.m3.elkseur")
    assert pcf["mon_role"] == "lecture" and pcf["peut_ecrire"] is False
    assert [i["id"] for i in pcf["interventions"]] == [iid3]


def test_perimeter_is_notified_to_every_engaged_module(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    res = client.put(f"{URL}/{sid}/perimetre", headers=auth(demo(PC)), json={"rayon_m": 500, "consigne": "Accès réservé aux secours."})
    assert res.status_code == 200, res.text
    for compte in (M2, M3, M7):
        notif = _notifs(client, demo(compte), "PERIMETRE_SECURITE")
        assert len(notif) == 1 and "500 m" in notif[0]["message"], compte
    assert _notifs(client, demo(M5), "PERIMETRE_SECURITE") == []
    assert _notifs(client, demo(PC), "PERIMETRE_SECURITE") == []
    assert _detail(client, demo, sid, M7)["perimetre"]["rayon_m"] == 500
    entree = _journal("PERIMETRE_SECURITE", sid)
    assert len(entree) == 1 and entree[0].details["modules"] == MODULES_C4


# ------------------------------------------------------------------ 3. compatibilité


def test_old_and_new_paths_give_the_same_coordination(client, demo):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    assert client.post(f"{ANCIEN}/{sid}/messages", headers=auth(demo(M2)), json={"texte": "Ancien client."}).status_code == 201
    nouveau = _detail(client, demo, sid, M2)
    ancien = client.get(f"{ANCIEN}/{sid}", headers=auth(demo(M2))).json()
    assert nouveau == ancien
    assert [(m["texte"], m["categorie"], m["cote"]) for m in nouveau["fil"]] == [("Ancien client.", "information", "securite")]
    assert client.get(ANCIEN, headers=auth(demo(M2))).json() == client.get(URL, headers=auth(demo(M2))).json()


def test_a_message_written_before_the_extension_is_still_shown(client, demo):
    """Message enregistré avant l'élargissement (ni module, ni type, ni destinataires) : module déduit du côté."""
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    with database.new_session() as db:
        coordination = db.scalar(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == sid))
        pc = UserRepository(db).get_by_email("resp.m1.elkseur@cadm.dz")
        db.add(MessageSecurite(coordination_id=coordination.id, auteur_id=pc.id, cote="secours", texte="Ancien."))
        db.commit()
    message = _detail(client, demo, sid, M3)["fil"][0]
    assert (message["module_numero"], message["module"], message["categorie"], message["destinataires"]) == (
        1, None, "information", [])
    assert message["cote_libelle"] == "PCO de la Protection civile"
