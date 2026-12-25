"""OC-13 C4 (D40) : main courante du plan, chronologie horodatée tenue automatiquement depuis le déclenchement, en
lecture seule par l'autorité et par les PCF et PCO des modules mobilisés ; reprise dans le rapport de levée.

Plan de feux de forêt (C4) à El Kseur : modules mobilisés en urgence 1 à 4 et 6 à 13 (le module 5 ne
l'est pas)."""

import re

from tests.conftest import EVAC_DECL, auth, territoire_id
from tests.levee import remettre_comptes_rendus
from tests.lire_pdf import texte_continu
from tests.renfort_validation import envoyer_renfort, renforts_a_decider, valider_renforts

MOTIF_HC = "Motif-hors-controle-confidentiel"
MOTIF_MODULE = "Motif-module-supplementaire-confidentiel"
BESOINS = "Besoins-confidentiels-du-PCO"
URL = "/api/plans/{}/main-courante"


def _plan(client, demo, exercice=False, autorite="apc.elkseur"):
    res = client.post("/api/plans", headers=auth(demo(autorite)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _moi(client, token):
    return client.get("/api/auth/me", headers=auth(token)).json()


def _signaler(client, demo, commune="El Kseur", latitude="36.68"):
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Le feu avance vers les maisons du village.",
        "commune_id": str(territoire_id(client, citoyen, commune)), "latitude": latitude, "longitude": "4.85",
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _confirmer(client, demo, sid, pco="resp.m1.elkseur"):
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(pco)), json={"gravite": 3})
    assert res.status_code == 200, res.text


def _intervenir(client, demo, sid, pco="resp.m1.elkseur", agent="agent.m1.elkseur"):
    res = client.post("/api/interventions", headers=auth(demo(pco)),
                      json={"signalement_id": sid, "agents": [_moi(client, demo(agent))["id"]]})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _lire(client, token, pid, **params):
    res = client.get(URL.format(pid), headers=auth(token), params=params)
    assert res.status_code == 200, res.text
    return res.json()


def _tout(client, token, pid, **params):
    return _lire(client, token, pid, limit=200, **params)["entrees"]


def _crise(client, demo):
    """Avant le plan : une alerte confirmée et une intervention (hors main courante). Puis le plan, et pendant le plan :
    alerte confirmée, intervention, renfort du module 3 validé par le PCF puis accepté (le module 3 est engagé),
    hors de contrôle, point de situation, module 8 engagé par son PCF (L1 : le module supplémentaire D42 est retiré),
    passage en relèvement. Une alerte d'une autre commune (Béjaïa) ne concerne pas le plan."""
    avant = _signaler(client, demo)
    _confirmer(client, demo, avant)
    _intervenir(client, demo, avant)
    pid = _plan(client, demo)
    # Un autre feu, 8 km plus loin : au même endroit, il rejoindrait la première alerte (regroupement du 25/12).
    sid = _signaler(client, demo, latitude="36.75")
    _confirmer(client, demo, sid)
    # Un agent n'a qu'une mission à la fois (correction du 9 décembre) : un autre agent pour cette intervention.
    iid = _intervenir(client, demo, sid, agent="agent2.m1.elkseur")
    pco = demo("resp.m1.elkseur")
    modules = {m["numero"]: m["id"] for m in client.get("/api/referentiel", headers=auth(pco)).json()["modules"]}
    res = client.post(f"/api/interventions/{iid}/renforts", headers=auth(pco),
                      json={"renforts": [{"module_id": modules[3], "missions": [{"texte": "Envoyez une ambulance."}]}]})
    assert res.status_code == 200, res.text
    valider_renforts(client, demo("pcf.elkseur"), iid)
    # L4 : le PCF du module 3 accepte en envoyant ses agents.
    pcf3 = demo("pcf.m3.elkseur")
    rid = renforts_a_decider(client, pcf3)[0]["id"]
    res = envoyer_renfort(client, pcf3, rid, [_moi(client, demo("agent.m3.elkseur"))["id"]])
    assert res.status_code == 200, res.text
    res = client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(pco), json={"motif": MOTIF_HC})
    assert res.status_code == 200, res.text
    res = client.post(f"/api/plans/{pid}/points-situation", headers=auth(pco),
                      json={"deces": 1, "blesses": 3, "sinistres": 12, "heberges": 8, "precision_moyens": BESOINS,
                            "besoins_modules": [{"module_numero": 8, "missions": ["M8-X-001"], "precision": BESOINS}]})
    assert res.status_code == 201, res.text
    apc = demo("apc.elkseur")
    assert client.post(f"/api/plans/{pid}/modules", headers=auth(apc), json={"module_numero": 5, "motif": MOTIF_MODULE}
                       ).status_code in (404, 405)
    res = client.post(f"/api/plans/{pid}/modules/8/engager", headers=auth(demo("pcf.m8.elkseur")),
                      json={"motif_code": "necessite_evidente", "precision": MOTIF_MODULE})
    assert res.status_code == 200, res.text
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    # Alerte d'une autre commune, pendant le plan : hors du territoire du plan communal.
    ailleurs = _signaler(client, demo, "Béjaïa")
    _confirmer(client, demo, ailleurs, pco="resp.m1.bejaia")
    return {"pid": pid, "avant": avant, "sid": sid, "iid": iid, "ailleurs": ailleurs}


# ---------------------------------------------------------------------- contenu, ordre, libellés


def test_chronologie_du_plan_dans_l_ordre_avec_des_libelles_lisibles(client, demo):
    c = _crise(client, demo)
    lignes = _tout(client, demo("apc.elkseur"), c["pid"])
    titres = [e["titre"] for e in lignes]
    # Dans l'ordre : déclenchement d'abord, puis les événements du plan et de son territoire, le passage en relèvement.
    assert titres[0] == "Déclenchement du plan"
    for attendu in ("Signalement confirmé par la Protection civile", "Modules d'intervention prévenus",
                    "Intervention lancée", "Renfort demandé", "Renfort accepté", "Situation déclarée hors de contrôle",
                    "Point de situation d'un module", "Module engagé sur le terrain",
                    "Renfort validé par le PCF et transmis",
                    "Changement de phase", "Comptes rendus demandés aux modules"):
        assert attendu in titres, (attendu, titres)
    dates = [e["date"] for e in lignes]
    assert dates == sorted(dates)
    assert titres.index("Intervention lancée") < titres.index("Renfort demandé") < titres.index("Renfort accepté")
    assert titres.index("Situation déclarée hors de contrôle") < titres.index("Changement de phase")
    # Catégories attendues, avec leur libellé ; jamais de code brut dans les textes affichés.
    categories = {e["categorie"] for e in lignes}
    assert {"phase", "signalement", "intervention", "renfort", "hors_controle", "point_situation", "compte_rendu",
            "module"} <= categories
    for e in lignes:
        for texte in (e["titre"], e["libelle"], e["categorie_libelle"], e["acteur"]):
            assert texte and not re.search(r"\b[A-Z]{2,}_[A-Z_]+\b", texte), texte
    par_titre = {e["titre"]: e for e in lignes}
    confirme = par_titre["Signalement confirmé par la Protection civile"]
    assert f"SIG-{c['sid']:05d}" in confirme["libelle"] and "gravité grave" in confirme["libelle"]
    assert confirme["territoire"]["nom"] == "El Kseur" and confirme["module_numero"] == 1
    renfort = par_titre["Renfort demandé"]
    assert renfort["module_numero"] == 3 and f"INT-{c['iid']:04d}" in renfort["libelle"]
    assert par_titre["Renfort accepté"]["module_numero"] == 3
    # Le PCF d'El Kseur a été prévenu du hors de contrôle : la ligne le dit.
    assert par_titre["Situation déclarée hors de contrôle"]["libelle"].endswith("; le PCF est prévenu.")
    point = par_titre["Point de situation d'un module"]
    assert "1 décès" in point["libelle"] and "12 sinistré(s)" in point["libelle"]
    # Besoin choisi dans la liste (mission prédéfinie du module 8) : repris ; la précision dictée ne l'est pas.
    assert "Besoins : module 8 (Envoyez un engin pour dégager la route)." in point["libelle"]
    assert point["module_numero"] == 1 and point["acteur"] == "PCO du module 1 — El Kseur"
    # Le module 3 a été engagé en acceptant le renfort, puis le module 8 par son PCF (motif de la liste, sans la
    # précision dictée).
    engages = [e for e in lignes if e["titre"] == "Module engagé sur le terrain"]
    assert [e["module_numero"] for e in engages] == [3, 8]
    assert engages[0]["acteur"] == "PCF du module 3 — El Kseur"  # L4 : le PCF du module 3 a accepté le renfort
    assert engages[1]["acteur"] == "PCF du module 8 — El Kseur" and "nécessité évidente" in engages[1]["libelle"]
    valide = par_titre["Renfort validé par le PCF et transmis"]
    assert valide["module_numero"] == 3 and valide["acteur"] == "PCF du module 1 — El Kseur"
    assert "relèvement" in par_titre["Changement de phase"]["libelle"]
    assert par_titre["Changement de phase"]["categorie_libelle"] == "Phases du plan"


def test_perimetre_depuis_le_declenchement_et_territoire_du_plan(client, demo):
    c = _crise(client, demo)
    lignes = _tout(client, demo("apc.elkseur"), c["pid"])
    textes = " ".join(e["libelle"] for e in lignes)
    # L'alerte et l'intervention d'avant le déclenchement, et l'alerte d'une autre commune, n'y sont pas.
    assert f"SIG-{c['avant']:05d}" not in textes and f"SIG-{c['ailleurs']:05d}" not in textes
    # Interventions lancées pendant le plan : celle de la Protection civile et celle du module 3 venu en renfort.
    lancees = [e for e in lignes if e["titre"] == "Intervention lancée"]
    assert sorted(e["module_numero"] for e in lancees) == [1, 3]
    assert all(f"SIG-{c['sid']:05d}" in e["libelle"] for e in lancees)
    # Les réponses des agents à leur appel restent dans le rapport, pas dans la main courante.
    assert "Agent présent" not in [e["titre"] for e in lignes]


def test_aucune_donnee_personnelle_ni_texte_libre(client, demo):
    c = _crise(client, demo)
    citoyen = _moi(client, demo("citoyen.elkseur"))
    noms = [citoyen["nom_complet"]] + [_moi(client, demo(n))["nom_complet"] for n in
                                       ("resp.m1.elkseur", "resp.m3.elkseur", "apc.elkseur", "agent.m1.elkseur")]
    telephones = [t for t in (citoyen.get("telephone"), citoyen.get("telephone2")) if t]
    for lecteur in ("apc.elkseur", "resp.m4.elkseur"):
        brut = client.get(URL.format(c["pid"]), headers=auth(demo(lecteur)), params={"limit": 200}).text
        for interdit in [*noms, *telephones, MOTIF_HC, MOTIF_MODULE, BESOINS, "Le feu avance", "36.68", "4.85",
                         "Envoyez une ambulance."]:
            assert interdit not in brut, (lecteur, interdit)


# ---------------------------------------------------------------------- pagination, filtre, ordre


def test_pagination_filtre_et_ordre(client, demo):
    c = _crise(client, demo)
    token = demo("pcf.elkseur")
    toutes = _tout(client, token, c["pid"])
    page1 = _lire(client, token, c["pid"], limit=3, offset=0)
    page2 = _lire(client, token, c["pid"], limit=3, offset=3)
    assert page1["total"] == page2["total"] == len(toutes) > 6
    assert [e["id"] for e in page1["entrees"] + page2["entrees"]] == [e["id"] for e in toutes[:6]]
    recent = _lire(client, token, c["pid"], limit=200, ordre="recent")["entrees"]
    assert [e["id"] for e in recent] == [e["id"] for e in reversed(toutes)]
    renforts = _lire(client, token, c["pid"], categorie="renfort", limit=200)
    # Demandé, validé par le PCF (L1), accepté.
    assert renforts["total"] == 3 and {e["categorie"] for e in renforts["entrees"]} == {"renfort"}
    hors = _lire(client, token, c["pid"], categorie="hors_controle")
    assert [e["titre"] for e in hors["entrees"]] == ["Situation déclarée hors de contrôle"]
    assert client.get(URL.format(c["pid"]), headers=auth(token), params={"categorie": "inconnue"}).status_code == 422
    assert client.get(URL.format(c["pid"]), headers=auth(token), params={"limit": 0}).status_code == 422


# ---------------------------------------------------------------------- droits


def test_lecture_par_l_autorite_et_les_modules_mobilises_seulement(client, demo):
    pid = _plan(client, demo)
    assert client.post(f"/api/plans/{pid}/points-situation", headers=auth(demo("resp.m2.elkseur")),
                       json={"deces": 0, "blesses": 1}).status_code == 201

    def statut(compte):
        return client.get(URL.format(pid), headers=auth(demo(compte))).status_code

    # Autorité du plan et niveaux supérieurs, PCF et PCO des modules mobilisés (commune et wilaya) : lecture.
    for compte in ("apc.elkseur", "wali", "ministre", "pcf.elkseur", "pcf.m4.elkseur", "resp.m1.elkseur",
                   "resp.m4.elkseur", "directeur.m1"):
        assert statut(compte) == 200, compte
    # Le PCO lit la main courante du plan, mais seulement les points de situation de son module (règle de D37) ;
    # le PCF et l'autorité les lisent tous.
    point = "Point de situation d'un module"
    m4 = _lire(client, demo("resp.m4.elkseur"), pid, limit=200)
    assert m4["entrees"][0]["titre"] == "Déclenchement du plan"
    assert point not in [e["titre"] for e in m4["entrees"]]
    assert _lire(client, demo("resp.m4.elkseur"), pid, categorie="point_situation")["total"] == 0
    for compte in ("resp.m2.elkseur", "pcf.m4.elkseur", "apc.elkseur"):
        assert point in [e["titre"] for e in _tout(client, demo(compte), pid)], compte
    # Module non mobilisé, agent, citoyen, secrétaire général, administrateur : refus ; autre commune : 404.
    for compte in ("resp.m5.elkseur", "pcf.m5.elkseur", "agent.m1.elkseur", "citoyen.elkseur"):
        assert statut(compte) == 403, compte
    assert statut("sg.elkseur") in (403, 404)
    for compte in ("apc.bejaia", "resp.m1.bejaia"):
        assert statut(compte) == 404, compte
    assert client.get(URL.format(999999), headers=auth(demo("wali"))).status_code == 404
    # Lecture seule ; le journal reste réservé à l'administrateur.
    assert client.post(URL.format(pid), headers=auth(demo("apc.elkseur")), json={}).status_code == 405
    assert client.get("/api/journal", headers=auth(demo("apc.elkseur"))).status_code == 403
    assert client.get("/api/journal", headers=auth(demo("resp.m1.elkseur"))).status_code == 403


def test_rappel_et_retard_lisibles_par_le_pco_de_la_protection_civile_seulement(client, demo, db):
    from datetime import UTC, timedelta

    from app.modules.plans.models import Plan
    from app.modules.plans.points_situation import PointSituationService

    pid = _plan(client, demo)
    t0 = db.get(Plan, pid).declenche_le
    t0 = t0 if t0.tzinfo else t0.replace(tzinfo=UTC)
    envoyes = PointSituationService(db).rappeler(now=t0 + timedelta(minutes=61))
    assert sorted(envoyes) == [(pid, "rappel"), (pid, "retard")]
    db.commit()
    titres = ("Rappel du point de situation à la Protection civile", "Retard du point de situation signalé au PCF")
    for compte in ("resp.m1.elkseur", "pcf.elkseur", "pcf.m4.elkseur", "apc.elkseur"):
        lignes = _tout(client, demo(compte), pid)
        assert all(t in [e["titre"] for e in lignes] for t in titres), compte
        rappel = next(e for e in lignes if e["titre"] == titres[0])
        assert rappel["module_numero"] == 1 and rappel["acteur"] == "Plateforme" and "min" in rappel["libelle"]
    autre = [e["titre"] for e in _tout(client, demo("resp.m4.elkseur"), pid)]
    assert not any(t in autre for t in titres)


# ---------------------------------------------------------------------- plan de wilaya, exercice


def test_plan_de_wilaya_reprend_les_communes(client, demo):
    pid = _plan(client, demo, autorite="wali")
    sid = _signaler(client, demo, "El Kseur")
    _confirmer(client, demo, sid)
    ailleurs = _signaler(client, demo, "Béjaïa")
    _confirmer(client, demo, ailleurs, pco="resp.m1.bejaia")
    lignes = _tout(client, demo("wali"), pid)
    confirmes = {e["territoire"]["nom"] for e in lignes if e["titre"] == "Signalement confirmé par la Protection civile"}
    assert confirmes == {"El Kseur", "Béjaïa"}
    assert lignes[0]["titre"] == "Déclenchement du plan" and "wilaya" in lignes[0]["libelle"]
    # Le PCO communal d'un module mobilisé lit la main courante du plan de wilaya ; le président de l'APC, non.
    assert client.get(URL.format(pid), headers=auth(demo("resp.m1.elkseur"))).status_code == 200
    assert client.get(URL.format(pid), headers=auth(demo("apc.elkseur"))).status_code == 403


def test_exercice_marque(client, demo):
    pid = _plan(client, demo, exercice=True)
    page = _lire(client, demo("apc.elkseur"), pid)
    assert page["exercice"] is True and page["plan"]["exercice"] is True
    assert "en exercice" in page["entrees"][0]["libelle"]
    reel = _plan(client, demo, autorite="wali")
    page = _lire(client, demo("wali"), reel)
    assert page["exercice"] is False and "exercice" not in page["entrees"][0]["libelle"]


# ---------------------------------------------------------------------- reprise dans le rapport de levée


def test_rapport_de_levee_reprend_la_main_courante(client, demo):
    from app.modules.rapports.pdf import rapport_pdf

    c = _crise(client, demo)
    pid = c["pid"]
    # Un compte rendu remis par son PCF : il entre dans la main courante.
    pcf = demo("pcf.elkseur")
    cr = next(x for x in client.get("/api/comptes-rendus", headers=auth(pcf)).json() if x["plan_id"] == pid)
    assert client.post(f"/api/comptes-rendus/{cr['id']}/remettre", headers=auth(pcf),
                       json={"actions": "Actions menées."}).status_code == 200
    remettre_comptes_rendus(pid)
    apc = demo("apc.elkseur")
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    # Après la levée, une alerte de la commune n'entre plus dans la main courante du plan.
    apres = _signaler(client, demo, latitude="36.60")
    _confirmer(client, demo, apres)
    lignes = _tout(client, apc, pid)
    assert lignes[-1]["titre"] == "Levée du plan"
    assert f"SIG-{apres:05d}" not in " ".join(e["libelle"] for e in lignes)
    assert "Compte rendu d'un module remis" in [e["titre"] for e in lignes]

    wali = demo("wali")
    rapport = next(r for r in client.get("/api/rapports", headers=auth(wali)).json() if r["plan_id"] == pid)
    contenu = client.get(f"/api/rapports/{rapport['id']}", headers=auth(wali)).json()["contenu"]
    chrono = contenu["chronologie"]
    actions = [e["action"] for e in chrono]
    # Mêmes lignes que la main courante (titres), sauf les points de situation (résumés à part), plus les réponses
    # des agents ; format du PDF inchangé (date, action, acteur).
    attendues = [e["titre"] for e in lignes if e["categorie"] != "point_situation"]
    assert [a for a in actions if a not in ("Agent présent", "Agent indisponible")] == attendues
    assert "Point de situation d'un module" not in actions and contenu["points_situation"]["total"] == 1
    assert all({"date", "action", "acteur"} <= set(e) for e in chrono)
    assert [e["detail"] for e in chrono if e["action"] != "Agent présent"][0] == lignes[0]["libelle"]
    brut = texte_continu(rapport_pdf(contenu, compression=False))
    assert "Renfort accepté" in brut and "RENFORT_ACCEPTE" not in brut


# ---------------------------------------------------------------------- relecture : hors de contrôle sans PCF


def _sans_pcf(db):
    """Aucun directeur de module (PCF) actif à El Kseur ni à la wilaya de Béjaïa."""
    from app.core.access.permissions import RoleCode
    from app.modules.auth.models import User

    for compte in db.query(User).filter(User.role_code == RoleCode.DIRECTEUR_MODULE).all():
        compte.actif = False
    db.commit()


def _hors_controle(client, demo, pid, lecteur):
    sid = _signaler(client, demo)
    _confirmer(client, demo, sid)
    iid = _intervenir(client, demo, sid)
    res = client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(demo("resp.m1.elkseur")),
                      json={"motif": MOTIF_HC})
    assert res.status_code == 200, res.text
    [ligne] = _tout(client, demo(lecteur), pid, categorie="hors_controle")
    return ligne


def test_hors_controle_sans_pcf_n_annonce_pas_un_pcf_prevenu(client, demo, db):
    from app.modules.plans.main_courante import MainCouranteService
    from app.modules.plans.models import Plan

    pid = _plan(client, demo)
    _sans_pcf(db)
    ligne = _hors_controle(client, demo, pid, "apc.elkseur")
    # Plan communal déjà actif : ni PCF prévenu, ni demande de déclenchement.
    assert ligne["libelle"].endswith("; aucun PCF n'a pu être prévenu.")
    assert "est prévenu" not in ligne["libelle"]
    # Même phrase dans la chronologie du rapport de levée (même source).
    db.expire_all()
    [entree] = [e for e in MainCouranteService(db).entrees(db.get(Plan, pid), rapport=True) if e.action == "HORS_CONTROLE"]
    assert entree.libelle == ligne["libelle"]


def test_hors_controle_sans_pcf_pendant_un_plan_de_wilaya_dit_que_la_demande_part_au_president_de_l_apc(
    client, demo, db,
):
    pid = _plan(client, demo, autorite="wali")
    _sans_pcf(db)
    ligne = _hors_controle(client, demo, pid, "wali")
    # Pas de plan communal : la demande de déclenchement part au président de l'APC d'El Kseur.
    assert ligne["libelle"].endswith(
        "; aucun PCF n'a pu être prévenu : la demande de déclenchement est transmise au président de l'APC.")
    assert "le PCF est prévenu" not in ligne["libelle"]


# ---------------------------------------------------------------------- relecture : fonction au moment de l'action


def test_auteur_designe_par_sa_fonction_au_moment_de_l_action(client, demo, db):
    from app.core.access.permissions import RoleCode
    from app.modules.auth.models import User
    from app.modules.journal.models import Journal

    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    assert client.post(f"/api/plans/{pid}/points-situation", headers=auth(pco),
                       json={"deces": 0, "blesses": 2}).status_code == 201
    pco_id = _moi(client, pco)["id"]
    ligne = db.scalars(db.query(Journal).filter(Journal.action == "POINT_SITUATION", Journal.objet_id == pid)
                       .statement).one()
    assert ligne.details["fonction"] == "PCO du module 1 — El Kseur"
    # Après la levée, la désignation du compte est retirée : il redevient un compte sans rôle.
    compte = db.get(User, pco_id)
    compte.role_code, compte.module_id = RoleCode.SANS_ROLE, None
    db.commit()
    [point] = _tout(client, demo("apc.elkseur"), pid, categorie="point_situation")
    assert point["acteur"] == "PCO du module 1 — El Kseur"
    # Ligne écrite avant la recopie de la fonction (le journal est en ajout seul : on ajoute une ligne à l'ancienne) :
    # un compte réel sans fonction n'est jamais présenté comme « la plateforme ».
    db.add(Journal(acteur_id=pco_id, action="POINT_SITUATION", objet_type="plan", objet_id=pid,
                   details={k: v for k, v in ligne.details.items() if k != "fonction"}))
    db.commit()
    acteurs = [e["acteur"] for e in _tout(client, demo("apc.elkseur"), pid, categorie="point_situation")]
    assert acteurs == ["PCO du module 1 — El Kseur", "Fonction non enregistrée"]


def test_fonction_recopiee_pour_toutes_les_actions_de_la_main_courante(client, demo, db):
    from app.modules.journal.fonctions import ACTIONS_AVEC_FONCTION
    from app.modules.journal.models import Journal
    from app.modules.plans.main_courante import TITRES

    assert set(TITRES) <= ACTIONS_AVEC_FONCTION
    _crise(client, demo)
    lignes = db.scalars(db.query(Journal).filter(Journal.action.in_(tuple(TITRES)),
                                                  Journal.acteur_id.is_not(None)).statement).all()
    assert lignes and all(isinstance(ligne.details.get("fonction"), str) for ligne in lignes)
    # Les autres actions du journal ne changent pas.
    autres = db.scalars(db.query(Journal).filter(Journal.action.not_in(tuple(ACTIONS_AVEC_FONCTION))).statement).all()
    assert all("fonction" not in (ligne.details or {}) for ligne in autres)
