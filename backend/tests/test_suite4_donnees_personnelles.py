"""Suite 4, tâche 27 : données personnelles (loi n° 25-11 du 24 juillet 2025).

Inscription avec les deux cases (art. 7 et 8), notice « Confidentialité » réglée par l'administrateur (art. 32),
« Mes données » et export (art. 34), demandes de rectification ou d'effacement suivies dans les dix jours (art. 35),
durées de conservation et purge (art. 9 e), registre des violations (art. 38 et 43)."""

import json
import os
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.donnees_personnelles.models import DemandeDroits
from app.modules.donnees_personnelles.purge import purger
from app.modules.donnees_personnelles.service import DonneesService
from app.modules.journal.models import Journal, JournalPurge
from app.modules.notifications.models import Notification
from app.modules.signalements.models import Signalement
from tests.conftest import ACCORD, PNG, ancien_citoyen_sans_commune, auth, commune_inscription, create_signalement, login, plan_sans_evacuation, register

ADMIN = ("admin@test.dz", "Test-Admin-2026!")


def _inscrire(client, email, **cases):
    corps = {"nom_complet": "Nadia Test", "email": email, "mot_de_passe": "MotDePasse1", **cases}
    return client.post("/api/auth/register", json=corps)


def _commune(client, token, nom="El Kseur"):
    rows = client.get("/api/territoires", headers=auth(token), params={"type": "commune"}).json()
    return next(t["id"] for t in rows if t["nom"] == nom)


def _citoyen(client, email="nadia@test.dz", commune=True):
    admin = login(client, *ADMIN)
    if not commune:
        # Suite 11, tâche 83 : un citoyen sans commune est un compte créé avant que la commune soit obligatoire.
        return ancien_citoyen_sans_commune(client, email)
    return register(client, email, commune_id=_commune(client, admin))


def _user(db, email):
    db.expire_all()
    return db.scalar(select(User).where(User.email == email))


# ---------------------------------------------------------------------- inscription (art. 7 et 8)


def test_inscription_refusee_sans_les_deux_cases_et_date_de_l_accord_gardee(client, db):
    sans_notice = _inscrire(client, "a@test.dz", majeur_ou_accord=True)
    assert sans_notice.status_code == 422 and "J'ai lu la notice" in sans_notice.json()["detail"]
    assert sans_notice.json()["detail_ar"]
    sans_age = _inscrire(client, "b@test.dz", notice_lue=True)
    assert sans_age.status_code == 422 and "18 ans" in sans_age.json()["detail"]
    assert _inscrire(client, "c@test.dz").status_code == 422
    assert _user(db, "a@test.dz") is None and _user(db, "b@test.dz") is None

    avant = datetime.now(UTC)
    # Suite 11, tâche 83 : commune et téléphone obligatoires aussi.
    complet = {**ACCORD, "telephone": "0555 12 34 56", "commune_id": commune_inscription(client)}
    assert _inscrire(client, "d@test.dz", **complet).status_code == 201
    consentement = _user(db, "d@test.dz").consentement_le
    assert consentement is not None and consentement.replace(tzinfo=UTC) >= avant - timedelta(seconds=2)


def test_la_connexion_date_la_derniere_connexion(client, db):
    register(client, "e@test.dz")
    assert _user(db, "e@test.dz").derniere_connexion_le is None
    login(client, "e@test.dz", "MotDePasse1")
    assert _user(db, "e@test.dz").derniere_connexion_le is not None


# ---------------------------------------------------------------------- notice et réglages (art. 9 e et 32)


def test_notice_publique_reglee_par_l_administrateur_sans_recopier_le_contact_au_journal(client, db):
    notice = client.get("/api/confidentialite").json()
    assert notice["responsable_traitement"] is None and notice["contact_donnees"] is None
    assert (notice["duree_signalements_mois"], notice["duree_comptes_inactifs_mois"], notice["duree_journal_mois"],
            notice["duree_ip_journal_acces_jours"], notice["delai_reponse_jours"]) == (24, 36, 60, 30, 10)

    admin = login(client, *ADMIN)
    res = client.patch("/api/admin/parametres", headers=auth(admin), json={
        "responsable_traitement": "Wilaya d'essai", "contact_donnees": "contact@essai.dz",
        "duree_signalements_mois": 12, "duree_ip_journal_acces_jours": 7,
    })
    assert res.status_code == 200, res.text
    notice = client.get("/api/confidentialite").json()
    assert notice["responsable_traitement"] == "Wilaya d'essai" and notice["contact_donnees"] == "contact@essai.dz"
    assert notice["duree_signalements_mois"] == 12 and notice["duree_ip_journal_acces_jours"] == 7
    ligne = db.scalars(select(Journal).where(Journal.action == "PARAMETRES_MODIFIES")).all()[-1]
    assert "contact@essai.dz" not in json.dumps(ligne.details)
    assert ligne.details["changements"]["contact_donnees"] == "modifié"

    # Texte vidé : retour à « à renseigner par l'administrateur » ; durée hors bornes refusée.
    client.patch("/api/admin/parametres", headers=auth(admin), json={"contact_donnees": "  "})
    assert client.get("/api/confidentialite").json()["contact_donnees"] is None
    assert client.patch("/api/admin/parametres", headers=auth(admin),
                        json={"duree_journal_mois": 3}).status_code == 422
    citoyen = _citoyen(client)
    assert client.patch("/api/admin/parametres", headers=auth(citoyen),
                        json={"duree_journal_mois": 24}).status_code == 403
    motifs = client.get("/api/confidentialite/referentiel").json()
    assert {m["code"] for m in motifs["motifs"]["effacement"]} >= {"retrait_accord", "autre"}
    assert all(m["ar"] for m in motifs["natures_violation"])


# ---------------------------------------------------------------------- « Mes données » (art. 34)


def test_mes_donnees_montre_tout_et_s_exporte_en_json(client, db):
    token = _citoyen(client)
    assert create_signalement(client, token, adresse="Rue des essais").status_code == 201
    res = client.get("/api/moi/donnees", headers=auth(token))
    assert res.status_code == 200
    donnees = res.json()
    assert donnees["compte"]["email"] == "nadia@test.dz" and donnees["compte"]["consentement_le"]
    assert donnees["compte"]["commune"] == "El Kseur"
    assert donnees["signalements"][0]["adresse"] == "Rue des essais"
    assert {"notifications", "demandes", "actions", "accords_geolocalisation", "positions"} <= donnees.keys()

    export = client.get("/api/moi/donnees/export", headers=auth(token))
    assert export.status_code == 200
    assert export.headers["content-disposition"].startswith("attachment")
    assert json.loads(export.content)["compte"]["email"] == "nadia@test.dz"
    actions = {j.action for j in db.scalars(select(Journal).where(Journal.acteur_id == donnees["compte"]["id"]))}
    assert {"DONNEES_CONSULTEES", "DONNEES_EXPORTEES"} <= actions
    assert client.get("/api/moi/donnees").status_code == 401


# ---------------------------------------------------------------------- demandes (art. 35)


def test_demande_de_rectification_suivie_par_l_administrateur_dans_les_dix_jours(client, db):
    token = _citoyen(client)
    assert client.post("/api/moi/demandes", headers=auth(token),
                       json={"type": "rectification", "motif": "autre"}).status_code == 422
    assert client.post("/api/moi/demandes", headers=auth(token),
                       json={"type": "rectification", "motif": "retrait_accord"}).status_code == 422
    res = client.post("/api/moi/demandes", headers=auth(token),
                      json={"type": "rectification", "motif": "telephone_inexact", "precision": "Nouveau numéro."})
    assert res.status_code == 201, res.text
    demande = res.json()
    ecart = datetime.fromisoformat(demande["echeance"]) - datetime.fromisoformat(demande["cree_le"])
    assert ecart == timedelta(days=10) and demande["etat"] == "ouverte"
    assert client.post("/api/moi/demandes", headers=auth(token),
                       json={"type": "rectification", "motif": "nom_inexact"}).status_code == 409

    admin = login(client, *ADMIN)
    recues = client.get("/api/notifications", headers=auth(admin)).json()
    assert any(n["evenement"] == "DEMANDE_DROITS" for n in recues)
    liste = client.get("/api/admin/demandes-droits", headers=auth(admin), params={"etat": "ouverte"}).json()
    assert [d["id"] for d in liste] == [demande["id"]] and liste[0]["commune"] == "El Kseur"
    assert liste[0]["en_retard"] is False
    assert client.get("/api/admin/demandes-droits", headers=auth(token)).status_code == 403

    url = f"/api/admin/demandes-droits/{demande['id']}/decision"
    assert client.post(url, headers=auth(admin), json={"decision": "refusee"}).status_code == 422
    assert client.post("/api/admin/demandes-droits/999/decision", headers=auth(admin),
                       json={"decision": "faite"}).status_code == 404
    res = client.post(url, headers=auth(admin), json={"decision": "refusee", "motif_refus": "donnees_exactes"})
    assert res.status_code == 200 and res.json()["demande"]["etat"] == "refusee"
    assert client.post(url, headers=auth(admin), json={"decision": "faite"}).status_code == 409
    notes = client.get("/api/notifications", headers=auth(token)).json()
    assert any(n["evenement"] == "DEMANDE_DROITS_TRAITEE" and n["message_ar"] for n in notes)
    actions = [j.action for j in db.scalars(select(Journal).where(Journal.objet_type == "demande_droits"))]
    assert actions == ["DEMANDE_DROITS_CREEE", "DEMANDE_DROITS_TRAITEE"]


def test_effacement_fait_anonymise_le_compte_et_ses_signalements(client, db):
    token = _citoyen(client)
    res = create_signalement(client, token, adresse="Rue des essais",
                             files={"photo": ("photo.png", PNG, "image/png")})
    assert res.status_code == 201
    sid = res.json()["id"]
    photo = db.get(Signalement, sid).photo_fichier
    assert (get_settings().upload_dir / photo).is_file()
    demande = client.post("/api/moi/demandes", headers=auth(token),
                          json={"type": "effacement", "motif": "ne_plus_utiliser"}).json()
    admin = login(client, *ADMIN)
    res = client.post(f"/api/admin/demandes-droits/{demande['id']}/decision", headers=auth(admin),
                      json={"decision": "faite"})
    assert res.status_code == 200 and res.json()["signalements_gardes"] == 0

    db.expire_all()
    compte = db.get(User, res.json()["demande"]["demandeur_id"])
    assert compte.nom_complet == "Compte effacé" and compte.email.endswith("@compte-efface.invalid")
    assert compte.telephone is None and compte.territoire_id is None and not compte.actif and compte.anonymise_le
    s = db.get(Signalement, sid)
    assert s.description == "" and s.adresse is None and s.photo_fichier is None and s.anonymise_le is not None
    assert not (get_settings().upload_dir / photo).exists()
    assert client.post("/api/auth/login", json={"email": "nadia@test.dz", "mot_de_passe": "MotDePasse1"}
                       ).status_code == 401
    assert db.scalar(select(Journal).where(Journal.action == "COMPTE_ANONYMISE")).details["cause"] == "demande"


def test_effacement_garde_les_signalements_d_un_plan_non_leve(client, db, demo):
    token = _citoyen(client)
    sid = create_signalement(client, token).json()["id"]
    plan_sans_evacuation("apc.elkseur@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.")
    demande = client.post("/api/moi/demandes", headers=auth(token),
                          json={"type": "effacement", "motif": "retrait_accord"}).json()
    res = client.post(f"/api/admin/demandes-droits/{demande['id']}/decision", headers=auth(login(client, *ADMIN)),
                      json={"decision": "faite"})
    assert res.json()["signalements_gardes"] == 1
    db.expire_all()
    assert db.get(Signalement, sid).anonymise_le is None


def test_rappel_avant_l_echeance_puis_retard_une_seule_fois(client, db):
    token = _citoyen(client)
    client.post("/api/moi/demandes", headers=auth(token), json={"type": "effacement", "motif": "donnees_inutiles"})
    cree = db.scalar(select(DemandeDroits)).cree_le.replace(tzinfo=UTC)
    service = DonneesService(db)
    assert service.rappeler(cree + timedelta(days=5)) == []
    assert len(service.rappeler(cree + timedelta(days=8, hours=12))) == 1
    assert service.rappeler(cree + timedelta(days=9)) == []
    assert len(service.rappeler(cree + timedelta(days=10, hours=1))) == 1
    assert service.rappeler(cree + timedelta(days=12)) == []
    evenements = [n.evenement for n in db.scalars(select(Notification).order_by(Notification.id))]
    assert evenements.count("RAPPEL_DEMANDE_DROITS") == 1 and evenements.count("DEMANDE_DROITS_EN_RETARD") == 1
    assert db.scalar(select(DemandeDroits)).retard_signale_le is not None
    # Le drapeau « en retard » de la liste suit l'heure réelle : échéance passée, il s'allume.
    admin = login(client, *ADMIN)
    assert client.get("/api/admin/demandes-droits", headers=auth(admin)).json()[0]["en_retard"] is False
    db.scalar(select(DemandeDroits)).echeance = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    assert client.get("/api/admin/demandes-droits", headers=auth(admin)).json()[0]["en_retard"] is True


# ---------------------------------------------------------------------- durées de conservation (art. 9 e)


def _vieillir(db, sid, jours):
    s = db.get(Signalement, sid)
    s.cree_le = datetime.now(UTC) - timedelta(days=jours)
    db.commit()


def test_purge_anonymise_les_signalements_clos_anciens_hors_plan_non_leve(client, db):
    token = _citoyen(client)
    ancien = create_signalement(client, token, files={"photo": ("photo.png", PNG, "image/png")}).json()["id"]
    # Loin l'un de l'autre : trois catastrophes, pas une seule carte (regroupement du 25/12).
    recent = create_signalement(client, token, latitude="36.72", longitude="4.85").json()["id"]
    ouvert = create_signalement(client, token, latitude="36.76", longitude="4.85").json()["id"]
    for sid in (ancien, recent):
        db.get(Signalement, sid).statut = "clos"
    db.commit()
    _vieillir(db, ancien, 800)
    _vieillir(db, ouvert, 800)
    photo = db.get(Signalement, ancien).photo_fichier
    lat = db.get(Signalement, ancien).latitude

    assert purger(db)["signalements"] == 1
    db.expire_all()
    s = db.get(Signalement, ancien)
    assert s.anonymise_le and s.description == "" and s.photo_fichier is None and s.latitude == round(lat, 2)
    assert not (get_settings().upload_dir / photo).exists()
    assert db.get(Signalement, recent).anonymise_le is None and db.get(Signalement, ouvert).anonymise_le is None
    assert purger(db)["signalements"] == 0


def test_purge_anonymise_un_signalement_maitrise_apres_la_fin_de_l_intervention(client, db, demo):
    """CV-03 (22/12) : un vrai signalement finit « maîtrisé », jamais « clos ». Circuit réel (envoi, confirmation,
    intervention, clôture par le PCO) ; la durée part de la clôture, et rien n'est effacé pendant l'intervention."""
    from app.modules.coordination_securite.models import CoordinationSecurite

    pc = auth(demo("resp.m1.elkseur"))
    token = demo("citoyen.elkseur")
    res = create_signalement(client, token, categorie="incendie_foret", adresse="Rue des essais", latitude="36.68331",
                             longitude="4.85127", files={"photo": ("photo.png", PNG, "image/png")})
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc,
                       json={"gravite": 3, "motif": "Confirmé au téléphone par un voisin."}).status_code == 200
    agent = client.get("/api/auth/me", headers=auth(demo("agent.m1.elkseur"))).json()["id"]
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": sid, "agents": [agent]})
    assert res.status_code == 201, res.text
    iid = res.json()["id"]
    assert client.put(f"/api/interventions/coordination/{sid}/perimetre", headers=pc,
                      json={"rayon_m": 500}).status_code == 200
    _vieillir(db, sid, 800)

    # Intervention en cours : gardé, même créé il y a plus de 24 mois.
    assert purger(db)["signalements"] == 0
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=pc).status_code == 200
    db.expire_all()
    s = db.get(Signalement, sid)
    assert s.statut == "maitrise"
    photo = get_settings().upload_dir / s.photo_fichier
    assert photo.is_file()
    # La durée part de la fin de l'intervention, pas de la création.
    maintenant = datetime.now(UTC)
    assert purger(db, maintenant)["signalements"] == 0
    assert purger(db, maintenant + timedelta(days=23 * 30))["signalements"] == 0

    # Un plan non levé protège encore le signalement de sa commune ; après la levée, il est anonymisé.
    plan = plan_sans_evacuation("apc.elkseur@cadm.dz", "C2", "Crue de la Soummam.")
    plus_tard = maintenant + timedelta(days=25 * 30)
    assert purger(db, plus_tard)["signalements"] == 0
    from app.modules.plans.models import Plan

    db.get(Plan, plan).etat = "leve"
    db.commit()

    def kpi() -> dict:
        res = client.get("/api/kpi/tableau-de-bord", headers=auth(demo("apc.elkseur")), params={
            "debut": (maintenant - timedelta(days=900)).date().isoformat(),
            "fin": (maintenant + timedelta(days=1)).date().isoformat()})
        assert res.status_code == 200, res.text
        return res.json()["resume"]

    avant = kpi()
    assert avant["signalements_total"] == 1
    assert purger(db, plus_tard)["signalements"] == 1

    db.expire_all()
    s = db.get(Signalement, sid)
    assert s.anonymise_le and s.description == "" and s.adresse is None and s.motif_decision is None
    assert s.photo_fichier is None and not photo.exists()
    assert (s.latitude, s.longitude) == (36.68, 4.85)
    c = db.scalar(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == sid))
    assert (c.perimetre_lat, c.perimetre_lng, c.perimetre_rayon_m) == (36.68, 4.85, 500)
    # Ce qui sert aux statistiques, à l'historique et aux rapports reste, et les écrans se lisent toujours.
    assert (s.statut, s.gravite, s.categorie, s.commune) == ("maitrise", 3, "incendie_foret", "El Kseur")
    lu = client.get(f"/api/interventions/{iid}", headers=pc)
    assert lu.status_code == 200 and lu.json()["signalement"]["description"] == ""
    assert client.get(f"/api/interventions/coordination/{sid}", headers=pc).status_code == 200
    assert client.get(f"/api/signalements/{sid}", headers=auth(token)).status_code == 200
    assert client.get(f"/api/signalements/{sid}/photo", headers=pc).status_code == 404
    assert kpi() == avant
    assert purger(db, plus_tard)["signalements"] == 0


def test_effacement_pendant_une_intervention_garde_le_lieu_puis_anonymise_a_la_fin(client, db, demo):
    """Compte effacé pendant une intervention : la Protection civile garde le lieu ; dès la clôture, la purge suivante
    anonymise le signalement sans attendre les 24 mois."""
    token = _citoyen(client)
    sid = create_signalement(client, token, categorie="incendie_foret", adresse="Rue des essais").json()["id"]
    pc = auth(demo("resp.m1.elkseur"))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 2}).status_code == 200
    agent = client.get("/api/auth/me", headers=auth(demo("agent.m1.elkseur"))).json()["id"]
    iid = client.post("/api/interventions", headers=pc, json={"signalement_id": sid, "agents": [agent]}).json()["id"]
    demande = client.post("/api/moi/demandes", headers=auth(token),
                          json={"type": "effacement", "motif": "retrait_accord"}).json()
    res = client.post(f"/api/admin/demandes-droits/{demande['id']}/decision", headers=auth(login(client, *ADMIN)),
                      json={"decision": "faite"})
    assert res.status_code == 200 and res.json()["signalements_gardes"] == 1
    assert purger(db)["signalements"] == 0
    db.expire_all()
    assert db.get(Signalement, sid).adresse == "Rue des essais"
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=pc).status_code == 200
    assert purger(db)["signalements"] == 1
    db.expire_all()
    s = db.get(Signalement, sid)
    assert s.anonymise_le and s.adresse is None and s.description == ""


def test_la_notice_annonce_les_signalements_maitrises_et_le_depart_de_la_duree():
    textes = _src("application/i18n/suite4.ts")
    assert "Signalements terminés (maîtrisés, clos ou rejetés) : {s} mois après la fin de l'intervention" in textes
    assert "{s} شهرًا بعد نهاية التدخل" in textes


def test_purge_garde_les_signalements_couverts_par_un_plan_non_leve(client, db, demo):
    token = _citoyen(client)
    sid = create_signalement(client, token).json()["id"]
    db.get(Signalement, sid).statut = "rejete"
    db.commit()
    _vieillir(db, sid, 800)
    plan_sans_evacuation("wali@cadm.dz", "C4", "Feux de forêt sur plusieurs communes.")
    assert purger(db)["signalements"] == 0


def test_purge_anonymise_les_comptes_de_citoyens_sans_connexion(client, db, demo):
    _citoyen(client, "ancien@test.dz")
    _citoyen(client, "jamais@test.dz")
    ancien = _user(db, "ancien@test.dz")
    ancien.derniere_connexion_le = datetime.now(UTC) - timedelta(days=40 * 30)
    db.commit()
    pro = _user(db, "resp.m1.a@cadm.dz")
    pro.derniere_connexion_le = datetime.now(UTC) - timedelta(days=40 * 30)
    db.commit()

    assert purger(db)["comptes"] == 1
    assert _user(db, "ancien@test.dz") is None
    jamais = _user(db, "jamais@test.dz")
    # Sans date de connexion (compte d'avant la tâche 27) : la durée part d'aujourd'hui.
    assert jamais.anonymise_le is None and jamais.derniere_connexion_le is not None
    assert _user(db, "resp.m1.a@cadm.dz").anonymise_le is None
    ligne = db.scalar(select(Journal).where(Journal.action == "COMPTE_ANONYMISE"))
    assert ligne.details["cause"] == "inactivite" and ligne.acteur_id is None


def _ligne(db, jours, **kw):
    j = Journal(action=kw.pop("action", "ESSAI"), objet_type=kw.pop("objet_type", "essai"),
                objet_id=kw.pop("objet_id", None), details=kw, date=datetime.now(UTC) - timedelta(days=jours))
    db.add(j)
    db.commit()
    return j.id


def test_purge_du_journal_garde_ce_qui_sert_a_un_plan_non_leve_et_reste_en_ajout_seul(client, db, demo):
    vieille = _ligne(db, 2000)
    recente = _ligne(db, 10)
    plan = plan_sans_evacuation("apc.elkseur@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.")
    du_plan = _ligne(db, 2000, objet_type="plan", objet_id=plan)
    nomme_le_plan = _ligne(db, 2000, plan=plan)

    assert purger(db)["journal"] == 1
    db.expire_all()
    restantes = set(db.scalars(select(Journal.id)))
    assert vieille not in restantes and {recente, du_plan, nomme_le_plan} <= restantes
    trace = db.scalar(select(JournalPurge))
    assert trace.supprimees == 1 and trace.en_cours is False
    assert db.scalar(select(Journal).where(Journal.action == "JOURNAL_PURGE")).details["supprimees"] == 1

    # Hors purge, la base refuse toujours la suppression.
    with pytest.raises(Exception, match="ajout seul"):
        db.execute(delete(Journal).where(Journal.id == recente))
        db.commit()
    db.rollback()
    assert db.get(Journal, recente) is not None


def test_purge_des_fichiers_du_journal_d_acces(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "journal_acces_dossier", tmp_path)
    vieux = tmp_path / "cadm-acces.log.2020-01-01"
    vieux.write_text("10.0.0.1:5000 - \"GET /api/health HTTP/1.1\" 200\n")
    ancien = time.time() - 40 * 86400
    os.utime(vieux, (ancien, ancien))
    hier = tmp_path / "cadm-acces.log.2026-12-13"
    hier.write_text("ligne\n")
    courant = tmp_path / "cadm-acces.log"
    courant.write_text("ligne\n")
    os.utime(courant, (ancien, ancien))  # le fichier du jour n'est jamais supprimé
    assert purger(db)["journal_acces"] == 1
    assert not vieux.exists() and hier.exists() and courant.exists()


def test_le_journal_d_acces_s_ecrit_dans_le_dossier_choisi(tmp_path, monkeypatch):
    import logging

    from app.core.securite_http import installer_fichier_journal_acces

    monkeypatch.setattr(get_settings(), "journal_acces_dossier", tmp_path / "acces")
    journal = logging.getLogger("essai.acces.t27")
    journal.setLevel(logging.INFO)
    installer_fichier_journal_acces(journal)
    installer_fichier_journal_acces(journal)
    assert len(journal.handlers) == 1
    journal.info('%s - "%s %s HTTP/%s" %d', "10.0.0.9:1234", "GET", "/api/health", "1.1", 200)
    journal.handlers[0].flush()
    assert "10.0.0.9" in Path(tmp_path / "acces" / "cadm-acces.log").read_text()
    journal.removeHandler(journal.handlers[0])


# ---------------------------------------------------------------------- violations (art. 38 et 43)


def test_registre_des_violations_tenu_par_l_administrateur_de_la_wilaya(client, db):
    admin = login(client, *ADMIN)
    base = {"date_violation": date.today().isoformat(), "nature": "acces_non_autorise", "personnes_touchees": 3,
            "mesures": ["mots_de_passe_reinitialises"]}
    futur = {**base, "date_violation": (date.today() + timedelta(days=1)).isoformat()}
    assert client.post("/api/admin/violations", headers=auth(admin), json=futur).status_code == 422
    assert client.post("/api/admin/violations", headers=auth(admin), json={**base, "mesures": []}).status_code == 422
    assert client.post("/api/admin/violations", headers=auth(admin),
                       json={**base, "nature": "autre"}).status_code == 422
    assert client.post("/api/admin/violations", headers=auth(admin),
                       json={**base, "autorite_prevenue": True}).status_code == 422
    res = client.post("/api/admin/violations", headers=auth(admin), json=base)
    assert res.status_code == 201, res.text
    vid = res.json()["id"]
    modif = {**base, "autorite_prevenue": True, "autorite_prevenue_le": date.today().isoformat(),
             "mesures": ["comptes_bloques", "autre"], "mesures_precision": "Accès coupé."}
    res = client.put(f"/api/admin/violations/{vid}", headers=auth(admin), json=modif)
    assert res.status_code == 200 and res.json()["autorite_prevenue"] is True
    assert [v["id"] for v in client.get("/api/admin/violations", headers=auth(admin)).json()] == [vid]
    assert client.put("/api/admin/violations/999", headers=auth(admin), json=base).status_code == 404
    citoyen = _citoyen(client)
    assert client.get("/api/admin/violations", headers=auth(citoyen)).status_code == 403
    actions = [j.action for j in db.scalars(select(Journal).where(Journal.objet_type == "violation_donnees"))]
    assert actions == ["VIOLATION_DONNEES_INSCRITE", "VIOLATION_DONNEES_MODIFIEE"]


# ---------------------------------------------------------------------- tâches périodiques


def test_chaque_tache_de_la_boucle_est_aussi_dans_le_planificateur_celery():
    """Correction : la suppression des traces du suivi (tâche 13) manquait au planificateur Celery (Docker)."""
    import ast
    import inspect

    from app import tasks

    # Suite 4, tâche 30 : le corps de la boucle est dans `_un_tour_de_taches` (un tour sous le verrou).
    source = inspect.getsource(tasks._un_tour_de_taches)
    appelees = {n.args[0].id for n in ast.walk(ast.parse(source))
                if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "to_thread"}
    worker = (Path(tasks.__file__).parent / "worker.py").read_text(encoding="utf-8")
    assert {"rappeler_demandes_droits", "purger_donnees", "supprimer_traces_suivi"} <= appelees
    for nom in appelees:
        assert f"cadm.{nom}" in worker, nom


# ---------------------------------------------------------------------- écrans


FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _src(chemin: str) -> str:
    return (FRONT / chemin).read_text(encoding="utf-8")


def test_la_notice_ne_dit_plus_que_rien_n_est_transmis_et_vient_des_reglages():
    landing = _src("presentation/landing/landingCopy.js")
    assert "ne sont transmises à aucun serveur" not in landing
    assert "لا تُرسل إلى أي خادم" not in landing
    notice = _src("presentation/components/NoticeConfidentialite.tsx")
    assert "confidentialiteApi.notice()" in notice and "s4.notice.aRenseigner" in notice
    for cle in ("finalites", "collecte", "base", "destinataires", "durees", "droits"):
        assert f"s4.notice.{cle}" in notice
    assert "<NoticeConfidentialite />" in _src("presentation/landing/sections/PrivacyModal.jsx")
    textes = _src("application/i18n/suite4.ts")
    assert "loi 25-11" in textes and "art. 18, alinéa a" in textes and "Aucun champ ne porte sur la santé" in textes
    assert "/api/confidentialite\"" in _src("data/donneesApi.ts")


def test_l_inscription_montre_la_notice_et_les_deux_cases_obligatoires():
    page = _src("presentation/pages/auth/RegisterPage.tsx")
    assert "<NoticeConfidentialite />" in page
    assert page.count('type="checkbox" required') == 2
    assert "notice_lue: noticeLue" in page and "majeur_ou_accord: majeur" in page
    assert 'href="#cg"' not in page  # l'ancienne case renvoyait vers des conditions inexistantes


def test_mes_donnees_et_la_page_de_l_administrateur_sont_routees():
    app = _src("App.tsx")
    assert "<RequireAuth><MesDonneesPage /></RequireAuth>" in app
    assert '<Route path="mes-donnees" element={<MesDonneesPage />} />' in app
    assert '"donnees-personnelles": <DonneesPersonnellesPage />' in app
    menu = _src("presentation/pro/menu.ts")
    assert 'path: "donnees-personnelles"' in menu and 'perms: ["donnees:gerer"]' in menu
    page = _src("presentation/pages/citizen/MesDonneesPage.tsx")
    assert "mesDonneesApi.exporter()" in page and "<TexteDictable" in page
    admin = _src("presentation/pro/pages/DonneesPersonnellesPage.tsx")
    assert "en_retard" in admin and "<TexteDictable" in admin and "autorite_prevenue_le" in admin
    reglages = _src("presentation/pro/pages/AdminPages.tsx")
    for cle in ("responsable_traitement", "contact_donnees", "duree_signalements_mois", "duree_comptes_inactifs_mois",
                "duree_journal_mois", "duree_ip_journal_acces_jours"):
        assert f'"{cle}"' in reglages


def test_chaque_texte_de_la_tache_27_existe_en_francais_et_en_arabe():
    import re

    source = _src("application/i18n/suite4.ts")
    fr, ar = source.split("export const SUITE4_AR")
    cles_fr = set(re.findall(r'^\s*"([^"]+)":', fr, re.M))
    cles_ar = set(re.findall(r'^\s*"([^"]+)":', ar, re.M))
    assert cles_fr and cles_fr == cles_ar
    utilisees = set()
    for fichier in ("presentation/components/NoticeConfidentialite.tsx", "presentation/pages/citizen/MesDonneesPage.tsx",
                    "presentation/pro/pages/DonneesPersonnellesPage.tsx", "presentation/pages/auth/RegisterPage.tsx",
                    "presentation/pro/pages/AdminPages.tsx"):
        utilisees |= set(re.findall(r'"(s4\.[a-zA-Z.]+)"', _src(fichier)))
    assert utilisees <= cles_fr, utilisees - cles_fr
    menu_ar = _src("application/i18n/suite2Menu.ts")
    for libelle in ("Mes données", "Données personnelles"):
        assert f'"{libelle}":' in menu_ar


def test_la_ci_suit_les_branches_de_la_suite_4():
    """Les branches suite4-* déclenchent la CI (sans cela, la branche de cette tâche n'aurait aucun passage)."""
    from pathlib import Path

    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    declencheurs = ci.split("pull_request:")[0]
    assert '- "suite4-*"' in declencheurs
