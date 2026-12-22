"""L1 (11/12), tâche B du circuit de crise.

1. Délais selon la gravité (choix de l'OC-13, réglables par l'administrateur) : point PCO → PCF toutes les 15 min pour
   un plan critique, 30 min en urgence normale, 120 min en relèvement ; point au niveau supérieur toutes les 2 h, 6 h,
   24 h. La gravité du plan est fixée au déclenchement (choix de l'autorité, ou signalement « critique ») et modifiable
   par l'autorité avec un motif prédéfini (journal, modules prévenus).
2. Plusieurs plans actifs sur un même territoire (inondation et feu de forêt) : un seul par type de catastrophe (doublon
   refusé, 409), données séparées entre plans."""

from datetime import UTC, timedelta

from sqlalchemy import select

from app.modules.journal.models import Journal
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.plans.points_superieurs import PointSuperieurService
from tests.conftest import EVAC_DECL, auth, create_signalement, evac_decl

POINT = {"deces": 0, "blesses": 1, "disparus": 0, "sinistres": 2, "heberges": 0,
         "precision_moyens": "Deux engins.", "besoins_modules": []}


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _plan(client, demo, type_code="C4", gravite=None, apc="apc.elkseur"):
    corps = {**evac_decl(type_code), "type_code": type_code, "motif": "Situation grave sur la commune."}
    if gravite:
        corps["gravite"] = gravite
    res = client.post("/api/plans", headers=auth(demo(apc)), json=corps)
    assert res.status_code == 201, res.text
    return res.json()


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _intervention_el_kseur(client, demo, categorie="inondation", gravite=3):
    """Signalement d'un citoyen d'El Kseur, confirmé par le PCO de la Protection civile, intervention lancée."""
    res = create_signalement(client, demo("citoyen.elkseur"), categorie=categorie, description="Situation dangereuse au village.")
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    pco = demo("resp.m1.elkseur")
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(pco), json={"gravite": gravite}).status_code == 200
    res = client.post("/api/interventions", headers=auth(pco), json={"signalement_id": sid, "agents": []})
    assert res.status_code == 201, res.text
    return sid, res.json()["id"]


# ---------------------------------------------------------------------- gravité et délais


def test_plan_critique_rythme_plus_rapide(client, demo, db):
    critique = _plan(client, demo, "C4", gravite="critique")
    assert (critique["gravite"], critique["regime"]) == ("critique", "critique")
    assert (critique["delai_point_minutes"], critique["delai_superieur_minutes"]) == (15, 120)
    normal = _plan(client, demo, "C2")
    assert (normal["gravite"], normal["regime"]) == ("normale", "normale")
    assert (normal["delai_point_minutes"], normal["delai_superieur_minutes"]) == (30, 360)

    service = PointSituationService(db)
    t0 = max(_aware(db.get(Plan, critique["id"]).declenche_le), _aware(db.get(Plan, normal["id"]).declenche_le))
    # 16 min : seul le plan critique attend déjà un point de la Protection civile.
    assert service.rappeler(now=t0 + timedelta(minutes=16)) == [(critique["id"], "rappel")]
    rappel = _notifs(client, demo("resp.m1.elkseur"), "RAPPEL_POINT_SITUATION")[0]["message"]
    assert "15 min" in rappel and "urgence critique" in rappel
    # 31 min : retard du plan critique (deux délais) et premier rappel du plan normal.
    assert sorted(service.rappeler(now=t0 + timedelta(minutes=31))) == sorted(
        [(critique["id"], "rappel"), (critique["id"], "retard"), (normal["id"], "rappel")]
    )
    bilan = client.get(f"/api/plans/{critique['id']}/bilan", headers=auth(demo("apc.elkseur"))).json()
    assert bilan["intervalle_minutes"] == 15 and bilan["regime"] == "critique"

    # Point au niveau supérieur : 2 h pour le plan critique, 6 h pour l'autre.
    sup = PointSuperieurService(db)
    envoyes = sup.envoyer_periodiques(now=t0 + timedelta(hours=2, minutes=1))
    assert len(envoyes) == 1


def test_l_autorite_change_la_gravite_avec_un_motif(client, demo, db):
    plan = _plan(client, demo, "C4")
    url = f"/api/plans/{plan['id']}/gravite"
    apc = demo("apc.elkseur")
    # Motif prédéfini obligatoire ; « autre » exige une précision.
    assert client.post(url, headers=auth(apc), json={"gravite": "critique", "motif_code": "inconnu"}).status_code == 422
    assert client.post(url, headers=auth(apc), json={"gravite": "critique", "motif_code": "autre"}).status_code == 400
    # Seule l'autorité du plan (ou son représentant) : pas le PCO, pas une autre commune.
    corps = {"gravite": "critique", "motif_code": "victimes", "precision": "Douze blessés."}
    assert client.post(url, headers=auth(demo("resp.m1.elkseur")), json=corps).status_code == 403
    assert client.post(url, headers=auth(demo("apc.bejaia")), json=corps).status_code == 403
    res = client.post(url, headers=auth(apc), json=corps)
    assert res.status_code == 200, res.text
    assert (res.json()["gravite"], res.json()["regime"], res.json()["delai_point_minutes"]) == ("critique", "critique", 15)
    # Même gravité : refus.
    assert client.post(url, headers=auth(apc), json=corps).status_code == 409
    # Les modules mobilisés apprennent le nouveau rythme ; l'action est journalisée.
    assert "15 min" in _notifs(client, demo("resp.m1.elkseur"), "GRAVITE_PLAN")[0]["message"]
    journal = db.scalars(select(Journal).where(Journal.action == "PLAN_GRAVITE", Journal.objet_id == plan["id"])).all()
    assert len(journal) == 1 and journal[0].details["vers"] == "critique" and journal[0].details["motif_code"] == "victimes"
    # En relèvement, le délai du relèvement prime sur la gravité.
    assert client.post(f"/api/plans/{plan['id']}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    releve = client.get(f"/api/plans/{plan['id']}", headers=auth(apc)).json()
    assert (releve["gravite"], releve["regime"], releve["delai_point_minutes"], releve["delai_superieur_minutes"]) == (
        "critique", "releve", 120, 1440)
    # Retour en gravité normale.
    res = client.post(url, headers=auth(apc), json={"gravite": "normale", "motif_code": "stabilisation"})
    assert res.status_code == 200 and res.json()["gravite"] == "normale"


def test_gravite_du_signalement_reprise_au_declenchement(client, demo):
    _, iid = _intervention_el_kseur(client, demo, categorie="incendie_foret", gravite=4)
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(demo("resp.m1.elkseur")),
                       json={"motif": "Le feu gagne."}).status_code == 200
    res = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo("pcf.elkseur")), json={"motif": "PCO dépassé."})
    assert res.status_code == 200, res.text
    demande = res.json()["demande"]
    res = client.post(f"/api/demandes/{demande['id']}/traiter", headers=auth(demo("apc.elkseur")), json={"accepter": True, "evacuation": EVAC_DECL})
    assert res.status_code == 200, res.text
    assert res.json()["plan"]["id"]
    plan = client.get(f"/api/plans/{res.json()['plan']['id']}", headers=auth(demo("apc.elkseur"))).json()
    assert plan["gravite"] == "critique" and plan["delai_point_minutes"] == 15


def test_delais_reglables_par_l_administrateur(client, demo, admin_token):
    url = "/api/admin/parametres"
    for cle, trop_petit in (("point_situation_critique_minutes", 4), ("point_situation_releve_minutes", 14),
                            ("point_superieur_critique_minutes", 14), ("point_superieur_releve_minutes", 59)):
        assert client.patch(url, headers=auth(admin_token), json={cle: trop_petit}).status_code == 422, cle
    res = client.patch(url, headers=auth(admin_token), json={"point_situation_critique_minutes": 10,
                                                              "point_superieur_critique_minutes": 60})
    assert res.status_code == 200
    plan = _plan(client, demo, "C4", gravite="critique")
    assert (plan["delai_point_minutes"], plan["delai_superieur_minutes"]) == (10, 60)
    # Les délais de l'urgence normale restent ceux d'avant (compatibilité).
    assert res.json()["point_situation_minutes"] == 30 and res.json()["point_superieur_minutes"] == 360


# ---------------------------------------------------------------------- plusieurs plans sur un territoire


def test_deux_plans_de_types_differents_et_doublon_refuse(client, demo):
    apc = demo("apc.elkseur")
    feu = _plan(client, demo, "C4")
    crue = _plan(client, demo, "C2")
    assert feu["territoire"]["id"] == crue["territoire"]["id"] and feu["id"] != crue["id"]
    # Même type sur le même territoire : doublon refusé.
    doublon = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Encore un feu."})
    assert doublon.status_code == 409 and "un seul plan par type" in doublon.json()["detail"]
    actifs = client.get("/api/plans/actifs", headers=auth(apc)).json()
    assert {p["type"]["code"] for p in actifs if p["territoire"]["nom"] == "El Kseur"} == {"C2", "C4"}
    # Le citoyen voit les deux plans qui couvrent sa commune.
    situation = client.get("/api/situation", headers=auth(demo("citoyen.elkseur"))).json()
    assert {p["plan"]["id"] for p in situation["plans"]} == {feu["id"], crue["id"]}
    # Avec deux plans actifs, la demande du plan de wilaya doit préciser le type.
    assert client.post("/api/demandes", headers=auth(apc), json={"motif": "Moyens insuffisants."}).status_code == 422
    demande = client.post("/api/demandes", headers=auth(apc), json={"motif": "Moyens insuffisants.", "type_code": "C2"})
    assert demande.status_code == 201 and demande.json()["type"] is not None
    # Une seconde demande du même type attend déjà : refus ; une demande de l'autre type passe.
    assert client.post("/api/demandes", headers=auth(apc), json={"motif": "Encore.", "type_code": "C2"}).status_code == 409
    assert client.post("/api/demandes", headers=auth(apc), json={"motif": "Le feu aussi.", "type_code": "C4"}).status_code == 201
    # Le wali déclenche le plan de wilaya « inondation » : il englobe le plan communal du même type seulement.
    wilaya = client.post("/api/plans", headers=auth(demo("wali")), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."})
    assert wilaya.status_code == 201, wilaya.text
    assert {p["id"] for p in wilaya.json()["plans_englobes"]} == {crue["id"]}
    assert client.get(f"/api/plans/{feu['id']}", headers=auth(apc)).json()["plan_englobant"] is None


def test_les_donnees_des_deux_plans_ne_se_melangent_pas(client, demo):
    apc = demo("apc.elkseur")
    feu = _plan(client, demo, "C4")
    # Un signalement d'inondation alors que seul le plan « feu » est actif : la demande du plan « inondation » est
    # possible (un plan d'un autre type ne la rend pas sans objet).
    _, iid = _intervention_el_kseur(client, demo, categorie="inondation")
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(demo("resp.m1.elkseur")),
                       json={"motif": "L'eau monte."}).status_code == 200
    res = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo("pcf.elkseur")), json={"motif": "Crue."})
    assert res.status_code == 200, res.text
    demande = res.json()["demande"]
    res = client.post(f"/api/demandes/{demande['id']}/traiter", headers=auth(apc), json={"accepter": True, "evacuation": EVAC_DECL})
    assert res.status_code == 200, res.text
    crue_id = res.json()["plan"]["id"]
    # Un signalement de feu, avec son intervention.
    _, iid_feu = _intervention_el_kseur(client, demo, categorie="incendie_foret")

    # Tableau de situation : chaque plan ne compte que les interventions de son type.
    def interventions(plan_id):
        lignes = client.get(f"/api/plans/{plan_id}/tableau-situation", headers=auth(apc)).json()["modules"]
        return {i["id"] for ligne in lignes for i in ligne["interventions"]}

    assert interventions(feu["id"]) == {iid_feu}
    assert interventions(crue_id) == {iid}

    # Points de situation : envoyés à un plan, ils ne paraissent pas dans l'autre.
    pco = demo("resp.m1.elkseur")
    assert client.post(f"/api/plans/{feu['id']}/points-situation", headers=auth(pco), json=POINT).status_code == 201
    assert len(client.get(f"/api/plans/{feu['id']}/points-situation", headers=auth(pco)).json()) == 1
    assert client.get(f"/api/plans/{crue_id}/points-situation", headers=auth(pco)).json() == []


def test_un_exercice_ne_prend_jamais_les_donnees_d_un_plan_reel(client, demo):
    """Relecture L1 : un exercice déclenché AVANT un plan réel d'un autre type ne lui prend aucun signalement réel
    (sans type couvert par les deux plans : il irait sinon au plus ancien, l'exercice)."""
    apc = demo("apc.elkseur")
    res = client.post("/api/plans", headers=auth(apc),
                      json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Exercice inondation annuel.", "exercice": True})
    assert res.status_code == 201, res.text
    exercice = res.json()
    assert exercice["exercice"] is True
    reel = _plan(client, demo, "C4")
    # Accident de la route (C10) : aucun des deux plans ne couvre ce type.
    _, iid = _intervention_el_kseur(client, demo, categorie="accident_route")
    _, iid_feu = _intervention_el_kseur(client, demo, categorie="incendie_foret")

    def interventions(plan_id):
        lignes = client.get(f"/api/plans/{plan_id}/tableau-situation", headers=auth(apc)).json()["modules"]
        return {i["id"] for ligne in lignes for i in ligne["interventions"]}

    # Le plan réel garde toutes les données réelles de son territoire, comme s'il était seul.
    assert {iid, iid_feu} <= interventions(reel["id"])
    # Rapport de levée et main courante utilisent la même règle : aucun filtre pour le plan réel (l'exercice n'est pas
    # un concurrent), et l'exercice ne voit le plan réel pas davantage comme un concurrent.
    from app.core import database
    from app.modules.plans.perimetre import condition_signalements, plans_concurrents

    with database.new_session() as db:
        plan_reel, plan_exercice = db.get(Plan, reel["id"]), db.get(Plan, exercice["id"])
        # Lot 1 (18/12) : sans concurrent, le plan réel ne filtre que la nature (jamais un signalement d'exercice).
        condition = str(condition_signalements(db, plan_reel))
        assert plans_concurrents(db, plan_reel) == [] and "exercice" in condition and "type_code" not in condition
        assert plans_concurrents(db, plan_exercice) == []


def test_un_exercice_ne_cache_jamais_l_alerte_reelle_au_citoyen(client, demo, db):
    """Relecture du 22/12 : le bandeau du citoyen montrait l'exercice de sa commune à la place de la vraie alerte."""
    from app.modules.auth.models import User
    from app.modules.territoires.models import Territoire

    citoyen, voisin = demo("citoyen.elkseur"), demo("apc.a")
    voisine = db.scalar(select(Territoire).where(Territoire.nom == "Amizour"))
    autre = db.scalar(select(Territoire).where(Territoire.nom == "Oued Ghir"))
    db.scalar(select(User).where(User.email == "apc.a@cadm.dz")).territoire_id = voisine.id
    db.commit()

    def declencher(token, code, exercice):
        res = client.post("/api/plans", headers=auth(token),
                          json={**evac_decl(code), "type_code": code, "motif": "Motif.", "exercice": exercice})
        assert res.status_code == 201, res.text

    declencher(voisin, "C2", False)
    declencher(demo("apc.elkseur"), "C4", True)
    vue = client.get("/api/situation", headers=auth(citoyen)).json()
    assert vue["plan"] is None and vue["plans"] == [] and vue["en_alerte"] is True
    assert vue["alerte_source"]["exercice"] is False and vue["type_code"] == "C2"
    # Une commune voisine de l'exercice seulement n'est pas en alerte.
    declare = client.get("/api/situation", headers=auth(citoyen), params={"commune_id": autre.id}).json()
    assert declare["alerte_source"] is None or declare["alerte_source"]["exercice"] is False


def test_le_front_sonne_et_titre_le_changement_de_gravite():
    """GRAVITE_PLAN : un bip (pas une sirène) et un titre en français et en arabe."""
    import re
    from pathlib import Path

    front = Path(__file__).resolve().parents[2] / "frontend" / "src"
    orsec = front / "domain" / "orsec.ts"
    if not orsec.exists():
        return
    texte = orsec.read_text(encoding="utf-8")
    bip = re.search(r"export const EVENEMENTS_BIP = \[(.*?)\];", texte, re.S).group(1)
    sirene = re.search(r"export const EVENEMENTS_SIRENE = \[(.*?)\];", texte, re.S).group(1)
    assert '"GRAVITE_PLAN"' in bip and '"GRAVITE_PLAN"' not in sirene
    i18n = (front / "application" / "i18n" / "gravite.ts").read_text(encoding="utf-8")
    assert i18n.count('"alerte.titre.GRAVITE_PLAN"') == 2
