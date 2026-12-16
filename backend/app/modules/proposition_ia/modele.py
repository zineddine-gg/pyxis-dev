"""Appel au modèle qui propose les moyens (suite 7, tâche 50).

Contrat (à coder par le pôle IA dans ai-service, route POST /proposer-moyens ; non fournie dans ce dépôt) :
- reçu : les FAITS seulement (voir `faits` dans service.py) : type, gravité, personnes concernées, éléments vus sur la
  photo (listes fermées), numéro de mon module, nombre d'agents libres, tâches possibles (codes et textes du canevas),
  modules possibles en renfort (numéros), types de moyens disponibles par module (nombres), exercice ou non. Jamais un
  nom, un numéro de téléphone, une adresse, un identifiant de compte ni la description écrite par le citoyen ;
- rendu : {"agents": <nombre>, "taches": [{"code": "T1-1", "priorite": 1}], "renforts": [{"module": 3, "agents": 2,
  "moyens": [{"type": "medical", "quantite": 1}]}]}. Le serveur relit tout (service.py) : rien n'est cru sur parole.

Le modèle est éteint par défaut (`proposition_ia_active`) : la proposition se fait alors par les règles simples.
"""

from __future__ import annotations

import time

import httpx

from app.core.config import get_settings


# Raisons du repli « sans IA » (affichées à l'écran en français et en arabe).
CODES_ECHEC = ("desactivee", "trop_lent", "injoignable", "reponse_non_conforme")


class EchecModele(Exception):
    """Le modèle n'a pas répondu à temps ou pas comme convenu. `code` : desactivee, trop_lent, injoignable,
    reponse_non_conforme."""

    def __init__(self, code: str):
        assert code in CODES_ECHEC, code
        super().__init__(code)
        self.code = code


def url_modele() -> str:
    settings = get_settings()
    return settings.proposition_ia_url or settings.ai_service_url.rstrip("/") + "/proposer-moyens"


def appeler(faits: dict) -> tuple[dict, int]:
    """Envoie les faits au modèle ; renvoie (réponse brute, durée en ms). Lève EchecModele."""
    settings = get_settings()
    if not settings.proposition_ia_active:
        raise EchecModele("desactivee")
    debut = time.monotonic()
    try:
        with httpx.Client(timeout=settings.proposition_ia_delai_secondes) as client:
            reponse = client.post(url_modele(), json=faits)
    except httpx.TimeoutException as exc:
        raise EchecModele("trop_lent") from exc
    except httpx.HTTPError as exc:
        raise EchecModele("injoignable") from exc
    if reponse.status_code != 200:
        raise EchecModele("injoignable")
    try:
        corps = reponse.json()
    except ValueError as exc:
        raise EchecModele("reponse_non_conforme") from exc
    if not isinstance(corps, dict):
        raise EchecModele("reponse_non_conforme")
    return corps, int((time.monotonic() - debut) * 1000)
