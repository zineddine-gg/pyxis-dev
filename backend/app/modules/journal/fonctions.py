"""Fonction de l'auteur d'une ligne du journal, recopiée au moment de l'action (OC-13 C4, D40).

La main courante du plan (plans/main_courante.py) désigne l'auteur d'une ligne par sa fonction (« PCO du module 1 —
El Kseur »), jamais par son nom. Le rôle d'un compte change avec les désignations (retrait, bascule de semestre) :
lue après coup, la fonction du compte attribuerait une décision à une fonction que son auteur n'avait pas. Pour les
actions reprises par la main courante et par la chronologie du rapport de levée, `journaliser` recopie donc dans les
détails la fonction de l'auteur au moment de l'action (clé « fonction »). Choix de l'application.
"""

from __future__ import annotations

from app.core.access.permissions import RoleCode
from app.modules.auth.models import User

# Actions de la main courante et de la chronologie du rapport de levée (plans/main_courante.py : ACTIONS et
# ACTIONS_RAPPORT). La main courante vérifie au chargement que toutes ses actions sont ici.
ACTIONS_AVEC_FONCTION: frozenset[str] = frozenset({
    # Décisions du plan
    "PLAN_DECLENCHE", "PLAN_PHASE", "PLAN_LEVE", "PLAN_GRAVITE", "PLAN_MODULE_SUPPLEMENTAIRE", "INONDATION_ACTION_FAITE",
    "INONDATION_ACTION_ANNULEE", "COMPTES_RENDUS_DEMANDES", "COMPTE_RENDU_REMIS", "POINT_SITUATION",
    "POINT_SITUATION_RAPPEL", "POINT_SITUATION_RETARD",
    # OC-13 C7 (D43) : rappels des comptes rendus et des appels sans réponse
    "COMPTE_RENDU_RAPPEL", "COMPTES_RENDUS_EN_RETARD", "APPELS_SANS_REPONSE", "APPELS_RELANCES",
    # OC-12 C2 (D28) : évacuations
    "EVACUATION_PROPOSEE", "EVACUATION_DECIDEE", "EVACUATION_REFUSEE", "EVACUATION_LEVEE", "EVACUATION_RETIREE",
    "EVACUATION_RECUE",
    # L3 (11/12) : évacuation non faite signalée par la Protection civile, anomalie traitée par l'autorité
    "EVACUATION_NON_FAITE", "EVACUATION_ANOMALIE_TRAITEE",
    # OC-13 C5 (D41) : point de situation envoyé au niveau supérieur (wali, ministre)
    "POINT_SUPERIEUR",
    # Signalements et interventions du territoire
    "SIGNALEMENT_CONFIRME", "MODULES_ALERTES", "INTERVENTION_LANCEE", "AGENTS_AFFECTES", "PERIMETRE_SECURITE",
    "INTERVENTION_CLOTUREE", "RENFORT_DEMANDE", "RENFORT_ACCEPTE", "RENFORT_REFUSE", "HORS_CONTROLE",
    "PLAN_DEMANDE_PAR_PCF", "ESCALADE_DEMANDEE_PAR_PCF",
    # L1 : renfort validé ou refusé par le PCF du module demandeur ; module engagé ou remis en attente
    "RENFORT_VALIDE", "RENFORT_REJETE", "MODULE_ENGAGE", "MODULE_EN_ATTENTE", "RENFORT_TRANSMIS_D_OFFICE",
    # L4 : postes de commandement (tente du PCO, poste fixe du PCF)
    "TENTE_PCO_INSTALLEE", "TENTE_PCO_DEPLACEE", "TENTE_PCO_FERMEE", "PCO_REJOINT_TENTE", "PCO_QUITTE_TENTE",
    "POSTE_FIXE_POSITION", "POSTES_FERMES_LEVEE",
    # L4 (tâche A) : demandes internes du PCO à son PCF, messages entre PCF
    "DEMANDE_INTERNE_CREEE", "DEMANDE_INTERNE_SERVIE", "DEMANDE_INTERNE_REFUSEE", "MESSAGE_PCF",
    "DEMANDE_INTERNE_ANNULEE",
    # Suite, tâche 8 : décisions des PCF
    "DECISION_PCF",
    # L4 (tâche C) : registre des réquisitions de l'autorité du plan
    "REQUISITION_ENREGISTREE", "REQUISITION_RESTITUEE",
    # L5 : mesure de relèvement suivie par un module
    "RELEVE_MESURE", "RELEVE_MODULE_DESIGNE",
    # Chronologie du rapport de levée seulement
    "DEMANDE_CREEE", "DEMANDE_RELANCEE", "DEMANDE_ACCEPTEE", "DEMANDE_SATISFAITE", "PARTICIPATION_CONFIRME",
    "PARTICIPATION_INDISPONIBLE",
    # Suite 2, tâche 14 : suivi en direct (main courante)
    "SUIVI_DEBUT", "SUIVI_TRACES_TELECHARGEES", "SUIVI_TRACES_SUPPRIMEES",
    # Suite 9, tâche 66 : préparation des modules, demandes précises de la Protection civile (main courante)
    "PREPARATION_DECLAREE", "DEMANDE_PC_CREEE", "DEMANDE_PC_TRANSMISE", "DEMANDE_PC_REFUSEE", "DEMANDE_PC_ENGAGEE",
    "DEMANDE_PC_FAITE", "DEMANDE_PC_IMPOSSIBLE", "DEMANDE_PC_ANNULEE",
})

# Compte réel dont la fonction n'est pas connue (sans rôle, rôle inconnu) : jamais « Plateforme », qui désigne une
# action automatique.
FONCTION_INCONNUE = "Fonction non enregistrée"


def fonction(user: User | None) -> str:
    """Fonction actuelle d'un compte, jamais son nom ; « Plateforme » pour une action automatique (aucun auteur)."""
    if user is None:
        return "Plateforme"
    lieu = f" — {user.territoire.nom}" if user.territoire is not None else ""
    numero = user.module.numero if user.module is not None else None
    if user.role_code == RoleCode.PRESIDENT_APC:
        return f"Président de l'APC{lieu}"
    if user.role_code == RoleCode.WALI:
        return f"Wali{lieu}"
    if user.role_code == RoleCode.MINISTRE:
        return "Ministre de l'Intérieur"
    if user.role_code == RoleCode.DIRECTEUR_MODULE and numero is not None:
        return f"PCF du module {numero}{lieu}"
    if user.role_code == RoleCode.RESPONSABLE_MODULE and numero is not None:
        return f"PCO du module {numero}{lieu}"
    if user.role_code == RoleCode.AGENT_MODULE and numero is not None:
        return f"Agent du module {numero}{lieu}"
    if user.role_code == RoleCode.SECRETAIRE_GENERAL:
        return f"Secrétaire général{lieu}"
    if user.role_code == RoleCode.ADMIN:
        return "Administrateur de la plateforme"
    if user.role_code == RoleCode.CITOYEN:
        return "Citoyen"
    return FONCTION_INCONNUE


def fonction_a_recopier(action: str, acteur: User | None) -> str | None:
    """Fonction à recopier dans les détails de la ligne (None : rien à recopier)."""
    if acteur is None or action not in ACTIONS_AVEC_FONCTION:
        return None
    return fonction(acteur)


__all__ = ["ACTIONS_AVEC_FONCTION", "FONCTION_INCONNUE", "fonction", "fonction_a_recopier"]
