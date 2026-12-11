"""Autorité qui dirige chaque module d'intervention : le vrai titre du directeur de module (PCF).

Source : document du cours (organisation du plan ORSEC de la wilaya), rapporté aux 13 modules de l'application.
Le module 13 réunit « Expertises et conseils » et « Évaluation et bilans » du document : l'application garde un seul
module, dirigé par les deux directeurs.

Au niveau de la commune, le président de l'APC (le maire) tient la place du wali : la commission de sécurité est
celle de la commune (module 2) et la communication revient au cabinet du président de l'APC (module 4) ; les autres
titres de direction restent les mêmes.

Rien n'est stocké en base : le titre se déduit du numéro du module et du type de territoire (commune ou wilaya).
Les traductions arabes sont dans les fichiers i18n du front.
"""

NIVEAUX = ("commune", "wilaya")

# numéro du module → titre court (une ligne, nom des comptes de démonstration) et texte complet du document ;
# « commune » remplace l'un ou l'autre au niveau communal.
AUTORITES: dict[int, dict] = {
    1: {"titre": "Directeur de la Protection civile"},
    2: {
        "titre": "Commission de sécurité de la wilaya",
        "detail": "Commission de sécurité de la wilaya, présidée par le Wali",
        "commune": {
            "titre": "Commission de sécurité de la commune",
            "detail": "Commission de sécurité de la commune, présidée par le président de l'APC",
        },
    },
    3: {"titre": "Directeur de la Santé et de la Population"},
    4: {"titre": "Cabinet de wilaya", "commune": {"titre": "Cabinet du président de l'APC"}},
    5: {
        "titre": "Directeur du Commerce",
        "detail": "Directeur du Commerce, assisté du Directeur de l'Action sociale et du Croissant-Rouge algérien",
    },
    6: {"titre": "Directeur de l'Industrie et des Mines"},
    7: {
        "titre": "Directeur du Logement",
        "detail": "Directeur du Logement et Directeur de l'Urbanisme, de l'Architecture et de la Construction, "
                  "assistés du ou des P/APC concernés",
    },
    8: {"titre": "Directeur des Travaux publics"},
    9: {"titre": "Directeur de l'Hydraulique"},
    10: {"titre": "Directeur de l'Administration locale"},
    11: {
        "titre": "Directeur de la Poste et des Technologies de l'information et de la communication",
        "detail": "Directeur de la Poste et des Technologies de l'information et de la communication, "
                  "assisté par la DTN",
    },
    12: {"titre": "Directeur des Transports"},
    13: {
        "titre": "Directeur de la Réglementation et des Affaires générales",
        "detail": "Directeur de la Réglementation et des Affaires générales (expertises et conseils) et Directeur de "
                  "la Programmation et du Suivi budgétaire (évaluation et bilans)",
    },
}


def autorite(numero: int | None, niveau: str | None) -> dict[str, str]:
    """Titre et texte complet de l'autorité du module pour un territoire « commune » ou « wilaya ».
    Vide pour un module inconnu ou un autre niveau."""
    entree = AUTORITES.get(numero or 0)
    if entree is None or niveau not in NIVEAUX:
        return {"titre": "", "detail": ""}
    variante = entree.get("commune", {}) if niveau == "commune" else {}
    titre = variante.get("titre", entree["titre"])
    # Une variante communale sans texte complet garde son titre (et non le texte de la wilaya).
    detail = variante.get("detail") or variante.get("titre") or entree.get("detail") or titre
    return {"titre": titre, "detail": detail}


def titre_autorite(numero: int | None, niveau: str | None) -> str:
    """Ex. « Directeur de la Santé et de la Population » pour le module 3."""
    return autorite(numero, niveau)["titre"]


def libelle_pcf(numero: int | None, niveau: str | None) -> str:
    """Titre et fonction dans le dispositif : « Directeur de la Santé et de la Population — PCF du module 3 »."""
    titre = titre_autorite(numero, niveau)
    return f"{titre} — PCF du module {numero}" if titre else ""
