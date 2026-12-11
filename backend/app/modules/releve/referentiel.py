"""L5 : mesures de relèvement suivies pendant la phase de relèvement d'un plan.

Choix de l'application (OC-L5) : la liste des mesures et leur répartition entre les modules (numéros des 13 modules
du décret 19-59) ne sont fixées par aucun texte. Correction L5-3 : le soutien psychologique et les services de santé
(loi 24-04, art. 80) sont suivis par le module 3 (santé). Les libellés français servent au journal et au rapport de
levée ; l'écran les traduit par leur code.
"""

from __future__ import annotations

MESURES: dict[str, dict] = {
    "hebergement": {"libelle": "Hébergement et relogement provisoire des sinistrés", "modules": (7,)},
    "sante": {"libelle": "Soutien psychologique et services de santé", "modules": (3,)},
    "reseaux": {"libelle": "Rétablissement des réseaux (électricité, gaz, eau, télécommunications)", "modules": (6, 9, 11)},
    "voirie": {"libelle": "Dégagement des voies et remise en état des routes", "modules": (8, 12)},
    "dommages": {"libelle": "Évaluation des dommages et bilan", "modules": (13,)},
}

ETATS: dict[str, str] = {"non_commence": "non commencée", "en_cours": "en cours", "fait": "faite"}

COMMENTAIRE_MAX = 1000
