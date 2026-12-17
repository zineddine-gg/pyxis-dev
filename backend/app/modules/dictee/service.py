"""Dictée vocale locale (EQ02-145, EQ02-146) : transcription sur le serveur, sans service Internet.

Le moteur est faster-whisper, avec des modèles téléchargés une fois (scripts/telecharger_modele_dictee.py) dans
backend/modeles. Si la bibliothèque ou les modèles manquent, la dictée est désactivée avec une explication :
le reste de la plateforme fonctionne normalement.

Français, arabe et anglais : deux modèles Whisper, chacun pour ce qu'il fait le mieux.
- Transcription : Whisper large-v3-turbo (DICTEE_MODELE_TURBO_DIR, OpenAI, licence MIT). Mesuré sur des voix réelles
  (jeu public FLEURS de Google, CC-BY-4.0, 30 enregistrements par langue, processeur seul, int8), erreurs par mot
  small → turbo : arabe 24,9 % → 10,5 %, français 17,0 % → 5,8 %, anglais 6,6 % → 4,8 %. En échange, environ
  1,0 à 1,3 s de calcul par seconde de parole (0,4 à 0,5 s avec small) et environ 2 Go de mémoire au plus haut.
- Reconnaissance automatique de la langue (« Auto ») : Whisper small (DICTEE_MODELE_PRECIS_DIR, ancien nom
  DICTEE_MODELE_AR_DIR). Sur les mêmes 90 enregistrements, small et turbo reconnaissent tous deux la bonne langue
  à chaque fois, mais small le fait en 3,0 s en moyenne au lieu de 10,7 s (1,5 à 1,8 s contre 7,3 à 7,7 s sur une
  phrase de 6 s) : la détection garde small.
- Replis, sans erreur 500 : turbo absent, incomplet (sans model.bin) ou illisible → small transcrit ; small absent →
  turbo reconnaît aussi la langue ; aucun des deux → le modèle commun « base » (DICTEE_MODELE_DIR, sprint 3) ; rien
  de chargeable → 503 expliqué. Un court vocabulaire du domaine (feu de forêt, inondation, évacuation…) oriente la
  reconnaissance dans chaque langue. Tout reste sur le serveur, sans Internet.

Kabyle : Whisper ne le connaît pas ; la langue « kab », choisie explicitement par l'agent (la reconnaissance
automatique reste arabe/français/anglais), est transcrite par le modèle NVIDIA Conformer-Transducer local, en ONNX
(voir kabyle.py).

Darija algérienne (tâche 62) : la langue « arq » (code ISO 639-3 de l'arabe algérien, choix de l'application), choisie
explicitement par l'agent (bouton « DZ »), est transcrite par un Whisper affiné sur la darija (DICTEE_MODELE_DARIJA_DIR,
préparé avec scripts/entrainer_darija.py sur le serveur de la faculté). Whisper n'a pas de jeton pour la darija : le
modèle affiné garde le jeton de l'arabe, et la réponse dit « arq ». La reconnaissance automatique (« Auto ») reste
arabe/français/anglais : Whisper ne sait pas distinguer la darija de l'arabe. Repli : modèle de darija absent,
incomplet ou illisible → l'enregistrement est transcrit comme de l'arabe par le modèle habituel, et la réponse dit
« ar » (l'écran sait ainsi que ce n'était pas le modèle de darija) ; jamais d'erreur 500. Il n'est pas préchargé :
la première dictée en darija attend son chargement.

Le navigateur envoie du WAV (PCM 16 kHz mono), décodé ici avec la bibliothèque standard : la dictée ne dépend
d'aucun décodeur externe. Les autres formats (WebM, Ogg, MP4) sont décodés avec PyAV s'il est disponible.
Enregistrements de 60 secondes au plus (durée mesurée sur l'audio lui-même), jamais écrits sur le disque.

Dictée en direct (sprint 6, EQ02-325) : le navigateur coupe l'enregistrement sur les silences pendant qu'on parle et
envoie chaque morceau dès qu'il est prêt ; le serveur reste sans état. Chaque envoi est un WAV complet ; il peut
donner la fin du texte déjà dicté (« contexte », 200 caractères au plus), ajoutée au vocabulaire pour la continuité.
En « Auto », le navigateur impose aux morceaux suivants la langue reconnue sur le premier.
Vitesse : recherche simple (DICTEE_BEAM_SIZE=1, au lieu de 5 pistes), fils du processeur réglés (DICTEE_THREADS),
pas de repères de temps pour 30 s au plus (une seule passe du modèle, voir _options). Un calcul à la fois par modèle :
deux morceaux ne se partagent pas les fils du processeur, ils passent l'un après l'autre.

Carte graphique (04/12/2026) : si une carte NVIDIA marche (bibliothèques CUDA 12 de requirements-dictee-gpu.txt,
essai réussi dans un processus à part), Whisper calcule dessus (int8_float16) ; sinon, ou avec DICTEE_MATERIEL=cpu,
sur le processeur comme avant (voir gpu.py). Le kabyle reste sur le processeur.
"""

from __future__ import annotations

import io
import logging
import re
import threading
import time
import unicodedata
import wave
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from app.core import memoire_modeles
from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, DomainError
from app.modules.dictee import kabyle

log = logging.getLogger("cadm.dictee")
# Langues reconnues par Whisper.
LANGUES = {"fr", "ar", "en"}
KABYLE = "kab"
# Tâche 62 : darija algérienne (code ISO 639-3 de l'arabe algérien).
DARIJA = "arq"
# « auto » : le serveur reconnaît lui-même si l'enregistrement est en arabe, en français ou en anglais (par défaut).
# « kab » : choisi explicitement, transcrit par le modèle kabyle local.
# « arq » : darija algérienne, choisie explicitement, transcrite par le Whisper affiné sur la darija (repli : arabe).
CHOIX = LANGUES | {"auto", KABYLE, DARIJA}
# Vocabulaire du domaine donné au moteur avant l'enregistrement : il reconnaît mieux ces mots (darja non garantie).
VOCABULAIRE = {
    "fr": "Feu de forêt, inondation, crue d'oued, évacuation, blessés, Protection civile, PCO, PCF, plan ORSEC, El Kseur, Béjaïa.",
    "ar": "حريق غابة، فيضان، فيضان الوادي، إجلاء، جرحى، الحماية المدنية، مخطط تنظيم النجدة، القصر، بجاية.",
    "en": "Forest fire, flood, wadi flood, evacuation, injured, Civil Protection, ORSEC plan, El Kseur, Bejaia.",
}
FREQUENCE = 16000  # attendue par le moteur
# Rôles des modèles Whisper : reconnaître la langue (mode « Auto »), puis transcrire.
DETECTION = "detection"
TRANSCRIPTION = "transcription"
# Tâche 62 : transcription de la darija (modèle affiné, puis les modèles de la transcription en repli).
TRANSCRIPTION_DARIJA = "transcription_darija"
# Fenêtre de Whisper : jusqu'à 30 s, l'enregistrement est calculé en une seule passe.
FENETRE_SECONDES = 30
# Contexte (fin du texte déjà dicté) : 200 caractères gardés ; au-delà de 1000 reçus, l'envoi est refusé.
CONTEXTE_MAX = 200
CONTEXTE_RECU_MAX = 1000
# Marques de commande de Whisper (« <|endoftext|> », « <|en|> »…) : lues comme des commandes, même dans l'invite.
MARQUES_WHISPER = re.compile(r"<\|[^|]*\|>")
# Un texte qui reprend mot pour mot la fin du contexte n'est pas une dictée : seuils en nombre de mots. Une phrase
# courte (moins de 8 mots) répétée exprès pour insister reste écrite deux fois.
REPRISE_ENTIERE_MOTS = 8
REPRISE_DEBUT_MOTS = 3
# Attente au plus derrière les calculs en cours sur le même modèle, avant de répondre « très demandée » (503).
ATTENTE_CALCUL_SECONDES = 120.0


class DicteeIndisponible(DomainError):
    """503 : moteur de transcription absent."""

    status_code = 503


class DicteeOccupee(DicteeIndisponible):
    """503 : le modèle calcule déjà pour d'autres dictées depuis trop longtemps."""


def _chemin(reglage: str) -> Path:
    chemin = Path(reglage)
    if not chemin.is_absolute():
        chemin = Path(__file__).resolve().parents[3] / chemin
    return chemin


# Modèles dont le chargement a échoué (copie abîmée, mémoire insuffisante…) : écartés jusqu'au redémarrage de l'API.
_illisibles: set[str] = set()
# Un verrou par modèle : un seul chargement, même si le préchargement et une dictée le demandent en même temps.
_verrous: dict[str, threading.Lock] = {}
_verrou_verrous = threading.Lock()


def _installe(reglage: str) -> Path | None:
    """Le dossier du modèle s'il est installé en entier (une copie ou un téléchargement interrompu laisse un dossier
    sans model.bin) et ne s'est pas déjà montré illisible."""
    dossier = _chemin(reglage)
    if not (dossier / "model.bin").is_file() or str(dossier) in _illisibles:
        return None
    return dossier


def _modele_precis() -> Path | None:
    """Whisper small (DICTEE_MODELE_PRECIS_DIR, ancien nom DICTEE_MODELE_AR_DIR), s'il est utilisable."""
    return _installe(get_settings().dictee_modele_precis_dir)


def _modele_turbo() -> Path | None:
    """Whisper large-v3-turbo (DICTEE_MODELE_TURBO_DIR), s'il est utilisable."""
    return _installe(get_settings().dictee_modele_turbo_dir)


def _modele_darija() -> Path | None:
    """Whisper affiné sur la darija algérienne (DICTEE_MODELE_DARIJA_DIR, tâche 62), s'il est utilisable."""
    return _installe(get_settings().dictee_modele_darija_dir)


def darija_disponible() -> bool:
    """Le modèle de darija est installé en entier et ne s'est pas montré illisible : « DZ » est proposé à l'écran."""
    return etat()[0] and _modele_darija() is not None


def _candidats(role: str = TRANSCRIPTION) -> list[Path]:
    """Les modèles à essayer pour ce rôle, du préféré au dernier repli :
    - reconnaissance de la langue : small (aussi exact que turbo, 3 à 5 fois plus rapide), sinon turbo, sinon base ;
    - transcription du français, de l'arabe et de l'anglais : turbo, sinon small, sinon base ;
    - transcription de la darija (tâche 62) : le modèle affiné sur la darija, puis ceux de la transcription.
    Le modèle commun « base » ferme toujours la liste (s'il manque aussi, etat() l'explique)."""
    precis, turbo = _modele_precis(), _modele_turbo()
    preferes = (precis, turbo) if role == DETECTION else (turbo, precis)
    if role == TRANSCRIPTION_DARIJA:
        preferes = (_modele_darija(), *preferes)
    dossiers = [d for d in preferes if d is not None] + [_chemin(get_settings().dictee_modele_dir)]
    return list(dict.fromkeys(dossiers))  # sans doublon (deux réglages vers le même dossier)


def _dossier_modele(role: str = TRANSCRIPTION) -> Path:
    """Le modèle qui sert pour ce rôle : DETECTION (langue) ou TRANSCRIPTION (tout autre valeur)."""
    return _candidats(role)[0]


def arabe_renforce() -> bool:
    """Un modèle plus précis que « base » transcrit l'arabe (comme le français et l'anglais) : turbo ou small."""
    return _dossier_modele(TRANSCRIPTION) != _chemin(get_settings().dictee_modele_dir)


def modeles() -> dict[str, str]:
    """Nom du dossier du modèle utilisé pour chaque rôle (état du service et journaux)."""
    return {role: _dossier_modele(role).name for role in (DETECTION, TRANSCRIPTION)}


def etat() -> tuple[bool, str]:
    try:
        import faster_whisper  # noqa: F401
    except Exception:  # bibliothèque absente ou incomplète
        return False, "Dictée indisponible : la bibliothèque faster-whisper n'est pas installée sur le serveur (voir docs/dictee_vocale.md)."
    dossier = _dossier_modele(TRANSCRIPTION)
    if not dossier.is_dir():
        return False, f"Dictée indisponible : le modèle n'est pas téléchargé ({dossier.name}). Voir docs/dictee_vocale.md."
    return True, "Dictée disponible (transcription locale)."


def _moteur(role: str = TRANSCRIPTION):
    """Le moteur Whisper pour ce rôle : le premier des candidats qui se charge. Un modèle illisible est écarté et le
    suivant prend le relais ; si aucun ne se charge, 503 (jamais d'erreur 500)."""
    return _moteur_et_dossier(role)[0]


def _moteur_et_dossier(role: str = TRANSCRIPTION):
    """Comme _moteur, avec le dossier du modèle chargé (tâche 62 : savoir si la darija a eu son modèle ou le repli)."""
    disponible, raison = etat()
    if not disponible:
        raise DicteeIndisponible(raison)
    for dossier in _candidats(role):
        try:
            return _charger_une_fois(str(dossier)), dossier
        except Exception:
            log.warning("Modèle de dictée %s illisible : le suivant prend le relais.", dossier.name, exc_info=True)
            _illisibles.add(str(dossier))
    raise DicteeIndisponible("Dictée indisponible : aucun modèle de dictée n'a pu être chargé (voir docs/dictee_vocale.md).")


def _charger_une_fois(dossier: str):
    """Sans ce verrou, une dictée arrivée pendant le préchargement de turbo en chargerait une seconde copie (~2 Go) ;
    elle attend plutôt la fin du chargement en cours (quelques secondes)."""
    with _verrou_verrous:
        verrou = _verrous.setdefault(dossier, threading.Lock())
    with verrou:
        return _charger(dossier)


# Matériel de chaque modèle chargé (« carte graphique » ou « processeur ») : journaux et état du service.
_materiels: dict[str, str] = {}


@lru_cache(maxsize=3)
def _charger(dossier: str):
    """Deux modèles au plus en mémoire : small (langue) et turbo (transcription), environ 0,7 + 2 Go au plus haut.
    Les replis n'en chargent jamais un troisième : base ne sert que si small et turbo manquent tous deux.
    Tâche 62 : le modèle de darija s'y ajoute, seulement après une première dictée en darija (environ 2 Go de plus
    pour un modèle affiné à partir de turbo).
    Carte graphique NVIDIA si elle marche (DICTEE_MATERIEL=auto, essai dans un processus à part : voir gpu.py), sinon
    processeur avec DICTEE_THREADS fils (0 = choix de la bibliothèque). Un échec sur la carte retombe sur le processeur."""
    from faster_whisper import WhisperModel

    from app.modules.dictee import gpu

    if gpu.cuda_utilisable(dossier):
        try:
            log.info("Chargement du modèle de dictée %s (carte graphique, %s)", dossier, gpu.type_calcul())
            moteur = WhisperModel(dossier, device="cuda", compute_type=gpu.type_calcul(), local_files_only=True)
            _materiels[dossier] = "carte graphique"
            return moteur
        except Exception:
            log.warning("Modèle de dictée %s : carte graphique impossible, processeur.", dossier, exc_info=True)
    fils = get_settings().dictee_threads
    log.info("Chargement du modèle de dictée %s (%s)", dossier, f"{fils} fils" if fils else "fils au choix de la bibliothèque")
    moteur = WhisperModel(dossier, device="cpu", compute_type="int8", cpu_threads=fils, local_files_only=True)
    _materiels[dossier] = "processeur"
    return moteur


def _repli_processeur(role: str, exc: Exception) -> bool:
    """Un calcul a échoué sur la carte graphique (mémoire vidéo prise par une autre application, pilote réinitialisé…) :
    la carte est mise de côté jusqu'au redémarrage et les modèles se rechargent sur le processeur au calcul suivant.
    Vrai si le calcul mérite d'être refait (le modèle était sur la carte)."""
    if materiel(role) != "carte graphique":
        return False
    from app.modules.dictee import gpu

    log.warning("Calcul de dictée impossible sur la carte graphique (%s) : passage au processeur.", exc)
    gpu.desactiver()
    _charger.cache_clear()
    _materiels.clear()
    _calculs.clear()
    return True


def materiel(role: str = TRANSCRIPTION) -> str:
    """Où calcule le modèle de ce rôle : « carte graphique », « processeur », ou « non chargé »."""
    return _materiels.get(str(_dossier_modele(role)), "non chargé")


# Un verrou de calcul par modèle chargé (clé : l'objet du moteur) : un seul calcul à la fois sur chaque modèle.
_calculs: dict[int, threading.Lock] = {}


@contextmanager
def _calcul(moteur):
    """Réserve le modèle le temps d'un calcul. Les autres dictées attendent leur tour ; après
    ATTENTE_CALCUL_SECONDES, 503 « très demandée » plutôt qu'une attente sans fin."""
    with _verrou_verrous:
        verrou = _calculs.setdefault(id(moteur), threading.Lock())
    if not verrou.acquire(timeout=ATTENTE_CALCUL_SECONDES):
        raise DicteeOccupee("Dictée très demandée en ce moment : réessayez dans un instant ou saisissez le texte au clavier.")
    try:
        yield
    finally:
        verrou.release()


def prechauffer() -> None:
    """Charge les modèles au démarrage de l'API, dans le fil d'arrière-plan lancé par main.py (le démarrage n'attend
    pas) : d'abord small, qui reconnaît la langue (environ 1,4 s), puis turbo, qui transcrit (environ 4 s). L'un après
    l'autre pour ne pas doubler le pic de mémoire ; une dictée arrivée avant la fin attend le chargement en cours."""
    if not etat()[0]:
        return
    for role, usage in ((DETECTION, "reconnaissance de la langue"), (TRANSCRIPTION, "transcription")):
        try:
            with memoire_modeles.utilisation(MEMOIRE_DICTEE):
                _moteur(role)
            log.info("Modèle de dictée chargé : %s (%s).", _dossier_modele(role).name, usage)
        except Exception:  # la dictée se chargera à la première demande
            log.warning("Préchargement du modèle de dictée impossible (%s).", usage)
            return


def _vider_cache() -> None:
    """Oublie les modèles chargés, les échecs de chargement et les verrous de calcul (tests)."""
    _charger.cache_clear()
    _illisibles.clear()
    _calculs.clear()
    _materiels.clear()


_moteur.cache_clear = _vider_cache  # type: ignore[attr-defined]  (tests)


# ---------------------------------------------------------------------- mémoire (suite, tâche 9)

MEMOIRE_DICTEE = "dictee"
MEMOIRE_KABYLE = "dictee_kabyle"


def liberer_modeles() -> None:
    """Libère les modèles whisper chargés (appelée par la surveillance de la mémoire, jamais pendant un calcul) ;
    la dictée suivante les recharge. Les échecs de chargement déjà constatés restent connus."""
    _charger.cache_clear()
    _calculs.clear()
    _materiels.clear()


memoire_modeles.enregistrer(MEMOIRE_DICTEE, liberer_modeles)
memoire_modeles.enregistrer(MEMOIRE_KABYLE, kabyle.liberer_modele)


# ---------------------------------------------------------------------- décodage de l'audio


def _wav(contenu: bytes):
    """WAV PCM → échantillons mono en virgule flottante à 16 kHz (bibliothèque standard et numpy)."""
    import numpy as np

    with wave.open(io.BytesIO(contenu)) as w:
        canaux, largeur, frequence = w.getnchannels(), w.getsampwidth(), w.getframerate()
        brut = w.readframes(w.getnframes())
    if largeur == 2:
        x = np.frombuffer(brut, dtype="<i2").astype(np.float32) / 32768.0
    elif largeur == 1:
        x = (np.frombuffer(brut, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif largeur == 4:
        x = np.frombuffer(brut, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError("format PCM non géré")
    if canaux > 1:
        x = x[: len(x) - len(x) % canaux].reshape(-1, canaux).mean(axis=1)
    if frequence != FREQUENCE and len(x):
        n = max(1, int(len(x) * FREQUENCE / frequence))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    return np.ascontiguousarray(x, dtype=np.float32)


def _autre_format(contenu: bytes):
    """WebM, Ogg, MP4… : décodage et rééchantillonnage avec PyAV."""
    import av
    import numpy as np

    morceaux = []
    with av.open(io.BytesIO(contenu)) as conteneur:
        reechantillonneur = av.AudioResampler(format="s16", layout="mono", rate=FREQUENCE)
        for trame in conteneur.decode(audio=0):
            morceaux += [t.to_ndarray().reshape(-1) for t in reechantillonneur.resample(trame)]
        morceaux += [t.to_ndarray().reshape(-1) for t in reechantillonneur.resample(None)]
    if not morceaux:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(morceaux).astype(np.float32) / 32768.0


def decoder(contenu: bytes):
    try:
        return _wav(contenu) if contenu[:4] == b"RIFF" else _autre_format(contenu)
    except BusinessRuleError:
        raise
    except Exception as exc:
        log.warning("Enregistrement illisible : %s", exc)
        raise BusinessRuleError("Enregistrement illisible : recommencez la dictée.") from exc


# ---------------------------------------------------------------------- transcription


def detecter_langue(echantillons) -> str:
    """Arabe, français ou anglais, d'après l'enregistrement lui-même (sur le serveur) ; français en cas de doute.
    Faite par small (aussi exact que turbo, 3 à 5 fois plus rapide) ; turbo transcrit ensuite."""
    for essai in (1, 2):
        try:
            moteur = _moteur(DETECTION)
            with _calcul(moteur):
                _, _, probabilites = moteur.detect_language(echantillons, vad_filter=True)
            break
        except DicteeOccupee:
            raise
        except Exception as exc:
            if essai == 1 and _repli_processeur(DETECTION, exc):
                continue  # la carte a lâché : même calcul sur le processeur
            # détection impossible : la langue la plus courante des comptes rendus
            log.warning("Détection de la langue impossible : français par défaut.")
            return "fr"
    scores = dict(probabilites)
    # Parmi les langues de la plateforme seulement ; à égalité, le français.
    return max(("fr", "ar", "en"), key=lambda langue: scores.get(langue, 0.0))


def nettoyer_contexte(contexte: str | None) -> str:
    """Fin du texte déjà dicté, envoyée par le navigateur pour la continuité entre les morceaux : caractères de
    contrôle et invisibles retirés, marques de commande de Whisper retirées, espaces simples, 200 caractères au plus
    (sans mot coupé). Plus de 1000 caractères reçus : refus (le navigateur n'en envoie jamais autant)."""
    if not contexte:
        return ""
    if len(contexte) > CONTEXTE_RECU_MAX:
        raise BusinessRuleError(f"Contexte de dictée trop long : {CONTEXTE_RECU_MAX} caractères au plus.")
    propre = "".join(
        " " if unicodedata.category(c) == "Cc" else c
        for c in contexte
        if unicodedata.category(c) not in ("Cf", "Co", "Cs", "Cn")
    )
    propre = MARQUES_WHISPER.sub(" ", propre).replace("<|", " ").replace("|>", " ")
    propre = " ".join(propre.split())
    if len(propre) > CONTEXTE_MAX:
        fin = propre[-CONTEXTE_MAX:]
        if propre[-CONTEXTE_MAX - 1] != " ":  # premier mot coupé : il est retiré
            fin = fin.split(" ", 1)[1] if " " in fin else ""
        propre = fin
    return propre


def _invite(langue: str, contexte: str) -> str | None:
    """Invite donnée à Whisper : le vocabulaire du domaine, puis la fin du texte déjà dicté (Whisper garde la fin
    d'une invite trop longue, la plus utile pour enchaîner)."""
    return " ".join(p for p in (VOCABULAIRE[langue], contexte) if p) or None


def _options(langue: str, duree: float, invite: str | None) -> dict:
    """Réglages de faster-whisper. Recherche simple (DICTEE_BEAM_SIZE=1) ; filtre des silences (VAD) gardé.
    Jusqu'à 30 s (une seule fenêtre), pas de repères de temps : le texte sort en une passe du modèle, alors qu'avec
    repères une fin de phrase sans repère fait recalculer une seconde fenêtre (l'attente double). Au-delà de 30 s,
    repères gardés pour ne pas couper de mot entre deux fenêtres. condition_on_previous_text et les replis à
    température plus haute restent ceux de la bibliothèque (sans effet sous 30 s, utiles au-delà)."""
    return {
        "language": langue,
        "vad_filter": True,
        "beam_size": get_settings().dictee_beam_size,
        "initial_prompt": invite,
        "without_timestamps": duree <= FENETRE_SECONDES,
    }


def _mots(texte: str) -> list[str]:
    """Un mot comparable par mot du texte (découpé sur les espaces) : minuscules, sans ponctuation ni symboles ;
    vide pour un mot fait seulement de ponctuation."""
    return ["".join(c for c in mot.casefold() if unicodedata.category(c)[0] not in "PS") for mot in texte.split()]


def _sans_reprise(texte: str, contexte: str) -> str:
    """Whisper peut recopier la fin de son invite au lieu d'écouter. Texte entier égal à la fin du contexte (8 mots
    ou plus) : rien n'est ajouté ; début qui répète la fin du contexte (3 mots ou plus) : ce début est retiré.
    Une phrase plus courte répétée exprès (« Évacuez le quartier nord. » deux fois) reste écrite deux fois."""
    if not texte or not contexte:
        return texte
    jetons, mots = texte.split(), _mots(texte)
    pleins = [i for i, mot in enumerate(mots) if mot]
    suite = [mots[i] for i in pleins]
    avant = [mot for mot in _mots(contexte) if mot]
    n = len(suite)
    if n >= REPRISE_ENTIERE_MOTS and avant[-n:] == suite:
        return ""
    for k in range(min(len(avant), n - 1), REPRISE_DEBUT_MOTS - 1, -1):
        if suite[:k] == avant[-k:]:
            return " ".join(jetons[pleins[k] :])
    return texte


def transcrire(contenu: bytes, duree: float | None, langue: str = "auto", contexte: str | None = None) -> dict:
    """Un enregistrement entier ou un morceau de la dictée en direct (même traitement, serveur sans état).
    Suite, tâche 9 : le modèle utilisé (whisper ou kabyle) ne peut pas être libéré pendant le calcul."""
    with memoire_modeles.utilisation(MEMOIRE_KABYLE if langue == KABYLE else MEMOIRE_DICTEE):
        return _transcrire(contenu, duree, langue, contexte)


def _transcrire(contenu: bytes, duree: float | None, langue: str, contexte: str | None) -> dict:
    settings = get_settings()
    maximum = settings.dictee_duree_max_secondes
    if not contenu:
        raise BusinessRuleError("Enregistrement vide.")
    if len(contenu) > settings.dictee_taille_max_mo * 1024 * 1024:
        raise BusinessRuleError(f"Enregistrement trop volumineux ({settings.dictee_taille_max_mo} Mo au plus).")
    if duree is not None and duree > maximum + 0.5:
        raise BusinessRuleError(f"Enregistrement trop long : {maximum} secondes au plus.")
    contexte = nettoyer_contexte(contexte)
    langue = langue if langue in CHOIX else "auto"
    role = TRANSCRIPTION_DARIJA if langue == DARIJA else TRANSCRIPTION
    # Dictée indisponible : 503 avant de décoder.
    if langue == KABYLE:
        kabyle._moteur()
    else:
        _moteur(role)
    echantillons = decoder(contenu)
    # La durée réelle se mesure sur l'audio, pas sur ce qu'annonce le navigateur.
    duree_reelle = len(echantillons) / FREQUENCE
    if duree_reelle > maximum + 0.5:
        raise BusinessRuleError(f"Enregistrement trop long : {maximum} secondes au plus.")
    if duree_reelle < 0.2:
        reponse = "fr" if langue == "auto" else langue
        if langue == DARIJA and _modele_darija() is None:
            reponse = "ar"  # repli : pas de modèle de darija
        return {"texte": "", "langue": reponse, "duree": round(duree_reelle, 1)}
    if langue == KABYLE:
        return _transcrire_kabyle(echantillons, duree_reelle)
    debut = time.perf_counter()
    if langue == "auto":
        langue = detecter_langue(echantillons)
    # Darija : Whisper n'a pas de jeton pour elle ; le modèle affiné garde celui de l'arabe (et son vocabulaire).
    langue_whisper = "ar" if langue == DARIJA else langue
    for essai in (1, 2):
        if langue == DARIJA:
            moteur, dossier = _moteur_et_dossier(role)
        else:
            moteur, dossier = _moteur(role), None
        with _calcul(moteur):
            try:
                segments, _ = moteur.transcribe(
                    echantillons, **_options(langue_whisper, duree_reelle, _invite(langue_whisper, contexte))
                )
                # Les segments se calculent pendant cette lecture : elle reste dans le verrou.
                texte = " ".join(s.text.strip() for s in segments).strip()
                break
            except Exception as exc:
                if essai == 1 and _repli_processeur(role, exc):
                    continue  # la carte a lâché : même calcul sur le processeur
                # panne du moteur : la saisie au clavier reste possible
                log.exception("Échec de la transcription")
                raise DicteeIndisponible("Dictée indisponible pour le moment : saisissez le texte au clavier.") from exc
    # Sur un enregistrement presque muet, Whisper peut « répéter » le vocabulaire donné : ce n'est pas une dictée.
    if texte and texte.strip(" .،,") in VOCABULAIRE[langue_whisper]:
        texte = ""
    texte = _sans_reprise(texte, contexte)
    if langue == DARIJA and dossier != _modele_darija():
        # Repli : le modèle de darija manque ou s'est montré illisible ; transcrit comme de l'arabe.
        log.warning("Dictée en darija : modèle de darija absent ou illisible, transcription comme de l'arabe.")
        langue = "ar"
    # Diagnostic sans le contenu (le texte dicté n'est jamais écrit dans les journaux).
    log.info(
        "Dictée : langue %s, %.1f s d'audio, %d caractères transcrits en %.1f s (modèle %s, %s).",
        langue, duree_reelle, len(texte), time.perf_counter() - debut, (dossier or _dossier_modele(role)).name,
        materiel(role),
    )
    return {"texte": texte, "langue": langue, "duree": round(duree_reelle, 1)}


def _transcrire_kabyle(echantillons, duree_reelle: float) -> dict:
    """Kabyle : modèle NVIDIA Conformer-Transducer local (ONNX), sans vocabulaire du domaine (le décodage RNN-T
    glouton n'en prend pas) ni contexte. Un calcul à la fois, comme pour Whisper."""
    with _calcul(kabyle._moteur()):
        try:
            texte = kabyle.transcrire(echantillons)
        except DomainError:
            raise
        except Exception as exc:  # panne du moteur : la saisie au clavier reste possible
            log.exception("Échec de la transcription en kabyle")
            raise DicteeIndisponible("Dictée indisponible pour le moment : saisissez le texte au clavier.") from exc
    log.info("Dictée : langue kab, %.1f s d'audio, %d caractères transcrits.", duree_reelle, len(texte))
    return {"texte": texte, "langue": KABYLE, "duree": round(duree_reelle, 1)}
