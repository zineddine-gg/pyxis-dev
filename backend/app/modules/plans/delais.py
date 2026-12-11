"""L1 (11/12) : délais des points de situation selon la gravité du plan et sa phase.

Le décret 19-59 dit seulement que le PCO rend compte « régulièrement » au PCF (art. 32 et 39) et le PCF à l'autorité
supérieure (art. 30 et 37), sans fixer de fréquence. Les délais ci-dessous sont des CHOIX de l'application (OC-13),
réglables par l'administrateur (table parametres) :

| Rythme                    | Point PCO → PCF | Point au niveau supérieur (wali, ministre) |
|---------------------------|-----------------|--------------------------------------------|
| urgence, plan critique    | 15 min          | 2 h                                        |
| urgence, plan normal      | 30 min          | 6 h                                        |
| relèvement (prime)        | 120 min         | 24 h                                       |

Le retard est signalé au double du délai (règle inchangée). Les deux anciens réglages (point_situation_minutes,
point_superieur_minutes) restent ceux de l'urgence « normale » : une base existante garde ses valeurs.
"""

from __future__ import annotations

# Rythme d'un plan : « critique » ou « normale » en phase d'urgence, « releve » en phase de relèvement.
REGIMES = ("critique", "normale", "releve")

DEFAUTS: dict[str, dict[str, int]] = {
    "point_situation": {"critique": 15, "normale": 30, "releve": 120},
    "point_superieur": {"critique": 120, "normale": 360, "releve": 1440},
}

COLONNES: dict[str, dict[str, str]] = {
    "point_situation": {
        "critique": "point_situation_critique_minutes",
        "normale": "point_situation_minutes",
        "releve": "point_situation_releve_minutes",
    },
    "point_superieur": {
        "critique": "point_superieur_critique_minutes",
        "normale": "point_superieur_minutes",
        "releve": "point_superieur_releve_minutes",
    },
}

REGIME_LIBELLE = {"critique": "urgence critique", "normale": "urgence", "releve": "relèvement"}


def regime(plan) -> str:
    """La phase de relèvement prime ; en urgence, la gravité du plan décide."""
    if plan.phase == "rehabilitation":
        return "releve"
    return "critique" if (getattr(plan, "gravite", None) or "normale") == "critique" else "normale"


def delai(params, quoi: str, rythme: str) -> int:
    """Délai réglé par l'administrateur (minutes), sinon la valeur par défaut."""
    valeur = getattr(params, COLONNES[quoi][rythme], None)
    return int(valeur) if valeur else DEFAUTS[quoi][rythme]


def delai_point_situation(params, plan) -> int:
    return delai(params, "point_situation", regime(plan))


def delai_point_superieur(params, plan) -> int:
    return delai(params, "point_superieur", regime(plan))


__all__ = ["COLONNES", "DEFAUTS", "REGIMES", "REGIME_LIBELLE", "delai", "delai_point_situation",
           "delai_point_superieur", "regime"]
