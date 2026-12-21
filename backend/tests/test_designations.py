"""OC-10 (sprint 6) : désignations en cascade, contrôlées par le serveur.

- D10 (EQ02-346) : l'autorité du territoire (le wali pour la wilaya, le président de l'APC pour la commune ; décret
  19-59, art. 43, règle du 03/12/2026) désigne le directeur (PCF) de chacun des 13 modules parmi les comptes existants ;
  le directeur reçoit alors ses droits. Journal des désignations. Le secrétaire général ne désigne plus (403).
  Un compte déjà rattaché à un module n'est désigné que dans ce module.
- D11 (EQ02-347) : le directeur désigne ses deux suppléants (PCO).
- D12 (EQ02-348) : le directeur recense ses moyens humains (agents) ; les moyens matériels restent dans « Moyens ».
- D17 (EQ02-353, serveur) : l'administrateur ne donne plus les rôles de module ; il crée les comptes sans rôle.
"""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import database
from app.modules.designations.models import Designation
from app.modules.journal.models import Journal
from tests.conftest import EVAC_DECL, auth, login, register
from tests.oc10 import Scene, amizour

SANTE = "Directeur de la Santé et de la Population — PCF du module 3"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    """Toujours le 29/11/2026 (S2 2026 en cours, préparation de S1 2027 ouverte depuis le 15/11/2026)."""
    return jour


def _journal(action: str) -> list[Journal]:
    with database.new_session() as session:
        return list(session.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


def test_le_wali_designe_le_directeur_et_les_droits_suivent(client, admin_token):
    s = Scene(client, admin_token)
    s.creer("sgw", "SG de la wilaya", "secretaire_general", "Béjaïa", "wilaya")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("karim", "Karim Haddad", territoire="Béjaïa", type_="wilaya")
    # Avant : compte sans rôle, aucun droit.
    assert client.get("/api/interventions", headers=s.h("karim")).status_code == 403
    assert s.moi("karim")["designation"] is None

    # Le SG de la wilaya ne désigne plus le directeur (ni ne voit l'écran des 13 modules) : c'est le wali.
    assert s.designer("sgw", "karim", "directeur_module", module=3).status_code == 403
    assert client.get("/api/designations/unites", headers=s.h("sgw")).status_code == 403
    assert "designation:directeur" not in s.moi("sgw")["permissions"]
    assert "designation:directeur" in s.moi("wali")["permissions"]
    d = s.designer_ok("wali", "karim", "directeur_module", module=3)
    assert (d["etat"], d["libelle"], d["module_numero"], d["periode"]["libelle"]) == ("en_vigueur", SANTE, 3, "ORSEC S2 2026")
    assert d["designe_par"] == "Wali de Béjaïa" and d["territoire_niveau"] == "wilaya" and d["debut_le"] == "2026-11-29"
    # Après : directeur du module 3, droits ouverts tout de suite (relus en base à chaque requête).
    moi = s.moi("karim")
    assert (moi["role_code"], moi["module_numero"], moi["territoire_niveau"]) == ("directeur_module", 3, "wilaya")
    assert moi["libelle_pcf"] == SANTE and moi["designation"]["id"] == d["id"]
    assert "designation:equipe" in moi["permissions"] and "fiche:rediger" in moi["permissions"]
    assert client.get("/api/interventions", headers=s.h("karim")).status_code == 200
    # Journal (lu par l'administrateur) et notification à la personne.
    [entree] = _journal("DESIGNATION_FAITE")
    assert entree.objet_id == d["id"] and entree.acteur_id == s.id("wali")
    assert entree.details["role"] == "directeur_module" and entree.details["module"] == 3
    assert any(j["action"] == "DESIGNATION_FAITE" for j in
               client.get("/api/journal", headers=auth(admin_token), params={"action": "DESIGNATION_FAITE"}).json())
    [notif] = s.notifs("karim", "DESIGNATION")
    assert "vous désigne " + SANTE in notif["message"] and "Vos accès sont ouverts" in notif["message"]
    # Les 13 modules de l'écran du wali : le module 3 est pourvu, les autres à désigner.
    unites = client.get("/api/designations/unites", headers=s.h("wali")).json()
    assert len(unites) == 13 and unites[2]["directeur"]["nom_complet"] == "Karim Haddad"
    assert unites[2]["titre_directeur"] == "Directeur de la Santé et de la Population"
    assert [u["numero"] for u in unites if u["directeur"] is None] == [1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]


def test_seule_l_autorite_du_territoire_designe_un_directeur(client, admin_token, demo):
    """Le P/APC pour sa commune, le wali pour sa wilaya ; le SG, le PCO, le PCF et l'administrateur : refusés."""
    s = Scene(client, admin_token)
    s.creer("libre", "Farid Kaci", territoire="El Kseur")
    s.creer("akbou", "Hakim Taleb", territoire="Akbou")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    corps = {"periode": "en_cours", "role_code": "directeur_module", "compte_id": s.id("libre"), "module_id": s.module(5)}
    # PCO, directeur (PCF), administrateur, secrétaire général : refusés.
    for jeton in (demo("resp.m1.elkseur"), demo("pcf.elkseur"), admin_token, demo("sg.elkseur")):
        res = client.post("/api/designations", headers=auth(jeton), json=corps)
        assert res.status_code == 403, res.text
    assert "président de l'APC" in client.post("/api/designations", headers=auth(demo("pcf.elkseur")), json=corps).json()["detail"]
    # Le SG n'a plus la permission de désigner : refus dès le contrôle du rôle.
    assert "designation:directeur" not in client.get("/api/auth/me", headers=auth(demo("sg.elkseur"))).json()["permissions"]
    assert "designation:directeur" in client.get("/api/auth/me", headers=auth(demo("apc.elkseur"))).json()["permissions"]
    # Le wali ne désigne pas pour une commune (celle-ci a son P/APC).
    kseur = s.territoire("El Kseur")
    res = client.post("/api/designations", headers=auth(s.jeton("wali")), json={**corps, "territoire_id": kseur})
    assert res.status_code == 403 and "wilaya de Béjaïa" in res.json()["detail"]
    # Le P/APC d'une commune ne désigne pas pour la wilaya.
    wilaya = s.territoire("Béjaïa", "wilaya")
    res = client.post("/api/designations", headers=auth(demo("apc.elkseur")), json={**corps, "territoire_id": wilaya})
    assert res.status_code == 403 and "El Kseur" in res.json()["detail"]
    # Le P/APC d'El Kseur ne désigne pas un compte d'Akbou (422, raison donnée).
    res = client.post("/api/designations", headers=auth(demo("apc.elkseur")), json={**corps, "compte_id": s.id("akbou")})
    assert res.status_code == 422 and "Hakim Taleb n'est pas rattaché(e) à El Kseur" in res.json()["detail"]
    # Ni le P/APC ni le SG ne désignent les suppléants (c'est le directeur).
    res = client.post("/api/designations", headers=auth(demo("apc.elkseur")), json={**corps, "role_code": "responsable_module"})
    assert res.status_code == 403 and "directeur du module" in res.json()["detail"]
    res = client.post("/api/designations", headers=auth(demo("sg.elkseur")), json={**corps, "role_code": "responsable_module"})
    assert res.status_code == 403
    # La liste des candidats suit les mêmes droits.
    params = {"role": "directeur_module", "module_id": s.module(5)}
    for jeton in (demo("pcf.elkseur"), demo("sg.elkseur")):
        assert client.get("/api/designations/candidats", headers=auth(jeton), params=params).status_code == 403
        assert client.get("/api/designations/unites", headers=auth(jeton)).status_code == 403
    noms = [c["nom_complet"] for c in client.get("/api/designations/candidats", headers=auth(demo("apc.elkseur")),
                                                    params=params).json()]
    assert noms == ["Farid Kaci"]
    # Rien n'a été désigné.
    assert _journal("DESIGNATION_FAITE") == []


def test_les_candidats_sont_filtres_et_chaque_refus_est_explique(client, admin_token):
    s = Scene(client, admin_token)
    s.creer("sg", "SG d'Amizour", "secretaire_general")
    s.creer("apc", "P/APC d'Amizour", "president_apc")
    s.creer("ok1", "Karim Haddad")
    s.creer("ok2", "Lila Mansouri")
    s.creer("agent", "Samir Saidi", profil="agent")
    s.creer("kseur", "Nadia Ouali", territoire="El Kseur")
    s.creer("inactif", "Yacine Belkacem")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    client.patch(f"/api/utilisateurs/{s.id('inactif')}", headers=auth(admin_token), json={"actif": False})
    register(client, "citoyen.amizour@oc10.dz", commune_id=s.territoire("Amizour"))
    citoyen = client.get("/api/utilisateurs", headers=auth(admin_token), params={"q": "citoyen.amizour"}).json()[0]
    s.designer_ok("apc", "ok2", "directeur_module", module=1)

    def refus(compte_id: int) -> str:
        res = client.post("/api/designations", headers=s.h("apc"), json={
            "periode": "en_cours", "role_code": "directeur_module", "compte_id": compte_id, "module_id": s.module(2)})
        assert res.status_code == 422, res.text
        return res.json()["detail"]

    assert "Samir Saidi a le profil agent : un directeur est choisi parmi les comptes au profil responsable." == refus(s.id("agent"))
    assert "Nadia Ouali n'est pas rattaché(e) à Amizour." == refus(s.id("kseur"))
    assert "compte désactivé" in refus(s.id("inactif"))
    # Un citoyen n'est jamais nommé dans un refus (on ne liste pas la population par les identifiants) : introuvable.
    res = client.post("/api/designations", headers=s.h("apc"), json={
        "periode": "en_cours", "role_code": "directeur_module", "compte_id": citoyen["id"], "module_id": s.module(2)})
    assert res.status_code == 404 and res.json()["detail"] == "Compte introuvable."
    assert "Wali de Béjaïa a déjà un rôle (Wali) : il ne peut pas être désigné(e)." == refus(s.id("wali"))
    assert ("Lila Mansouri est déjà désigné(e) directeur du module 1 — Amizour pour ORSEC S2 2026."
            == refus(s.id("ok2")))
    # Compte inconnu ou hors de la wilaya : introuvable (rien n'est révélé).
    res = client.post("/api/designations", headers=s.h("apc"), json={
        "periode": "en_cours", "role_code": "directeur_module", "compte_id": 999999, "module_id": s.module(2)})
    assert res.status_code == 404
    # Les candidats proposés sont exactement les comptes que la désignation accepte.
    candidats = client.get("/api/designations/candidats", headers=s.h("apc"),
                           params={"role": "directeur_module", "module_id": s.module(2)}).json()
    assert [c["id"] for c in candidats] == [s.id("ok1")]
    assert {k: v for k, v in candidats[0].items() if k != "numeros"} == {"id": s.id("ok1"), "nom_complet": "Karim Haddad", "email": "ok1@oc10.dz", "profil": "responsable",
                            "territoire_nom": "Amizour", "role_actuel_libelle": "Compte sans rôle", "numeros_complets": True}
    # Ses numéros (fixe, mobile, mobile 2), pour joindre la personne avant de la désigner.
    ok1 = s.comptes["ok1"]
    assert candidats[0]["numeros"] == [ok1["telephone_fixe"], ok1["telephone"], ok1["telephone2"]]
    assert all(candidats[0]["numeros"])
    assert client.get("/api/designations/candidats", headers=s.h("apc"),
                      params={"role": "directeur_module", "module_id": s.module(2), "q": "lila"}).json() == []
    # Le SG ne voit plus les candidats des directeurs et ne désigne plus.
    assert client.get("/api/designations/candidats", headers=s.h("sg"),
                      params={"role": "directeur_module", "module_id": s.module(2)}).status_code == 403
    assert s.designer("sg", "ok1", "directeur_module", module=2).status_code == 403
    assert s.designer("apc", "ok1", "directeur_module", module=2).status_code == 201
    # Lila, rattachée au module 1 (directrice en cours), n'est désignée pour le prochain semestre que dans le module 1.
    res = s.designer("apc", "ok2", "directeur_module", "prochaine", module=2)
    assert res.status_code == 422
    assert res.json()["detail"] == "Lila Mansouri est rattaché(e) au module 1 : il ne peut être désigné(e) que dans ce module."
    assert s.designer("apc", "ok2", "directeur_module", "prochaine", module=1).status_code == 201


def test_un_seul_directeur_par_module_et_pas_de_remplacement_dans_le_semestre(client, admin_token):
    """Demande du chef de projet (09/12) : la désignation d'un directeur par le P/APC ou le wali vaut pour tout le
    semestre ; un second directeur pour le même module est refusé, l'équipe ne change pas."""
    s = amizour(client, admin_token)
    ancien = s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "lila", "responsable_module")
    res = s.designer("apc", "nadia", "directeur_module", module=3)
    assert res.status_code == 409
    assert res.json()["detail"] == ("Le module 3 a déjà un directeur désigné pour ORSEC S2 2026 (Karim Haddad) : "
                                    "la désignation vaut pour tout le semestre, elle ne se remplace pas.")
    historique = {d["id"]: d for d in client.get("/api/designations/moi", headers=s.h("karim")).json()}
    assert historique[ancien["id"]]["etat"] == "en_vigueur"
    assert s.moi("karim")["role_code"] == "directeur_module" and s.moi("nadia")["role_code"] == "sans_role"
    assert _journal("DESIGNATION_REMPLACEE") == []
    assert s.moi("lila")["role_code"] == "responsable_module"
    module3 = client.get("/api/designations/unites", headers=s.h("apc")).json()[2]
    assert module3["directeur"]["nom_complet"] == "Karim Haddad" and [d["nom_complet"] for d in module3["suppleants"]] == ["Lila Mansouri"]


def test_le_directeur_designe_deux_suppleants_et_ses_agents(client, admin_token):
    s = amizour(client, admin_token)
    s.creer("kseur.agent", "Walid Amrani", territoire="El Kseur", profil="agent")
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("apc", "omar", "directeur_module", module=5)
    # Deux suppléants (PCO) du même territoire ; un troisième est refusé.
    for cle in ("lila", "yacine"):
        d = s.designer_ok("karim", cle, "responsable_module")
        assert (d["libelle"], d["module_numero"]) == ("Suppléant (PCO) du module 3 — Amizour", 3)
    res = s.designer("karim", "nadia", "responsable_module")
    assert res.status_code == 422 and res.json()["detail"] == "Deux suppléants au plus : retirez d'abord un suppléant."
    lila = s.moi("lila")
    assert (lila["role_code"], lila["module_numero"], lila["territoire_nom"]) == ("responsable_module", 3, "Amizour")
    assert "module:alertes_lire" in lila["permissions"]
    # Agents (moyens humains) : profil agent, commune du territoire.
    for cle in ("samir", "kahina"):
        assert s.designer_ok("karim", cle, "agent_module")["libelle"] == "Agent du module 3 — Amizour"
    assert s.moi("samir")["role_code"] == "agent_module" and s.moi("samir")["disponible"] is False
    res = s.designer("karim", "mourad", "agent_module")
    assert res.status_code == 422 and "profil responsable : un agent est choisi parmi les comptes au profil agent" in res.json()["detail"]
    res = s.designer("karim", "kseur.agent", "agent_module")
    assert res.status_code == 422 and "n'est pas rattaché(e) à Amizour" in res.json()["detail"]
    # Le directeur d'un autre module ne désigne pas dans le module 3 ; un PCO ne désigne personne.
    res = s.designer("omar", "mourad", "responsable_module", module=3)
    assert res.status_code == 403 and "module 5 — Amizour" in res.json()["detail"]
    assert s.designer("lila", "mourad", "responsable_module").status_code == 403
    # Mon équipe : deux suppléants, deux agents ; candidats agents = comptes agents libres d'Amizour.
    equipe = client.get("/api/designations/mon-equipe", headers=s.h("karim")).json()
    assert equipe["unite"]["numero"] == 3 and equipe["periode_code"] == "en_cours"
    assert [d["nom_complet"] for d in equipe["suppleants"]] == ["Lila Mansouri", "Yacine Belkacem"]
    assert sorted(d["nom_complet"] for d in equipe["agents"]) == ["Kahina Brahimi", "Samir Saidi"]
    assert client.get("/api/designations/candidats", headers=s.h("karim"), params={"role": "agent_module"}).json() == []
    # Moyens matériels : écran Moyens existant, pour le directeur en vigueur.
    assert client.get("/api/moyens", headers=s.h("karim")).status_code == 200


def test_retrait_avec_motif_et_effet_immediat(client, admin_token):
    s = amizour(client, admin_token)
    karim = s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("apc", "omar", "directeur_module", module=5)
    lila = s.designer_ok("karim", "lila", "responsable_module")
    url = f"/api/designations/{lila['id']}/retirer"
    assert client.post(url, headers=s.h("karim"), json={}).status_code == 400  # motif obligatoire
    # Seul le directeur de l'unité retire son suppléant (pas un autre directeur, pas le SG, pas le P/APC).
    assert client.post(url, headers=s.h("omar"), json={"motif": "Mutation."}).status_code == 403
    assert client.post(url, headers=s.h("sg"), json={"motif": "Mutation."}).status_code == 403
    assert client.post(url, headers=s.h("apc"), json={"motif": "Mutation."}).status_code == 403
    # Demande du 09/12 : même le directeur ne retire plus son suppléant ; la désignation vaut pour tout le semestre.
    res = client.post(url, headers=s.h("karim"), json={"motif": "Mutée à Béjaïa."})
    assert res.status_code == 409 and res.json()["detail"] == "Une désignation vaut pour tout le semestre : elle ne se retire pas."
    assert s.moi("lila")["role_code"] == "responsable_module"
    assert _journal("DESIGNATION_RETIREE") == []
    # Le SG ne retire pas le directeur ; le P/APC non plus (demande du 09/12).
    res = client.post(f"/api/designations/{karim['id']}/retirer", headers=s.h("sg"), json={"motif": "Départ à la retraite."})
    assert res.status_code == 403 and s.moi("karim")["role_code"] == "directeur_module"
    res = client.post(f"/api/designations/{karim['id']}/retirer", headers=s.h("apc"), json={"motif": "Départ à la retraite."})
    assert res.status_code == 409 and "ne se retire pas" in res.json()["detail"]
    assert s.moi("karim")["role_code"] == "directeur_module"


def test_pas_de_changement_d_equipe_pendant_un_plan_declenche(client, admin_token):
    s = amizour(client, admin_token)
    karim = s.designer_ok("apc", "karim", "directeur_module", module=3)
    plan = client.post("/api/plans", headers=s.h("apc"), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de l'oued."})
    assert plan.status_code == 201, plan.text
    # Remplacer ou retirer un directeur : toujours refusé (demande du 09/12), plan déclenché ou non.
    res = s.designer("apc", "nadia", "directeur_module", module=3)
    assert res.status_code == 409 and "ne se remplace pas" in res.json()["detail"]
    res = client.post(f"/api/designations/{karim['id']}/retirer", headers=s.h("apc"), json={"motif": "Changement."})
    assert res.status_code == 409
    assert s.moi("karim")["role_code"] == "directeur_module"
    # Pourvoir un poste vacant reste possible, ainsi que préparer le prochain semestre.
    assert s.designer_ok("apc", "omar", "directeur_module", module=5)["etat"] == "en_vigueur"
    assert s.designer_ok("karim", "lila", "responsable_module")["etat"] == "en_vigueur"
    assert s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)["etat"] == "prevue"
    unites = client.get("/api/designations/unites", headers=s.h("apc")).json()
    assert all(u["bloque"] for u in unites)


def test_l_administrateur_ne_donne_plus_les_roles_de_module(client, admin_token):
    s = amizour(client, admin_token)
    kseur, m1 = s.territoire("El Kseur"), s.module(1)
    for role in ("directeur_module", "responsable_module", "agent_module"):
        res = client.post("/api/utilisateurs", headers=auth(admin_token), json={
            "nom_complet": "Essai", "email": f"{role}@oc10.dz", "mot_de_passe": "Motdepasse1", "role_code": role,
            "module_id": m1, "territoire_id": kseur})
        assert res.status_code == 403 and "par désignation" in res.json()["detail"]
    # Ni à un compte sans rôle par la modification.
    lien = f"/api/utilisateurs/{s.id('lila')}"
    assert client.patch(lien, headers=auth(admin_token), json={
        "role_code": "responsable_module", "module_id": m1}).status_code == 403
    # Compte désigné : rôle, module et territoire se changent par désignation.
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    lien = f"/api/utilisateurs/{s.id('karim')}"
    for changement in ({"role_code": "secretaire_general"}, {"module_id": m1}, {"territoire_id": kseur}):
        res = client.patch(lien, headers=auth(admin_token), json=changement)
        assert res.status_code == 403, (changement, res.text)
        assert res.json()["detail"] == f"Ce compte est désigné ({SANTE}, ORSEC S2 2026) : sa désignation se change dans l'écran Désignations."
    # Le formulaire qui renvoie les valeurs actuelles n'est pas un changement ; nom, numéros, désactivation : permis.
    actuel = client.get(lien, headers=auth(admin_token)).json()
    res = client.patch(lien, headers=auth(admin_token), json={
        "role_code": actuel["role_code"], "module_id": actuel["module_id"], "territoire_id": actuel["territoire_id"],
        "nom_complet": "Karim Haddad (Santé)", "telephone": "0770 55 44 33"})
    assert res.status_code == 200, res.text
    assert (res.json()["nom_complet"], res.json()["telephone"]) == ("Karim Haddad (Santé)", "0770554433")
    assert client.patch(lien, headers=auth(admin_token), json={"actif": False}).json()["actif"] is False
    module3 = client.get("/api/designations/unites", headers=s.h("apc")).json()[2]
    assert module3["compte_inactif"] is True and module3["directeur"]["compte_actif"] is False
    # Compte sans rôle désigné pour le prochain semestre : pas de changement de rôle ni de territoire.
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=5)
    res = client.patch(f"/api/utilisateurs/{s.id('nadia')}", headers=auth(admin_token), json={"territoire_id": kseur})
    assert res.status_code == 403 and "ORSEC S1 2027" in res.json()["detail"]
    # Le secrétaire général et le président de l'APC se créent toujours ici.
    s.creer("sg.kseur", "SG d'El Kseur", "secretaire_general", "El Kseur")
    s.creer("apc.akbou", "P/APC d'Akbou", "president_apc", "Akbou")


def test_demande_de_comptes_designe_les_agents_au_nom_du_pcf(client, admin_token, demo, db):
    from datetime import UTC, datetime

    from tests.test_demandes_comptes import AMINE, _fiche

    pcf = demo("pcf.m2.bejaia")
    url = _fiche(client, demo)
    envoi = client.post(f"{url}/comptes-a-creer", headers=auth(pcf), json={"personnes": [AMINE], "envoyer": True})
    assert envoi.status_code == 200, envoi.text
    demande = envoi.json()["demande"]["id"]
    ok = client.post(f"/api/demandes-comptes/{demande}/traiter", headers=auth(admin_token), json={"creer": True})
    assert ok.status_code == 200, ok.text
    annee = datetime.now(UTC).year
    # Suite 12, tâche 97 : mot de passe initial donné par la réponse (nomprenom + année + code secret).
    jeton = login(client, "haddadamine@cadm.dz", ok.json()["lignes"][0]["mot_de_passe_initial"])
    assert ok.json()["lignes"][0]["mot_de_passe_initial"].startswith(f"haddadamine{annee}-")
    moi = client.get("/api/auth/me", headers=auth(jeton)).json()
    assert (moi["role_code"], moi["module_numero"], moi["territoire_nom"], moi["profil"]) == ("agent_module", 2, "Béjaïa", "agent")
    assert moi["disponible"] is True
    # La désignation est faite au nom du PCF demandeur, jamais de l'administrateur ; le journal garde les deux.
    [d] = client.get("/api/designations/moi", headers=auth(jeton)).json()
    nom_pcf = client.get("/api/auth/me", headers=auth(pcf)).json()["nom_complet"]
    assert (d["designe_par"], d["etat"], d["libelle"]) == (nom_pcf, "en_vigueur", "Agent du module 2 — Béjaïa")
    admin_id = client.get("/api/auth/me", headers=auth(admin_token)).json()["id"]
    entree = next(j for j in _journal("DESIGNATION_FAITE") if j.objet_id == d["id"])
    assert entree.acteur_id != admin_id and entree.details["via_admin"] == admin_id and entree.details["demande"] == demande
    creation = db.scalar(select(Journal).where(Journal.action == "COMPTE_CREE", Journal.objet_id == moi["id"]))
    assert creation.details["role"] == "sans_role"


def test_le_directeur_prevu_prepare_son_equipe_avant_l_echeance(client, admin_token, jour):
    s = amizour(client, admin_token)
    d = s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    assert (d["etat"], d["periode"]["libelle"], d["debut_le"]) == ("prevue", "ORSEC S1 2027", None)
    # La notification est enregistrée (lisible dès qu'elle aura un rôle) ; la page d'attente lit /api/auth/me.
    from app.modules.notifications.models import Notification

    with database.new_session() as session:
        [message] = session.scalars(select(Notification.message).where(
            Notification.destinataire_id == s.id("nadia"), Notification.evenement == "DESIGNATION")).all()
    assert "pour ORSEC S1 2027, à partir du 01/01/2027" in message and "Préparez dès maintenant" in message
    moi = s.moi("nadia")
    assert moi["role_code"] == "sans_role" and moi["permissions"] == []
    assert moi["designation"] is None and moi["designation_prochaine"]["id"] == d["id"]
    assert moi["role_preparation"] == "directeur_module"
    assert sorted(moi["permissions_preparation"]) == ["designation:equipe", "fiche:lire", "fiche:rediger"]
    # Droits de préparation : son équipe du prochain semestre, rien d'autre.
    equipe = client.get("/api/designations/mon-equipe", headers=s.h("nadia"))
    assert equipe.status_code == 200 and equipe.json()["periode"]["libelle"] == "ORSEC S1 2027"
    assert equipe.json()["periodes_possibles"] == ["prochaine"]
    assert client.get("/api/designations/mon-equipe", headers=s.h("nadia"), params={"periode": "en_cours"}).status_code == 403
    # Le modèle CSV des agents de la fiche lui est ouvert (elle importe déjà ses agents) ; pas à Lila, sans désignation.
    modele = client.get("/api/plans-orsec/modele.csv", headers=s.h("nadia"))
    assert modele.status_code == 200 and modele.text.strip()
    assert client.get("/api/plans-orsec/modele.csv", headers=s.h("lila")).status_code == 403
    lila = s.designer_ok("nadia", "lila", "responsable_module", "prochaine")
    assert lila["etat"] == "prevue" and lila["libelle"] == "Suppléant (PCO) du module 3 — Amizour"
    assert s.designer("nadia", "yacine", "responsable_module", "en_cours").status_code == 403
    assert s.moi("lila")["role_code"] == "sans_role" and s.moi("lila")["designation_prochaine"]["id"] == lila["id"]
    assert s.moi("lila")["role_preparation"] is None
    assert client.get("/api/designations/mon-equipe", headers=s.h("lila")).status_code == 403
    assert client.get("/api/interventions", headers=s.h("nadia")).status_code == 403
    # Ses propres notifications, elle les lit (même sans rôle).
    assert client.get("/api/notifications", headers=s.h("nadia")).status_code == 200
    # Avant le 15/11, la préparation du semestre suivant n'est pas ouverte.
    jour(date(2026, 10, 1))
    res = s.designer("apc", "omar", "directeur_module", "prochaine", module=5)
    assert res.status_code == 422 and res.json()["detail"] == "La préparation d'ORSEC S1 2027 ouvre le 15/11/2026."
    assert client.get("/api/designations/unites", headers=s.h("apc"), params={"periode": "prochaine"}).status_code == 422


def test_reprendre_l_equipe_en_un_clic(client, admin_token):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("apc", "omar", "directeur_module", module=5)
    for cle in ("lila", "yacine"):
        s.designer_ok("karim", cle, "responsable_module")
    s.designer_ok("karim", "samir", "agent_module")
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    # Le SG ne reprend plus les directeurs ; le P/APC reprend les directeurs actuels des modules sans directeur prévu
    # (ici le module 5).
    assert client.post("/api/designations/reprendre", headers=s.h("sg"), json={"periode": "prochaine"}).status_code == 403
    res = client.post("/api/designations/reprendre", headers=s.h("apc"), json={"periode": "prochaine"})
    assert res.status_code == 200, res.text
    assert [(d["nom_complet"], d["module_numero"], d["etat"]) for d in res.json()["creees"]] == [("Omar Cherif", 5, "prevue")]
    assert res.json()["non_reprises"] == []
    # La nouvelle directrice reprend l'équipe actuelle du module 3 (suppléants et agents).
    res = client.post("/api/designations/reprendre", headers=s.h("nadia"), json={"periode": "prochaine"})
    assert sorted(d["nom_complet"] for d in res.json()["creees"]) == ["Lila Mansouri", "Samir Saidi", "Yacine Belkacem"]
    assert all(d["etat"] == "prevue" and d["periode"]["libelle"] == "ORSEC S1 2027" for d in res.json()["creees"])
    # Deuxième clic : personne de plus, chaque personne non reprise avec la raison.
    res = client.post("/api/designations/reprendre", headers=s.h("nadia"), json={}).json()
    assert res["creees"] == [] and len(res["non_reprises"]) == 3
    assert all("déjà désigné(e)" in n["raison"] for n in res["non_reprises"])
    # Le directeur actuel non reconduit ne reprend rien ; un agent non plus.
    assert client.post("/api/designations/reprendre", headers=s.h("karim"), json={}).status_code == 403
    assert client.post("/api/designations/reprendre", headers=s.h("samir"), json={}).status_code == 403


def test_un_directeur_non_redesigne_ne_prepare_pas_l_equipe_suivante(client, admin_token):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    # Karim dirige le module 3 aujourd'hui mais pas en S1 2027 : il ne compose pas l'équipe de S1 2027.
    res = s.designer("karim", "lila", "responsable_module", "prochaine")
    assert res.status_code == 403 and "ORSEC S1 2027" in res.json()["detail"]
    assert client.get("/api/designations/mon-equipe", headers=s.h("karim"), params={"periode": "prochaine"}).status_code == 403
    # Un module étranger à son unité : refusé.
    res = s.designer("karim", "lila", "responsable_module", module=5)
    assert res.status_code == 403 and res.json()["detail"] == "Vous ne désignez que dans votre module (module 3 — Amizour)."
    # Règle du 03/12/2026 : rattaché au module 3, Karim ne peut pas diriger le module 5 en S1 2027.
    res = s.designer("apc", "karim", "directeur_module", "prochaine", module=5)
    assert res.status_code == 422
    assert res.json()["detail"] == "Karim Haddad est rattaché(e) au module 3 : il ne peut être désigné(e) que dans ce module."
    # Nadia est désignée pour S1 2027 : Karim ne la remplace pas (demande du 09/12 : une désignation vaut pour le semestre).
    res = s.designer("apc", "karim", "directeur_module", "prochaine", module=3)
    assert res.status_code == 409 and "ORSEC S1 2027 (Nadia Ouali)" in res.json()["detail"]
    # Karim compose toujours l'équipe du semestre en cours.
    lila = s.designer_ok("karim", "lila", "responsable_module")
    assert (lila["module_numero"], lila["etat"], lila["periode"]["libelle"]) == (3, "en_vigueur", "ORSEC S2 2026")
    assert client.get("/api/designations/mon-equipe", headers=s.h("karim")).json()["periodes_possibles"] == ["en_cours"]


def test_retrait_d_un_agent_avec_une_tache_en_cours_refuse(client, admin_token, db):
    from app.modules.interventions.models import AffectationAgent, Intervention
    from app.modules.signalements.models import Signalement

    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "lila", "responsable_module")
    samir = s.designer_ok("karim", "samir", "agent_module")
    signalement = Signalement(auteur_id=s.id("karim"), categorie="inondation", description="Essai.", wilaya="Béjaïa",
                              commune="Amizour", commune_id=s.territoire("Amizour"), module_id=s.module(3))
    db.add(signalement)
    db.flush()
    intervention = Intervention(signalement_id=signalement.id, module_id=s.module(3), responsable_id=s.id("lila"))
    db.add(intervention)
    db.flush()
    affectation = AffectationAgent(intervention_id=intervention.id, agent_id=s.id("samir"))
    db.add(affectation)
    db.commit()
    url = f"/api/designations/{samir['id']}/retirer"
    # Demande du 09/12 : un agent désigné ne se retire pas, avec ou sans tâche en cours.
    res = client.post(url, headers=s.h("karim"), json={"motif": "Fin de mission."})
    assert res.status_code == 409 and res.json()["detail"] == "Une désignation vaut pour tout le semestre : elle ne se retire pas."
    assert s.moi("samir")["role_code"] == "agent_module"
    affectation.etat = "termine"
    db.commit()
    assert client.post(url, headers=s.h("karim"), json={"motif": "Fin de mission."}).status_code == 409
    assert s.moi("samir")["role_code"] == "agent_module"


def test_l_administrateur_ne_change_pas_le_profil_d_un_compte_designe(client, admin_token):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    lien = f"/api/utilisateurs/{s.id('karim')}"
    res = client.patch(lien, headers=auth(admin_token), json={"profil": "agent", "telephone_fixe": ""})
    assert res.status_code == 403
    assert res.json()["detail"] == f"Karim Haddad est désigné(e) {SANTE} : son profil ne change pas tant qu'il est désigné."
    # Ses numéros restent contrôlés comme à la création (D9) : fixe 034 de 9 chiffres, deux mobiles différents.
    res = client.patch(lien, headers=auth(admin_token), json={"telephone_fixe": "044 12 34 56"})
    assert res.status_code == 422 and "034" in res.json()["detail"]
    res = client.patch(lien, headers=auth(admin_token), json={"telephone_fixe": "034 99 88 77"})
    assert res.status_code == 200 and res.json()["telephone_fixe"] == "034998877"
    actuel = res.json()["telephone"]
    res = client.patch(lien, headers=auth(admin_token), json={"telephone2": actuel})
    assert res.status_code == 422 and "différents" in res.json()["detail"]
    # Un compte libre (non désigné) : l'administrateur garde le choix du profil.
    res = client.patch(f"/api/utilisateurs/{s.id('mourad')}", headers=auth(admin_token),
                       json={"profil": "agent", "telephone_fixe": ""})
    assert res.status_code == 200 and res.json()["profil"] == "agent"


def test_un_meme_compte_ne_peut_pas_etre_dans_deux_equipes(client, admin_token, db):
    s = amizour(client, admin_token)
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("dirw", "Farid Kaci", territoire="Béjaïa", type_="wilaya")
    s.creer("pcow", "Souad Rahmani", territoire="Béjaïa", type_="wilaya")
    s.designer_ok("wali", "dirw", "directeur_module", module=1)
    # Directeur de wilaya : suppléant rattaché à la wilaya, agents rattachés à une commune de la wilaya.
    pco = s.designer_ok("dirw", "pcow", "responsable_module")
    assert pco["libelle"] == "Suppléant (PCO) du module 1 — wilaya de Béjaïa" and s.moi("pcow")["territoire_niveau"] == "wilaya"
    res = s.designer("dirw", "karim", "responsable_module")
    assert res.status_code == 422 and "n'est pas rattaché(e) à wilaya de Béjaïa" in res.json()["detail"]
    agent = s.designer_ok("dirw", "samir", "agent_module")
    assert agent["libelle"] == "Agent du module 1 — wilaya de Béjaïa" and agent["territoire_niveau"] == "wilaya"
    assert s.moi("samir")["territoire_nom"] == "Amizour"
    # Le même agent ne peut pas être aussi dans l'équipe de sa commune pour le même semestre.
    s.designer_ok("apc", "karim", "directeur_module", module=1)
    res = s.designer("karim", "samir", "agent_module")
    assert res.status_code == 422
    assert res.json()["detail"] == "Samir Saidi est déjà désigné(e) agent du module 1 — wilaya de Béjaïa pour ORSEC S2 2026."
    # La base refuse elle aussi une seconde désignation occupant le même semestre (index unique).
    existante = db.get(Designation, agent["id"])
    db.add(Designation(periode_id=existante.periode_id, compte_id=existante.compte_id, role_code="agent_module",
                       module_id=existante.module_id, territoire_id=s.territoire("Amizour"), etat="prevue",
                       nom_complet="Samir Saidi", libelle="Doublon"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ---------------------------------------------------------------------- relecture : droits pendant une bascule reportée


def test_l_ancien_directeur_maintenu_ne_compose_pas_l_equipe_du_successeur(client, admin_token, jour):
    """Bascule reportée : Karim (S2 2026, non reconduit) garde ses droits de PCF, mais l'équipe de S1 2027 est celle
    que compose Nadia."""
    from app.modules.plans.models import Plan
    from tests.oc10 import S1_2027, S2_2026, appliquer, designations

    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    lila = s.designer_ok("nadia", "lila", "responsable_module", "prochaine")
    plan = client.post("/api/plans", headers=s.h("apc"), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de l'oued."}).json()
    jour(date(2027, 1, 1))
    appliquer()
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "en_vigueur")]
    res = client.post(f"/api/designations/{lila['id']}/retirer", headers=s.h("karim"), json={"motif": "Je préfère un autre."})
    assert res.status_code == 403
    assert s.designer("karim", "yacine", "responsable_module", "en_cours").status_code == 403
    # « Mon équipe » : Karim voit l'équipe maintenue (S2 2026), en lecture seule.
    equipe = client.get("/api/designations/mon-equipe", headers=s.h("karim")).json()
    assert (equipe["periode"]["libelle"], equipe["bloque"]) == ("ORSEC S2 2026", True)
    # Nadia, elle, prépare toujours son équipe (prévue jusqu'à la levée).
    assert s.designer("nadia", "yacine", "responsable_module", "en_cours").status_code == 201
    with database.new_session() as session:
        session.get(Plan, plan["id"]).etat = "leve"
        session.commit()
    appliquer()
    assert designations(s.id("lila")) == [(S1_2027, "responsable_module", "en_vigueur")]
    assert designations(s.id("yacine")) == [(S1_2027, "responsable_module", "en_vigueur")]


def test_la_demande_de_comptes_designe_dans_le_module_et_le_semestre_de_la_fiche(client, admin_token):
    """Karim dirige le module 3 (S2 2026) et est reconduit directeur du module 3 pour S1 2027 : un agent demandé
    depuis la fiche du module 3 du plan de S1 2027 devient agent prévu de S1 2027, pas agent en vigueur de S2 2026.
    Règle du 03/12/2026 : rattaché au module 3, il ne peut pas être désigné directeur du module 5 pour S1 2027."""
    from datetime import UTC, datetime

    from tests.oc10 import S1_2027, designations

    amine = {"nom": "Haddad", "prenom": "Amine", "fonction": "Chef d'équipe", "categorie": "maitrise",
             "telephone": "0550 11 22 33", "telephone2": "0770112233"}
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    res = s.designer("apc", "karim", "directeur_module", "prochaine", module=5)
    assert res.status_code == 422
    assert res.json()["detail"] == "Karim Haddad est rattaché(e) au module 3 : il ne peut être désigné(e) que dans ce module."
    s.designer_ok("apc", "karim", "directeur_module", "prochaine", module=3)
    plan = client.post("/api/plans-orsec", headers=s.h("sg"), json={"periode": "prochaine"})
    assert plan.status_code == 201, plan.text
    fiche = next(f for f in plan.json()["fiches"] if f["module_numero"] == 3)
    envoi = client.post(f"/api/fiches/{fiche['id']}/comptes-a-creer", headers=s.h("karim"),
                        json={"personnes": [amine], "envoyer": True})
    assert envoi.status_code == 200, envoi.text
    demande = envoi.json()["demande"]["id"]
    ok = client.post(f"/api/demandes-comptes/{demande}/traiter", headers=auth(admin_token), json={"creer": True})
    assert ok.status_code == 200, ok.text
    jeton = login(client, "haddadamine@cadm.dz", ok.json()["lignes"][0]["mot_de_passe_initial"])  # tâche 97
    moi = client.get("/api/auth/me", headers=auth(jeton)).json()
    assert moi["role_code"] == "sans_role"
    assert designations(moi["id"]) == [(S1_2027, "agent_module", "prevue")]
    [d] = client.get("/api/designations/moi", headers=auth(jeton)).json()
    assert (d["module_numero"], d["etat"], d["periode"]["libelle"]) == (3, "prevue", "ORSEC S1 2027")


def test_plan_du_semestre_approuve_l_equipe_ne_change_plus(client, admin_token):
    """Demande du chef de projet (09/12) : plan ORSEC du semestre en vigueur = ni ajout, ni retrait, ni remplacement
    dans l'équipe des modules de ce territoire ; le semestre suivant se prépare encore tant que son plan n'est pas approuvé."""
    from datetime import UTC, datetime

    from app.modules.designations import horloge
    from app.modules.redaction.models import PlanOrsec

    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    with database.new_session() as session:
        periode = horloge.periode_en_cours(session)
        session.add(PlanOrsec(territoire_id=s.territoire("Amizour"), niveau="commune", version=1, etat="en_vigueur",
                              ouvert_par_id=s.id("sg"), arrete_numero="7/2026", en_vigueur_le=datetime(2026, 7, 1, tzinfo=UTC),
                              periode_id=periode.id))
        session.commit()
    # Ni nouveau directeur, ni suppléant, ni agent pour ce semestre.
    for par, cle, role, module in (("apc", "omar", "directeur_module", 5), ("karim", "lila", "responsable_module", None),
                                   ("karim", "samir", "agent_module", None)):
        res = s.designer(par, cle, role, module=module)
        assert res.status_code == 409 and "l'équipe des modules ne change plus" in res.json()["detail"], (cle, res.text)
    unites = client.get("/api/designations/unites", headers=s.h("apc")).json()
    assert all(u["plan_fige"] for u in unites)
    assert client.get("/api/designations/mon-equipe", headers=s.h("karim")).json()["plan_fige"]
    # Le prochain semestre se prépare encore (son plan n'est pas approuvé).
    assert s.designer_ok("apc", "omar", "directeur_module", "prochaine", module=5)["etat"] == "prevue"
    assert client.get("/api/designations/unites", headers=s.h("apc"), params={"periode": "prochaine"}).json()[0]["plan_fige"] is None
