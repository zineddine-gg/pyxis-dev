"""Suite 7, tâche 54 : mesures du relèvement visibles en haut des pages (écran seulement, fichiers lus).

Rien ne change côté serveur ni dans les droits : le bloc réutilise la lecture et la saisie existantes de L5
(`/api/plans/{id}/releve`), que test_plan_citoyen_l5 et les tests du relèvement couvrent déjà.
"""

import re
from pathlib import Path

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _lire(chemin: str) -> str:
    return (FRONT / chemin).read_text(encoding="utf-8")


def test_le_bloc_est_en_haut_de_la_console_du_plan_et_ouvert():
    console = _lire("presentation/pro/pages/PlanConsolePage.tsx")
    bloc = console.index("<SuiviReleveMesures key={p.id} planId={p.id} enHaut />")
    # Avant le suivi (bilan, points de situation), les postes, les réquisitions et les modules : en haut.
    assert bloc < console.index("<SuiviPlan key=") < console.index("<ComptesRendusAttendus plan={p} />")
    assert console.count("<SuiviReleveMesures") == 1, "une seule fois, plus en bas de la page"
    assert "!enIntervention && <SuiviReleveMesures" in console
    releve = _lire("presentation/pro/releve.tsx")
    assert "open={enHaut ||" in releve


def test_le_pcf_voit_son_module_en_haut_des_comptes_rendus_avec_un_bouton_remplir():
    page = _lire("presentation/pro/pages/ComptesRendusPage.tsx")
    haut = page.index("plansEnCours.map(")
    assert page.index("<PageHead") < haut < page.index("aRediger.length > 0 &&")
    assert 'user?.role_code === "directeur_module"' in page and "module={c.module_numero}" in page
    releve = _lire("presentation/pro/releve.tsx")
    assert 'compact={enHaut && module !== undefined}' in releve and 't("s7.mr.remplir")' in releve
    # La saisie du compte rendu ouvert reste là (module libéré qui suit sa mesure depuis le compte rendu d'urgence).
    assert "<SuiviReleveMesures planId={compte.plan_id} module={compte.module_numero} />" in page


def test_textes_en_francais_et_en_arabe():
    textes = _lire("application/i18n/suite7.ts")
    fr, ar = textes.split("export const S7_AR")
    for cle in ("s7.mr.titre", "s7.mr.remplir"):
        assert f'"{cle}"' in fr and f'"{cle}"' in ar
    assert re.search(r'"s7\.mr\.titre": "تدابير التعافي', ar)
