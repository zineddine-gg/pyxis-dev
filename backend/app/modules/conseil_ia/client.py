"""Suite 6, partie B : appel au conseiller du service IA (ai-service, routes /conseil/...), sur nos serveurs.

Éteint par défaut (CONSEIL_IA_ACTIVE=false) : rien n'est appelé et l'écran garde les faits et les règles. Le dossier
remis ne contient ni nom ni téléphone (dossier.py).
"""

from __future__ import annotations

import httpx

from app.core.config import get_settings


class ConseilIndisponible(Exception):
    """Service éteint, injoignable, trop lent ou réponse illisible : message simple, les règles restent affichées."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def actif() -> bool:
    return bool(get_settings().conseil_ia_active)


def url(route: str) -> str:
    settings = get_settings()
    base = (settings.conseil_ia_url or f"{settings.ai_service_url.rstrip('/')}/conseil").rstrip("/")
    return f"{base}/{route.lstrip('/')}"


def appeler(route: str, charge: dict) -> dict:
    if not actif():
        raise ConseilIndisponible("eteint")
    try:
        reponse = httpx.post(url(route), json=charge, timeout=get_settings().conseil_ia_delai_secondes)
    except httpx.TimeoutException as exc:
        raise ConseilIndisponible("trop_lent") from exc
    except httpx.HTTPError as exc:
        raise ConseilIndisponible("injoignable") from exc
    if reponse.status_code != 200:
        raise ConseilIndisponible("erreur_service")
    try:
        donnees = reponse.json()
    except ValueError as exc:
        raise ConseilIndisponible("reponse_illisible") from exc
    if not isinstance(donnees, dict):
        raise ConseilIndisponible("reponse_illisible")
    return donnees
