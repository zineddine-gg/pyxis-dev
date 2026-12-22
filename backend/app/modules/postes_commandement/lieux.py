"""Lieux prédéfinis du poste de commandement fixe, où se regroupent les PCF (demande de l'utilisateur, test du 15/12).

L'autorité du plan (ou son représentant) choisit un lieu dans cette liste ; il n'y a plus de position libre : le GPS et le point sur la carte
servent seulement à la tente du PCO. Les positions d'El Kseur viennent des plans ONS du RGPH 2020 (couche
« équipements » de la carte). Pour un territoire dont aucun document ne donne les positions, les deux sièges sont
proposés et placés au centre du territoire, et l'écran le dit : aucune adresse n'est inventée.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.modules.postes_commandement.models import CENTRE, LIEU
from app.modules.territoires.models import Territoire


@dataclass(frozen=True)
class LieuFixe:
    code: str
    latitude: float
    longitude: float
    source: str  # LIEU (position relevée dans un document) ou CENTRE (centre du territoire)


# (nom de la commune) -> code du lieu -> (latitude, longitude)
_POSITIONS: dict[str, dict[str, tuple[float, float]]] = {
    "El Kseur": {
        "siege_autorite": (36.678464, 4.850232),  # « Nouveau Siège A.P.C »
        "siege_protection_civile": (36.675294, 4.850725),  # « Protection Civile »
        "daira": (36.678062, 4.850819),  # « DAIRA »
        "centre_culturel": (36.676643, 4.857599),  # « Centre Culturel »
    },
}
_PAR_DEFAUT = ("siege_autorite", "siege_protection_civile")


def lieux_fixes(territoire: Territoire) -> list[LieuFixe]:
    """Lieux proposés pour le poste fixe d'un plan de ce territoire."""
    connus = _POSITIONS.get(territoire.nom) if territoire.type == "commune" else None
    if connus:
        return [LieuFixe(code, lat, lon, LIEU) for code, (lat, lon) in connus.items()]
    if territoire.latitude is None or territoire.longitude is None:
        return []
    return [LieuFixe(code, territoire.latitude, territoire.longitude, CENTRE) for code in _PAR_DEFAUT]
