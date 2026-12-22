"""Suite 4, tâche 25 : les scripts de préparation des tests à l'écran (tests-ecran/) tournent sans erreur sur une base
neuve, comme celle de démonstration au démarrage (comptes de démonstration et désignations, sans plan ORSEC d'essai).

Les scripts n'appellent que l'API : ici, leur transport est le client de test du serveur. Le job « tests-ecran » de la
CI les lance aussi contre un vrai serveur, un par base neuve.
"""

import importlib
import re
import sys
from pathlib import Path

import pytest

from app.core import database
from app.modules.designations.bascule import CycleService
from app.seed import seed_demo
from tests.conftest import DEMO

DOSSIER = Path(__file__).resolve().parents[2] / "tests-ecran"


def _module(nom: str):
    if str(DOSSIER) not in sys.path:
        sys.path.insert(0, str(DOSSIER))
    return importlib.import_module(nom)


@pytest.fixture
def api(client):
    """Base neuve de démonstration (comme au démarrage avec SEED_DEMO_DATA) et Api des scripts branchée sur le client."""
    with database.new_session() as session:
        seed_demo(session, DEMO)
        CycleService(session).reprendre(demarrage=True)
        session.commit()
    commun = _module("commun")

    def transport(methode, chemin, entetes, corps):
        reponse = client.request(methode, chemin, headers=entetes, content=corps)
        return reponse.status_code, reponse.content

    return commun.Api(transport=transport, mot_de_passe=DEMO, mot_de_passe_admin="Test-Admin-2026!",
                      admin_email="admin@test.dz", bavard=False)


def test_theme1_crise_en_direct(api):
    resultat = _module("theme1_crise").preparer(api)
    assert resultat["plan"].startswith("n° ")
    # Ce qui reste à faire à l'écran attend bien : renfort à décider, demande interne à traiter.
    numero = int(resultat["renfort en attente"].split("module ")[1].rstrip(")"))
    commun = _module("commun")
    a_decider = api.get("/api/demandes-renfort/a-decider", commun.pcf(numero))
    assert [r["id"] for r in a_decider]
    assert api.get("/api/demandes-internes/a-traiter", commun.pcf(1))
    assert len(api.get(f"/api/plans/{resultat['plan'].split()[1]}/messages-pcf", commun.pcf(1))) >= 3


def test_base_pas_propre_arrete_le_script(api):
    theme1 = _module("theme1_crise")
    theme1.preparer(api)
    commun = _module("commun")
    with pytest.raises(commun.ErreurPreparation, match="base n'est pas propre"):
        theme1.preparer(api)


def test_theme2_temps_reel_et_suivi(api):
    theme2 = _module("theme2_temps_reel")
    resultat = theme2.preparer(api)
    plan_id = int(resultat["plan"].split()[1])
    assert resultat["lignes du CSV exporté"] >= 4 * 8
    # Le mode en direct envoie des positions et un signalement (pause nulle : le test ne dure pas).
    avant = len(api.get("/api/signalements/mes", "citoyen.elkseur@cadm.dz"))
    assert theme2.en_direct(api, minutes=0.002, pause_s=0, signalement_toutes_s=0) >= 2
    assert len(api.get("/api/signalements/mes", "citoyen.elkseur@cadm.dz")) > avant
    assert api.get(f"/api/plans/{plan_id}/suivi", "apc.elkseur@cadm.dz")["positions"]


def test_theme3_releve(api):
    resultat = _module("theme3_releve").preparer(api)
    plan_id = int(resultat["plan"].split()[1])
    plan = api.get(f"/api/plans/{plan_id}", "apc.elkseur@cadm.dz")
    assert plan["phase"] == "rehabilitation" and plan["etat"] != "leve"
    restants = [c for c in plan["comptes_rendus"] if c["etat"] != "remis"]
    assert restants and {c["module_numero"] for c in restants} == {7}
    assert resultat["comptes rendus remis"] > 0


def test_theme4_exercice_et_cellule_de_veille(api):
    theme4 = _module("theme4_exercice_veille")
    resultat = theme4.preparer(api)
    apc = "apc.elkseur@cadm.dz"
    plan_id = resultat["plan d'exercice"]
    plan = api.get(f"/api/plans/{plan_id}", apc)
    assert plan["exercice"] is True
    # Le vrai signalement attend la confirmation du PCO, sans marqueur d'exercice.
    alertes = api.get("/api/module/alertes", "resp.m1.elkseur@cadm.dz")
    alerte = next(a for a in alertes if a["id"] == resultat["vrai signalement"])
    assert "[EXERCICE]" not in str(alerte)
    assert [e for e in api.get("/api/exercices", apc) if e["statut"] != "lance"]
    assert [b["reference"] for b in api.get("/api/veille/bulletins", apc)] == [resultat["bulletin de veille"]]
    # Le compte de veille n'est créé qu'une fois.
    assert theme4.compte_veille(api) == theme4.VEILLE


def test_theme5_plans_orsec_commune_et_wilaya(api):
    resultat = _module("theme5_plan_orsec").preparer(api)
    for cle, sg, niveau in (("plan ORSEC de la commune", "sg.elkseur@cadm.dz", "commune"),
                            ("plan ORSEC de la wilaya", "sg.wilaya@cadm.dz", "wilaya")):
        plan_id = int(resultat[cle].split()[1])
        document = api.get(f"/api/plans-orsec/{plan_id}/document", sg)
        assert document["plan"]["niveau"] == niveau
        assert [f["module_numero"] for f in document["fiches"]] == list(range(1, 14))
        assert all(f["etat"] == "validee" and f["responsable"] and len(f["suppleants"]) == 2 and f["membres"]
                   for f in document["fiches"])
        # Le script ne range aucune mission en relèvement : c'est au PCF de le faire à l'écran.
        assert all(not f["missions_releve"] for f in document["fiches"])


def test_nom_de_fichier_accentue_dans_l_en_tete_de_telechargement():
    """Correction relevée par le kit (thème 5) : « ORSEC-BÉJAÏA-V1.pdf » cassait l'export PDF du plan de wilaya."""
    from urllib.parse import unquote

    from app.core.piece_jointe import piece_jointe

    valeur = piece_jointe("ORSEC-BÉJAÏA-V1.pdf")["Content-Disposition"]
    assert valeur.isascii()
    assert 'filename="ORSEC-BEJAIA-V1.pdf"' in valeur
    assert unquote(valeur.split("filename*=UTF-8''")[1]) == "ORSEC-BÉJAÏA-V1.pdf"
    assert piece_jointe("plan.csv")["Content-Disposition"] == 'attachment; filename="plan.csv"'
    racine = Path(__file__).resolve().parents[1] / "app"
    restes = [str(p) for p in racine.rglob("*.py") if "Content-Disposition" in p.read_text(encoding="utf-8")
              and p.name != "piece_jointe.py"]
    assert not restes, restes


def test_theme6_kpi(api):
    resultat = _module("theme6_kpi").preparer(api)
    assert resultat["El Kseur (P/APC)"].startswith("5 signalements, 1 confirmé(s), 1 rejeté, 1 non vérifié(s), "
                                                   "2 interventions actives, prise en charge 40.0 %")
    assert resultat["crise (P/APC)"] == "1 plan réel, 1 exercice"
    # Le wali voit aussi Béjaïa : un signalement de plus que la commune.
    assert resultat["wilaya (wali)"] == "6 signalements, 3 interventions actives"


def test_theme7_interface_en_arabe(api):
    theme7 = _module("theme7_arabe")
    resultat = theme7.preparer(api)
    assert resultat["plan"].startswith("n° ")
    # Le script s'arrête s'il manque une version arabe ; ici, aucune ne manque.
    assert theme7.sans_arabe(api) == []


def test_notifications_du_parcours_arabe_ont_leur_version_arabe():
    """Corrections relevées par le kit (thème 7) : textes composés restés en français dans l'interface arabe."""
    from app.core.traduction import traduire_ar
    from app.seed import TYPES

    # Une valeur insérée vide (aucune précision) ne fait plus échouer le gabarit.
    assert traduire_ar("Point de situation du module 1 (Secours, El Kseur) — plan communal — El Kseur : 0 décès, "
                       "1 blessés, 0 disparus, 4 sinistrés, 0 hébergés.").startswith("نقطة وضع المقياس 1")
    assert traduire_ar("SG (El Kseur), secrétaire général (El Kseur), ouvre la version 1 du plan ORSEC : remplissez la "
                       "fiche du module 2 (responsable, deux suppléants et agents choisis parmi les comptes du module, "
                       "avec leurs deux numéros et leur e-mail ; moyens matériels).")
    # Déclenchement (autorités) et consignes (citoyens), pour chaque nature et chaque niveau.
    for libelle, consignes, *_ in TYPES.values():
        for niveau in ("communal", "de wilaya", "national"):
            quoi = f"Plan {niveau} — El Kseur déclenché ({libelle.lower()})"
            for texte in (f"{quoi}.", f"{quoi}. Consignes : {consignes}"):
                ar = traduire_ar(texte)
                assert ar and not re.search(r"[A-Za-zÀ-ÿ]{4,}", ar.replace("El Kseur", "")), (texte, ar)


def test_ci_execute_chaque_script_de_preparation_sur_une_base_neuve():
    """Suite 4, tâche 25 : la CI lance les scripts (8 en suite 5) contre un vrai serveur, chacun sur une base neuve,
    et suit les branches suite4-*."""
    import yaml

    racine = Path(__file__).resolve().parents[2]
    ci = yaml.safe_load((racine / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    declencheurs = ci.get("on", ci.get(True))["push"]["branches"]
    assert "suite4-*" in declencheurs
    job = ci["jobs"]["tests-ecran"]
    scripts = job["strategy"]["matrix"]["script"]
    attendus = sorted(p.stem for p in (racine / "tests-ecran").glob("theme*.py"))
    # Suite 5, tâche 36 : thème 8 (analyse des photos, avec le faux modèle de vision). Suite 6, tâche 48 : thèmes 10
    # (recherche et dialogue) et 11 (conseiller, avec le faux conseiller) ; le 9 n'a pas de script (consignes seules).
    assert sorted(scripts) == attendus and len(attendus) == 10
    assert job["env"]["DATABASE_URL"].startswith("sqlite:")
    assert job["env"]["TEST_API"].endswith(":8123")
    etapes = "\n".join(str(e.get("run", "")) for e in job["steps"])
    assert "--port 8123" in etapes and "tests-ecran/${{ matrix.script }}.py" in etapes
    assert all(e.get("uses", "").split("@")[0] != "actions/checkout" or e["uses"].endswith("@v5")
               for e in job["steps"])
