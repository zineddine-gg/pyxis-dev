"""Réglages du module de vision, lus dans l'environnement (jamais écrits dans le code).

- OLLAMA_HOST : adresse du serveur Ollama local (défaut http://localhost:11434). Il doit rester sur nos serveurs :
  aucune photo ne part vers un service extérieur.
- VISION_MODEL : modèle de vision (défaut qwen3-vl:4b-instruct, présent dans la bibliothèque Ollama, environ 3,3 Go).
- VISION_TIMEOUT : délai maximal d'une analyse, en secondes (défaut 120).
- VISION_KEEP_ALIVE : durée pendant laquelle Ollama garde le modèle en mémoire après une analyse (défaut 30s). Court,
  car la carte de test n'a que 6 Go et le modèle de texte en a besoin aussi.
- VISION_ATTENTE : temps d'attente maximal quand une autre analyse est en cours (défaut : VISION_TIMEOUT).
- VISION_COTE_MAX : plus grand côté de l'image envoyée au modèle, en pixels (défaut 1024).
- VISION_TAILLE_MAX_MO : taille maximale du fichier reçu, en Mo (défaut 10).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAUT_HOTE = "http://localhost:11434"
DEFAUT_MODELE = "qwen3-vl:4b-instruct"
DEFAUT_TIMEOUT_S = 120.0
DEFAUT_KEEP_ALIVE = "30s"
DEFAUT_COTE_MAX = 1024
DEFAUT_TAILLE_MAX_MO = 10.0
# Au-delà, l'image est refusée avant d'être décodée (protection contre les images « bombes »).
PIXELS_MAX = 40_000_000


@dataclass(frozen=True)
class ReglagesVision:
    ollama_host: str = DEFAUT_HOTE
    modele: str = DEFAUT_MODELE
    timeout_s: float = DEFAUT_TIMEOUT_S
    keep_alive: str = DEFAUT_KEEP_ALIVE
    attente_s: float = DEFAUT_TIMEOUT_S
    cote_max: int = DEFAUT_COTE_MAX
    taille_max_octets: int = int(DEFAUT_TAILLE_MAX_MO * 1024 * 1024)
    pixels_max: int = PIXELS_MAX


def _nombre(env: Mapping[str, str], nom: str, defaut: float) -> float:
    brut = (env.get(nom) or "").strip()
    if not brut:
        return defaut
    try:
        valeur = float(brut)
    except ValueError as exc:
        raise ValueError(f"{nom} doit être un nombre") from exc
    if valeur <= 0:
        raise ValueError(f"{nom} doit être positif")
    return valeur


def lire_reglages(env: Mapping[str, str] | None = None) -> ReglagesVision:
    """Lit les réglages ; une valeur absente prend son défaut, une valeur invalide arrête le démarrage."""
    env = os.environ if env is None else env
    timeout = _nombre(env, "VISION_TIMEOUT", DEFAUT_TIMEOUT_S)
    cote = int(_nombre(env, "VISION_COTE_MAX", DEFAUT_COTE_MAX))
    if cote < 64:
        raise ValueError("VISION_COTE_MAX doit valoir au moins 64")
    return ReglagesVision(
        ollama_host=(env.get("OLLAMA_HOST") or "").strip() or DEFAUT_HOTE,
        modele=(env.get("VISION_MODEL") or "").strip() or DEFAUT_MODELE,
        timeout_s=timeout,
        keep_alive=(env.get("VISION_KEEP_ALIVE") or "").strip() or DEFAUT_KEEP_ALIVE,
        attente_s=_nombre(env, "VISION_ATTENTE", timeout),
        cote_max=cote,
        taille_max_octets=int(_nombre(env, "VISION_TAILLE_MAX_MO", DEFAUT_TAILLE_MAX_MO) * 1024 * 1024),
    )
