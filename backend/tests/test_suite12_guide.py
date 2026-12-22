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


def _comptes() -> str:
    """Fiches des comptes sans module (autorités, secrétaire général, citoyen…)."""
    return _lire(GUIDE / "comptesContenu.ts")


def _contenu() -> str:
    return _lire(GUIDE / "guideContenu.ts") + _comptes()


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
    assert accueil_pro.count("<LienGuide role={user.role_code} module={user.module_numero} />") == 2  # administrateur et chaîne ORSEC
    liens = _lire(SRC / "presentation" / "legal" / "LiensLegaux.tsx")
    assert "GUIDE_PATH" in liens and 's12.guide.lien' in liens


def test_chaque_role_de_l_application_a_sa_partie():
    roles_app = set(re.findall(r'\|\s*"([a-z_]+)"', _lire(SRC / "domain" / "auth.ts").split("export type Permission")[0]))
    assert {"citoyen", "agent_module", "responsable_module", "directeur_module", "president_apc", "wali", "ministre",
            "admin", "secretaire_general", "veille"} <= roles_app
    parties = dict(re.findall(r'^\s+([a-z_]+): "([a-z]+)",$', _lire(GUIDE / "partiesGuide.ts"), re.M))
    # Seul le compte sans rôle n'a pas de partie (il attend sa désignation).
    assert set(parties) == roles_app - {"sans_role"}
    # Agent, PCO et PCF : une fiche par module. Le représentant n'est pas un rôle de compte : c'est une délégation.
    ids = re.findall(r'^\s{4}id: "([a-z]+)",$', _comptes(), re.M)
    assert set(parties.values()) == (set(ids) - {"representant"}) | {"agent", "pco", "pcf"} and len(ids) == len(set(ids))
    # Chaque rôle du guide liste les rôles de l'application qu'il couvre, en accord avec partiesGuide.ts.
    for code, partie in parties.items():
        if partie in ("agent", "pco", "pcf"):
            continue
        bloc = _comptes().split(f'id: "{partie}",')[1].split("etapes:")[0]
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
    for fichier in ("GuidePage.tsx", "ChoixDuGuide.tsx", "FicheModule.tsx", "elements.tsx"):
        libelles = re.findall(r'\{ fr: "((?:[^"\\]|\\.)*)", ar: "((?:[^"\\]|\\.)*)" \}', _lire(GUIDE / fichier))
        assert libelles and all(ARABE.search(ar) for _, ar in libelles), fichier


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


def test_captures_des_comptes_presentes():
    noms = re.findall(r'cap\("([a-z0-9-]+)"', _comptes())
    assert len(noms) == len(set(noms)) >= 40
    # Ni cadre vide, ni image oubliée ; hors de public/guide/, qui cacherait la page /guide derrière un dossier.
    dossier = FRONT / "public" / "captures-guide"
    assert "/captures-guide/comptes/connexion.webp" in _contenu() and not (FRONT / "public" / "guide").exists()
    assert {p.stem for p in (dossier / "comptes").iterdir()} == set(noms) | {"connexion"}
    assert {p.name for p in dossier.iterdir()} == {"comptes"} | {f"m{n}" for n in range(1, 14)}
    for p in (dossier / "comptes").iterdir():
        assert p.suffix == ".webp" and p.read_bytes()[8:12] == b"WEBP", p.name


# ------------------------------------------------------------------ EQ02-484 : fiches des 13 modules


FICHES = sorted((GUIDE / "modules").glob("m[0-9][0-9].ts"))
CHAINE = r'"((?:[^"\\]|\\.)*)"'


COMMUNS = GUIDE / "modules" / "communs.ts"


def _captures(texte: str) -> list[str]:
    return [nom for nom, _, _ in re.findall(rf'cap\(\s*"([a-z0-9-]+)",\s*{CHAINE},\s*{CHAINE},?\s*\)', texte)]


def test_fiches_des_modules_branchees():
    assert [f.stem for f in FICHES] == [f"m{n:02d}" for n in range(1, 14)]
    index = _lire(GUIDE / "modules" / "index.ts")
    for n, f in enumerate(FICHES, start=1):
        assert f'{n}: () => import("./{f.stem}").then((m) => m.MODULE_{n})' in index
        texte = _lire(f)
        assert f"numero: {n}," in texte
        for role in ("agent", "pco", "pcf"):
            assert len(re.findall(rf"^    {role}: \{{$", texte, re.M)) == 1, (f.name, role)
        # Module 1 : fiches entières ; modules 2 à 13 : étapes communes (communs.ts) et étapes propres au module.
        entier = _lire(COMMUNS) if n > 1 else texte
        for moment in ("avant", "alerte", "plan", "apres"):
            assert len(re.findall(rf"\b{moment}: \[", entier)) >= 3, (f.name, moment)
        assert texte.count("limites: [") == 3


def test_fiches_des_modules_en_francais_et_en_arabe():
    for f in [*FICHES, COMMUNS]:
        texte = _lire(f)
        paires = re.findall(rf"\btx\(\s*{CHAINE},\s*{CHAINE},?\s*\)", texte)
        assert len(paires) == len(re.findall(r"\btx\(", texte)) and len(paires) >= 10, f.name
        assert [fr for fr, ar in paires if not ARABE.search(ar)] == [], f.name


def test_captures_des_modules_presentes():
    communes = _captures(_lire(COMMUNS))
    assert len(communes) == len(set(communes)) >= 15
    for n, f in enumerate(FICHES, start=1):
        dossier = FRONT / "public" / "captures-guide" / f"m{n}"
        texte = _lire(f)
        propres = _captures(texte)
        assert len(propres) == len(set(propres)) == len(re.findall(r"\bcap\(", texte)), f.name
        # Ni cadre vide, ni image oubliée.
        assert {p.stem for p in dossier.iterdir()} == set(propres) | (set(communes) if n > 1 else set()), f.name
        for p in dossier.iterdir():
            assert p.suffix == ".webp" and p.read_bytes()[8:12] == b"WEBP", p.name


def test_demandes_de_la_protection_civile_du_referentiel():
    """Ce que la Protection civile peut demander à un module vient mot pour mot du référentiel de l'application."""
    referentiel = _lire(RACINE / "backend" / "app" / "modules" / "exercices" / "attendus.py")
    for f in FICHES[1:]:
        texte = _lire(f)
        bloc = texte[texte.index("demandes: ["):]
        libelles = [fr for fr, _ in re.findall(rf"tx\(\s*{CHAINE},\s*{CHAINE},?\s*\)", bloc[:bloc.index("\n  ]")])]
        assert libelles and [x for x in libelles if x not in referentiel] == [], f.name


def test_fiches_du_guide_respectent_les_regles():
    for f in [*FICHES, COMMUNS, GUIDE / "guideContenu.ts", GUIDE / "comptesContenu.ts"]:
        texte = _lire(f)
        assert "18-07" not in texte
        # L'évacuation est décidée par l'autorité seule ; le point de situation est envoyé par le PCO.
        assert "propose une évacuation" not in texte and "propose aussi les évacuations" not in texte, f.name
        assert not re.search(r"\b0[5-7]\d{8}\b", texte), f.name
    # Décret 19-59, art. 43 : le président de l'APC et le wali désignent les directeurs, jamais le secrétaire général.
    assert "Vous ne désignez pas les directeurs : c'est le président de l'APC ou le wali" in _comptes()
