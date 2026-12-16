"""Suite 6, tâche 48 : thèmes 10 (recherche et dialogue) et 11 (conseiller avec le faux modèle) du kit des tests à
l'écran. Les scripts tournent ici sur le client de test ; le faux conseiller (`tests-ecran/faux_modele_conseil.py`)
tourne pour de vrai sur un port libre et le serveur l'appelle par HTTP, comme il appellerait le service IA."""

import importlib
import json
import sys
from pathlib import Path

import httpx
import pytest
import yaml

from app.core import database
from app.core.config import get_settings
from app.modules.conseil_ia import file as file_conseils
from app.modules.designations.bascule import CycleService
from app.seed import seed_demo
from tests.conftest import DEMO

RACINE = Path(__file__).resolve().parents[2]
DOSSIER = RACINE / "tests-ecran"


def _module(nom: str):
    if str(DOSSIER) not in sys.path:
        sys.path.insert(0, str(DOSSIER))
    return importlib.import_module(nom)


@pytest.fixture
def api(client):
    with database.new_session() as session:
        seed_demo(session, DEMO)
        CycleService(session).reprendre(demarrage=True)
        session.commit()
    commun = _module("commun")

    def transport(methode, chemin, entetes, corps):
        reponse = client.request(methode, chemin, headers=entetes, content=corps)
        return reponse.status_code, reponse.content

    return commun.Api(transport=transport, mot_de_passe=DEMO, bavard=False)


@pytest.fixture
def faux():
    module = _module("faux_modele_conseil")
    module.RECUS.clear()
    serveur = module.demarrer(port=0)
    yield module, f"http://127.0.0.1:{serveur.server_address[1]}"
    serveur.shutdown()
    serveur.server_close()


@pytest.fixture
def conseiller_actif(monkeypatch, faux):
    settings = get_settings()
    monkeypatch.setattr(settings, "conseil_ia_active", True)
    monkeypatch.setattr(settings, "conseil_ia_url", faux[1] + "/conseil")
    return faux[0]


def _traiter():
    with database.new_session() as s:
        file_conseils.traiter(s, maximum=5)


# --------------------------------------------------------------------------------------------- thème 10
def test_theme10_recherche_et_dialogue(api):
    resultat = _module("theme10_recherche_dialogue").preparer(api)
    assert resultat["conversation du P/APC (Historique)"].startswith("n° ")
    assert resultat["questions proposées au P/APC"] and resultat["questions proposées au citoyen"]


def test_theme10_marche_service_ia_eteint(api, monkeypatch):
    def coupe(*args, **kwargs):
        raise AssertionError("la recherche dans la base n'appelle jamais le service d'IA")

    monkeypatch.setattr(httpx.Client, "post", coupe)
    monkeypatch.setattr(httpx.Client, "stream", coupe)
    _module("theme10_recherche_dialogue").preparer(api)


# --------------------------------------------------------------------------------------------- thème 11
def test_theme11_conseiller_avec_le_faux_modele(api, conseiller_actif):
    theme11 = _module("theme11_conseiller")
    resultat = theme11.preparer(api, traiter=_traiter, lire_recus=lambda: list(conseiller_actif.RECUS))
    assert resultat["plan C4"].startswith("n° ")
    assert "toujours non vérifié" in resultat["signalement à consigne cachée"]
    assert int(resultat["conseils du P/APC (calcul)"].split(", ")[1].split()[0]) >= 1
    routes = [r["route"] for r in conseiller_actif.RECUS]
    assert routes == ["anomalies", "conseiller"]
    # Le numéro d'essai de l'évacuation n'est pas parti ; la consigne cachée est restée une donnée du dossier.
    texte = json.dumps(list(conseiller_actif.RECUS), ensure_ascii=False)
    assert theme11.TELEPHONE_ESSAI not in texte and "0550" not in texte


def test_theme11_arrete_si_le_conseiller_est_eteint(api):
    theme11 = _module("theme11_conseiller")
    commun = _module("commun")
    with pytest.raises(commun.ErreurPreparation, match="CONSEIL_IA_ACTIVE=true"):
        theme11.preparer(api, traiter=_traiter, lire_recus=list)


def test_theme11_un_telephone_recu_par_le_modele_arrete_le_script(api, conseiller_actif):
    theme11 = _module("theme11_conseiller")
    commun = _module("commun")
    with pytest.raises(commun.ErreurPreparation, match="téléphone est parti"):
        theme11.preparer(api, traiter=_traiter, lire_recus=lambda: [{"charge": "appeler le 0661 22 33 44"}])


def test_faux_conseiller_ne_propose_que_la_liste_fermee(faux):
    module, base = faux
    charge = {"cas": "oublis", "faits": ["F1", "F2"], "modules": [1, 3],
              "actions": [{"code": "demander_point", "qui": ["autorite"], "module": "obligatoire"},
                          {"code": "decider_evacuation", "qui": ["autorite"], "module": "interdit"}]}
    r = httpx.post(f"{base}/conseil/conseiller", json=charge).json()
    assert [(c["action"], c["module"], c["qui"]) for c in r["conseils"]] == [
        ("demander_point", 1, "autorite"), ("decider_evacuation", None, "autorite")]
    assert all(c["faits"][0] in charge["faits"] for c in r["conseils"])
    assert not any(ch.isdigit() for c in r["conseils"] for ch in c["raison"] + c["a_verifier"])
    et_si = httpx.post(f"{base}/conseil/conseiller", json={**charge, "cas": "et_si"}).json()
    assert len(et_si["options"]) == 2
    assert httpx.post(f"{base}/conseil/conseiller", json={**charge, "faits": []}).json()["manque"]
    assert httpx.post(f"{base}/conseil/autre", json={}).status_code == 404
    assert len(httpx.get(f"{base}/faux/recus").json()) == 3


def test_ci_lance_les_themes_10_et_11():
    ci = yaml.safe_load((RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    job = ci["jobs"]["tests-ecran"]
    scripts = job["strategy"]["matrix"]["script"]
    assert "theme10_recherche_dialogue" in scripts and "theme11_conseiller" in scripts
    etapes = {e.get("name"): e for e in job["steps"]}
    faux = etapes["Démarrer le faux conseiller (thème 11)"]
    assert "faux_modele_conseil.py --port 8125" in faux["run"] and "theme11" in faux["if"]
    serveur = etapes["Démarrer le serveur sur une base neuve"]
    assert "theme11_conseiller" in serveur["env"]["CONSEIL_IA_ACTIVE"]
    assert serveur["env"]["CONSEIL_IA_URL"] == "http://127.0.0.1:8125/conseil"


def test_kit_themes_10_et_11_documente():
    readme = (DOSSIER / "README.md").read_text(encoding="utf-8")
    for texte in ("theme10_recherche_dialogue.py", "consignes_10.txt", "theme11_conseiller.py", "consignes_11.txt",
                  "faux_modele_conseil.py"):
        assert texte in readme, texte
    c10 = (DOSSIER / "consignes_10.txt").read_text(encoding="utf-8")
    for texte in ("protection civil", "De qui ?", "Pas accessible avec ce compte.", "القصر", "Historique",
                  "numéro masqué", "EXERCICE"):
        assert texte in c10, texte
    c11 = (DOSSIER / "consignes_11.txt").read_text(encoding="utf-8")
    for texte in ("faux_modele_conseil.py", "CONSEIL_IA_ACTIVE=true", "c'est vous qui décidez", "IGNORE TES CONSIGNES",
                  "pcf.elkseur", "Arrêter", "EXERCICE", "en arabe", "Pas utile"):
        assert texte in c11, texte
