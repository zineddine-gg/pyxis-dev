"""Suite 4, tâche 28 : points 1 à 3 de l'audit de conformité.

1. Fiche 05 du document du plan : l'évaluation et le contrôle se font pendant tout le plan (décret 19-59, art. 17),
   sans troisième phase.
2. AUDIT_CONFORMITE.md : le canevas ORSEC 2022 tient lieu du guide de l'art. 13 (choix de l'application).
3. Ordre de priorité de la loi 24-04, art. 68, affiché dans la console du plan et le tableau de situation, en
   français et en arabe ; il ne bloque rien."""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend" / "src"
TEXTE_LOI = (RACINE / "references" / "textes" / "loi_24-04.txt").read_text(encoding="utf-8")


def _src(chemin: str) -> str:
    return (FRONT / chemin).read_text(encoding="utf-8")


def _fonction(source: str, nom: str) -> str:
    debut = source.index(f"function {nom}(")
    return source[debut:source.index("\nfunction ", debut + 1)]


def test_fiche_05_evaluation_et_controle_pendant_tout_le_plan_sans_troisieme_phase():
    canevas = _src("presentation/pro/pages/CanevasFeuilles.tsx")
    releve = _fonction(canevas, "F05Releve")
    assert "المادة 17" in releve and "19-59" in releve
    assert "ليسا مرحلة ثالثة" in releve and "طوال المخطط" in releve
    # Toujours deux phases : urgence (5.أ) et relèvement (5.ب), aucune « 5.ج ».
    fiche05 = _fonction(canevas, "F05Urgence") + releve
    assert "5.أ." in fiche05 and "5.ب." in fiche05 and "5.ج" not in fiche05


def test_audit_le_canevas_2022_tient_lieu_du_guide_de_l_art_13():
    audit = (RACINE / "docs-projet" / "AUDIT_CONFORMITE.md").read_text(encoding="utf-8")
    ligne = next(ligne for ligne in audit.splitlines() if ligne.startswith("| Art. 13 : modalités précisées"))
    assert "tient lieu du guide en attendant l'arrêté" in ligne and ligne.rstrip(" |").endswith("en attendant l'arrêté)")
    assert "choix de l'application" in ligne
    for num in (1, 2, 3):
        assert re.search(rf"^{num}\. \*\*\[Fait, suite 4, tâche 28\]\*\*", audit, re.M)


def _cles(source: str, prefixe: str) -> dict[str, str]:
    return dict(re.findall(rf'"({prefixe}[^"]+)":\s*"([^"]+)"', source))


def test_ordre_de_priorite_de_l_art_68_en_francais_et_en_arabe_dans_l_ordre_de_la_loi():
    source = _src("application/i18n/suite4Textes.ts")
    fr_src, ar_src = source.split("export const S4T_AR")
    fr, ar = _cles(fr_src, "s4t."), _cles(ar_src, "s4t.")
    assert fr.keys() == ar.keys() and all(ar.values())
    # Mots de l'article, dans son ordre (le texte de référence est découpé en colonnes : on compare mot à mot).
    mots_loi = " ".join(TEXTE_LOI.split())
    for n, segment in enumerate(("sauvetage et le secours des personnes", "hébergement provisoires", "gestion rationnelle des aides",
                                 "sécurité des sinistrés", "santé des sinistrés", "eau potable", "énergie"), start=1):
        assert segment in fr[f"s4t.prio.{n}"]
        assert segment.split()[-1] in mots_loi
    assert "art. 68" in fr["s4t.prio.titre"] and "المادة 68" in ar["s4t.prio.titre"]
    composant = _src("presentation/pro/PrioritesSecours.tsx")
    assert "[1, 2, 3, 4, 5, 6, 7]" in composant and "<ol>" in composant
    # Affiché seulement : aucun bouton, aucune route appelée.
    assert "onClick" not in composant and "Api" not in composant
    for page in ("presentation/pro/pages/PlanConsolePage.tsx", "presentation/pro/pages/TableauSituationPage.tsx"):
        assert "<PrioritesSecours />" in _src(page)
    index = _src("application/i18n/index.ts")
    assert "...S4T_FR" in index and "...S4T_AR" in index


def test_la_ci_suit_les_branches_de_la_suite_4():
    """Les branches suite4-* déclenchent la CI (sans cela, la branche de cette tâche n'aurait aucun passage)."""
    from pathlib import Path

    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    declencheurs = ci.split("pull_request:")[0]
    assert '- "suite4-*"' in declencheurs
