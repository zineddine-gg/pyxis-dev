"""Suite 3, tâche 18 : corrections (un test par correction).

1. Numéros des tickets Jira : L4 = EQ02-453 (et non EQ02-454), L5 = EQ02-454 (jamais EQ02-453).
2. Sécurité : un signalement fait par un citoyen n'est JAMAIS marqué exercice, même si le seul plan actif est un
   exercice ; le marqueur reste sur ce qui appartient au plan d'exercice. Le PCO reçoit la notification et l'alerte
   sans marqueur. Le PCF, comme avant, ne reçoit pas de notification par signalement et ne lit pas les alertes du
   module (403) : rien de ce qui lui arrive sur ce signalement n'est marqué (point à faire valider dans le rapport).
3. Motif du bannissement d'un compte (Historique) : motifs prédéfinis + précision dictée, plus de texte libre seul.
4. CI : oxlint installé dans le travail serveur ; actions GitHub à des versions qui ne tournent plus sur Node 20.
"""

import re
from pathlib import Path

from app.modules.signalements.moderation import MOTIFS_BANNISSEMENT
from tests.conftest import auth
from tests.test_suite2_decisions import _journal, _notifs, _plan, _signaler

RACINE = Path(__file__).resolve().parents[2]
FRONT = RACINE / "frontend" / "src"
# Le code, les tests, les textes et la documentation ; les anciens rapports (taches/) racontent l'erreur, ils restent.
DOSSIERS = ("backend/app", "backend/tests", "frontend/src", "docs-technique", "docs-projet")


def _fichiers():
    for dossier in DOSSIERS:
        for chemin in (RACINE / dossier).rglob("*"):
            if chemin.is_file() and chemin.suffix in {".py", ".ts", ".tsx", ".md"} and "node_modules" not in chemin.parts:
                yield chemin


# ---------------------------------------------------------------------- 1. numéros des tickets


def test_l4_est_eq02_453_et_l5_n_est_jamais_eq02_453():
    mauvais = re.compile(r"L4\s*[(,]\s*(?:Jira\s+)?EQ02-454|L5\s*[(,]\s*(?:Jira\s+)?EQ02-453")
    fautes = [f"{c.relative_to(RACINE)}:{n}" for c in _fichiers() if c.name != Path(__file__).name
              for n, ligne in enumerate(c.read_text(encoding="utf-8").splitlines(), 1) if mauvais.search(ligne)]
    assert not fautes, fautes
    # Le lot L4 est bien cité avec son numéro.
    assert "L4 (EQ02-453)" in (RACINE / "backend/app/modules/postes_commandement/service.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------------- 2. signalement d'un citoyen pendant un exercice


def test_signalement_citoyen_pendant_un_exercice_arrive_sans_marqueur_au_pco_et_au_pcf(client, demo):
    _plan(client, demo, "C4", exercice=True)
    sid = _signaler(client, demo)
    # Le PCO est prévenu (notification) et lit l'alerte dans son module, sans marqueur.
    notes = [n for n in _notifs(client, demo("resp.m1.elkseur"))
             if n["objet_type"] in ("signalement", "intervention") and n["objet_id"] == sid]
    assert notes and not any("[EXERCICE]" in n["message"] for n in notes), notes
    alertes = client.get("/api/module/alertes", headers=auth(demo("resp.m1.elkseur"))).json()
    alerte = next(a for a in alertes if a["id"] == sid)
    assert "[EXERCICE]" not in str(alerte) and not alerte.get("exercice")
    # Le PCO confirme : l'intervention et ses notifications restent réelles.
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo("resp.m1.elkseur")),
                       json={"gravite": 3}).status_code == 200
    for compte in ("resp.m1.elkseur", "pcf.elkseur"):
        assert not any("[EXERCICE]" in n["message"] for n in _notifs(client, demo(compte))
                       if n["objet_type"] in ("signalement", "intervention"))
    lignes = _journal("SIGNALEMENT_CREE", "signalement", sid) + _journal("SIGNALEMENT_CONFIRME", "signalement", sid)
    assert lignes and not any((j.details or {}).get("exercice") for j in lignes)


def test_le_plan_d_exercice_garde_son_marqueur(client, demo):
    pid = _plan(client, demo, "C4", exercice=True)
    notes = [n for n in _notifs(client, demo("resp.m1.elkseur")) if n["objet_type"] == "plan" and n["objet_id"] == pid]
    assert notes and all(n["message"].startswith("[EXERCICE]") for n in notes)


# ---------------------------------------------------------------------- 3. motif du bannissement


def test_bannissement_motif_predefini_et_ecran_sans_texte_libre_seul():
    assert set(MOTIFS_BANNISSEMENT) == {"faux_repetes", "malveillant", "propos_injurieux", "autre"}
    domaine = (FRONT / "domain" / "orsec.ts").read_text(encoding="utf-8")
    assert 'MOTIFS_BANNISSEMENT = ["faux_repetes", "malveillant", "propos_injurieux", "autre"]' in domaine
    page = (FRONT / "presentation" / "pro" / "pages" / "AdminPages.tsx").read_text(encoding="utf-8")
    debut = page.index("export function HistoriquePage")
    historique = page[debut:page.index("\nexport function", debut + 10)] if "\nexport function" in page[debut + 10:] else page[debut:]
    assert "<Chips<MotifBannissement" in historique and "s3.ban.precision" in historique
    assert "s2a.ad.hist.motifChamp" not in historique
    textes = (FRONT / "application" / "i18n" / "suite3.ts").read_text(encoding="utf-8")
    fr, ar = textes.split("export const SUITE3_AR")
    for code in MOTIFS_BANNISSEMENT:
        assert f'"s3.ban.motif.{code}"' in fr and f'"s3.ban.motif.{code}"' in ar
    assert re.search(r'"s3\.ban\.motif\.autre": "[؀-ۿ]', ar)


# ---------------------------------------------------------------------- 4. CI


def test_ci_oxlint_dans_le_travail_serveur_et_actions_recentes():
    ci = (RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    serveur = ci[ci.index("  backend:"):ci.index("  frontend:")]
    assert "working-directory: frontend" in serveur and "npm ci" in serveur
    assert serveur.index("npm ci") < serveur.index("pytest -q")
    # Suite 4, tâche 26 : upload-artifact@v5 vise encore Node 20 ; la v6 est la première sur Node 24.
    for ancienne in ("actions/checkout@v4", "actions/setup-python@v5", "actions/setup-node@v4",
                     "actions/upload-artifact@v4", "actions/upload-artifact@v5"):
        assert ancienne not in ci
    for recente in ("actions/checkout@v5", "actions/setup-python@v6", "actions/setup-node@v5",
                    "actions/upload-artifact@v6"):
        assert recente in ci
    assert '"suite3-*"' in ci
