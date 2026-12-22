"""Sprint 3 : rapport de levée (EQ02-140, 141), rédaction du plan ORSEC par le secrétaire général et les PCF
(D16 à D19, EQ02-147 à 149), contrôles CC-01 à CC-12, personnes = comptes du module, deux numéros d'urgence, droits."""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.modules.auth.repository import UserRepository
from app.modules.notifications.models import Notification
from app.modules.rapports.models import RapportLevee
from app.modules.rapports.pdf import rapport_pdf
from app.modules.redaction import controles as cc
from app.modules.redaction.export import plan_pdf
from app.modules.redaction.models import PlanOrsec
from app.modules.redaction.service import RedactionService
from app.modules.territoires.repository import TerritoireRepository
from tests.commission import tenir_commission
from tests.conftest import EVAC_DECL, auth, evac_decl
from tests.levee import remettre_comptes_rendus
from tests.lire_pdf import texte_continu
from tests.plan_orsec_l5 import approuver, rendre_pret, viser

# ---------------------------------------------------------------------- outils


def _events(client, token) -> list[str]:
    return [n["evenement"] for n in client.get("/api/notifications", headers=auth(token)).json()]


def _plan_leve(client, demo, autorite="apc.elkseur", agent="agent.m1.elkseur", phases=("rehabilitation",), type_code="C4"):
    token = demo(autorite)
    # Zone d'évacuation exigée pour C4 (relecture L3 du 12/12), sauf au niveau national (hors périmètre).
    res = client.post("/api/plans", headers=auth(token), json={**(evac_decl(type_code) if autorite != "ministre" else {}), "type_code": type_code, "motif": "Feu de forêt au-dessus de la ville."})
    assert res.status_code == 201, res.text
    plan = res.json()
    if agent:
        appels = client.get("/api/agents/moi/appels", headers=auth(demo(agent))).json()
        assert client.post(f"/api/participations/{appels[0]['id']}/confirmer", headers=auth(demo(agent))).status_code == 200
    for phase in phases:
        assert client.post(f"/api/plans/{plan['id']}/phase", headers=auth(token), json={"phase": phase}).status_code == 200
    # Deux phases : la levée n'intervient qu'en phase de relèvement.
    if "rehabilitation" not in phases:
        assert client.post(f"/api/plans/{plan['id']}/phase", headers=auth(token), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(plan["id"])  # la levée exige les comptes rendus des deux phases
    res = client.post(f"/api/plans/{plan['id']}/lever", headers=auth(token), json={"motif": "Feu maîtrisé, retour au calme."})
    assert res.status_code == 200, res.text
    return plan


def _rapport(client, token, plan_id):
    rows = client.get("/api/rapports", headers=auth(token)).json()
    resume = next(r for r in rows if r["plan_id"] == plan_id)
    return client.get(f"/api/rapports/{resume['id']}", headers=auth(token)).json()


# ---------------------------------------------------------------------- rapport de levée


def test_communal_report_goes_to_the_wali_with_chronology_modules_staff_and_phases(client, demo):
    """CT-01, CT-02, CT-04 à CT-07, CT-09."""
    plan = _plan_leve(client, demo)
    assert "RAPPORT_LEVEE" in _events(client, demo("wali"))
    rapport = _rapport(client, demo("wali"), plan["id"])
    assert rapport["destinataire"] == "Wali — Béjaïa" and rapport["auteur"].startswith("Président de l'APC")
    contenu = rapport["contenu"]
    assert contenu["plan"]["reference"] == plan["reference"] and contenu["plan"]["motif_levee"] == "Feu maîtrisé, retour au calme."
    # Chronologie dans l'ordre : déclenchement, agent présent, changement de phase, levée.
    actions = [e["action"] for e in contenu["chronologie"]]
    assert actions[0] == "Déclenchement du plan" and actions[-1] == "Levée du plan"
    assert "Agent présent" in actions and "Changement de phase" in actions
    dates = [datetime.fromisoformat(e["date"]) for e in contenu["chronologie"]]
    assert dates == sorted(dates)
    # Modules mobilisés (C4 : 12 modules, fiche 02 du canevas) et effectifs.
    assert [m["numero"] for m in contenu["modules"]] == [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13]
    m1 = contenu["modules"][0]
    assert m1["appeles"] >= 1 and m1["confirmes"] == 1
    assert contenu["effectifs"]["confirmes"] == 1 and contenu["effectifs"]["appeles"] >= m1["appeles"]
    # Deux phases (urgence puis évaluation), chacune avec sa durée ; leur somme fait la durée totale.
    assert [p["phase"] for p in contenu["phases"]] == ["urgence", "rehabilitation"]
    assert all(isinstance(p["duree_minutes"], int) for p in contenu["phases"])
    assert sum(p["duree_minutes"] for p in contenu["phases"]) <= contenu["plan"]["duree_minutes"] + 1
    # L'auteur consulte aussi le rapport qu'il a établi.
    assert [r["plan_id"] for r in client.get("/api/rapports", headers=auth(demo("apc.elkseur"))).json()] == [plan["id"]]


def test_wilaya_report_goes_to_the_minister_and_national_to_the_prime_minister(client, demo):
    """CT-03 (décret n° 19-59, art. 48 : le rapport d'un plan de wilaya va au ministre de l'Intérieur)."""
    plan_w = _plan_leve(client, demo, autorite="wali", agent=None, phases=())
    rapport = _rapport(client, demo("ministre"), plan_w["id"])
    assert rapport["destinataire"] == "Ministre de l'Intérieur" and rapport["niveau"] == "wilaya"
    assert "RAPPORT_LEVEE" in _events(client, demo("ministre"))
    plan_n = _plan_leve(client, demo, autorite="ministre", agent=None, phases=())
    rapport_n = _rapport(client, demo("ministre"), plan_n["id"])
    assert rapport_n["destinataire"] == "Premier ministre"


def test_lifting_without_reason_is_refused_and_creates_no_report(client, demo, db):
    """CT-08."""
    apc = demo("apc.elkseur")
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."}).json()
    assert client.post(f"/api/plans/{plan['id']}/lever", headers=auth(apc), json={"motif": ""}).status_code == 400
    assert client.get(f"/api/plans/{plan['id']}", headers=auth(apc)).json()["etat"] == "declenche"
    assert db.scalar(select(RapportLevee).where(RapportLevee.plan_id == plan["id"])) is None


def test_report_is_partitioned_by_recipient_and_territory(client, demo):
    """CT-10, CT-11, CT-17, CT-18 : citoyen, PCO et agent refusés (403) ; autre commune, autre wilaya : 404."""
    plan = _plan_leve(client, demo, agent=None, phases=())
    rid = _rapport(client, demo("wali"), plan["id"])["id"]
    # Le secrétaire général de la commune suit le rapport général ; ceux d'ailleurs ne le voient pas.
    assert rid in [r["id"] for r in client.get("/api/rapports", headers=auth(demo("sg.elkseur"))).json()]
    assert client.get(f"/api/rapports/{rid}", headers=auth(demo("sg.bejaia"))).status_code == 404
    for name in ("citoyen.elkseur", "resp.m1.elkseur", "agent.m1.elkseur", "pcf.elkseur"):
        assert client.get("/api/rapports", headers=auth(demo(name))).status_code == 403, name
        assert client.get(f"/api/rapports/{rid}/pdf", headers=auth(demo(name))).status_code == 403, name
    for name in ("apc.bejaia", "wali.15", "ministre"):
        assert client.get(f"/api/rapports/{rid}", headers=auth(demo(name))).status_code == 404, name
        assert rid not in [r["id"] for r in client.get("/api/rapports", headers=auth(demo(name))).json()]


def test_report_pdf_is_valid_and_complete(client, demo, db):
    """CT-12, CT-13 : PDF téléchargeable, avec chronologie, modules, effectifs et phases."""
    plan = _plan_leve(client, demo)
    rid = _rapport(client, demo("wali"), plan["id"])["id"]
    res = client.get(f"/api/rapports/{rid}/pdf", headers=auth(demo("wali")))
    assert res.status_code == 200 and res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF") and len(res.content) > 1500
    assert f'RAP-{rid:04d}.pdf' in res.headers["content-disposition"]
    brut = texte_continu(rapport_pdf(db.get(RapportLevee, rid).contenu, compression=False))
    for titre in ("Phases", "Modules mobilisés", "effectifs", "Chronologie", "Feu maî"):
        assert titre in brut, titre


def test_exercise_report_is_marked(client, demo):
    apc = demo("apc.bejaia")
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Exercice feux.", "exercice": True}).json()
    assert client.post(f"/api/plans/{plan['id']}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    # Un exercice suit le même contrôle : pas de levée sans les comptes rendus.
    assert client.post(f"/api/plans/{plan['id']}/lever", headers=auth(apc), json={"motif": "Fin de l'exercice."}).status_code == 409
    remettre_comptes_rendus(plan["id"])
    assert client.post(f"/api/plans/{plan['id']}/lever", headers=auth(apc), json={"motif": "Fin de l'exercice."}).status_code == 200
    rapport = _rapport(client, demo("wali"), plan["id"])
    assert rapport["exercice"] is True and rapport["contenu"]["exercice"] is True
    notif = next(n for n in client.get("/api/notifications", headers=auth(demo("wali"))).json() if n["evenement"] == "RAPPORT_LEVEE")
    assert notif["message"].startswith("[EXERCICE] ")


# ---------------------------------------------------------------------- deux numéros d'urgence


def test_every_account_can_hold_two_emergency_numbers(client, demo, admin_token):
    commune = TerritoireRepository
    rows = client.get("/api/territoires", headers=auth(admin_token), params={"type": "commune"}).json()
    kseur = next(t["id"] for t in rows if t["nom"] == "El Kseur")
    modules = client.get("/api/referentiel", headers=auth(admin_token)).json()["modules"]
    m1 = next(m["id"] for m in modules if m["numero"] == 1)
    # OC-10 : un rôle de module ne se crée plus par l'écran des comptes ; le président de l'APC a lui aussi deux numéros.
    assert m1
    base = {"nom_complet": "APC Test", "mot_de_passe": "MotDePasse1", "role_code": "president_apc", "territoire_id": kseur}
    res = client.post("/api/utilisateurs", headers=auth(admin_token),
                      json={**base, "email": "deux.numeros@test.dz", "telephone": "0555 11 22 33", "telephone2": "0661 44 55 66"})
    assert res.status_code == 201, res.text
    assert res.json()["telephone"] == "0555112233" and res.json()["telephone2"] == "0661445566"
    bad = client.post("/api/utilisateurs", headers=auth(admin_token),
                      json={**base, "email": "mauvais@test.dz", "telephone": "0555112233", "telephone2": "12"})
    assert bad.status_code == 422
    # Chacun met à jour ses deux numéros ; ils doivent être différents.
    token = demo("pcf.elkseur")
    assert client.patch("/api/auth/me/telephones", headers=auth(token), json={"telephone": "0555000111", "telephone2": "0555000111"}).status_code == 422
    ok = client.patch("/api/auth/me/telephones", headers=auth(token), json={"telephone": "0555000111", "telephone2": "0770000222"})
    assert ok.status_code == 200 and ok.json()["telephone2"] == "0770000222"
    assert commune is not None


# ---------------------------------------------------------------------- rédaction du plan ORSEC


def _compte(db, email: str):
    return UserRepository(db).get_by_email(email if "@" in email else f"{email}@cadm.dz")


def _remplir(db, fiche, etat: str = "validee") -> None:
    """Fiche complète avec les comptes du module sur le territoire : PCF responsable, PCO et premier agent
    suppléants, autres agents mobilisables ; une mission et un moyen."""
    service = RedactionService(db)
    comptes = list(service._comptes(fiche).values())
    pcf = next(u for u in comptes if u.role_code == "directeur_module")
    pco = next(u for u in comptes if u.role_code == "responsable_module")
    agents = sorted((u for u in comptes if u.role_code == "agent_module"), key=lambda u: u.email)
    fiche.responsable = service.personne_du_compte(pcf, fiche)
    fiche.suppleants = [service.personne_du_compte(pco, fiche), service.personne_du_compte(agents[0], fiche)]
    fiche.membres = [service.personne_du_compte(a, fiche) for a in agents[1:]]
    fiche.missions = ["Mission de test du module"]
    # Correction L5 (CC-12) : missions rangées entre les deux phases.
    fiche.missions_releve = ["Mission de relèvement de test du module"]
    fiche.moyens = [{"designation": "Lot de matériel", "nature": "materiel", "quantite": 1, "etat": "disponible", "localisation": ""}]
    fiche.etat = etat


def _choix(comptes: list[dict], email: str, **extra) -> dict:
    return {**next(c for c in comptes if c["email"] == email), **extra}


def test_sg_opens_the_plan_and_each_pcf_is_asked_for_names_and_phones(client, demo):
    sg = demo("sg.bejaia")
    res = client.post("/api/plans-orsec", headers=auth(sg), json={"echeance": None})
    assert res.status_code == 201, res.text
    plan = res.json()
    assert plan["version"] == 1 and plan["etat"] == "en_redaction" and len(plan["fiches"]) == 13
    assert all(f["redacteur"] for f in plan["fiches"])  # un PCF par module à Béjaïa
    assert [f["missions"] for f in [client.get(f"/api/fiches/{plan['fiches'][0]['id']}", headers=auth(sg)).json()]][0]
    for name in ("pcf.bejaia", "pcf.m7.bejaia"):
        notifs = client.get("/api/notifications", headers=auth(demo(name))).json()
        assert any(n["evenement"] == "FICHE_DEMANDEE" and "deux numéros" in n["message"] and "e-mail" in n["message"] for n in notifs)
    assert client.post("/api/plans-orsec", headers=auth(sg), json={}).status_code == 409
    # El Kseur a déjà une version 2 en cours ; les autres rôles n'ouvrent pas de plan.
    assert client.post("/api/plans-orsec", headers=auth(demo("sg.elkseur")), json={}).status_code == 409
    for name in ("pcf.bejaia", "apc.bejaia", "citoyen.bejaia"):
        assert client.post("/api/plans-orsec", headers=auth(demo(name)), json={}).status_code == 403


def test_pcf_fills_the_sheet_from_module_accounts_imports_csv_and_hands_it_in(client, demo):
    sg = demo("sg.bejaia")
    plan = client.post("/api/plans-orsec", headers=auth(sg), json={}).json()
    pcf = demo("pcf.m2.bejaia")
    fiches = client.get("/api/fiches/mon-module", headers=auth(pcf)).json()
    fiche = next(f for f in fiches if f["plan_id"] == plan["id"])
    assert fiche["module_numero"] == 2 and fiche["peut_modifier"] is True
    url = f"/api/fiches/{fiche['id']}"
    comptes = client.get(f"{url}/comptes", headers=auth(pcf)).json()
    # Comptes du module 2 à Béjaïa : PCF et PCO d'abord (ils peuvent être responsables), puis les agents.
    assert [c["role"] for c in comptes[:2]] == ["directeur_module", "responsable_module"]
    assert all(c["email"] and c["compte_id"] and c["telephone"] and c["telephone2"] for c in comptes)
    assert [c["peut_etre_responsable"] for c in comptes] == [c["role"] != "agent_module" for c in comptes]
    responsable = _choix(comptes, "pcf.m2.bejaia@cadm.dz", fonction="Chef de sûreté de daïra")
    suppleants = [_choix(comptes, "resp.m2.bejaia@cadm.dz"), _choix(comptes, "agent2.m2.bejaia@cadm.dz", categorie="maitrise")]
    ok = client.patch(url, headers=auth(pcf), json={"responsable": responsable, "suppleants": suppleants})
    assert ok.status_code == 200, ok.text
    corps = ok.json()
    assert corps["responsable"]["fonction"] == "Chef de sûreté de daïra" and corps["responsable"]["categorie"] == "cadre"
    assert corps["responsable"]["email"] == "pcf.m2.bejaia@cadm.dz" and corps["suppleants"][1]["categorie"] == "maitrise"
    assert client.patch(url, headers=auth(pcf), json={"suppleants": suppleants + [_choix(comptes, "agent.m2.bejaia@cadm.dz")]}).status_code == 422
    # Modèle CSV (e-mail des comptes), puis import avec aperçu : seules les lignes d'un compte du module passent.
    modele = client.get("/api/plans-orsec/modele.csv", headers=auth(pcf))
    assert modele.status_code == 200 and modele.text.startswith("email;nom;prenom;fonction;categorie")
    csv = ("email;nom;prenom;fonction;categorie\nagent.m2.bejaia@cadm.dz;;;Chef d'équipe;maîtrise\n"
           "inconnu@cadm.dz;;;Agent;\nagent.m3.bejaia@cadm.dz;;;Agent;\nresp.m2.bejaia@cadm.dz;;;Agent;\n"
           "agent.m2.bejaia@cadm.dz;;;Agent;\n")
    apercu = client.post(f"{url}/import", headers=auth(pcf), files={"fichier": ("agents.csv", csv.encode(), "text/csv")})
    assert apercu.status_code == 200, apercu.text
    corps = apercu.json()
    assert [p["email"] for p in corps["lignes"]] == ["agent.m2.bejaia@cadm.dz"] and corps["lignes"][0]["categorie"] == "maitrise"
    assert [e["ligne"] for e in corps["erreurs"]] == [3, 4, 5, 6]
    assert "aucun compte" in corps["erreurs"][0]["message"] and "aucun compte" in corps["erreurs"][1]["message"]
    assert "déjà responsable ou suppléant" in corps["erreurs"][2]["message"] and "Doublon" in corps["erreurs"][3]["message"]
    assert client.get(url, headers=auth(pcf)).json()["membres"] == []  # rien d'enregistré avant d'appliquer
    applique = client.post(f"/api/fiches/imports/{corps['id']}/appliquer", headers=auth(pcf), json={"remplacer": True})
    assert applique.status_code == 200 and [m["fonction"] for m in applique.json()["membres"]] == ["Chef d'équipe"]
    assert applique.json()["moyens_humains"] == {"cadre": 2, "maitrise": 2, "execution": 0}
    assert client.post(f"/api/fiches/imports/{corps['id']}/appliquer", headers=auth(pcf), json={}).status_code == 409
    # Remise : le secrétaire général est prévenu ; la fiche n'est plus modifiable.
    remise = client.post(f"{url}/remettre", headers=auth(pcf))
    assert remise.status_code == 200 and remise.json()["etat"] == "remise"
    assert "FICHE_REMISE" in _events(client, sg)
    assert client.patch(url, headers=auth(pcf), json={"missions": ["Une mission"]}).status_code == 409
    # Cloisonnement : un autre PCF, le PCO (plan non en vigueur), une autre commune ne voient pas la fiche.
    for name in ("pcf.m3.bejaia", "resp.m2.bejaia", "pcf.m2.elkseur", "sg.elkseur"):
        assert client.get(url, headers=auth(demo(name))).status_code == 404, name
    assert client.patch(url, headers=auth(demo("pcf.m3.bejaia")), json={"missions": ["Une mission"]}).status_code == 404


def test_people_in_a_sheet_are_existing_accounts_of_the_module(client, demo, db):
    """Personne n'est inventé : chaque personne est un compte actif du module sur le territoire ; identité,
    e-mail et numéros viennent du compte ; une personne ne figure qu'une fois."""
    pcf = demo("pcf.m7.elkseur")
    sg = demo("sg.elkseur")
    plan = next(p for p in client.get("/api/plans-orsec", headers=auth(sg)).json() if p["etat"] == "en_redaction")
    url = f"/api/fiches/{next(f['id'] for f in plan['fiches'] if f['module_numero'] == 7)}"
    comptes = client.get(f"{url}/comptes", headers=auth(pcf)).json()
    assert {"agent.m7.elkseur@cadm.dz", "agent2.m7.elkseur@cadm.dz", "resp.m7.elkseur@cadm.dz", "pcf.m7.elkseur@cadm.dz"} == {c["email"] for c in comptes}
    fictif = {"nom": "Inventé", "prenom": "Agent", "fonction": "Agent", "telephone": "0555123456", "telephone2": "0661123456"}
    res = client.patch(url, headers=auth(pcf), json={"membres": [fictif]})
    assert res.status_code == 422 and "comptes du module" in res.json()["detail"]
    for autre in ("agent.m6.elkseur", "agent.m7.bejaia", "citoyen.elkseur"):
        res = client.patch(url, headers=auth(pcf), json={"membres": [{"compte_id": _compte(db, autre).id}]})
        assert res.status_code == 422 and "n'est pas un compte actif du module 7" in res.json()["detail"], autre
    agent = _choix(comptes, "agent.m7.elkseur@cadm.dz")
    res = client.patch(url, headers=auth(pcf), json={"responsable": agent})
    assert res.status_code == 422 and "PCF" in res.json()["detail"]
    responsable = _choix(comptes, "pcf.m7.elkseur@cadm.dz")
    res = client.patch(url, headers=auth(pcf), json={"responsable": responsable, "suppleants": [], "membres": [responsable]})
    assert res.status_code == 422 and "deux fois" in res.json()["detail"]
    assert client.patch(url, headers=auth(pcf), json={"membres": [{**agent, "categorie": "chef"}]}).status_code == 422
    assert client.patch(url, headers=auth(pcf), json={"membres": [{**agent, "fonction": "x"}]}).status_code == 422
    # Ce que le client envoie à la place du compte (nom, numéros, e-mail) est ignoré : le compte fait foi.
    truque = {**agent, "nom": "Faux", "telephone": "0555999999", "email": "faux@x.dz", "fonction": "Chef de centre d'hébergement"}
    res = client.patch(url, headers=auth(pcf), json={"responsable": responsable, "suppleants": [_choix(comptes, "resp.m7.elkseur@cadm.dz"),
                       _choix(comptes, "agent2.m7.elkseur@cadm.dz")], "membres": [truque]})
    assert res.status_code == 200, res.text
    membre = res.json()["membres"][0]
    assert membre["nom"] == agent["nom"] and membre["telephone"] == agent["telephone"] and membre["email"] == "agent.m7.elkseur@cadm.dz"
    assert membre["fonction"] == "Chef de centre d'hébergement" and membre["commune"] == "El Kseur"
    # Un compte désactivé après la saisie bloque la remise (CC-09), jusqu'à sa réactivation.
    compte = _compte(db, "agent.m7.elkseur")
    compte.actif = False
    db.commit()
    res = client.post(f"{url}/remettre", headers=auth(pcf))
    assert res.status_code == 422 and "pas un compte actif" in res.json()["detail"]
    compte.actif = True
    db.commit()
    # Les numéros à jour du compte sont repris à la remise.
    assert client.patch("/api/auth/me/telephones", headers=auth(demo("agent.m7.elkseur")),
                        json={"telephone": "0770123123", "telephone2": "0661123123"}).status_code == 200
    remise = client.post(f"{url}/remettre", headers=auth(pcf))
    assert remise.status_code == 200, remise.text
    assert remise.json()["membres"][0]["telephone"] == "0770123123"


def test_sg_does_not_fill_sheets_he_reviews_those_handed_in(client, demo):
    """Le secrétaire général ne saisit ni ne modifie une fiche : il désigne le PCF, relance, valide une fiche
    remise ou la renvoie avec un motif."""
    sg = demo("sg.elkseur")
    plan = next(p for p in client.get("/api/plans-orsec", headers=auth(sg)).json() if p["etat"] == "en_redaction")
    f7 = next(f for f in plan["fiches"] if f["module_numero"] == 7)
    url = f"/api/fiches/{f7['id']}"
    detail = client.get(url, headers=auth(sg)).json()
    assert detail["peut_modifier"] is False and detail["peut_remettre"] is False and detail["peut_valider"] is False
    assert client.patch(url, headers=auth(sg), json={"missions": ["Mission saisie par le SG"]}).status_code == 403
    for chemin in ("comptes", "moyens"):
        assert client.get(f"{url}/{chemin}", headers=auth(sg)).status_code == 403, chemin
    assert client.post(f"{url}/remettre", headers=auth(sg)).status_code == 403
    assert client.post(f"{url}/import", headers=auth(sg), files={"fichier": ("a.csv", b"email\n", "text/csv")}).status_code == 403
    assert client.post(f"{url}/revue", headers=auth(sg), json={"valider": True}).status_code == 409  # pas encore remise
    # Une fiche remise : le SG la consulte et la valide ; il ne la modifie toujours pas.
    remise = next(f for f in plan["fiches"] if f["etat"] == "remise")
    detail = client.get(f"/api/fiches/{remise['id']}", headers=auth(sg)).json()
    assert detail["peut_modifier"] is False and detail["peut_valider"] is True and detail["peut_revoir"] is True
    assert client.patch(f"/api/fiches/{remise['id']}", headers=auth(sg), json={"missions": ["Mission saisie par le SG"]}).status_code == 403
    assert client.post(f"/api/fiches/{remise['id']}/revue", headers=auth(sg), json={"valider": True}).json()["etat"] == "validee"
    # Les autres rôles non plus : autorité, PCO, agent.
    for name in ("apc.elkseur", "resp.m7.elkseur", "agent.m7.elkseur"):
        assert client.patch(url, headers=auth(demo(name)), json={"missions": ["Mission saisie"]}).status_code == 403, name


def test_sg_reviews_reminds_and_sends_back(client, demo):
    sg = demo("sg.elkseur")
    plan = next(p for p in client.get("/api/plans-orsec", headers=auth(sg)).json() if p["etat"] == "en_redaction")
    remise = next(f for f in plan["fiches"] if f["etat"] == "remise")
    url = f"/api/fiches/{remise['id']}/revue"
    assert client.post(url, headers=auth(sg), json={"valider": False}).status_code == 400
    res = client.post(url, headers=auth(sg), json={"valider": False, "commentaire": "Le second suppléant n'a qu'un numéro."})
    assert res.status_code == 200 and res.json()["etat"] == "a_corriger"
    pcf = demo(f"pcf.m{remise['module_numero']}.elkseur")
    assert "FICHE_A_CORRIGER" in _events(client, pcf)
    # Relance : message du secrétaire général aux PCF dont la fiche n'est pas remise.
    relance = client.post(f"/api/plans-orsec/{plan['id']}/relancer", headers=auth(sg),
                          json={"message": "Merci d'envoyer les noms et les deux numéros de vos agents avant vendredi."})
    assert relance.status_code == 200 and len(relance.json()) == 10  # 9 à remplir + celle à corriger
    msgs = [n["message"] for n in client.get("/api/notifications", headers=auth(demo("pcf.m9.elkseur"))).json()]
    assert any("avant vendredi" in m for m in msgs)
    assert client.post(f"/api/plans-orsec/{plan['id']}/relancer", headers=auth(demo("apc.elkseur")), json={"message": "x" * 5}).status_code == 403


def test_coherence_checks_cc01_to_cc12(client, demo, db):
    sg = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    plan = RedactionService(db).ouvrir(sg)
    for fiche in plan.fiches:
        _remplir(db, fiche)
    db.commit()
    rendre_pret(plan.id)
    db.refresh(plan)
    assert all(c["ok"] for c in cc.controler(plan)), [c for c in cc.controler(plan) if not c["ok"]]

    def casse(regle, action, bloquant=True):
        db.refresh(plan)
        for fiche in plan.fiches:
            _remplir(db, fiche)
        f = plan.fiches[3]
        action(f)
        db.commit()
        db.refresh(plan)
        resultats = cc.controler(plan)
        assert [c["code"] for c in resultats if not c["ok"]] == [regle], regle
        assert cc.bloquants(resultats) == ([regle] if bloquant else [])

    casse("CC-01", lambda f: setattr(f, "etat", "remise"))
    casse("CC-02", lambda f: setattr(f, "responsable", {}))
    casse("CC-03", lambda f: setattr(f, "suppleants", f.suppleants[:1]))
    casse("CC-04", lambda f: setattr(f, "membres", [{**f.membres[0], "telephone2": ""}]))
    casse("CC-05", lambda f: setattr(f, "membres", [{**f.membres[0], "telephone2": f.membres[0]["telephone"]}]))
    casse("CC-06", lambda f: setattr(f, "membres", [{**f.membres[0], "telephone": f.responsable["telephone"]}]))
    casse("CC-07", lambda f: (setattr(f, "missions", []), setattr(f, "missions_releve", [])))
    casse("CC-08", lambda f: setattr(f, "membres", []))
    casse("CC-09", lambda f: setattr(f, "membres", [{**f.membres[0], "compte_id": None, "nom": "Inventé"}]))
    casse("CC-10", lambda f: setattr(f, "membres", [*f.membres, f.responsable]))
    casse("CC-11", lambda f: setattr(f, "moyens", []), bloquant=False)
    # Correction L5 (loi 24-04, art. 89) : missions toutes laissées en urgence = avertissement, pas un blocage.
    casse("CC-12", lambda f: setattr(f, "missions_releve", []), bloquant=False)


def test_submission_is_blocked_until_checks_pass(client, demo):
    sg = demo("sg.elkseur")
    plan = next(p for p in client.get("/api/plans-orsec", headers=auth(sg)).json() if p["etat"] == "en_redaction")
    res = client.post(f"/api/plans-orsec/{plan['id']}/soumettre", headers=auth(sg))
    assert res.status_code == 422 and "CC-01" in res.json()["detail"]
    controles = client.get(f"/api/plans-orsec/{plan['id']}/controles", headers=auth(sg)).json()
    assert [c["code"] for c in controles] == [f"CC-{i:02d}" for i in range(1, 16)]
    assert next(c for c in controles if c["code"] == "CC-01")["ok"] is False
    assert [c["code"] for c in controles if not c["bloquant"]] == ["CC-11", "CC-12"]


def test_full_circuit_until_the_plan_is_in_force(client, demo, db):
    """Ouverture (démo), fiches remplies, revue, soumission, approbation par arrêté : la version 2 entre en
    vigueur, la version 1 est archivée ; le wali est informé ; le PCO consulte la fiche de son module."""
    sg = demo("sg.elkseur")
    plan = next(p for p in client.get("/api/plans-orsec", headers=auth(sg)).json() if p["etat"] == "en_redaction")
    obj = db.get(PlanOrsec, plan["id"])
    for fiche in obj.fiches:
        if fiche.etat == "a_remplir":
            _remplir(db, fiche, "remise")
    db.commit()
    for f in client.get(f"/api/plans-orsec/{plan['id']}", headers=auth(sg)).json()["fiches"]:
        if f["etat"] == "remise":
            res = client.post(f"/api/fiches/{f['id']}/revue", headers=auth(sg), json={"valider": True})
            assert res.status_code == 200, res.text
    tenir_commission(plan["id"])  # OC-12 C1 : PV de la commission exigé avant la soumission
    soumis = client.post(f"/api/plans-orsec/{plan['id']}/soumettre", headers=auth(sg))
    assert soumis.status_code == 200, soumis.text
    assert soumis.json()["etat"] == "soumis"
    apc = demo("apc.elkseur")
    assert "PLAN_A_APPROUVER" in _events(client, apc)
    url = f"/api/plans-orsec/{plan['id']}/decision"
    assert client.post(url, headers=auth(apc), json={"approuver": True}).status_code == 422  # arrêté exigé
    assert client.post(url, headers=auth(demo("apc.bejaia")), json={"approuver": True, "arrete_numero": "1"}).status_code == 404
    assert client.post(url, headers=auth(sg), json={"approuver": True, "arrete_numero": "1"}).status_code == 403
    # L5 : délibération de l'APC et scan signé du plan exigés.
    assert client.post(url, headers=auth(apc), json={"approuver": True, "arrete_numero": "07/2026"}).status_code == 422
    ok = approuver(client, apc, plan["id"], "07/2026")
    # Décret 19-59, art. 10 : approuvé par le P/APC, le plan communal attend le visa du wali.
    assert ok.status_code == 200 and ok.json()["etat"] == "vise_attente" and ok.json()["arrete_numero"] == "07/2026"
    assert "PLAN_A_VISER" in _events(client, demo("wali"))
    ok = viser(client, demo("wali"), plan["id"])
    assert ok.status_code == 200 and ok.json()["etat"] == "en_vigueur" and ok.json()["vise_le"] and ok.json()["verrouille"]
    etats = {p["version"]: p["etat"] for p in client.get("/api/plans-orsec", headers=auth(sg)).json()}
    assert etats == {1: "archive", 2: "en_vigueur"}
    # Le PCO consulte (sans modifier) la fiche de son module dans le plan en vigueur.
    fiches = client.get("/api/fiches/mon-module", headers=auth(demo("resp.m5.elkseur"))).json()
    assert [f["plan_id"] for f in fiches] == [plan["id"]] and fiches[0]["peut_modifier"] is False
    assert fiches[0]["membres"] and fiches[0]["responsable"]["telephone2"] and fiches[0]["responsable"]["email"]
    # Exports JSON et PDF : personnes avec e-mail et catégorie, moyens humains, zones à risque du territoire.
    js = client.get(f"/api/plans-orsec/{plan['id']}/export.json", headers=auth(sg)).json()
    assert len(js["modules"]) == 13 and js["arrete"] == "07/2026" and js["modules"][0]["agents"]
    assert js["modules"][0]["responsable"]["email"] and sum(js["modules"][0]["moyens_humains"].values()) >= 4
    zones = {z["libelle"] for z in js["zones_risque"]}
    assert "Plaine de la Soummam à El Kseur" in zones and "RN26 — sens unique" in zones
    assert "Carrefour Amriou" not in zones  # commune de Béjaïa, pas El Kseur
    pdf = client.get(f"/api/plans-orsec/{plan['id']}/export.pdf", headers=auth(apc))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    brut = texte_continu(plan_pdf(db.get(PlanOrsec, plan["id"]), compression=False))
    assert "Module 13" in brut and "Zones " in brut and "E-mail" in brut
    # Une nouvelle version peut être ouverte ; elle reprend la version en vigueur.
    v3 = client.post("/api/plans-orsec", headers=auth(sg), json={})
    assert v3.status_code == 201 and v3.json()["version"] == 3


def test_authority_can_send_the_plan_back(client, demo, db):
    sg_user = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    plan = RedactionService(db).ouvrir(sg_user)
    for fiche in plan.fiches:
        _remplir(db, fiche)
    db.commit()
    sg = demo("sg.bejaia")
    tenir_commission(plan.id)  # OC-12 C1 : PV de la commission exigé avant la soumission
    assert client.post(f"/api/plans-orsec/{plan.id}/soumettre", headers=auth(sg)).status_code == 200
    apc = demo("apc.bejaia")
    url = f"/api/plans-orsec/{plan.id}/decision"
    assert client.post(url, headers=auth(apc), json={"approuver": False}).status_code == 400
    res = client.post(url, headers=auth(apc), json={"approuver": False, "motif": "Compléter les moyens du module 6."})
    assert res.status_code == 200 and res.json()["etat"] == "en_redaction" and res.json()["motif_renvoi"]
    assert "PLAN_RENVOYE" in _events(client, sg)
    # Le secrétaire général peut renvoyer une fiche validée au PCF.
    fid = res.json()["fiches"][5]["id"]
    assert client.post(f"/api/fiches/{fid}/revue", headers=auth(sg), json={"valider": False, "commentaire": "Ajouter les moyens."}).json()["etat"] == "a_corriger"


def test_roles_without_drafting_rights(client, demo):
    assert client.get("/api/plans-orsec", headers=auth(demo("citoyen.elkseur"))).status_code == 403
    # Sprint 4 (D5) : l'agent lit la fiche de son module (fiche:lire), comme le PCO ; il ne voit aucun plan rédigé
    # et ne peut ni en ouvrir ni en approuver.
    agent = auth(demo("agent.m1.elkseur"))
    assert client.get("/api/plans-orsec", headers=agent).json() == []
    assert client.post("/api/plans-orsec", headers=agent, json={}).status_code == 403


def test_minister_sees_no_local_plan(client, demo):
    assert client.get("/api/plans-orsec", headers=auth(demo("ministre"))).json() == []


def test_wali_follows_communal_plans_and_pco_sees_only_the_plan_in_force(client, demo, db):
    wali_plans = client.get("/api/plans-orsec", headers=auth(demo("wali"))).json()
    assert {p["territoire"] for p in wali_plans} == {"El Kseur"}
    assert client.get("/api/plans-orsec", headers=auth(demo("resp.m1.elkseur"))).json() == []
    fiches = client.get("/api/fiches/mon-module", headers=auth(demo("resp.m1.elkseur"))).json()
    assert [f["plan_etat"] for f in fiches] == ["en_vigueur"]
    pcf = client.get("/api/fiches/mon-module", headers=auth(demo("pcf.elkseur"))).json()
    assert {f["plan_etat"] for f in pcf} == {"en_vigueur", "en_redaction"}
    # Sprint 4 (D5) : l'agent lit la fiche de son module dans le plan en vigueur, rien d'autre.
    agent = demo("agent.m1.elkseur")
    vues = client.get("/api/fiches/mon-module", headers=auth(agent)).json()
    assert [(f["plan_etat"], f["module_numero"]) for f in vues] == [("en_vigueur", 1)]
    assert client.get(f"/api/fiches/{vues[0]['id']}", headers=auth(agent)).status_code == 200
    autre = next(f for f in pcf if f["plan_etat"] == "en_redaction")
    assert client.get(f"/api/fiches/{autre['id']}", headers=auth(agent)).status_code == 404
    assert client.get("/api/plans-orsec", headers=auth(agent)).json() == []
    assert client.patch(f"/api/fiches/{vues[0]['id']}", headers=auth(agent), json={"commentaire": "x"}).status_code == 403
    notif = db.scalar(select(Notification).limit(1))
    assert notif is None or notif.id > 0


# ---------------------------------------------------------------------- cas limites de la rédaction


def test_csv_import_edge_cases():
    from app.core.exceptions import BusinessRuleError
    from app.modules.redaction import csv_import

    with pytest.raises(BusinessRuleError):
        csv_import.lire(b"")
    with pytest.raises(BusinessRuleError):
        csv_import.lire(b"x" * (csv_import.TAILLE_MAX + 1))
    with pytest.raises(BusinessRuleError, match="email"):
        csv_import.lire("fonction,categorie\nA,B\n".encode())
    # Virgule comme séparateur, en-têtes avec accents, encodage Windows, doublon, e-mail manquant ou invalide,
    # catégorie inconnue, ligne vide.
    texte = ("E-mail,Nom,Catégorie\na@cadm.dz,Haddad,Agent de maîtrise\nA@cadm.dz,Haddad,\n,Ouali,\npas-un-mail,Saïdi,\n"
             "b@cadm.dz,,chef\n,,\nc@cadm.dz,Saïdi,exécution\n")
    lignes, erreurs = csv_import.lire(texte.encode("cp1252"))
    assert [(p["email"], p["categorie"]) for p in lignes] == [("a@cadm.dz", "maitrise"), ("c@cadm.dz", "execution")]
    assert [e["ligne"] for e in erreurs] == [3, 4, 5, 6]
    assert "Doublon" in erreurs[0]["message"] and "manquant" in erreurs[1]["message"]
    assert "invalide" in erreurs[2]["message"] and "Catégorie" in erreurs[3]["message"]
    trop = "email\n" + "".join(f"a{i}@cadm.dz\n" for i in range(csv_import.LIGNES_MAX + 2))
    lignes, erreurs = csv_import.lire(trop.encode())
    assert len(lignes) == csv_import.LIGNES_MAX and "Au-delà" in erreurs[-1]["message"]


def test_drafting_guards(client, demo, db):
    from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError

    service = RedactionService(db)
    users = UserRepository(db)
    sg = users.get_by_email("sg.bejaia@cadm.dz")
    with pytest.raises(PermissionDeniedError):
        service.ouvrir(users.get_by_email("pcf.bejaia@cadm.dz"))
    from datetime import date, timedelta

    with pytest.raises(BusinessRuleError):
        service.ouvrir(sg, date.today() - timedelta(days=1))
    plan = service.ouvrir(sg, date.today() + timedelta(days=10))
    fiche = plan.fiches[1]
    pcf = users.get_by_email("pcf.m2.bejaia@cadm.dz")
    # Affectation : seul le PCF du module, par le secrétaire général ; seul le PCF désigné remplit la fiche.
    assert service.affecter(sg, fiche.id, pcf.id).redacteur_id == pcf.id
    with pytest.raises(BusinessRuleError):
        service.affecter(sg, fiche.id, users.get_by_email("pcf.m3.bejaia@cadm.dz").id)
    with pytest.raises(NotFoundError):
        service.affecter(users.get_by_email("sg.elkseur@cadm.dz"), fiche.id, pcf.id)
    fiche.redacteur_id = None
    db.commit()
    with pytest.raises(PermissionDeniedError):
        service.modifier_fiche(pcf, fiche.id, {"missions": ["Assurer l'ordre public"]})
    service.affecter(sg, fiche.id, pcf.id)
    # Remise impossible d'une fiche vide ; validation et renvoi impossibles avant la remise.
    with pytest.raises(BusinessRuleError, match="incomplète"):
        service.remettre(pcf, fiche.id)
    with pytest.raises(ConflictError):
        service.revoir(sg, fiche.id, True)
    with pytest.raises(ConflictError):
        service.revoir(sg, fiche.id, False, "Fiche vide à compléter.")
    # Moyens et missions nettoyés et contrôlés.
    fiche = service.modifier_fiche(pcf, fiche.id, {
        "missions": ["  Assurer   l'ordre public  ", ""],
        "moyens": [{"designation": " Véhicule de patrouille ", "nature": "vehicule", "quantite": "3"}, {"designation": " "}],
    })
    assert fiche.missions == ["Assurer l'ordre public"]
    assert fiche.moyens == [{"designation": "Véhicule de patrouille", "nature": "vehicule", "quantite": 3, "etat": "disponible", "localisation": ""}]
    for moyens in (
        [{"designation": "Véhicule", "nature": "véhicule", "quantite": 1}],  # type inconnu
        [{"designation": "Véhicule", "nature": "vehicule", "quantite": 0}],  # nombre
        [{"designation": "Véhicule", "nature": "vehicule", "quantite": 1, "etat": "cassé"}],  # état
        [{"designation": "V", "nature": "vehicule", "quantite": 1}],  # désignation trop courte
        [{"designation": "Véhicule", "nature": "vehicule", "quantite": 1}, {"designation": "véhicule", "nature": "engin", "quantite": 2}],
        [{"designation": "Véhicule", "nature": "vehicule", "quantite": 1, "moyen_id": 999999}],  # hors inventaire
    ):
        with pytest.raises(BusinessRuleError):
            service.modifier_fiche(pcf, fiche.id, {"moyens": moyens})
    for missions in (["x"], ["Assurer l'ordre", "assurer l'ordre"], [f"Mission numéro {i}" for i in range(21)]):
        with pytest.raises(BusinessRuleError):
            service.modifier_fiche(pcf, fiche.id, {"missions": missions})
    with pytest.raises(BusinessRuleError):
        service.modifier_fiche(pcf, fiche.id, {"responsable": {"nom": "Seul"}})
    # Import : un e-mail sans compte ne donne aucune ligne ; import d'un autre utilisateur.
    imp = service.import_apercu(pcf, fiche.id, "email\npersonne@nulle-part.dz\n".encode(), "x.csv")
    assert imp.lignes == [] and "aucun compte" in imp.erreurs[0]["message"]
    with pytest.raises(BusinessRuleError):
        service.import_appliquer(pcf, imp.id)
    with pytest.raises(NotFoundError):
        service.import_appliquer(users.get_by_email("pcf.m3.bejaia@cadm.dz"), imp.id)
    # Plan non en rédaction : plus de relance ni de modification.
    plan.etat = "soumis"
    db.commit()
    with pytest.raises(ConflictError):
        service.relancer(sg, plan.id, "Relance de test")
    with pytest.raises(ConflictError):
        service.modifier_fiche(pcf, fiche.id, {"missions": ["Assurer l'ordre public"]})
    with pytest.raises(ConflictError):
        service.soumettre(sg, plan.id)
    with pytest.raises(ConflictError):
        service.revoir(sg, fiche.id, True)
    plan.etat = "en_redaction"
    db.commit()
    with pytest.raises(ConflictError):
        service.decider(users.get_by_email("apc.bejaia@cadm.dz"), plan.id, True, "1/2026")
    # Liste et lecture pour le wali (plan communal de sa wilaya) ; un PCO ne lit pas une version en rédaction.
    assert plan.id in [p.id for p in service.list(users.get_by_email("wali@cadm.dz"))]
    assert service.list(users.get_by_email("citoyen.bejaia@cadm.dz")) == []
    with pytest.raises(NotFoundError):
        service.get_for(plan.id, users.get_by_email("apc.elkseur@cadm.dz"))
    with pytest.raises(NotFoundError):
        service.get(999999)


# ---------------------------------------------------------------------- rapport général : comptes rendus des PCF


def test_each_pcf_writes_a_module_report_and_the_general_report_is_assembled(client, demo, db):
    """Comptes rendus des deux phases demandés au passage en relèvement, rédigés et remis par les PCF avant la
    levée (elle les exige) : le rapport général est complet dès la levée."""
    apc = demo("apc.elkseur")
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."}).json()
    assert client.post(f"/api/plans/{plan['id']}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    crs = client.get(f"/api/plans/{plan['id']}", headers=auth(apc)).json()["comptes_rendus"]
    # Fiche 02 du canevas (inondation) : intervention les 13 modules ; relèvement 4, 6, 7, 8, 9, 11, 12, 13.
    par_phase = {(c["phase"], c["module_numero"]) for c in crs}
    assert {n for p, n in par_phase if p == "urgence"} == set(range(1, 14))
    assert {n for p, n in par_phase if p == "rehabilitation"} == {4, 6, 7, 8, 9, 11, 12, 13}
    assert [c["phase"] for c in crs] == sorted((c["phase"] for c in crs), key=lambda p: p != "urgence")  # intervention d'abord
    assert all(c["etat"] == "a_rediger" and c["pcf"] for c in crs)
    pcf = demo("pcf.elkseur")
    assert "COMPTE_RENDU_DEMANDE" in _events(client, pcf)
    # Le module 1 n'intervient plus en relèvement : il n'a que le compte rendu de la phase d'urgence.
    mien = client.get("/api/comptes-rendus", headers=auth(pcf)).json()
    assert [(c["module_numero"], c["phase"]) for c in mien] == [(1, "urgence")]
    cr = mien[0]["id"]
    # Brouillon, puis remise ; sans actions, la remise est refusée.
    assert client.patch(f"/api/comptes-rendus/{cr}", headers=auth(pcf), json={"bilan": "Aucune victime."}).status_code == 200
    assert client.post(f"/api/comptes-rendus/{cr}/remettre", headers=auth(pcf), json={}).status_code == 400
    ok = client.post(f"/api/comptes-rendus/{cr}/remettre", headers=auth(pcf), json={
        "actions": "Évacuation de 40 familles du quartier bas.", "ressources_humaines": "12 sapeurs-pompiers, 2 équipes",
        "moyens_materiels": "2 camions, 1 embarcation"})
    assert ok.status_code == 200 and ok.json()["etat"] == "remis" and ok.json()["bilan"] == "Aucune victime."
    assert client.patch(f"/api/comptes-rendus/{cr}", headers=auth(pcf), json={"bilan": "x"}).status_code == 409
    assert "COMPTE_RENDU_REMIS" in _events(client, apc) and "COMPTE_RENDU_REMIS" in _events(client, demo("sg.elkseur"))
    # Cloisonnement : un autre PCF ne voit pas ce compte rendu ; l'agent n'a pas accès.
    assert client.patch(f"/api/comptes-rendus/{cr}", headers=auth(demo("pcf.m2.elkseur")), json={"bilan": "x"}).status_code == 404
    assert client.get("/api/comptes-rendus", headers=auth(demo("agent.m1.elkseur"))).status_code == 403
    # Tant que les autres modules n'ont pas remis, la levée est refusée.
    assert client.post(f"/api/plans/{plan['id']}/lever", headers=auth(apc), json={"motif": "Décrue."}).status_code == 409
    # Tous les PCF remettent : l'autorité est prévenue que le plan peut être levé.
    for c in crs:
        if c["module_numero"] != 1:
            token = demo(f"pcf.m{c['module_numero']}.elkseur")
            res = client.post(f"/api/comptes-rendus/{c['compte_rendu_id']}/remettre", headers=auth(token),
                              json={"actions": "Interventions du module."})
            assert res.status_code == 200, res.text
    assert any("peut être levé" in n["message"] for n in client.get("/api/notifications", headers=auth(apc)).json())
    assert client.post(f"/api/plans/{plan['id']}/lever", headers=auth(apc), json={"motif": "Décrue."}).status_code == 200
    # Rapport général complet dès la levée, annoncé au wali ; le PDF contient les comptes rendus.
    assert "RAPPORT_GENERAL_COMPLET" in _events(client, demo("wali"))
    general = _rapport(client, demo("wali"), plan["id"])
    assert len(general["comptes_rendus"]) == len(crs) and all(c["etat"] == "remis" for c in general["comptes_rendus"])
    brut = texte_continu(rapport_pdf(general["contenu"], compression=False, comptes_rendus=general["comptes_rendus"]))
    assert "Comptes rendus des modules" in brut and "40 familles" in brut


def test_report_names_who_lifted_and_counts_the_origin_intervention(client, demo, db):
    """Le rapport nomme l'autorité qui lève, et compte l'intervention ouverte avant le déclenchement."""
    from tests.conftest import create_signalement

    s = create_signalement(client, demo("citoyen.elkseur"), categorie="incendie_foret", description="Feu de forêt près des maisons.")
    sid = s.json()["id"]
    pco = demo("resp.m1.elkseur")
    client.post(f"/api/signalements/{sid}/confirmer", headers=auth(pco), json={"gravite": 3})
    iid = client.post("/api/interventions", headers=auth(pco), json={"signalement_id": sid, "agents": []}).json()["id"]
    client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(pco), json={"motif": "Le feu gagne."})
    demande = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo("pcf.elkseur")), json={"motif": "PCO dépassé."}).json()["demande"]
    plan = client.post(f"/api/demandes/{demande['id']}/traiter", headers=auth(demo("apc.elkseur")), json={"accepter": True, "evacuation": EVAC_DECL}).json()["plan"]
    client.post(f"/api/plans/{plan['id']}/phase", headers=auth(demo("apc.elkseur")), json={"phase": "rehabilitation"})
    remettre_comptes_rendus(plan["id"])
    assert client.post(f"/api/plans/{plan['id']}/lever", headers=auth(demo("apc.elkseur")), json={"motif": "Feu éteint."}).status_code == 200
    contenu = _rapport(client, demo("wali"), plan["id"])["contenu"]
    assert contenu["plan"]["leve_par"].startswith("Président de l'APC")
    assert contenu["interventions"]["total"] == 1 and contenu["interventions"]["hors_controle"] == 1
    assert contenu["plan"]["origine"] == "Situation hors de contrôle"


def test_sg_designates_the_director_of_each_module_who_is_notified(client, demo):
    sg = demo("sg.bejaia")
    plan = client.post("/api/plans-orsec", headers=auth(sg), json={}).json()
    fiche = next(f for f in plan["fiches"] if f["module_numero"] == 3)
    candidats = client.get(f"/api/fiches/{fiche['id']}/pcf", headers=auth(sg)).json()
    assert [c["nom_complet"] for c in candidats] == ["Directeur de la Santé et de la Population — commune de Béjaïa (démo)"]
    res = client.post(f"/api/fiches/{fiche['id']}/affecter", headers=auth(sg), json={"redacteur_id": candidats[0]["id"]})
    assert res.status_code == 200 and res.json()["redacteur_id"] == candidats[0]["id"]
    msgs = [n["message"] for n in client.get("/api/notifications", headers=auth(demo("pcf.m3.bejaia"))).json()]
    assert any("vous désigne" in m and "agents mobilisables" in m for m in msgs)
    assert client.get(f"/api/fiches/{fiche['id']}/pcf", headers=auth(demo("pcf.m3.bejaia"))).status_code == 403


def test_demo_starts_without_any_drafted_plan(db):
    """La démonstration ne charge aucun plan rédigé ; un ancien plan d'exemple (personnes fictives) est retiré."""
    from app.modules.organismes.models import Module
    from app.modules.redaction.models import FichePlan, PlanOrsec
    from app.seed import _personne_fictive, seed_demo
    from tests.conftest import DEMO

    seed_demo(db, DEMO)
    assert db.scalars(select(PlanOrsec)).all() == []
    kseur = TerritoireRepository(db).find("El Kseur", "commune")
    sg = UserRepository(db).get_by_email("sg.elkseur@cadm.dz")
    ancien = PlanOrsec(territoire_id=kseur.id, niveau="commune", version=1, etat="en_vigueur", ouvert_par_id=sg.id)
    db.add(ancien)
    db.flush()
    for i, module in enumerate(db.scalars(select(Module).order_by(Module.numero))):
        db.add(FichePlan(plan_id=ancien.id, module_id=module.id, etat="validee", responsable=_personne_fictive(i, "Responsable", "X")))
    db.commit()
    seed_demo(db, DEMO)
    assert db.scalars(select(PlanOrsec)).all() == []


def test_sheet_takes_means_from_the_module_inventory_and_approval_records_new_ones(client, demo, db):
    """La fiche reprend les moyens déjà recensés par le module ; ceux saisis à la main rejoignent l'inventaire à
    l'approbation : le PCO, le PCF et l'agent du module les retrouvent dans « Moyens »."""
    sg_user = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    plan = RedactionService(db).ouvrir(sg_user)
    for fiche in plan.fiches:
        _remplir(db, fiche, "a_remplir" if fiche.module.numero == 1 else "validee")
    db.commit()
    sg = demo("sg.bejaia")
    pcf = demo("pcf.bejaia")
    f1 = next(f for f in client.get(f"/api/plans-orsec/{plan.id}", headers=auth(sg)).json()["fiches"] if f["module_numero"] == 1)
    url = f"/api/fiches/{f1['id']}"
    inventaire = client.get(f"{url}/moyens", headers=auth(pcf)).json()
    assert len(inventaire) >= 9 and all(m["moyen_id"] and m["nature"] in ("vehicule", "materiel") for m in inventaire)
    assert {m["etat"] for m in inventaire} == {"disponible", "indisponible"} and all(m["localisation"] == "Béjaïa" for m in inventaire)
    assert client.get(f"{url}/moyens", headers=auth(sg)).status_code == 403
    assert client.get(f"{url}/moyens", headers=auth(demo("pcf.m2.bejaia"))).status_code == 404
    drone = {"designation": "Drone de reconnaissance", "nature": "materiel", "quantite": 2, "etat": "disponible", "localisation": "Unité principale"}
    res = client.patch(url, headers=auth(pcf), json={"moyens": inventaire[:2] + [drone]})
    assert res.status_code == 200, res.text
    assert [m["moyen_id"] for m in res.json()["moyens"]] == [inventaire[0]["moyen_id"], inventaire[1]["moyen_id"], None]
    assert client.patch(url, headers=auth(pcf), json={"moyens": inventaire[:1] + inventaire[:1]}).status_code == 422
    assert client.post(f"{url}/remettre", headers=auth(pcf)).status_code == 200
    assert client.post(f"{url}/revue", headers=auth(sg), json={"valider": True}).status_code == 200
    tenir_commission(plan.id)  # OC-12 C1 : PV de la commission exigé avant la soumission
    assert client.post(f"/api/plans-orsec/{plan.id}/soumettre", headers=auth(sg)).status_code == 200
    avant = len(client.get("/api/moyens", headers=auth(demo("resp.m1.bejaia"))).json())
    ok = approuver(client, demo("apc.bejaia"), plan.id, "3/2026")
    assert ok.status_code == 200 and ok.json()["etat"] == "vise_attente"
    ok = viser(client, demo("wali"), plan.id)
    assert ok.status_code == 200 and ok.json()["etat"] == "en_vigueur"
    # Le drone saisi à la main est inscrit une seule fois dans l'inventaire du module 1 de Béjaïa.
    apres = client.get("/api/moyens", headers=auth(demo("resp.m1.bejaia"))).json()
    drones = [m for m in apres if m["designation"] == "Drone de reconnaissance"]
    # « Lot de matériel » (fiche remplie par le jeu d'essai) est inscrit aussi pour les modules qui en ont un.
    assert len(drones) == 1 and drones[0]["quantite"] == 2 and drones[0]["commune"] == "Béjaïa"
    assert len(apres) == avant + 1
    assert "Drone de reconnaissance" in [m["designation"] for m in client.get("/api/moyens", headers=auth(demo("agent.m1.bejaia"))).json()]
    fiche = client.get(url, headers=auth(demo("resp.m1.bejaia"))).json()
    assert all(m["moyen_id"] for m in fiche["moyens"]) and fiche["moyens"][2]["moyen_id"] == drones[0]["id"]
