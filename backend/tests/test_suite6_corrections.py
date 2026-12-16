"""Suite 6, tâche 46 : défauts connus.

1. Impression du plan ORSEC : plus de page blanche après chaque feuille (grille d'écran sans son espace à
   l'impression), plus de contenu coupé (feuille trop pleine réduite, sommaire compris), vrai sens droite-gauche.
2. Mots français dans l'écran arabe : rôle, rattachement « Module n · commune », niveaux de risque, états du plan.
3. Test du lint lancé de la même façon sous Windows et sous Linux.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.access.permissions import ROLES
from app.core.traduction import traduire_ar
from app.modules.redaction.models import ETATS_PLAN
from app.modules.risques.models import NIVEAUX_RISQUE

RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend"
SRC = FRONT / "src"
PAGES = SRC / "presentation" / "pro" / "pages"
CSS = PAGES / "consultation.css"
AJUSTEMENT = PAGES / "ajustementImpression.ts"
PAGE = PAGES / "ConsultationPlanPage.tsx"


# --------------------------------------------------------------------------- 1. impression

def _bloc(css: str, selecteur: str) -> str:
    return css.split(selecteur + " {", 1)[1].split("}", 1)[0]


def test_le_document_du_plan_est_toujours_de_droite_a_gauche():
    css = CSS.read_text(encoding="utf-8")
    bloc = _bloc(css, "\n.canv-document")
    assert "direction: rtl" in bloc and "direction: inherit" not in bloc


def test_plus_d_espace_entre_les_feuilles_a_l_impression():
    css = CSS.read_text(encoding="utf-8")
    # Préparation (à l'écran, avant la fenêtre d'impression) et impression : une feuille après l'autre, sans gap.
    assert ".canv-document.is-printing { display: block; gap: 0; padding: 0; }" in css
    impression = css.split("@media print {", 1)[1]
    regle = impression.split(".canv-document.is-printing {", 1)[1].split("}", 1)[0]
    for morceau in ("display: block", "gap: 0", "padding: 0", "direction: rtl"):
        assert morceau in regle


def test_une_feuille_trop_pleine_est_reduite_et_non_coupee():
    css = CSS.read_text(encoding="utf-8")
    assert ".canv-document.is-printing .canv-sheet__inner { zoom: var(--canv-echelle, 1); }" in css
    page = PAGE.read_text(encoding="utf-8")
    # Toutes les feuilles, y compris celles du sommaire (sans numéro), sont vérifiées.
    assert '".canv-document.is-printing .canv-sheet"' in page
    assert ".canv-sheet[data-page]" not in page
    assert "--canv-echelle" in page and "effacerAjustements();" in page
    # Le bouton « Annuler » et la fin de l'impression retirent les réductions.
    assert page.count("effacerAjustements()") >= 3


_EXECUTEUR = r"""
const fs = require("fs");
const ts = require(process.argv[2]);
const js = ts.transpileModule(fs.readFileSync(process.argv[3], "utf8"), { compilerOptions: {
  module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const m = { exports: {} };
new Function("module", "exports", js)(m, m.exports);
const A = m.exports;
// Feuilles simulées : hauteur du contenu en mm ; la feuille A4 en fait 297 (moins les marges : 269).
const feuilles = JSON.parse(fs.readFileSync(0, "utf8")).map((f) => ({ ...f, echelle: null }));
const res = A.ajusterFeuilles(
  feuilles,
  (f, e) => { f.echelle = e; },
  (f) => f.hauteur * (f.echelle ?? 1) > 269,
  (f) => f.numero ?? undefined,
);
res.echelles = feuilles.map((f) => f.echelle);
res.tient = A.echelleQuiTient((e) => 300 * e > 269);
res.jamais = A.echelleQuiTient(() => true);
res.toujours = A.echelleQuiTient(() => false);
process.stdout.write(JSON.stringify(res));
"""


def _node():
    node = shutil.which("node")
    typescript = FRONT / "node_modules" / "typescript" / "lib" / "typescript.js"
    if node and typescript.exists():
        return node, typescript
    pytest.skip("Node ou frontend/node_modules absent")


def test_ajustement_des_feuilles_avant_l_impression(tmp_path):
    node, typescript = _node()
    script = tmp_path / "ajuster.cjs"
    script.write_text(_EXECUTEUR, encoding="utf-8")
    feuilles = [
        {"numero": None, "hauteur": 330},  # feuille du sommaire, trop pleine
        {"numero": "9", "hauteur": 200},  # tient déjà
        {"numero": "19", "hauteur": 290},  # un peu trop pleine
        {"numero": "182", "hauteur": 600},  # ne tient pas même à 60 %
        {"numero": None, "hauteur": 500},  # idem, sans numéro : désignée par son rang
    ]
    sortie = subprocess.run([node, str(script), str(typescript), str(AJUSTEMENT)], input=json.dumps(feuilles),
                            capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    res = json.loads(sortie.stdout)
    assert res["ajustees"] == 2
    assert res["trop"] == ["182", "(5)"]
    assert res["echelles"][0] == 0.8 and 330 * 0.8 <= 269  # plus grande échelle qui tient, par pas de 4 %
    assert res["echelles"][1] is None  # rien à réduire : la variable est retirée
    assert res["echelles"][2] == 0.92 and 290 * 0.92 <= 269 < 290 * 0.96
    assert res["echelles"][3] == 0.6  # minimum lisible ; la page est signalée avant d'imprimer
    assert res["tient"] == 0.88 and res["jamais"] is None and res["toujours"] == 1


def test_le_nombre_de_pages_ne_change_pas():
    """La réduction se fait dans la feuille : le plan des pages (sommaire, renvois) reste celui de canevasPagination."""
    source = AJUSTEMENT.read_text(encoding="utf-8")
    assert "paginer" not in source and "export const ECHELLE_MIN = 0.6;" in source
    assert "choix de l'application" in source


# --------------------------------------------------------------------------- compteur de pages du PDF (PC)

def _compteur():
    chemin = RACINE / "tests-ecran" / "compter_pages_pdf.py"
    spec = importlib.util.spec_from_file_location("compter_pages_pdf", chemin)
    module = importlib.util.module_from_spec(spec)
    sys.modules["compter_pages_pdf"] = module
    spec.loader.exec_module(module)
    return module


def test_le_compteur_trouve_les_pages_et_les_pages_blanches(tmp_path):
    fpdf = pytest.importorskip("fpdf")
    pdf = fpdf.FPDF(format="A4")
    pdf.set_font("Helvetica", size=12)
    for i in range(4):
        pdf.add_page()
        if i != 2:  # la 3e page reste blanche, comme celles qu'ajoutait l'espace de la grille
            pdf.cell(0, 10, f"Feuille {i + 1}")
    fichier = tmp_path / "plan.pdf"
    pdf.output(str(fichier))
    compteur = _compteur()
    rapport = compteur.analyser(fichier.read_bytes())
    assert rapport.pages == 4 and rapport.blanches == [3]
    assert compteur.main([str(fichier), "--attendu", "4"]) == 1  # une page blanche : à revoir
    with pytest.raises(ValueError):
        compteur.analyser(b"pas un pdf")


def test_le_compteur_valide_un_pdf_sans_page_blanche(tmp_path, capsys):
    fpdf = pytest.importorskip("fpdf")
    pdf = fpdf.FPDF(format="A4")
    pdf.set_font("Helvetica", size=12)
    for i in range(3):
        pdf.add_page()
        pdf.cell(0, 10, f"Feuille {i + 1}")
    fichier = tmp_path / "plan.pdf"
    pdf.output(str(fichier))
    compteur = _compteur()
    assert compteur.main([str(fichier), "--attendu", "3"]) == 0
    assert compteur.main([str(fichier), "--attendu", "190"]) == 1
    assert "RÉSULTAT : À REVOIR" in capsys.readouterr().out


# --------------------------------------------------------------------------- 2. mots français dans l'arabe

_MOT_LATIN = re.compile(r"[A-Za-zÀ-ÿ]{3,}")
_SIGLES = {"ORSEC", "PCO", "PCF", "APC"}


def _reste_du_francais(texte: str) -> list[str]:
    return [m for m in _MOT_LATIN.findall(texte) if m not in _SIGLES]


def test_les_libelles_inseres_dans_les_messages_ont_leur_version_arabe():
    libelles = list(ETATS_PLAN.values()) + [v.lower() for v in ETATS_PLAN.values()] + list(NIVEAUX_RISQUE.values())
    libelles += ["Vigilance", "Vigilance renforcée", "Danger"]
    libelles += [libelle for libelle, _groupe, _ in ROLES.values()] + [groupe for _l, groupe, _ in ROLES.values()]
    manquants = [l for l in libelles if traduire_ar(l) is None or _reste_du_francais(traduire_ar(l))]
    assert manquants == []


def test_message_compose_avec_l_etat_du_plan_entierement_en_arabe():
    for etat in ("soumis", "vise_attente", "approuve", "en_vigueur"):
        texte = (f"Plan ORSEC PO-06-001 ({ETATS_PLAN[etat].lower()}) : l'équipe des modules ne change plus pour "
                 "2026-S2 (ni ajout, ni retrait, ni remplacement).")
        ar = traduire_ar(texte)
        assert ar is not None and _reste_du_francais(ar) == [], (etat, ar)


def test_les_niveaux_de_veille_sont_ceux_traduits():
    from app.modules.veille.schemas import NIVEAUX_VEILLE

    assert all(traduire_ar(v) for v in NIVEAUX_VEILLE.values())


def _tsx():
    for chemin in (SRC / "presentation").rglob("*.ts*"):
        yield chemin, chemin.read_text(encoding="utf-8")


def test_aucun_libelle_du_serveur_affiche_sans_traduction():
    """Un libellé français envoyé par le serveur (rôle, niveau, état) passe par tc()/translate() avant l'écran."""
    brut = re.compile(r"\{\s*[\w.?]*\b(role_libelle|delegue_role_libelle|niveau_libelle|etat_libelle)\s*\}")
    fautes = []
    for chemin, texte in _tsx():
        for n, ligne in enumerate(texte.splitlines(), 1):
            if brut.search(ligne) and "tc(" not in ligne:
                fautes.append(f"{chemin.relative_to(SRC)}:{n}")
            if re.search(r"roleLabel=\{user\.role_libelle\}|traduireContenu\(\"ar\", z\.niveau_libelle\)", ligne):
                fautes.append(f"{chemin.relative_to(SRC)}:{n}")
    assert fautes == []


def test_pas_de_module_ecrit_en_dur_en_francais():
    fautes = [f"{c.relative_to(SRC)}" for c, t in _tsx() if re.search(r"`Module \$\{|\(module \$\{", t)]
    assert fautes == []


def test_roles_et_communes_de_demonstration_traduits_dans_le_contenu():
    contenu = (SRC / "application" / "i18n" / "contenu.ts").read_text(encoding="utf-8")
    assert "ROLES_AR[text]" in contenu and 'k.startsWith("s2a.role.")' in contenu
    arabe = (SRC / "application" / "i18n" / "suite2Arabe.ts").read_text(encoding="utf-8").split("S2A_AR", 1)[1]
    for code in ("sans_role", "citoyen", "agent_module", "responsable_module", "directeur_module", "president_apc",
                 "wali", "ministre", "secretaire_general", "veille", "admin"):
        assert f'"s2a.role.{code}":' in arabe
    noms = (SRC / "application" / "i18n" / "content.ts").read_text(encoding="utf-8")
    for nom in ("El Kseur", "Béjaïa", "Oued Ghir", "Amizour"):
        assert f'"{nom}":' in noms
    feuilles = (PAGES / "CanevasFeuilles.tsx").read_text(encoding="utf-8")
    assert 'translate("ar", `zr.niveau.${z.niveau}`)' in feuilles


# --------------------------------------------------------------------------- 3. lint sous Windows

def test_le_lint_est_lance_par_node_et_non_par_le_script_bin():
    test = (Path(__file__).parent / "test_lint_suite11.py").read_text(encoding="utf-8")
    assert '"node_modules" / ".bin"' not in test
    assert 'FRONT / "node_modules" / "oxlint" / "bin" / "oxlint"' in test
    assert "return [node, str(entree)]" in test
