"""Saisie d'une évacuation (OC-12 C2, D28 ; L3). À part de schemas.py : le formulaire de déclenchement du plan
(plans/schemas.py) la reprend, et schemas.py importe déjà plans/schemas.py."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.evacuations.models import PRECISION_MAX, RAISON_ZONE_MAX, RAYON_MAX, RAYON_MIN

MotifEvacuation = Literal[
    "montee_eaux", "front_feu", "effondrement", "fuite_gaz", "glissement_terrain", "repliques", "autre"
]
ConsigneEvacuation = Literal[
    "point_regroupement", "itineraire", "vulnerables_dabord", "couper_gaz_electricite", "hebergement_provisoire",
    "transport_sans_vehicule", "recensement",
]
# Suite 10, tâche 70 : la zone vient-elle de la proposition (IA ou règles), gardée, modifiée ou refusée, ou d'un tracé à
# la main ? Valeurs de models.ORIGINES_ZONE.
OrigineZone = Literal[
    "ia_gardee", "ia_modifiee", "ia_refusee", "regles_gardee", "regles_modifiee", "regles_refusee", "manuelle"
]


class EvacuationIn(BaseModel):
    """Décision directe de l'autorité du plan (L3 : la Protection civile ne propose plus), pendant le plan ou dans le
    formulaire de déclenchement. Zone du référentiel OU cercle (centre cliqué sur la carte et rayon) ; commune évacuée
    pour un plan de wilaya (sinon la plus proche du centre)."""

    model_config = ConfigDict(extra="forbid")

    zone_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    rayon_m: int | None = Field(default=None, ge=RAYON_MIN, le=RAYON_MAX)
    commune_id: int | None = None
    motif_code: MotifEvacuation
    precision: str = Field(default="", max_length=PRECISION_MAX)
    consignes: list[ConsigneEvacuation] = Field(default_factory=list, max_length=10)
    consigne_precision: str = Field(default="", max_length=PRECISION_MAX)
    # Modules à prévenir (vide : liste par défaut) ; le module 1 est toujours ajouté.
    modules: list[int] = Field(default_factory=list, max_length=13)
    # Suite 10, tâche 70 : origine de la zone et raison écrite de la proposition (recopiée pour la traçabilité).
    zone_origine: OrigineZone | None = None
    zone_raison: str = Field(default="", max_length=RAISON_ZONE_MAX)
