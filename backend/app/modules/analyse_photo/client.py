"""Appel à la route d'analyse du service IA local (ai-service, POST /vision/analyser).

Chaque réponse est relue ici avec les mêmes listes fermées que le service IA : une valeur hors liste, un champ en
trop ou une incohérence font refuser la réponse (elle n'est jamais devinée).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.modules.analyse_photo import referentiels as ref

TYPES_PHOTO = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
CHAMPS = (
    "elements",
    "degats_visibles",
    "passage",
    "personnes_visibles",
    "personnes_en_danger",
    "qualite",
    "hors_sujet",
    "description",
)


class EchecAnalyse(Exception):
    """L'analyse n'a pas abouti. `code` : injoignable, modele_absent, occupe, trop_lent, reponse_non_conforme,
    image_illisible, photo_absente, erreur_service. `definitif` : inutile de réessayer."""

    def __init__(self, code: str, definitif: bool = False):
        super().__init__(code)
        self.code = code
        self.definitif = definitif


@dataclass
class ResultatAnalyse:
    analyse: dict
    modele: str
    duree_ms: int


def url_analyse() -> str:
    settings = get_settings()
    return settings.analyse_photo_url or settings.ai_service_url.rstrip("/") + "/vision/analyser"


def controler_analyse(analyse: object) -> dict:
    """Relit la réponse du modèle. Lève EchecAnalyse("reponse_non_conforme") au moindre écart."""
    if not isinstance(analyse, dict) or set(analyse) != set(CHAMPS):
        raise EchecAnalyse("reponse_non_conforme")
    elements = analyse["elements"]
    if not isinstance(elements, list) or len(elements) > len(ref.ELEMENTS):
        raise EchecAnalyse("reponse_non_conforme")
    vus = []
    for e in elements:
        if (
            not isinstance(e, dict)
            or set(e) != {"element", "confiance"}
            or e["element"] not in ref.ELEMENTS
            or e["confiance"] not in ref.CONFIANCES
        ):
            raise EchecAnalyse("reponse_non_conforme")
        vus.append(e["element"])
    controles = (
        ("degats_visibles", ref.DEGATS),
        ("passage", ref.PASSAGES),
        ("personnes_visibles", ref.OUI_NON),
        ("personnes_en_danger", ref.OUI_NON),
        ("qualite", ref.QUALITES),
    )
    if any(analyse[champ] not in valeurs for champ, valeurs in controles):
        raise EchecAnalyse("reponse_non_conforme")
    if not isinstance(analyse["hors_sujet"], bool) or not isinstance(analyse["description"], str):
        raise EchecAnalyse("reponse_non_conforme")
    description = " ".join(analyse["description"].split())
    if (
        len(vus) != len(set(vus))
        or not description
        or len(description) > 300
        or (analyse["hors_sujet"] and vus)
        or (analyse["qualite"] == "inexploitable" and vus)
        or (analyse["personnes_visibles"] == "non" and analyse["personnes_en_danger"] == "oui")
    ):
        raise EchecAnalyse("reponse_non_conforme")
    return {**analyse, "elements": [dict(e) for e in elements], "description": description}


def analyser_fichier(chemin: Path | None) -> ResultatAnalyse:
    """Envoie la photo au service IA local et rend l'analyse contrôlée."""
    if chemin is None or not chemin.is_file():
        raise EchecAnalyse("photo_absente", definitif=True)
    settings = get_settings()
    type_mime = TYPES_PHOTO.get(chemin.suffix.lower())
    if type_mime is None:
        raise EchecAnalyse("image_illisible", definitif=True)
    try:
        with chemin.open("rb") as fichier:
            reponse = httpx.post(
                url_analyse(),
                files={"image": ("photo" + chemin.suffix.lower(), fichier, type_mime)},
                timeout=settings.analyse_photo_timeout_secondes,
            )
    except httpx.TimeoutException:
        raise EchecAnalyse("trop_lent") from None
    except httpx.HTTPError:
        raise EchecAnalyse("injoignable") from None
    if reponse.status_code == 200:
        try:
            corps = reponse.json()
            analyse = controler_analyse(corps["analyse"])
            modele = str(corps["modele"])[:80]
            duree_ms = int(corps["duree_ms"])
        except EchecAnalyse:
            raise
        except (ValueError, KeyError, TypeError):
            raise EchecAnalyse("reponse_non_conforme") from None
        return ResultatAnalyse(analyse=analyse, modele=modele, duree_ms=duree_ms)
    if reponse.status_code == 422:
        raise EchecAnalyse("image_illisible", definitif=True)
    if reponse.status_code == 502:
        raise EchecAnalyse("reponse_non_conforme")
    if reponse.status_code == 503:
        detail = _detail(reponse)
        raise EchecAnalyse(detail if detail in ("modele_absent", "occupe") else "injoignable")
    if reponse.status_code == 504:
        raise EchecAnalyse("trop_lent")
    raise EchecAnalyse("erreur_service")


def _detail(reponse: httpx.Response) -> str:
    try:
        return str(reponse.json().get("detail", ""))
    except ValueError:
        return ""
