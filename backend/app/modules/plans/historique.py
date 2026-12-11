"""OC-13 C6 (D42) : historique des mobilisations d'un plan.

Un module libéré (au passage en relèvement) puis mobilisé de nouveau par l'autorité garde chaque période : une ligne
`ModuleMobilise` par mobilisation et une `Participation` par appel de ses agents. Rien n'est réécrit : la durée de
chaque période, la présence des agents et leurs réponses restent liées à leur appel (une réponse faite au premier appel
ne vaut pas pour le second). Les lecteurs regroupent : une entrée par module (fiche du plan, effectifs, rapport de
levée), un agent une seule fois par module.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.modules.plans.models import ModuleMobilise, Participation


def lignes_par_module(lignes: Iterable[ModuleMobilise]) -> dict[int, list[ModuleMobilise]]:
    """Mobilisations regroupées par module, de la plus ancienne à la plus récente (ordre de première mobilisation)."""
    groupes: dict[int, list[ModuleMobilise]] = {}
    for mm in sorted(lignes, key=lambda mm: mm.id):
        groupes.setdefault(mm.module_id, []).append(mm)
    return groupes


def ligne_courante(lignes: list[ModuleMobilise]) -> ModuleMobilise:
    """Mobilisation en cours du module, sinon la plus récente."""
    return next((mm for mm in reversed(lignes) if mm.libere_le is None), lignes[-1])


def modules_affiches(lignes: Iterable[ModuleMobilise]) -> list[ModuleMobilise]:
    """Une ligne par module : celle en cours, sinon la plus récente."""
    return [ligne_courante(groupe) for groupe in lignes_par_module(lignes).values()]


def dernieres_participations(participations: Iterable[Participation]) -> list[Participation]:
    """Un agent une seule fois par module : sa participation la plus récente (son dernier appel)."""
    dernieres: dict[tuple[int, int], Participation] = {}
    for p in sorted(participations, key=lambda p: p.id):
        dernieres[(p.module_id, p.agent_id)] = p
    return list(dernieres.values())


def a_confirme(p: Participation) -> bool:
    """L'agent a confirmé cet appel. L'heure de réponse (`confirme_le`) est notée aussi quand il se dit indisponible."""
    return p.confirme_le is not None and p.etat != "indisponible"
