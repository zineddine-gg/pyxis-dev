"""Zone d'évacuation par les règles (suite 10, tâche 70) : quand le service d'IA ne répond pas, ou en complément.

Choix de l'application (aucun texte réglementaire ; décision du chef de projet du 19/12, OC-15) : un cercle centré sur
le lieu du signalement, dont le rayon dépend du type de catastrophe et du niveau ThinkHazard. Les rayons de base sont
des ordres de grandeur de prudence ; ils ne viennent d'aucun document des autorités.

Suite 11, tâche 82 (décision du chef de projet) : rayons de base doublés, C6 à 10 km, réglables par l'administrateur
(Paramètres, colonnes `zone_rayon_<type>_m`) ; les valeurs ci-dessous sont les valeurs par défaut. L'écran affiche
« rayon proposé par l'application, à confirmer ».
"""

from __future__ import annotations

from app.modules.evacuations.models import RAYON_MAX, RAYON_MIN

# Rayon de base (mètres) par type de catastrophe, au niveau « modéré » ou sans niveau connu.
RAYON_BASE_M: dict[str, int] = {
    "C1": 1000,  # séisme, glissement de terrain : bâtiments et versant autour du lieu
    "C2": 800,  # inondation : bande autour du cours d'eau
    "C3": 1000,
    "C4": 2000,  # feu de forêt : le front avance
    "C5": 1600,  # site industriel ou énergétique
    "C6": 10_000,  # radiologique ou nucléaire
    "C7": 600,
    "C8": 600,
    "C9": 1200,  # pollution
    "C10": 600,
}
RAYON_DEFAUT_M = 1000
# Le niveau ThinkHazard élargit ou réduit la zone.
FACTEUR_NIVEAU = {"VLO": 0.6, "LOW": 0.8, "MED": 1.0, "HIG": 1.5}
# Inondation : si un cours d'eau des cartes ONS est plus près que cette distance, la zone va jusqu'à lui et le dépasse
# de MARGE_COURS_EAU_M.
COURS_EAU_PROCHE_M = 1500
MARGE_COURS_EAU_M = 200


def arrondi(rayon: float) -> int:
    """Rayon arrondi à 50 m, dans les bornes de la saisie (RAYON_MIN, RAYON_MAX)."""
    return int(min(RAYON_MAX, max(RAYON_MIN, round(rayon / 50) * 50)))


def bases_parametres(params: object | None) -> dict[str, int]:
    """Rayons de base réglés par l'administrateur (Parametres.zone_rayon_<type>_m) ; valeurs par défaut sinon. La clé
    « defaut » sert à un type sans rayon propre."""
    bases = {**RAYON_BASE_M, "defaut": RAYON_DEFAUT_M}
    if params is None:
        return bases
    for code in RAYON_BASE_M:
        valeur = getattr(params, f"zone_rayon_{code.lower()}_m", None)
        if isinstance(valeur, int) and valeur > 0:
            bases[code] = valeur
    valeur = getattr(params, "zone_rayon_defaut_m", None)
    if isinstance(valeur, int) and valeur > 0:
        bases["defaut"] = valeur
    return bases


def rayon(type_code: str, niveau: str | None, bases: dict[str, int] | None = None) -> int:
    bases = bases or {**RAYON_BASE_M, "defaut": RAYON_DEFAUT_M}
    base = bases.get(type_code, bases.get("defaut", RAYON_DEFAUT_M))
    return arrondi(base * FACTEUR_NIVEAU.get(niveau or "", 1.0))


def ajuster_inondation(rayon_m: int, cours_eau_m: int | float | None) -> tuple[int, bool]:
    """C2 : la zone englobe le cours d'eau proche. Renvoie (rayon, ajusté ?)."""
    if cours_eau_m is None or cours_eau_m > COURS_EAU_PROCHE_M or cours_eau_m + MARGE_COURS_EAU_M <= rayon_m:
        return rayon_m, False
    return arrondi(cours_eau_m + MARGE_COURS_EAU_M), True
