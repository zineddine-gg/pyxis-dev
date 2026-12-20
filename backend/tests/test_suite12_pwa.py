"""Suite 12, tâche 91 : CADM installable sur le téléphone (PWA, « Ajouter à l'écran d'accueil »).

Lecture des fichiers seulement (pas de serveur) : manifeste, icônes, balises Android et iPhone, service worker qui ne
garde jamais l'API (aucune alerte périmée), bandeau « Installer l'appli » en français et en arabe.
"""

import json
import re
import struct
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend"
PUBLIC = FRONT / "public"
SRC = FRONT / "src"
ARABE = re.compile(r"[\u0600-\u06FF]")


def _lire(chemin: Path) -> str:
    return chemin.read_text(encoding="utf-8")


def _taille_png(chemin: Path) -> tuple[int, int]:
    donnees = chemin.read_bytes()[:24]
    assert donnees[:8] == b"\x89PNG\r\n\x1a\n", chemin
    return struct.unpack(">II", donnees[16:24])


def _manifeste() -> dict:
    return json.loads(_lire(PUBLIC / "manifest.webmanifest"))


def test_manifeste_installable():
    m = _manifeste()
    assert m["name"].startswith("CADM") and m["short_name"] == "CADM"
    assert m["display"] == "standalone"
    assert m["id"] == "/" and m["scope"] == "/" and m["start_url"] == "/"
    assert m["background_color"] and m["theme_color"]
    meta = re.search(r'<meta name="theme-color" content="([^"]+)"', _lire(FRONT / "index.html"))
    assert meta and meta.group(1).lower() == m["theme_color"].lower()


def test_icones_declarees_existent_a_la_bonne_taille():
    m = _manifeste()
    vues = set()
    for icone in m["icons"]:
        chemin = PUBLIC / icone["src"].lstrip("/")
        largeur, hauteur = (int(x) for x in icone["sizes"].split("x"))
        assert _taille_png(chemin) == (largeur, hauteur), icone["src"]
        assert icone["purpose"] in {"any", "maskable"}  # « any maskable » : logo rogné sur Android
        vues.add((icone["purpose"], largeur))
    assert {("any", 192), ("any", 512), ("maskable", 192), ("maskable", 512)} <= vues


def test_raccourcis_vers_des_ecrans_de_l_application():
    config = _lire(SRC / "config.ts")
    app = _lire(SRC / "App.tsx")
    urls = {r["url"] for r in _manifeste()["shortcuts"]}
    assert urls == {"/alerts", "/signaler", "/pro"}
    assert 'SUBMIT_REPORT_PATH = "/signaler"' in config
    assert 'path="/alerts"' in app and 'path="/pro"' in app


def test_balises_android_et_iphone():
    html = _lire(FRONT / "index.html")
    assert '<link rel="manifest" href="/manifest.webmanifest" />' in html
    icone = re.search(r'<link rel="apple-touch-icon" sizes="180x180" href="([^"]+)"', html)
    assert icone and _taille_png(PUBLIC / icone.group(1).lstrip("/")) == (180, 180)
    for balise in ('name="apple-mobile-web-app-capable" content="yes"', 'name="mobile-web-app-capable" content="yes"',
                   'name="apple-mobile-web-app-title" content="CADM"'):
        assert balise in html, balise


def test_service_worker_garde_l_enveloppe_jamais_l_api():
    sw = _lire(PUBLIC / "sw.js")
    assert 'const CACHE = "cadm-app-v2";' in sw
    enveloppe = re.search(r"const ENVELOPPE = \[(.*?)\];", sw, re.S)
    assert enveloppe
    for url in re.findall(r'"([^"]+)"', enveloppe.group(1)):
        assert url == "/" or (PUBLIC / url.lstrip("/")).is_file(), url
        assert not url.startswith("/api")
    # Réseau d'abord ; API, envois (POST…) et autres sites jamais interceptés ni gardés.
    assert 'requete.method !== "GET"' in sw and 'url.pathname.startsWith("/api/")' in sw
    assert sw.index("fetch(requete)") < sw.index("caches.match(")
    # Anciennes copies effacées à l'activation.
    assert "caches.delete(cle)" in sw
    assert "'/sw.js'" in _lire(SRC / "main.tsx")


def test_bandeau_installer_en_francais_et_en_arabe():
    texte = _lire(SRC / "application" / "i18n" / "suite12Pwa.ts")
    blocs = {nom: dict(re.findall(r'^\s*"([^"]+)":\s*"((?:[^"\\]|\\.)*)",$', bloc, re.M))
             for nom, bloc in re.findall(r"export const (S12P_\w+): Record<string, string> = \{(.*?)\n\};", texte, re.S)}
    fr, ar = blocs["S12P_FR"], blocs["S12P_AR"]
    assert fr.keys() == ar.keys() and len(fr) >= 6
    assert all(ARABE.search(v) for v in ar.values())
    index = _lire(SRC / "application" / "i18n" / "index.ts")
    assert "...S12P_FR, ...LEG_FR" in index and "...S12P_AR, ...LEG_AR" in index
    bandeau = _lire(SRC / "presentation" / "components" / "BandeauInstallation.tsx")
    for cle in fr:
        assert f'"{cle}"' in bandeau, cle
    assert "<BandeauInstallation />" in _lire(SRC / "App.tsx")


def test_bandeau_seulement_si_l_installation_est_possible():
    code = _lire(SRC / "application" / "installation.ts")
    assert "beforeinstallprompt" in code and "appinstalled" in code
    assert "window.isSecureContext" in code  # HTTPS ou localhost, sinon rien n'est proposé
    assert "(display-mode: standalone)" in code and ".standalone" in code  # déjà installée : rien
    assert 'CLE_BANDEAU_FERME = "cadm-installer-masque"' in code
    # Écouté dès le départ : l'événement du navigateur peut arriver avant l'écran React.
    main = _lire(SRC / "main.tsx")
    assert main.index("import './application/installation'") < main.index("createRoot(")
