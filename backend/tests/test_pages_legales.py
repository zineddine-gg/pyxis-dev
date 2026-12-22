"""Tâche 61 : pages légales (mentions légales, politique de confidentialité, conditions d'utilisation, cookies).

Réglages de l'administrateur repris par les pages (jamais écrits dans le code), lien en bas de chaque écran, textes en
français et en arabe, et garde-fous pour que les pages restent vraies : chaque article cité existe dans la loi
n° 25-11 (texte consolidé), aucun cookie n'est posé, chaque clé gardée dans le navigateur est décrite, la phrase sur les polices de
Google suit le code."""

import json
import re
import sys
from pathlib import Path

from sqlalchemy import select

from app.modules.journal.models import Journal
from tests.conftest import auth, login, register

ADMIN = ("admin@test.dz", "Test-Admin-2026!")
RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend" / "src"
CHAMPS = ("editeur_application", "responsable_publication", "hebergeur", "numero_declaration_anpdp")


def _src(chemin: str) -> str:
    return (FRONT / chemin).read_text(encoding="utf-8")


def _textes() -> tuple[dict[str, str], dict[str, str]]:
    source = _src("application/i18n/pagesLegales.ts")
    fr, ar = source.split("export const LEG_AR")

    def lire(bloc: str) -> dict[str, str]:
        return dict(re.findall(r'^\s*"([^"]+)":\s*\n?\s*"((?:[^"\\]|\\.)*)"', bloc, re.M))

    return lire(fr), lire(ar)


# ---------------------------------------------------------------------- réglages (API)


def test_les_champs_legaux_sont_vides_par_defaut_et_reglables_par_l_administrateur_seul(client, db):
    notice = client.get("/api/confidentialite").json()
    assert all(notice[c] is None for c in CHAMPS)

    admin = login(client, *ADMIN)
    valeurs = {
        "editeur_application": "Éditeur d'essai", "responsable_publication": "Directeur d'essai",
        "hebergeur": "Hébergeur d'essai", "numero_declaration_anpdp": "ESSAI-0000",
    }
    res = client.patch("/api/admin/parametres", headers=auth(admin), json=valeurs)
    assert res.status_code == 200, res.text
    notice = client.get("/api/confidentialite").json()
    assert {c: notice[c] for c in CHAMPS} == valeurs
    assert {c: client.get("/api/admin/parametres", headers=auth(admin)).json()[c] for c in CHAMPS} == valeurs

    # Le journal note le changement, pas le texte.
    ligne = db.scalars(select(Journal).where(Journal.action == "PARAMETRES_MODIFIES")).all()[-1]
    assert all(v not in json.dumps(ligne.details, ensure_ascii=False) for v in valeurs.values())
    assert all(ligne.details["changements"][c] == "modifié" for c in CHAMPS)

    # Vidé : retour à « à renseigner par l'administrateur » ; trop long refusé ; citoyen refusé.
    client.patch("/api/admin/parametres", headers=auth(admin), json={"hebergeur": "   "})
    assert client.get("/api/confidentialite").json()["hebergeur"] is None
    assert client.patch("/api/admin/parametres", headers=auth(admin),
                        json={"numero_declaration_anpdp": "x" * 101}).status_code == 422
    assert client.patch("/api/admin/parametres", headers=auth(admin),
                        json={"editeur_application": "x" * 201}).status_code == 422
    register(client, "leila@test.dz")
    citoyen = login(client, "leila@test.dz", "MotDePasse1")
    assert client.patch("/api/admin/parametres", headers=auth(citoyen),
                        json={"hebergeur": "Autre"}).status_code == 403


def test_la_colonne_est_ajoutee_aux_bases_existantes():
    from app.core.database import _ADDED_COLUMNS

    assert set(CHAMPS) <= set(_ADDED_COLUMNS["parametres"])


def test_la_verification_du_serveur_signale_les_champs_legaux_vides(db):
    sys.path.insert(0, str(RACINE / "backend" / "scripts"))
    import verifier_serveur as vs

    bilan = vs.Bilan()
    vs.controler_pages_legales(db, bilan)
    etat, sujet, detail = bilan.lignes[-1]
    assert (etat, sujet) == (vs.ATTENTION, "Pages légales")
    assert "hébergeur" in detail and "numéro de déclaration" in detail and "éditeur" in detail

    from app.modules.plans.repository import PlanRepository

    params = PlanRepository(db).parametres()
    for champ in vs.CHAMPS_LEGAUX:
        setattr(params, champ, "renseigné")
    db.flush()
    bilan = vs.Bilan()
    vs.controler_pages_legales(db, bilan)
    assert bilan.lignes[-1][0] == vs.OK and not bilan.echecs


# ---------------------------------------------------------------------- écrans


def test_les_quatre_pages_sont_publiques_et_liees_en_bas_de_chaque_ecran():
    config = _src("config.ts")
    for chemin in ('"/mentions-legales"', '"/confidentialite"', '"/conditions-utilisation"', '"/cookies"'):
        assert chemin in config
    app = _src("App.tsx")
    for page in ("MentionsLegalesPage", "ConfidentialitePage", "ConditionsPage", "CookiesPage"):
        assert f"element={{<{page} />}}" in app
        # Publique : hors des gardes et des espaces qui demandent un compte.
        assert f"<RequireAuth><{page}" not in app
    for ecran in ("presentation/layouts/AppShell.tsx", "presentation/pages/auth/AuthLayout.tsx",
                  "presentation/pages/auth/AccessDeniedPage.tsx", "presentation/pages/auth/CompteEnAttentePage.tsx",
                  "presentation/landing/sections/Footer.jsx", "presentation/legal/PagesLegales.tsx"):
        assert "<LiensLegaux" in _src(ecran), ecran
    # Les pages des espaces citoyen, pro et administrateur passent toutes par AppShell ; la connexion par AuthLayout.
    assert "<AppShell" in _src("presentation/layouts/CitizenLayout.tsx")
    assert "<AppShell" in _src("presentation/pro/ProLayout.tsx")
    for page in ("LoginPage", "RegisterPage", "ForgotPasswordPage", "RespLoginPage", "AdminLoginPage"):
        assert "<AuthLayout" in _src(f"presentation/pages/auth/{page}.tsx")


def test_les_valeurs_de_l_installation_viennent_des_reglages_jamais_du_code():
    pages = _src("presentation/legal/PagesLegales.tsx")
    for champ in CHAMPS:
        assert f"{champ}" in pages
    assert "s4.notice.aRenseigner" in pages and "confidentialiteApi.notice()" in pages
    assert "<NoticeConfidentialite />" in pages
    reglages = _src("presentation/pro/pages/AdminPages.tsx")
    for champ in CHAMPS:
        assert f'"{champ}"' in reglages
    fr, ar = _textes()
    tout = " ".join(fr.values()) + " ".join(ar.values())
    # Ni adresse électronique, ni site, ni numéro de téléphone inventés (seul le 14 déjà affiché par l'accueil).
    assert not re.search(r"[\w.-]+@[\w.-]+", tout)
    assert set(re.findall(r"[\w.-]+\.(?:dz|com|org|net)\b", tout)) <= {"fonts.googleapis.com"}
    assert set(re.findall(r"\d{3,}", tout)) <= {"2019", "2024", "2025"}
    assert "appelez la Protection civile au" in _src("presentation/landing/landingCopy.js")


def test_chaque_texte_existe_en_francais_et_en_arabe_et_chaque_cle_utilisee_existe():
    fr, ar = _textes()
    assert fr and set(fr) == set(ar)
    assert all(v.strip() for v in ar.values())
    utilisees: set[str] = set()
    for fichier in ("presentation/legal/PagesLegales.tsx", "presentation/legal/LiensLegaux.tsx",
                    "presentation/legal/liste.ts", "presentation/pro/pages/AdminPages.tsx"):
        utilisees |= set(re.findall(r'"(leg\.[a-zA-Z.]+)"', _src(fichier)))
    assert utilisees and utilisees <= set(fr), utilisees - set(fr)
    index = _src("application/i18n/index.ts")
    assert re.search(r"\.\.\.LEG_FR\b", index) and re.search(r"\.\.\.LEG_AR\b", index)


def test_chaque_article_cite_existe_dans_la_loi_25_11_et_les_dates_dans_les_textes():
    # Suite 10 : texte consolidé (loi modifiée et complétée par la loi 25-11), celui de l'assistant.
    loi = (RACINE / "backend" / "app" / "modules" / "assistant_ia" / "textes_officiels" / "Loi_25-11.txt").read_text(
        encoding="utf-8")
    fr, ar = _textes()
    cites = set(re.findall(r"art\. (\d+)", " ".join(fr.values())))
    assert cites >= {"8", "25", "35", "38", "44"}
    assert not cites & {"10", "11"}  # abrogés par la loi 25-11 (art. 7)
    for n in cites:
        assert re.search(rf"Art\. {n}\. —", loi), n
    # Les mêmes articles sont cités en arabe.
    assert cites == set(re.findall(r"المادة (\d+)", " ".join(ar.values())))
    # Ce que les pages disent de ces articles.
    assert "dans un délai de dix (10) jours" in loi  # art. 35
    assert "4° de recevoir les réclamations, les recours et les plaintes" in loi  # art. 25
    assert "que sur autorisation de l’autorité nationale" in loi  # art. 44
    textes = RACINE / "references" / "textes"
    assert "2 février 2019" in (textes / "decret_19-59.txt").read_text(encoding="utf-8")
    assert "26 février 2024" in (textes / "loi_24-04.txt").read_text(encoding="utf-8")


def test_aucun_cookie_n_est_pose():
    for dossier, motifs in ((FRONT, ("document.cookie", "js-cookie")),
                            (RACINE / "backend" / "app", ("set_cookie", ".cookies[", "Set-Cookie"))):
        for fichier in dossier.rglob("*"):
            if fichier.suffix in {".ts", ".tsx", ".js", ".jsx", ".py"}:
                texte = fichier.read_text(encoding="utf-8")
                assert not any(m in texte for m in motifs), fichier
    assert "add_header Set-Cookie" not in (RACINE / "deploiement" / "nginx-cadm.conf").read_text(encoding="utf-8")


# Chaque clé « cadm-… » du code et l'élément de la page « Cookies » qui la décrit. Une clé nouvelle fait échouer ce
# test : il faut alors la décrire sur la page (ou l'ajouter aux noms qui ne sont pas du stockage).
STOCKAGE_DECRIT = {
    "cadm-token": "leg.k.jeton",
    "cadm-lang": "leg.k.reglages",
    "cadm-theme": "leg.k.reglages",
    "cadm-sidebar-collapsed": "leg.k.reglages",
    "cadm-resp-sidebar-collapsed": "leg.k.reglages",
    "cadm-admin-sidebar-collapsed": "leg.k.reglages",
    "cadm-alerte-son": "leg.k.reglages",
    "cadm-dictee-langue": "leg.k.reglages",
    "cadm-installer-masque": "leg.k.reglages",  # suite 12, tâche 91 (bandeau « Installer l'appli »)
    "cadm-ma-commune": "leg.k.commune",
    "cadm-brouillon-signalement": "leg.k.brouillon",  # suite 10, tâche 74
    "cadm-signalements": "leg.k.fileSignalements",  # suite 11, tâche 86 (IndexedDB)
    "cadm-accord-position-zones": "leg.k.position",
    "cadm-alerte-vue-": "leg.k.notif",
    "cadm-suivi-file-": "leg.k.agent",
    "cadm-hl:": "leg.k.agent",
}
PAS_DU_STOCKAGE = {"cadm-zone-interdite", "cadm-assistant-", "cadm-"}  # étiquettes de notification, nom de fichier


def test_chaque_cle_gardee_dans_le_navigateur_est_decrite_sur_la_page_cookies():
    trouvees: set[str] = set()
    for fichier in FRONT.rglob("*"):
        if fichier.suffix in {".ts", ".tsx", ".js", ".jsx"}:
            trouvees |= set(re.findall(r"[\"`](cadm-[a-zA-Z0-9:_-]*)", fichier.read_text(encoding="utf-8")))
    trouvees = {c for c in trouvees if not c.startswith("cadm-ia-logo")}  # classes CSS
    assert trouvees - PAS_DU_STOCKAGE == set(STOCKAGE_DECRIT)
    pages = _src("presentation/legal/PagesLegales.tsx")
    for cle in set(STOCKAGE_DECRIT.values()) | {"leg.k.copie"}:
        assert f'"{cle}"' in pages
    assert (RACINE / "frontend" / "public" / "sw.js").is_file()  # copie des pages pour le hors ligne


def test_la_phrase_sur_les_polices_de_google_suit_le_code():
    import_google = any("fonts.googleapis.com" in f.read_text(encoding="utf-8")
                        for f in FRONT.rglob("*.css")) or "fonts.googleapis.com" in (
        RACINE / "frontend" / "index.html").read_text(encoding="utf-8")
    drapeau = "export const POLICES_GOOGLE = true;" in _src("presentation/legal/ressourcesExternes.ts")
    assert drapeau == import_google
    assert "POLICES_GOOGLE && " in _src("presentation/legal/PagesLegales.tsx")
