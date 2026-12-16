"""Réglages du conseiller, lus dans l'environnement (jamais écrits dans le code).

- OLLAMA_HOST : adresse du serveur Ollama local (défaut http://localhost:11434), sur nos serveurs.
- CONSEIL_MODEL : modèle de texte (défaut qwen2.5:7b).
- CONSEIL_TIMEOUT : délai maximal d'un appel au modèle, en secondes (défaut 240).
- CONSEIL_KEEP_ALIVE : durée de maintien du modèle en mémoire après un calcul (défaut 5m).
- CONSEIL_RELECTURE : 1 (défaut) pour la relecture par le modèle de ses propres conseils, 0 pour la couper. La tâche 45
  mesure si elle aide (eval/conseil) ; si elle n'aide pas, la couper ici.
- CONSEIL_ATTENTE : attente maximale quand un autre calcul occupe le modèle (défaut : CONSEIL_TIMEOUT).
- CONSEIL_NUM_CTX : taille du contexte donnée au modèle (défaut 8192).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAUT_HOTE = "http://localhost:11434"
DEFAUT_MODELE = "qwen2.5:7b"
DEFAUT_TIMEOUT_S = 240.0
DEFAUT_KEEP_ALIVE = "5m"
DEFAUT_NUM_CTX = 8192


@dataclass(frozen=True)
class ReglagesConseil:
    ollama_host: str = DEFAUT_HOTE
    modele: str = DEFAUT_MODELE
    timeout_s: float = DEFAUT_TIMEOUT_S
    keep_alive: str = DEFAUT_KEEP_ALIVE
    relecture: bool = True
    attente_s: float = DEFAUT_TIMEOUT_S
    num_ctx: int = DEFAUT_NUM_CTX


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


def _booleen(env: Mapping[str, str], nom: str, defaut: bool) -> bool:
    brut = (env.get(nom) or "").strip().lower()
    if not brut:
        return defaut
    if brut in ("1", "true", "oui", "yes"):
        return True
    if brut in ("0", "false", "non", "no"):
        return False
    raise ValueError(f"{nom} doit valoir 0 ou 1")


def lire_reglages(env: Mapping[str, str] | None = None) -> ReglagesConseil:
    """Lit les réglages ; une valeur absente prend son défaut, une valeur invalide arrête le démarrage."""
    env = os.environ if env is None else env
    timeout = _nombre(env, "CONSEIL_TIMEOUT", DEFAUT_TIMEOUT_S)
    return ReglagesConseil(
        ollama_host=(env.get("OLLAMA_HOST") or "").strip() or DEFAUT_HOTE,
        modele=(env.get("CONSEIL_MODEL") or "").strip() or DEFAUT_MODELE,
        timeout_s=timeout,
        keep_alive=(env.get("CONSEIL_KEEP_ALIVE") or "").strip() or DEFAUT_KEEP_ALIVE,
        relecture=_booleen(env, "CONSEIL_RELECTURE", True),
        attente_s=_nombre(env, "CONSEIL_ATTENTE", timeout),
        num_ctx=int(_nombre(env, "CONSEIL_NUM_CTX", DEFAUT_NUM_CTX)),
    )
