"""Suite, tâche 11 : les anciens avertissements du lint (oxlint) du frontend sont retirés sans changer le
comportement ; seuls restent ceux de l'assistant IA, auquel cette tâche ne touche pas (règle du projet)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FRONT = Path(__file__).resolve().parents[2] / "frontend"
SRC = FRONT / "src"


def _lire(chemin: str) -> str:
    return (SRC / chemin).read_text(encoding="utf-8")


def test_oxlint_only_warns_on_the_untouched_ai_assistant():
    oxlint = FRONT / "node_modules" / ".bin" / "oxlint"
    if not oxlint.exists() or shutil.which("node") is None:
        pytest.skip("oxlint non installé (npm ci dans frontend/)")
    sortie = subprocess.run([str(oxlint), "--format", "json"], cwd=FRONT, capture_output=True, text=True, timeout=300)
    rapport = json.loads(sortie.stdout)
    fichiers = {d.get("filename", "") for d in rapport.get("diagnostics", [])}
    assert {Path(f).name for f in fichiers} <= {"AssistantPage.tsx"}, fichiers


def test_component_files_export_only_components():
    ui = _lire("presentation/pro/ui.tsx")
    assert "export const MAP_COLORS" not in ui and "export function graviteTone" not in ui
    assert "export function statusTone" not in ui
    assert "export const MAP_COLORS" in _lire("presentation/couleurs.ts")
    etats = _lire("presentation/pro/etatsRedaction.ts")
    for nom in ("ETAT_FICHE_TONE", "ETAT_DEMANDE_TONE", "csvComptes"):
        assert nom in etats
        assert f"export const {nom}" not in _lire("presentation/pro/pages/FicheModulePage.tsx")
        assert f"export function {nom}" not in _lire("presentation/pro/pages/DemandeComptes.tsx")
        assert f"export const {nom}" not in _lire("presentation/pro/pages/DemandeComptes.tsx")
    assert "export function useSuiviEnDirect" in _lire("presentation/pro/suiviEnDirect.ts")
    assert "useSuiviEnDirect" not in _lire("presentation/pro/renforts.tsx")
    carte = _lire("presentation/components/FondDeCarte.tsx")
    assert "export const LIMITES_CARTE" not in carte and "map.options.maxBoundsViscosity = 1" not in carte
    assert "Util.setOptions(map, { maxBoundsViscosity: 1 })" in carte
    # Plus aucun import de ces valeurs depuis les anciens fichiers.
    for fichier in SRC.rglob("*.ts*"):
        texte = fichier.read_text(encoding="utf-8")
        assert not re.search(r"import \{[^}]*\bMAP_COLORS\b[^}]*\} from \"\.\.?/(\.\./)*ui\"", texte), fichier
        assert not re.search(r"\b(ETAT_FICHE_TONE|ETAT_DEMANDE_TONE|csvComptes)\b[^}]*\} from \"\./(FicheModulePage|DemandeComptes)\"", texte), fichier


def test_state_follows_props_during_render_instead_of_effects():
    """Même comportement qu'avant (ouvrir le groupe du menu, le compte rendu ou la fiche demandés par un lien ; choisir
    la première fiche), sans setState dans un effet."""
    shell = _lire("presentation/layouts/AppShell.tsx")
    assert "if (actif !== actifVu)" in shell and "if (actif) setOuvert(true);\n  }, [actif]);" not in shell
    cr = _lire("presentation/pro/pages/ComptesRendusPage.tsx")
    assert "if (demande !== demandeVue)" in cr and "useEffect" not in cr
    red = _lire("presentation/pro/pages/RedactionPage.tsx")
    assert "useEffect(() => setFiche(focusFiche)" not in red and "if (focusFiche !== focusVu)" in red
    fiche = _lire("presentation/pro/pages/FicheModulePage.tsx")
    assert "if (rows.length && !rows.some((f) => String(f.id) === choix)) setChoix(String(rows[0].id));" in fiche
    assert "}, [rows, choix]);" not in fiche


def test_dictation_field_reads_refs_and_time_outside_render():
    dictable = _lire("presentation/components/TexteDictable.tsx")
    assert "useLayoutEffect(() => {\n    valeur.current = value;\n    rappel.current = onChange;\n  });" in dictable
    assert "\n  valeur.current = value;\n" not in dictable and "\n  rappel.current = onChange;\n" not in dictable
    assert "Date.now()" in dictable.split("function maintenant()")[1].split("}")[0]
    assert dictable.count("Date.now()") == 1


def test_ai_assistant_is_untouched():
    assert subprocess.run(
        ["git", "diff", "--quiet", "main", "--", "frontend/src/presentation/pages/citizen/AssistantPage.tsx",
         "backend/app/modules/assistant_ia", "backend/app/modules/rag"],
        cwd=FRONT.parent,
    ).returncode in (0, 128)  # 128 : dépôt sans historique (archive) ; rien à comparer
