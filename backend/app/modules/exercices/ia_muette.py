"""Lot 1 (18/12, décision du chef de projet) : pendant un exercice, l'IA qui AIDE est muette.

Choix de l'application (aucun texte) : l'exercice vérifie ce que savent faire les joueurs ; l'IA observe et ne donne ni
conseil, ni proposition, ni alerte. Pour tout objet d'exercice (plan d'exercice, signalement d'exercice et ce qui en
découle), le serveur refuse (409) :
- le conseiller IA (conseils, anomalies, « et si », point de situation) — sauf la relecture « après exercice », faite
  une fois le plan d'exercice levé ;
- la proposition de moyens par l'IA (`proposition_ia`) et les mesures proposées sur un signalement (`actions-ia`) ;
- les anomalies d'évacuation de l'IA (`evacuations/anomalies_ia.py`, équipe IA : sa logique n'est pas modifiée, elle
  n'est simplement pas appelée sur un plan d'exercice) ;
- l'analyse des photos.
L'assistant CADM IA (recherche dans les textes officiels et les données du plan) reste ouvert : c'est l'équivalent du
classeur papier.
"""

from __future__ import annotations

from app.core.exceptions import ConflictError

MESSAGE_IA_MUETTE = (
    "Exercice : l'IA d'aide observe sans aider (conseils, propositions, anomalies et analyse des photos coupés). "
    "L'assistant CADM IA reste ouvert."
)


def refuser_pendant_exercice(exercice: bool | None) -> None:
    """409 si l'objet est un objet d'exercice."""
    if exercice:
        raise ConflictError(MESSAGE_IA_MUETTE)


__all__ = ["MESSAGE_IA_MUETTE", "refuser_pendant_exercice"]
