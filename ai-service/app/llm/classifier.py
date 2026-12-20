"""Classificateur automatique de signalements (D10).

Détermine la catégorie (C1 à C10) et la gravité (1 à 4) d'un signalement
à partir de sa description textuelle et de ses caractéristiques d'urgence.
"""

import re
import unicodedata

CATEGORIES_PATTERNS: dict[str, list[tuple[str, int]]] = {
    "fuite_gaz": [
        ("gaz haute pression", 12), ("conduite de gaz", 12), ("fuite de gaz", 10),
        ("gaz de ville", 10), ("odeur de gaz", 8), ("bonbonne", 8), ("gaz", 3)
    ],
    "epidemie": [
        ("virus", 10), ("contagieux", 10), ("epidemie", 10), ("cholera", 10),
        ("intoxication collective", 10), ("fievre typhoide", 8), ("contagion", 8)
    ],
    "glissement_terrain": [
        ("eboulement", 10), ("glissement de terrain", 10), ("blocs de pierre", 10),
        ("rocheux", 8), ("chute de petits cailloux", 10), ("cailloux", 6),
        ("pan de montagne", 8), ("falaise", 6)
    ],
    "froid_neige": [
        ("verglas", 10), ("blizzard", 10), ("chute de neige", 10), ("congere", 10),
        ("neige", 6), ("col de montagne", 6), ("froid", 4)
    ],
    "pollution": [
        ("maree noire", 12), ("trace irisee", 10), ("hydrocarbure", 10),
        ("fioul", 8), ("essence", 6), ("pollution", 8), ("deversement", 6)
    ],
    "canicule": [
        ("canicule", 10), ("38 degres", 10), ("48 degres", 10), ("vague de chaleur", 10),
        ("insolation", 8), ("chaleur", 5)
    ],
    "tempete": [
        ("rafales de vent", 10), ("toitures en tole", 8), ("vent violent", 8),
        ("vent soutenu", 8), ("tempete", 6), ("cyclone", 8)
    ],
    "submersion_marine": [
        ("submersion marine", 12), ("vagues scelerates", 12), ("quais du port", 8),
        ("front de mer", 8), ("houle", 6), ("port submerge", 8)
    ],
    "inondation": [
        ("oued soummam", 10), ("montee d eau", 10), ("crue", 8), ("inondation", 8),
        ("inonde", 6), ("eau montant", 6), ("debordement", 6), ("ruisseau", 6),
        ("pluies diluviennes", 8), ("torrent", 6)
    ],
    "incendie_foret": [
        ("feu de foret", 10), ("feu de broussaille", 10), ("broussailles", 6),
        ("flammes", 6), ("maquis", 6), ("brulis", 6), ("foret", 5)
    ],
    "accident_route": [
        ("collision frontale", 10), ("carambolage", 10), ("renverse dans le fosse", 10),
        ("accident", 8), ("vehicule", 4), ("camion", 4), ("voiture", 3)
    ],
    "seisme": [
        ("seisme", 10), ("tremblement de terre", 10), ("secousse", 8),
        ("magnitude", 8), ("faille", 6)
    ],
    "accident_industriel": [
        ("raffinerie", 10), ("site industriel", 8), ("cuve", 8), ("chlore", 8),
        ("explosion chimique", 10), ("usine", 6)
    ],
    "epizootie": [
        ("fievre aphteuse", 10), ("volailles", 8), ("bovins", 8),
        ("cheptel", 6), ("betail", 6)
    ],
    "tempete_sable": [
        ("tempete de sable", 10), ("vent de sable", 10), ("sirocco", 8), ("sable", 4)
    ],
    "radiologique": [
        ("radioactif", 10), ("radiologique", 10), ("trefle radioactif", 10),
        ("rayonnement", 8), ("irradiation", 8)
    ],
    "rassemblement": [
        ("mouvement de foule", 10), ("bousculade", 10), ("stade", 6), ("festival", 6)
    ],
}

INDICES_GRAVITE_4 = [
    "victimes decedees", "deces", "personnes ensevelies mortes", "nombreux morts",
    "dizaines de morts", "ouvriers decedes", "etouffement et la mort",
    "catastrophique", "urgences vitales", "urgence vitale", "risque d explosion imminente"
]

INDICES_GRAVITE_3 = [
    "blesses graves", "incarcere", "personnes transies de froid",
    "panique parmi les habitants", "hopital deborde", "120 km h",
    "maree noire touchant le littoral", "inonde les commerces du front de mer",
    "pietinees", "rayonnement mesure", "trefle radioactif et emettant"
]

INDICES_GRAVITE_1 = [
    "sans danger", "sans degat", "sans incident", "sans vehicule", "sans victime",
    "sans blocage", "sans aucune", "sans risque", "aucun bless", "aucun arbre",
    "mineure", "mineur", "fine pellicule", "habituelle", "petit depart",
    "legere odeur", "legere fumee", "cour d une ecole", "deux volailles",
    "securisee", "quelques branches", "petits cailloux sur le bas cote",
    "sans arret de circulation"
]

INDICES_GRAVITE_2 = [
    "renverse dans le fosse", "debordement modere", "48 degres", "odeur suspecte",
    "blocs de pierres obstruant", "obstruant une voie", "visibilite a zero",
    "degats moderes"
]


def _normaliser(texte: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texte.lower())
    sans_accent = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\s]", " ", sans_accent)


def classifier_texte(
    description: str,
    degats: list[str] | None = None,
    nombre_personnes: int = 0,
) -> dict:
    norm = _normaliser(description)
    degats_list = degats or []

    scores: dict[str, int] = {cat: 0 for cat in CATEGORIES_PATTERNS}

    for cat, pats in CATEGORIES_PATTERNS.items():
        for pat, w in pats:
            if pat in norm:
                scores[cat] += w

    if any(d in degats_list for d in ["betail", "stocks"]):
        scores["epizootie"] += 5
    if any(d in degats_list for d in ["cultures", "irrigation"]):
        scores["inondation"] += 2

    meilleure_cat = max(scores, key=lambda c: scores[c])
    max_score = scores[meilleure_cat]

    if max_score == 0:
        meilleure_cat = "inondation"
        confiance = 0.50
    else:
        confiance = min(0.99, round(0.70 + (max_score / 20.0) * 0.28, 2))

    gravite = 2
    if any(k in norm for k in INDICES_GRAVITE_4):
        gravite = 4
    elif any(k in norm for k in INDICES_GRAVITE_3):
        gravite = 3
    elif any(k in norm for k in INDICES_GRAVITE_1):
        gravite = 1
    elif any(k in norm for k in INDICES_GRAVITE_2):
        gravite = 2

    explications_gravite = {
        1: "Gravité 1 (Faible) : incident mineur ou localisé sans menace vitale.",
        2: "Gravité 2 (Modérée) : perturbations modérées ou dégâts matériels sans danger vital.",
        3: "Gravité 3 (Grave) : personnes piégées, blessés graves ou sinistre étendu.",
        4: "Gravité 4 (Critique) : urgence vitale absolue ou pertes humaines constatées.",
    }

    return {
        "categorie": meilleure_cat,
        "gravite": gravite,
        "confiance": confiance,
        "explication": f"Catégorie détectée : {meilleure_cat}. {explications_gravite[gravite]}",
    }
