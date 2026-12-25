"""L5 (EQ02-454) : plan ORSEC et citoyen.

1. Délibération de l'APC / APW (numéro, date) et scans signés et cachetés du plan et du visa (PDF ou image : type,
   signature, taille, droits), montrés à la fiche 10.
2. Historique des catastrophes du territoire (fiche 01) : plans levés de l'application et événements saisis à la main.
3. Missions de la fiche groupées par phase (urgence, relèvement), textes inchangés.
4. Suivi des quatre mesures de relèvement (décret 19-59, art. 18 ; loi 24-04, art. 80) par les modules qui en ont la
   charge (répartition : choix de l'application), repris par le rapport de levée.
5. Page citoyenne « Risques de ma commune » : zones de la commune et consignes réelles des types.
"""

from datetime import timedelta

from sqlalchemy import select

from app.modules.journal.models import Journal
from app.modules.organismes.models import TypeCatastrophe
from app.modules.rapports.pdf import rapport_pdf
from app.modules.redaction.models import PlanOrsec
from app.modules.releve.models import SuiviReleve
from app.modules.risques.models import ZoneRisque
from app.modules.territoires.models import Territoire
from tests.conftest import EVAC_DECL, PNG, auth
from tests.levee import remettre_comptes_rendus
from tests.lire_pdf import texte_continu
from tests.plan_orsec_l5 import (
    DELIBERATION,
    PDF,
    approuver,
    aujourdhui_alger,
    deposer_scan,
    joindre_deliberation,
    rendre_pret,
    viser,
)


def _plan_elkseur(client, demo) -> dict:
    """Version 2 du plan d'El Kseur, en rédaction (jeu d'essai des tests)."""
    plans = client.get("/api/plans-orsec", headers=auth(demo("sg.elkseur"))).json()
    return next(p for p in plans if p["etat"] == "en_redaction")


def _soumis(db, pid: int) -> None:
    db.get(PlanOrsec, pid).etat = "soumis"
    db.commit()


# ---------------------------------------------------------------------- 1. délibération et scans


def test_approbation_exige_la_deliberation_et_le_scan_signe(client, demo, db):
    plan = _plan_elkseur(client, demo)
    pid = plan["id"]
    _soumis(db, pid)
    apc = demo("apc.elkseur")
    url = f"/api/plans-orsec/{pid}/decision"
    base = {"approuver": True, "arrete_numero": "12/2026"}
    # Sans délibération, puis avec une date future, puis sans scan : refusé.
    assert client.post(url, headers=auth(apc), json=base).status_code == 422
    futur = {"deliberation_numero": "07/2026", "deliberation_date": (aujourdhui_alger() + timedelta(days=3)).isoformat()}
    assert client.post(url, headers=auth(apc), json={**base, **futur}).status_code == 422
    res = client.post(url, headers=auth(apc), json={**base, **DELIBERATION})
    assert res.status_code == 422 and "scan" in res.json()["detail"]
    # Le scan : PDF ou image, contenu conforme au type annoncé, autorité du territoire seulement.
    assert deposer_scan(client, apc, pid, contenu=b"texte", media="text/plain", nom="plan.txt").status_code == 422
    assert deposer_scan(client, apc, pid, contenu=b"pas un pdf", nom="faux.pdf").status_code == 422
    assert deposer_scan(client, apc, pid, contenu=b"", nom="vide.pdf").status_code == 422
    assert deposer_scan(client, demo("sg.elkseur"), pid).status_code == 403
    assert deposer_scan(client, demo("apc.bejaia"), pid).status_code == 404
    res = deposer_scan(client, apc, pid, contenu=PNG, media="image/png", nom="plan.png")
    assert res.status_code == 200 and res.json()["scan_plan"] is True and res.json()["scan_plan_le"]
    # Suite 13, tâche 100 : le scan de la délibération est exigé aussi.
    rendre_pret(pid)
    res = client.post(url, headers=auth(apc), json={**base, **DELIBERATION})
    assert res.status_code == 422 and "délibération" in res.json()["detail"]
    assert joindre_deliberation(client, apc, pid).status_code == 200
    res = client.post(url, headers=auth(apc), json={**base, **DELIBERATION})
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["etat"] == "vise_attente" and corps["deliberation_numero"] == "07/2026"
    assert corps["deliberation_date"] == DELIBERATION["deliberation_date"]
    # Le scan se relit avec les droits de lecture du plan (fiche 10).
    lu = client.get(f"/api/plans-orsec/{pid}/scan-plan", headers=auth(demo("sg.elkseur")))
    assert lu.status_code == 200 and lu.content.startswith(PNG[:8]) and lu.headers["content-type"] == "image/png"
    assert client.get(f"/api/plans-orsec/{pid}/scan-plan", headers=auth(demo("apc.bejaia"))).status_code == 404
    assert client.get(f"/api/plans-orsec/{pid}/scan-visa", headers=auth(demo("sg.elkseur"))).status_code == 404
    actions = {j.action for j in db.scalars(select(Journal).where(Journal.objet_type == "plan_orsec", Journal.objet_id == pid))}
    assert {"PLAN_ORSEC_SCAN_DEPOSE", "PLAN_ORSEC_APPROUVE_APC"} <= actions


def test_le_scan_trop_lourd_est_refuse(client, demo, db, monkeypatch):
    from app.core.config import get_settings

    plan = _plan_elkseur(client, demo)
    _soumis(db, plan["id"])
    monkeypatch.setattr(get_settings(), "max_scan_mb", 1)
    lourd = PDF + b"0" * (1024 * 1024)
    res = deposer_scan(client, demo("apc.elkseur"), plan["id"], contenu=lourd)
    assert res.status_code == 422 and "trop lourd" in res.json()["detail"]
    assert db.get(PlanOrsec, plan["id"]).scan_plan is None


def test_le_visa_exige_le_scan_du_plan_vise(client, demo, db):
    plan = _plan_elkseur(client, demo)
    pid = plan["id"]
    _soumis(db, pid)
    # Le wali ne dépose pas le scan d'un plan qui n'attend pas son visa.
    assert deposer_scan(client, demo("wali"), pid, "visa").status_code == 409
    assert approuver(client, demo("apc.elkseur"), pid).status_code == 200
    url = f"/api/plans-orsec/{pid}/visa"
    res = client.post(url, headers=auth(demo("wali")), json={"viser": True})
    assert res.status_code == 422 and "scan" in res.json()["detail"]
    assert deposer_scan(client, demo("apc.elkseur"), pid, "visa").status_code == 403
    res = viser(client, demo("wali"), pid)
    assert res.status_code == 200 and res.json()["etat"] == "en_vigueur" and res.json()["scan_visa"] is True
    lu = client.get(f"/api/plans-orsec/{pid}/scan-visa", headers=auth(demo("apc.elkseur")))
    assert lu.status_code == 200 and lu.content.startswith(b"%PDF")
    # Export : délibération reprise ; le plan verrouillé ne reçoit plus de scan.
    js = client.get(f"/api/plans-orsec/{pid}/export.json", headers=auth(demo("sg.elkseur"))).json()
    assert js["deliberation"] == "07/2026"
    assert deposer_scan(client, demo("apc.elkseur"), pid).status_code == 409


def test_le_renvoi_efface_le_scan_du_plan(client, demo, db):
    plan = _plan_elkseur(client, demo)
    pid = plan["id"]
    _soumis(db, pid)
    apc = demo("apc.elkseur")
    assert deposer_scan(client, apc, pid).status_code == 200
    res = client.post(f"/api/plans-orsec/{pid}/decision", headers=auth(apc),
                      json={"approuver": False, "motif": "Compléter les moyens du module 6."})
    assert res.status_code == 200 and res.json()["etat"] == "en_redaction" and res.json()["scan_plan"] is False
    assert client.get(f"/api/plans-orsec/{pid}/scan-plan", headers=auth(apc)).status_code == 404


# ---------------------------------------------------------------------- 2. historique des catastrophes (fiche 01)


def _lever_feu(client, demo) -> int:
    apc = demo("apc.elkseur")
    pid = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou."}).json()["id"]
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    return pid


def test_historique_reprend_les_plans_leves_et_les_evenements_saisis(client, demo, db):
    plan = _plan_elkseur(client, demo)
    url = f"/api/plans-orsec/{plan['id']}/historique"
    sg = auth(demo("sg.elkseur"))
    avant = client.get(url, headers=sg).json()
    assert avant["peut_saisir"] is True
    _lever_feu(client, demo)
    lignes = client.get(url, headers=sg).json()["lignes"]
    auto = [ligne for ligne in lignes if ligne["source"] == "rapport"]
    assert len(auto) == len([x for x in avant["lignes"] if x["source"] == "rapport"]) + 1
    assert auto[0]["type_code"] == "C4" and auto[0]["date"] == aujourdhui_alger().isoformat() and auto[0]["gravite"] in ("normale", "critique")
    assert auto[0]["peut_retirer"] is False
    # Saisie manuelle d'un événement d'avant l'application (SG du territoire seulement).
    corps = {"date_evenement": "2003-05-21", "type_code": "C1", "gravite": "critique",
             "bilan": {"deces": 3, "blesses": 40}, "precision": "Séisme de Boumerdès ressenti à El Kseur."}
    assert client.post(url, headers=auth(demo("apc.elkseur")), json=corps).status_code == 403
    res = client.post(url, headers=sg, json=corps)
    assert res.status_code == 201, res.text
    saisie = next(x for x in res.json()["lignes"] if x["source"] == "saisie")
    assert saisie["bilan"]["deces"] == 3 and saisie["peut_retirer"] is True and saisie["saisi_par"]
    # Doublon (même date, même type), date future, type inconnu : refusés.
    assert client.post(url, headers=sg, json=corps).status_code == 409
    assert client.post(url, headers=sg, json={**corps, "date_evenement": (aujourdhui_alger() + timedelta(days=1)).isoformat()}).status_code == 422
    assert client.post(url, headers=sg, json={**corps, "date_evenement": "2004-01-01", "type_code": "Z9"}).status_code == 422
    # Lecture par l'autorité ; retrait avec motif par le SG.
    assert any(x["source"] == "saisie" for x in client.get(url, headers=auth(demo("apc.elkseur"))).json()["lignes"])
    retrait = f"{url}/{saisie['id']}/retirer"
    assert client.post(retrait, headers=sg, json={"motif": ""}).status_code in (400, 422)
    res = client.post(retrait, headers=sg, json={"motif": "doublon"})
    assert res.status_code == 200 and not any(x["source"] == "saisie" for x in res.json()["lignes"])
    actions = {j.action for j in db.scalars(select(Journal).where(Journal.objet_type == "historique_catastrophe"))}
    assert {"HISTORIQUE_CATASTROPHE_AJOUTE", "HISTORIQUE_CATASTROPHE_RETIRE"} <= actions


def test_un_exercice_n_entre_pas_dans_l_historique(client, demo, db):
    from app.modules.plans.models import Plan

    plan = _plan_elkseur(client, demo)
    url = f"/api/plans-orsec/{plan['id']}/historique"
    avant = len(client.get(url, headers=auth(demo("sg.elkseur"))).json()["lignes"])
    pid = _lever_feu(client, demo)
    db.get(Plan, pid).exercice = True
    db.commit()
    assert len(client.get(url, headers=auth(demo("sg.elkseur"))).json()["lignes"]) == avant


# ---------------------------------------------------------------------- 3. missions par phase


def test_missions_groupees_par_phase(client, demo, db):
    plan = client.get(f"/api/plans-orsec/{_plan_elkseur(client, demo)['id']}", headers=auth(demo("sg.elkseur"))).json()
    fiche = next(f for f in plan["fiches"] if f["module_numero"] == 7)
    url = f"/api/fiches/{fiche['id']}"
    pcf = auth(demo("pcf.m7.elkseur"))
    urgence = ["Ouvrir les centres d'hébergement provisoire"]
    releve = ["Reloger les familles sinistrées dans des logements provisoires"]
    res = client.patch(url, headers=pcf, json={"missions": urgence, "missions_releve": releve})
    assert res.status_code == 200, res.text
    assert res.json()["missions"] == urgence and res.json()["missions_releve"] == releve
    # Les missions d'urgence seules : celles du relèvement restent.
    res = client.patch(url, headers=pcf, json={"missions": urgence + ["Recenser les sinistrés à héberger"]})
    assert res.status_code == 200 and res.json()["missions_releve"] == releve
    # Une même mission dans les deux phases : refusée.
    res = client.patch(url, headers=pcf, json={"missions_releve": releve + [urgence[0]]})
    assert res.status_code == 422 and "deux phases" in res.json()["detail"]


# ---------------------------------------------------------------------- 4. suivi du relèvement


def test_suivi_des_mesures_de_releve_par_module(client, demo, db):
    apc = demo("apc.elkseur")
    pid = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou."}).json()["id"]
    url = f"/api/plans/{pid}/releve"
    pcf7 = auth(demo("pcf.m7.elkseur"))
    # En urgence : lisible, pas modifiable.
    lu = client.get(url, headers=auth(apc)).json()
    assert lu["en_releve"] is False
    assert client.put(f"{url}/vie_normale", headers=pcf7, json={"etat": "en_cours"}).status_code == 409
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    lu = client.get(url, headers=auth(apc)).json()
    # Feux de forêt (C4) : relèvement 4, 6, 7, 9, 11, 12, 13. Services essentiels par 6, 9, 11 et 12 (le 8, libéré,
    # n'a jamais été engagé) ; la santé (module 3, libéré, jamais engagé) n'a pas de module : la mesure reste montrée,
    # « non attribuée » (suite 13, tâche 104).
    assert [m["code"] for m in lu["mesures"] if m["attribuee"]] == ["services_essentiels", "vie_normale", "reprise_economique"]
    assert [m["code"] for m in lu["mesures"] if not m["attribuee"]] == ["soutien_psy_sante"]
    assert all(s["etat"] == "non_commence" and not s["peut_modifier"] for m in lu["mesures"] for s in m["modules"])
    mien = client.get(url, headers=pcf7).json()
    ligne7 = next(m for m in mien["mesures"] if m["code"] == "vie_normale")["modules"][0]
    assert ligne7["peut_modifier"] is True and ligne7["peut_avancer"] is False and ligne7["nom_arabe"]
    # Relecture L5 : en attente, le module ne déclare rien « en cours » ; son PCF l'engage d'abord.
    assert client.put(f"{url}/vie_normale", headers=pcf7, json={"etat": "en_cours"}).status_code == 409
    assert client.post(f"/api/plans/{pid}/modules/7/engager", headers=pcf7, json={"motif_code": "besoin_pc"}).status_code == 200
    # Le PCF du module 7 suit le retour à une vie normale, avec une précision dictée ; pas les services essentiels.
    res = client.put(f"{url}/vie_normale", headers=pcf7, json={"etat": "en_cours", "commentaire": "Trente familles relogées."})
    assert res.status_code == 200, res.text
    heb = next(m for m in res.json()["mesures"] if m["code"] == "vie_normale")["modules"][0]
    assert heb["etat"] == "en_cours" and heb["commentaire"] == "Trente familles relogées." and heb["maj_le"]
    assert client.put(f"{url}/services_essentiels", headers=pcf7, json={"etat": "fait"}).status_code == 403
    assert client.put(f"{url}/soutien_psy_sante", headers=pcf7, json={"etat": "fait"}).status_code == 403
    assert client.put(f"{url}/inconnue", headers=pcf7, json={"etat": "fait"}).status_code == 404
    assert client.put(f"{url}/vie_normale", headers=pcf7, json={"etat": "termine"}).status_code == 422
    # Le PCO du module 9 suit les services essentiels une fois son module engagé ; l'autorité ne modifie pas.
    assert client.post(f"/api/plans/{pid}/modules/9/engager", headers=auth(demo("pcf.m9.elkseur")),
                       json={"motif_code": "besoin_pc"}).status_code == 200
    assert client.put(f"{url}/services_essentiels", headers=auth(demo("resp.m9.elkseur")), json={"etat": "fait"}).status_code == 200
    assert client.put(f"{url}/services_essentiels", headers=auth(apc), json={"etat": "fait"}).status_code == 403
    # Lecture refusée hors de l'autorité et des modules mobilisés ; plan d'ailleurs invisible.
    assert client.get(url, headers=auth(demo("citoyen.bejaia"))).status_code in (403, 404)
    assert client.get(url, headers=auth(demo("pcf.m5.elkseur"))).status_code == 403
    assert client.get(url, headers=auth(demo("apc.bejaia"))).status_code == 404
    # Main courante : la mesure y figure, sans la précision dictée.
    courante = client.get(f"/api/plans/{pid}/main-courante", headers=auth(apc)).json()
    lignes = [e["libelle"] for e in courante["entrees"] if "relèvement" in e["libelle"] and "mesure" in e["libelle"]]
    assert lignes and not any("Trente familles" in ligne for ligne in lignes)
    # Levée : le rapport reprend le suivi (et la précision), puis plus de modification.
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    rapport = next(r for r in client.get("/api/rapports", headers=auth(demo("wali"))).json() if r["plan_id"] == pid)
    contenu = client.get(f"/api/rapports/{rapport['id']}", headers=auth(demo("wali"))).json()["contenu"]
    releve = {m["code"]: m for m in contenu["releve"]}
    assert releve["vie_normale"]["modules"][0]["etat"] == "en_cours"
    assert releve["vie_normale"]["modules"][0]["commentaire"] == "Trente familles relogées."
    assert {s["numero"]: s["etat"] for s in releve["services_essentiels"]["modules"]} == {6: "non_commence", 9: "fait", 11: "non_commence", 12: "non_commence"}
    assert "Mesures de relèvement" in texte_continu(rapport_pdf(contenu, compression=False))
    assert client.put(f"{url}/vie_normale", headers=pcf7, json={"etat": "fait"}).status_code == 409
    assert db.scalar(select(SuiviReleve).where(SuiviReleve.plan_id == pid, SuiviReleve.mesure == "vie_normale")).etat == "en_cours"


def test_rapport_sans_releve_n_a_pas_la_section(client, demo, db):
    contenu = {"plan": {}, "phases": [], "modules": [], "chronologie": [], "releve": None}
    assert "Mesures de relèvement" not in texte_continu(rapport_pdf(contenu, compression=False))


# ---------------------------------------------------------------------- 5. risques de ma commune (citoyen)


def test_risques_de_ma_commune_route_publique(client, demo, db):
    elkseur = db.scalar(select(Territoire).where(Territoire.nom == "El Kseur", Territoire.type == "commune"))
    res = client.get(f"/api/public/risques-commune/{elkseur.id}")
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["commune"]["nom"] == "El Kseur" and corps["commune"]["wilaya"]
    libelles = {z["libelle"] for z in corps["zones"]}
    assert "Plaine de la Soummam à El Kseur" in libelles
    assert "Carrefour Amriou" not in libelles  # commune de Béjaïa
    # Ni auteur ni donnée personnelle dans la réponse.
    assert not any("cree_par" in z or "etat_surveillance" in z for z in corps["zones"])
    # Consignes réelles du type, saisies par l'administrateur (pas de consigne inventée).
    types = {t.code: t.consignes for t in db.scalars(select(TypeCatastrophe))}
    for t in corps["types"]:
        assert t["consignes"] == types[t["code"]]
    assert {t["code"] for t in corps["types"]} == {z["type_code"] for z in corps["zones"]}
    # Une zone d'une autre commune qui cite El Kseur (risque partagé) y figure ; une zone retirée non.
    soeurs = select(Territoire.id).where(Territoire.parent_id == elkseur.parent_id, Territoire.id != elkseur.id)
    voisine = db.scalar(select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.territoire_id.in_(soeurs),
                                                 ZoneRisque.latitude.is_not(None)).order_by(ZoneRisque.id))
    assert voisine is not None and voisine.id not in {z["id"] for z in corps["zones"]} or "El Kseur" in (voisine.communes or [])
    voisine.communes = [*(voisine.communes or []), "El Kseur"]
    db.commit()
    zones = client.get(f"/api/public/risques-commune/{elkseur.id}").json()["zones"]
    assert any(z["id"] == voisine.id and z["portee"] == "partagee" for z in zones)
    retiree = db.scalar(select(ZoneRisque).where(ZoneRisque.territoire_id == elkseur.id, ZoneRisque.actif.is_(True)))
    retiree.actif = False
    db.commit()
    assert retiree.id not in {z["id"] for z in client.get(f"/api/public/risques-commune/{elkseur.id}").json()["zones"]}
    # Une wilaya ou un identifiant inconnu : 404.
    assert client.get(f"/api/public/risques-commune/{elkseur.parent_id}").status_code == 404
    assert client.get("/api/public/risques-commune/999999").status_code == 404


# ---------------------------------------------------------------------- corrections après relecture (loi 24-04)


def test_zone_de_wilaya_en_cercle_touche_les_communes(client, demo, db):
    """Correction L5-1 (art. 10) : une zone de wilaya en cercle apparaît pour chaque commune dont le centre est dedans."""
    elkseur = db.scalar(select(Territoire).where(Territoire.nom == "El Kseur", Territoire.type == "commune"))
    loin = db.scalar(select(Territoire).where(Territoire.parent_id == elkseur.parent_id, Territoire.type == "commune",
                                              Territoire.nom != "El Kseur", Territoire.latitude.is_not(None)))
    assert elkseur.latitude is not None and loin is not None
    proche = ZoneRisque(territoire_id=elkseur.parent_id, type_code="C4", libelle="Cercle de test autour d'El Kseur",
                        niveau="eleve", latitude=elkseur.latitude + 0.005, longitude=elkseur.longitude, rayon_m=2000)
    ailleurs = ZoneRisque(territoire_id=elkseur.parent_id, type_code="C4", libelle="Cercle de test ailleurs",
                          niveau="faible", latitude=loin.latitude, longitude=loin.longitude, rayon_m=300)
    db.add_all([proche, ailleurs])
    db.commit()
    zones = client.get(f"/api/public/risques-commune/{elkseur.id}").json()["zones"]
    assert any(z["id"] == proche.id and z["portee"] == "cercle" for z in zones)
    assert ailleurs.id not in {z["id"] for z in zones}
    # L'autre commune voit le cercle posé sur son centre.
    assert ailleurs.id in {z["id"] for z in client.get(f"/api/public/risques-commune/{loin.id}").json()["zones"]}


def test_retrait_historique_motifs_predefinis(client, demo, db):
    """Correction L5-2 : plus de texte libre seul ; motif de la liste, précision dictée (obligatoire pour « autre »)."""
    from app.modules.redaction.models import EvenementHistorique

    plan = _plan_elkseur(client, demo)
    sg = auth(demo("sg.elkseur"))
    url = f"/api/plans-orsec/{plan['id']}/historique"
    corps = {"date_evenement": "2003-05-21", "type_code": "C1", "gravite": "critique", "precision": "Séisme de Boumerdès."}
    saisie = next(x for x in client.post(url, headers=sg, json=corps).json()["lignes"] if x["source"] == "saisie")
    retrait = f"{url}/{saisie['id']}/retirer"
    assert client.post(retrait, headers=sg, json={"motif": "Saisie en double."}).status_code == 422
    assert client.post(retrait, headers=sg, json={"motif": "autre"}).status_code in (400, 422)
    res = client.post(retrait, headers=sg, json={"motif": "autre", "precision": "Date à vérifier aux archives."})
    assert res.status_code == 200, res.text
    evenement = db.get(EvenementHistorique, saisie["id"])
    db.refresh(evenement)
    assert evenement.motif_retrait == "Autre motif : Date à vérifier aux archives."
    trace = db.scalar(select(Journal).where(Journal.action == "HISTORIQUE_CATASTROPHE_RETIRE", Journal.objet_id == saisie["id"]))
    assert trace.details["motif"] == "autre" and trace.details["precision"] == "Date à vérifier aux archives."
