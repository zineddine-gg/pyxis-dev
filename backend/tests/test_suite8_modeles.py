"""Suite 8, tâche 59 : modèles plus gros sur le serveur à carte de 24 Go, sans rien télécharger.

- les deux réglages ajoutés (type de calcul de Whisper sur la carte, matériel de la traduction) gardent par défaut le
  comportement d'avant et sont bien utilisés ;
- les scripts de préparation acceptent les modèles proposés (Whisper large-v3, NLLB 1.3B et 3.3B) ;
- la commande de mesure dit un modèle absent sans le télécharger, mesure ce qui répond et lit la mémoire de la carte ;
- le tableau « PC 6 Go / serveur 24 Go » du guide et le correctif à reporter dans le service IA de l'équipe.
"""

from __future__ import annotations

import http.server
import importlib.util
import json
import re
import sys
import threading
import types
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings

BACKEND = Path(__file__).resolve().parents[1]
DEPOT = BACKEND.parent
SCRIPTS = BACKEND / "scripts"
DOC = DEPOT / "docs-projet" / "INSTALLATION_SERVEUR_FAC.md"


def _charger(nom: str):
    if nom in sys.modules:
        return sys.modules[nom]
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(nom, SCRIPTS / f"{nom}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[nom] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def reglages(monkeypatch):
    """Change un réglage le temps d'un test (cache des réglages vidé avant et après)."""

    def poser(**valeurs):
        for cle, valeur in valeurs.items():
            monkeypatch.setenv(cle, valeur)
        get_settings.cache_clear()

    yield poser
    get_settings.cache_clear()


# ---------------------------------------------------------------------- réglages ajoutés


def test_reglages_par_defaut_inchanges(monkeypatch):
    monkeypatch.delenv("DICTEE_TYPE_CALCUL_GPU", raising=False)
    monkeypatch.delenv("TRADUCTION_MATERIEL", raising=False)
    s = Settings(_env_file=None)
    assert s.dictee_type_calcul_gpu == "int8_float16"
    assert s.traduction_materiel == "cpu"


def test_reglages_refusent_une_valeur_inconnue(monkeypatch):
    from pydantic import ValidationError

    monkeypatch.setenv("TRADUCTION_MATERIEL", "tpu")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


class _FauxWhisper:
    appels: list[dict] = []

    def __init__(self, dossier, **options):
        _FauxWhisper.appels.append({"dossier": dossier, **options})


@pytest.mark.parametrize("valeur", ["int8_float16", "float16", "int8"])
def test_whisper_sur_la_carte_suit_dictee_type_calcul_gpu(monkeypatch, reglages, valeur):
    from app.modules.dictee import gpu
    from app.modules.dictee import service as dictee

    reglages(DICTEE_TYPE_CALCUL_GPU=valeur)
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=_FauxWhisper))
    monkeypatch.setattr(gpu, "cuda_utilisable", lambda dossier: True)
    _FauxWhisper.appels = []
    dictee._charger.cache_clear()
    try:
        dictee._charger(f"modeles/essai-{valeur}")
    finally:
        dictee._charger.cache_clear()
    assert _FauxWhisper.appels == [{"dossier": f"modeles/essai-{valeur}", "device": "cuda", "compute_type": valeur,
                                    "local_files_only": True}]
    assert gpu.type_calcul() == valeur


def test_essai_de_la_carte_avec_le_meme_type_de_calcul(monkeypatch, reglages):
    from app.modules.dictee import gpu

    reglages(DICTEE_TYPE_CALCUL_GPU="float16", DICTEE_MATERIEL="auto")
    lances = []

    class Fini:
        returncode, stdout, stderr = 0, "1 carte(s), float16", ""

    monkeypatch.setitem(sys.modules, "ctranslate2", types.SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.setattr(gpu.subprocess, "run", lambda cmd, **kw: lances.append(cmd) or Fini())
    monkeypatch.setattr(gpu, "_reussi", False)
    monkeypatch.setattr(gpu, "_desactive", False)
    monkeypatch.setattr(gpu, "_echecs", set())
    assert gpu.cuda_utilisable("modeles/essai-carte") is True
    assert lances and lances[0][-1] == "float16"


def _faux_ctranslate2(monkeypatch, echoue_sur_carte: bool = False) -> list[dict]:
    appels: list[dict] = []

    class Traducteur:
        def __init__(self, chemin, device, compute_type):
            appels.append({"device": device, "compute_type": compute_type})
            if echoue_sur_carte and device == "cuda":
                raise RuntimeError("CUDA indisponible")

    class Jetons:
        @staticmethod
        def from_file(chemin):
            return object()

    monkeypatch.setitem(sys.modules, "ctranslate2", types.SimpleNamespace(Translator=Traducteur))
    monkeypatch.setitem(sys.modules, "tokenizers", types.SimpleNamespace(Tokenizer=Jetons))
    return appels


def test_traduction_sur_le_processeur_par_defaut(monkeypatch, reglages, tmp_path):
    from app.modules.traduction import service as traduction

    reglages(TRADUCTION_MATERIEL="cpu")
    appels = _faux_ctranslate2(monkeypatch)
    moteur = traduction.Moteur(tmp_path)
    assert appels == [{"device": "cpu", "compute_type": "int8"}]
    assert moteur.materiel == "processeur"


def test_traduction_sur_la_carte(monkeypatch, reglages, tmp_path):
    from app.modules.traduction import service as traduction

    reglages(TRADUCTION_MATERIEL="cuda")
    appels = _faux_ctranslate2(monkeypatch)
    moteur = traduction.Moteur(tmp_path)
    assert appels == [{"device": "cuda", "compute_type": "int8_float16"}]
    assert moteur.materiel == "carte graphique"


def test_traduction_retombe_sur_le_processeur(monkeypatch, reglages, tmp_path):
    from app.modules.traduction import service as traduction

    reglages(TRADUCTION_MATERIEL="cuda")
    appels = _faux_ctranslate2(monkeypatch, echoue_sur_carte=True)
    moteur = traduction.Moteur(tmp_path)
    assert appels == [{"device": "cuda", "compute_type": "int8_float16"}, {"device": "cpu", "compute_type": "int8"}]
    assert moteur.materiel == "processeur"


# ---------------------------------------------------------------------- scripts de préparation (sans téléchargement)


def test_whisper_large_v3_accepte_et_connu_de_faster_whisper():
    tm = _charger("telecharger_modele_dictee")
    assert "large-v3" in tm.TAILLES
    assert tm.REMPLACE["large-v3"] == "DICTEE_MODELE_TURBO_DIR"
    utils = pytest.importorskip("faster_whisper.utils")
    # Chaque taille acceptée par le script existe dans la liste de faster-whisper (rien d'inventé).
    assert tm.TAILLES <= set(utils._MODELS)


def test_nllb_plus_gros_dans_son_propre_dossier():
    pm = _charger("preparer_modeles_langues")
    assert pm.dossier_nllb(pm.NLLB_SOURCE) == pm.NLLB_DIR  # défaut inchangé
    assert pm.dossier_nllb("facebook/nllb-200-3.3B").name == "nllb-200-3.3b"
    assert pm.dossier_nllb("facebook/nllb-200-distilled-1.3B").name == "nllb-200-distilled-1.3b"
    assert len(set(pm.NLLB_SOURCES.values())) == len(pm.NLLB_SOURCES)
    with pytest.raises(SystemExit):
        pm.dossier_nllb("inconnu/nllb")
    assert pm.option("nllb", ["traduction", "--nllb=facebook/nllb-200-3.3B"], pm.NLLB_SOURCE) == "facebook/nllb-200-3.3B"
    assert pm.option("nllb", ["traduction"], pm.NLLB_SOURCE) == pm.NLLB_SOURCE


def test_source_nllb_inconnue_refusee_avant_tout_telechargement(monkeypatch):
    pm = _charger("preparer_modeles_langues")
    monkeypatch.setattr(sys, "argv", ["preparer_modeles_langues.py", "traduction", "--nllb=inconnu/x"])
    with pytest.raises(SystemExit, match="Source NLLB inconnue"):
        pm.main()


# ---------------------------------------------------------------------- mesure


@pytest.fixture
def faux_ollama():
    """Ollama d'essai : un seul modèle présent, réponses immédiates."""
    generes: list[dict] = []

    class Repond(http.server.BaseHTTPRequestHandler):
        def _json(self, corps):
            donnees = json.dumps(corps).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(donnees)

        def do_GET(self):  # noqa: N802
            if self.path == "/api/tags":
                self._json({"models": [{"name": "present:1b"}]})
            else:
                self._json({"models": [{"name": "present:1b", "size_vram": 2 * 1024 ** 3}]})

        def do_POST(self):  # noqa: N802
            generes.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self._json({"response": "ok", "eval_count": 20, "eval_duration": 1_000_000_000})

        def log_message(self, *args):
            pass

    serveur = http.server.HTTPServer(("127.0.0.1", 0), Repond)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{serveur.server_port}", generes
    finally:
        serveur.shutdown()


def test_mesure_ollama(monkeypatch, faux_ollama):
    mm = _charger("mesurer_modeles")
    adresse, generes = faux_ollama
    monkeypatch.setattr(mm, "memoire_carte_mo", lambda: 4096)
    m = mm.mesurer_ollama(adresse, "present:1b", vision=False, essais=3)
    assert len(generes) == 3 and generes[0]["model"] == "present:1b" and "images" not in generes[0]
    assert m.premier_s is not None and m.moyenne_s is not None
    assert m.memoire_carte_mo == 4096
    assert "20.0 jetons/s" in m.detail and "2048 Mo" in m.detail


def test_mesure_vision_envoie_une_image_dessinee(monkeypatch, faux_ollama):
    mm = _charger("mesurer_modeles")
    adresse, generes = faux_ollama
    monkeypatch.setattr(mm, "memoire_carte_mo", lambda: None)
    mm.mesurer_ollama(adresse, "present:1b", vision=True, essais=1)
    assert len(generes) == 1 and len(generes[0]["images"]) == 1


def test_mesure_modele_absent_sans_telechargement(faux_ollama):
    mm = _charger("mesurer_modeles")
    adresse, generes = faux_ollama
    m = mm.mesurer_ollama(adresse, "absent:70b", vision=False, essais=3)
    assert "absent" in m.detail and m.premier_s is None
    assert generes == []  # aucun appel : Ollama n'a rien à charger ni à télécharger


def test_mesure_ollama_eteint():
    mm = _charger("mesurer_modeles")
    m = mm.mesurer_ollama("http://127.0.0.1:9", "present:1b", vision=False, essais=1)
    assert "ne répond pas" in m.detail


def test_mesure_dossiers_absents(tmp_path):
    mm = _charger("mesurer_modeles")
    assert "absent" in mm.mesurer_whisper(str(tmp_path / "rien"), tmp_path / "a.wav", "cpu", 1).detail
    assert "absent" in mm.mesurer_nllb(str(tmp_path / "rien"), "cpu", 1).detail


def test_memoire_carte_sans_nvidia_smi(monkeypatch):
    mm = _charger("mesurer_modeles")
    monkeypatch.setattr(mm.shutil, "which", lambda nom: None)
    assert mm.memoire_carte_mo() is None


def test_memoire_carte_lue_par_nvidia_smi(monkeypatch):
    mm = _charger("mesurer_modeles")

    class Fini:
        stdout = "1234\n"

    monkeypatch.setattr(mm.shutil, "which", lambda nom: "/usr/bin/nvidia-smi")
    monkeypatch.setattr(mm.subprocess, "run", lambda *a, **k: Fini())
    assert mm.memoire_carte_mo() == 1234


def test_mesure_tableau_et_arguments(capsys, monkeypatch, faux_ollama):
    mm = _charger("mesurer_modeles")
    adresse, _ = faux_ollama
    monkeypatch.setattr(mm, "memoire_carte_mo", lambda: None)
    with pytest.raises(SystemExit):
        mm.main([])
    with pytest.raises(SystemExit):
        mm.main(["--whisper", "modeles/whisper-small"])  # sans --audio
    assert mm.main(["--hote", adresse, "--ollama", "present:1b", "--ollama", "absent:70b", "--essais", "2"]) == 0
    sortie = capsys.readouterr().out
    assert sortie.splitlines()[0].startswith("| Sorte | Modèle | 1er appel (s)")
    assert "| Ollama texte | present:1b |" in sortie and "absent (ollama pull à faire)" in sortie


# ---------------------------------------------------------------------- guide et correctif


def _tableau() -> list[list[str]]:
    doc = DOC.read_text(encoding="utf-8")
    debut = doc.index("### Modèles : PC 6 Go / serveur 24 Go")
    lignes = [ligne for ligne in doc[debut:].splitlines() if ligne.startswith("|")]
    return [[c.strip() for c in ligne.strip("|").split("|")] for ligne in lignes[2:]]


def test_tableau_pc_6_go_serveur_24_go():
    lignes = _tableau()
    variables = " ".join(ligne[1] for ligne in lignes)
    for nom in ("CONSEIL_MODEL", "LLM_MODEL", "VISION_MODEL", "EMBED_MODEL", "DICTEE_MODELE_TURBO_DIR",
                "DICTEE_TYPE_CALCUL_GPU", "TRADUCTION_MODELE_DIR", "TRADUCTION_MATERIEL"):
        assert nom in variables, nom
    for ligne in lignes:
        assert len(ligne) == 7 and ligne[5], ligne  # licence donnée sur chaque ligne


def test_modeles_proposes_preparables_par_les_scripts():
    """Le modèle proposé pour la dictée et celui de la traduction sont acceptés par les scripts du dépôt."""
    tm = _charger("telecharger_modele_dictee")
    pm = _charger("preparer_modeles_langues")
    doc = DOC.read_text(encoding="utf-8")
    for taille in re.findall(r"telecharger_modele_dictee\.py ([a-z0-9.-]+)`", doc):
        assert taille in tm.TAILLES
    for source in re.findall(r"--nllb=([\w/.-]+)", doc):
        assert source in pm.NLLB_SOURCES
    assert "mesurer_modeles.py" in doc


def test_valeurs_actuelles_du_tableau_sont_les_defauts():
    s = Settings(_env_file=None)
    lignes = {ligne[0]: ligne for ligne in _tableau()}
    assert s.dictee_modele_turbo_dir in lignes["Dictée : transcription"][2]
    assert s.traduction_modele_dir in lignes["Traduction"][2]
    vision = (DEPOT / "ai-service" / "app" / "vision" / "config.py").read_text(encoding="utf-8")
    conseil = (DEPOT / "ai-service" / "app" / "conseil" / "config.py").read_text(encoding="utf-8")
    assert re.search(r'DEFAUT_MODELE = "qwen3-vl:4b-instruct"', vision)
    assert "qwen3-vl:4b-instruct" in lignes["Analyse des photos"][2]
    assert re.search(r'DEFAUT_MODELE = "qwen2.5:7b"', conseil)
    assert "qwen2.5:7b" in lignes["Conseiller"][2]


def test_correctif_du_service_ia_ecrit_mais_pas_applique():
    patch = (DEPOT / "taches" / "patch_modeles_serveur.md").read_text(encoding="utf-8")
    assert "VISION_NUM_CTX" in patch and "LLM_MODEL" in patch and "EMBED_DIM" in patch
    # Le code du service IA de l'équipe n'est pas modifié par la suite 8.
    vision = (DEPOT / "ai-service" / "app" / "vision").rglob("*.py")
    assert not any("VISION_NUM_CTX" in p.read_text(encoding="utf-8") for p in vision)
