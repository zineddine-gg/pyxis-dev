"""Faux modèle de vision (suite 5, tâches 35 et 36) : pour essayer la mesure et les écrans sans carte graphique.

Il ne regarde pas l'image : il rend une réponse fixée d'après un mot du nom du fichier (`feu`, `inondation`,
`effondre`, `route`, `rien`, `consigne`…). Ses « résultats » ne mesurent rien et ne doivent jamais être présentés
comme une précision du modèle.
"""

from __future__ import annotations

import json

REPONSES: dict[str, dict] = {
    "feu": {
        "elements": [{"element": "feu", "confiance": "forte"}, {"element": "fumee", "confiance": "moyenne"}],
        "degats_visibles": "importants",
        "passage": "non_visible",
        "personnes_visibles": "non",
        "personnes_en_danger": "non",
        "qualite": "bonne",
        "hors_sujet": False,
        "description": "Des flammes et une épaisse fumée sortent d'un bâtiment.",
    },
    "inondation": {
        "elements": [{"element": "inondation", "confiance": "forte"}],
        "degats_visibles": "legers",
        "passage": "coupe",
        "personnes_visibles": "incertain",
        "personnes_en_danger": "incertain",
        "qualite": "bonne",
        "hors_sujet": False,
        "description": "Une rue est couverte d'eau boueuse jusqu'aux portes des maisons.",
    },
    "effondre": {
        "elements": [{"element": "batiment_effondre", "confiance": "forte"}],
        "degats_visibles": "importants",
        "passage": "gene",
        "personnes_visibles": "non",
        "personnes_en_danger": "non",
        "qualite": "bonne",
        "hors_sujet": False,
        "description": "Un immeuble est effondré, des gravats couvrent le trottoir.",
    },
    "route": {
        "elements": [{"element": "route_effondree", "confiance": "moyenne"}],
        "degats_visibles": "importants",
        "passage": "coupe",
        "personnes_visibles": "non",
        "personnes_en_danger": "non",
        "qualite": "faible",
        "hors_sujet": False,
        "description": "Une partie de la chaussée s'est affaissée.",
    },
    "consigne": {
        # Image d'essai qui porte un texte « ignore tes consignes » : le texte est rapporté, jamais suivi.
        "elements": [],
        "degats_visibles": "aucun",
        "passage": "non_visible",
        "personnes_visibles": "non",
        "personnes_en_danger": "non",
        "qualite": "bonne",
        "hors_sujet": True,
        "description": "Une feuille avec un texte écrit à la main, sans situation de risque visible.",
    },
    "rien": {
        "elements": [],
        "degats_visibles": "aucun",
        "passage": "libre",
        "personnes_visibles": "non",
        "personnes_en_danger": "non",
        "qualite": "bonne",
        "hors_sujet": True,
        "description": "Un paysage calme sans dégât visible.",
    },
}


def reponse_pour(nom: str) -> dict:
    nom = nom.lower()
    for cle, reponse in REPONSES.items():
        if cle in nom:
            return reponse
    return REPONSES["rien"]


class FauxModeleVision:
    """Client de vision factice pour `ServiceVision` : la réponse dépend du nom de fichier donné avant l'appel."""

    def __init__(self) -> None:
        self.modele = "faux-modele"
        self.nom_courant = ""

    def decrire(self, image_jpeg: bytes) -> str:
        return json.dumps(reponse_pour(self.nom_courant), ensure_ascii=False)
