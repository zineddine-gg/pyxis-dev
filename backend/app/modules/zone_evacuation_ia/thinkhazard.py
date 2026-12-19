"""Niveau du risque par ThinkHazard (GFDRR / Banque mondiale), suite 10, tâche 70.

Choix de l'application (décision du chef de projet du 19/12, à écrire dans l'OC-15) : pour la zone d'évacuation, le
niveau du risque vient de ThinkHazard et du raisonnement de l'IA, pas des textes réglementaires.

ThinkHazard ne donne qu'un NIVEAU pour toute la division administrative (ici Béjaïa, code 37883), jamais les contours
d'une zone. Les niveaux sont gardés dans `thinkhazard_bejaia.json` (copie locale datée), pour que l'application marche
sans internet ; `scripts/maj_thinkhazard.py` met cette copie à jour depuis l'API publique
(GET https://thinkhazard.org/en/report/{division_code}.json). Licence CC-BY : citer « ThinkHazard (GFDRR) » avec
l'année des données, à l'écran et dans les rapports. Le jeu « glissement de terrain » n'est pas téléchargeable
(restriction de licence) : seul le niveau renvoyé est utilisé.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

FICHIER = Path(__file__).with_name("thinkhazard_bejaia.json")

# Niveaux ThinkHazard, du plus faible au plus élevé.
NIVEAUX = ("VLO", "LOW", "MED", "HIG")
LIBELLES_NIVEAU = {"VLO": "très faible", "LOW": "faible", "MED": "modéré", "HIG": "élevé"}
LIBELLES_ALEA = {
    "FL": "crue",
    "UF": "inondation urbaine",
    "CF": "submersion côtière",
    "EQ": "séisme",
    "LS": "glissement de terrain",
    "TS": "tsunami",
    "VA": "volcan",
    "CY": "cyclone",
    "DG": "pénurie d'eau",
    "EH": "chaleur extrême",
    "WF": "feu de forêt",
}
# Aléas ThinkHazard qui correspondent à chaque type de catastrophe (C1 à C10, app/seed.py). Choix de l'application.
# C5 (industriel), C6 (radiologique), C7, C8, C9 (pollutions) et C10 n'ont pas d'aléa ThinkHazard : « donnée
# manquante », et le rayon des règles s'applique sans élargissement.
ALEAS_PAR_TYPE: dict[str, tuple[str, ...]] = {
    "C1": ("EQ", "LS"),
    "C2": ("FL", "UF"),
    "C3": ("EH", "DG"),
    "C4": ("WF",),
}


@lru_cache
def copie_locale() -> dict:
    """Copie locale des niveaux (fichier JSON du dépôt). Illisible : dictionnaire vide (donnée manquante)."""
    try:
        donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return donnees if isinstance(donnees, dict) else {}


def citation() -> str:
    """« ThinkHazard (GFDRR), données 2020 » : à afficher avec tout niveau (licence CC-BY)."""
    donnees = copie_locale()
    annee = donnees.get("annee_donnees")
    return f"{donnees.get('source') or 'ThinkHazard (GFDRR)'}, données {annee}" if annee else "ThinkHazard (GFDRR)"


def couvre(code_wilaya: str | None) -> bool:
    """La copie locale couvre-t-elle cette wilaya ? (Béjaïa, code 06, seulement.)"""
    donnees = copie_locale()
    return bool(donnees.get("niveaux")) and code_wilaya is not None and code_wilaya == donnees.get("wilaya_code")


def niveaux_du_type(type_code: str, code_wilaya: str | None) -> dict[str, str]:
    """Niveaux connus des aléas liés au type ({"WF": "HIG"}). Vide : pas d'aléa ThinkHazard pour ce type, ou wilaya
    non couverte par la copie locale."""
    if not couvre(code_wilaya):
        return {}
    niveaux = copie_locale().get("niveaux") or {}
    return {
        alea: niveaux[alea]
        for alea in ALEAS_PAR_TYPE.get(type_code, ())
        if isinstance(niveaux.get(alea), str) and niveaux[alea] in NIVEAUX
    }


def niveau_retenu(niveaux: dict[str, str]) -> str | None:
    """Le plus élevé des niveaux des aléas du type (prudence : choix de l'application)."""
    connus = [n for n in niveaux.values() if n in NIVEAUX]
    return max(connus, key=NIVEAUX.index) if connus else None


def lire_reponse_api(corps: object) -> dict[str, str | None]:
    """Réponse de l'API publique (liste de {"hazardtype": {"mnemonic"}, "hazardlevel": {"mnemonic"}}) → niveaux par
    aléa ; « no-data » devient None. Utilisé par scripts/maj_thinkhazard.py."""
    if not isinstance(corps, list):
        raise ValueError("Réponse ThinkHazard inattendue : une liste est attendue.")
    niveaux: dict[str, str | None] = {}
    for ligne in corps:
        if not isinstance(ligne, dict):
            continue
        alea = (ligne.get("hazardtype") or {}).get("mnemonic")
        niveau = (ligne.get("hazardlevel") or {}).get("mnemonic")
        if isinstance(alea, str) and alea in LIBELLES_ALEA:
            niveaux[alea] = niveau if niveau in NIVEAUX else None
    if not niveaux:
        raise ValueError("Réponse ThinkHazard sans aucun aléa connu.")
    return niveaux
