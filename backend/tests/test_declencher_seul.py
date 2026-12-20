"""20/12 (décision de Zineddine du 19/12) : le P/APC et le wali (ou leur représentant) déclenchent un plan SEUL, sans
demande du PCF, depuis le bouton « Déclencher un plan » (fenêtre en 3 étapes). Le serveur ne change pas : on vérifie
qu'il fait ce que l'écran attend, puis que l'écran respecte les règles (modules jamais choisis, rien de pré-choisi)."""

from pathlib import Path

from tests.conftest import EVAC_DECL, auth

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"
BOUTON = FRONT / "presentation" / "pro" / "declencherPlan.tsx"
FENETRE = FRONT / "presentation" / "pro" / "fenetreDecision.tsx"


def _declencher(client, token, type_code, **extra):
    corps = {"type_code": type_code, "motif": "Déclenchement direct d'essai.", "gravite": "normale", **extra}
    return client.post("/api/plans", headers=auth(token), json=corps)


# ------------------------------------------------------------------ serveur


def test_papc_declenche_seul_sans_demande(client, demo):
    r = _declencher(client, demo("apc.elkseur"), "C3")
    assert r.status_code == 201, r.text
    assert r.json()["exercice"] is False
    assert client.get("/api/demandes", headers=auth(demo("apc.elkseur"))).json() == []


def test_wali_declenche_seul(client, demo):
    r = _declencher(client, demo("wali"), "C3")
    assert r.status_code == 201, r.text
    assert r.json()["niveau"] == "wilaya"


def test_zone_obligatoire_pour_les_types_a_evacuer(client, demo):
    apc = demo("apc.elkseur")
    assert _declencher(client, apc, "C1").status_code == 422
    assert _declencher(client, apc, "C1", evacuation=EVAC_DECL).status_code == 201


def test_meme_type_deux_fois_409(client, demo):
    apc = demo("apc.elkseur")
    assert _declencher(client, apc, "C3").status_code == 201
    assert _declencher(client, apc, "C3").status_code == 409
    # Un autre type passe : un plan par type et par territoire.
    assert _declencher(client, apc, "C7").status_code == 201


def test_motif_trop_court_refuse(client, demo):
    r = client.post("/api/plans", headers=auth(demo("apc.elkseur")), json={"type_code": "C3", "motif": "abc"})
    assert r.status_code in (400, 422)


def test_seules_les_autorites_declenchent(client, demo):
    for compte in ("sg.elkseur", "pcf.elkseur", "resp.m1.elkseur", "citoyen.elkseur"):
        assert _declencher(client, demo(compte), "C3").status_code == 403, compte


def test_listes_et_zone_proposee_pour_le_bouton(client, demo):
    apc = demo("apc.elkseur")
    # Étape ③ : modules du type, même sans évacuation (C3).
    options = client.get("/api/plans/evacuation-au-declenchement/options", headers=auth(apc), params={"type_code": "C3"})
    assert options.status_code == 200, options.text
    assert options.json()["modules"]
    # Étape ② : zone proposée autour du centre du territoire (sans demande).
    zone = client.get("/api/zone-evacuation/declenchement", headers=auth(apc), params={"type_code": "C1"})
    assert zone.status_code == 200, zone.text
    # Un PCF n'a pas ces listes.
    pcf = demo("pcf.elkseur")
    assert client.get("/api/zone-evacuation/declenchement", headers=auth(pcf), params={"type_code": "C1"}).status_code == 403


# ------------------------------------------------------------------ écran


def test_bouton_sur_accueil_plans_reels_et_console():
    pages = FRONT / "presentation" / "pro" / "pages"
    for nom in ("HomePage.tsx", "PlansListePage.tsx", "PlanConsolePage.tsx"):
        assert "<BoutonDeclencherPlan" in (pages / nom).read_text(encoding="utf-8"), nom
    # « Plans réels » seulement, pas « Plans d'exercice ».
    assert "{!exercice && <BoutonDeclencherPlan />}" in (pages / "PlansListePage.tsx").read_text(encoding="utf-8")


def test_bouton_reserve_au_papc_et_au_wali():
    texte = BOUTON.read_text(encoding="utf-8")
    assert 'can(user, "plan:declencher")' in texte
    assert "president_apc" in texte and "wali" in texte
    assert "ministre" not in texte


def test_rien_de_choisi_d_avance_et_modules_jamais_choisis():
    bouton = BOUTON.read_text(encoding="utf-8")
    fenetre = FENETRE.read_text(encoding="utf-8")
    assert 'useState("")' in bouton  # type : aucun pré-choisi
    assert 'useState<GravitePlan | "">("")' in fenetre  # gravité : aucune pré-choisie
    assert "exercice={false}" in bouton  # toujours un plan réel
    assert "planActions.declencher(type, motif, false" in bouton
    assert "modules_numeros" not in bouton and "modules_numeros" not in fenetre


def test_textes_fr_et_ar():
    import re

    texte = (FRONT / "application" / "i18n" / "declencherSeul.ts").read_text(encoding="utf-8")
    fr, ar = texte.split("export const DPS_AR")
    cles_fr = set(re.findall(r'"(dps\.[^"]+)"', fr))
    cles_ar = set(re.findall(r'"(dps\.[^"]+)"', ar))
    assert cles_fr and cles_fr == cles_ar
    utilisees = set(re.findall(r'"(dps\.[^"]+)"', BOUTON.read_text(encoding="utf-8") + FENETRE.read_text(encoding="utf-8")))
    assert utilisees <= cles_fr
    index = (FRONT / "application" / "i18n" / "index.ts").read_text(encoding="utf-8")
    assert "...DPS_FR" in index and "...DPS_AR" in index
