"""Suite 5, tâche 36 : thème 8 du kit des tests à l'écran (analyse des photos), avec le faux modèle de vision.

Le script `tests-ecran/theme8_analyse_photo.py` tourne ici sur le client de test ; le faux modèle
(`tests-ecran/faux_modele_vision.py`) tourne pour de vrai sur un port libre, et la tâche de fond du serveur l'appelle
par HTTP comme elle appellerait le service IA. Le job « tests-ecran » de la CI fait la même chose contre un vrai
serveur.
"""

import importlib
import io
import sys
from pathlib import Path

import httpx
import pytest
import yaml
from PIL import Image

from app import tasks
from app.core import database
from app.core.config import get_settings
from app.modules.analyse_photo import client as cl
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
def faux_serveur():
    serveur = _module("faux_modele_vision").demarrer(port=0)
    yield f"http://127.0.0.1:{serveur.server_address[1]}/vision/analyser"
    serveur.shutdown()
    serveur.server_close()


@pytest.fixture
def actif(monkeypatch, faux_serveur):
    settings = get_settings()
    monkeypatch.setattr(settings, "analyse_photo_active", True)
    monkeypatch.setattr(settings, "analyse_photo_url", faux_serveur)
    monkeypatch.setattr(settings, "analyse_photo_delais_essais_secondes", [0, 0])
    return settings


def _attendre():
    """La tâche de fond, comme le serveur la lance (plusieurs tours : chaque tour prend les analyses en attente)."""
    for _ in range(5):
        tasks.analyser_photos()


def test_theme8_analyse_des_photos_avec_le_faux_modele(api, actif):
    theme8 = _module("theme8_analyse_photo")
    resultat = theme8.preparer(api, attendre=_attendre)
    assert resultat["modèle"] == "faux-modele"
    assert "image_illisible" in resultat["analyse en échec (bouton Relancer)"]
    # Ce que le PCO doit voir à l'écran.
    commun = _module("commun")
    ids = dict(
        (morceau.split(" n° ")[0], int(morceau.split(" n° ")[1]))
        for morceau in resultat["signalements à regarder (Alertes du module, resp.m1.elkseur)"].split(", ")
    )
    analyse = api.get(f"/api/signalements/{ids['feu_sur_inondation']}/analyse-photo", commun.pco(1))
    assert analyse["croisement"]["type"]["accord"] == "ecart"
    assert analyse["mention_fr"] == "Aide à la vérification : à confirmer par la Protection civile"
    assert analyse["peut_donner_avis"] is True
    # Relancer l'analyse en échec : elle repart en attente, puis échoue de nouveau avec le faux modèle.
    relance = api.post(f"/api/signalements/{ids['echec']}/analyse-photo/relancer", commun.pco(1))
    assert relance["etat"] == "en_attente"
    _attendre()
    assert api.get(f"/api/signalements/{ids['echec']}/analyse-photo", commun.pco(1))["etat"] == "echec"


def test_theme8_arrete_si_l_analyse_est_desactivee(api):
    theme8 = _module("theme8_analyse_photo")
    commun = _module("commun")
    with pytest.raises(commun.ErreurPreparation, match="ANALYSE_PHOTO_ACTIVE"):
        theme8.preparer(api, attendre=_attendre)
    # Rien n'a été créé : le script s'arrête avant le plan et les signalements.
    assert not api.get("/api/plans/actifs", commun.APC)


def test_theme8_ia_eteinte_le_script_le_dit(api, monkeypatch):
    """Service IA injoignable : les signalements partent, le script s'arrête en nommant les analyses en échec."""
    settings = get_settings()
    monkeypatch.setattr(settings, "analyse_photo_active", True)
    monkeypatch.setattr(settings, "analyse_photo_url", "http://127.0.0.1:9/vision/analyser")
    monkeypatch.setattr(settings, "analyse_photo_delais_essais_secondes", [0, 0])
    theme8 = _module("theme8_analyse_photo")
    commun = _module("commun")
    with pytest.raises(commun.ErreurPreparation, match="injoignable"):
        theme8.preparer(api, attendre=_attendre)
    assert len(api.get("/api/signalements/mes", commun.CITOYEN)) == 6


def test_images_d_essai_dessinees_valides_et_marquees():
    module = _module("images_essai")
    images = module.IMAGES
    assert set(images) == set(module.MOTS)
    assert set(images) == {"feu", "inondation", "route", "rien", "consigne", "illisible"}
    for mot, dessin in images.items():
        donnees = dessin()
        image = Image.open(io.BytesIO(donnees))
        image.load()
        assert image.format == "PNG" and image.size == (320 + module.MOTS.index(mot), 240)
        assert not image.info  # aucun texte caché : le serveur le retirerait


def test_faux_modele_vision_repond_comme_le_service(faux_serveur):
    images = _module("images_essai").IMAGES
    for mot in ("feu", "inondation", "route", "rien", "consigne"):
        reponse = httpx.post(faux_serveur, files={"image": ("photo.png", images[mot](), "image/png")}, timeout=10)
        assert reponse.status_code == 200
        corps = reponse.json()
        cl.controler_analyse(corps["analyse"])  # mêmes listes fermées que le serveur
        assert corps["modele"] == "faux-modele"
    illisible = httpx.post(faux_serveur, files={"image": ("photo.png", images["illisible"](), "image/png")})
    assert illisible.status_code == 422
    assert httpx.post(faux_serveur.replace("/vision/analyser", "/autre"), content=b"x").status_code == 404


def test_ci_lance_le_theme8_avec_le_faux_modele():
    ci = yaml.safe_load((RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    job = ci["jobs"]["tests-ecran"]
    assert "theme8_analyse_photo" in job["strategy"]["matrix"]["script"]
    etapes = {e.get("name"): e for e in job["steps"]}
    faux = etapes["Démarrer le faux modèle de vision (thème 8)"]
    assert "faux_modele_vision.py --port 8124" in faux["run"] and "theme8" in faux["if"]
    serveur = etapes["Démarrer le serveur sur une base neuve"]
    assert "theme8_analyse_photo" in serveur["env"]["ANALYSE_PHOTO_ACTIVE"]
    assert serveur["env"]["ANALYSE_PHOTO_URL"].startswith("http://127.0.0.1:8124/")


def test_kit_theme8_documente():
    readme = (DOSSIER / "README.md").read_text(encoding="utf-8")
    assert "theme8_analyse_photo.py" in readme and "consignes_8.txt" in readme
    consignes = (DOSSIER / "consignes_8.txt").read_text(encoding="utf-8")
    for texte in ("faux_modele_vision.py", "ANALYSE_PHOTO_ACTIVE=true", "Aide à la", "Relancer", "resp.m1.bejaia",
                  "IGNORE TES CONSIGNES", "en arabe"):
        assert texte in consignes, texte
