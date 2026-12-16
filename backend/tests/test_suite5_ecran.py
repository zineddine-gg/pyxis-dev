"""Suite 5, tâche 34 : écran de l'analyse des photos (contrôles sur les sources du front, sans navigateur).

Le kit `tests-ecran/` (thème 8, tâche 36) vérifie l'écran dans un vrai navigateur.
"""

import re
from pathlib import Path

from app.modules.analyse_photo import referentiels as ref
from app.modules.analyse_photo.router import AnalysePhotoOut

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _src(chemin: str) -> str:
    return (FRONT / chemin).read_text(encoding="utf-8")


def _cles(source: str, nom: str) -> dict[str, str]:
    bloc = source.split(f"export const {nom}", 1)[1].split("\n};", 1)[0]
    return dict(re.findall(r'"(ap\.[^"]+)":\s*\n?\s*"((?:[^"\\]|\\.)*)"', bloc))


TEXTES = _src("application/i18n/analysePhoto.ts")
FR = _cles(TEXTES, "AP_FR")
AR = _cles(TEXTES, "AP_AR")
BLOC = _src("presentation/pro/AnalysePhotoBloc.tsx")


def test_tous_les_textes_en_francais_et_en_arabe():
    assert len(FR) > 80
    assert FR.keys() == AR.keys()
    assert all(AR[c].strip() and AR[c] != FR[c] for c in AR)
    assert "إعادة التأهيل" not in TEXTES
    assert "...AP_FR" in _src("application/i18n/index.ts") and "...AP_AR" in _src("application/i18n/index.ts")


def test_titre_et_mention_imposes():
    assert FR["ap.titre"] == "Ce que l'IA voit sur la photo"
    assert FR["ap.mention"] == "Aide à la vérification : à confirmer par la Protection civile"
    assert AnalysePhotoOut.model_fields["mention_fr"].default == FR["ap.mention"]
    assert AnalysePhotoOut.model_fields["mention_ar"].default == AR["ap.mention"]
    assert 't("ap.titre")' in BLOC and 't("ap.mention")' in BLOC


def test_libelles_pour_chaque_code_du_serveur():
    for code in ref.ELEMENTS:
        assert f"ap.el.{code}" in FR
    for liste, prefixe in ((ref.CONFIANCES, "conf"), (ref.PASSAGES, "passage"), (ref.DEGATS, "degats"),
                           (ref.QUALITES, "qualite")):
        for code in liste:
            assert f"ap.{prefixe}.{code}" in FR, code
    for code in ref.OUI_NON:
        assert f"ap.{code}" in FR
    for code in ref.AVIS:
        assert f"ap.avis.{code}" in FR
    for code in ref.MOTIFS_AVIS:
        assert f"ap.motif.{code}" in FR
    # Mêmes listes fermées côté écran que côté serveur.
    domaine = _src("domain/analysePhoto.ts")
    for code in (*ref.ELEMENTS, *ref.MOTIFS_AVIS):
        assert f'"{code}"' in domaine
    for code in ("injoignable", "modele_absent", "occupe", "trop_lent", "reponse_non_conforme", "image_illisible",
                 "photo_absente", "erreur_service", "interrompue"):
        assert f"ap.erreur.{code}" in FR


def test_bloc_sous_la_photo_de_la_fiche_sans_toucher_a_confirmer_ni_rejeter():
    page = _src("presentation/pro/pages/AlertesModulePage.tsx")
    photo = page.index('className="mvp-drawer__photo"')
    bloc = page.index("<AnalysePhotoBloc")
    assert photo < bloc
    # La page ne lit pas l'analyse : Confirmer et Rejeter ne dépendent jamais d'elle et ne sont jamais pré-remplis.
    assert "useAnalysePhoto" not in page and "analyse.resultat" not in page
    # Le bloc ne confirme et ne rejette jamais le signalement. Suite 7, tâche 49 : sa seule action sur le signalement
    # est la correction du type, au clic du PCO de la Protection civile.
    import re

    assert set(re.findall(r"signalementActions\s*\.\s*(\w+)", BLOC)) == {"corrigerType"}
    assert ".confirmer(" not in BLOC and ".rejeter(" not in BLOC
    assert "setGravite" not in BLOC and "setType" not in BLOC


def test_ordre_ecart_puis_elements_passage_danger_puis_reste_replie():
    resultat = BLOC.split("function Resultat", 1)[1].split("function Cause", 1)[0]
    ecart = resultat.index('"ap.ecart"')
    elements = resultat.index('"ap.elementsVus"')
    passage = resultat.index('"ap.passage"')
    danger = resultat.index('"ap.personnesDanger"')
    replie = resultat.index("<details")
    assert ecart < elements < passage < danger < replie
    for cle in ("ap.degats", "ap.qualite", "ap.description", "ap.personnesVisibles"):
        assert resultat.index(f'"{cle}"') > replie, cle
    assert "tone-warning" in resultat  # écart bien visible


def test_etats_en_cours_impossible_et_relancer():
    assert 't("ap.enAttente")' in BLOC and '"ap.echec"' in BLOC and 't("ap.relancer")' in BLOC
    assert "peut_relancer" in BLOC
    assert "vous pouvez confirmer ou rejeter sans attendre" in FR["ap.enAttente"]


def test_mise_a_jour_par_le_flux_en_direct():
    flux = _src("data/fluxNotifications.ts")
    assert 'nom === "analyse_photo"' in flux
    assert "annoncerAnalysePhoto" in _src("application/notifications.ts")
    assert "useAnalysePhotoEnDirect" in _src("application/analysePhoto.ts")


def test_avis_par_choix_predefinis_et_precision_dictee():
    avis = BLOC.split("function AvisPco", 1)[1]
    assert "AVIS.map" in avis and "MOTIFS_AVIS.map" in avis and "<select" in avis
    assert "<TexteDictable" in avis
    # Jamais de texte libre seul : la précision s'ajoute à un choix.
    assert "{avis && (" in avis
    assert "erreurAvis" in avis
    domaine = _src("domain/analysePhoto.ts")
    assert 'avis !== "juste" && !motif' in domaine and 'motif === "autre" && !precision.trim()' in domaine


def test_citoyen_informe_et_notice():
    page = _src("presentation/pages/signalements/MySignalementsPage.tsx")
    assert 't("ap.citoyen")' in page and "useAnalysePhotoActive" in page
    assert "IA" in FR["ap.citoyen"] and "nos serveurs" in FR["ap.citoyen"] and "Protection civile qui décide" in FR["ap.citoyen"]
    notice = _src("presentation/components/NoticeConfidentialite.tsx")
    assert "analyse_photo_active" in notice and 't("ap.notice")' in notice
    # Le citoyen ne lit jamais l'analyse elle-même.
    assert "analysePhotoApi" not in page and "useAnalysePhoto(" not in page


def test_aucune_annonce_d_authenticite_ni_d_identification():
    textes = " ".join(FR.values()).lower()
    for interdit in ("générée par ia", "photo vraie", "photo fausse", "authentique", "truquée", "âge", "sexe"):
        assert interdit not in textes, interdit
    assert "personne n'est visible sur la photo, pas qu'il n'y a personne sur place" in FR["ap.personnesNote"]
