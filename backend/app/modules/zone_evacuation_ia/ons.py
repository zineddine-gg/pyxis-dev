"""Faits tirés des cartes ONS d'El Kseur pour la zone d'évacuation (suite 10, tâche 70).

Les couches (RGPH 2020, `frontend/public/cartes/elkseur/`, produites par outils-claude/cartes/extraire.py) ne couvrent
que la commune d'El Kseur. Elles donnent : les cours d'eau, les numéros de constructions (un point par construction
numérotée), les équipements par catégorie et les lieux nommés. Elles ne donnent NI le relief, NI le contour des forêts :
ces données manquent, et la proposition le dit.

Le serveur lit le dossier `cartes_ons_dossier` (réglage) ; vide, il cherche le dossier du front dans le dépôt. Sur le
serveur Docker, le dossier est monté en lecture seule (docker-compose.yml). Dossier absent : « donnée manquante ».
Seuls des faits sortent d'ici : nombres, distances et noms tels qu'ils sont écrits dans les couches. Aucun nom n'est
inventé ni corrigé.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

# Emprise des couches (commune d'El Kseur), comme dans le front (CouchesOns.tsx).
SUD, OUEST, NORD, EST = 36.64, 4.76, 36.8, 4.93
# Catégories d'équipements utiles à une évacuation (personnes à déplacer ou lieux d'accueil possibles).
EQUIPEMENTS_UTILES = ("education", "sante", "secours", "securite", "sport_culture", "administration")
_RAYON_TERRE_M = 6_371_000.0


def dossier() -> Path | None:
    reglage = (get_settings().cartes_ons_dossier or "").strip()
    candidat = (
        Path(reglage)
        if reglage
        else Path(__file__).resolve().parents[4] / "frontend" / "public" / "cartes" / "elkseur"
    )
    return candidat if candidat.is_dir() else None


@lru_cache(maxsize=8)
def _couche(chemin: str) -> list[dict]:
    try:
        donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    entites = donnees.get("features") if isinstance(donnees, dict) else None
    return entites if isinstance(entites, list) else []


def couche(nom: str) -> list[dict] | None:
    """Entités d'une couche ; None si le dossier ou le fichier manque."""
    base = dossier()
    if base is None or not (base / f"{nom}.geojson").is_file():
        return None
    return _couche(str(base / f"{nom}.geojson"))


def dans_l_emprise(lat: float, lng: float) -> bool:
    return SUD <= lat <= NORD and OUEST <= lng <= EST


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _RAYON_TERRE_M * math.asin(math.sqrt(a))


def _distance_segment_m(lat: float, lng: float, a: list, b: list) -> float:
    """Distance d'un point à un segment [a, b] (coordonnées GeoJSON [lng, lat]), en projection locale plane."""
    kx = math.cos(math.radians(lat)) * 111_320.0
    ky = 110_540.0
    ax, ay = (a[0] - lng) * kx, (a[1] - lat) * ky
    bx, by = (b[0] - lng) * kx, (b[1] - lat) * ky
    dx, dy = bx - ax, by - ay
    longueur = dx * dx + dy * dy
    t = 0.0 if longueur == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / longueur))
    return math.hypot(ax + t * dx, ay + t * dy)


def _lignes(geometrie: dict) -> list[list]:
    if geometrie.get("type") == "LineString":
        return [geometrie.get("coordinates") or []]
    if geometrie.get("type") == "MultiLineString":
        return geometrie.get("coordinates") or []
    return []


def _point(entite: dict) -> tuple[float, float] | None:
    geometrie = entite.get("geometry") or {}
    coords = geometrie.get("coordinates")
    if geometrie.get("type") == "Point" and isinstance(coords, list) and len(coords) >= 2:
        return float(coords[1]), float(coords[0])
    return None


def cours_eau_le_plus_proche_m(lat: float, lng: float) -> float | None:
    entites = couche("eau")
    if not entites:
        return None
    meilleure: float | None = None
    for entite in entites:
        if (entite.get("properties") or {}).get("categorie") != "cours_eau":
            continue
        for ligne in _lignes(entite.get("geometry") or {}):
            for a, b in zip(ligne, ligne[1:]):
                d = _distance_segment_m(lat, lng, a, b)
                if meilleure is None or d < meilleure:
                    meilleure = d
    return round(meilleure) if meilleure is not None else None


def faits(lat: float, lng: float, rayon_m: int) -> dict:
    """Faits ONS autour d'un point, pour un rayon donné. `couvert` : le point est dans l'emprise des couches et le
    dossier est lisible ; sinon les autres clés sont absentes."""
    if dossier() is None or not dans_l_emprise(lat, lng):
        return {"couvert": False}
    resultat: dict = {"couvert": True}
    resultat["cours_eau_m"] = cours_eau_le_plus_proche_m(lat, lng)
    constructions = couche("constructions")
    if constructions is not None:
        resultat["constructions"] = sum(
            1 for e in constructions if (p := _point(e)) is not None and distance_m(lat, lng, *p) <= rayon_m
        )
    equipements = couche("equipements")
    if equipements is not None:
        comptes: dict[str, int] = {}
        for e in equipements:
            categorie = (e.get("properties") or {}).get("categorie")
            p = _point(e)
            if categorie in EQUIPEMENTS_UTILES and p is not None and distance_m(lat, lng, *p) <= rayon_m:
                comptes[categorie] = comptes.get(categorie, 0) + 1
        resultat["equipements"] = comptes
    lieux = couche("lieux")
    if lieux is not None:
        proches = []
        for e in lieux:
            nom = (e.get("properties") or {}).get("nom")
            p = _point(e)
            if isinstance(nom, str) and nom.strip() and p is not None:
                d = distance_m(lat, lng, *p)
                if d <= rayon_m + 500:
                    proches.append((round(d), nom.strip()))
        resultat["lieux"] = [{"nom": nom, "distance_m": d} for d, nom in sorted(proches)[:6]]
    return resultat
