"""L'administrateur gère sa wilaya (comptes, communes, voisinage, historique des signalements) ;
moyens matériels des modules ; paramètres réduits au délai de relance."""

from app.modules.signalements.groupes import RAYONS_DEFAUT
from tests.conftest import auth, create_signalement, login, territoire_id

DEMO = "Test-Demo-2026!"


def _id(client, admin_token, email):
    rows = client.get("/api/utilisateurs", headers=auth(admin_token), params={"q": email}).json()
    return rows[0]["id"] if rows else None


def test_admin_only_sees_and_manages_his_wilaya(client, demo, admin_token):
    me = client.get("/api/auth/me", headers=auth(admin_token)).json()
    assert me["territoire_nom"] == "Béjaïa" and me["territoire_niveau"] == "wilaya"
    # limit=200 : la liste est paginée, on demande la page maximale pour vérifier l'ensemble des comptes.
    emails = {u["email"] for u in client.get("/api/utilisateurs", headers=auth(admin_token), params={"limit": 200}).json()}
    assert "resp.m1.elkseur@cadm.dz" in emails and "wali@cadm.dz" in emails
    # Le wali de Tizi Ouzou et le ministre ne sont pas dans sa wilaya : invisibles et intouchables.
    assert "wali.15@cadm.dz" not in emails and "ministre@cadm.dz" not in emails
    wali15 = client.post("/api/auth/login", json={"email": "wali.15@cadm.dz", "mot_de_passe": DEMO}).json()
    wali15_id = client.get("/api/auth/me", headers=auth(wali15["access_token"])).json()["id"]
    assert client.get(f"/api/utilisateurs/{wali15_id}", headers=auth(admin_token)).status_code == 404
    assert client.patch(f"/api/utilisateurs/{wali15_id}", headers=auth(admin_token), json={"actif": False}).status_code == 404
    # Il ne déplace pas un compte de sa wilaya vers une autre.
    agent = _id(client, admin_token, "agent.m1.elkseur@cadm.dz")
    tizi = territoire_id(client, admin_token, "Tizi Ouzou", "wilaya")
    res = client.patch(f"/api/utilisateurs/{agent}", headers=auth(admin_token),
                       json={"role_code": "directeur_module", "territoire_id": tizi})
    assert res.status_code == 403


def test_admin_cannot_promote_to_admin(client, demo, admin_token):
    citoyen = _id(client, admin_token, "citoyen.elkseur@cadm.dz")
    wilaya = territoire_id(client, admin_token, "Béjaïa", "wilaya")
    res = client.patch(f"/api/utilisateurs/{citoyen}", headers=auth(admin_token),
                       json={"role_code": "admin", "territoire_id": wilaya})
    assert res.status_code == 403 and "administrateur" in res.json()["detail"]


def test_admin_manages_communes_and_neighbours_of_his_wilaya_only(client, demo, admin_token):
    res = client.post("/api/territoires", headers=auth(admin_token),
                      json={"nom": "Commune nouvelle (essai)", "type": "commune", "latitude": 36.70, "longitude": 4.99})
    assert res.status_code == 201 and res.json()["parent_nom"] == "Béjaïa"
    tizi = territoire_id(client, admin_token, "Tizi Ouzou", "wilaya")
    bouira = territoire_id(client, admin_token, "Bouira", "wilaya")
    assert client.post("/api/territoires", headers=auth(admin_token),
                       json={"nom": "Azazga", "type": "commune", "parent_id": tizi}).status_code == 403
    assert client.post("/api/territoires", headers=auth(admin_token),
                       json={"nom": "Wilaya X", "type": "wilaya"}).status_code == 403
    assert client.patch(f"/api/territoires/{tizi}", headers=auth(admin_token), json={"nom": "Tizi"}).status_code == 403
    # Voisinage entre deux autres wilayas : refusé ; la liste ne montre que ce qui concerne Béjaïa.
    assert client.post("/api/admin/voisinages", headers=auth(admin_token),
                       json={"territoire_a_id": tizi, "territoire_b_id": bouira}).status_code == 403
    voisinages = client.get("/api/admin/voisinages", headers=auth(admin_token)).json()
    assert voisinages and all(
        "Béjaïa" in (v["territoire_a"]["nom"], v["territoire_b"]["nom"]) or v["niveau"] == "commune" for v in voisinages
    )


def test_history_of_reports_and_ban_of_an_abusive_author(client, demo, admin_token):
    citoyen = demo("citoyen.a")
    commune = territoire_id(client, citoyen, "Commune A (test)")
    sid = create_signalement(client, citoyen, categorie="incendie_foret", commune_id=str(commune),
                             description="Faux feu de forêt pour voir si ça marche.").json()["id"]
    pco = demo("resp.m1.a")
    assert client.post(f"/api/signalements/{sid}/rejeter", headers=auth(pco),
                       json={"nature": "volontaire", "motif": "Aucun feu sur place : fausse alerte."}).status_code == 200

    assert client.get("/api/admin/signalements", headers=auth(demo("wali"))).status_code == 403
    historique = client.get("/api/admin/signalements", headers=auth(admin_token)).json()
    ligne = next(h for h in historique if h["id"] == sid)
    assert ligne["statut"] == "rejete" and ligne["motif_decision"].startswith("Aucun feu")
    assert ligne["auteur"]["email"] == "citoyen.a@cadm.dz" and ligne["auteur"]["rejetes"] == 1

    auteur = ligne["auteur"]["id"]
    # Suite 3, tâche 18 : motif prédéfini obligatoire (plus de texte libre seul) ; « autre » exige une précision.
    assert client.post(f"/api/admin/signalements/auteurs/{auteur}/bannir", headers=auth(admin_token),
                       json={"motif": ""}).status_code == 422
    assert client.post(f"/api/admin/signalements/auteurs/{auteur}/bannir", headers=auth(admin_token),
                       json={"motif": "Fausses alertes répétées."}).status_code == 422
    assert client.post(f"/api/admin/signalements/auteurs/{auteur}/bannir", headers=auth(admin_token),
                       json={"motif": "autre"}).status_code == 400
    ban = client.post(f"/api/admin/signalements/auteurs/{auteur}/bannir", headers=auth(admin_token),
                      json={"motif": "faux_repetes", "precision": "Fausses alertes répétées."})
    assert ban.status_code == 200 and ban.json()["actif"] is False
    # Le compte banni ne peut plus se connecter, ni utiliser un jeton déjà émis.
    assert client.get("/api/auth/me", headers=auth(citoyen)).status_code == 401
    assert client.post("/api/auth/login", json={"email": "citoyen.a@cadm.dz", "mot_de_passe": DEMO}).status_code == 403
    journal = client.get("/api/journal", headers=auth(admin_token), params={"action": "COMPTE_BANNI"}).json()
    details = journal[0]["details"]
    assert details["motif"] == "faux_repetes" and details["precision"] == "Fausses alertes répétées."
    assert details["motif_libelle"] == "Signalements faux à répétition"

    assert client.post(f"/api/admin/signalements/auteurs/{auteur}/reactiver", headers=auth(admin_token)).json()["actif"]
    assert login(client, "citoyen.a@cadm.dz", DEMO)


def test_parametres_only_keep_the_reminder_delay(client, admin_token):
    params = client.get("/api/admin/parametres", headers=auth(admin_token)).json()
    # OC-13 C1 (D37) : intervalle des points de situation, réglable lui aussi ; toujours aucun seuil d'escalade.
    # OC-13 C3 (D39) : délais de relance des renforts sans réponse (« immédiat », puis les autres).
    # OC-12 C4 (D30) : délai de relance d'une zone interdite que le module 2 n'a pas prise en charge.
    # OC-13 C7 (D43) : rappel d'un compte rendu non remis, appel d'un agent sans réponse.
    # L1 (11/12) : délais selon la gravité et la phase (critique, relèvement) ; les anciens = urgence normale.
    rythmes = {"point_situation_critique_minutes": 15, "point_situation_releve_minutes": 120,
               "point_superieur_critique_minutes": 120, "point_superieur_releve_minutes": 1440,
               # L4 (tâche C) : délai entre deux contrôles d'un moyen (décret 19-59, art. 46 al. 3), en mois.
               "controle_moyens_mois": 6,
               # Suite 4, tâche 27 : responsable du traitement, contact et durées de conservation (loi 25-11).
               # Responsable et contact vides tant que l'administrateur ne les renseigne pas ; durées par défaut :
               # choix de l'application.
               "responsable_traitement": None, "contact_donnees": None, "duree_signalements_mois": 24,
               "duree_comptes_inactifs_mois": 36, "duree_journal_mois": 60, "duree_ip_journal_acces_jours": 30,
               # Tâche 61 : champs des pages légales, vides tant que l'administrateur ne les renseigne pas.
               "editeur_application": None, "responsable_publication": None, "hebergeur": None,
               "numero_declaration_anpdp": None,
               # Suite 9, tâche 64 : délais indicatifs du référentiel des actions attendues (choix de l'application).
               "delai_confirmation_minutes": 10, "delai_intervention_minutes": 10, "delai_sur_place_minutes": 30,
               "delai_hors_controle_minutes": 15, "delai_engagement_minutes": 30,
               "delai_accuse_evacuation_minutes": 15, "delai_demande_pc_minutes": 30,
               # Lot 1 : qui pilote un exercice (secrétaire général par défaut).
               "pilote_exercice": "secretaire_general",
               # Suite 9, tâche 65 : poids de la note d'un exercice (choix de l'application).
               "note_poids_chaine": 40, "note_poids_modules": 40, "note_poids_autorite": 20,
               "note_poids_reactivite": 6, "note_poids_etapes": 6, "note_poids_comptes_rendus": 4,
               "note_poids_coordination": 2, "note_poids_conformite": 2,
               # Suite 11, tâche 82 : rayons de base de la zone proposée par les règles (choix de l'application).
               "zone_rayon_c1_m": 1000, "zone_rayon_c2_m": 800, "zone_rayon_c3_m": 1000, "zone_rayon_c4_m": 2000,
               "zone_rayon_c5_m": 1600, "zone_rayon_c6_m": 10_000, "zone_rayon_c7_m": 600, "zone_rayon_c8_m": 600,
               "zone_rayon_c9_m": 1200, "zone_rayon_c10_m": 600, "zone_rayon_defaut_m": 1000,
               # 25/12 : signalements d'une même catastrophe et faux signalements (choix de l'application).
               "regroupement_actif": True, "regroupement_rayons": RAYONS_DEFAUT, "signalements_max_par_heure": 10,
               "seuil_fausses_alertes": 2}
    assert params == {"delai_relance_minutes": 15, "point_situation_minutes": 30,
                      "relance_renfort_immediat_minutes": 5, "relance_renfort_minutes": 15,
                      "relance_interdiction_minutes": 10, "rappel_compte_rendu_minutes": 360,
                      "appel_sans_reponse_minutes": 15, "point_superieur_minutes": 360, **rythmes}
    res = client.patch("/api/admin/parametres", headers=auth(admin_token),
                       json={"delai_relance_minutes": 10, "seuil_escalade_wilaya": 5})
    assert res.json() == {"delai_relance_minutes": 10, "point_situation_minutes": 30,
                          "relance_renfort_immediat_minutes": 5, "relance_renfort_minutes": 15,
                          "relance_interdiction_minutes": 10, "rappel_compte_rendu_minutes": 360,
                          "appel_sans_reponse_minutes": 15, "point_superieur_minutes": 360, **rythmes}


def test_moyens_materiels_of_the_module(client, demo):
    pco = demo("resp.m1.elkseur")
    moyens = client.get("/api/moyens", headers=auth(pco)).json()
    assert moyens and {m["module_numero"] for m in moyens} == {1} and {m["commune"] for m in moyens} == {"El Kseur"}
    assert any(m["designation"].startswith("Camion-citerne feux de forêts") for m in moyens)
    # Le PCO change l'état d'un moyen et en recense un nouveau ; un autre PCO n'y touche pas.
    ccf = next(m for m in moyens if m["etat"] == "disponible")
    res = client.patch(f"/api/moyens/{ccf['id']}", headers=auth(pco), json={"etat": "engage"})
    assert res.status_code == 200 and res.json()["etat"] == "engage"
    assert client.patch(f"/api/moyens/{ccf['id']}", headers=auth(demo("resp.m1.bejaia")), json={"etat": "disponible"}).status_code == 404
    nouveau = client.post("/api/moyens", headers=auth(pco), json={"designation": "Drone de reconnaissance", "type": "materiel"})
    assert nouveau.status_code == 201 and nouveau.json()["commune"] == "El Kseur" and nouveau.json()["module_numero"] == 1
    # Le PCO du module 2 ne voit pas les moyens du module 1 ; le maire voit tous ceux de sa commune.
    assert all(m["module_numero"] == 2 for m in client.get("/api/moyens", headers=auth(demo("resp.m2.elkseur"))).json())
    commune = client.get("/api/moyens", headers=auth(demo("apc.elkseur"))).json()
    assert {m["commune"] for m in commune} == {"El Kseur"} and len({m["module_numero"] for m in commune}) > 1
    assert {m["commune"] for m in client.get("/api/moyens", headers=auth(demo("wali"))).json()} == {"El Kseur", "Béjaïa"}
    # Chaque module accède à ses moyens : l'agent les consulte (sans les modifier), le PCF les recense comme le PCO.
    agent = demo("agent.m1.elkseur")
    vus = client.get("/api/moyens", headers=auth(agent)).json()
    assert vus and {m["module_numero"] for m in vus} == {1} and {m["commune"] for m in vus} == {"El Kseur"}
    assert client.post("/api/moyens", headers=auth(agent), json={"designation": "Essai", "type": "materiel"}).status_code == 403
    assert client.patch(f"/api/moyens/{ccf['id']}", headers=auth(agent), json={"etat": "disponible"}).status_code == 403
    pcf = demo("pcf.elkseur")
    lot = client.post("/api/moyens", headers=auth(pcf), json={"designation": "Tuyaux d'incendie", "type": "materiel", "quantite": 40})
    assert lot.status_code == 201 and lot.json()["quantite"] == 40 and lot.json()["module_numero"] == 1
    assert client.patch(f"/api/moyens/{lot.json()['id']}", headers=auth(pcf), json={"quantite": 38}).json()["quantite"] == 38
    assert client.patch(f"/api/moyens/{lot.json()['id']}", headers=auth(demo("pcf.m2.elkseur")), json={"etat": "engage"}).status_code == 404
    assert client.post("/api/moyens", headers=auth(pcf), json={"designation": "Essai", "type": "materiel", "quantite": 0}).status_code == 422
    # Le PCF de wilaya du module 1 voit les moyens de son module dans toutes les communes.
    assert {m["commune"] for m in client.get("/api/moyens", headers=auth(demo("directeur.m1"))).json()} == {"El Kseur", "Béjaïa"}
    # Le citoyen n'y a pas accès ; le maire consulte sans modifier.
    assert client.get("/api/moyens", headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert client.patch(f"/api/moyens/{ccf['id']}", headers=auth(demo("apc.elkseur")), json={"etat": "disponible"}).status_code == 403
