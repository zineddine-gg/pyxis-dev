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


def commande_oxlint() -> list[str]:
    """Suite 6, tâche 46 : lance oxlint avec Node, sur tous les systèmes. node_modules/.bin/oxlint est un script
    « #!/usr/bin/env node » que Windows ne sait pas exécuter (erreur 193) ; son point d'entrée réel est
    node_modules/oxlint/bin/oxlint, que `node` lance partout."""
    node = shutil.which("node")
    entree = FRONT / "node_modules" / "oxlint" / "bin" / "oxlint"
    if node is None or not entree.exists():
        pytest.skip("oxlint non installé (npm ci dans frontend/)")
    return [node, str(entree)]


def test_oxlint_only_warns_on_the_untouched_ai_assistant():
    sortie = subprocess.run(commande_oxlint() + ["--format", "json"], cwd=FRONT, capture_output=True, text=True,
                            encoding="utf-8", timeout=300)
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
    """Suite 6 : seules les retouches permises par la consigne. Le RAG reste identique à main ; dans assistant_ia,
    seuls schemas.py et service.py (un point d'appel) changent, le reste est en fichiers nouveaux. AssistantPage.tsx
    (tâche 39) : affichage des nouvelles réponses seulement, dans des composants à part ; la page garde le client de
    l'équipe pour le reste et la retouche reste courte, pour être reportée à la main."""
    res = subprocess.run(
        ["git", "diff", "--name-status", "main", "--", "frontend/src/presentation/pages/citizen/AssistantPage.tsx",
         "backend/app/modules/assistant_ia", "backend/app/modules/rag"],
        cwd=FRONT.parent, capture_output=True, text=True,
    )
    if res.returncode == 128:  # 128 : dépôt sans historique (archive) ; rien à comparer
        return
    assert res.returncode == 0, res.stderr
    page = "frontend/src/presentation/pages/citizen/AssistantPage.tsx"
    permis = {"backend/app/modules/assistant_ia/schemas.py", "backend/app/modules/assistant_ia/service.py", page}
    for ligne in res.stdout.splitlines():
        etat, chemin = ligne.split("\t", 1)
        if etat == "A":
            assert chemin.startswith("backend/app/modules/assistant_ia/base/"), chemin
        else:
            assert etat == "M" and chemin in permis, ligne
    diff = subprocess.run(["git", "diff", "-U0", "main", "--", "backend/app/modules/assistant_ia/service.py"],
                          cwd=FRONT.parent, capture_output=True, text=True).stdout
    retouches = [l for l in diff.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    assert all(l.startswith("+") for l in retouches), "aucune ligne retirée de service.py"
    assert len(retouches) <= 8, retouches
    diff_page = subprocess.run(["git", "diff", "-U0", "main", "--", page],
                               cwd=FRONT.parent, capture_output=True, text=True).stdout
    retirees = [l for l in diff_page.splitlines() if l.startswith("-") and not l.startswith("---")]
    ajoutees = [l for l in diff_page.splitlines() if l.startswith("+") and not l.startswith("+++")]
    assert len(retirees) <= 8, retirees
    assert len(ajoutees) <= 60, len(ajoutees)
    # la page n'appelle aucun service nouveau en dehors des composants et du client des réponses des données
    for ligne in ajoutees:
        if "import" in ligne and " from " in ligne:
            assert "assistantBaseApi" in ligne or "components/assistant/" in ligne, ligne
