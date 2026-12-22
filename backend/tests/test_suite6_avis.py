"""Suite 6, tâche 44 : avis Utile / Pas utile sur un conseil (motif dans une liste, anonyme dans les statistiques et
le journal, exercice et réel comptés à part) et panneau « Conseils de l'IA » branché dans les pages."""
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.database import new_session
from app.modules.conseil_ia import client as client_ia
from app.modules.conseil_ia import file
from app.modules.conseil_ia.models import ConseilAvis, ConseilCalcul
from app.modules.journal.models import Journal
from tests.conftest import auth, plan_sans_evacuation

APC, PCF = "apc.elkseur", "pcf.elkseur"
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _conseil(action="verifier_bilan", **k):
    c = {"action": action, "module": None, "qui": "autorite", "urgence": "dans_l_heure",
         "raison": "Aucun point de situation n'est encore saisi.", "faits": ["F1"], "texte_officiel": None,
         "a_verifier": "", "confiance": "moyenne"}
    c.update(k)
    return c


@pytest.fixture
def calcule(client, demo, monkeypatch):
    def faire(exercice=False, type_code="C4", conseils=None):
        monkeypatch.setattr(client_ia, "actif", lambda: True)
        monkeypatch.setattr(client_ia, "appeler", lambda route, charge: {
            "conseils": conseils or [_conseil(), _conseil("verifier_terrain")], "manque": []})
        demo(APC)
        pid = plan_sans_evacuation(f"{APC}@cadm.dz", type_code, "Feux de forêt sur Djebel Arbalou.", exercice)
        cid = client.post(f"/api/conseil/plans/{pid}/conseils", headers=auth(demo(APC)), json={"cas": "oublis"}).json()["id"]
        with new_session() as s:
            file.traiter(s)
        return cid
    return faire


def _avis(client, demo, cid, compte=APC, **corps):
    return client.post(f"/api/conseil/calculs/{cid}/avis", headers=auth(demo(compte)), json=corps)


def test_utile_puis_pas_utile_remplace_et_relu(client, demo, calcule):
    cid = calcule()
    assert _avis(client, demo, cid, numero="C1", utile=True).json() == {"enregistre": True}
    assert _avis(client, demo, cid, numero="C1", utile=False, motif_code="deja_fait",
                 precision="Fait à 18 h, appeler le 0661 22 33 44").status_code == 200
    with new_session() as s:
        lignes = s.scalars(select(ConseilAvis).where(ConseilAvis.calcul_id == cid)).all()
    assert len(lignes) == 1 and lignes[0].utile is False and lignes[0].motif_code == "deja_fait"
    assert "0661" not in lignes[0].precision and "[numéro masqué]" in lignes[0].precision
    lu = client.get(f"/api/conseil/calculs/{cid}", headers=auth(demo(APC))).json()
    assert lu["avis"] == {"C1": {"utile": False, "motif_code": "deja_fait"}}


def test_pas_utile_sans_motif_refuse_et_motifs_proposes(client, demo, calcule):
    cid = calcule()
    res = _avis(client, demo, cid, numero="C2", utile=False)
    assert res.status_code == 422 and res.json()["detail_ar"] == "اختاروا سبب عدم فائدة هذه النصيحة."
    assert _avis(client, demo, cid, numero="C2", utile=False, motif_code="nimporte").status_code == 422
    motifs = client.get("/api/conseil/choix?langue=ar", headers=auth(demo(APC))).json()["motifs_pas_utile"]
    assert [m["code"] for m in motifs][:2] == ["deja_fait", "faux"] and motifs[0]["libelle"] == "تم بالفعل"


def test_seul_le_demandeur_et_conseil_existant(client, demo, calcule):
    cid = calcule()
    assert _avis(client, demo, cid, compte=PCF, numero="C1", utile=True).status_code == 404
    assert _avis(client, demo, cid, numero="C9", utile=True).status_code == 404
    assert _avis(client, demo, cid, numero="X1", utile=True).status_code == 422
    assert _avis(client, demo, cid, compte="citoyen.elkseur", numero="C1", utile=True).status_code == 403


def test_journal_et_statistiques_anonymes_exercice_a_part(client, demo, calcule, db):
    reel = calcule()
    # Lot 1 : le conseiller est muet pendant un exercice ; les conseils d'exercice déjà en base restent comptés à part.
    ex = calcule(type_code="C3")
    with new_session() as s:
        s.get(ConseilCalcul, ex).exercice = True
        s.commit()
    _avis(client, demo, reel, numero="C1", utile=True)
    _avis(client, demo, reel, numero="C2", utile=False, motif_code="pas_clair")
    _avis(client, demo, ex, numero="C1", utile=False, motif_code="faux")
    with new_session() as s:
        lignes = s.scalars(select(Journal).where(Journal.action == "CONSEIL_AVIS")).all()
    assert len(lignes) == 3
    for j in lignes:
        assert j.acteur_id is None and j.objet_id is None
        assert not ({"plan", "calcul", "compte", "user"} & set(j.details))
    assert sorted(j.details.get("exercice", False) for j in lignes) == [False, False, True]
    stats = client.get("/api/conseil/avis/statistiques", headers=auth(demo(APC))).json()
    assert stats["reel"]["total"] == 2 and stats["reel"]["utiles"] == 1 and stats["exercice"]["total"] == 1
    actions = {x["action"]: x for x in stats["reel"]["par_action"]}
    assert actions["verifier_terrain"]["motifs"] == {"Pas clair": 1}
    texte = str(stats)
    assert "elkseur" not in texte and "apc" not in texte.lower()
    assert client.get("/api/conseil/avis/statistiques", headers=auth(demo(PCF))).status_code == 403


def test_avis_impossible_avant_la_fin_du_calcul(client, demo, monkeypatch):
    monkeypatch.setattr(client_ia, "actif", lambda: True)
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.", False)
    cid = client.post(f"/api/conseil/plans/{pid}/conseils", headers=auth(demo(APC)), json={"cas": "oublis"}).json()["id"]
    assert _avis(client, demo, cid, numero="C1", utile=True).status_code == 404


def test_panneau_branche_dans_les_pages_et_textes_fr_ar():
    """Le panneau est dans la console du plan, les évacuations, le tableau du PCF, la rédaction et les rapports de
    levée ; ses textes existent en français et en arabe ; aucun bouton ne change le plan (seulement des liens)."""
    pages = {
        "presentation/pro/pages/PlanConsolePage.tsx": ["premiere_heure", "apres_levee"],
        "presentation/pro/pages/EvacuationsPage.tsx": ["evacuation"],
        "presentation/pro/pages/TableauSituationPage.tsx": ["point_situation"],
        "presentation/pro/pages/RedactionPage.tsx": ["planOrsecId"],
        "presentation/pro/pages/RapportsPage.tsx": ["apres_levee"],
    }
    for page, mots in pages.items():
        texte = (FRONT / page).read_text(encoding="utf-8")
        assert "<ConseilsIA" in texte, page
        for mot in mots:
            assert mot in texte, (page, mot)
    i18n = (FRONT / "application/i18n/suite6Conseil.ts").read_text(encoding="utf-8")
    fr, ar = i18n.split("export const CIA_AR")
    cles = lambda t: set(__import__("re").findall(r'"(cia\.[\w.]+)"', t))  # noqa: E731
    assert cles(fr) == cles(ar) and "cia.bandeau" in cles(fr)
    assert "Aide à la décision : c'est vous qui décidez." in fr
    composant = (FRONT / "presentation/pro/ConseilsIA.tsx").read_text(encoding="utf-8")
    assert "s6.exercice" in composant and "TexteDictable" in composant and "PREMIERS = 3" in composant
    api = (FRONT / "data/conseilApi.ts").read_text(encoding="utf-8")
    # Le panneau ne fait que demander, lire, arrêter et donner un avis.
    assert set(__import__("re").findall(r"/api/conseil/[\w/${}.-]+", api)) <= {
        "/api/conseil/choix", "/api/conseil/plans-orsec/${cible.planOrsecId}/conseils",
        "/api/conseil/plans/${cible.planId}/apres-exercice", "/api/conseil/plans/${cible.planId}/conseils",
        "/api/conseil/calculs/${id}", "/api/conseil/calculs/${id}/arreter", "/api/conseil/calculs/${id}/avis",
        "/api/conseil/calculs/${id}/flux"}
