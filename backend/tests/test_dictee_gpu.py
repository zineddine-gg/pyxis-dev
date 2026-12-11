"""Dictée sur carte graphique (04/12/2026) : choix du matériel, replis sûrs sur le processeur, essai borné dans le temps."""

import io
import subprocess
import sys
import wave
from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.modules.dictee import gpu
from app.modules.dictee import service as dictee


class _FauxWhisper:
    chargements: list = []
    refuse_cuda = False

    def __init__(self, dossier, **options):
        if options.get("device") == "cuda" and _FauxWhisper.refuse_cuda:
            raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
        _FauxWhisper.chargements.append(options)


@pytest.fixture
def faux_whisper(monkeypatch):
    _FauxWhisper.chargements = []
    _FauxWhisper.refuse_cuda = False
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=_FauxWhisper))
    dictee._vider_cache()
    gpu.oublier()
    yield _FauxWhisper
    dictee._vider_cache()
    gpu.oublier()


def test_carte_graphique_utilisee_si_l_essai_reussit(faux_whisper, monkeypatch):
    monkeypatch.setattr(gpu, "cuda_utilisable", lambda dossier: True)
    dictee._charger("modeles/whisper-small")
    assert faux_whisper.chargements == [{"device": "cuda", "compute_type": "int8_float16", "local_files_only": True}]


def test_echec_sur_la_carte_retombe_sur_le_processeur(faux_whisper, monkeypatch):
    monkeypatch.setattr(gpu, "cuda_utilisable", lambda dossier: True)
    faux_whisper.refuse_cuda = True
    dictee._charger("modeles/whisper-small")
    assert [o["device"] for o in faux_whisper.chargements] == ["cpu"]
    assert faux_whisper.chargements[0]["compute_type"] == "int8"


def test_reglage_cpu_sans_essai(monkeypatch):
    monkeypatch.setattr(get_settings(), "dictee_materiel", "cpu")
    monkeypatch.setattr(gpu, "_essayer", lambda dossier: pytest.fail("aucun essai attendu"))
    gpu.oublier()
    assert gpu.cuda_utilisable("modeles/whisper-small") is False


def test_essai_bloque_arrete_et_processeur(monkeypatch):
    """Un essai qui dépasse le délai est arrêté : processeur, jamais de blocage de l'API."""
    monkeypatch.setattr(get_settings(), "dictee_materiel", "auto")
    monkeypatch.setitem(sys.modules, "ctranslate2", SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.setattr(gpu, "preparer_bibliotheques", lambda: None)  # ne touche pas au PATH de la machine

    def bloque(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs.get("timeout"))

    monkeypatch.setattr(gpu.subprocess, "run", bloque)
    gpu.oublier()
    try:
        assert gpu.cuda_utilisable("modeles/whisper-small") is False
    finally:
        gpu.oublier()


def test_essai_en_echec_ou_sans_carte(monkeypatch):
    monkeypatch.setattr(get_settings(), "dictee_materiel", "auto")
    monkeypatch.setitem(sys.modules, "ctranslate2", SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.setattr(gpu, "preparer_bibliotheques", lambda: None)  # ne touche pas au PATH de la machine
    monkeypatch.setattr(
        gpu.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="RuntimeError: cublas")
    )
    gpu.oublier()
    assert gpu.cuda_utilisable("x") is False
    monkeypatch.setitem(sys.modules, "ctranslate2", SimpleNamespace(get_cuda_device_count=lambda: 0))
    gpu.oublier()
    assert gpu.cuda_utilisable("x") is False
    gpu.oublier()


def test_essai_rate_ne_condamne_que_son_modele(monkeypatch):
    """Un modèle abîmé rate son essai : le modèle suivant refait l'essai ; deux essais ratés au plus, un succès vaut pour tous."""
    monkeypatch.setattr(get_settings(), "dictee_materiel", "auto")
    essais = []

    def essayer(dossier):
        essais.append(dossier)
        return dossier != "abime"

    monkeypatch.setattr(gpu, "_essayer", essayer)
    gpu.oublier()
    try:
        assert gpu.cuda_utilisable("abime") is False
        assert gpu.cuda_utilisable("abime") is False  # pas de nouvel essai pour le même modèle
        assert gpu.cuda_utilisable("turbo") is True
        assert gpu.cuda_utilisable("small") is True  # le succès vaut pour tous, sans nouvel essai
        assert essais == ["abime", "turbo"]
        gpu.desactiver()
        assert gpu.cuda_utilisable("turbo") is False
    finally:
        gpu.oublier()


def _wav(secondes):
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes([16, 0]) * int(16000 * secondes))
    return tampon.getvalue()


def test_carte_qui_lache_en_plein_calcul_repasse_sur_le_processeur(tmp_path, monkeypatch):
    """La carte échoue au calcul (mémoire vidéo prise, pilote réinitialisé) : même dictée refaite sur le processeur,
    carte mise de côté jusqu'au redémarrage, aucune erreur pour l'agent."""
    settings = get_settings()
    for nom, reglage in (("base", "dictee_modele_dir"), ("small", "dictee_modele_precis_dir"), ("turbo", "dictee_modele_turbo_dir")):
        dossier = tmp_path / f"whisper-{nom}"
        dossier.mkdir()
        (dossier / "model.bin").write_bytes(b"0")
        monkeypatch.setattr(settings, reglage, str(dossier))

    class _Whisper:
        def __init__(self, dossier, **options):
            self.device = options["device"]

        def detect_language(self, audio, **_):
            if self.device == "cuda":
                raise RuntimeError("CUDA failed with error out of memory")
            return "fr", 0.9, [("fr", 0.9), ("ar", 0.05)]

        def transcribe(self, audio, **_):
            if self.device == "cuda":
                raise RuntimeError("CUDA failed with error out of memory")
            return iter([SimpleNamespace(text="Route coupée au pont.")]), SimpleNamespace()

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=_Whisper))
    monkeypatch.setattr(gpu, "cuda_utilisable", lambda dossier: not gpu._desactive)
    dictee._vider_cache()
    gpu.oublier()
    try:
        r = dictee.transcrire(_wav(1), 1, "auto")
        assert r["texte"] == "Route coupée au pont." and r["langue"] == "fr"
        assert gpu._desactive is True
        assert dictee.materiel(dictee.TRANSCRIPTION) == "processeur"
        assert dictee.materiel(dictee.DETECTION) == "processeur"
    finally:
        dictee._vider_cache()
        gpu.oublier()
