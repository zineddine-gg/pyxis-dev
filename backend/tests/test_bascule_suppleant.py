"""L2 (11/12) : directeur indisponible, son suppléant n° 1 prend le commandement.

Décision du chef de projet : l'équipe reste figée pendant le semestre, avec une seule exception. Si un directeur de module
meurt ou ne peut plus exercer, le wali ou le P/APC du territoire (décret 19-59, art. 43 : il désigne les directeurs) passe
le commandement au suppléant n° 1, avec un motif prédéfini. Aucune personne extérieure. Journalisé, visible à la fiche 10.
"""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.designations import horloge
from app.modules.designations.models import BasculeSuppleant, Designation
from app.modules.journal.models import Journal
from app.modules.redaction.models import FichePlan, PlanOrsec
from tests.oc10 import S1_2027, S2_2026, Scene, amizour, appliquer, designations

URL = "/api/designations/{}/bascule-suppleant"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    """29/11/2026 : S2 2026 en cours."""
    return jour


def _equipe_module_3(client, admin_token) -> tuple[Scene, dict]:
    """Amizour : Karim directeur du module 3, Lila puis Yacine suppléants, Samir agent."""
    s = amizour(client, admin_token)
    d = s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "lila", "responsable_module")
    s.designer_ok("karim", "yacine", "responsable_module")
    s.designer_ok("karim", "samir", "agent_module")
    return s, d


def _plan_en_vigueur(s: Scene, ordre_suppleants: list[str] | None = None) -> int:
    """Plan ORSEC d'Amizour du semestre en cours, en vigueur (équipe figée) ; fiche du module 3 avec ses suppléants."""
    with database.new_session() as session:
        periode = horloge.periode_en_cours(session)
        plan = PlanOrsec(territoire_id=s.territoire("Amizour"), niveau="commune", version=1, etat="en_vigueur",
                         ouvert_par_id=s.id("sg"), arrete_numero="7/2026", en_vigueur_le=datetime(2026, 7, 1, tzinfo=UTC),
                         periode_id=periode.id)
        session.add(plan)
        session.flush()
        if ordre_suppleants:
            session.add(FichePlan(plan_id=plan.id, module_id=s.module(3), etat="validee",
                                  suppleants=[{"compte_id": s.id(c), "nom": s.comptes[c]["nom_complet"]} for c in ordre_suppleants]))
        session.commit()
        return plan.id


def _directeurs_actifs(module_id: int, territoire_id: int) -> list[int]:
    with database.new_session() as session:
        return list(session.scalars(select(Designation.compte_id).where(
            Designation.module_id == module_id, Designation.territoire_id == territoire_id,
            Designation.role_code == "directeur_module", Designation.etat.in_(("en_vigueur", "reconduite")))))


def _unite(client, s: Scene, numero: int = 3) -> dict:
    return next(u for u in client.get("/api/designations/unites", headers=s.h("apc")).json() if u["numero"] == numero)


def test_seuls_le_p_apc_ou_le_wali_du_territoire_basculent(client, admin_token):
    s, d = _equipe_module_3(client, admin_token)
    s.creer("apck", "P/APC d'El Kseur", "president_apc", "El Kseur")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    corps = {"motif": "deces"}
    # SG, directeur, suppléant : pas la permission de désigner un directeur (403).
    for cle in ("sg", "karim", "lila"):
        res = client.post(URL.format(d["id"]), headers=s.h(cle), json=corps)
        assert res.status_code == 403, (cle, res.text)
    # Autorité d'un autre territoire (autre commune, wilaya) : introuvable, comme pour le retrait.
    for cle in ("apck", "wali"):
        res = client.post(URL.format(d["id"]), headers=s.h(cle), json=corps)
        assert res.status_code == 404, (cle, res.text)
    # Motif inconnu ou absent, précision trop longue : refusés.
    res = client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "fatigue"})
    assert res.status_code == 422 and "choisissez dans la liste" in res.json()["detail"]
    assert client.post(URL.format(d["id"]), headers=s.h("apc"), json={}).status_code == 422
    res = client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "deces", "precision": "x" * 501})
    assert res.status_code == 422
    # Une désignation de suppléant n'est pas un directeur.
    lila = next(x for x in _unite(client, s)["suppleants"] if x["compte_id"] == s.id("lila"))
    res = client.post(URL.format(lila["id"]), headers=s.h("apc"), json=corps)
    assert res.status_code == 422 and "Seul le directeur" in res.json()["detail"]
    # Rien n'a changé.
    assert _directeurs_actifs(s.module(3), s.territoire("Amizour")) == [s.id("karim")]
    with database.new_session() as session:
        assert session.scalars(select(BasculeSuppleant)).all() == []


def test_plan_fige_le_suppleant_n1_de_la_fiche_prend_le_commandement(client, admin_token):
    """Plan du semestre en vigueur (équipe figée) : la bascule reste permise. Le n° 1 est celui de la fiche 03 du plan
    (ici Yacine, désigné après Lila). Décès : l'ancien directeur n'est pas notifié ; SG, nouveau directeur et équipe oui."""
    s, d = _equipe_module_3(client, admin_token)
    plan_id = _plan_en_vigueur(s, ["yacine", "lila"])
    unite = _unite(client, s)
    assert [x["nom_complet"] for x in unite["suppleants"]] == ["Yacine Belkacem", "Lila Mansouri"]
    assert unite["suppleant_n1"]["nom_complet"] == "Yacine Belkacem" and unite["plan_fige"]
    # Une désignation ordinaire reste refusée (équipe figée).
    assert s.designer("apc", "omar", "directeur_module", module=5).status_code == 409

    res = client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "deces", "precision": "  Accident de la route.  "})
    assert res.status_code == 200, res.text
    b = res.json()
    assert (b["ancien_nom"], b["nouveau_nom"], b["motif"], b["motif_libelle"]) == (
        "Karim Haddad", "Yacine Belkacem", "deces", "Décès")
    assert b["precision"] == "Accident de la route." and b["par"] == "P/APC d'Amizour" and b["module_numero"] == 3
    assert (b["nouvelle"]["role_code"], b["nouvelle"]["etat"], b["nouvelle"]["designe_par"]) == (
        "directeur_module", "en_vigueur", "P/APC d'Amizour")

    # Désignations : l'ancien terminé, le n° 1 passe de suppléant à directeur, le n° 2 reste suppléant.
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "terminee")]
    assert designations(s.id("yacine")) == [(S2_2026, "responsable_module", "terminee"), (S2_2026, "directeur_module", "en_vigueur")]
    assert designations(s.id("lila")) == [(S2_2026, "responsable_module", "en_vigueur")]
    assert _directeurs_actifs(s.module(3), s.territoire("Amizour")) == [s.id("yacine")]
    # Droits recalculés.
    assert s.moi("yacine")["role_code"] == "directeur_module" and s.moi("yacine")["module_numero"] == 3
    assert s.moi("karim")["role_code"] == "sans_role"
    unite = _unite(client, s)
    assert unite["directeur"]["nom_complet"] == "Yacine Belkacem"
    assert [x["nom_complet"] for x in unite["suppleants"]] == ["Lila Mansouri"]
    assert unite["suppleant_n1"]["nom_complet"] == "Lila Mansouri"
    with database.new_session() as session:
        ancienne = session.get(Designation, d["id"])
        assert ancienne.motif_fin.startswith("Décès : le suppléant n° 1, Yacine Belkacem, prend le commandement")

    # Notifications.
    assert any("vous prenez le commandement" in n["message"] for n in s.notifs("yacine", "DESIGNATION"))
    assert not any("prend fin" in n["message"] for n in s.notifs("karim", "DESIGNATION"))
    assert any(n["message"].startswith("Changement de directeur du module 3") for n in s.notifs("sg", "DESIGNATION"))
    for cle in ("lila", "samir"):
        assert any("change de directeur" in n["message"] for n in s.notifs(cle, "DESIGNATION")), cle
    # Journal.
    with database.new_session() as session:
        [j] = session.scalars(select(Journal).where(Journal.action == "DIRECTEUR_SUPPLEE")).all()
        assert j.acteur_id == s.id("apc") and j.objet_id == b["nouvelle"]["id"]
        assert (j.details["ancien"], j.details["nouveau"], j.details["motif"]) == (s.id("karim"), s.id("yacine"), "deces")

    # Fiche 10 du plan (document D48) : la bascule et le nouveau directeur désigné.
    doc = client.get(f"/api/plans-orsec/{plan_id}/document", headers=s.h("apc"))
    assert doc.status_code == 200, doc.text
    [bd] = doc.json()["bascules"]
    assert (bd["module_numero"], bd["ancien_nom"], bd["nouveau_nom"], bd["motif"]) == (3, "Karim Haddad", "Yacine Belkacem", "deces")
    assert next(x for x in doc.json()["designations"] if x["module_numero"] == 3)["nom_complet"] == "Yacine Belkacem"

    # L'ancienne désignation ne se bascule plus (409). Yacine part à son tour : Lila prend le commandement.
    assert client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "deces"}).status_code == 409
    res = client.post(URL.format(b["nouvelle"]["id"]), headers=s.h("apc"), json={"motif": "mutation"})
    assert res.status_code == 200, res.text
    assert res.json()["nouveau_nom"] == "Lila Mansouri"
    assert _directeurs_actifs(s.module(3), s.territoire("Amizour")) == [s.id("lila")]
    assert any("prend fin" in n["message"] for n in s.notifs("yacine", "DESIGNATION"))
    # Plus aucun suppléant : refus, personne d'autre ne peut être désigné.
    res = client.post(URL.format(res.json()["nouvelle"]["id"]), headers=s.h("apc"), json={"motif": "incapacite_durable"})
    assert res.status_code == 422 and "aucun suppléant en fonction" in res.json()["detail"]
    assert _unite(client, s)["suppleant_n1"] is None
    assert len(client.get(f"/api/plans-orsec/{plan_id}/document", headers=s.h("apc")).json()["bascules"]) == 2


def test_sans_plan_le_n1_est_le_premier_designe_et_le_n2_devient_n1(client, admin_token):
    s, d = _equipe_module_3(client, admin_token)
    assert _unite(client, s)["suppleant_n1"]["nom_complet"] == "Lila Mansouri"
    res = client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "cessation_fonctions"})
    assert res.status_code == 200, res.text
    assert res.json()["nouveau_nom"] == "Lila Mansouri" and res.json()["precision"] is None
    # L'ancien directeur est prévenu (pas un décès) ; le n° 2 devient n° 1.
    assert any("prend fin" in n["message"] and "Lila Mansouri" in n["message"] for n in s.notifs("karim", "DESIGNATION"))
    equipe = client.get("/api/designations/mon-equipe", headers=s.h("lila")).json()
    assert equipe["directeur"]["compte_id"] == s.id("lila")
    assert [x["nom_complet"] for x in equipe["suppleants"]] == ["Yacine Belkacem"]
    assert [x["nom_complet"] for x in equipe["agents"]] == ["Samir Saidi"]
    assert _unite(client, s)["suppleant_n1"]["nom_complet"] == "Yacine Belkacem"
    assert _directeurs_actifs(s.module(3), s.territoire("Amizour")) == [s.id("lila")]


def test_un_directeur_sans_suppleant_n_est_pas_remplace(client, admin_token):
    s = amizour(client, admin_token)
    d = s.designer_ok("apc", "karim", "directeur_module", module=3)
    res = client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "deces"})
    assert res.status_code == 422 and "aucun suppléant en fonction" in res.json()["detail"]
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "en_vigueur")]
    # Un directeur prévu (prochain semestre) n'est pas encore en fonction : rien à remplacer.
    p = s.designer_ok("apc", "omar", "directeur_module", "prochaine", module=5)
    res = client.post(URL.format(p["id"]), headers=s.h("apc"), json={"motif": "deces"})
    assert res.status_code == 409 and "pas encore en fonction" in res.json()["detail"]


def test_le_wali_bascule_un_directeur_de_wilaya(client, admin_token):
    s = Scene(client, admin_token)
    s.creer("sgw", "SG de la wilaya", "secretaire_general", "Béjaïa", "wilaya")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("karim", "Karim Haddad", territoire="Béjaïa", type_="wilaya")
    s.creer("amine", "Amine Bouzid", territoire="Béjaïa", type_="wilaya")
    d = s.designer_ok("wali", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "amine", "responsable_module")
    res = client.post(URL.format(d["id"]), headers=s.h("wali"), json={"motif": "incapacite_durable", "precision": "Maladie."})
    assert res.status_code == 200, res.text
    assert res.json()["nouveau_nom"] == "Amine Bouzid" and res.json()["par"] == "Wali de Béjaïa"
    assert s.moi("amine")["role_code"] == "directeur_module"
    assert any("Changement de directeur" in n["message"] for n in s.notifs("sgw", "DESIGNATION"))


def test_deces_les_designations_prevues_du_semestre_suivant_sont_retirees(client, admin_token, jour):
    """Relecture du 11/12 : Karim, directeur du module 3, est déjà désigné directeur pour S1 2027. Il meurt : sa
    désignation prévue est retirée (sinon il redeviendrait directeur au changement de semestre), sa fiche du plan
    suivant n'a plus de rédacteur, le SG sait que le poste est à redésigner, l'administrateur doit désactiver le compte."""
    s, d = _equipe_module_3(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", "prochaine", module=3)
    s.designer_ok("karim", "yacine", "responsable_module", "prochaine")
    with database.new_session() as session:
        prochaine = horloge.periode_prochaine(session)
        plan = PlanOrsec(territoire_id=s.territoire("Amizour"), niveau="commune", version=1, etat="en_redaction",
                         ouvert_par_id=s.id("sg"), periode_id=prochaine.id)
        session.add(plan)
        session.flush()
        fiche = FichePlan(plan_id=plan.id, module_id=s.module(3), etat="a_remplir", redacteur_id=s.id("karim"))
        session.add(fiche)
        session.commit()
        fiche_id = fiche.id

    res = client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "deces"})
    assert res.status_code == 200, res.text
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "terminee"), (S1_2027, "directeur_module", "retiree")]
    # La désignation prévue de Yacine (suppléant en S1 2027) n'est pas celle de Karim : elle reste.
    assert (S1_2027, "responsable_module", "prevue") in designations(s.id("yacine"))
    with database.new_session() as session:
        assert session.get(FichePlan, fiche_id).redacteur_id is None
        [j] = session.scalars(select(Journal).where(Journal.action == "DIRECTEUR_SUPPLEE")).all()
        assert len(j.details["prevues_retirees"]) == 1
    assert any(n["message"].startswith("Poste à redésigner : Karim Haddad") for n in s.notifs("sg", "DESIGNATION"))
    assert any("désactivez son compte" in n["message"] for n in s.notifs("admin", "DESIGNATION"))
    # Décès : Karim n'est pas notifié.
    assert not any("retirée" in n["message"] for n in s.notifs("karim", "DESIGNATION"))

    # Au changement de semestre, Karim ne redevient pas directeur.
    jour(date(2027, 1, 1))
    appliquer()
    assert s.moi("karim")["role_code"] == "sans_role"
    assert s.id("karim") not in _directeurs_actifs(s.module(3), s.territoire("Amizour"))


def test_mutation_l_ancien_directeur_est_prevenu_du_retrait_de_sa_designation_prevue(client, admin_token):
    s, d = _equipe_module_3(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", "prochaine", module=3)
    res = client.post(URL.format(d["id"]), headers=s.h("apc"), json={"motif": "mutation"})
    assert res.status_code == 200, res.text
    assert designations(s.id("karim"))[-1] == (S1_2027, "directeur_module", "retiree")
    assert any(n["message"].startswith("Votre désignation prévue") for n in s.notifs("karim", "DESIGNATION"))
    # Pas un décès : l'administrateur n'est pas prévenu.
    assert not any("désactivez son compte" in n["message"] for n in s.notifs("admin", "DESIGNATION"))
