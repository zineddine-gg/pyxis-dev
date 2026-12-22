"""L4 (EQ02-453, tâche C) : registre des réquisitions (décret 19-59, art. 42 ; loi 24-04, art. 70), contrôle des moyens
(décret 19-59, art. 46 al. 3) et réserves de la wilaya (loi 24-04, art. 77 à 79). Le détail (listes, délais, droits de
lecture) est un choix de l'application.

Plan de feux de forêt (C4) à El Kseur : modules mobilisés en urgence 1, 2, 3, 4, 7, 8, 10, 12, 13 (pas le 5).
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.core import database
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.moyens.controle import ControleMoyensService, ajouter_mois, aujourd_hui_algerie
from app.modules.moyens.models import Moyen
from app.modules.rapports.models import RapportLevee
from app.modules.rapports.pdf import rapport_pdf
from app.modules.redaction.service import RedactionService
from app.modules.auth.repository import UserRepository
from tests.conftest import EVAC_DECL, auth
from tests.lire_pdf import texte_continu
from tests.levee import remettre_comptes_rendus

ALGERIE = 1  # heure d'Algérie = UTC+1


def _local(delta: timedelta = timedelta()) -> str:
    """Heure d'Algérie sans fuseau, comme l'écran l'envoie."""
    return (datetime.now(UTC) + timedelta(hours=ALGERIE) + delta).replace(tzinfo=None).isoformat(timespec="minutes")


def _plan(client, demo, apc="apc.elkseur", exercice=False):
    res = client.post("/api/plans", headers=auth(demo(apc)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _requisition(**changes):
    corps = {
        "nature": "moyen", "categorie": "engin", "designation": "Pelle mécanique sur chenilles", "quantite": 1,
        "proprietaire": "Entreprise de travaux Soummam", "motif_code": "travaux", "motif_precision": "",
        "reference_arrete": "Arrêté n° 12/2026", "debut": _local(),
        "fin_prevue": _local(timedelta(days=2)),
    }
    corps.update(changes)
    return corps


def _enregistrer(client, token, pid, **changes):
    return client.post(f"/api/plans/{pid}/requisitions", headers=auth(token), json=_requisition(**changes))


def _journal(pid, action):
    with database.new_session() as s:
        return list(s.scalars(select(Journal).where(
            Journal.objet_type == "plan", Journal.objet_id == pid, Journal.action == action).order_by(Journal.id)))


def _main_courante(client, token, pid):
    res = client.get(f"/api/plans/{pid}/main-courante", headers=auth(token), params={"categorie": "requisition"})
    assert res.status_code == 200, res.text
    return [e["libelle"] for e in res.json()["entrees"]]


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


# ---------------------------------------------------------------------- réquisitions


def test_l_autorite_tient_le_registre_et_tout_est_trace(client, demo):
    pid = _plan(client, demo)
    apc = demo("apc.elkseur")
    res = _enregistrer(client, apc, pid)
    assert res.status_code == 201, res.text
    r = res.json()
    assert (r["nature"], r["categorie_libelle"], r["quantite"]) == ("moyen", "Engin de travaux", 1)
    assert r["motif_libelle"] == "Travaux urgents (déblaiement, réparation)" and r["restituee"] is False
    assert r["reference_arrete"] == "Arrêté n° 12/2026" and r["au_nom_de"] is None and r["depassee"] is False
    # Une personne réquisitionnée, motif « autre » précisé.
    res = _enregistrer(client, apc, pid, nature="personne", categorie="sante", designation="Médecin généraliste",
                       proprietaire="Dr Benali (cabinet privé)", motif_code="autre",
                       motif_precision="Renfort de la permanence de soins")
    assert res.status_code == 201, res.text
    registre = client.get(f"/api/plans/{pid}/requisitions", headers=auth(apc)).json()
    assert registre["peut_gerer"] is True and registre["actif"] is True and len(registre["requisitions"]) == 2
    assert set(registre["listes"]["motifs"]) >= {"secours", "travaux", "autre"}
    # Journal sur le plan (fonction de l'auteur recopiée) ; main courante sans désignation ni propriétaire.
    ligne = _journal(pid, "REQUISITION_ENREGISTREE")[0]
    assert ligne.details["fonction"].startswith("Président de l'APC") and ligne.details["categorie"] == "engin"
    lignes = _main_courante(client, apc, pid)
    assert lignes[0].startswith("Réquisition enregistrée : 1 × engin de travaux, motif « Travaux urgents")
    assert lignes[1].startswith("Réquisition enregistrée : 1 × personnel de santé, motif « Autre »")
    assert not any("Soummam" in x or "Benali" in x or "Arrêté" in x for x in lignes)


def test_saisies_controlees(client, demo):
    pid = _plan(client, demo)
    apc = demo("apc.elkseur")
    # Catégorie d'une autre nature, motif inconnu, « autre » sans précision, champs vides : refusés.
    assert _enregistrer(client, apc, pid, nature="personne", categorie="engin").status_code == 422
    assert _enregistrer(client, apc, pid, motif_code="inconnu").status_code == 422
    assert _enregistrer(client, apc, pid, motif_code="autre").status_code == 400
    assert _enregistrer(client, apc, pid, reference_arrete="").status_code == 422
    assert _enregistrer(client, apc, pid, quantite=0).status_code == 422
    # Dates : fin avant le début, début avant le déclenchement, trop loin, durée de plus d'un an.
    assert _enregistrer(client, apc, pid, fin_prevue=_local(-timedelta(hours=1))).status_code == 422
    assert _enregistrer(client, apc, pid, debut=_local(-timedelta(days=1))).status_code == 422
    assert _enregistrer(client, apc, pid, debut=_local(timedelta(days=10)), fin_prevue=_local(timedelta(days=12))).status_code == 422
    assert _enregistrer(client, apc, pid, fin_prevue=_local(timedelta(days=400))).status_code == 422
    assert client.get(f"/api/plans/{pid}/requisitions", headers=auth(apc)).json()["requisitions"] == []


def test_droits_de_lecture_et_d_ecriture(client, demo):
    pid = _plan(client, demo)
    assert _enregistrer(client, demo("apc.elkseur"), pid).status_code == 201
    # Lecture : autorité du plan et du niveau supérieur, PCF des modules mobilisés.
    for qui in ("apc.elkseur", "wali", "pcf.elkseur", "pcf.m2.elkseur"):
        res = client.get(f"/api/plans/{pid}/requisitions", headers=auth(demo(qui)))
        assert res.status_code == 200 and len(res.json()["requisitions"]) == 1, (qui, res.text)
        assert res.json()["peut_gerer"] is (qui == "apc.elkseur"), qui
    # PCO, agent, PCF d'un module non mobilisé, SG sans délégation, citoyen : refusés ; hors du territoire : 404.
    for qui in ("resp.m1.elkseur", "agent.m1.elkseur", "pcf.m5.elkseur", "sg.elkseur", "citoyen.elkseur"):
        assert client.get(f"/api/plans/{pid}/requisitions", headers=auth(demo(qui))).status_code == 403, qui
    assert client.get(f"/api/plans/{pid}/requisitions", headers=auth(demo("apc.bejaia"))).status_code == 404
    # Écriture : seule l'autorité qui conduit le plan (le wali lit, n'enregistre pas ; le PCF non plus).
    for qui in ("wali", "pcf.elkseur", "pcf.m2.elkseur"):
        assert _enregistrer(client, demo(qui), pid).status_code == 403, qui
    # Le PCO ne voit pas les réquisitions dans la main courante ; le PCF, oui.
    assert _main_courante(client, demo("resp.m1.elkseur"), pid) == []
    assert len(_main_courante(client, demo("pcf.m2.elkseur"), pid)) == 1


def test_le_representant_enregistre_au_nom_de_l_autorite(client, demo):
    pid = _plan(client, demo)
    sg = demo("sg.elkseur")
    with database.new_session() as s:
        sg_id = s.scalar(select(User.id).where(User.email == "sg.elkseur@cadm.dz"))
    fin = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    res = client.post("/api/delegations", headers=auth(demo("apc.elkseur")),
                      json={"delegue_id": sg_id, "fin": fin, "motif": "deplacement"})
    assert res.status_code == 201, res.text
    res = _enregistrer(client, sg, pid)
    assert res.status_code == 201, res.text
    assert res.json()["au_nom_de"] is not None
    assert _journal(pid, "REQUISITION_ENREGISTREE")[0].details.get("representant") is True
    assert any("réquisition enregistrée" in n["message"]
               for n in _notifs(client, demo("apc.elkseur"), "ACTE_REPRESENTANT"))


def test_restitution_rapport_de_levee_et_apres_la_levee(client, demo, db):
    pid = _plan(client, demo, exercice=True)
    apc = demo("apc.elkseur")
    rid1 = _enregistrer(client, apc, pid).json()["id"]
    rid2 = _enregistrer(client, apc, pid, categorie="vehicule", designation="Camion-citerne privé",
                        proprietaire="Transports Amrani", motif_code="ravitaillement", quantite=2).json()["id"]
    url = f"/api/requisitions/{rid1}/restituer"
    # Seule l'autorité restitue ; « endommagé » exige une précision ; un état de personne pour un moyen est refusé.
    assert client.post(url, headers=auth(demo("pcf.m2.elkseur")), json={"etat_retour": "bon_etat"}).status_code == 403
    assert client.post(url, headers=auth(apc), json={"etat_retour": "endommage"}).status_code == 422
    assert client.post(url, headers=auth(apc), json={"etat_retour": "liberee"}).status_code == 422
    assert client.post(url, headers=auth(apc), json={"etat_retour": "bon_etat",
                                                     "restitue_le": _local(timedelta(days=1))}).status_code == 422
    res = client.post(url, headers=auth(apc), json={"etat_retour": "endommage", "precision": "Chenille droite cassée"})
    assert res.status_code == 200, res.text
    assert res.json()["restituee"] and res.json()["etat_retour_libelle"] == "Rendu endommagé"
    assert client.post(url, headers=auth(apc), json={"etat_retour": "bon_etat"}).status_code == 409
    assert _journal(pid, "REQUISITION_RESTITUEE")[0].details["exercice"] is True
    assert _main_courante(client, apc, pid)[-1] == "Réquisition restituée : 1 × engin de travaux (rendu endommagé)."
    # Levée : le rapport reprend le registre ; plus de nouvelle réquisition sur un plan levé.
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    res = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint, exercice terminé."})
    assert res.status_code == 200, res.text
    assert _enregistrer(client, apc, pid).status_code == 409
    rapport_id = db.scalar(select(RapportLevee.id).where(RapportLevee.plan_id == pid))
    contenu = client.get(f"/api/rapports/{rapport_id}", headers=auth(apc)).json()["contenu"]
    lignes = {r["id"]: r for r in contenu["requisitions"]}
    assert lignes[rid1]["etat_retour"] == "Rendu endommagé" and lignes[rid1]["proprietaire"] == "Entreprise de travaux Soummam"
    assert lignes[rid2]["restitue_le"] is None and lignes[rid2]["quantite"] == 2
    # Restitution après la levée : le rapport suit.
    res = client.post(f"/api/requisitions/{rid2}/restituer", headers=auth(apc), json={"etat_retour": "usure"})
    assert res.status_code == 200, res.text
    contenu = client.get(f"/api/rapports/{rapport_id}", headers=auth(apc)).json()["contenu"]
    assert {r["id"]: r for r in contenu["requisitions"]}[rid2]["etat_retour"] == "Rendu avec une usure normale"
    # PDF : section des réquisitions.
    assert client.get(f"/api/rapports/{rapport_id}/pdf", headers=auth(apc)).status_code == 200
    texte = texte_continu(rapport_pdf(contenu, compression=False))
    assert "quisitions (2)" in texte and "Transports Amrani" in texte


# ---------------------------------------------------------------------- contrôle des moyens


def _tout_controle(jour):
    with database.new_session() as s:
        s.execute(update(Moyen).values(controle_le=jour, controle_rappel_le=None))
        s.commit()


def _moyen(designation, commune_id=None):
    with database.new_session() as s:
        stmt = select(Moyen).where(Moyen.designation == designation)
        if commune_id is not None:
            stmt = stmt.where(Moyen.territoire_id == commune_id)
        return s.scalars(stmt).first()


def test_controle_saisi_par_le_pco_ou_le_directeur(client, demo):
    pco = demo("resp.m1.elkseur")
    moyens = client.get("/api/moyens", headers=auth(pco)).json()
    # Jamais contrôlé : à contrôler.
    assert all(m["a_controler"] and m["controle_le"] is None for m in moyens)
    mid = moyens[0]["id"]
    url = f"/api/moyens/{mid}/controle"
    demain = (aujourd_hui_algerie() + timedelta(days=1)).isoformat()
    assert client.post(url, headers=auth(pco), json={"controle_le": demain}).status_code == 422
    assert client.post(url, headers=auth(pco), json={"controle_le": "2001-01-01"}).status_code == 422
    assert client.post(url, headers=auth(demo("agent.m1.elkseur")), json={}).status_code == 403
    assert client.post(url, headers=auth(demo("resp.m1.bejaia")), json={}).status_code == 404
    assert client.post(url, headers=auth(demo("resp.m2.elkseur")), json={}).status_code == 404
    res = client.post(url, headers=auth(pco), json={})
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["controle_le"] == aujourd_hui_algerie().isoformat() and corps["a_controler"] is False
    assert corps["controle_echeance"] == ajouter_mois(aujourd_hui_algerie(), 6).isoformat()
    # Le directeur contrôle aussi et constate une panne.
    res = client.post(url, headers=auth(demo("pcf.elkseur")), json={"etat": "indisponible"})
    assert res.status_code == 200 and res.json()["etat"] == "indisponible"
    with database.new_session() as s:
        actions = list(s.scalars(select(Journal.action).where(Journal.action == "MOYEN_CONTROLE")))
    assert len(actions) == 2


def test_rappel_au_directeur_apres_le_delai_reglable(client, demo, admin_token):
    aujourd_hui = aujourd_hui_algerie()
    _tout_controle(aujourd_hui)
    with database.new_session() as s:
        el_kseur = s.scalar(select(User.territoire_id).where(User.email == "resp.m1.elkseur@cadm.dz"))
    motopompe = _moyen("Motopompe", el_kseur)
    with database.new_session() as s:
        s.execute(update(Moyen).where(Moyen.id == motopompe.id).values(controle_le=ajouter_mois(aujourd_hui, -4)))
        s.commit()
    with database.new_session() as s:
        # Délai par défaut (6 mois) : rien à rappeler.
        assert ControleMoyensService(s).rappeler() == []
    # L'administrateur règle le délai à 3 mois (1 à 36).
    assert client.patch("/api/admin/parametres", headers=auth(admin_token), json={"controle_moyens_mois": 0}).status_code == 422
    res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"controle_moyens_mois": 3})
    assert res.status_code == 200 and res.json()["controle_moyens_mois"] == 3
    with database.new_session() as s:
        assert len(ControleMoyensService(s).rappeler()) == 1
        # Une seule fois par période.
        assert ControleMoyensService(s).rappeler() == []
    rappels = _notifs(client, demo("pcf.elkseur"), "RAPPEL_CONTROLE_MOYENS")
    assert len(rappels) == 1 and "Motopompe" in rappels[0]["message"] and "3 mois" in rappels[0]["message"]
    assert _notifs(client, demo("resp.m1.elkseur"), "RAPPEL_CONTROLE_MOYENS") == []
    # Le badge « à contrôler » suit le délai réglé.
    m = next(x for x in client.get("/api/moyens", headers=auth(demo("resp.m1.elkseur"))).json() if x["id"] == motopompe.id)
    assert m["a_controler"] is True
    # Période suivante (3 mois plus tard) : nouveau rappel.
    with database.new_session() as s:
        plus_tard = datetime.now(UTC) + timedelta(days=95)
        assert len(ControleMoyensService(s).rappeler(plus_tard)) >= 1
    # Contrôle fait : le moyen n'est plus rappelé.
    assert client.post(f"/api/moyens/{motopompe.id}/controle", headers=auth(demo("resp.m1.elkseur")), json={}).status_code == 200
    with database.new_session() as s:
        assert ControleMoyensService(s).rappeler() == []
        assert s.scalar(select(Journal.id).where(Journal.action == "MOYENS_RAPPEL_CONTROLE")) is not None


def test_fiche_09_liste_les_moyens_indisponibles_ou_non_controles(client, demo, db):
    sg = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    plan = RedactionService(db).ouvrir(sg)
    db.commit()
    url = f"/api/plans-orsec/{plan.id}/document"
    corps = client.get(url, headers=auth(demo("sg.bejaia"))).json()
    assert corps["controle_moyens_mois"] == 6
    signales = [m for m in corps["moyens_a_signaler"] if m["module_numero"] == 1]
    raisons = {m["designation"]: m["raison"] for m in signales}
    assert raisons["Ambulance de secours (VSAV) n° 2"] == "indisponible"
    assert raisons["Motopompe"] == "jamais_controle"
    # Contrôlé aujourd'hui : il sort de la liste ; contrôlé il y a 7 mois : « contrôle dépassé ».
    pco = demo("resp.m1.bejaia")
    moyens = {m["designation"]: m["id"] for m in client.get("/api/moyens", headers=auth(pco)).json()}
    assert client.post(f"/api/moyens/{moyens['Motopompe']}/controle", headers=auth(pco), json={}).status_code == 200
    ancien = ajouter_mois(aujourd_hui_algerie(), -7).isoformat()
    assert client.post(f"/api/moyens/{moyens['Embarcation de sauvetage']}/controle", headers=auth(pco),
                       json={"controle_le": ancien}).status_code == 200
    raisons = {m["designation"]: m["raison"] for m in client.get(url, headers=auth(demo("sg.bejaia"))).json()["moyens_a_signaler"]
               if m["module_numero"] == 1}
    assert "Motopompe" not in raisons and raisons["Embarcation de sauvetage"] == "controle_depasse"


# ---------------------------------------------------------------------- réserves de la wilaya


def test_reserve_libre_saisie_par_la_wilaya(client, demo):
    wilaya = demo("directeur.m7")
    res = client.post("/api/moyens", headers=auth(wilaya),
                      json={"designation": "Tentes familiales (réserve)", "type": "reserve", "quantite": 50000})
    assert res.status_code == 201, res.text
    assert res.json()["type"] == "reserve" and res.json()["quantite"] == 50000
    # Une commune ne saisit pas de réserve ; un moyen de module reste limité à 9 999 unités.
    commune = demo("pcf.m7.elkseur")
    assert client.post("/api/moyens", headers=auth(commune),
                       json={"designation": "Tentes (réserve)", "type": "reserve", "quantite": 10}).status_code == 403
    assert client.post("/api/moyens", headers=auth(wilaya),
                       json={"designation": "Couvertures", "type": "materiel", "quantite": 50000}).status_code == 422
    # Rien n'est prérempli : aucune réserve avant la saisie de la wilaya.
    with database.new_session() as s:
        assert len(list(s.scalars(select(Moyen).where(Moyen.type == "reserve")))) == 1
