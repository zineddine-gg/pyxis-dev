"""Suite 12, tâche 96 : guide d'utilisation dans l'application, rôle par rôle, en français et en arabe.

Lecture des fichiers seulement (pas de serveur) : page publique /guide, liens depuis l'accueil public, les espaces
citoyen et professionnel et le bas de chaque écran ; chaque texte du guide a sa version arabe ; chaque rôle de
l'application a sa partie ; captures nommées et listées dans les consignes de capture.
"""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend"
SRC = FRONT / "src"
GUIDE = SRC / "presentation" / "guide"
ARABE = re.compile(r"[\u0600-\u06FF]")


def _lire(chemin: Path) -> str:
    return chemin.read_text(encoding="utf-8")


def _contenu() -> str:
    return _lire(GUIDE / "guideContenu.ts")


def test_page_publique_et_route():
    assert 'export const GUIDE_PATH = "/guide";' in _lire(SRC / "config.ts")
    app = _lire(SRC / "App.tsx")
    assert '<Route path={GUIDE_PATH} element={<GuidePage />} />' in app
    assert 'page(CHARGER.landing, "GuidePage")' in app
    assert 'GuidePage } from "../guide/GuidePage"' in _lire(SRC / "presentation" / "espaces" / "landing.ts")
    # La page n'est sous aucun garde : elle se lit sans compte, comme les pages légales.
    route = app[app.index("<Route path={GUIDE_PATH}"):]
    assert "RequireAuth" not in route.split("\n")[0] and "RequirePermission" not in route.split("\n")[0]


def test_liens_vers_le_guide():
    assert "GUIDE_PATH" in _lire(SRC / "presentation" / "landing" / "sections" / "Header.jsx")
    assert "<LienGuide" in _lire(SRC / "presentation" / "pages" / "citizen" / "HomePage.tsx")
    accueil_pro = _lire(SRC / "presentation" / "pro" / "pages" / "HomePage.tsx")
    assert accueil_pro.count("<LienGuide role={user.role_code} />") == 2  # administrateur et chaîne ORSEC
    liens = _lire(SRC / "presentation" / "legal" / "LiensLegaux.tsx")
    assert "GUIDE_PATH" in liens and 's12.guide.lien' in liens


def test_chaque_role_de_l_application_a_sa_partie():
    roles_app = set(re.findall(r'\|\s*"([a-z_]+)"', _lire(SRC / "domain" / "auth.ts").split("export type Permission")[0]))
    assert {"citoyen", "agent_module", "responsable_module", "directeur_module", "president_apc", "wali", "ministre",
            "admin", "secretaire_general", "veille"} <= roles_app
    parties = dict(re.findall(r'^\s+([a-z_]+): "([a-z]+)",$', _lire(GUIDE / "partiesGuide.ts"), re.M))
    # Seul le compte sans rôle n'a pas de partie (il attend sa désignation).
    assert set(parties) == roles_app - {"sans_role"}
    ids = re.findall(r'^\s{4}id: "([a-z]+)",$', _contenu(), re.M)
    assert set(parties.values()) == set(ids) and len(ids) == len(set(ids))
    # Chaque rôle du guide liste les rôles de l'application qu'il couvre, en accord avec partiesGuide.ts.
    for code, partie in parties.items():
        bloc = _contenu().split(f'id: "{partie}",')[1].split("etapes:")[0]
        assert f'"{code}"' in bloc, (code, partie)


def test_chaque_texte_a_sa_version_arabe():
    contenu = _contenu()
    paires = re.findall(r'tx\(\s*"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)",?\s*\)', contenu)
    assert len(paires) >= 250
    assert contenu.count("tx(") - 1 == len(paires)  # la définition de tx elle-même
    sans_arabe = [fr for fr, ar in paires if not ARABE.search(ar) and fr not in ("ORSEC", "PCO", "PCF")]
    assert sans_arabe == []
    captures = re.findall(r'cap\("([a-z0-9-]+)",\s*"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"\)', contenu)
    assert captures and all(ARABE.search(ar) for _, _, ar in captures)
    page = _lire(GUIDE / "GuidePage.tsx")
    libelles = re.findall(r'\{ fr: "((?:[^"\\]|\\.)*)", ar: "((?:[^"\\]|\\.)*)" \}', page)
    assert libelles and all(ARABE.search(ar) for _, ar in libelles)


def test_cles_des_liens_en_francais_et_en_arabe():
    source = _lire(SRC / "application" / "i18n" / "suite12Guide.ts")
    fr = dict(re.findall(r'"(s12\.guide\.[a-zA-Z.]+)": "([^"]+)"', source.split("S12G_AR")[0]))
    ar = dict(re.findall(r'"(s12\.guide\.[a-zA-Z.]+)": "([^"]+)"', source.split("S12G_AR")[1]))
    assert fr and set(fr) == set(ar) and all(ARABE.search(v) for v in ar.values())
    index = _lire(SRC / "application" / "i18n" / "index.ts")
    assert "...S12G_FR" in index and "...S12G_AR" in index
    utilisees = set()
    for f in ("LienGuide.tsx",):
        utilisees |= set(re.findall(r'"(s12\.guide\.[a-zA-Z.]+)"', _lire(GUIDE / f)))
    utilisees |= set(re.findall(r'"(s12\.guide\.[a-zA-Z.]+)"', _lire(SRC / "presentation" / "legal" / "LiensLegaux.tsx")))
    assert utilisees and utilisees <= set(fr)


def test_regles_cadm_respectees_dans_le_guide():
    contenu = _contenu()
    assert "18-07" not in contenu  # loi remplacée par la loi 25-11
    assert "25-11" in contenu
    # Les modules ne se choisissent jamais : tous les modules mobilisés sont prévenus d'office.
    assert "prévenus d'office" in contenu and "ne se choisissent pas" in contenu
    # L'IA ne décide rien.
    assert "Aucun conseil n'est appliqué tout seul" in contenu


def test_captures_nommees_et_listees_dans_les_consignes():
    noms = re.findall(r'cap\("([a-z0-9-]+)"', _contenu())
    assert len(noms) == len(set(noms)) >= 25
    consignes = _lire(RACINE / "taches" / "SUITE12-96_CAPTURES.md")
    manquantes = [n for n in noms if f"{n}.png" not in consignes]
    assert manquantes == []
    # Les captures sont hors de public/guide/, qui cacherait la page /guide derrière un dossier.
    assert "/captures-guide/" in _contenu() and not (FRONT / "public" / "guide").exists()
    for png in (FRONT / "public" / "captures-guide").glob("*.png"):
        assert png.stem in noms, png.name
        assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", png.name
