"""Appel au modèle qui propose la zone d'évacuation (suite 10, tâche 70).

Contrat (à coder par l'équipe IA dans ai-service, route POST /proposer-zone-evacuation ; voir
taches/PATCH_EQUIPE_ZONE_IA.md) :
- reçu : les FAITS seulement (`faits` dans service.py) : type de catastrophe, lieu du signalement (coordonnées),
  niveaux ThinkHazard, zones à risque du territoire (identifiant, libellé, type, niveau, centre, rayon), faits des cartes
  ONS (distance au cours d'eau, nombre de constructions, équipements, lieux nommés tels qu'écrits dans les couches),
  données manquantes, proposition des règles. Jamais un nom de personne, un téléphone ni la description du citoyen ;
- rendu : {"mode": "zone" | "cercle", "zone_id": <id d'une zone reçue> | null, "latitude": .., "longitude": ..,
  "rayon_m": .., "raison": "<texte en français>", "lieux_cites": ["<noms reçus>"], "donnees_manquantes": ["…"]}.
Le serveur relit tout (service.py) : rien n'est cru sur parole.

Éteint par défaut (`zone_ia_active`) : la proposition se fait alors par les règles, marquée « proposée par les règles ».
"""

from __future__ import annotations

import httpx

from app.core.config import get_settings

CODES_ECHEC = ("desactivee", "trop_lent", "injoignable", "reponse_non_conforme")


class EchecModele(Exception):
    def __init__(self, code: str):
        assert code in CODES_ECHEC, code
        super().__init__(code)
        self.code = code


def url_modele() -> str:
    settings = get_settings()
    return settings.zone_ia_url or settings.ai_service_url.rstrip("/") + "/proposer-zone-evacuation"


def appeler(faits: dict) -> dict:
    settings = get_settings()
    if not settings.zone_ia_active:
        raise EchecModele("desactivee")
    try:
        with httpx.Client(timeout=settings.zone_ia_delai_secondes) as client:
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
    return corps
