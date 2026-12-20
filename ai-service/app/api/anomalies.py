"""Route IA de détection d'anomalies d'évacuation (IA3 — AVIS_15_CHOIX.md, point 1).

À la mise en œuvre d'un plan ORSEC, l'évacuation concerne les risques
1, 3, 5, 6, 8, 11, 13, 15, 17 et 18 de l'article 3 de la loi n° 24-04.

Deux cas d'anomalie sont détectés et signalés au PCF concerné :
1. La Protection civile déclare explicitement « évacuation non faite » ;
2. Le plan actif porte sur un risque de l'art. 3 de la loi 24-04 exigeant une évacuation,
   mais aucune évacuation n'a été décidée ni proposée.

Gouvernance stricte (même principe que D35 / EQ02-387 et RG05) :
- Simple signalement au PCF avec sa raison et ses références réglementaires.
- JAMAIS d'action automatique (aucune évacuation créée, aucun changement d'état de plan,
  aucune alerte citoyenne déclenchée automatiquement).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/anomalies", tags=["Anomalies IA"])

# Risques de l'article 3 de la loi n° 24-04 du 26 février 2024 concernés par l'évacuation
# (décision AVIS_15_CHOIX.md, point 1, 10/12/2026) : 1, 3, 5, 6, 8, 11, 13, 15, 17 et 18.
RISQUES_EVACUATION_LOI_24_04: dict[int, str] = {
    1: "Séismes",
    3: "Inondations",
    5: "Risques climatiques extrêmes",
    6: "Incendies de forêts",
    8: "Risques industriels et énergétiques",
    11: "Risques radiologiques et nucléaires",
    13: "Pollutions atmosphérique, marine et hydrique",
    15: "Catastrophes liées aux grands rassemblements",
    17: "Risques biotechnologiques",
    18: "Risques miniers",
}

# Correspondance catégories CADM (C1..C10) -> numéros de risques de l'art. 3 loi 24-04 exigeant une évacuation.
# C7 (santé humaine : isolement/soins) et C8 (santé animale et végétale) n'imposent pas d'évacuation systématique,
# sauf déclaration explicite « évacuation non faite » par la Protection civile.
CORRESPONDANCE_TYPE_RISQUES_24_04: dict[str, list[int]] = {
    "C1": [1],
    "C2": [3],
    "C3": [5],
    "C4": [6],
    "C5": [8, 18],
    "C6": [11],
    "C7": [],
    "C8": [],
    "C9": [13],
    "C10": [15],
}

SOURCES_OFFICIELLES = [
    "Loi n° 24-04 du 26 février 2024, art. 3 (risques 1, 3, 5, 6, 8, 11, 13, 15, 17, 18)",
    "Décret exécutif n° 19-59, art. 43 (module 1 : Secours, sauvetage et évacuation)",
]

MENTION_GOUVERNANCE = (
    "Simple signalement IA au PCF concerné : aucune action automatique n'a été déclenchée "
    "(décision humaine obligatoire — règle IA3 / D35)."
)


class DemandeAnalyseEvacuation(BaseModel):
    plan_reference: str = Field(min_length=1, max_length=40)
    plan_libelle: str = Field(min_length=1, max_length=200)
    territoire: str = Field(min_length=1, max_length=120)
    type_code: str = Field(min_length=1, max_length=10)
    type_libelle: str = Field(default="", max_length=200)
    phase: str = Field(default="urgence", max_length=32)
    exercice: bool = False
    nb_evacuations_decidees: int = Field(default=0, ge=0)
    nb_evacuations_proposees: int = Field(default=0, ge=0)
    declaration_non_faite: bool = False
    motif_declaration: str = Field(default="", max_length=200)
    precision_declaration: str = Field(default="", max_length=1000)
    risque_loi_24_04: int | None = Field(default=None, ge=1, le=18)


class ReponseAnomalieEvacuation(BaseModel):
    anomalie_detectee: bool
    type_anomalie: Literal["evacuation_non_faite", "evacuation_manquante", "aucune"]
    gravite: Literal["haute", "moyenne", "aucune"]
    raison: str
    recommandation_humaine: str
    risques_loi_24_04: list[int]
    risques_libelles: list[str]
    action_automatique: bool = False
    mention_gouvernance: str = MENTION_GOUVERNANCE
    sources: list[str] = Field(default_factory=lambda: list(SOURCES_OFFICIELLES))


def analyser_anomalie_evacuation(demande: DemandeAnalyseEvacuation) -> ReponseAnomalieEvacuation:
    """Analyse déterministe et transparente d'une anomalie d'évacuation (IA3)."""
    code = demande.type_code.strip().upper()
    risques_associes = list(CORRESPONDANCE_TYPE_RISQUES_24_04.get(code, []))
    if demande.risque_loi_24_04 is not None and demande.risque_loi_24_04 in RISQUES_EVACUATION_LOI_24_04:
        if demande.risque_loi_24_04 not in risques_associes:
            risques_associes.append(demande.risque_loi_24_04)
            risques_associes.sort()

    risques_libelles = [
        f"n° {num} ({RISQUES_EVACUATION_LOI_24_04[num]})"
        for num in risques_associes
        if num in RISQUES_EVACUATION_LOI_24_04
    ]
    libelle_type = demande.type_libelle or code
    prefixe_ex = "[EXERCICE] " if demande.exercice else ""

    # Cas 1 : Déclaration explicite « évacuation non faite » par la Protection civile (prioritaire).
    if demande.declaration_non_faite:
        detail_motif = demande.motif_declaration.strip()
        detail_precision = demande.precision_declaration.strip()
        complement = ""
        if detail_motif and detail_precision:
            complement = f" Motif déclaré : {detail_motif} ({detail_precision})."
        elif detail_motif:
            complement = f" Motif déclaré : {detail_motif}."
        elif detail_precision:
            complement = f" Précision : {detail_precision}."

        ref_loi = (
            f" Ce plan ({code} — {libelle_type}) relève des risques de l'art. 3 de la loi n° 24-04 "
            f"soumis à évacuation : {', '.join(risques_libelles)}."
            if risques_libelles
            else f" Plan concerné : {code} — {libelle_type}."
        )
        raison = (
            f"{prefixe_ex}Anomalie signalée sur {demande.plan_reference} ({demande.plan_libelle}, "
            f"territoire : {demande.territoire}) : la Protection civile a déclaré une « évacuation non faite »."
            f"{complement}{ref_loi}"
        )
        recommandation = (
            "Vérifier immédiatement auprès du PCO de la Protection civile (module 1) les obstacles "
            "empêchant l'évacuation, coordonner les moyens (modules 1, 2, 7, 12) et statuer sur la "
            "décision d'évacuation au niveau du PCF."
        )
        return ReponseAnomalieEvacuation(
            anomalie_detectee=True,
            type_anomalie="evacuation_non_faite",
            gravite="haute",
            raison=raison,
            recommandation_humaine=recommandation,
            risques_loi_24_04=risques_associes,
            risques_libelles=risques_libelles,
            action_automatique=False,
        )

    # Cas 2 : Risque de l'art. 3 loi 24-04 exigeant une évacuation, mais aucune évacuation décidée.
    exige_evacuation = len(risques_associes) > 0
    if exige_evacuation and demande.nb_evacuations_decidees == 0:
        if demande.nb_evacuations_proposees > 0:
            etat_evac = (
                f"{demande.nb_evacuations_proposees} proposition(s) d'évacuation en attente de décision, "
                "mais aucune évacuation décidée à ce stade"
            )
            gravite: Literal["haute", "moyenne"] = "moyenne"
        else:
            etat_evac = "aucune évacuation proposée ni décidée à ce stade"
            gravite = "haute"

        raison = (
            f"{prefixe_ex}Évacuation manquante détectée sur {demande.plan_reference} ({demande.plan_libelle}, "
            f"phase : {demande.phase}) : le risque {code} ({libelle_type}) correspond au(x) risque(s) "
            f"{', '.join(risques_libelles)} de l'art. 3 de la loi n° 24-04 qui prévoient une évacuation, "
            f"or il y a {etat_evac}."
        )
        recommandation = (
            "Faire un point rapide avec le PCO de la Protection civile (module 1) pour confirmer si "
            "une évacuation de population doit être engagée ou si la mise à l'abri sur place suffit."
        )
        return ReponseAnomalieEvacuation(
            anomalie_detectee=True,
            type_anomalie="evacuation_manquante",
            gravite=gravite,
            raison=raison,
            recommandation_humaine=recommandation,
            risques_loi_24_04=risques_associes,
            risques_libelles=risques_libelles,
            action_automatique=False,
        )

    # Cas 3 : Aucune anomalie détectée.
    if not exige_evacuation:
        raison = (
            f"Aucune anomalie d'évacuation détectée sur {demande.plan_reference} : la catégorie {code} "
            f"({libelle_type}) ne fait pas partie des risques 1, 3, 5, 6, 8, 11, 13, 15, 17 et 18 "
            "de l'art. 3 de la loi n° 24-04 imposant une évacuation systématique."
        )
    else:
        raison = (
            f"Aucune anomalie d'évacuation détectée sur {demande.plan_reference} : "
            f"{demande.nb_evacuations_decidees} évacuation(s) déjà décidée(s) pour le risque {code}."
        )

    return ReponseAnomalieEvacuation(
        anomalie_detectee=False,
        type_anomalie="aucune",
        gravite="aucune",
        raison=raison,
        recommandation_humaine="Aucune action requise au titre du contrôle d'évacuation.",
        risques_loi_24_04=risques_associes,
        risques_libelles=risques_libelles,
        action_automatique=False,
    )


@router.post("/evacuation", response_model=ReponseAnomalieEvacuation)
def detecter_anomalie_evacuation(demande: DemandeAnalyseEvacuation) -> ReponseAnomalieEvacuation:
    """Détecte une anomalie « évacuation non faite » ou « évacuation manquante » et retourne le signalement."""
    return analyser_anomalie_evacuation(demande)
