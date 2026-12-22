"""Contrôle de conformité du 22/12, circuit de crise (décret 19-59).

1. BV-03 (art. 16) : une évacuation est annoncée aux habitants, et sa fin aussi ; jamais en exercice, jamais de texte
   interne ; elle se voit sur la route publique du citoyen.
2. B-40 : un communiqué est validé ou refusé par l'autorité du plan, son représentant, ou l'autorité du plan englobant
   si le plan est rattaché ; un droit de lecture ne suffit pas.
3. B-29, B-47, B-41 : l'autorité du plan et son représentant sont prévenus des points de la Protection civile, des
   retards, des zones fermées et rouvertes ; personne d'un autre territoire, pas de doublon, pas l'auteur.
4. B-26, B-45 (art. 31 et 38) : le directeur de la Protection civile dirige le PCO (tente, présence, point), son
   suppléant garde ce droit par délégation ; aucun autre directeur de module."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core import database
from app.core.access.permissions import RoleCode
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.notifications.models import Notification
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from tests.conftest import DEMO, auth, evac_decl, plan_sans_evacuation
from tests.levee import remettre_comptes_rendus
from tests.oc10 import amizour
from tests.test_postes_commandement import ICI, LA_BAS, _engager, _installer, _lire
from tests.test_zones_interdites import _etat, _zone

APC, WALI, SG, SG_W = "apc.elkseur", "wali", "sg.elkseur", "sg.wilaya"
PC, PCF_PC, CITOYEN = "resp.m1.elkseur", "pcf.elkseur", "citoyen.elkseur"
CERCLE = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400}
SECRET = "Dictée interne : famille de M. Khaled Amrani."
EVACUATION = {**CERCLE, "motif_code": "front_feu", "precision": SECRET,
              "consignes": ["point_regroupement", "vulnerables_dabord"]}
POINT = {"deces": 1, "blesses": 3, "disparus": 0, "sinistres": 12, "heberges": 8}
PUBLIC = "/api/public/evacuations"
ARABE = re.compile(r"[؀-ۿ]")
# Lettres latines permises dans un message arabe : le nom de la commune (donnée) et les sigles.
LATIN = re.compile(r"[A-Za-zÀ-ÿ]{4,}")


def _notifs(client, token, evenement):
    lignes = client.get("/api/notifications?limit=200", headers=auth(token)).json()
    return [n for n in lignes if n["evenement"] == evenement]


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _plan(client, demo, compte=APC, type_code="C4", exercice=False, **evacuation) -> int:
    corps = {**evac_decl(type_code), "type_code": type_code, "motif": "Feux de forêt sur Djebel Arbalou.",
             "exercice": exercice}
    if evacuation:
        corps["evacuation"] = evacuation
    res = client.post("/api/plans", headers=auth(demo(compte)), json=corps)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _deleguer(client, demo, titulaire, delegue) -> None:
    fin = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    res = client.post("/api/delegations", headers=auth(demo(titulaire)),
                      json={"delegue_id": _id(client, demo(delegue)), "fin": fin, "motif": "deplacement"})
    assert res.status_code == 201, res.text


def _journal(pid, action) -> list[Journal]:
    with database.new_session() as s:
        return list(s.scalars(select(Journal).where(
            Journal.objet_type == "plan", Journal.objet_id == pid, Journal.action == action).order_by(Journal.id)))


def _citoyen(commune_de: str, email: str) -> str:
    """Un citoyen de la même commune que le compte donné."""
    with database.new_session() as s:
        ref = s.scalar(select(User).where(User.email == f"{commune_de}@cadm.dz"))
        s.add(User(nom_complet=email, email=f"{email}@cadm.dz", mot_de_passe_hash=hash_password(DEMO),
                   role_code=RoleCode.CITOYEN, territoire_id=ref.territoire_id, actif=True))
        s.commit()
    return email


# ------------------------------------------------------------------ 1. évacuation annoncée aux habitants


def test_evacuation_au_declenchement_annoncee_aux_habitants_de_la_commune(client, demo):
    demo(APC)
    ailleurs = _citoyen("apc.bejaia", "citoyen.bejaia.essai")
    _plan(client, demo, **EVACUATION)
    avis = _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS")
    assert len(avis) == 1
    texte, arabe = avis[0]["message"], avis[0]["message_ar"]
    # L'ordre et les numéros d'abord, puis les consignes choisies ; distinct des consignes du plan.
    assert texte.startswith("ÉVACUATION : quittez le cercle de 400 m") and "El Kseur" in texte
    assert "le 14 ou le 1021" in texte and "Consignes : " in texte
    assert len(_notifs(client, demo(CITOYEN), "CONSIGNES")) == 1
    # Rien d'interne : ni motif, ni précision dictée, ni modules, ni accusé, ni site d'accueil inventé.
    for interdit in ("Dictée", "Amrani", "module", "Accusez", "front", "Accueil"):
        assert interdit not in texte, interdit
    assert avis[0]["objet_type"] is None and avis[0]["objet_id"] is None
    # Version arabe entière (seul le nom de la commune reste en lettres latines).
    assert ARABE.search(arabe) and set(LATIN.findall(arabe)) <= {"Kseur"}
    # Une autre commune de la wilaya, hors du cercle : rien.
    assert _notifs(client, demo(ailleurs), "EVACUATION_CITOYENS") == []


def test_evacuation_pendant_le_plan_puis_levee_et_route_publique(client, demo):
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.", False)
    assert _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS") == [] and client.get(PUBLIC).json() == []
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json=EVACUATION)
    assert res.status_code == 201, res.text
    eid = res.json()["id"]
    assert len(_notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS")) == 1
    assert _journal(pid, "EVACUATION_DECIDEE")[-1].details["citoyens"] >= 1

    # Route sans compte : lieu, rayon, consignes, date ; rien d'autre.
    ligne = client.get(PUBLIC).json()
    assert len(ligne) == 1 and set(ligne[0]) == {
        "id", "zone", "communes", "wilaya", "latitude", "longitude", "rayon_m", "consignes", "depuis"}
    assert ligne[0]["rayon_m"] == 400 and ligne[0]["communes"] == ["El Kseur"] and ligne[0]["wilaya"] is None and ligne[0]["depuis"]
    assert len(ligne[0]["consignes"]) == 2 and all(c["fr"] and ARABE.search(c["ar"]) for c in ligne[0]["consignes"])
    assert "Amrani" not in str(ligne)

    # Levée avec retour autorisé : l'habitant sait qu'il peut rentrer, et la carte se vide.
    res = client.post(f"/api/evacuations/{eid}/lever", headers=auth(demo(APC)), json={"motif_code": "retour_autorise"})
    assert res.status_code == 200, res.text
    fin = _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS_LEVEE")
    assert len(fin) == 1 and "Vous pouvez rentrer chez vous" in fin[0]["message"] and ARABE.search(fin[0]["message_ar"])
    assert client.get(PUBLIC).json() == []


def test_evacuation_levee_avec_le_plan_annoncee_sans_autoriser_le_retour(client, demo):
    pid = _plan(client, demo, **EVACUATION)
    apc = auth(demo(APC))
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    res = client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Feu éteint."})
    assert res.status_code == 200, res.text
    fin = _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS_LEVEE")
    assert len(fin) == 1 and "Attendez les consignes" in fin[0]["message"]
    assert client.get(PUBLIC).json() == []


def test_evacuation_d_exercice_jamais_annoncee_aux_habitants(client, demo):
    pid = _plan(client, demo, exercice=True, **EVACUATION)
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json={**EVACUATION, "rayon_m": 600})
    assert res.status_code == 201, res.text
    client.post(f"/api/evacuations/{res.json()['id']}/lever", headers=auth(demo(APC)), json={"motif_code": "danger_ecarte"})
    for evenement in ("EVACUATION_CITOYENS", "EVACUATION_CITOYENS_LEVEE"):
        assert _notifs(client, demo(CITOYEN), evenement) == [], evenement
    assert client.get(PUBLIC).json() == []
    # Les professionnels, eux, sont prévenus avec le marqueur.
    assert _notifs(client, demo(PC), "EVACUATION_DECIDEE")[0]["message"].startswith("[EXERCICE]")


def test_evacuation_d_une_zone_previent_les_communes_qu_elle_cite(client, demo):
    """Même règle que l'interdiction d'accès : la commune de la zone et celles que la zone cite."""
    from app.modules.risques.interdiction import InterdictionService
    from app.modules.risques.models import ZoneRisque

    zid = _zone(client, demo)["id"]
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.", False)
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)),
                      json={"zone_id": zid, "motif_code": "front_feu", "consignes": []})
    assert res.status_code == 201, res.text
    avis = _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS")
    assert len(avis) == 1 and "la zone « " in avis[0]["message"] and "Consignes" not in avis[0]["message"]
    with database.new_session() as s:
        attendus = {u.id for u in InterdictionService(s).citoyens_concernes(s.get(ZoneRisque, zid))}
    assert _journal(pid, "EVACUATION_DECIDEE")[-1].details["citoyens"] == len(attendus) >= 1


def _zone_wilaya(rayon_m: int | None) -> int:
    from app.modules.risques.models import ZoneRisque
    from app.modules.territoires.models import Territoire

    with database.new_session() as s:
        wilaya = s.scalar(select(Territoire).where(Territoire.nom == "Béjaïa", Territoire.type == "wilaya"))
        kseur = s.scalar(select(Territoire).where(Territoire.nom == "El Kseur"))
        z = ZoneRisque(type_code="C4", libelle="Zone d'essai", territoire_id=wilaya.id, actif=True, communes=[],
                       latitude=kseur.latitude if rayon_m else None, longitude=kseur.longitude if rayon_m else None,
                       rayon_m=rayon_m)
        s.add(z)
        s.commit()
        return z.id


def test_zone_de_wilaya_tracee_ne_previent_que_les_communes_du_trace(client, demo):
    """Relecture du 22/12 (grave) : un cercle de 500 m à El Kseur ne fait pas évacuer toute la wilaya."""
    demo("wali")
    loin = _citoyen("apc.bejaia", "citoyen.loin")
    pid = plan_sans_evacuation("wali@cadm.dz", "C4", "Feux de forêt.", False)
    url = f"/api/plans/{pid}/evacuations"
    corps = {"motif_code": "front_feu", "consignes": []}
    res = client.post(url, headers=auth(demo("wali")), json={**corps, "zone_id": _zone_wilaya(500)})
    assert res.status_code == 201, res.text
    assert _notifs(client, demo(loin), "EVACUATION_CITOYENS") == []
    avis = _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS")
    assert len(avis) == 1 and "« Zone d'essai » (El Kseur)" in avis[0]["message"]
    ligne = client.get(PUBLIC).json()[0]
    assert ligne["communes"] == ["El Kseur"] and ligne["wilaya"] is None
    # Le président de l'APC de la commune évacuée l'apprend ; celui d'une commune hors du tracé, non.
    assert len(_notifs(client, demo(APC), "EVACUATION_COMMUNE")) == 1
    assert _notifs(client, demo("apc.bejaia"), "EVACUATION_COMMUNE") == []

    # Sans tracé, la zone couvre la wilaya : tous sont prévenus, et le lieu dit « wilaya ».
    res = client.post(url, headers=auth(demo("wali")), json={**corps, "zone_id": _zone_wilaya(None)})
    assert res.status_code == 201, res.text
    avis = _notifs(client, demo(loin), "EVACUATION_CITOYENS")
    assert len(avis) == 1 and "(wilaya de Béjaïa)" in avis[0]["message"] and "ولاية" in avis[0]["message_ar"]
    assert client.get(PUBLIC).json()[0]["wilaya"] == "Béjaïa"


def test_zone_interdite_de_wilaya_tracee_ne_previent_que_les_communes_du_trace(client, demo):
    from app.modules.risques.interdiction import InterdictionService
    from app.modules.risques.models import ZoneRisque

    demo("wali")
    loin = _citoyen("apc.bejaia", "citoyen.loin")
    petite, entiere = _zone_wilaya(500), _zone_wilaya(None)
    with database.new_session() as s:
        service = InterdictionService(s)
        assert f"{loin}@cadm.dz" not in {u.email for u in service.citoyens_concernes(s.get(ZoneRisque, petite))}
        assert f"{loin}@cadm.dz" in {u.email for u in service.citoyens_concernes(s.get(ZoneRisque, entiere))}


def test_commune_voisine_atteinte_par_le_cercle_son_autorite_prevenue(client, demo):
    """Relecture du 22/12 : ses habitants reçoivent l'ordre, son président et sa Protection civile aussi."""
    from app.modules.territoires.models import Territoire

    demo(APC)
    voisin = _citoyen("apc.bejaia", "citoyen.voisin")
    with database.new_session() as s:
        bejaia = s.scalar(select(Territoire).where(Territoire.nom == "Béjaïa", Territoire.type == "commune"))
        cercle = {"latitude": bejaia.latitude, "longitude": bejaia.longitude, "rayon_m": 1000}
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt.", False)
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)),
                      json={**cercle, "motif_code": "front_feu", "consignes": []})
    assert res.status_code == 201, res.text
    assert len(_notifs(client, demo(voisin), "EVACUATION_CITOYENS")) == 1
    for compte in ("apc.bejaia", "resp.m1.bejaia"):
        avis = _notifs(client, demo(compte), "EVACUATION_COMMUNE")
        assert len(avis) == 1 and ARABE.search(avis[0]["message_ar"]) and avis[0]["objet_id"] is None, compte
    assert _notifs(client, demo(APC), "EVACUATION_COMMUNE") == []  # l'auteur
    res = client.post(f"/api/evacuations/{res.json()['id']}/lever", headers=auth(demo(APC)),
                      json={"motif_code": "danger_ecarte"})
    assert res.status_code == 200, res.text
    assert len(_notifs(client, demo("apc.bejaia"), "EVACUATION_COMMUNE_LEVEE")) == 1


def test_retour_refuse_tant_que_l_acces_a_la_zone_est_interdit(client, demo):
    """Relecture du 22/12 : jamais « rentrez chez vous » et « accès interdit » pour la même zone."""
    pid = _plan(client, demo)
    _engager(client, demo, pid, 2)
    zid = _zone(client, demo)["id"]
    assert _etat(client, demo, zid, "interdite").status_code == 200
    apc = auth(demo(APC))
    res = client.post(f"/api/plans/{pid}/evacuations", headers=apc,
                      json={"zone_id": zid, "motif_code": "front_feu", "consignes": []})
    url = f"/api/evacuations/{res.json()['id']}/lever"
    res = client.post(url, headers=apc, json={"motif_code": "retour_autorise"})
    assert res.status_code == 409 and "module 2" in res.json()["detail"]
    assert _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS_LEVEE") == []
    # Un autre motif reste possible : les habitants attendent les consignes.
    assert client.post(url, headers=apc, json={"motif_code": "danger_ecarte"}).status_code == 200
    assert "Attendez les consignes" in _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS_LEVEE")[0]["message"]


def _evacuer(client, demo, pid, compte=APC, **changements) -> int:
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(compte)), json={**EVACUATION, **changements})
    assert res.status_code == 201, res.text
    return res.json()["id"]


@pytest.mark.parametrize(("autre_plan", "ecart", "refuse"), [(False, 0.002, True), (False, 0.05, False), (True, 0.002, True)])
def test_retour_refuse_si_une_autre_evacuation_couvre_le_meme_endroit(client, demo, autre_plan, ecart, refuse):
    """Relecture du 22/12 : 400 m de rayon chacun ; 0,002 degré = 220 m (les cercles se recoupent), 0,05 = 5,5 km."""
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.", False)
    eid = _evacuer(client, demo, pid)
    autre = plan_sans_evacuation(f"{APC}@cadm.dz", "C2", "Crue de la Soummam.", False) if autre_plan else pid
    seconde = _evacuer(client, demo, autre, latitude=CERCLE["latitude"] + ecart)
    url = f"/api/evacuations/{eid}/lever"
    res = client.post(url, headers=auth(demo(APC)), json={"motif_code": "retour_autorise"})
    if not refuse:
        assert res.status_code == 200, res.text
        return
    assert res.status_code == 409 and "autre évacuation" in res.json()["detail"] and ARABE.search(res.json()["detail_ar"])
    assert _notifs(client, demo(CITOYEN), "EVACUATION_CITOYENS_LEVEE") == []
    # L'autre levée d'abord (elle attend les consignes), le retour redevient possible.
    assert client.post(f"/api/evacuations/{seconde}/lever", headers=auth(demo(APC)),
                       json={"motif_code": "danger_ecarte"}).status_code == 200
    assert client.post(url, headers=auth(demo(APC)), json={"motif_code": "retour_autorise"}).status_code == 200


def test_une_evacuation_d_exercice_ne_bloque_pas_le_vrai_retour(client, demo):
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.", False)
    exercice = plan_sans_evacuation(f"{APC}@cadm.dz", "C2", "Exercice de crue.", True)
    eid = _evacuer(client, demo, pid)
    _evacuer(client, demo, exercice)
    res = client.post(f"/api/evacuations/{eid}/lever", headers=auth(demo(APC)), json={"motif_code": "retour_autorise"})
    assert res.status_code == 200, res.text


def test_messages_du_poste_fixe_de_la_levee_et_des_comptes_rendus_en_arabe():
    """Relecture du 22/12 : ces messages restaient en français dans l'écran arabe."""
    from app.core.traduction import traduire_ar

    contenu = "(actions menées, ressources humaines et moyens matériels engagés, bilan, difficultés)"
    for texte in (
        "Plan communal — El Kseur : position du poste fixe (PCF) déclarée — siège de la daïra.",
        "Plan communal — El Kseur : le poste fixe (PCF) change de place — siège de la Protection civile (sécurité du poste).",
        "Plan communal — El Kseur levé.",
        "Plan communal — El Kseur levé : vous êtes libéré. Merci.",
        "Plan communal — El Kseur levé. Restez prudents et suivez les consignes des autorités.",
        f"Plan communal — El Kseur : fin de la phase d'urgence : rédigez le compte rendu du module 8 pour la phase d'urgence {contenu}. "
        "Remettez-le avant la levée du plan, qui en dépend.",
        f"Plan communal — El Kseur : passage en phase de relèvement : rédigez au fil de la phase le compte rendu du module 8 "
        f"pour le relèvement {contenu}. Remettez-le avant la fin de la phase : le plan ne peut pas être levé sans lui.",
    ):
        arabe = traduire_ar(texte)
        assert arabe and set(LATIN.findall(arabe)) <= {"Kseur"}, (texte, arabe)
    from app.modules.postes_commandement import models as postes

    for libelles in (postes.EMPLACEMENTS_FIXE, postes.EMPLACEMENTS_TENTE, postes.MOTIFS_DEPLACEMENT, postes.MOTIFS_FERMETURE,
                     postes.MOTIFS_DEPART, postes.MOTIFS_AUTOMATIQUES):
        assert [x for x in libelles.values() if not traduire_ar(x)] == []


def test_evacuation_peut_partir_par_sms_quand_le_reglage_la_nomme(client, demo, monkeypatch):
    from app.core.config import Settings, get_settings
    from app.modules.sms.models import SmsEnvoi

    # Réglage livré : l'évacuation n'y est pas, rien ne part tout seul.
    assert "EVACUATION_CITOYENS" not in Settings.model_fields["sms_gate_evenements"].default
    demo(APC)
    s = get_settings()
    monkeypatch.setattr(s, "sms_gate_actif", True)
    monkeypatch.setattr(s, "sms_gate_url", "http://192.168.1.50:8080")
    monkeypatch.setattr(s, "sms_gate_utilisateur", "sms")
    monkeypatch.setattr(s, "sms_gate_mot_de_passe", "mot-de-passe-de-test")
    monkeypatch.setattr(s, "sms_gate_evenements", ["EVACUATION_CITOYENS"])
    with database.new_session() as session:
        session.scalar(select(User).where(User.email == f"{CITOYEN}@cadm.dz")).telephone = "0550 12 34 56"
        session.commit()
    _plan(client, demo, **EVACUATION)
    with database.new_session() as session:
        avis = list(session.scalars(select(Notification).join(SmsEnvoi, SmsEnvoi.notification_id == Notification.id)))
        citoyen = session.scalar(select(User.id).where(User.email == f"{CITOYEN}@cadm.dz"))
    assert citoyen in {n.destinataire_id for n in avis} and {n.evenement for n in avis} == {"EVACUATION_CITOYENS"}


# ------------------------------------------------------------------ 2. communiqué : autorité du plan, pas lecteur


def _communique(client, demo, pid) -> int:
    res = client.post(f"/api/plans/{pid}/communiques", headers=auth(demo("pcf.m4.elkseur")),
                      json={"modele_code": "route_fermee", "champs": {"axe": "Route A", "deviation": "Route B"}})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_communique_d_un_plan_non_rattache_refuse_au_wali_et_au_ministre(client, demo):
    pid = _plan(client, demo)
    cid = _communique(client, demo, pid)
    for compte in (WALI, "ministre"):
        entetes = auth(demo(compte))
        # Ils lisent, sans pouvoir décider : serveur et boutons.
        liste = client.get(f"/api/plans/{pid}/communiques", headers=entetes)
        if liste.status_code == 200:
            assert liste.json()["peut_valider"] is False, compte
        for geste, corps in (("valider", None), ("refuser", {"motif_code": "autre", "precision": "Texte à revoir."})):
            res = client.post(f"/api/communiques/{cid}/{geste}", headers=entetes, json=corps)
            assert res.status_code == 403, (compte, geste, res.text)
        assert _notifs(client, demo(compte), "COMMUNIQUE_A_VALIDER") == [], compte
    assert len(_notifs(client, demo(APC), "COMMUNIQUE_A_VALIDER")) == 1
    assert client.post(f"/api/communiques/{cid}/valider", headers=auth(demo(APC))).status_code == 200


def test_communique_d_un_plan_rattache_valide_par_le_wali_et_le_president_prevenu(client, demo):
    pid = _plan(client, demo)
    _plan(client, demo, compte=WALI)
    cid = _communique(client, demo, pid)
    assert len(_notifs(client, demo(WALI), "COMMUNIQUE_A_VALIDER")) == 1
    res = client.post(f"/api/communiques/{cid}/valider", headers=auth(demo(WALI)))
    assert res.status_code == 200, res.text
    assert any("ommuniqué" in n["message"] for n in _notifs(client, demo(APC), "DECISION_AUTORITE_ENGLOBANTE"))
    with database.new_session() as s:
        ligne = s.scalars(select(Journal).where(Journal.action.like("COMMUNIQUE%")).order_by(Journal.id.desc())).first()
    assert ligne.details.get("autorite_englobante") is True


def test_communique_valide_par_le_representant_au_nom_du_president(client, demo):
    pid = _plan(client, demo)
    _deleguer(client, demo, APC, SG)
    cid = _communique(client, demo, pid)
    # Le représentant reçoit la demande et décide ; le président apprend l'acte fait en son nom.
    assert len(_notifs(client, demo(SG), "COMMUNIQUE_A_VALIDER")) == 1
    res = client.post(f"/api/communiques/{cid}/valider", headers=auth(demo(SG)))
    assert res.status_code == 200, res.text
    assert any("ommuniqué" in n["message"] for n in _notifs(client, demo(APC), "ACTE_REPRESENTANT"))
    with database.new_session() as s:
        ligne = s.scalars(select(Journal).where(Journal.action.like("COMMUNIQUE%")).order_by(Journal.id.desc())).first()
    assert ligne.details.get("au_nom_de_id") == _id(client, demo(APC))


# ------------------------------------------------------------------ 3. l'autorité suit la situation


def _point(client, demo, compte, pid, **valeurs):
    return client.post(f"/api/plans/{pid}/points-situation", headers=auth(demo(compte)), json={**POINT, **valeurs})


def test_point_de_la_protection_civile_connu_de_l_autorite_et_de_son_representant(client, demo):
    pid = _plan(client, demo)
    _deleguer(client, demo, APC, SG)
    assert _point(client, demo, PC, pid).status_code == 201
    for compte in (APC, SG):
        avis = _notifs(client, demo(compte), "POINT_SITUATION")
        assert len(avis) == 1, compte
        assert (avis[0]["objet_type"], avis[0]["objet_id"]) == ("plan", pid)
        assert "point de situation de la Protection civile (El Kseur) — 1 décès, 3 blessés" in avis[0]["message"]
        assert ARABE.search(avis[0]["message_ar"])
    # Sans nom de personne ; pas le wali (plan non rattaché), ni une autre commune, ni l'auteur ; le PCF une seule fois.
    with database.new_session() as s:
        nom = s.scalar(select(User.nom_complet).where(User.email == f"{PC}@cadm.dz"))
    assert nom not in avis[0]["message"]
    for compte in (WALI, "apc.bejaia", PC):
        assert _notifs(client, demo(compte), "POINT_SITUATION") == [], compte
    assert len(_notifs(client, demo(PCF_PC), "POINT_SITUATION")) == 1
    # En urgence, le point d'un autre module ne va qu'à son PCF.
    assert _point(client, demo, "resp.m2.elkseur", pid).status_code == 201
    assert len(_notifs(client, demo(APC), "POINT_SITUATION")) == 1


def test_representant_pcf_de_la_protection_civile_prevenu_une_seule_fois(client, demo):
    pid = _plan(client, demo)
    _deleguer(client, demo, APC, PCF_PC)
    assert _point(client, demo, PC, pid).status_code == 201
    assert len(_notifs(client, demo(PCF_PC), "POINT_SITUATION")) == 1
    assert len(_notifs(client, demo(APC), "POINT_SITUATION")) == 1
    # Auteur lui-même (directeur du PCO) : il ne se prévient pas.
    assert _point(client, demo, PCF_PC, pid).status_code == 201
    assert len(_notifs(client, demo(PCF_PC), "POINT_SITUATION")) == 1
    assert len(_notifs(client, demo(APC), "POINT_SITUATION")) == 2


def test_retard_du_point_connu_de_l_autorite_et_exercice_marque(client, demo, db):
    pid = _plan(client, demo, exercice=True)
    _deleguer(client, demo, APC, SG)
    debut = db.get(Plan, pid).declenche_le
    debut = debut if debut.tzinfo else debut.replace(tzinfo=UTC)
    service = PointSituationService(db)
    service.rappeler(now=debut + timedelta(minutes=61))
    service.rappeler(now=debut + timedelta(minutes=70))
    for compte in (APC, SG, PCF_PC):
        avis = _notifs(client, demo(compte), "RETARD_POINT_SITUATION")
        assert len(avis) == 1 and avis[0]["message"].startswith("[EXERCICE]"), compte
    for compte in (WALI, "apc.bejaia", CITOYEN):
        assert _notifs(client, demo(compte), "RETARD_POINT_SITUATION") == [], compte


def test_en_relevement_l_autorite_recoit_chaque_point(client, demo):
    pid = _plan(client, demo)
    apc = auth(demo(APC))
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    # Protection civile libérée : son directeur n'envoie plus de point.
    assert _point(client, demo, PCF_PC, pid).status_code == 403
    assert _point(client, demo, "resp.m7.elkseur", pid).status_code == 201
    avis = _notifs(client, demo(APC), "POINT_SITUATION")
    assert len(avis) == 1 and "du module 7 (El Kseur)" in avis[0]["message"]


def test_zone_fermee_et_rouverte_connue_de_l_autorite_avec_le_lien_du_plan(client, demo):
    pid = _plan(client, demo)
    _deleguer(client, demo, APC, SG)
    _engager(client, demo, pid, 2)
    zid = _zone(client, demo)["id"]
    res = _etat(client, demo, zid, "interdite")
    assert res.status_code == 200, res.text
    assert _etat(client, demo, zid, "normale").status_code == 200
    for compte in (APC, SG):
        avis = list(reversed(_notifs(client, demo(compte), "ZONE_ETAT_CHANGE")))
        assert [a["message"].split(" : ")[0] for a in avis] == ["Accès fermé", "Accès rouvert"], compte
        assert all((a["objet_type"], a["objet_id"]) == ("plan", pid) and ARABE.search(a["message_ar"]) for a in avis)
    # Ni le wali (pas de plan de wilaya), ni une autre commune, ni l'auteur.
    for compte in (WALI, "apc.bejaia", "resp.m2.elkseur"):
        assert _notifs(client, demo(compte), "ZONE_ETAT_CHANGE") == [], compte


def test_zone_fermee_sans_plan_ou_pendant_un_plan_de_wilaya(client, demo):
    zid = _zone(client, demo)["id"]
    assert _etat(client, demo, zid, "interdite").status_code == 200
    avis = _notifs(client, demo(APC), "ZONE_ETAT_CHANGE")
    assert len(avis) == 1 and (avis[0]["objet_type"], avis[0]["objet_id"]) == ("zone_risque", zid)
    assert _notifs(client, demo(WALI), "ZONE_ETAT_CHANGE") == []
    # Plan de wilaya : le wali, autorité de ce plan, apprend la réouverture, avec le lien vers son plan.
    pid = _plan(client, demo, compte=WALI)
    assert _etat(client, demo, zid, "normale").status_code == 200
    avis = _notifs(client, demo(WALI), "ZONE_ETAT_CHANGE")
    assert len(avis) == 1 and (avis[0]["objet_type"], avis[0]["objet_id"]) == ("plan", pid)


# ------------------------------------------------------------------ 4. le directeur de la Protection civile dirige le PCO


def _roles(client, demo, pid) -> dict[str, str | None]:
    tente = _lire(client, demo(APC), pid).json()["tentes"][0]
    return {p["nom"]: p["role_pco"] for p in tente["presences"]}


def _nom(client, demo, compte) -> str:
    return client.get("/api/auth/me", headers=auth(demo(compte))).json()["nom_complet"]


def test_le_directeur_de_la_protection_civile_tient_la_tente(client, demo):
    pid = _plan(client, demo)
    directeur, suppleant = demo(PCF_PC), demo(PC)
    assert _lire(client, directeur, pid).json()["peut_installer"] is True
    res = _installer(client, directeur, pid)
    assert res.status_code == 201, res.text
    tid = res.json()["id"]
    assert _roles(client, demo, pid) == {_nom(client, demo, PCF_PC): "directeur"}
    # Pas de double tente : le suppléant ne peut que la rejoindre ; il est alors là aux côtés du directeur.
    assert _installer(client, suppleant, pid).status_code == 409
    vue = _lire(client, suppleant, pid).json()
    assert vue["peut_installer"] is False and vue["tentes"][0]["actions"]["rejoindre"] is True
    # Seul dans la tente, le directeur ne la laisse pas vide.
    quitter = {"motif": "retour_module"}
    assert client.post(f"/api/postes-commandement/{tid}/quitter", headers=auth(directeur), json=quitter).status_code == 409
    res = client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=auth(suppleant))
    assert res.status_code == 200 and res.json()["role_pco"] is None, res.text
    # Il passe la main : son suppléant dirige par délégation.
    assert _lire(client, directeur, pid).json()["tentes"][0]["actions"]["quitter"] is True
    assert client.post(f"/api/postes-commandement/{tid}/quitter", headers=auth(directeur), json=quitter).status_code == 200
    roles = _roles(client, demo, pid)
    assert roles[_nom(client, demo, PC)] == "delegation" and roles[_nom(client, demo, PCF_PC)] is None
    # Le directeur déplace et ferme la tente, même tenue par son suppléant.
    res = client.post(f"/api/postes-commandement/{tid}/deplacer", headers=auth(directeur), json={"position": LA_BAS, "motif": "securite"})
    assert res.status_code == 200, res.text
    res = client.post(f"/api/postes-commandement/{tid}/fermer", headers=auth(directeur), json={"motif": "regroupement"})
    assert res.status_code == 200 and not res.json()["ouvert"], res.text
    lignes = [e["libelle"] for e in client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(APC)),
                                               params={"categorie": "poste"}).json()["entrees"]]
    assert any(x.startswith("Le directeur de la Protection civile (El Kseur) quitte la tente") for x in lignes)
    assert _notifs(client, suppleant, "TENTE_PCO_FERMEE")


def test_le_suppleant_seul_dirige_par_delegation_et_le_directeur_le_rejoint(client, demo):
    pid = _plan(client, demo)
    tid = _installer(client, demo(PC), pid).json()["id"]
    assert _roles(client, demo, pid) == {_nom(client, demo, PC): "delegation"}
    assert _installer(client, demo(PCF_PC), pid).status_code == 409
    res = client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=auth(demo(PCF_PC)))
    assert res.status_code == 200 and res.json()["role_pco"] == "directeur", res.text
    assert _roles(client, demo, pid) == {_nom(client, demo, PC): None, _nom(client, demo, PCF_PC): "directeur"}
    avis = _notifs(client, demo(PC), "PCO_REJOINT_TENTE")
    assert len(avis) == 1 and "le directeur de la Protection civile (El Kseur) rejoint" in avis[0]["message"]


def test_deux_installations_au_meme_moment_ne_font_qu_une_tente(client, demo, monkeypatch):
    """Le directeur et son suppléant installent ensemble : le contrôle du second est passé avant l'écriture du premier ;
    la base refuse la deuxième tente et le serveur répond 409, pas une erreur interne."""
    from app.modules.postes_commandement.service import PosteCommandementService

    pid = _plan(client, demo)
    assert _installer(client, demo(PCF_PC), pid).status_code == 201
    monkeypatch.setattr(PosteCommandementService, "tentes_ouvertes", lambda self, plan: [])
    res = _installer(client, demo(PC), pid)
    assert res.status_code == 409 and "déjà installée" in res.json()["detail"]
    monkeypatch.undo()
    assert len(_lire(client, demo(APC), pid).json()["tentes"]) == 1


def test_un_directeur_d_un_autre_module_n_a_aucun_droit_sur_le_pco(client, demo):
    pid = _plan(client, demo)
    _engager(client, demo, pid, 2)
    pcf2 = demo("pcf.m2.elkseur")
    assert _installer(client, pcf2, pid).status_code == 403
    tid = _installer(client, demo(PCF_PC), pid).json()["id"]
    assert client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=auth(pcf2)).status_code == 403
    res = client.post(f"/api/postes-commandement/{tid}/deplacer", headers=auth(pcf2), json={"position": LA_BAS, "motif": "securite"})
    assert res.status_code == 403
    assert client.post(f"/api/postes-commandement/{tid}/fermer", headers=auth(pcf2), json={"motif": "regroupement"}).status_code == 403
    assert _point(client, demo, "pcf.m2.elkseur", pid).status_code == 403
    # Le PCO du module 2, lui, rejoint toujours la tente.
    assert client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=auth(demo("resp.m2.elkseur"))).status_code == 200


def test_le_directeur_de_la_wilaya_dirige_le_pco_du_plan_de_wilaya_seulement(client, demo):
    commune = _plan(client, demo)
    # Plan communal : il lit, mais n'installe rien et n'envoie pas de point.
    assert _installer(client, demo("directeur.m1"), commune).status_code == 403
    assert _point(client, demo, "directeur.m1", commune).status_code == 403
    wilaya = _plan(client, demo, compte=WALI)
    res = _installer(client, demo("directeur.m1"), wilaya)
    assert res.status_code == 201 and res.json()["territoire_nom"] == "Béjaïa", res.text
    # La commune a sa propre tente sur le plan de wilaya : une par territoire.
    assert _installer(client, demo(PCF_PC), wilaya).status_code == 201
    assert _point(client, demo, "directeur.m1", wilaya).status_code == 201
    assert len(_notifs(client, demo(WALI), "POINT_SITUATION")) == 1


def test_le_point_du_directeur_vaut_celui_du_pco_et_les_rappels_vont_a_qui_tient_le_pco(client, demo, db):
    pid = _plan(client, demo)
    service, plan = PointSituationService(db), db.get(Plan, pid)
    emails = lambda: {u.email.split("@")[0] for u in service.pco_secours(plan)}  # noqa: E731
    # Le suppléant est en place, le directeur n'est pas dans la tente : le rappel ne va qu'au suppléant.
    assert emails() == {PC}
    assert _installer(client, demo(PCF_PC), pid).status_code == 201
    db.expire_all()
    assert emails() == {PC, PCF_PC}
    # Le point du directeur compte comme celui du PCO : plus de retard, plus de rappel.
    assert _point(client, demo, PCF_PC, pid).status_code == 201
    db.expire_all()
    dernier = service.dernier_point_secours(plan)
    assert dernier is not None and dernier.auteur.email == f"{PCF_PC}@cadm.dz"
    maintenant = dernier.cree_le if dernier.cree_le.tzinfo else dernier.cree_le.replace(tzinfo=UTC)
    assert service.rappeler(now=maintenant + timedelta(minutes=10)) == []


@pytest.fixture
def _semestre(jour):
    """29/11/2026 : S2 2026 en cours (bascule du suppléant)."""
    return jour


def test_directeur_remplace_par_son_suppleant_sort_de_la_tente(client, admin_token, _semestre):
    s = amizour(client, admin_token)
    d = s.designer_ok("apc", "karim", "directeur_module", module=1)
    s.designer_ok("karim", "lila", "responsable_module")
    res = client.post("/api/plans", headers=s.h("apc"),
                      json={**evac_decl("C4"), "type_code": "C4", "motif": "Feux de forêt près d'Amizour."})
    assert res.status_code == 201, res.text
    url = f"/api/plans/{res.json()['id']}/postes"
    res = client.post(f"{url}/tentes", headers=s.h("karim"),
                      json={"position": ICI, "emplacement": "place_publique", "precision": ""})
    assert res.status_code == 201, res.text
    tid = res.json()["id"]
    assert client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=s.h("lila")).status_code == 200
    res = client.post(f"/api/designations/{d['id']}/bascule-suppleant", headers=s.h("apc"), json={"motif": "deces"})
    assert res.status_code == 200, res.text
    tente = client.get(url, headers=s.h("apc")).json()["tentes"][0]
    dedans = [(p["pco_id"], p["role_pco"]) for p in tente["presences"] if p["depart_le"] is None]
    # L'ancien directeur n'est plus compté présent ; Lila, devenue directrice, dirige le PCO et tient la tente.
    assert dedans == [(s.id("lila"), "directeur")]
    assert next(p for p in tente["presences"] if p["pco_id"] == s.id("karim"))["motif_depart_code"] == "plus_en_fonction"
    assert client.post(f"/api/postes-commandement/{tid}/fermer", headers=s.h("lila"), json={"motif": "regroupement"}).status_code == 200


def test_tente_laissee_vide_par_la_bascule_signalee_au_nouveau_directeur(client, admin_token, _semestre):
    """Relecture du 22/12 : l'ancien directeur était seul dans la tente ; son départ est écrit et la relève prévenue."""
    s = amizour(client, admin_token)
    d = s.designer_ok("apc", "karim", "directeur_module", module=1)
    s.designer_ok("karim", "lila", "responsable_module")
    res = client.post("/api/plans", headers=s.h("apc"),
                      json={**evac_decl("C4"), "type_code": "C4", "motif": "Feux de forêt près d'Amizour."})
    pid = res.json()["id"]
    res = client.post(f"/api/plans/{pid}/postes/tentes", headers=s.h("karim"),
                      json={"position": ICI, "emplacement": "place_publique", "precision": ""})
    tid = res.json()["id"]
    res = client.post(f"/api/designations/{d['id']}/bascule-suppleant", headers=s.h("apc"), json={"motif": "deces"})
    assert res.status_code == 200, res.text
    entrees = client.get(f"/api/plans/{pid}/main-courante", headers=s.h("apc"),
                         params={"categorie": "poste"}).json()["entrees"]
    assert any("quitte la tente" in e["libelle"] and "plus en fonction" in e["libelle"] for e in entrees), entrees
    avis = [n for n in client.get("/api/notifications?limit=50", headers=s.h("lila")).json()
            if n["evenement"] == "PCO_QUITTE_TENTE"]
    assert len(avis) == 1 and "rejoignez la tente ou fermez-la" in avis[0]["message"] and ARABE.search(avis[0]["message_ar"])
    assert client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=s.h("lila")).status_code == 200


def test_les_consignes_des_dix_types_ont_leur_version_arabe():
    """Écran du citoyen en arabe : les consignes d'un plan ou d'une alerte ne restent pas en français. Un texte réécrit
    par l'administrateur n'a pas de version arabe connue : rien n'est inventé, le français reste."""
    from app.modules.plans.schemas import PlanCitoyenOut, PlanRef
    from app.seed import TYPES

    plan = PlanRef.model_construct()
    for code, (libelle, consignes, *_reste) in TYPES.items():
        ar = PlanCitoyenOut.model_construct(plan=plan, type=libelle, consignes=consignes).consignes_ar
        assert ar and any("؀" <= c <= "ۿ" for c in ar), code
    assert PlanCitoyenOut.model_construct(plan=plan, type="x", consignes="Texte réécrit.").consignes_ar is None
