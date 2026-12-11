"""Semestres du plan ORSEC (OC-10, ordre de changement n° 10 du 27/11/2026) : calculs sans base de données.

- Deux semestres par an : S1 du 1er janvier au 30 juin, S2 du 1er juillet au 31 décembre.
- L'échéance d'un semestre est son premier jour (01/01 ou 01/07) : ce jour-là, les désignations basculent.
- La préparation (désignations et rédaction du plan) commence un mois et demi avant : le 15 novembre pour le S1 de
  l'année suivante, le 15 mai pour le S2.
- Libellé : « ORSEC S1 2027 » (en arabe, le front écrit « ORSEC س1 2027 »).
"""

from __future__ import annotations

from datetime import date


def semestre_de(d: date) -> tuple[int, int]:
    """(année, semestre) d'une date : janvier à juin → 1, juillet à décembre → 2."""
    return d.year, 1 if d.month <= 6 else 2


def bornes(annee: int, semestre: int) -> tuple[date, date]:
    """Premier et dernier jour du semestre."""
    if semestre == 1:
        return date(annee, 1, 1), date(annee, 6, 30)
    if semestre == 2:
        return date(annee, 7, 1), date(annee, 12, 31)
    raise ValueError("Le semestre est 1 ou 2.")


def suivant(annee: int, semestre: int) -> tuple[int, int]:
    return (annee, 2) if semestre == 1 else (annee + 1, 1)


def precedent(annee: int, semestre: int) -> tuple[int, int]:
    return (annee - 1, 2) if semestre == 1 else (annee, 1)


def fenetre_debut(annee: int, semestre: int) -> date:
    """Début de la préparation, un mois et demi avant l'échéance : 15/11 de l'année d'avant pour S1, 15/05 pour S2."""
    return date(annee - 1, 11, 15) if semestre == 1 else date(annee, 5, 15)


def code(semestre: int) -> str:
    return f"S{semestre}"


def court(annee: int, semestre: int) -> str:
    """« S1 2027 »."""
    return f"S{semestre} {annee}"


def libelle(annee: int, semestre: int) -> str:
    """« ORSEC S1 2027 »."""
    return f"ORSEC {court(annee, semestre)}"


def jj_mm_aaaa(d: date) -> str:
    return d.strftime("%d/%m/%Y")
