"""Valeurs autorisées pour les signalements."""

from enum import StrEnum


class Statut(StrEnum):
    """État d'un signalement dans la chaîne ORSEC (OC-04)."""

    NON_VERIFIE = "non_verifie"
    CONFIRME = "confirme"
    REJETE = "rejete"
    EN_INTERVENTION = "en_intervention"
    MAITRISE = "maitrise"
    HORS_CONTROLE = "hors_controle"
    CLOS = "clos"


class SourcePosition(StrEnum):
    GPS = "gps"
    MANUELLE = "manuelle"


# Type d'événement choisi par le citoyen -> (libellé, catégorie C1 à C10).
EVENEMENTS: dict[str, tuple[str, str]] = {
    "seisme": ("Séisme", "C1"),
    "glissement_terrain": ("Glissement de terrain", "C1"),
    "inondation": ("Inondation", "C2"),
    "submersion_marine": ("Submersion marine", "C2"),
    "tempete": ("Tempête", "C3"),
    "froid_neige": ("Froid, neige", "C3"),
    "canicule": ("Canicule", "C3"),
    "tempete_sable": ("Tempête de sable", "C3"),
    "incendie_foret": ("Incendie de forêt", "C4"),
    "accident_industriel": ("Accident industriel", "C5"),
    "fuite_gaz": ("Fuite de gaz", "C5"),
    "radiologique": ("Incident radiologique ou nucléaire", "C6"),
    "epidemie": ("Épidémie", "C7"),
    "epizootie": ("Maladie animale ou végétale", "C8"),
    "pollution": ("Pollution", "C9"),
    # Rattachement à C10 confirmé par le chef de projet le 2 novembre 2026 (modules 1 et 2 alertés en premier).
    "accident_route": ("Accident de la route grave", "C10"),
    "rassemblement": ("Mouvement de foule", "C10"),
}

# Catégories du sprint 1, gardées pour lire les signalements déjà en base (plus proposées au citoyen).
ANCIENNES_CATEGORIES: dict[str, tuple[str, str | None]] = {
    "incendie": ("Incendie", "C4"),
    "accident": ("Accident", "C10"),  # comme l'accident de la route grave
    "degats_agricoles": ("Dégâts agricoles", "C8"),
    "autre": ("Autre", None),
}

CATEGORIES: dict[str, str] = {code: libelle for code, (libelle, _) in {**EVENEMENTS, **ANCIENNES_CATEGORIES}.items()}


def type_of(categorie: str) -> str | None:
    """Catégorie C1 à C10 d'un type d'événement (nouveau ou ancien)."""
    if categorie in EVENEMENTS:
        return EVENEMENTS[categorie][1]
    return ANCIENNES_CATEGORIES.get(categorie, ("", None))[1]


DEGATS_AGRICOLES: dict[str, str] = {
    "cultures": "Cultures",
    "betail": "Bétail",
    "batiments_agricoles": "Bâtiments agricoles",
    "materiel": "Matériel agricole",
    "irrigation": "Irrigation",
    "stocks": "Stocks et récoltes",
}

GRAVITES: dict[int, str] = {1: "Faible", 2: "Modérée", 3: "Grave", 4: "Critique"}


# Suite 7, tâche 49 : correction du type par le PCO de la Protection civile (choix de l'application : trois motifs
# prédéfinis, précision facultative et dictable). Le type ne se corrige plus sur un signalement rejeté ou clos.
MOTIFS_CORRECTION_TYPE: dict[str, tuple[str, str]] = {
    "photo": ("Photo", "الصورة"),
    "appel_verification": ("Appel de vérification", "مكالمة تحقق"),
    "constat_sur_place": ("Constat sur place", "معاينة في عين المكان"),
}
PRECISION_CORRECTION_MAX = 300
STATUTS_SANS_CORRECTION = frozenset({Statut.REJETE, Statut.CLOS})
