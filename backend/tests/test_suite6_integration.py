"""Suite 6, tâche 48 : la documentation et le patch de l'équipe disent vrai.

- `docs-projet/ASSISTANT.md` et `CONSEILLER_IA.md` citent les réglages réels (noms et valeurs par défaut) ;
- le guide de l'utilisateur ne propose que des questions que la recherche comprend (celles des questions proposées,
  testées par ailleurs pour chaque rôle), en français et en arabe ;
- le patch de l'équipe ne touche que les fichiers permis (assistant_ia, AssistantPage, main.py).
"""
import re
from pathlib import Path

from app.core.config import Settings
from app.modules.assistant_ia.base.dialogue import MAX_PRECISIONS
from app.modules.assistant_ia.base.reponse import LIMITE_LISTE
from app.modules.assistant_ia.base.suggestions import MAX_SUGGESTIONS, PAR_ROLE
from app.modules.conseil_ia.actions import ACTIONS
from app.modules.conseil_ia.regles import REGLES

RACINE = Path(__file__).resolve().parents[2]
DOCS = RACINE / "docs-projet"


def _lire(nom: str) -> str:
    return (DOCS / nom).read_text(encoding="utf-8")


def test_assistant_documente_les_valeurs_du_code():
    texte = _lire("ASSISTANT.md")
    assert f"| {MAX_PRECISIONS} |" in texte
    assert f"| {MAX_SUGGESTIONS} |" in texte
    assert f"| {LIMITE_LISTE}, puis « Voir tout » |" in texte
    for mot in ("Droits", "Limites", "Réglages", "IA éteinte", "EXERCICE", "25-11"):
        assert mot in texte


def test_conseiller_documente_les_reglages_reels():
    texte = _lire("CONSEILLER_IA.md")
    defauts = Settings.model_fields
    attendus = {
        "CONSEIL_IA_ACTIVE": "`false`",
        "CONSEIL_IA_DELAI_SECONDES": str(int(defauts["conseil_ia_delai_secondes"].default)),
        "CONSEIL_IA_INTERVALLE_SECONDES": str(defauts["conseil_ia_intervalle_secondes"].default),
        "CONSEIL_IA_LIMITE_PAR_COMPTE": str(defauts["conseil_ia_limite_par_compte"].default),
        "CONSEIL_IA_REPRISES": str(defauts["conseil_ia_reprises"].default),
    }
    assert defauts["conseil_ia_active"].default is False
    for variable, valeur in attendus.items():
        assert re.search(rf"\| `{variable}` \| {re.escape(valeur)} ", texte), variable
    assert f"{len(ACTIONS)} actions" in texte
    assert f"{len(REGLES)} contrôles" in texte
    assert "app.include_router(conseil_router)" in texte
    assert "c'est vous qui décidez" in texte and "أنتم من يقرر" in texte


def test_conseiller_documente_le_service_ia():
    texte = _lire("CONSEILLER_IA.md")
    config = (RACINE / "ai-service" / "app" / "conseil" / "config.py").read_text(encoding="utf-8")
    for variable in ("CONSEIL_MODEL", "OLLAMA_HOST", "CONSEIL_TIMEOUT", "CONSEIL_KEEP_ALIVE", "CONSEIL_RELECTURE",
                     "CONSEIL_ATTENTE", "CONSEIL_NUM_CTX"):
        assert variable in config and f"`{variable}`" in texte, variable


def test_guide_ne_propose_que_des_questions_comprises():
    texte = _lire("GUIDE_ASSISTANT.md")
    lignes = [ligne for ligne in texte.splitlines() if ligne.startswith("| ") and "« " in ligne]
    assert len(lignes) == len(PAR_ROLE)
    connues_fr = {fr for liste in PAR_ROLE.values() for fr, _ in liste}
    connues_ar = {ar for liste in PAR_ROLE.values() for _, ar in liste}
    for ligne in lignes:
        _, role, fr, ar, _ = ligne.split("|")
        assert role.strip()
        for q in re.findall(r"« ([^»]+) »", fr):
            assert q in connues_fr, q
        questions_ar = re.findall(r"« ([^»]+) »", ar)
        assert questions_ar
        for q in questions_ar:
            assert q in connues_ar, q
    # Chaque rôle a toutes ses questions proposées dans le guide, en français et en arabe.
    for liste in PAR_ROLE.values():
        assert any(all(f"« {fr} »" in ligne and f"« {ar} »" in ligne for fr, ar in liste) for ligne in lignes)


def test_guide_dit_que_l_humain_decide_en_deux_langues():
    texte = _lire("GUIDE_ASSISTANT.md")
    assert "C'est vous qui" in texte and "أنتم من يقرر" in texte
    assert "EXERCICE" in texte and "تمرين" in texte


def test_patch_equipe_ne_touche_que_les_fichiers_permis():
    taches = RACINE / "taches"
    fichiers = set()
    for nom in ("patch_equipe_assistant.diff", "patch_equipe_main.diff"):
        diff = (taches / nom).read_text(encoding="utf-8")
        fichiers |= set(re.findall(r"^diff --git a/(\S+) b/", diff, flags=re.M))
    assert fichiers == {
        "backend/app/modules/assistant_ia/service.py",
        "backend/app/modules/assistant_ia/schemas.py",
        "frontend/src/presentation/pages/citizen/AssistantPage.tsx",
        "backend/app/main.py",
    }
    diff = (taches / "patch_equipe_assistant.diff").read_text(encoding="utf-8")
    service = diff.split("diff --git a/backend/app/modules/assistant_ia/service.py")[1].split("diff --git")[0]
    retirees = [ligne for ligne in service.splitlines() if ligne.startswith("-") and not ligne.startswith("---")]
    assert retirees == []
    assert (taches / "PATCH_EQUIPE_ASSISTANT.md").is_file()


def test_patch_equipe_reflete_le_code_de_la_branche():
    """Chaque ligne ajoutée par le patch est bien dans le fichier de la branche (le patch n'est pas périmé)."""
    diff = (RACINE / "taches" / "patch_equipe_assistant.diff").read_text(encoding="utf-8")
    for bloc in diff.split("diff --git a/")[1:]:
        chemin = bloc.split(" ", 1)[0]
        contenu = (RACINE / chemin).read_text(encoding="utf-8")
        for ligne in bloc.splitlines():
            if ligne.startswith("+") and not ligne.startswith("+++") and ligne[1:].strip():
                assert ligne[1:] in contenu, (chemin, ligne)
