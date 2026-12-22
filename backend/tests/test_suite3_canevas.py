"""Suite 3, tâche 20 : document du plan ORSEC selon le canevas 2022 (references/canevas/).

- Les textes fixes copiés dans frontend/src/domain/canevas.json se retrouvent mot pour mot dans le canevas du niveau.
- Le plan des pages (frontend/src/domain/canevasPagination.ts, exécuté avec Node) suit l'ordre et la numérotation
  du canevas, et la table des matières donne les vrais numéros des pages imprimées.
- L'écran utilise ce plan (aucun numéro de page écrit en dur) et le format A4.
- D48 renvoie les réserves stratégiques pour un plan de wilaya.
"""
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend"
CANEVAS_JSON = FRONT / "src" / "domain" / "canevas.json"
PAGINATION_TS = FRONT / "src" / "domain" / "canevasPagination.ts"
PAGE = FRONT / "src" / "presentation" / "pro" / "pages" / "ConsultationPlanPage.tsx"
FEUILLES = FRONT / "src" / "presentation" / "pro" / "pages" / "CanevasFeuilles.tsx"
CSS = FRONT / "src" / "presentation" / "pro" / "pages" / "consultation.css"
REFERENCES = {n: RACINE / "references" / "canevas" / f"canevas_orsec_{n}_2022.txt" for n in ("commune", "wilaya")}

CANEVAS = json.loads(CANEVAS_JSON.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- textes du canevas

def _norm(texte: str) -> str:
    """Compare sans tenir compte de la mise en page de l'extraction (espaces, ponctuation, chiffres, voyelles)."""
    texte = re.sub("[‎‏‪-‮⁦-⁩ـً-ْ]", "", texte)
    return re.sub(r"[\s0-9.,،:؛()\-–/…o]", "", texte)


REF = {n: p.read_text(encoding="utf-8") for n, p in REFERENCES.items()}
NREF = {n: _norm(t) for n, t in REF.items()}
NDECRET = _norm("\n".join(
    ligne for ligne in (Path(__file__).resolve().parents[1] / "app/modules/assistant_ia/textes_officiels/Decret_19-59_ar.txt")
    .read_text(encoding="utf-8").splitlines() if "المادة 35]" in ligne))
MOTS_REF = {n: set(re.findall(r"[؀-ۿ]+", t.replace("ـ", ""))) for n, t in REF.items()}

# Mots d'en-têtes de colonnes que l'extraction du PDF a coupés en deux lignes (colonnes étroites, par exemple
# « عنوا » puis « ن ») : on vérifie leur début.
MOTS_COUPES = {"الإلكتروني": "الإلكتر", "المراجعة": "المراج", "التعديل": "التعد", "عنوان": "عنوا",
               "المجموع": "المجم"}


def _feuilles(obj, niveaux=("commune", "wilaya"), chemin=""):
    if obj is None:
        return
    if isinstance(obj, dict):
        if set(obj) == {"commune", "wilaya"}:
            for niveau in ("commune", "wilaya"):
                yield from _feuilles(obj[niveau], (niveau,), f"{chemin}.{niveau}")
            return
        for cle, valeur in obj.items():
            if cle.startswith("_") or cle == "modules_releve":
                continue
            yield from _feuilles(valeur, niveaux, f"{chemin}.{cle}")
    elif isinstance(obj, list):
        for i, valeur in enumerate(obj):
            if valeur in ("pcf", "pco"):
                continue
            yield from _feuilles(valeur, niveaux, f"{chemin}[{i}]")
    elif isinstance(obj, str):
        yield chemin, niveaux, obj


def _est_entete(chemin: str) -> bool:
    return any(m in chemin for m in ("colonnes", "groupe_", ".reserves.", "roles_b", "centres", "postes", ".cle", "organismes"))


def _fragments(texte: str):
    morceaux = re.split(r"[:()،,/\-]|\.\.\.+", texte)
    return [m for m in morceaux if len(m.split()) >= 2 or len(_norm(m)) >= 6] or [texte]


def test_les_textes_du_canevas_viennent_du_canevas_du_niveau():
    manquants, total = [], 0
    for chemin, niveaux, texte in _feuilles(CANEVAS):
        if _est_entete(chemin):
            continue
        for niveau in niveaux:
            for fragment in _fragments(texte):
                total += 1
                # L'extraction du PDF a parfois écrit une ligne à l'envers (« بالكارثة المعنية المقاييس يعين »).
                a_l_envers = " ".join(reversed(fragment.split()))
                # Cas de déclenchement du plan communal : ceux du décret 19-59, art. 35 (décision du 22/12).
                if chemin.startswith(".fiche04.b2.cas.commune") and _norm(fragment) in NDECRET:
                    continue
                if _norm(fragment) not in NREF[niveau] and _norm(a_l_envers) not in NREF[niveau]:
                    manquants.append((niveau, chemin, fragment))
    assert total > 300
    assert manquants == []


def test_les_entetes_de_tableaux_sont_des_mots_du_canevas():
    manquants, total = [], 0
    for chemin, niveaux, texte in _feuilles(CANEVAS):
        if not _est_entete(chemin):
            continue
        for niveau in niveaux:
            for mot in re.findall(r"[؀-ۿ]+", texte):
                total += 1
                if mot in MOTS_REF[niveau]:
                    continue
                if mot in MOTS_COUPES and MOTS_COUPES[mot] in REF[niveau]:
                    continue
                manquants.append((niveau, chemin, mot))
    assert total > 100
    assert manquants == []


def test_fiche09_lignes_et_colonnes_du_canevas():
    f9 = CANEVAS["fiche09"]
    assert len(f9["postes"]) == 24
    assert [c for c, _ in f9["postes"]].count("pcf") == 9
    assert [c for c, _ in f9["postes"]].count("pco") == 15
    for colonne in ("مركز القيادة", "المنصب في المقياس", "العنوان"):
        assert colonne in f9["colonnes_a"]
    assert f9["modules_releve"] == [4, 6, 7, 8, 9, 11, 12, 13]
    assert f9["phase_releve"].count("التعافي") == 1 or "التأهيل" in f9["phase_releve"]


def test_fiche07_les_trois_etapes_et_les_neuf_fonctions_par_niveau():
    f7 = CANEVAS["fiche07"]
    for etape in ("c1", "c2", "c3"):
        for niveau in ("commune", "wilaya"):
            fonctions = f7[etape]["fonctions"][niveau]
            assert len(fonctions) == 9
            assert all(f and t for f, t in fonctions)


def test_les_reserves_n_existent_que_pour_la_wilaya():
    assert CANEVAS["reserves"]["commune"] is None
    assert len(CANEVAS["reserves"]["wilaya"]["tableaux"]) == 3


# --------------------------------------------------------------------------- plan des pages (Node)

_EXECUTEUR = r"""
const fs = require("fs");
const ts = require(process.argv[2]);
const source = fs.readFileSync(process.argv[3], "utf8");
const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS,
  target: ts.ScriptTarget.ES2020 } }).outputText;
const module_ = { exports: {} };
new Function("module", "exports", js)(module_, module_.exports);
const entree = JSON.parse(fs.readFileSync(0, "utf8"));
const res = module_.exports.paginer(entree);
res.modulesReleve = module_.exports.MODULES_RELEVE;
res.premieres = module_.exports.premieresPages(res.pages);
const vus = new Set(entree.vus || []);
const ordre = entree.modules.map((m) => m.numero);
res.visibles = res.pages.map((p) => module_.exports.feuilleVisible(p, vus, ordre, false));
res.imprimees = res.pages.map((p) => module_.exports.feuilleVisible(p, vus, ordre, true));
res.numeros = Object.fromEntries(["reserves", "approbation", "annexes", "07"].map(
  (s) => [s, [module_.exports.numeroFiche(s, "commune"), module_.exports.numeroFiche(s, "wilaya")]]));
process.stdout.write(JSON.stringify(res));
"""


def _outils_node():
    node = shutil.which("node")
    typescript = FRONT / "node_modules" / "typescript" / "lib" / "typescript.js"
    if node and typescript.exists():
        return node, typescript
    if os.environ.get("CI"):
        pytest.fail("Node et frontend/node_modules (npm ci) sont nécessaires en CI pour tester le plan des pages")
    pytest.skip("Node ou frontend/node_modules absent : plan des pages non testé ici")


NOMS = ["الإتصالات", "الأمن", "الإسعافات", "النقل", "الحماية الصحية", "الطاقة", "التموين", "الإيواء",
        "المياه", "التعداد", "المنشآت", "البيئة", "الأشغال"]


def _paginer(tmp_path, **changements):
    node, typescript = _outils_node()
    donnees = {
        "niveau": "commune",
        "modules": [{"numero": i + 1, "nom": n} for i, n in enumerate(NOMS)],
        "typesZones": [{"code": "inondation", "libelle": "فيضان"}, {"code": "seisme", "libelle": "زلزال"}],
        "historique": 3,
        "missions": {str(i): 4 for i in range(1, 14)},
        "membresAutres": {},
        "moyens": {"3": 2},
        "signales": {},
        "reserves": 0,
        "typesConsignes": [{"code": "inondation", "libelle": "فيضان"}],
        "interventionInondation": False,
    }
    donnees.update(changements)
    script = tmp_path / "executer.cjs"
    script.write_text(_EXECUTEUR, encoding="utf-8")
    sortie = subprocess.run([node, str(script), str(typescript), str(PAGINATION_TS)], input=json.dumps(donnees),
                            capture_output=True, text=True, timeout=60, check=True)
    return json.loads(sortie.stdout)


def _ordre_sections(pages):
    ordre = []
    for p in pages:
        if not ordre or ordre[-1] != p["section"]:
            ordre.append(p["section"])
    return ordre


def test_commune_ordre_du_canevas_et_numeros_suivis(tmp_path):
    res = _paginer(tmp_path)
    pages = res["pages"]
    assert [p["type"] for p in pages[:2]] == ["couverture", "note"]
    tete = [p for p in pages if p["numero"] is None]
    assert {p["type"] for p in tete} == {"couverture", "note", "sommaire"}
    numeros = [p["numero"] for p in pages if p["numero"] is not None]
    assert numeros == list(range(1, len(numeros) + 1))
    assert _ordre_sections(pages) == ["intro", "01", "02", "03", "04", "05", "06", "07", "08", "09",
                                      "approbation", "annexes"]
    assert res["numeros"]["approbation"] == ["10", "11"]
    assert res["numeros"]["annexes"] == ["11", "12"]
    assert res["numeros"]["reserves"][1] == "10"


def test_wilaya_a_la_fiche_10_reserves_avant_approbation_et_annexes(tmp_path):
    res = _paginer(tmp_path, niveau="wilaya", reserves=30)
    assert _ordre_sections(res["pages"])[-3:] == ["reserves", "approbation", "annexes"]
    reserves = [p["type"] for p in res["pages"] if p["section"] == "reserves"]
    assert reserves == ["reserves-canevas", "reserves", "reserves"]
    sans = _paginer(tmp_path, niveau="wilaya", reserves=0)
    assert [p["type"] for p in sans["pages"] if p["section"] == "reserves"] == ["reserves-canevas"]
    libelles = [ligne["libelle"] for ligne in res["sommaire"] if not ligne["sous"]]
    assert "بطاقة رقم 10 : الاحتياطات الإستراتيجية للولاية" in libelles
    assert "بطاقة رقم 11 : المصادقة على المخطط و التأشيرة" in libelles
    assert "بطاقة رقم 12 : الملحقات" in libelles


def test_le_sommaire_donne_les_vraies_pages_imprimees(tmp_path):
    res = _paginer(tmp_path, historique=30, moyens={"3": 30}, membresAutres={"5": 3}, signales={"4": 15})
    pages = res["pages"]
    feuilles_sommaire = [p for p in pages if p["type"] == "sommaire"]
    assert len(feuilles_sommaire) == math.ceil(len(res["sommaire"]) / 30)
    par_numero = {p["numero"]: p for p in pages if p["numero"] is not None}
    for ligne in res["sommaire"]:
        assert ligne["page"] in par_numero
        assert par_numero[ligne["page"]]["section"] == ligne["section"]
    for section, premiere in res["premieres"].items():
        assert min(n for n, p in par_numero.items() if p["section"] == section) == premiere
    # Les titres de fiche du sommaire pointent sur la première page de leur fiche.
    for ligne in res["sommaire"]:
        if ligne["libelle"].startswith("بطاقة رقم"):
            assert ligne["page"] == res["premieres"][ligne["section"]]
    # Tableaux longs : coupés en plusieurs feuilles.
    assert len([p for p in pages if p["type"] == "f01-historique"]) == 3
    assert len([p for p in pages if p["type"] == "f09-ressources" and p["module"] == 3
                and p["phase"] == "urgence"]) == 2
    assert len([p for p in pages if p["type"] == "f09-signales" and p["module"] == 4]) == 2
    assert len([p for p in pages if p["type"] == "f09-membres-autres" and p["module"] == 5]) == 1


def test_fiche01_une_carte_par_nature_de_risque(tmp_path):
    res = _paginer(tmp_path)
    cartes = [p for p in res["pages"] if p["type"] == "f01-type"]
    assert [c["typeCode"] for c in cartes] == ["inondation", "seisme"]
    assert [p["type"] for p in res["pages"] if p["section"] == "01"][0] == "f01-carte"
    sans = _paginer(tmp_path, typesZones=[])
    assert [p["typeCode"] for p in sans["pages"] if p["type"] == "f01-type"] == [None]


def test_fiche09_treize_sous_fiches_toujours_presentes(tmp_path):
    res = _paginer(tmp_path, moyens={}, membresAutres={})
    assert res["modulesReleve"] == CANEVAS["fiche09"]["modules_releve"]
    pages = [p for p in res["pages"] if p["section"] == "09"]
    for numero in range(1, 14):
        du_module = [p for p in pages if p.get("module") == numero]
        types = {(p["type"], p.get("phase"), p.get("centre")) for p in du_module}
        for attendu in [("f09-membres", "urgence", "pcf"), ("f09-membres", "urgence", "pco"),
                        ("f09-unites", "urgence", None), ("f09-ressources", "urgence", None),
                        ("f09-organigramme", "urgence", None), ("f09-cartes", None, None)]:
            assert attendu in types, (numero, attendu)
        a_releve = any(p.get("phase") == "releve" for p in du_module)
        assert a_releve == (numero in CANEVAS["fiche09"]["modules_releve"])
        sous_titres = [ligne["libelle"] for ligne in res["sommaire"] if ligne["section"] == "09"]
        assert any(t.startswith(f"البطاقة رقم 09-{numero:02d} :") for t in sous_titres)


def test_fiche07_trois_feuilles_de_fonctions(tmp_path):
    res = _paginer(tmp_path)
    etapes = [p["etape"] for p in res["pages"] if p["type"] == "f07-fonctions"]
    assert etapes == [1, 2, 3]
    missions = [m for p in res["pages"] if p["type"] == "f07-missions" for m in p["modules"]]
    assert missions == list(range(1, 14))


def test_annexes_une_feuille_par_nature_avec_consignes(tmp_path):
    res = _paginer(tmp_path, typesConsignes=[{"code": "a", "libelle": "أ"}, {"code": "b", "libelle": "ب"}],
                   interventionInondation=True)
    annexes = [p for p in res["pages"] if p["section"] == "annexes"]
    assert [p["type"] for p in annexes] == ["annexes-etude", "annexes-alerte", "annexes-alerte",
                                            "annexes-intervention"]


# --------------------------------------------------------------------------- D48 : réserves (fiche 10 de wilaya)

def _ouvrir_plan(db, email):
    from app.modules.auth.repository import UserRepository
    from app.modules.redaction.service import RedactionService

    plan = RedactionService(db).ouvrir(UserRepository(db).get_by_email(email))
    db.commit()
    return plan


def test_d48_renvoie_les_reserves_pour_un_plan_de_wilaya_seulement(client, demo, db):
    from app.modules.redaction.models import PlanOrsec
    from tests.conftest import auth

    res = client.post("/api/moyens", headers=auth(demo("directeur.m7")),
                      json={"designation": "Tentes familiales (réserve)", "type": "reserve", "quantite": 500})
    assert res.status_code == 201, res.text
    client.post("/api/moyens", headers=auth(demo("directeur.m7")),
                json={"designation": "Couvertures", "type": "materiel", "quantite": 20})
    wilaya = _ouvrir_plan(db, "sg.wilaya@cadm.dz")
    corps = client.get(f"/api/plans-orsec/{wilaya.id}/document", headers=auth(demo("sg.wilaya"))).json()
    assert [(r["designation"], r["quantite"], r["module_numero"]) for r in corps["reserves"]] == [
        ("Tentes familiales (réserve)", 500, 7)]
    # Un plan communal n'a pas de fiche « réserves stratégiques ».
    commune = _ouvrir_plan(db, "sg.bejaia@cadm.dz")
    corps = client.get(f"/api/plans-orsec/{commune.id}/document", headers=auth(demo("sg.bejaia"))).json()
    assert corps["reserves"] == []
    # Plan de wilaya figé (approuvé pour plus tard) : liste du jour non donnée, comme les moyens à signaler.
    db.execute(PlanOrsec.__table__.update().where(PlanOrsec.id == wilaya.id).values(etat="approuve"))
    db.commit()
    corps = client.get(f"/api/plans-orsec/{wilaya.id}/document", headers=auth(demo("sg.wilaya"))).json()
    assert corps["reserves"] == []


# ------------------------------------------------------------------ écran (ConsultationPlanPage + CanevasFeuilles)

def test_filtre_par_module_garde_les_feuilles_du_module_et_l_impression_garde_tout(tmp_path):
    res = _paginer(tmp_path, vus=[7])
    pages, visibles = res["pages"], res["visibles"]
    for p, vu in zip(pages, visibles):
        if "module" in p:
            assert vu == (p["module"] == 7), p
        elif p["type"] == "f07-missions":
            assert vu == (7 in p["modules"]), p
        elif p["type"] not in ("f06-pcf", "f07-chaine-modules"):
            assert vu, p
    assert any(v for p, v in zip(pages, visibles) if p.get("module") == 7)
    assert all(res["imprimees"])


def test_la_page_numerote_par_le_plan_des_pages_et_jamais_en_dur():
    page = PAGE.read_text(encoding="utf-8")
    feuilles = FEUILLES.read_text(encoding="utf-8")
    assert "paginer(donnees)" in page and "premieresPages(pages)" in page
    for texte in (page, feuilles):
        assert not re.search(r"page=\{\d+\}", texte)
        assert "(ص 18)" not in texte
        assert not re.search(r"page: \d+ \}", texte)
    # le renvoi de la fiche 04 vers 6.ب prend la vraie page de la feuille du centre opérationnel
    assert 'pageDe(ctx, (p) => p.type === "f06-pco")' in feuilles
    # anciennes adresses fiche=10 / fiche=11 toujours valides
    assert '"10": "approbation", "11": "annexes"' in page


def test_chaque_type_de_feuille_a_son_rendu():
    pagination = PAGINATION_TS.read_text(encoding="utf-8")
    union = pagination.split("export type FeuilleCanevas =", 1)[1].split("export type PageCanevas", 1)[0]
    types = set(re.findall(r'type: "([a-z0-9-]+)"', union))
    assert len(types) >= 35
    feuilles = FEUILLES.read_text(encoding="utf-8")
    rendus = set(re.findall(r'case "([a-z0-9-]+)":', feuilles))
    assert types == rendus


def test_le_document_reste_en_arabe_et_les_cases_vides_en_pointilles():
    feuilles = FEUILLES.read_text(encoding="utf-8")
    page = PAGE.read_text(encoding="utf-8")
    assert "<EnArabe>" in page and 'dir="rtl" lang="ar"' in page
    canevas_ts = (FRONT / "src" / "domain" / "canevas.ts").read_text(encoding="utf-8")
    assert 'VIDE = "……"' in canevas_ts
    # les formulaires et boutons de l'écran suivent la langue de l'interface (fr et ar)
    for paire in ('ctx.tr("سحب", "Retirer")', 'ctx.tr("تسجيل", "Enregistrer")', 'tr("فتح النسخة", "Ouvrir le scan")'):
        assert paire in feuilles
    assert 'tr("الطباعة رغم ذلك", "Imprimer quand même")' in page


def test_impression_a4_mesuree_avant_d_imprimer():
    css = CSS.read_text(encoding="utf-8")
    bloc = css.split(".canv-document.is-printing .canv-sheet {", 1)[1].split("}", 1)[0]
    for regle in ("width: 210mm", "height: 297mm", "overflow: hidden", "box-sizing: border-box"):
        assert regle in bloc
    assert "@page { size: A4; margin: 0; }" in css
    page = PAGE.read_text(encoding="utf-8")
    # Suite 6, tâche 46 : toutes les feuilles sont vérifiées (sommaire compris) et réduites au lieu d'être coupées.
    assert "ajusterPourImpression()" in page
    assert '".canv-document.is-printing .canv-sheet"' in page
    assert "data-page={numero ?? undefined}" in FEUILLES.read_text(encoding="utf-8")


def test_ci_installe_les_modules_du_frontend_pour_ce_test():
    """Le job backend de la CI installe frontend/node_modules, sans quoi le plan des pages échoue en CI."""
    ci = (RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job_backend = ci.split("\n  backend:\n", 1)[1].split("\n  frontend:\n", 1)[0]
    assert "actions/setup-node" in job_backend
    assert "- run: npm ci\n        working-directory: frontend" in job_backend
    assert job_backend.index("npm ci") < job_backend.index("pytest")
