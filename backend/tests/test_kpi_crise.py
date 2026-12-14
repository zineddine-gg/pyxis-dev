"""Suite, tâche 10 : le tableau de bord KPI dit s'il y a une crise en cours (plans réels et exercices à part, dans le
périmètre du compte) et se recalcule à chaque lecture ; l'écran se rafraîchit de lui-même pendant la crise."""

import re
from datetime import date, timedelta
from pathlib import Path

from app.core import database
from app.modules.kpi.repository import RAFRAICHISSEMENT_CRISE_SECONDES
from app.modules.plans.models import Plan
from tests.conftest import auth, create_signalement, plan_sans_evacuation, register

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _kpi(client, token, **query):
    aujourdhui = date.today()
    periode = {"debut": (aujourdhui - timedelta(days=6)).isoformat(), "fin": (aujourdhui + timedelta(days=1)).isoformat()}
    res = client.get("/api/kpi/tableau-de-bord", headers=auth(token), params={**periode, **query})
    assert res.status_code == 200, res.text
    return res.json()


def _lever(plan_id: int) -> None:
    with database.new_session() as session:
        session.get(Plan, plan_id).etat = "leve"
        session.commit()


def test_crisis_counts_follow_active_plans_in_the_account_scope(client, demo):
    apc, wali, sg, autre = demo("apc.elkseur"), demo("wali"), demo("sg.elkseur"), demo("apc.a")
    vide = {"plans_actifs": 0, "exercices_actifs": 0, "rafraichissement_secondes": RAFRAICHISSEMENT_CRISE_SECONDES}
    assert _kpi(client, apc)["crise"] == vide
    reel = plan_sans_evacuation("apc.elkseur@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.")
    # Le maire, le wali (plan englobé) et le secrétaire général (sans accès aux plans) voient la crise ; une autre
    # commune ne la voit pas.
    for token in (apc, wali, sg):
        assert _kpi(client, token)["crise"]["plans_actifs"] == 1
    assert _kpi(client, autre)["crise"]["plans_actifs"] == 0
    # Les filtres de l'écran ne cachent pas la crise du périmètre.
    assert _kpi(client, apc, type_code="C1")["crise"]["plans_actifs"] == 1
    # Un exercice est compté à part, jamais avec les plans réels.
    exercice = plan_sans_evacuation("apc.elkseur@cadm.dz", "C2", "Exercice inondation.", exercice=True)
    crise = _kpi(client, apc)["crise"]
    assert crise["plans_actifs"] == 1 and crise["exercices_actifs"] == 1
    # Plans levés : plus de crise, l'écran cesse de se rafraîchir.
    _lever(reel)
    _lever(exercice)
    assert _kpi(client, apc)["crise"] == vide


def test_each_read_recomputes_the_figures(client, demo):
    apc = demo("apc.elkseur")
    avant = _kpi(client, apc)
    assert avant["lu_le"]
    citoyen = register(client, "kpi.crise@test.dz")
    assert create_signalement(client, citoyen).status_code == 201
    apres = _kpi(client, apc)
    assert apres["resume"]["signalements_total"] == avant["resume"]["signalements_total"] + 1
    assert apres["lu_le"] >= avant["lu_le"]


def test_rights_are_unchanged(client, demo):
    citoyen = register(client, "kpi.crise2@test.dz")
    assert client.get("/api/kpi/tableau-de-bord", headers=auth(citoyen)).status_code == 403
    assert client.get("/api/kpi/tableau-de-bord", headers=auth(demo("pcf.m7.elkseur"))).status_code == 403


def test_kpi_screen_refreshes_during_a_crisis_without_blanking():
    page = (FRONT / "presentation" / "pro" / "pages" / "KpiPage.tsx").read_text(encoding="utf-8")
    hook = (FRONT / "application" / "kpi.ts").read_text(encoding="utf-8")
    # Rafraîchissement automatique tant qu'un plan (réel ou exercice) est en cours, à l'intervalle donné par le serveur.
    assert "useRafraichissement(" in page and "crise.rafraichissement_secondes" in page
    assert re.search(r"enCrise\s*=\s*kpi\.crise\.plans_actifs\s*\+\s*kpi\.crise\.exercices_actifs\s*>\s*0", page)
    # Les chiffres restent affichés pendant une actualisation : l'écran « chargement » n'apparaît qu'au premier chargement.
    assert "premierChargement" in page and "{loading ? (" not in page and "{!loading && (" not in page
    assert "useLiveAsync" in hook
    # Textes de l'écran en français ET en arabe.
    i18n = (FRONT / "application" / "i18n" / "kpi.ts").read_text(encoding="utf-8")
    for cle in ("kpi.crise_actualisation", "kpi.crise_exercice", "kpi.mis_a_jour", "kpi.actualisation_en_cours"):
        assert i18n.count(f'"{cle}"') == 2, cle
