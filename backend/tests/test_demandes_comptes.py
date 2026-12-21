"""Agents sans compte : le PCF obtient la liste (CSV) et demande à l'administrateur de créer les comptes.
E-mail par défaut nomprenom@cadm.dz ; mot de passe initial : nomprenom, l'année de création, un tiret et un code de 6
caractères tiré du secret du serveur (suite 12, tâche 97)."""

import re
from datetime import UTC, datetime

from app.modules.redaction.demandes_comptes import mot_de_passe_initial
from tests.conftest import auth, login

AMINE = {"nom": "Haddad", "prenom": "Amine", "fonction": "Chef d'équipe", "categorie": "maitrise",
         "telephone": "0550 11 22 33", "telephone2": "0770112233"}
LILA = {"nom": "Aït Ali", "prenom": "Lila", "fonction": "Agent", "telephone": "0550112244", "telephone2": "0770112244"}


def _events(client, token) -> list[str]:
    return [n["evenement"] for n in client.get("/api/notifications", headers=auth(token)).json()]


def _fiche(client, demo, sg="sg.bejaia", module=2) -> str:
    plan = client.post("/api/plans-orsec", headers=auth(demo(sg)), json={})
    plan = plan.json() if plan.status_code == 201 else next(
        p for p in client.get("/api/plans-orsec", headers=auth(demo(sg))).json() if p["etat"] == "en_redaction")
    return f"/api/fiches/{next(f['id'] for f in plan['fiches'] if f['module_numero'] == module)}"


def test_pcf_requests_missing_accounts_and_the_admin_creates_them(client, demo, admin_token):
    pcf = demo("pcf.m2.bejaia")
    url = _fiche(client, demo)
    demander = lambda personnes, envoyer=False, token=pcf, u=url: client.post(
        f"{u}/comptes-a-creer", headers=auth(token), json={"personnes": personnes, "envoyer": envoyer})
    # Vérification : e-mails proposés, rien n'est enregistré.
    res = demander([AMINE, LILA])
    assert res.status_code == 200, res.text
    corps = res.json()
    assert [l["email"] for l in corps["lignes"]] == ["haddadamine@cadm.dz", "aitalilila@cadm.dz"]
    assert corps["erreurs"] == [] and corps["demande"] is None
    assert corps["lignes"][0]["telephone"] == "0550112233" and corps["lignes"][1]["categorie"] == "execution"
    assert corps["lignes"][0]["commune"] == "Béjaïa" and corps["lignes"][0]["mot_de_passe_initial"] is None
    # Contrôles : numéro invalide, deux fois le même, numéro d'un autre compte, nom, catégorie ; doublon de ligne.
    pris = client.get("/api/auth/me", headers=auth(demo("agent.m2.bejaia"))).json()["telephone"]
    mauvais = [{**AMINE, "telephone2": "12"}, {**AMINE, "telephone2": AMINE["telephone"]}, {**AMINE, "telephone": pris},
               {**AMINE, "nom": "H4ddad"}, {**AMINE, "categorie": "chef"}]
    res = demander(mauvais).json()
    assert len(res["erreurs"]) == 5 and res["lignes"] == []
    assert "appartient déjà" in res["erreurs"][2]["message"]
    doublon = demander([AMINE, AMINE]).json()
    assert len(doublon["lignes"]) == 1 and "deux fois" in doublon["erreurs"][0]["message"]
    assert demander([AMINE, {**AMINE, "nom": "X1"}], envoyer=True).status_code == 422  # une erreur bloque l'envoi
    # Seul le PCF désigné de la fiche demande.
    assert demander([AMINE], token=demo("sg.bejaia")).status_code == 403
    assert demander([AMINE], token=demo("pcf.m3.bejaia")).status_code == 404
    # Envoi : l'administrateur de la wilaya est notifié ; une seconde demande pour la même personne attend la première.
    envoi = demander([AMINE, LILA], envoyer=True)
    assert envoi.status_code == 200, envoi.text
    demande = envoi.json()["demande"]
    assert demande["etat"] == "en_attente" and demande["peut_traiter"] is False and len(demande["lignes"]) == 2
    assert "DEMANDE_COMPTES" in _events(client, admin_token)
    assert "déjà demandée" in demander([AMINE]).json()["erreurs"][0]["message"]
    # Fichier CSV, cloisonnement.
    csv = client.get(f"/api/demandes-comptes/{demande['id']}/csv", headers=auth(pcf))
    assert csv.status_code == 200 and "haddadamine@cadm.dz" in csv.text
    assert csv.text.lstrip("﻿").startswith("nom;prenom;email;mot_de_passe_initial")
    assert client.get(f"/api/demandes-comptes/{demande['id']}", headers=auth(demo("pcf.m3.bejaia"))).status_code == 404
    assert client.get("/api/demandes-comptes", headers=auth(demo("pcf.m3.bejaia"))).json() == []
    liste = client.get("/api/demandes-comptes", headers=auth(admin_token)).json()
    assert liste[0]["id"] == demande["id"] and liste[0]["peut_traiter"] is True
    traiter = f"/api/demandes-comptes/{demande['id']}/traiter"
    assert client.post(traiter, headers=auth(pcf), json={"creer": True}).status_code == 403
    # L'administrateur crée les comptes : e-mail par défaut, mot de passe nomprenom + année, module et commune du PCF.
    ok = client.post(traiter, headers=auth(admin_token), json={"creer": True})
    assert ok.status_code == 200, ok.text
    annee = datetime.now(UTC).year
    lignes = ok.json()["lignes"]
    assert ok.json()["etat"] == "traitee" and all(l["statut"] == "cree" and l["compte_id"] for l in lignes)
    # Tâche 97 : nomprenom + année + « - » + code de 6 caractères tiré du secret du serveur (pas devinable).
    passes = [l["mot_de_passe_initial"] for l in lignes]
    assert passes == [mot_de_passe_initial("Haddad", "Amine", annee, lignes[0]["email"]),
                      mot_de_passe_initial("Aït Ali", "Lila", annee, lignes[1]["email"])]
    assert all(re.fullmatch(rf"[a-z]+{annee}-[a-z2-7]{{6}}", p) for p in passes)
    ancienne = client.post("/api/auth/login", json={"email": "haddadamine@cadm.dz", "mot_de_passe": f"haddadamine{annee}"})
    assert ancienne.status_code == 401
    moi = client.get("/api/auth/me", headers=auth(login(client, "haddadamine@cadm.dz", passes[0]))).json()
    assert (moi["role_code"], moi["module_numero"], moi["territoire_nom"], moi["telephone2"]) == ("agent_module", 2, "Béjaïa", "0770112233")
    assert moi["nom_complet"] == "Amine Haddad"
    assert "COMPTES_CREES" in _events(client, pcf)
    assert passes[0] in client.get(f"/api/demandes-comptes/{demande['id']}/csv", headers=auth(admin_token)).text
    assert client.post(traiter, headers=auth(admin_token), json={"creer": True}).status_code == 409
    # Les nouveaux comptes sont proposés au PCF ; on ne redemande pas une personne qui a déjà son compte.
    comptes = client.get(f"{url}/comptes", headers=auth(pcf)).json()
    amine = next(c for c in comptes if c["email"] == "haddadamine@cadm.dz")
    assert (amine["prenom"], amine["nom"]) == ("Amine", "Haddad")
    autres_numeros = {**AMINE, "telephone": "0550998877", "telephone2": "0770998877"}
    assert "a déjà un compte" in demander([autres_numeros]).json()["erreurs"][0]["message"]
    # Homonyme dans un autre module : l'adresse suivante libre.
    url3 = _fiche(client, demo, module=3)
    assert demander([autres_numeros], token=demo("pcf.m3.bejaia"), u=url3).json()["lignes"][0]["email"] == "haddadamine2@cadm.dz"


def test_csv_import_lists_agents_without_account_and_the_admin_can_refuse(client, demo, admin_token):
    pcf = demo("pcf.m2.bejaia")
    url = _fiche(client, demo)
    csv = ("email;nom;prenom;fonction;categorie;telephone;telephone2\n"
           "agent.m2.bejaia@cadm.dz;;;Chef d'équipe;maitrise;;\n"
           ";Haddad;Amine;Secouriste;;0550 11 22 33;0770112233\n"
           ";Ouali;;Agent;;;\n"
           ";Saidi;Karim;Agent;;0550;0770112255\n")
    apercu = client.post(f"{url}/import", headers=auth(pcf), files={"fichier": ("agents.csv", csv.encode(), "text/csv")}).json()
    assert [p["email"] for p in apercu["lignes"]] == ["agent.m2.bejaia@cadm.dz"]
    assert [(p["email"], p["ligne"], p["fonction"]) for p in apercu["a_creer"]] == [("haddadamine@cadm.dz", 3, "Secouriste")]
    assert [e["ligne"] for e in apercu["erreurs"]] == [4, 5] and apercu["erreurs"][1]["message"].startswith("Sans compte")
    envoi = client.post(f"{url}/comptes-a-creer", headers=auth(pcf), json={"personnes": apercu["a_creer"], "envoyer": True})
    assert envoi.status_code == 200, envoi.text
    traiter = f"/api/demandes-comptes/{envoi.json()['demande']['id']}/traiter"
    assert client.post(traiter, headers=auth(admin_token), json={"creer": False}).status_code == 400  # motif exigé
    refus = client.post(traiter, headers=auth(admin_token), json={"creer": False, "motif": "Agent muté dans une autre wilaya."})
    assert refus.json()["etat"] == "refusee" and refus.json()["lignes"][0]["statut"] == "refuse"
    assert "COMPTES_REFUSES" in _events(client, pcf)
    # Après un refus, la personne peut être redemandée ; aucun compte n'a été créé.
    assert client.post(f"{url}/comptes-a-creer", headers=auth(pcf), json={"personnes": apercu["a_creer"]}).json()["erreurs"] == []
    assert client.post("/api/auth/login", json={"email": "haddadamine@cadm.dz", "mot_de_passe": "haddadamine2026"}).status_code == 401


def test_wilaya_pcf_chooses_the_commune_of_each_agent(client, demo):
    url = _fiche(client, demo, sg="sg.wilaya")
    pcf = demo("directeur.m2")
    res = client.post(f"{url}/comptes-a-creer", headers=auth(pcf), json={"personnes": [AMINE]}).json()
    assert "commune" in res["erreurs"][0]["message"]
    communes = {c["nom"]: c["id"] for c in client.get("/api/demandes-comptes/communes", headers=auth(pcf)).json()}
    assert "El Kseur" in communes and "Béjaïa" in communes
    res = client.post(f"{url}/comptes-a-creer", headers=auth(pcf), json={"personnes": [{**AMINE, "commune_id": communes["El Kseur"]}]}).json()
    assert res["erreurs"] == [] and res["lignes"][0]["commune"] == "El Kseur"
