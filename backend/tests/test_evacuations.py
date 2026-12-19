"""OC-12 C2 (D28, BF42, RG-O44) : décisions d'évacuation enregistrées (zone, motif, auteur, heure) et transmises aux
modules concernés.

L3 (EQ02-452) : l'évacuation est décidée par l'autorité du plan seule (au déclenchement ou pendant le plan) ; la
Protection civile ne la propose plus (403). Les propositions enregistrées avant L3 restent en base : elles se lisent, se
décident, se refusent ou se retirent comme avant (`_ancienne_proposition` les crée directement en base).
Plan de feux de forêt (C4) à El Kseur : modules mobilisés en urgence 1, 2, 3, 4, 7, 8, 10, 12, 13."""

from sqlalchemy import select

from app.core import database
from app.modules.auth.repository import UserRepository
from app.modules.evacuations.models import MOTIFS_EVACUATION, PROPOSEE, Evacuation
from app.modules.evacuations.service import EvacuationService, _now, _precision
from app.modules.journal.models import Journal
from app.modules.journal.service import journaliser
from app.modules.plans.main_courante import MainCouranteService
from app.modules.plans.models import Plan
from tests.conftest import auth, plan_sans_evacuation
from tests.levee import remettre_comptes_rendus

PC, PCF_PC, APC = "resp.m1.elkseur", "pcf.elkseur", "apc.elkseur"
CERCLE = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400}
PROPOSITION = {**CERCLE, "motif_code": "front_feu", "precision": "Le feu descend vers les habitations.",
               "consignes": ["point_regroupement", "vulnerables_dabord"]}


def _plan(client, demo, exercice=False):
    """Plan C4 sans évacuation au déclenchement (créé par le service : la route exige la zone depuis la relecture L3
    du 12/12) : ces tests comptent les évacuations décidées pendant le plan."""
    demo(APC)
    return plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.", exercice)


def _proposer(client, demo, pid, compte=PC, **valeurs):
    return client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(compte)), json={**PROPOSITION, **valeurs})


def _ancienne_proposition(pid, compte=PC, **valeurs) -> int:
    """Proposition du PCO de la Protection civile enregistrée avant L3 (la route ne propose plus) : écrite en base,
    avec sa ligne de journal, comme le faisait l'ancienne route."""
    with database.new_session() as s:
        service, plan = EvacuationService(s), s.get(Plan, pid)
        auteur = UserRepository(s).get_by_email(f"{compte}@cadm.dz")
        donnees, maintenant = {**PROPOSITION, **valeurs}, _now()
        motif = donnees["motif_code"]
        e = Evacuation(
            plan_id=pid, exercice=plan.exercice, motif_code=motif,
            precision=_precision(motif, donnees.get("precision"), MOTIFS_EVACUATION, "Motif"),
            # Suite 11, tâche 84 : une ancienne proposition gardait la liste cochée (1, 2, 3, 7, 12 par défaut).
            consignes=service._consignes(donnees.get("consignes")), modules=donnees.get("modules") or [1, 2, 3, 7, 12],
            cree_le=maintenant, etat=PROPOSEE, proposee_par_id=auteur.id, proposee_le=maintenant,
            **service._emprise(plan, donnees),
        )
        s.add(e)
        s.flush()
        journaliser(s, auteur, "EVACUATION_PROPOSEE", "plan", pid, evacuation=e.id, motif=motif, modules=e.modules)
        s.commit()
        return e.id


def _mobilises(pid: int) -> list[int]:
    with database.new_session() as s:
        return sorted(EvacuationService(s).modules_mobilises(s.get(Plan, pid)))


def _ancienne_decision(evacuation_id: int, compte: str, modules: list[int]) -> None:
    """Décision enregistrée avant la suite 11, quand l'autorité cochait les modules prévenus : écrite en base avec sa
    ligne de journal, comme le faisait l'ancienne route."""
    with database.new_session() as s:
        e = s.get(Evacuation, evacuation_id)
        auteur = UserRepository(s).get_by_email(f"{compte}@cadm.dz")
        e.etat, e.decidee_par_id, e.decidee_le, e.modules = "decidee", auteur.id, _now(), modules
        journaliser(s, auteur, "EVACUATION_DECIDEE", "plan", e.plan_id, evacuation=e.id, motif=e.motif_code,
                    modules=modules, directe=False, destinataires=0, exercice=e.exercice)
        s.commit()


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _journal(db, pid):
    return list(db.scalars(select(Journal.action).where(
        Journal.objet_type == "plan", Journal.objet_id == pid, Journal.action.like("EVACUATION_%"),
    ).order_by(Journal.id)))


def test_la_protection_civile_ne_propose_plus(client, demo):
    """L3 : la proposition par le PCO de la Protection civile est retirée ; seule l'autorité du plan saisit."""
    pid = _plan(client, demo)
    assert client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(PC))).status_code == 403
    res = _proposer(client, demo, pid)
    assert res.status_code == 403 and "Protection civile ne la propose plus" in res.text
    assert _notifs(client, demo(APC), "EVACUATION_PROPOSEE") == []
    # Formulaire de l'autorité. Suite 11, tâche 84 : tous les modules mobilisés seront prévenus (lecture seule).
    options = client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(APC))).json()
    assert options["role"] == "decider"
    assert [m["numero"] for m in options["modules"] if m["par_defaut"]] == _mobilises(pid)
    assert any(z["libelle"] == "Cité des Martyrs (Berchiche)" for z in options["zones"])


def test_ancienne_proposition_decidee_par_l_autorite(client, demo, db):
    pid = _plan(client, demo)
    eid = _ancienne_proposition(pid)
    e = client.get(f"/api/evacuations/{eid}", headers=auth(demo(APC))).json()
    assert e["etat"] == "proposee" and e["rayon_m"] == 400 and e["territoire"]["nom"] == "El Kseur"
    assert e["proposee_par"]["fonction"].startswith("PCO du module 1") and e["proposee_le"]
    assert [m["numero"] for m in e["modules"]] == [1, 2, 3, 7, 12]
    # Les modules ne lisent pas une simple proposition.
    assert _notifs(client, demo("resp.m7.elkseur"), "EVACUATION_DECIDEE") == []
    assert client.get(f"/api/evacuations/{e['id']}", headers=auth(demo("resp.m7.elkseur"))).status_code == 403
    assert client.get(f"/api/evacuations/{e['id']}", headers=auth(demo(APC))).json()["peut_decider"] is True

    # Suite 11, tâche 84 : les modules ne se choisissent pas ; une liste envoyée est refusée.
    res = client.post(f"/api/evacuations/{e['id']}/decider", headers=auth(demo(APC)), json={"modules": [2, 7, 8, 12]})
    assert res.status_code == 422 and "ne se choisissent pas" in res.text
    # L'autorité décide : tous les modules mobilisés du plan sont prévenus d'office.
    res = client.post(f"/api/evacuations/{e['id']}/decider", headers=auth(demo(APC)), json={})
    assert res.status_code == 200, res.text
    e = res.json()
    assert e["etat"] == "decidee" and e["decidee_par"]["fonction"].startswith("Président de l'APC") and e["decidee_le"]
    assert [m["numero"] for m in e["modules"]] == _mobilises(pid)
    # Transmission : PCO et PCF des modules mobilisés de la commune du plan, et le PCO qui l'a proposée.
    for compte in ("resp.m2.elkseur", "pcf.m2.elkseur", "resp.m7.elkseur", "pcf.m7.elkseur", "resp.m8.elkseur",
                   "resp.m12.elkseur", PCF_PC, PC):
        notes = _notifs(client, demo(compte), "EVACUATION_DECIDEE")
        assert len(notes) == 1, compte
    assert "Rejoindre le point de regroupement" in notes[0]["message"]
    # Suite 11, tâche 84 : la santé (3) et le module 4, mobilisés, sont prévenus aussi.
    for compte in ("resp.m3.elkseur", "resp.m4.elkseur"):
        assert len(_notifs(client, demo(compte), "EVACUATION_DECIDEE")) == 1, compte
    # Module non mobilisé (9), autre commune, wilaya (plan communal) : rien.
    for compte in ("resp.m9.elkseur", "resp.m2.bejaia", "directeur.m7"):
        assert _notifs(client, demo(compte), "EVACUATION_DECIDEE") == [], compte

    # Chaque module prévenu voit l'évacuation en cours, avec sa zone, et accuse réception (une fois).
    liste = client.get("/api/evacuations", headers=auth(demo("resp.m7.elkseur"))).json()
    assert [x["id"] for x in liste] == [e["id"]] and liste[0]["peut_accuser"] is True
    assert client.get("/api/evacuations", headers=auth(demo("resp.m9.elkseur"))).json() == []
    for _ in range(2):
        res = client.post(f"/api/evacuations/{e['id']}/accuser-reception", headers=auth(demo("resp.m7.elkseur")))
        assert res.status_code == 200, res.text
    assert [(a["module_numero"], a["territoire"]) for a in res.json()["accuses"]] == [(7, "El Kseur")]
    assert res.json()["accuse"] is True and res.json()["peut_accuser"] is False
    assert client.post(f"/api/evacuations/{e['id']}/accuser-reception",
                       headers=auth(demo("resp.m9.elkseur"))).status_code == 403

    # Journal et main courante : proposée, décidée, reçue ; aucun texte libre dans la main courante.
    assert _journal(db, pid) == ["EVACUATION_PROPOSEE", "EVACUATION_DECIDEE", "EVACUATION_RECUE"]  # refus du 9 : rien
    apc = UserRepository(db).get_by_email("apc.elkseur@cadm.dz")
    _, _, lignes = MainCouranteService(db).lire(pid, apc, categorie="evacuation")
    textes = [ligne.libelle for ligne in lignes]
    assert any("Évacuation décidée par l'autorité : cercle de 400 m (El Kseur)" in t for t in textes), textes
    prevenus = ", ".join(str(n) for n in _mobilises(pid))
    assert any(f"modules prévenus : {prevenus}" in t for t in textes), textes
    assert not any("habitations" in t for t in textes)


def test_droits(client, demo):
    pid = _plan(client, demo)
    # Seule l'autorité du plan décide (L3 : plus de proposition, même par le PCO de la Protection civile).
    for compte in (PC, "pcf.elkseur", "resp.m2.elkseur"):
        assert _proposer(client, demo, pid, compte=compte).status_code == 403, compte
    assert _proposer(client, demo, pid, compte="sg.elkseur").status_code in (403, 404)
    assert _proposer(client, demo, pid, compte="resp.m1.bejaia").status_code == 404
    # Le wali lit le plan communal mais ne décide pas à la place du président de l'APC.
    assert _proposer(client, demo, pid, compte="wali").status_code == 403
    # Validation serveur : motif inconnu, « autre » sans précision, zone et cercle à la fois, rayon hors bornes.
    assert _proposer(client, demo, pid, compte=APC, motif_code="inconnu").status_code == 422
    assert _proposer(client, demo, pid, compte=APC, motif_code="autre", precision="").status_code == 422
    zone = client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(APC))).json()["zones"][0]["id"]
    assert _proposer(client, demo, pid, compte=APC, zone_id=zone).status_code == 422
    assert _proposer(client, demo, pid, compte=APC, rayon_m=10).status_code == 422
    assert _proposer(client, demo, pid, compte=APC, modules=[99]).status_code == 422
    assert _proposer(client, demo, pid, compte=APC, consignes=["fuir"]).status_code == 422

    e = {"id": _ancienne_proposition(pid)}
    # Décider, refuser, lever : l'autorité du plan seulement.
    for compte in (PC, PCF_PC, "resp.m2.elkseur", "wali"):
        assert client.post(f"/api/evacuations/{e['id']}/decider", headers=auth(demo(compte)), json={}).status_code == 403
        assert client.post(f"/api/evacuations/{e['id']}/refuser", headers=auth(demo(compte)),
                           json={"motif_code": "danger_maitrise"}).status_code == 403
    assert client.post(f"/api/evacuations/{e['id']}/decider", headers=auth(demo("apc.bejaia")), json={}).status_code == 404

    # Refus : motif prédéfini (« autre » exige une précision) ; la Protection civile est prévenue.
    assert client.post(f"/api/evacuations/{e['id']}/refuser", headers=auth(demo(APC)),
                       json={"motif_code": "autre"}).status_code == 422
    res = client.post(f"/api/evacuations/{e['id']}/refuser", headers=auth(demo(APC)),
                      json={"motif_code": "mise_a_l_abri", "precision": "Confinement plus sûr."})
    assert res.status_code == 200 and res.json()["etat"] == "refusee" and res.json()["refus_motif_code"] == "mise_a_l_abri"
    assert len(_notifs(client, demo(PC), "EVACUATION_REFUSEE")) == 1
    # Une proposition refusée ne se décide plus ; aucun module n'en a été prévenu.
    assert client.post(f"/api/evacuations/{e['id']}/decider", headers=auth(demo(APC)), json={}).status_code == 409
    assert _notifs(client, demo("resp.m7.elkseur"), "EVACUATION_DECIDEE") == []

    # Retrait par son auteur seulement, tant qu'elle n'est pas tranchée.
    e2 = {"id": _ancienne_proposition(pid, motif_code="effondrement")}
    assert client.post(f"/api/evacuations/{e2['id']}/retirer", headers=auth(demo(APC))).status_code == 403
    res = client.post(f"/api/evacuations/{e2['id']}/retirer", headers=auth(demo(PC)))
    assert res.status_code == 200 and res.json()["etat"] == "retiree"
    assert len(_notifs(client, demo(APC), "EVACUATION_RETIREE")) == 1


def test_decision_directe_puis_levee(client, demo, db):
    pid = _plan(client, demo)
    zone = next(z for z in client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(APC))).json()["zones"]
                if z["libelle"] == "Cité des Martyrs (Berchiche)")
    # L'autorité décide sans proposition, sur une zone du référentiel ; tous les modules mobilisés sont prévenus.
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json={
        "zone_id": zone["id"], "motif_code": "front_feu", "consignes": ["itineraire"],
    })
    assert res.status_code == 201, res.text
    e = res.json()
    assert e["etat"] == "decidee" and e["proposee_par"] is None and e["zone_libelle"] == zone["libelle"]
    assert [m["numero"] for m in e["modules"]] == _mobilises(pid)
    assert len(_notifs(client, demo("resp.m3.elkseur"), "EVACUATION_DECIDEE")) == 1
    assert len(_notifs(client, demo(PC), "EVACUATION_DECIDEE")) == 1
    # Seule l'autorité lève ; motif prédéfini ; les modules prévenus le sont de la levée.
    assert client.post(f"/api/evacuations/{e['id']}/lever", headers=auth(demo(PC)),
                       json={"motif_code": "danger_ecarte"}).status_code == 403
    res = client.post(f"/api/evacuations/{e['id']}/lever", headers=auth(demo(APC)), json={"motif_code": "danger_ecarte"})
    assert res.status_code == 200 and res.json()["etat"] == "levee" and res.json()["levee_le"]
    for compte in ("resp.m2.elkseur", "resp.m7.elkseur", "pcf.m12.elkseur"):
        assert len(_notifs(client, demo(compte), "EVACUATION_LEVEE")) == 1, compte
    # Une évacuation levée ne se lève plus, ne s'accuse plus ; elle reste lisible (toutes) mais n'est plus en cours.
    assert client.post(f"/api/evacuations/{e['id']}/lever", headers=auth(demo(APC)),
                       json={"motif_code": "danger_ecarte"}).status_code == 409
    assert client.post(f"/api/evacuations/{e['id']}/accuser-reception",
                       headers=auth(demo("resp.m7.elkseur"))).status_code == 409
    assert client.get("/api/evacuations", headers=auth(demo("resp.m7.elkseur"))).json() == []
    toutes = client.get("/api/evacuations", params={"en_cours": False}, headers=auth(demo("resp.m7.elkseur"))).json()
    assert [x["etat"] for x in toutes] == ["levee"]
    assert _journal(db, pid) == ["EVACUATION_DECIDEE", "EVACUATION_LEVEE"]


def test_plan_leve_refuse_et_evacuations_closes(client, demo):
    pid = _plan(client, demo)
    decidee = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)),
                          json={**CERCLE, "motif_code": "front_feu"}).json()
    proposee = {"id": _ancienne_proposition(pid)}
    apc = auth(demo(APC))
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Feu éteint."}).status_code == 200
    # Levée avec le plan, proposition retirée.
    assert client.get(f"/api/evacuations/{decidee['id']}", headers=apc).json()["etat"] == "levee"
    assert client.get(f"/api/evacuations/{decidee['id']}", headers=apc).json()["levee_motif_code"] == "plan_leve"
    assert client.get(f"/api/evacuations/{proposee['id']}", headers=apc).json()["etat"] == "retiree"
    # Plan levé : plus de décision.
    assert client.post(f"/api/plans/{pid}/evacuations", headers=apc, json={**CERCLE, "motif_code": "front_feu"}).status_code == 409
    assert client.get(f"/api/plans/{pid}/evacuations/options", headers=apc).status_code == 409


def test_exercice(client, demo):
    pid = _plan(client, demo, exercice=True)
    e = client.get(f"/api/evacuations/{_ancienne_proposition(pid)}", headers=auth(demo(APC))).json()
    assert e["exercice"] is True
    client.post(f"/api/evacuations/{e['id']}/decider", headers=auth(demo(APC)), json={})
    assert _notifs(client, demo("resp.m7.elkseur"), "EVACUATION_DECIDEE")[0]["message"].startswith("[EXERCICE] ")
    # Décision directe en exercice : marquée aussi.
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json={**CERCLE, "motif_code": "front_feu"})
    assert res.status_code == 201 and res.json()["exercice"] is True


def test_lecture_par_plan(client, demo):
    pid = _plan(client, demo)
    e = {"id": _ancienne_proposition(pid)}

    def ids(compte):
        res = client.get(f"/api/plans/{pid}/evacuations", headers=auth(demo(compte)))
        return res.status_code, [x["id"] for x in res.json()] if res.status_code == 200 else None

    # Autorité, wali (niveau supérieur), Protection civile : la proposition ; autre module : rien tant qu'elle n'est
    # pas décidée ; autre commune : 404 ; secrétaire général : refus.
    assert ids(APC) == (200, [e["id"]])
    assert ids("wali") == (200, [e["id"]])
    assert ids(PCF_PC) == (200, [e["id"]])
    assert ids("resp.m7.elkseur") == (200, [])
    assert ids("apc.bejaia")[0] == 404
    assert ids("sg.elkseur")[0] in (403, 404)
    client.post(f"/api/evacuations/{e['id']}/decider", headers=auth(demo(APC)), json={})
    assert ids("resp.m7.elkseur") == (200, [e["id"]])
    assert ids("resp.m5.elkseur") == (200, [])


def test_plan_de_wilaya_commune_la_plus_proche(client, demo):
    demo("wali")
    pid = plan_sans_evacuation("wali@cadm.dz", "C4", "Feux de forêt sur plusieurs communes.")
    communes = client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo("wali"))).json()["communes"]
    assert {"El Kseur", "Béjaïa"} <= {c["nom"] for c in communes}
    # Le président de l'APC ne décide pas sur le plan de wilaya ; le wali décide (cercle près d'El Kseur, sans commune
    # choisie : la commune la plus proche du centre).
    assert client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)),
                       json={**CERCLE, "motif_code": "front_feu"}).status_code == 403
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo("wali")), json={**CERCLE, "motif_code": "front_feu"})
    assert res.status_code == 201, res.text
    e = res.json()
    assert e["territoire"]["nom"] == "El Kseur" and e["etat"] == "decidee"
    # Prévenus : modules de la wilaya et de la commune évacuée ; pas ceux d'une autre commune.
    assert len(_notifs(client, demo("directeur.m7"), "EVACUATION_DECIDEE")) == 1
    assert len(_notifs(client, demo("resp.m7.elkseur"), "EVACUATION_DECIDEE")) == 1
    assert _notifs(client, demo("resp.m7.bejaia"), "EVACUATION_DECIDEE") == []
    # L3 : le PCO de la Protection civile d'une commune de la wilaya ne propose plus sur le plan de wilaya.
    assert _proposer(client, demo, pid, compte="resp.m1.bejaia").status_code == 403
    # Une commune hors du plan est refusée.
    hors = client.get("/api/territoires", headers=auth(demo("wali")), params={"type": "commune"}).json()
    autre = next((t["id"] for t in hors if t["id"] not in {c["id"] for c in communes}), None)
    if autre is not None:
        assert _proposer(client, demo, pid, compte="wali", commune_id=autre).status_code == 422


def _courante(client, token, pid, categorie="evacuation"):
    res = client.get(f"/api/plans/{pid}/main-courante", headers=auth(token),
                     params={"categorie": categorie, "limit": 200})
    assert res.status_code == 200, res.text
    return res.json()["entrees"]


def test_main_courante_applique_les_droits_des_evacuations(client, demo):
    """La main courante ne montre pas à un module ce que la route des évacuations lui refuse : propositions, refus et
    retraits (autorité et Protection civile seulement), évacuations dont son module n'est pas prévenu."""
    pid = _plan(client, demo)
    refusee = {"id": _ancienne_proposition(pid)}
    assert client.post(f"/api/evacuations/{refusee['id']}/refuser", headers=auth(demo(APC)),
                       json={"motif_code": "danger_maitrise"}).status_code == 200
    decidee = {"id": _ancienne_proposition(pid, motif_code="effondrement")}
    # Suite 11, tâche 84 : tous les modules mobilisés sont désormais prévenus. Évacuation décidée AVANT cette règle,
    # quand l'autorité cochait les modules (1, 2 et 7 seulement) : écrite en base comme alors.
    _ancienne_decision(decidee["id"], APC, [1, 2, 7])
    m7, m4 = demo("resp.m7.elkseur"), demo("resp.m4.elkseur")
    assert client.post(f"/api/evacuations/{decidee['id']}/accuser-reception", headers=auth(m7)).status_code == 200
    # La route refuse au module 4 (mobilisé, non prévenu) les deux évacuations ; au module 7, la proposition refusée.
    assert client.get(f"/api/evacuations/{refusee['id']}", headers=auth(m4)).status_code == 403
    assert client.get(f"/api/evacuations/{decidee['id']}", headers=auth(m4)).status_code == 403
    assert client.get(f"/api/evacuations/{refusee['id']}", headers=auth(m7)).status_code == 403
    # Main courante : rien pour le module 4 ; seulement la décision et l'accusé de réception pour le module 7.
    assert _courante(client, m4, pid) == []
    assert [e["titre"] for e in _courante(client, m7, pid)] == [
        "Évacuation décidée par l'autorité", "Évacuation reçue par un module"]
    assert [e["titre"] for e in _courante(client, demo("pcf.m7.elkseur"), pid)] == [
        "Évacuation décidée par l'autorité", "Évacuation reçue par un module"]
    # L'autorité, le wali et la Protection civile lisent toutes les lignes.
    toutes = ["Évacuation proposée par la Protection civile", "Évacuation refusée par l'autorité",
              "Évacuation proposée par la Protection civile", "Évacuation décidée par l'autorité",
              "Évacuation reçue par un module"]
    for compte in (APC, "wali", PC, PCF_PC):
        assert [e["titre"] for e in _courante(client, demo(compte), pid)] == toutes, compte


def test_plan_de_wilaya_zone_d_une_commune_et_commune_choisie(client, demo):
    """Plan de wilaya : une zone d'une commune fixe la commune évacuée ; une autre commune choisie est refusée (422),
    sinon les modules de la commune réellement évacuée ne seraient pas prévenus."""
    demo("wali")
    pid = plan_sans_evacuation("wali@cadm.dz", "C4", "Feux de forêt sur plusieurs communes.")
    options = client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo("wali"))).json()
    zone = next(z for z in options["zones"] if z["libelle"] == "Cité des Martyrs (Berchiche)")
    assert zone["territoire_type"] == "commune" and zone["communes"] == []
    communes = {c["nom"]: c["id"] for c in options["communes"]}
    corps = {"zone_id": zone["id"], "motif_code": "front_feu"}
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo("wali")),
                      json={**corps, "commune_id": communes["Béjaïa"]})
    assert res.status_code == 422 and "El Kseur" in res.text
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo("wali")),
                      json={**corps, "commune_id": communes["El Kseur"]})
    assert res.status_code == 201, res.text
    assert res.json()["territoire"]["nom"] == "El Kseur"
    assert len(_notifs(client, demo("resp.m7.elkseur"), "EVACUATION_DECIDEE")) == 1
    assert _notifs(client, demo("resp.m7.bejaia"), "EVACUATION_DECIDEE") == []
