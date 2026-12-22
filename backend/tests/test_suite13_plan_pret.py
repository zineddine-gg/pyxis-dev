"""Suite 13, tâche 100 : ce qui doit être prêt avant de soumettre ou d'approuver le plan (décret 19-59, art. 9 et 10).

Au moins une zone à risque, l'historique rempli ou « aucune catastrophe connue », la synthèse de l'analyse des risques ;
délibération jointe et pas plus ancienne que l'ouverture de cette version. Un plan déjà approuvé n'est pas bloqué."""

import json
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.exceptions import ConflictError
from app.modules.auth.repository import UserRepository
from app.modules.journal.models import Journal
from app.modules.redaction import controles as cc
from app.modules.redaction.models import EvenementHistorique, PlanOrsec
from app.modules.redaction.service import RedactionService
from app.modules.risques.models import ZoneRisque
from tests.conftest import PNG, auth
from tests.plan_orsec_l5 import (DELIBERATION, PDF, approuver, deposer_scan, joindre_deliberation, rendre_pret, viser)
from tests.test_suite3_canevas import _paginer

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"
SYNTHESE = "Risques principaux du territoire : inondation de la Soummam et feux de forêt en été."


@pytest.fixture
def plan(db):
    p = RedactionService(db).ouvrir(UserRepository(db).get_by_email("sg.bejaia@cadm.dz"))
    # Base de démonstration : on part d'un historique vide.
    db.query(EvenementHistorique).filter(EvenementHistorique.territoire_id == p.territoire_id).delete()
    db.commit()
    return p


def _url(plan, suite: str = "") -> str:
    return f"/api/plans-orsec/{plan.id}/preparation{suite}"


def _controles(client, token, plan) -> dict[str, dict]:
    res = client.get(f"/api/plans-orsec/{plan.id}/controles", headers=auth(token))
    return {c["code"]: c for c in res.json()}


# ---------------------------------------------------------------------- contrôles et écran du SG


def test_trois_controles_bloquants_puis_verts_quand_tout_est_pret(client, demo, db, plan):
    sg = demo("sg.bejaia")
    avant = client.get(_url(plan), headers=auth(sg)).json()
    assert avant["zones"] > 0 and avant["peut_modifier"] and avant["synthese"] is None and avant["piece"] is None
    controles = _controles(client, sg, plan)
    assert controles["CC-13"]["ok"] and not controles["CC-15"]["ok"] and controles["CC-15"]["bloquant"]
    assert controles["CC-14"]["ok"] is (avant["evenements"] > 0)
    res = client.put(_url(plan, "/synthese"), headers=auth(sg), json={"texte": SYNTHESE})
    assert res.status_code == 200 and res.json()["synthese"] == SYNTHESE and res.json()["synthese_le"]
    if not avant["evenements"]:
        assert controles["CC-14"]["details_ar"]
        res = client.put(_url(plan, "/aucune-catastrophe"), headers=auth(sg), json={"declare": True})
        assert res.status_code == 200 and res.json()["aucune_catastrophe_le"]
    controles = _controles(client, sg, plan)
    assert all(controles[c]["ok"] for c in ("CC-13", "CC-14", "CC-15"))
    actions = set(db.scalars(select(Journal.action).where(Journal.objet_id == plan.id)))
    assert "PLAN_ORSEC_SYNTHESE" in actions


def test_sans_zone_sur_la_carte_le_controle_echoue(client, demo, db, plan):
    for zone in db.scalars(select(ZoneRisque)):
        zone.actif = False
    db.commit()
    controle = _controles(client, demo("sg.bejaia"), plan)["CC-13"]
    assert controle["ok"] is False and controle["bloquant"] and "Aucune zone" in controle["details"][0]
    assert re.search(r"[؀-ۿ]", controle["details_ar"][0]) and "Aucune" not in controle["details_ar"][0]


def test_la_soumission_est_refusee_tant_qu_il_manque_quelque_chose(client, demo, plan):
    res = client.post(f"/api/plans-orsec/{plan.id}/soumettre", headers=auth(demo("sg.bejaia")))
    assert res.status_code == 422 and "CC-15" in res.json()["detail"] and res.json()["detail_ar"]


def test_seul_le_sg_du_territoire_modifie_et_seulement_en_redaction(client, demo, db, plan):
    for compte in ("apc.bejaia", "wali", "sg.elkseur"):
        res = client.put(_url(plan, "/synthese"), headers=auth(demo(compte)), json={"texte": SYNTHESE})
        assert res.status_code in (403, 404), (compte, res.text)
    assert client.get(_url(plan), headers=auth(demo("apc.bejaia"))).json()["peut_modifier"] is False
    db.get(PlanOrsec, plan.id).etat = "soumis"
    db.commit()
    res = client.put(_url(plan, "/synthese"), headers=auth(demo("sg.bejaia")), json={"texte": SYNTHESE})
    assert res.status_code == 409, res.text


def test_synthese_trop_courte_ou_effacee(client, demo, plan):
    sg = auth(demo("sg.bejaia"))
    res = client.put(_url(plan, "/synthese"), headers=sg, json={"texte": "Court"})
    assert res.status_code == 422 and "30 caractères au moins" in res.json()["detail"] and "30" in res.json()["detail_ar"]
    client.put(_url(plan, "/synthese"), headers=sg, json={"texte": SYNTHESE})
    assert client.put(_url(plan, "/synthese"), headers=sg, json={"texte": ""}).json()["synthese"] is None


def test_synthese_jointe_en_pdf_ou_image(client, demo, plan):
    sg = demo("sg.bejaia")
    faux = client.post(_url(plan, "/synthese/piece"), headers=auth(sg), files={"fichier": ("s.pdf", b"bonjour", "application/pdf")})
    assert faux.status_code in (400, 415, 422), faux.text
    res = client.post(_url(plan, "/synthese/piece"), headers=auth(sg), files={"fichier": ("s.png", PNG, "image/png")})
    assert res.status_code == 201 and res.json()["piece"] == "image/png"
    res = client.post(_url(plan, "/synthese/piece"), headers=auth(sg), files={"fichier": ("s.pdf", PDF, "application/pdf")})
    assert res.json()["piece"] == "application/pdf" and _controles(client, sg, plan)["CC-15"]["ok"]
    lu = client.get(_url(plan, "/synthese/piece"), headers=auth(demo("apc.bejaia")))
    assert lu.status_code == 200 and lu.content == PDF
    assert client.get(_url(plan, "/synthese/piece")).status_code == 401
    assert client.delete(_url(plan, "/synthese/piece"), headers=auth(sg)).json()["piece"] is None
    assert client.get(_url(plan, "/synthese/piece"), headers=auth(sg)).status_code == 404


def test_aucune_catastrophe_impossible_si_l_historique_est_rempli(client, demo, db, plan, monkeypatch):
    from app.modules.redaction import preparation

    monkeypatch.setattr(preparation, "nombre_evenements", lambda *_: 2)
    sg = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    with pytest.raises(ConflictError, match="contient déjà"):
        preparation.PreparationService(db).declarer_aucune_catastrophe(sg, plan.id, True)
    assert not preparation.manques(db, plan)["CC-14"]


# ---------------------------------------------------------------------- approbation


def _soumis(db, plan) -> None:
    db.get(PlanOrsec, plan.id).etat = "soumis"
    db.commit()


def _decider(client, token, plan, **changements):
    return client.post(f"/api/plans-orsec/{plan.id}/decision", headers=auth(token),
                       json={"approuver": True, "arrete_numero": "12/2026", **DELIBERATION, **changements})


def test_deliberation_jointe_et_pas_plus_ancienne_que_l_ouverture(client, demo, db, plan):
    rendre_pret(plan.id)
    apc = demo("apc.bejaia")
    db.get(PlanOrsec, plan.id).ouvert_le = datetime.now(UTC) - timedelta(days=10)
    _soumis(db, plan)
    deposer_scan(client, apc, plan.id)
    aujourdhui = date.fromisoformat(DELIBERATION["deliberation_date"])
    vieille = _decider(client, apc, plan, deliberation_date=(aujourdhui - timedelta(days=11)).isoformat())
    assert vieille.status_code == 422 and "plus ancienne que l'ouverture" in vieille.json()["detail"]
    assert "المداولة" in vieille.json()["detail_ar"]
    sans_scan = _decider(client, apc, plan)
    assert sans_scan.status_code == 422 and "scan de la délibération" in sans_scan.json()["detail"]
    joindre_deliberation(client, apc, plan.id)
    # Le jour même de l'ouverture est accepté.
    res = _decider(client, apc, plan, deliberation_date=(aujourdhui - timedelta(days=10)).isoformat())
    assert res.status_code == 200 and res.json()["etat"] == "vise_attente", res.text


def test_plan_soumis_avant_la_regle_renvoye_au_sg(client, demo, db, plan):
    """Plan déjà soumis sans synthèse : l'approbation dit quoi faire ; le renvoi au SG reste possible."""
    _soumis(db, plan)
    apc = demo("apc.bejaia")
    deposer_scan(client, apc, plan.id)
    joindre_deliberation(client, apc, plan.id)
    res = _decider(client, apc, plan)
    assert res.status_code == 422 and "CC-15" in res.json()["detail"] and "Renvoyez" in res.json()["detail"]
    res = client.post(f"/api/plans-orsec/{plan.id}/decision", headers=auth(apc),
                      json={"approuver": False, "motif": "Ajoutez la synthèse des risques."})
    assert res.status_code == 200 and res.json()["etat"] == "en_redaction"


@pytest.mark.parametrize("etat", ["vise_attente", "approuve", "en_vigueur"])
def test_un_plan_deja_approuve_n_est_pas_bloque(client, demo, db, plan, etat):
    """Aucune synthèse ni déclaration : le visa passe quand même, et le plan en vigueur se lit comme avant."""
    p = db.get(PlanOrsec, plan.id)
    p.etat, p.arrete_numero, p.decide_le = etat, "1/2026", datetime.now(UTC)
    p.decide_par_id = UserRepository(db).get_by_email("apc.bejaia@cadm.dz").id
    db.commit()
    if etat == "vise_attente":
        res = viser(client, demo("wali"), plan.id)
        assert res.status_code == 200 and res.json()["etat"] == "en_vigueur", res.text
    assert client.get(f"/api/plans-orsec/{plan.id}/document", headers=auth(demo("sg.bejaia"))).status_code == 200


def test_la_nouvelle_version_reprend_le_texte_mais_pas_la_declaration(client, demo, db, plan):
    sg = auth(demo("sg.bejaia"))
    client.put(_url(plan, "/synthese"), headers=sg, json={"texte": SYNTHESE})
    rendre_pret(plan.id)
    _soumis(db, plan)
    assert approuver(client, demo("apc.bejaia"), plan.id).status_code == 200
    assert viser(client, demo("wali"), plan.id).json()["etat"] == "en_vigueur"
    res = client.post("/api/plans-orsec", headers=sg, json={})
    assert res.status_code == 201, res.text
    nouvelle = client.get(f"/api/plans-orsec/{res.json()['id']}/preparation", headers=sg).json()
    assert nouvelle["synthese"] == SYNTHESE and nouvelle["aucune_catastrophe_le"] is None and nouvelle["piece"] is None


def test_export_reprend_la_synthese_et_la_declaration(client, demo, db, plan):
    rendre_pret(plan.id)
    sg = demo("sg.bejaia")
    corps = client.get(f"/api/plans-orsec/{plan.id}/export.json", headers=auth(sg))
    assert corps.status_code == 200, corps.text
    assert "Synthèse d'essai" in json.dumps(corps.json(), ensure_ascii=False)


def test_un_evenement_saisi_efface_la_declaration_et_l_export_suit_l_historique(client, demo, db, plan):
    """Relecture du 22/12 : jamais « aucune catastrophe connue » à côté d'un historique rempli."""
    sg = auth(demo("sg.bejaia"))
    assert client.put(_url(plan, "/aucune-catastrophe"), headers=sg, json={"declare": True}).status_code == 200
    export = f"/api/plans-orsec/{plan.id}/export.json"
    assert client.get(export, headers=sg).json()["aucune_catastrophe_connue"] is True
    saisie = {"date_evenement": "2021-08-10", "type_code": "C4", "gravite": "critique", "bilan": {"deces": 2}}
    res = client.post(f"/api/plans-orsec/{plan.id}/historique", headers=sg, json=saisie)
    assert res.status_code in (200, 201), res.text
    db.expire_all()
    assert db.get(PlanOrsec, plan.id).aucune_catastrophe_le is None
    # Plan soumis : la déclaration reste en base, le document ne la montre pas.
    db.get(PlanOrsec, plan.id).aucune_catastrophe_le = datetime.now(UTC)
    _soumis(db, plan)
    corps = client.get(export, headers=sg).json()
    assert corps["aucune_catastrophe_connue"] is False
    assert [(h["date"], h["type"], h["bilan"]["deces"]) for h in corps["historique_catastrophes"]] == [("2021-08-10", "C4", 2)]
    pdf = client.get(f"/api/plans-orsec/{plan.id}/export.pdf", headers=sg)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_le_renvoi_retire_aussi_le_scan_de_la_deliberation(client, demo, db, plan):
    rendre_pret(plan.id)
    _soumis(db, plan)
    apc = demo("apc.bejaia")
    deposer_scan(client, apc, plan.id)
    joindre_deliberation(client, apc, plan.id)
    db.expire_all()
    fichier = db.get(PlanOrsec, plan.id).scans_actes["deliberation"]["fichier"]
    scans = RedactionService(db).scans
    assert scans.path(fichier) is not None
    res = client.post(f"/api/plans-orsec/{plan.id}/decision", headers=auth(apc),
                      json={"approuver": False, "motif": "Corrigez la fiche 07."})
    assert res.status_code == 200, res.text
    db.expire_all()
    assert "deliberation" not in (db.get(PlanOrsec, plan.id).scans_actes or {}) and scans.path(fichier) is None
    _soumis(db, plan)
    deposer_scan(client, apc, plan.id)
    res = _decider(client, apc, plan)
    assert res.status_code == 422 and "scan de la délibération" in res.json()["detail"]


# ---------------------------------------------------------------------- textes et document imprimé


def test_libelles_des_controles_et_textes_de_l_ecran_dans_les_deux_langues():
    traductions = (FRONT / "application/i18n/traductions.ts").read_text(encoding="utf-8")
    for code in ("CC-13", "CC-14", "CC-15"):
        assert cc.LIBELLES[code] in traductions and traductions.count(f'"cc.{code}"') == 2
    textes = (FRONT / "application/i18n/suite13Preparation.ts").read_text(encoding="utf-8")
    fr, ar = textes.split("export const S13P_AR")
    cles = [set(re.findall(r'^  "([^"]+)":', bloc, re.M)) for bloc in (fr, ar)]
    assert cles[0] == cles[1] and len(cles[0]) > 30


def test_la_synthese_est_imprimee_dans_les_annexes(tmp_path):
    texte = "Mot " * 1200  # 4 800 caractères : plusieurs feuilles
    pages, _ = _pages(_paginer(tmp_path, synthese={"texte": texte, "piece": True}))
    feuilles = [p for p in pages if p["type"] == "annexes-synthese"]
    assert len(feuilles) >= 4 and feuilles[0]["premiere"] and feuilles[-1]["derniere"]
    # Tout le texte, sans trou ni répétition.
    assert "".join(texte[p["debut"]:p["fin"]] for p in feuilles[:-1]) == texte
    types = [p["type"] for p in pages]
    assert types.index("annexes-synthese") == types.index("annexes-etude") + 1
    sans, _ = _pages(_paginer(tmp_path, synthese={"texte": "", "piece": False}))
    assert not [p for p in sans if p["type"] == "annexes-synthese"]


def _pages(sortie):
    return (sortie["pages"], sortie["sommaire"]) if isinstance(sortie, dict) else sortie
