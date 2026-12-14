"""Dictée en kabyle (taqbaylit) : transcription locale avec le modèle NVIDIA Conformer-Transducer exporté en ONNX.

Whisper ne connaît pas le kabyle : quand l'agent choisit « Kabyle », l'enregistrement est transcrit par le modèle
nvidia/stt_kab_conformer_transducer_large (NVIDIA NeMo, Conformer-Transducer « large », licence CC-BY-4.0, © NVIDIA),
converti une fois en ONNX avec l'encodeur quantifié en int8 (scripts/preparer_modeles_langues.py, dossier
DICTEE_MODELE_KAB_DIR, par défaut modeles/kabyle-nvidia) et exécuté par onnxruntime sur le processeur du serveur,
sans Internet, sans NeMo ni torch : seulement numpy et onnxruntime. Le dossier contient :
- encoder.onnx : entrées « audio_signal » float32 [1, 80, T] (mels normalisés) et « length » int64 [1] ;
  sorties « outputs » float32 [1, 512, T/4] et « encoded_lengths » int64 [1] ;
- decoder_joint.onnx : décodeur (LSTM) et réseau joint du transducteur (un jeton, t trames) ;
  entrées « encoder_outputs » [1, 512, t], « targets » int32 [1, 1], « target_length » int32 [1],
  « input_states_1 » / « input_states_2 » float32 [1, 1, 640] ; sorties « outputs » [1, t, 1, 129] et les états ;
- tokens.txt : « jeton id » par ligne (128 morceaux SentencePiece, « ▁ » = début de mot) ; « <blk> » = blanc.

Mels calculés en numpy, fidèles au prétraitement NeMo du modèle (AudioToMelSpectrogramPreprocessor) : pré-accentuation
0,97, TFD 512 points, fenêtre de Hann de 25 ms (400 échantillons, symétrique) tous les 10 ms, puissance, 80 bandes mel
(échelle et normalisation « slaney », 0 à 8 kHz), logarithme (+ 2^-24), normalisation par bande (moyenne nulle,
écart type + 1e-5) ; pas de bruit ajouté (dither) : il ne sert qu'à l'entraînement. Écart mesuré avec NeMo : 4e-5.
Décodage RNN-T glouton (comme NeMo) : pour chaque trame de l'encodeur, au plus 30 jetons ; on s'arrête sur le blanc.
L'ancien modèle (wav2vec2 Akashpb13/Kabyle_xlsr, model.onnx + vocab.json) n'est plus lu : un dossier de l'ancien
format rend la dictée kabyle indisponible (503 avec une explication), sans erreur 500.
Au-delà de 30 secondes, l'audio est découpé (sur un passage calme) pour limiter la mémoire. Ni l'audio ni le texte ne
sont écrits sur le disque ou dans les journaux.
"""

from __future__ import annotations

import logging
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.core.exceptions import DomainError

log = logging.getLogger("cadm.dictee")
FREQUENCE = 16000
# Morceaux de 30 s au plus ; la coupure se fait au passage le plus calme des 5 dernières secondes.
MORCEAU_SECONDES = 30
MARGE_SECONDES = 5
FICHIERS = ("encoder.onnx", "decoder_joint.onnx", "tokens.txt")
BLANC = "<blk>"
DEBUT_MOT = "▁"
# Jetons spéciaux : jamais recopiés dans le texte.
SPECIAUX = {BLANC, "<unk>", "<s>", "</s>", "<pad>"}
# Le vocabulaire (appris sur Common Voice) contient des variantes de lettres venues d'autres alphabets : elles sont
# ramenées à l'écriture latine usuelle du kabyle (ε grec et ԑ cyrillique → ɛ, γ grec → ɣ, ğ/ĝ → ǧ, ligature ﬀ → ff).
VARIANTES = str.maketrans({"ε": "ɛ", "ԑ": "ɛ", "Ε": "Ɛ", "γ": "ɣ", "Γ": "Ɣ", "ğ": "ǧ", "ĝ": "ǧ", "ﬀ": "ff"})
# Jetons émis au plus par trame de l'encodeur (decoding.greedy.max_symbols du modèle).
MAX_SYMBOLES = 30
# Trames évaluées ensemble par le réseau joint tant que l'état du décodeur ne change pas (vitesse seulement).
FENETRE_JOINT = 16

# Prétraitement du modèle (model_config.yaml, section preprocessor, et valeurs par défaut de NeMo).
N_FFT = 512
FENETRE = 400  # 25 ms
PAS = 160  # 10 ms
N_MELS = 80
PREACCENTUATION = 0.97
GARDE_LOG = 2.0**-24
GARDE_ECART = 1e-5

_verrou = threading.Lock()


class KabyleIndisponible(DomainError):
    """503 : modèle kabyle absent ou inutilisable."""

    status_code = 503


def dossier() -> Path:
    chemin = Path(get_settings().dictee_modele_kab_dir)
    if not chemin.is_absolute():
        chemin = Path(__file__).resolve().parents[3] / chemin
    return chemin


def etat() -> tuple[bool, str]:
    try:
        import onnxruntime  # noqa: F401
    except Exception:  # bibliothèque absente ou incomplète
        return False, "Dictée en kabyle indisponible : la bibliothèque onnxruntime n'est pas installée sur le serveur."
    d = dossier()
    if not all((d / f).is_file() for f in FICHIERS):
        if (d / "model.onnx").is_file():  # ancien modèle wav2vec2 (model.onnx + vocab.json) : plus lu
            return False, (
                f"Dictée en kabyle indisponible : le dossier {d.name} contient l'ancien modèle (wav2vec2). "
                "Installez modeles/kabyle-nvidia (voir docs/dictee_vocale.md)."
            )
        return False, f"Dictée en kabyle indisponible : le modèle n'est pas installé ({d.name}). Voir docs/dictee_vocale.md."
    return True, "Dictée en kabyle disponible (transcription locale)."


def disponible() -> bool:
    return etat()[0]


# ---------------------------------------------------------------------- spectrogramme mel (numpy)


def _hz_vers_mel(f):
    """Échelle mel « slaney » (celle de librosa par défaut) : linéaire sous 1 kHz, logarithmique au-dessus."""
    import numpy as np

    f = np.asarray(f, dtype=np.float64)
    mel = f / (200.0 / 3)
    haut = f >= 1000.0
    return np.where(haut, 15.0 + np.log(np.maximum(f, 1e-10) / 1000.0) / (np.log(6.4) / 27.0), mel)


def _mel_vers_hz(m):
    import numpy as np

    m = np.asarray(m, dtype=np.float64)
    f = m * (200.0 / 3)
    haut = m >= 15.0
    return np.where(haut, 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0)), f)


def banc_mel(frequence: int = FREQUENCE, n_fft: int = N_FFT, n_mels: int = N_MELS):
    """Banc de filtres triangulaires [n_mels, n_fft/2 + 1], normalisés « slaney » (aire constante), 0 à fs/2."""
    import numpy as np

    freqs = np.linspace(0, frequence / 2, 1 + n_fft // 2)
    mel_f = _mel_vers_hz(np.linspace(_hz_vers_mel(0.0), _hz_vers_mel(frequence / 2), n_mels + 2))
    ecarts = np.diff(mel_f)
    rampes = mel_f[:, None] - freqs[None, :]
    bas = -rampes[:-2] / ecarts[:-1, None]
    haut = rampes[2:] / ecarts[1:, None]
    poids = np.maximum(0.0, np.minimum(bas, haut))
    poids *= (2.0 / (mel_f[2:] - mel_f[:-2]))[:, None]
    return poids


@lru_cache(maxsize=1)
def _constantes():
    import numpy as np

    fenetre = np.zeros(N_FFT)
    debut = (N_FFT - FENETRE) // 2  # fenêtre de 400 centrée dans 512 points, comme torch.stft
    fenetre[debut : debut + FENETRE] = np.hanning(FENETRE)  # Hann symétrique (periodic=False)
    return fenetre, banc_mel().T  # [512], [257, 80]


def mels(echantillons):
    """Échantillons mono 16 kHz → mels normalisés float32 [80, T] avec T = n // 160 trames valides (NeMo calcule
    une trame de plus, mise à zéro et ignorée par l'encodeur : elle n'est pas gardée ici)."""
    import numpy as np

    fenetre, banc = _constantes()
    x = np.asarray(echantillons, dtype=np.float64)
    n_trames = max(1, len(x) // PAS)
    x = np.concatenate([x[:1], x[1:] - PREACCENTUATION * x[:-1]])
    x = np.pad(x, (N_FFT // 2, N_FFT // 2))  # centrage des trames, bords à zéro
    trames = np.lib.stride_tricks.sliding_window_view(x, N_FFT)[::PAS][:n_trames] * fenetre
    spectre = np.fft.rfft(trames, n=N_FFT, axis=1)
    puissance = spectre.real**2 + spectre.imag**2
    m = np.log(puissance @ banc + GARDE_LOG)  # [T, 80]
    moyenne = m.mean(axis=0)
    ecart = (m.std(axis=0, ddof=1) if len(m) > 1 else np.zeros_like(moyenne)) + GARDE_ECART
    return np.ascontiguousarray(((m - moyenne) / ecart).T, dtype=np.float32)


# ---------------------------------------------------------------------- moteur


class MoteurKabyle:
    """Sessions onnxruntime (processeur) de l'encodeur et du décodeur/joint, et jetons du modèle."""

    def __init__(self, chemin: Path):
        import numpy as np
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        # Même nombre de fils que Whisper (DICTEE_THREADS) ; 0 : choix d'onnxruntime (un fil par cœur physique).
        fils = get_settings().dictee_threads
        if fils > 0:
            options.intra_op_num_threads = fils
        self.encodeur = ort.InferenceSession(str(chemin / "encoder.onnx"), options, providers=["CPUExecutionProvider"])
        self.decodeur = ort.InferenceSession(
            str(chemin / "decoder_joint.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.jetons: dict[int, str] = {}
        for ligne in (chemin / "tokens.txt").read_text(encoding="utf-8").splitlines():
            if ligne.strip():
                jeton, _, i = ligne.rpartition(" ")
                self.jetons[int(i)] = jeton
        self.blanc = next((i for i, j in self.jetons.items() if j == BLANC), max(self.jetons))
        entrees = {e.name: e for e in self.decodeur.get_inputs()}
        etat = entrees["input_states_1"].shape
        self.forme_etat = (etat[0] if isinstance(etat[0], int) else 1, 1, etat[2])
        self.type_cible = np.int64 if "int64" in entrees["targets"].type else np.int32
        self.type_longueur = np.int64 if "int64" in entrees["target_length"].type else np.int32

    def encoder(self, caracteristiques):
        """Mels [80, T] → sorties de l'encodeur [512, T'] (T' ≈ T/4)."""
        import numpy as np

        sorties, longueurs = self.encodeur.run(
            ["outputs", "encoded_lengths"],
            {"audio_signal": caracteristiques[None], "length": np.array([caracteristiques.shape[1]], dtype=np.int64)},
        )
        return sorties[0, :, : int(longueurs[0])]

    def decoder_glouton(self, encodage) -> list[int]:
        """Décodage glouton du transducteur (comme NeMo) : à chaque trame, jetons émis jusqu'au blanc (au plus
        MAX_SYMBOLES), puis trame suivante. Le décodeur (LSTM) ne change d'état que sur un jeton émis : tant qu'il
        ne change pas, le réseau joint est évalué d'un coup sur une fenêtre de trames (même résultat, moins d'appels)."""
        import numpy as np

        h = np.zeros(self.forme_etat, dtype=np.float32)
        c = np.zeros(self.forme_etat, dtype=np.float32)
        dernier = self.blanc  # départ : blanc (vecteur nul, blank_as_pad)
        longueur = np.array([1], dtype=self.type_longueur)
        resultat: list[int] = []
        t, emis, n = 0, 0, encodage.shape[1]
        while t < n:
            fin = t + 1 if emis else min(n, t + FENETRE_JOINT)
            logits, _, h2, c2 = self.decodeur.run(
                ["outputs", "prednet_lengths", "output_states_1", "output_states_2"],
                {
                    "encoder_outputs": np.ascontiguousarray(encodage[None, :, t:fin]),
                    "targets": np.array([[dernier]], dtype=self.type_cible),
                    "target_length": longueur,
                    "input_states_1": h,
                    "input_states_2": c,
                },
            )
            ids = logits.reshape(fin - t, -1).argmax(axis=-1)
            non_blancs = np.flatnonzero(ids != self.blanc)
            if not len(non_blancs):  # blanc partout : trames suivantes, même état
                t, emis = fin, 0
                continue
            if non_blancs[0] > 0:  # premières trames blanches sautées
                t, emis = t + int(non_blancs[0]), 0
            k = int(ids[non_blancs[0]])
            resultat.append(k)
            dernier, h, c = k, h2, c2
            emis += 1
            if emis >= MAX_SYMBOLES:
                t, emis = t + 1, 0
        return resultat

    def texte(self, ids: list[int]) -> str:
        """Morceaux SentencePiece recollés : « ▁ » marque le début d'un mot."""
        morceaux = [self.jetons.get(i, "") for i in ids]
        return "".join(m for m in morceaux if m not in SPECIAUX).replace(DEBUT_MOT, " ")


@lru_cache(maxsize=1)
def _charger(chemin: str) -> MoteurKabyle:
    log.info("Chargement du modèle de dictée kabyle %s", Path(chemin).name)
    return MoteurKabyle(Path(chemin))


def _moteur() -> MoteurKabyle:
    ok, raison = etat()
    if not ok:
        raise KabyleIndisponible(raison)
    # Un seul chargement même si deux dictées arrivent en même temps (le modèle pèse plus de cent Mo).
    with _verrou:
        try:
            return _charger(str(dossier()))
        except Exception as exc:  # fichier abîmé (copie interrompue, mauvais format) : 503, jamais une erreur 500
            log.error("Modèle de dictée kabyle illisible (%s).", type(exc).__name__)
            raise KabyleIndisponible(
                f"Dictée en kabyle indisponible : le modèle installé est illisible ({dossier().name}). "
                "Préparez-le de nouveau (voir docs/dictee_vocale.md)."
            ) from exc


_moteur.cache_clear = _charger.cache_clear  # type: ignore[attr-defined]  (tests)


def liberer_modele() -> None:
    """Suite, tâche 9 : libère le modèle kabyle (surveillance de la mémoire) ; la dictée suivante le recharge."""
    with _verrou:
        _charger.cache_clear()


# ---------------------------------------------------------------------- calcul


def normaliser_texte(texte: str) -> str:
    """Lettres ramenées à l'écriture latine du kabyle, point souscrit combiné à sa lettre (t + U+0323 → ṭ), espaces
    simples."""
    return " ".join(unicodedata.normalize("NFC", texte.translate(VARIANTES)).split())


def decouper(echantillons) -> list:
    """Morceaux de 30 s au plus, coupés au passage le plus calme (fenêtres de 20 ms) des 5 dernières secondes."""
    import numpy as np

    taille, marge, fenetre = MORCEAU_SECONDES * FREQUENCE, MARGE_SECONDES * FREQUENCE, FREQUENCE // 50
    morceaux, debut, n = [], 0, len(echantillons)
    while n - debut > taille:
        zone = echantillons[debut + taille - marge : debut + taille]
        energie = np.square(zone[: len(zone) - len(zone) % fenetre]).reshape(-1, fenetre).sum(axis=1)
        coupure = debut + taille - marge + int(energie.argmin()) * fenetre + fenetre // 2
        morceaux.append(echantillons[debut:coupure])
        debut = coupure
    morceaux.append(echantillons[debut:])
    return morceaux


def transcrire(echantillons) -> str:
    """Échantillons mono 16 kHz (float32) → texte kabyle."""
    moteur = _moteur()
    textes = []
    for morceau in decouper(echantillons):
        if len(morceau) < FREQUENCE // 10:  # moins de 0,1 s : rien à reconnaître
            continue
        encodage = moteur.encoder(mels(morceau))
        textes.append(normaliser_texte(moteur.texte(moteur.decoder_glouton(encodage))))
    return " ".join(t for t in textes if t).strip()
