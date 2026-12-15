"""La réponse imposée au modèle de vision, et son contrôle côté serveur.

Le même schéma sert deux fois : il est donné à Ollama (paramètre « format ») pour contraindre la sortie du modèle, puis
la réponse est relue ici en mode strict. Une valeur hors liste, un champ en trop, un élément en double ou une réponse
incohérente sont refusés : on ne devine jamais ce que le modèle « voulait dire ».
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ELEMENTS = (
    "feu",
    "fumee",
    "inondation",
    "batiment_effondre",
    "batiment_fissure",
    "route_effondree",
    "route_bloquee",
    "pont_endommage",
    "glissement_terrain",
    "accident_vehicules",
    "arbre_ou_poteau_tombe",
    "pollution_visible",
    "neige_ou_verglas",
)
Element = Literal[
    "feu",
    "fumee",
    "inondation",
    "batiment_effondre",
    "batiment_fissure",
    "route_effondree",
    "route_bloquee",
    "pont_endommage",
    "glissement_terrain",
    "accident_vehicules",
    "arbre_ou_poteau_tombe",
    "pollution_visible",
    "neige_ou_verglas",
]
Confiance = Literal["forte", "moyenne", "faible"]
Degats = Literal["aucun", "legers", "importants", "impossible_a_dire"]
Passage = Literal["libre", "gene", "coupe", "non_visible"]
OuiNon = Literal["oui", "non", "incertain"]
Qualite = Literal["bonne", "faible", "inexploitable"]

DESCRIPTION_MAX = 300


def _sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")


# Mots qui feraient dire à la description plus que ce que la photo montre. Le texte est comparé sans accents ni
# majuscules. Un mot présent fait refuser toute la réponse (règles 4, 5 et 7 de la suite 5).
_MOTS_INTERDITS = {
    # Règle 7 : ne jamais dire qu'une photo est vraie, fausse ou faite par une IA.
    "authenticite": (
        r"\bvraie?s?\b",
        r"\bfaux\b",
        r"\bfausses?\b",
        r"\bauthentique",
        r"\btruque",
        r"\bretouche",
        r"\bphotomontage",
        r"\bmontage\b",
        r"\bgenere(e|es|s)?\b",
        r"intelligence artificielle",
        r"\bdeepfake",
        r"\bfake\b",
    ),
    # Règle 5 : la cause n'est jamais affirmée par la photo.
    "cause": (
        r"\bcause",
        r"\bdue?s?\s+a\b",
        r"\bprovoque",
        r"\bsuite\s+(a|au|aux)\b",
        r"\ben raison\b",
        r"\bseisme",
        r"\btremblement",
        r"\bcriminel",
        r"\battentat",
        r"\bsabotage",
    ),
    # Règle 4 : pas d'identification (âge, sexe, origine, visage, plaque d'immatriculation). « Plaque » seul n'est pas
    # refusé : « plaque de verglas » est une description utile.
    "identification": (
        r"\bhommes?\b",
        r"\bfemmes?\b",
        r"\bgarcons?\b",
        r"\bfilles?\b",
        r"\benfants?\b",
        r"\bbebes?\b",
        r"\bages?\b",
        r"\bagee?s?\b",
        r"\bjeunes?\b",
        r"\bvisages?\b",
        r"\bimmatricul",
        r"\bnationalite",
        r"\borigine\b",
    ),
}
_MOTIFS = {cle: tuple(re.compile(m) for m in motifs) for cle, motifs in _MOTS_INTERDITS.items()}
# Une suite de chiffres pourrait recopier une plaque ou un numéro de téléphone lu sur la photo.
_CHIFFRES = re.compile(r"\d[\d\s.\-/]{3,}\d|\d{4,}")


def raison_description_refusee(description: str) -> str | None:
    """Rend la famille de règles enfreinte par la description, ou None si elle est acceptable."""
    texte = _sans_accents(description)
    for famille, motifs in _MOTIFS.items():
        if any(m.search(texte) for m in motifs):
            return famille
    if _CHIFFRES.search(texte):
        return "identification"
    return None


class ElementVu(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    element: Element
    confiance: Confiance


class AnalyseVision(BaseModel):
    """Ce que le modèle voit sur la photo. Une description, jamais une décision."""

    model_config = ConfigDict(extra="forbid", strict=True)

    elements: list[ElementVu] = Field(max_length=len(ELEMENTS))
    degats_visibles: Degats
    passage: Passage
    personnes_visibles: OuiNon
    personnes_en_danger: OuiNon
    qualite: Qualite
    hors_sujet: bool
    description: str = Field(max_length=DESCRIPTION_MAX)

    @field_validator("description")
    @classmethod
    def _description(cls, valeur: str) -> str:
        # Une seule phrase courte : les retours à la ligne et espaces multiples sont ramenés à un espace.
        propre = " ".join(valeur.split())
        if not propre:
            raise ValueError("description vide")
        raison = raison_description_refusee(propre)
        if raison:
            raise ValueError(f"description refusée ({raison})")
        return propre

    @model_validator(mode="after")
    def _coherence(self) -> AnalyseVision:
        vus = [e.element for e in self.elements]
        if len(vus) != len(set(vus)):
            raise ValueError("élément en double")
        if self.hors_sujet and self.elements:
            raise ValueError("hors sujet mais des éléments de risque sont listés")
        if self.qualite == "inexploitable" and self.elements:
            raise ValueError("photo inexploitable mais des éléments sont listés")
        if self.personnes_visibles == "non" and self.personnes_en_danger == "oui":
            raise ValueError("personnes en danger sans personne visible")
        return self


def schema_pour_ollama() -> dict:
    """Schéma JSON donné à Ollama pour contraindre la sortie du modèle."""
    return AnalyseVision.model_json_schema()


class ReponseAnalyse(BaseModel):
    """Réponse de la route POST /vision/analyser."""

    model_config = ConfigDict(extra="forbid")

    analyse: AnalyseVision
    modele: str
    duree_ms: int
