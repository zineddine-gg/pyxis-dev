"""Carte graphique NVIDIA pour la dictée (Whisper sur CTranslate2), avec repli sûr sur le processeur.

CTranslate2 voit la carte, mais il lui faut les bibliothèques CUDA 12 (cuBLAS) et cuDNN 9. Elles s'installent dans
l'environnement Python avec pip (requirements-dictee-gpu.txt : nvidia-cublas-cu12, nvidia-cudnn-cu12), dans
site-packages/nvidia/<bibliothèque>/bin. Windows ne les trouve pas seul : leurs dossiers sont ajoutés au PATH du
processus avant tout chargement sur la carte.

Avant de charger un modèle sur la carte, un essai court tourne dans un processus à part (essai_gpu.py : chargement,
puis une passe sur une seconde de son). S'il échoue, ou s'il dépasse DICTEE_ESSAI_GPU_SECONDES, le processus est
arrêté et la dictée reste sur le processeur. Un essai a déjà bloqué plusieurs minutes quand cuBLAS manquait : il ne
doit jamais bloquer l'API elle-même. Un essai réussi vaut pour tous les modèles jusqu'au redémarrage ; un essai raté ne
condamne que son modèle (il peut être abîmé) : le modèle suivant refait l'essai, deux essais ratés au plus.
Si la carte échoue plus tard en plein calcul (mémoire vidéo prise, pilote réinitialisé), desactiver() la met de côté
jusqu'au redémarrage et la dictée repasse sur le processeur (service.py).
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

from app.core.config import get_settings

log = logging.getLogger("cadm.dictee")
ESSAI = Path(__file__).with_name("essai_gpu.py")
# Calcul sur la carte, par défaut : poids en int8, calculs en float16 (environ 1 Go de mémoire vidéo pour turbo, 0,4 Go
# pour small). Suite 8, tâche 59 : réglable par DICTEE_TYPE_CALCUL_GPU (type_calcul()).
TYPE_CALCUL = "int8_float16"


def type_calcul() -> str:
    """Type de calcul de Whisper sur la carte graphique (DICTEE_TYPE_CALCUL_GPU, défaut int8_float16)."""
    return get_settings().dictee_type_calcul_gpu

_verrou = threading.Lock()
_verrou_essai = threading.Lock()
_prepare = False
_reussi = False  # un essai a réussi : la carte sert pour tous les modèles
_desactive = False  # la carte a échoué en plein calcul : processeur jusqu'au redémarrage
_echecs: set[str] = set()  # modèles dont l'essai a échoué
ESSAIS_RATES_MAX = 2


def dossiers_bibliotheques() -> list[Path]:
    """Dossiers des bibliothèques NVIDIA installées par pip (cuBLAS, cuDNN…) qui contiennent des DLL."""
    try:
        import nvidia  # paquet commun des roues nvidia-*-cu12
    except ImportError:
        return []
    dossiers: list[Path] = []
    for racine in getattr(nvidia, "__path__", []):
        dossiers += [d for d in sorted(Path(racine).glob("*/bin")) if any(d.glob("*.dll"))]
    return dossiers


def preparer_bibliotheques() -> None:
    """Rend cuBLAS et cuDNN trouvables par CTranslate2 (PATH du processus et dossiers de DLL), une seule fois."""
    global _prepare
    with _verrou:
        if _prepare:
            return
        _prepare = True
        dossiers = [str(d) for d in dossiers_bibliotheques()]
        if not dossiers:
            return
        os.environ["PATH"] = os.pathsep.join(dossiers + [os.environ.get("PATH", "")])
        for dossier in dossiers:
            try:
                os.add_dll_directory(dossier)  # Windows seulement
            except (AttributeError, OSError):
                pass


def cuda_utilisable(dossier: str) -> bool:
    """La carte graphique peut-elle calculer la dictée ? DICTEE_MATERIEL=cpu ou carte mise de côté : non, sans essai.
    Sinon, un essai dans un processus à part avec ce modèle, sauf si un essai a déjà réussi (oui) ou si ce modèle, ou
    déjà deux modèles, ont raté le leur (non)."""
    global _reussi
    if get_settings().dictee_materiel == "cpu" or _desactive:
        return False
    with _verrou_essai:
        if _reussi:
            return True
        if dossier in _echecs or len(_echecs) >= ESSAIS_RATES_MAX:
            return False
        if _essayer(dossier):
            _reussi = True
        else:
            _echecs.add(dossier)
        return _reussi


def desactiver() -> None:
    """La carte a échoué en plein calcul : la dictée passe sur le processeur jusqu'au redémarrage de l'API."""
    global _desactive
    _desactive = True


def _essayer(dossier: str) -> bool:
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() < 1:
            log.info("Dictée sur le processeur : aucune carte graphique NVIDIA visible.")
            return False
    except Exception:
        return False
    preparer_bibliotheques()
    delai = get_settings().dictee_essai_gpu_secondes
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        fin = subprocess.run(
            [sys.executable, str(ESSAI), dossier, type_calcul()],
            capture_output=True, text=True, timeout=delai, env=os.environ.copy(), **options,
        )
    except subprocess.TimeoutExpired:
        log.warning("Dictée sur le processeur : l'essai de la carte graphique a dépassé %.0f s (arrêté).", delai)
        return False
    except OSError:
        log.warning("Dictée sur le processeur : essai de la carte graphique impossible.", exc_info=True)
        return False
    if fin.returncode != 0:
        derniere = (fin.stderr or "").strip().splitlines()[-1:] or ["sans message"]
        log.warning("Dictée sur le processeur : la carte graphique ne calcule pas (%s).", derniere[0])
        return False
    log.info("Dictée sur la carte graphique : %s.", (fin.stdout or "").strip() or "essai réussi")
    return True


def oublier() -> None:
    """Oublie les essais et la mise de côté (tests, ou après l'installation des bibliothèques sans redémarrer)."""
    global _reussi, _desactive
    with _verrou_essai:
        _reussi = False
        _desactive = False
        _echecs.clear()
