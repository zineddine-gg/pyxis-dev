"""Schémas de la zone d'évacuation proposée (suite 10, tâche 70)."""

from typing import Literal

from pydantic import BaseModel


class ThinkHazardOut(BaseModel):
    # VLO | LOW | MED | HIG : le plus élevé des aléas liés au type.
    niveau: str | None
    aleas: dict[str, str]
    # « ThinkHazard (GFDRR), données 2020 » (licence CC-BY : à afficher avec le niveau).
    citation: str
    division: str
    recupere_le: str | None = None


class PropositionZoneOut(BaseModel):
    """Zone proposée, que l'autorité garde, modifie ou refuse. `origine` : « ia » (modèle) ou « regles » (service d'IA
    éteint, lent, injoignable ou réponse non conforme : `echec` dit pourquoi)."""

    origine: Literal["ia", "regles"]
    echec: str | None = None
    type_code: str
    au_declenchement: bool
    mode: Literal["zone", "cercle"]
    zone_id: int | None
    zone_libelle: str
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    raison: str
    # Version arabe de la raison : écrite par les règles ; pour le modèle, seulement s'il la donne.
    raison_ar: str | None = None
    # Suite 11, tâche 82 : vrai quand le modèle n'a pas donné l'arabe et que les règles l'ont écrit (résumé).
    raison_ar_regles: bool = False
    lieux_cites: list[str] = []
    # signalement | territoire | aucun : d'où vient le centre.
    centre_source: str
    thinkhazard: ThinkHazardOut | None
    faits_ons: dict
    # Codes connus du serveur (traduits à l'écran) ; et données manquantes dites par le modèle (texte).
    donnees_manquantes: list[str]
    donnees_manquantes_ia: list[str] = []
    regles_rayon_m: int
