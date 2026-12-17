"""Dictée vocale (EQ02-145, 146) avec un moteur simulé, et métriques Prometheus (KPI-05)."""

import importlib.util
import io
import math
import struct
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import metrics
from app.modules.dictee import service as dictee
from tests.conftest import auth, login

np = pytest.importorskip("numpy")

# Suite 4 (CI) : ces tests passent par `dictee.etat()`, qui vérifie d'abord que la bibliothèque faster-whisper est
# installée. Sans elle (poste de développement sans dictée), ils sont sautés au lieu d'échouer ; la CI l'installe.
avec_faster_whisper = pytest.mark.skipif(
    importlib.util.find_spec("faster_whisper") is None, reason="bibliothèque faster-whisper non installée"
)


def _wav(secondes: float, frequence: int = 16000, canaux: int = 1, largeur: int = 2) -> bytes:
    """Petit fichier WAV (sinusoïde) comme celui qu'envoie le navigateur."""
    tampon = io.BytesIO()
    n = int(secondes * frequence)
    with wave.open(tampon, "wb") as w:
        w.setnchannels(canaux)
        w.setsampwidth(largeur)
        w.setframerate(frequence)
        if largeur == 2:
            trame = b"".join(struct.pack("<h", int(8000 * math.sin(i / 20))) * canaux for i in range(n))
        else:
            trame = bytes(128 + int(60 * math.sin(i / 20)) for i in range(n)) * canaux
        w.writeframes(trame)
    return tampon.getvalue()


class _MoteurSimule:
    def __init__(self):
        self.appels = []

    def detect_language(self, audio, **_):
        return "ar", 0.9, [("ar", 0.9), ("fr", 0.05), ("en", 0.01)]

    def transcribe(self, audio, language, **options):
        self.appels.append((audio, language))
        self.options = options
        return iter([SimpleNamespace(text=" Feu de forêt "), SimpleNamespace(text="au-dessus du village.")]), SimpleNamespace()


def _envoyer(client, token, contenu, **data):
    return client.post("/api/dictee", headers=auth(token), files={"audio": ("dictee.wav", contenu, "audio/wav")}, data=data)


def test_dictation_is_disabled_with_an_explanation_when_no_model(client, demo, monkeypatch):
    monkeypatch.setattr(dictee, "etat", lambda: (False, "Dictée indisponible : modèle absent."))
    monkeypatch.setattr(dictee.kabyle, "etat", lambda: (False, "Dictée en kabyle indisponible."))
    dictee._moteur.cache_clear()
    token = demo("resp.m1.elkseur")
    etat = client.get("/api/dictee/etat", headers=auth(token)).json()
    assert etat == {"disponible": False, "message": "Dictée indisponible : modèle absent.", "duree_max_secondes": 60,
                    "langues": ["ar", "en", "fr"], "arabe_renforce": False, "kabyle": False,
                    "darija": False, "modele_transcription": None, "modele_detection": None}
    res = _envoyer(client, token, _wav(1), duree="1")
    assert res.status_code == 503 and "indisponible" in res.json()["detail"]
    dictee._moteur.cache_clear()


def test_dictation_transcribes_locally_and_refuses_over_60_seconds(client, demo, monkeypatch):
    moteur = _MoteurSimule()
    monkeypatch.setattr(dictee, "_moteur", lambda langue="fr": moteur)
    token = demo("agent.m1.elkseur")
    res = _envoyer(client, token, _wav(4.2), duree="4.2", langue="ar")
    assert res.status_code == 200, res.text
    assert res.json() == {"texte": "Feu de forêt au-dessus du village.", "langue": "ar", "duree": 4.2}
    audio, langue = moteur.appels[0]
    # Le moteur reçoit des échantillons mono à 16 kHz, en mémoire (rien n'est écrit sur le disque).
    assert langue == "ar" and audio.dtype == np.float32 and len(audio) == int(4.2 * 16000)
    # Arabe : vocabulaire du domaine en arabe donné au moteur (sprint 4, D4).
    assert "الحماية المدنية" in moteur.options["initial_prompt"]
    # Refus au-delà de 60 secondes : durée annoncée, ou durée réelle mesurée sur l'audio.
    trop = _envoyer(client, token, _wav(1), duree="75")
    assert trop.status_code == 422 and "60 secondes" in trop.json()["detail"]
    menteur = _envoyer(client, token, _wav(61, frequence=8000, largeur=1), duree="5")
    assert menteur.status_code == 422 and "60 secondes" in menteur.json()["detail"]
    assert len(moteur.appels) == 1
    # Vide, illisible, trop court, sans compte.
    assert _envoyer(client, token, b"").status_code == 422
    illisible = _envoyer(client, token, b"RIFF" + b"x" * 200)
    assert illisible.status_code == 422 and "illisible" in illisible.json()["detail"]
    assert _envoyer(client, token, _wav(0.05)).json()["texte"] == ""
    assert client.post("/api/dictee", files={"audio": ("a.wav", _wav(1), "audio/wav")}).status_code == 401


def test_wav_decoding_handles_stereo_other_rates_and_widths():
    stereo = dictee.decoder(_wav(1, frequence=44100, canaux=2))
    assert stereo.dtype == np.float32 and abs(len(stereo) - 16000) <= 1 and float(np.abs(stereo).max()) <= 1.0
    huit_bits = dictee.decoder(_wav(0.5, frequence=8000, largeur=1))
    assert abs(len(huit_bits) - 8000) <= 1
    with pytest.raises(Exception, match="illisible"):
        dictee.decoder(b"pas de l'audio")


def test_engine_failure_is_reported_as_unavailable(client, demo, monkeypatch):
    class _EnPanne:
        def transcribe(self, *_, **__):
            raise RuntimeError("moteur en panne")

    monkeypatch.setattr(dictee, "_moteur", lambda langue="fr": _EnPanne())
    res = _envoyer(client, demo("apc.elkseur"), _wav(1))
    assert res.status_code == 503 and "clavier" in res.json()["detail"]


def test_dictation_reports_missing_library(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "faster_whisper":
            raise ImportError
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    disponible, message = dictee.etat()
    assert disponible is False and "faster-whisper" in message


def test_real_engine_returns_no_text_for_silence():
    """Avec le vrai moteur (s'il est installé sur le poste) : un silence ne produit aucun texte."""
    if not dictee.etat()[0]:
        pytest.skip("moteur de dictée non installé")
    dictee._moteur.cache_clear()
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000 * 2)
    assert dictee.transcrire(tampon.getvalue(), 2, "fr")["texte"] == ""


def test_prometheus_metrics_and_percentiles(client, demo):
    token = demo("wali")
    for _ in range(5):
        assert client.get("/api/situation/publique").status_code == 200
    client.get("/api/plans/actifs", headers=auth(token))
    # Suite 3, tâche 21 : /metrics réservé à l'administrateur (ou au jeton METRICS_TOKEN).
    texte = client.get("/metrics", headers=auth(login(client, "admin@test.dz", "Test-Admin-2026!"))).text
    assert 'cadm_http_requests_total{method="GET",route="/api/situation/publique",status="200"}' in texte
    assert 'cadm_http_request_duration_seconds_bucket{route="/api/situation/publique",le="+Inf"}' in texte
    p95 = metrics.percentile("/api/situation/publique", 95)
    assert p95 is not None and p95 >= 0
    assert metrics.percentile("/route/inexistante", 95) is None


@pytest.fixture
def modeles_essai(tmp_path, monkeypatch):
    """Trois dossiers de modèles vides (base, small, turbo) désignés par les réglages ; « installer(nom) » y pose un
    model.bin. Les modèles chargés et les échecs de chargement sont oubliés avant et après le test."""
    from app.core.config import get_settings

    settings = get_settings()
    dossiers = {nom: tmp_path / f"whisper-{nom}" for nom in ("base", "small", "large-v3-turbo")}
    for dossier in dossiers.values():
        dossier.mkdir()
    monkeypatch.setattr(settings, "dictee_modele_dir", str(dossiers["base"]))
    monkeypatch.setattr(settings, "dictee_modele_precis_dir", str(dossiers["small"]))
    monkeypatch.setattr(settings, "dictee_modele_turbo_dir", str(dossiers["large-v3-turbo"]))
    dictee._moteur.cache_clear()

    def installer(*noms):
        for nom in noms:
            (dossiers[nom] / "model.bin").write_bytes(b"0")

    yield SimpleNamespace(installer=installer, **{nom.replace("-", "_").replace(".", "_"): d for nom, d in dossiers.items()})
    dictee._illisibles.clear()


def _faux_chargeur(monkeypatch, illisibles=()):
    """Remplace le chargement réel : un moteur simulé par dossier (gardé comme le fait le cache), ou une erreur pour les
    dossiers « illisibles ». Renvoie la liste des chargements effectifs et les moteurs par nom de dossier."""
    charges, moteurs = [], {}

    def charger(dossier):
        nom = Path(dossier).name
        if nom in illisibles:
            raise RuntimeError("model.bin abîmé")
        if nom not in moteurs:
            charges.append(nom)
            moteurs[nom] = _MoteurSimule()
        return moteurs[nom]

    monkeypatch.setattr(dictee, "_charger", charger)
    return charges, moteurs


@avec_faster_whisper
def test_turbo_transcribes_and_small_recognises_the_language(modeles_essai, monkeypatch):
    """Décision « on passe à turbo » : transcription fr/ar/en par large-v3-turbo, langue reconnue par small."""
    modeles_essai.installer("base", "small", "large-v3-turbo")
    assert dictee._dossier_modele(dictee.DETECTION) == modeles_essai.small
    assert dictee._dossier_modele(dictee.TRANSCRIPTION) == modeles_essai.large_v3_turbo
    assert dictee.modeles() == {"detection": "whisper-small", "transcription": "whisper-large-v3-turbo"}
    assert dictee.arabe_renforce() and dictee.etat()[0]
    charges, moteurs = _faux_chargeur(monkeypatch)
    echantillons = dictee.decoder(_wav(2))
    # Mode « Auto » : small reconnaît l'arabe, turbo transcrit en arabe avec le vocabulaire arabe.
    resultat = dictee.transcrire(_wav(2), 2, "auto")
    assert resultat["langue"] == "ar" and resultat["texte"] == "Feu de forêt au-dessus du village."
    assert moteurs["whisper-large-v3-turbo"].appels[-1][1] == "ar" and not moteurs["whisper-small"].appels
    assert "الحماية المدنية" in moteurs["whisper-large-v3-turbo"].options["initial_prompt"]
    # Langue imposée (français, anglais) : turbo seul, sans détection.
    for langue in ("fr", "en"):
        assert dictee.transcrire(_wav(2), 2, langue)["langue"] == langue
        assert moteurs["whisper-large-v3-turbo"].appels[-1][1] == langue
    assert len(echantillons) == 32000 and sorted(charges) == ["whisper-large-v3-turbo", "whisper-small"]


@avec_faster_whisper
def test_model_fallbacks_never_give_a_500(modeles_essai, monkeypatch):
    """Replis : turbo absent ou incomplet → small ; small absent → turbo reconnaît aussi la langue ; ni l'un ni
    l'autre → base ; modèle illisible → le suivant ; rien de chargeable → 503 expliqué."""
    detection = lambda: dictee._dossier_modele(dictee.DETECTION).name  # noqa: E731
    transcription = lambda: dictee._dossier_modele(dictee.TRANSCRIPTION).name  # noqa: E731
    # Aucun model.bin (téléchargements interrompus) : base partout, rien de « renforcé ».
    assert (detection(), transcription()) == ("whisper-base", "whisper-base") and not dictee.arabe_renforce()
    modeles_essai.installer("base", "small")
    assert (detection(), transcription()) == ("whisper-small", "whisper-small") and dictee.arabe_renforce()
    (modeles_essai.small / "model.bin").unlink()
    modeles_essai.installer("large-v3-turbo")
    assert (detection(), transcription()) == ("whisper-large-v3-turbo", "whisper-large-v3-turbo")
    modeles_essai.installer("small")
    # Turbo illisible au chargement : small prend le relais pour la transcription, et l'état le dit.
    charges, _ = _faux_chargeur(monkeypatch, illisibles={"whisper-large-v3-turbo"})
    assert dictee._moteur(dictee.TRANSCRIPTION) is dictee._moteur(dictee.DETECTION)
    assert charges == ["whisper-small"] and transcription() == "whisper-small" and dictee.arabe_renforce()
    assert dictee.transcrire(_wav(2), 2, "fr")["langue"] == "fr"
    # Plus rien de chargeable : 503 (DicteeIndisponible), pas d'erreur 500.
    dictee._illisibles.clear()
    _faux_chargeur(monkeypatch, illisibles={"whisper-large-v3-turbo", "whisper-small", "whisper-base"})
    with pytest.raises(dictee.DicteeIndisponible, match="aucun modèle"):
        dictee.transcrire(_wav(2), 2, "auto")
    # Aucun dossier du tout : dictée indisponible avec une explication.
    for dossier in (modeles_essai.base, modeles_essai.small, modeles_essai.large_v3_turbo):
        (dossier / "model.bin").unlink()
    modeles_essai.base.rmdir()
    disponible, message = dictee.etat()
    assert not disponible and "whisper-base" in message


@avec_faster_whisper
def test_status_reports_the_models_in_use(client, demo, modeles_essai):
    """GET /api/dictee/etat : modèles de transcription et de détection, en plus des champs déjà lus par le front."""
    modeles_essai.installer("base", "small", "large-v3-turbo")
    token = demo("agent.m1.elkseur")
    etat = client.get("/api/dictee/etat", headers=auth(token)).json()
    assert etat["disponible"] and etat["arabe_renforce"] and etat["langues"][:3] == ["ar", "en", "fr"]
    assert etat["modele_transcription"] == "whisper-large-v3-turbo" and etat["modele_detection"] == "whisper-small"
    (modeles_essai.large_v3_turbo / "model.bin").unlink()
    etat = client.get("/api/dictee/etat", headers=auth(token)).json()
    assert etat["modele_transcription"] == "whisper-small" and etat["modele_detection"] == "whisper-small"


def test_old_setting_dictee_modele_ar_dir_still_names_the_small_model(tmp_path, monkeypatch):
    """Un .env de coéquipier écrit au sprint 4 (DICTEE_MODELE_AR_DIR) reste valable : il désigne le modèle small."""
    from app.core.config import Settings

    for nom in ("DICTEE_MODELE_AR_DIR", "DICTEE_MODELE_PRECIS_DIR", "DICTEE_MODELE_TURBO_DIR"):
        monkeypatch.delenv(nom, raising=False)
    assert Settings(_env_file=None).dictee_modele_precis_dir == "modeles/whisper-small"
    assert Settings(_env_file=None).dictee_modele_turbo_dir == "modeles/whisper-large-v3-turbo"
    env = tmp_path / ".env"
    env.write_text("DICTEE_MODELE_AR_DIR=modeles/whisper-small-equipe\n", encoding="utf-8")
    assert Settings(_env_file=env).dictee_modele_precis_dir == "modeles/whisper-small-equipe"
    monkeypatch.setenv("DICTEE_MODELE_AR_DIR", "modeles/ancien")
    assert Settings(_env_file=None).dictee_modele_precis_dir == "modeles/ancien"
    # Le nouveau nom l'emporte si les deux sont donnés.
    monkeypatch.setenv("DICTEE_MODELE_PRECIS_DIR", "modeles/nouveau")
    assert Settings(_env_file=None).dictee_modele_precis_dir == "modeles/nouveau"


@avec_faster_whisper
def test_preload_loads_small_then_turbo_once(modeles_essai, monkeypatch):
    """Préchargement : small d'abord (langue), puis turbo (transcription) ; une dictée arrivée pendant le chargement
    de turbo attend la fin au lieu d'en charger une seconde copie."""
    import threading
    import time

    modeles_essai.installer("base", "small", "large-v3-turbo")
    charges, moteurs = _faux_chargeur(monkeypatch)
    dictee.prechauffer()
    assert charges == ["whisper-small", "whisper-large-v3-turbo"]
    # Chargement lent simulé, deux demandes simultanées : un seul chargement.
    lents = []

    def charger_lentement(dossier):
        lents.append(dossier)
        time.sleep(0.2)
        return moteurs[Path(dossier).name]

    from functools import lru_cache

    monkeypatch.setattr(dictee, "_charger", lru_cache(maxsize=2)(charger_lentement))
    resultats = []
    fils = [threading.Thread(target=lambda: resultats.append(dictee._moteur(dictee.TRANSCRIPTION))) for _ in range(2)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join()
    assert len(lents) == 1 and resultats[0] is resultats[1] is moteurs["whisper-large-v3-turbo"]


def test_two_models_fit_in_the_cache():
    """Small et turbo restent tous deux en mémoire (aucun rechargement en alternant détection et transcription).
    Tâche 62 : une place de plus pour le modèle de darija, qui ne doit pas chasser small ou turbo."""
    assert dictee._charger.cache_parameters()["maxsize"] == 3


def test_dictation_recognises_arabic_or_french_by_itself(client, demo, monkeypatch):
    """Sprint 4 (D4) : par défaut, le serveur reconnaît la langue (arabe ou français) ; l'agent n'a rien à choisir."""
    moteur = _MoteurSimule()
    monkeypatch.setattr(dictee, "_moteur", lambda langue="fr": moteur)
    token = demo("agent.m1.elkseur")
    res = _envoyer(client, token, _wav(2), duree="2")
    assert res.status_code == 200 and res.json()["langue"] == "ar"
    assert moteur.appels[-1][1] == "ar" and "الحماية المدنية" in moteur.options["initial_prompt"]
    # Langue imposée : français, sans détection.
    assert _envoyer(client, token, _wav(2), duree="2", langue="fr").json()["langue"] == "fr"
    # Détection impossible : français.
    moteur.detect_language = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("panne"))
    assert _envoyer(client, token, _wav(2), duree="2").json()["langue"] == "fr"


def test_dictation_in_english_chosen_or_recognised(client, demo, monkeypatch):
    """Anglais : choisi (EN) ou reconnu seul parmi arabe, français et anglais, avec son vocabulaire du domaine."""
    moteur = _MoteurSimule()
    monkeypatch.setattr(dictee, "_moteur", lambda langue="fr": moteur)
    token = demo("agent.m1.elkseur")
    res = _envoyer(client, token, _wav(2), duree="2", langue="en")
    assert res.status_code == 200 and res.json()["langue"] == "en"
    assert moteur.appels[-1][1] == "en" and "Civil Protection" in moteur.options["initial_prompt"]
    moteur.detect_language = lambda *a, **k: ("en", 0.8, [("en", 0.8), ("fr", 0.1), ("ar", 0.05), ("de", 0.9)])
    assert _envoyer(client, token, _wav(2), duree="2").json()["langue"] == "en"


# ---------------------------------------------------------------------- sprint 6 (EQ02-325) : vitesse, dictée en direct


def test_default_speed_settings(monkeypatch):
    """Recherche simple par défaut ; fils du processeur : la moitié des cœurs logiques, au moins 1 ; 0 = choix de la
    bibliothèque ; valeurs hors bornes refusées au démarrage."""
    from app.core import config
    from app.core.config import Settings

    for nom in ("DICTEE_BEAM_SIZE", "DICTEE_THREADS"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.delattr(config.os, "sched_getaffinity", raising=False)
    for coeurs, fils in ((12, 6), (8, 4), (2, 1), (1, 1), (None, 1)):
        monkeypatch.setattr(config.os, "cpu_count", lambda c=coeurs: c)
        assert config.fils_dictee_par_defaut() == fils
    reglages = Settings(_env_file=None)
    assert reglages.dictee_beam_size == 1 and reglages.dictee_threads == 1
    monkeypatch.setenv("DICTEE_THREADS", "0")
    monkeypatch.setenv("DICTEE_BEAM_SIZE", "5")
    reglages = Settings(_env_file=None)
    assert reglages.dictee_threads == 0 and reglages.dictee_beam_size == 5
    for nom, valeur in (("DICTEE_BEAM_SIZE", "0"), ("DICTEE_BEAM_SIZE", "11"), ("DICTEE_THREADS", "-1")):
        monkeypatch.setenv(nom, valeur)
        with pytest.raises(ValueError):
            Settings(_env_file=None)
        monkeypatch.setenv(nom, "1")


def test_whisper_gets_the_speed_settings(modeles_essai, monkeypatch):
    """WhisperModel(cpu_threads=DICTEE_THREADS) et transcribe(beam_size=DICTEE_BEAM_SIZE) ; filtre des silences
    gardé ; pas de repères de temps jusqu'à 30 s (une seule passe du modèle), repères au-delà."""
    import sys

    from app.core.config import get_settings

    chargements = []

    class _FauxWhisper(_MoteurSimule):
        def __init__(self, dossier, **options):
            super().__init__()
            chargements.append((Path(dossier).name, options))

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=_FauxWhisper))
    settings = get_settings()
    monkeypatch.setattr(settings, "dictee_threads", 3)
    monkeypatch.setattr(settings, "dictee_beam_size", 1)
    modeles_essai.installer("base", "small", "large-v3-turbo")
    try:
        assert dictee.transcrire(_wav(2), 2, "fr")["texte"] == "Feu de forêt au-dessus du village."
        assert chargements == [
            ("whisper-large-v3-turbo", {"device": "cpu", "compute_type": "int8", "cpu_threads": 3, "local_files_only": True})
        ]
        moteur = dictee._moteur(dictee.TRANSCRIPTION)
        assert moteur.options["beam_size"] == 1 and moteur.options["vad_filter"] is True
        assert moteur.options["without_timestamps"] is True
        monkeypatch.setattr(settings, "dictee_beam_size", 5)
        dictee.transcrire(_wav(31), 31, "fr")
        assert moteur.options["beam_size"] == 5 and moteur.options["without_timestamps"] is False
    finally:
        dictee._moteur.cache_clear()


class _MoteurQuiRecopie(_MoteurSimule):
    """Whisper qui « répète » son invite au lieu d'écouter : renvoie le texte prévu pour chaque appel."""

    def __init__(self, textes):
        super().__init__()
        self.textes = list(textes)

    def transcribe(self, audio, language, **options):
        super().transcribe(audio, language, **options)
        return iter([SimpleNamespace(text=self.textes.pop(0))]), SimpleNamespace()


def test_live_dictation_context_is_cleaned_bounded_and_added_to_the_prompt(client, demo, monkeypatch):
    """Dictée en direct : la fin du texte déjà dicté (« contexte ») suit le vocabulaire dans l'invite, nettoyée
    (caractères invisibles et de contrôle, marques de commande de Whisper) ; plus de 1000 caractères : refus."""
    moteur = _MoteurSimule()
    monkeypatch.setattr(dictee, "_moteur", lambda role="fr": moteur)
    token = demo("agent.m1.elkseur")
    res = _envoyer(client, token, _wav(2), duree="2", langue="fr")
    assert res.status_code == 200 and moteur.options["initial_prompt"] == dictee.VOCABULAIRE["fr"]
    sale = "Arrivée sur place​ à 14 h,\x00 <|endoftext|><|en|> feu \n maîtrisé‮"
    res = _envoyer(client, token, _wav(2), duree="2", langue="fr", contexte=sale)
    assert res.status_code == 200, res.text
    assert moteur.options["initial_prompt"] == dictee.VOCABULAIRE["fr"] + " Arrivée sur place à 14 h, feu maîtrisé"
    trop = _envoyer(client, token, _wav(2), duree="2", langue="fr", contexte="a" * 1001)
    assert trop.status_code == 422 and "1000 caractères" in trop.json()["detail"]
    assert len(moteur.appels) == 2


def test_context_keeps_the_last_200_characters_without_a_cut_word():
    texte = " ".join(f"mot{i}" for i in range(120))
    fin = dictee.nettoyer_contexte(texte)
    assert len(fin) <= dictee.CONTEXTE_MAX and texte.endswith(fin) and texte[-len(fin) - 1] == " "
    assert fin.split()[-1] == "mot119" and dictee.nettoyer_contexte("x" * 300) == ""
    assert dictee.nettoyer_contexte(None) == dictee.nettoyer_contexte("  ​ ") == ""


def test_text_copied_from_the_context_is_not_added_twice(client, demo, monkeypatch):
    """Whisper peut recopier la fin de l'invite : texte entier égal à la fin du contexte (8 mots ou plus) → rien ;
    début qui répète la fin du contexte (3 mots ou plus) → ce début est retiré ; une répétition voulue plus courte
    reste, et un passage plus ancien du contexte n'est pas une copie de la fin."""
    contexte = "Arrivée à El Kseur : le feu de forêt est maîtrisé."
    assert dictee._sans_reprise("À El Kseur : le feu de forêt est maîtrisé.", contexte) == ""
    assert dictee._sans_reprise("Le feu de forêt est maîtrisé.", contexte) == "Le feu de forêt est maîtrisé."
    assert dictee._sans_reprise("Arrivée à El Kseur : le feu de forêt est", contexte) == "Arrivée à El Kseur : le feu de forêt est"
    insiste = "Incendie près du marché. Évacuez le quartier nord."
    assert dictee._sans_reprise("Évacuez le quartier nord.", insiste) == "Évacuez le quartier nord."
    assert dictee._sans_reprise("forêt est maîtrisé. Deux blessés évacués.", contexte) == "Deux blessés évacués."
    assert dictee._sans_reprise("Est maîtrisé, enfin.", contexte) == "Est maîtrisé, enfin."
    assert dictee._sans_reprise("Feu maîtrisé.", "Feu maîtrisé.") == "Feu maîtrisé."
    assert dictee._sans_reprise("Deux blessés évacués.", "") == "Deux blessés évacués."
    moteur = _MoteurQuiRecopie([" à El Kseur : le feu de forêt est maîtrisé.", " Forêt est maîtrisé ; renforts demandés."])
    monkeypatch.setattr(dictee, "_moteur", lambda role="fr": moteur)
    token = demo("agent.m1.elkseur")
    assert _envoyer(client, token, _wav(2), duree="2", langue="fr", contexte=contexte).json()["texte"] == ""
    res = _envoyer(client, token, _wav(2), duree="2", langue="fr", contexte=contexte)
    assert res.json()["texte"] == "renforts demandés."


@avec_faster_whisper
def test_language_detected_on_the_first_piece_then_imposed(modeles_essai, monkeypatch):
    """En « Auto », small reconnaît la langue du premier morceau ; le navigateur l'impose ensuite : plus de
    détection (environ 3 s gagnées par morceau), turbo transcrit directement dans cette langue."""
    modeles_essai.installer("base", "small", "large-v3-turbo")
    _, moteurs = _faux_chargeur(monkeypatch)
    detections = []
    premier = dictee.transcrire(_wav(2), 2, "auto")
    small = moteurs["whisper-small"]
    small.detect_language = lambda *a, **k: detections.append(1) or ("ar", 0.9, [("ar", 0.9)])
    suivant = dictee.transcrire(_wav(2), 2, premier["langue"], "Arrivée sur place.")
    assert premier["langue"] == suivant["langue"] == "ar" and not detections and suivant["texte"]
    assert moteurs["whisper-large-v3-turbo"].appels[-1][1] == "ar"


def test_transcription_runs_outside_the_event_loop(client, demo, monkeypatch):
    """Le calcul (plusieurs secondes de processeur) se fait dans un fil à part : la boucle du serveur continue de
    répondre aux autres pendant ce temps."""
    import asyncio

    lieux = []

    def transcrire(contenu, duree, langue, contexte):
        try:
            asyncio.get_running_loop()
            lieux.append("boucle")
        except RuntimeError:
            lieux.append("fil")
        return {"texte": contexte, "langue": langue, "duree": 1.0}

    monkeypatch.setattr(dictee, "transcrire", transcrire)
    res = _envoyer(client, demo("agent.m1.elkseur"), _wav(1), duree="1", langue="fr", contexte="déjà dit")
    assert res.status_code == 200 and res.json()["texte"] == "déjà dit" and lieux == ["fil"]


def test_one_computation_at_a_time_per_model(client, demo, monkeypatch):
    """Plusieurs morceaux en même temps sur le même modèle : l'un après l'autre (ils ne se partagent pas les fils du
    processeur) ; au-delà de l'attente permise, 503 « très demandée » plutôt qu'une attente sans fin."""
    import threading
    import time

    compte = threading.Lock()
    en_cours, plus_haut = [0], [0]

    class _Lent(_MoteurSimule):
        def transcribe(self, audio, language, **options):
            with compte:
                en_cours[0] += 1
                plus_haut[0] = max(plus_haut[0], en_cours[0])
            time.sleep(0.1)
            with compte:
                en_cours[0] -= 1
            return super().transcribe(audio, language, **options)

    moteur = _Lent()
    monkeypatch.setattr(dictee, "_moteur", lambda role="fr": moteur)
    wav = _wav(1)
    resultats = []
    fils = [threading.Thread(target=lambda: resultats.append(dictee.transcrire(wav, 1, "fr"))) for _ in range(3)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join()
    assert len(resultats) == 3 and plus_haut[0] == 1 and len(moteur.appels) == 3
    # Le modèle reste occupé plus longtemps que l'attente permise : 503 expliqué, la saisie au clavier reste possible.
    monkeypatch.setattr(dictee, "ATTENTE_CALCUL_SECONDES", 0.05)
    with dictee._calcul(moteur):
        res = _envoyer(client, demo("agent.m1.elkseur"), wav, duree="1", langue="fr")
    assert res.status_code == 503 and "très demandée" in res.json()["detail"] and len(moteur.appels) == 3
    assert dictee.transcrire(wav, 1, "fr")["texte"] and len(moteur.appels) == 4
