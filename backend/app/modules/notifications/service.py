"""Création et lecture des notifications.

Les autorités (président de l'APC, wali, ministre) ne reçoivent que des événements de plan
(RG-O18) : `notifier` refuse de leur envoyer un événement de signalement ou d'intervention.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import AUTORITES
from app.core.exceptions import NotFoundError
from app.modules.auth.models import User
from app.modules.notifications.models import Notification
from app.modules.sms.models import SmsEnvoi  # noqa: F401  (suite 6 : table des SMS, créée au démarrage)


class Evenement(StrEnum):
    # Modules
    NOUVEAU_SIGNALEMENT = "NOUVEAU_SIGNALEMENT"
    # OC-11 : alerte confirmée par la Protection civile, puis renforts demandés aux modules de l'intervention
    ALERTE_CONFIRMEE = "ALERTE_CONFIRMEE"
    DEMANDE_APPUI = "DEMANDE_APPUI"
    RENFORT_IMMEDIAT = "RENFORT_IMMEDIAT"
    RENFORT_REPONSE = "RENFORT_REPONSE"
    MISSION_FAITE = "MISSION_FAITE"
    AFFECTATION = "AFFECTATION"
    HORS_CONTROLE = "HORS_CONTROLE"
    ALERTE_TERRAIN = "ALERTE_TERRAIN"
    DEMANDE_TRANSMISE = "DEMANDE_TRANSMISE"
    APPEL = "APPEL"
    LIBERATION = "LIBERATION"
    # Événements de plan (seuls autorisés pour les autorités)
    DEMANDE_DECLENCHEMENT = "DEMANDE_DECLENCHEMENT"
    RELANCE_DEMANDE = "RELANCE_DEMANDE"
    DEMANDE_TRAITEE = "DEMANDE_TRAITEE"
    PLAN_DECLENCHE = "PLAN_DECLENCHE"
    MISE_EN_ALERTE = "MISE_EN_ALERTE"
    # Retiré au sprint 3 ; gardé pour lire les anciennes notifications.
    PROPOSITION_ESCALADE = "PROPOSITION_ESCALADE"
    CHANGEMENT_PHASE = "CHANGEMENT_PHASE"
    PLAN_LEVE = "PLAN_LEVE"
    ALERTE_LEVEE = "ALERTE_LEVEE"
    PROPOSITION_LEVEE = "PROPOSITION_LEVEE"
    RAPPORT_LEVEE = "RAPPORT_LEVEE"
    # Rédaction du plan ORSEC (sprint 3)
    FICHE_DEMANDEE = "FICHE_DEMANDEE"
    FICHE_RELANCE = "FICHE_RELANCE"
    FICHE_REMISE = "FICHE_REMISE"
    FICHE_A_CORRIGER = "FICHE_A_CORRIGER"
    FICHE_VALIDEE = "FICHE_VALIDEE"
    PLAN_A_APPROUVER = "PLAN_A_APPROUVER"
    PLAN_APPROUVE = "PLAN_APPROUVE"
    PLAN_RENVOYE = "PLAN_RENVOYE"
    # Décret 19-59, art. 10 : plan communal approuvé par le P/APC, à viser par le wali.
    PLAN_A_VISER = "PLAN_A_VISER"
    REVISION_PLAN = "REVISION_PLAN"
    # Agents sans compte : le PCF demande leur création à l'administrateur de la wilaya
    DEMANDE_COMPTES = "DEMANDE_COMPTES"
    COMPTES_CREES = "COMPTES_CREES"
    COMPTES_REFUSES = "COMPTES_REFUSES"
    # Rapport général : comptes rendus des PCF pour chaque phase, tous remis avant la levée
    COMPTE_RENDU_DEMANDE = "COMPTE_RENDU_DEMANDE"
    COMPTE_RENDU_REMIS = "COMPTE_RENDU_REMIS"
    RAPPORT_GENERAL_COMPLET = "RAPPORT_GENERAL_COMPLET"
    # Information de la population (D16) : message du président de l'APC ou du wali au PCF du module 4, ou réponse du PCF
    ECHANGE_INFORMATION = "ECHANGE_INFORMATION"
    # OC-10 (sprint 6) : désignations et cycle semestriel du plan ORSEC
    DESIGNATION = "DESIGNATION"
    BASCULE_SEMESTRE = "BASCULE_SEMESTRE"
    RAPPEL_PREPARATION = "RAPPEL_PREPARATION"
    PLAN_EN_RETARD = "PLAN_EN_RETARD"
    PLAN_RETARD_REGULARISE = "PLAN_RETARD_REGULARISE"
    RECONDUCTION = "RECONDUCTION"
    BASCULE_REPORTEE = "BASCULE_REPORTEE"
    # Citoyens
    CONSIGNES = "CONSIGNES"
    SIGNALEMENT_SUIVI = "SIGNALEMENT_SUIVI"
    # OC-13 C1 (D37) : points de situation du PCO au PCF, rappel au PCO de la Protection civile, retard signalé au PCF
    POINT_SITUATION = "POINT_SITUATION"
    RAPPEL_POINT_SITUATION = "RAPPEL_POINT_SITUATION"
    RETARD_POINT_SITUATION = "RETARD_POINT_SITUATION"
    # OC-13 C6 (D42) : module supplémentaire mobilisé par l'autorité pour ce plan
    MODULE_SUPPLEMENTAIRE = "MODULE_SUPPLEMENTAIRE"
    # OC-12 C1 (D27) : commission
    COMMISSION_CONVOQUEE = "COMMISSION_CONVOQUEE"
    COMMISSION_ANNULEE = "COMMISSION_ANNULEE"
    COMMISSION_PV_CLOS = "COMMISSION_PV_CLOS"
    # OC-12 C5 (D31) : module 2
    # « Sécurité et ordre public » associé à une alerte confirmée (hors case « Intervention » du type), message du
    # fil entre le PCO de la Protection civile et celui du module 2, périmètre de sécurité posé ou modifié.
    MODULE_SECURITE_ASSOCIE = "MODULE_SECURITE_ASSOCIE"
    MESSAGE_SECURITE = "MESSAGE_SECURITE"
    PERIMETRE_SECURITE = "PERIMETRE_SECURITE"
    # OC-12 C3 (D29) : surveillance des zones dangereuses par la Protection civile : une zone change d'état (normale,
    # surveillée, interdite), une alerte confirmée tombe dans une zone surveillée ou interdite.
    ZONE_ETAT_CHANGE = "ZONE_ETAT_CHANGE"
    ALERTE_DANS_ZONE = "ALERTE_DANS_ZONE"
    # OC-13 C3 (D39) : renfort sans réponse relancé au PCO demandé, puis signalé au PCF du module demandé et à celui
    # de la Protection civile ; refus d'un renfort porté à la connaissance de ces deux PCF.
    RELANCE_RENFORT = "RELANCE_RENFORT"
    RENFORT_SANS_REPONSE = "RENFORT_SANS_REPONSE"
    RENFORT_REFUSE = "RENFORT_REFUSE"
    # OC-12 C3 (D29) : missions de surveillance d'une zone : agents envoyés par leur PCO, compte rendu ou mission faite
    # (au PCO qui l'a envoyée), mission annulée parce que la zone est revenue à l'état normal (à l'agent).
    MISSION_ZONE = "MISSION_ZONE"
    MISSION_ZONE_COMPTE_RENDU = "MISSION_ZONE_COMPTE_RENDU"
    MISSION_ZONE_ANNULEE = "MISSION_ZONE_ANNULEE"
    # OC-12 C4 (D30) : zone interdite confiée au module 2 (faire respecter l'interdiction), prise en charge par son PCO
    # (à la Protection civile qui l'a interdite), relancée puis signalée sans réponse, levée quand la zone n'est plus
    # interdite.
    INTERDICTION_A_FAIRE_RESPECTER = "INTERDICTION_A_FAIRE_RESPECTER"
    INTERDICTION_PRISE_EN_CHARGE = "INTERDICTION_PRISE_EN_CHARGE"
    RELANCE_INTERDICTION = "RELANCE_INTERDICTION"
    INTERDICTION_SANS_REPONSE = "INTERDICTION_SANS_REPONSE"
    INTERDICTION_LEVEE = "INTERDICTION_LEVEE"
    # D30 revu (test du 06/12) : levée demandée par la Protection civile ; citoyens des communes concernées prévenus
    LEVEE_INTERDICTION_DEMANDEE = "LEVEE_INTERDICTION_DEMANDEE"
    ZONE_INTERDITE_CITOYENS = "ZONE_INTERDITE_CITOYENS"
    # OC-13 C7 (D43) : compte rendu de module non remis rappelé à son PCF, récapitulatif des comptes rendus en retard à
    # l'autorité du plan ; appel resté sans réponse rappelé à l'agent et signalé au PCO de son module ; relance de
    # l'agent par son PCO (message prédéfini).
    RAPPEL_COMPTE_RENDU = "RAPPEL_COMPTE_RENDU"
    COMPTES_RENDUS_EN_RETARD = "COMPTES_RENDUS_EN_RETARD"
    RAPPEL_APPEL = "RAPPEL_APPEL"
    APPELS_SANS_REPONSE = "APPELS_SANS_REPONSE"
    RELANCE_APPEL = "RELANCE_APPEL"
    # OC-12 C2 (D28) : évacuation proposée par le PCO de la Protection civile (à l'autorité du plan), décidée par
    # l'autorité (aux modules prévenus), refusée (à la Protection civile), levée (aux modules prévenus), proposition
    # retirée par son auteur (à l'autorité).
    EVACUATION_PROPOSEE = "EVACUATION_PROPOSEE"
    EVACUATION_DECIDEE = "EVACUATION_DECIDEE"
    EVACUATION_REFUSEE = "EVACUATION_REFUSEE"
    EVACUATION_LEVEE = "EVACUATION_LEVEE"
    EVACUATION_RETIREE = "EVACUATION_RETIREE"
    # OC-13 C5 (D41) : point de situation d'un plan envoyé au niveau supérieur (au wali pour un plan communal, au
    # ministre pour un plan de wilaya) ; sans compte actif à ce niveau, l'autorité du plan est prévenue qu'il est à
    # transmettre par ses canaux.
    POINT_SUPERIEUR = "POINT_SUPERIEUR"
    POINT_SUPERIEUR_A_TRANSMETTRE = "POINT_SUPERIEUR_A_TRANSMETTRE"
    # L2 (11/12) : le wali ou le président de l'APC désigne son représentant pour la conduite de la crise (décret 19-59,
    # art. 29 et 36), ou met fin à la délégation : le représentant et le secrétaire général du territoire sont prévenus.
    DELEGATION_DONNEE = "DELEGATION_DONNEE"
    DELEGATION_REVOQUEE = "DELEGATION_REVOQUEE"
    # L2 : le wali ou le président de l'APC apprend ce que son représentant a fait en son nom (déclenchement, phase,
    # levée, évacuation, demande, point au niveau supérieur).
    ACTE_REPRESENTANT = "ACTE_REPRESENTANT"
    # L1 (11/12, décret 19-59, art. 32 et 39) : le PCO formule sa demande de renfort à son PCF, qui la valide (elle est
    # transmise au module demandé : son PCF est prévenu) ou la refuse avec un motif ; demande à valider relancée au PCF.
    RENFORT_A_VALIDER = "RENFORT_A_VALIDER"
    RENFORT_REJETE = "RENFORT_REJETE"
    RENFORT_TRANSMIS = "RENFORT_TRANSMIS"
    RELANCE_VALIDATION_RENFORT = "RELANCE_VALIDATION_RENFORT"
    # L1 : un module mobilisé est engagé sur le terrain par son PCF (ou par un renfort accepté), ou remis en attente.
    MODULE_ENGAGE = "MODULE_ENGAGE"
    MODULE_EN_ATTENTE = "MODULE_EN_ATTENTE"
    # L1 (11/12) : l'autorité change la gravité du plan (normale, critique) : les PCO et PCF des modules mobilisés
    # apprennent le nouveau rythme des points de situation.
    GRAVITE_PLAN = "GRAVITE_PLAN"
    # L3 (11/12, EQ02-452) : territoire mis en alerte par son autorité, sans plan (décret 19-59, art. 27 et 34) : PCO et
    # PCF des modules prévus pour le type ; levée de cette alerte ; mise en alerte d'une wilaya sans compte du ministre
    # (document à transmettre par le wali, art. 27 al. 2).
    ALERTE_AUTORITE = "ALERTE_AUTORITE"
    ALERTE_AUTORITE_LEVEE = "ALERTE_AUTORITE_LEVEE"
    ALERTE_A_TRANSMETTRE = "ALERTE_A_TRANSMETTRE"
    # L3 : la Protection civile signale une évacuation non faite ou pas commencée (anomalie, à l'autorité du plan) ;
    # l'autorité la marque traitée (à la Protection civile).
    EVACUATION_NON_FAITE = "EVACUATION_NON_FAITE"
    ANOMALIE_EVACUATION_TRAITEE = "ANOMALIE_EVACUATION_TRAITEE"
    # IA3 (Sami) : « évacuation non faite » ou évacuation manquante sur un risque de l'art. 3 de la loi 24-04, signalée
    # par l'IA au PCF concerné (simple signalement, aucune action automatique).
    ANOMALIE_EVACUATION_IA = "ANOMALIE_EVACUATION_IA"
    # L4 (EQ02-453, décret 19-59, art. 31 et 38) : tente du PCO installée, déplacée ou fermée par la Protection
    # civile ; un PCO rejoint ou quitte la tente ; position du poste fixe (PCF) déclarée ou changée.
    TENTE_PCO_INSTALLEE = "TENTE_PCO_INSTALLEE"
    TENTE_PCO_DEPLACEE = "TENTE_PCO_DEPLACEE"
    TENTE_PCO_FERMEE = "TENTE_PCO_FERMEE"
    PCO_REJOINT_TENTE = "PCO_REJOINT_TENTE"
    PCO_QUITTE_TENTE = "PCO_QUITTE_TENTE"
    POSTE_FIXE_POSITION = "POSTE_FIXE_POSITION"
    # L4 (tâche A) : renfort à décider par le PCF du module demandé, PCO prévenu qu'il dirige les agents envoyés,
    # demande interne du PCO à son PCF (reçue, réponse, relance), message entre PCF du plan.
    RENFORT_A_DECIDER = "RENFORT_A_DECIDER"
    RENFORT_A_DIRIGER = "RENFORT_A_DIRIGER"
    DEMANDE_INTERNE = "DEMANDE_INTERNE"
    DEMANDE_INTERNE_REPONSE = "DEMANDE_INTERNE_REPONSE"
    RELANCE_DEMANDE_INTERNE = "RELANCE_DEMANDE_INTERNE"
    MESSAGE_PCF = "MESSAGE_PCF"
    # L4 (tâche C) : moyens de l'inventaire à contrôler (décret 19-59, art. 46 al. 3), rappel au directeur du module.
    RAPPEL_CONTROLE_MOYENS = "RAPPEL_CONTROLE_MOYENS"
    # L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47) : exercice programmé, rappel avant la date,
    # exercice annulé. Cellule de veille (art. 21) : bulletin émis, bulletin levé.
    EXERCICE_PROGRAMME = "EXERCICE_PROGRAMME"
    EXERCICE_RAPPEL = "EXERCICE_RAPPEL"
    EXERCICE_ANNULE = "EXERCICE_ANNULE"
    BULLETIN_VEILLE = "BULLETIN_VEILLE"
    BULLETIN_VEILLE_LEVE = "BULLETIN_VEILLE_LEVE"
    # Correction L6 (11/12, art. 47) : avis de la Protection civile demandé, donné, puis exercice arrêté.
    EXERCICE_AVIS_DEMANDE = "EXERCICE_AVIS_DEMANDE"
    EXERCICE_AVIS_DONNE = "EXERCICE_AVIS_DONNE"
    EXERCICE_ARRETE = "EXERCICE_ARRETE"
    # Suite 3 : décision du wali (ou de son représentant) sur un plan communal rattaché à son plan de wilaya ; le
    # président de l'APC (et son représentant en cours) en est prévenu.
    DECISION_AUTORITE_ENGLOBANTE = "DECISION_AUTORITE_ENGLOBANTE"
    # Suite, tâche 8 : décision d'un PCF qui concerne d'autres modules du plan (leurs PCF sont prévenus).
    DECISION_PCF = "DECISION_PCF"
    # Suite 2, tâche 14 : plan réel déclenché pendant un exercice du même type ; l'autorité est invitée à l'arrêter.
    EXERCICE_A_ARRETER = "EXERCICE_A_ARRETER"
    # Suite 2, tâche 14 : le wali a téléchargé les traces du suivi d'un plan communal rattaché ; le P/APC est prévenu.
    TRACES_SUIVI_TELECHARGEES = "TRACES_SUIVI_TELECHARGEES"
    # Suite 4, tâche 27 (loi 25-11) : demande d'un citoyen sur ses données, à traiter dans les dix jours par
    # l'administrateur de sa wilaya (reçue, rappel avant l'échéance, échéance dépassée) ; réponse au citoyen.
    DEMANDE_DROITS = "DEMANDE_DROITS"
    RAPPEL_DEMANDE_DROITS = "RAPPEL_DEMANDE_DROITS"
    DEMANDE_DROITS_EN_RETARD = "DEMANDE_DROITS_EN_RETARD"
    DEMANDE_DROITS_TRAITEE = "DEMANDE_DROITS_TRAITEE"
    # Suite 7, tâche 49 : type d'un signalement confirmé corrigé par la Protection civile ; un module prévenu avec
    # l'ancien type apprend que l'alerte ne le concerne plus (ceux du nouveau type reçoivent ALERTE_CONFIRMEE).
    ALERTE_NE_CONCERNE_PLUS = "ALERTE_NE_CONCERNE_PLUS"
    # Lot 1 (18/12) : exercice lancé par son pilote (sans plan : le signalement de départ suit le vrai circuit) et
    # exercice terminé par le pilote. L'autorité, le SG et le PCF de la Protection civile du territoire sont prévenus.
    EXERCICE_LANCE = "EXERCICE_LANCE"
    EXERCICE_TERMINE = "EXERCICE_TERMINE"
    # Suite 9, tâche 66 : demande précise de la Protection civile à un module (à transmettre par le PCF de la PC, ou à
    # exécuter par le PCF du module), réponse (transmise, refusée, agents engagés, faite, impossible, annulée), module
    # qui se déclare « pas prêt » (PCF de la Protection civile prévenu).
    DEMANDE_ACTION_PC = "DEMANDE_ACTION_PC"
    DEMANDE_ACTION_PC_REPONSE = "DEMANDE_ACTION_PC_REPONSE"
    MODULE_PAS_PRET = "MODULE_PAS_PRET"
    # Suite 9, tâche 67a : communiqué du module 4 à valider par l'autorité ; communiqué officiel envoyé aux citoyens
    # des communes du plan (dans l'application ; avec SMS demandé, l'événement CONSIGNES est utilisé) ; décision de
    # l'autorité (validé ou refusé) pour le module 4.
    COMMUNIQUE_A_VALIDER = "COMMUNIQUE_A_VALIDER"
    COMMUNIQUE_OFFICIEL = "COMMUNIQUE_OFFICIEL"
    COMMUNIQUE_DECIDE = "COMMUNIQUE_DECIDE"
    # Suite 9, tâche 67b : rapport du module 13 sur les dégâts remis à l'autorité du plan.
    DEGATS_RAPPORT_REMIS = "DEGATS_RAPPORT_REMIS"
    # Suite 9, tâche 68 : événement prévu par le scénario d'un exercice (aggravation, axe coupé, réseau coupé), envoyé
    # à l'heure aux PCF et PCO des modules concernés du type, marqué « [EXERCICE] ». Jamais au citoyen.
    EXERCICE_INJECTION = "EXERCICE_INJECTION"
    # Audit du 22/12 (BV-03) : évacuation annoncée aux citoyens des communes concernées, puis sa fin. Jamais en exercice.
    EVACUATION_CITOYENS = "EVACUATION_CITOYENS"
    EVACUATION_CITOYENS_LEVEE = "EVACUATION_CITOYENS_LEVEE"
    # … et connue de l'autorité et de la Protection civile de ces communes, même hors du territoire du plan.
    EVACUATION_COMMUNE = "EVACUATION_COMMUNE"
    EVACUATION_COMMUNE_LEVEE = "EVACUATION_COMMUNE_LEVEE"
    # 25/12 : un signalement joint à une carte déjà connue annonce plus de personnes touchées, ou rejoint une alerte déjà
    # traitée (PCO de la Protection civile) ; auteurs de fausses alertes volontaires à traiter (administrateur de la
    # wilaya).
    SIGNALEMENT_AGGRAVE = "SIGNALEMENT_AGGRAVE"
    SIGNALEMENT_REJOINT = "SIGNALEMENT_REJOINT"
    FAUX_SIGNALEMENTS = "FAUX_SIGNALEMENTS"


EVENEMENTS_DE_PLAN = {
    Evenement.DEMANDE_DECLENCHEMENT,
    Evenement.RELANCE_DEMANDE,
    Evenement.DEMANDE_TRAITEE,
    Evenement.PLAN_DECLENCHE,
    Evenement.MISE_EN_ALERTE,
    Evenement.PROPOSITION_ESCALADE,
    Evenement.CHANGEMENT_PHASE,
    Evenement.PLAN_LEVE,
    Evenement.ALERTE_LEVEE,
    Evenement.PROPOSITION_LEVEE,
    Evenement.RAPPORT_LEVEE,
    Evenement.PLAN_A_APPROUVER,
    Evenement.PLAN_A_VISER,
    # Plan renvoyé en rédaction par l'autorité (le wali ne refuse plus le visa : il vise seulement, art. 10).
    Evenement.PLAN_RENVOYE,
    Evenement.PLAN_APPROUVE,
    Evenement.COMPTE_RENDU_REMIS,
    Evenement.RAPPORT_GENERAL_COMPLET,
    # OC-13 C7 (D43) : récapitulatif des comptes rendus en retard, adressé à l'autorité du plan.
    Evenement.COMPTES_RENDUS_EN_RETARD,
}
# Ce que reçoivent les autorités : les événements de plan et, depuis le sprint 6 (D16), la réponse du PCF du module 4
# au président de l'APC ou au wali.
EVENEMENTS_AUTORITES = EVENEMENTS_DE_PLAN | {Evenement.ECHANGE_INFORMATION}
# OC-10 : le président de l'APC et le wali sont prévenus d'un plan non remis à l'échéance (et de sa régularisation),
# d'une équipe reconduite faute de désignation et d'une bascule reportée par un plan déclenché. Pas de
# BASCULE_SEMESTRE : une autorité n'est jamais un compte de module.
EVENEMENTS_AUTORITES |= {
    Evenement.RAPPEL_PREPARATION, Evenement.PLAN_EN_RETARD, Evenement.PLAN_RETARD_REGULARISE, Evenement.RECONDUCTION, Evenement.BASCULE_REPORTEE,
}

# OC-12 C2 (D28) : l'autorité du plan reçoit les propositions d'évacuation de la Protection civile (à décider) et leur
# retrait.
EVENEMENTS_AUTORITES |= {Evenement.EVACUATION_PROPOSEE, Evenement.EVACUATION_RETIREE}

# OC-13 C5 (D41) : points de situation au niveau supérieur (wali, ministre) et point à transmettre (autorité du plan).
EVENEMENTS_AUTORITES |= {Evenement.POINT_SUPERIEUR, Evenement.POINT_SUPERIEUR_A_TRANSMETTRE}

# L2 : actes faits au nom de l'autorité par son représentant.
EVENEMENTS_AUTORITES |= {Evenement.ACTE_REPRESENTANT}

# L1 : l'autorité du plan apprend qu'un module mobilisé s'engage sur le terrain ou revient en attente.
EVENEMENTS_AUTORITES |= {Evenement.MODULE_ENGAGE, Evenement.MODULE_EN_ATTENTE}

# L1 : gravité du plan changée (l'autorité représentée l'apprend aussi par ACTE_REPRESENTANT).
EVENEMENTS_AUTORITES |= {Evenement.GRAVITE_PLAN}

# L3 : alerte d'un territoire par son autorité (le ministre reçoit MISE_EN_ALERTE et ALERTE_LEVEE, déjà autorisés ; le
# représentant et le titulaire reçoivent les actes l'un de l'autre), document à transmettre au ministre, et anomalie
# d'évacuation signalée par la Protection civile.
EVENEMENTS_AUTORITES |= {
    Evenement.ALERTE_AUTORITE, Evenement.ALERTE_AUTORITE_LEVEE, Evenement.ALERTE_A_TRANSMETTRE,
    Evenement.EVACUATION_NON_FAITE,
    # L4 : l'autorité du plan apprend où sont la tente du PCO et le poste fixe.
    Evenement.TENTE_PCO_INSTALLEE, Evenement.TENTE_PCO_DEPLACEE, Evenement.TENTE_PCO_FERMEE,
    Evenement.POSTE_FIXE_POSITION,
    # L6 : l'autorité programme ses exercices (et en reçoit le rappel) ; elle est prévenue des bulletins de veille de son
    # territoire.
    Evenement.EXERCICE_PROGRAMME, Evenement.EXERCICE_RAPPEL, Evenement.EXERCICE_ANNULE,
    Evenement.BULLETIN_VEILLE, Evenement.BULLETIN_VEILLE_LEVE,
    Evenement.EXERCICE_AVIS_DONNE,
}

# Suite 3 : le président de l'APC apprend les décisions du wali sur son plan rattaché au plan de wilaya.
EVENEMENTS_AUTORITES |= {Evenement.DECISION_AUTORITE_ENGLOBANTE}

# Suite 2, tâche 14 : l'autorité est invitée à arrêter un exercice quand le plan réel du même type est déclenché ; le
# président de l'APC apprend que le wali a téléchargé les traces du suivi de son plan rattaché.
EVENEMENTS_AUTORITES |= {Evenement.EXERCICE_A_ARRETER, Evenement.TRACES_SUIVI_TELECHARGEES}

# Suite 9, tâche 67a : l'autorité valide les communiqués du module 4 avant l'envoi aux citoyens.
EVENEMENTS_AUTORITES |= {Evenement.COMMUNIQUE_A_VALIDER, Evenement.DEGATS_RAPPORT_REMIS}

# IA3 : l'autorité du plan dirige le PCF, elle reçoit le signalement de l'IA.
EVENEMENTS_AUTORITES |= {Evenement.ANOMALIE_EVACUATION_IA}

# Lot 1 : l'autorité apprend le lancement et la fin d'un exercice de son territoire (pas son scénario).
EVENEMENTS_AUTORITES |= {Evenement.EXERCICE_LANCE, Evenement.EXERCICE_TERMINE}

# L'autorité du plan (et son représentant) suit la situation : points de la Protection civile et retards
# (plans/points_situation.py), zone fermée ou rouverte (risques/surveillance.py). Ces trois événements ne partent que de
# ces deux fichiers, qui n'adressent rien à une autorité d'un autre territoire.
EVENEMENTS_AUTORITES |= {Evenement.POINT_SITUATION, Evenement.RETARD_POINT_SITUATION, Evenement.ZONE_ETAT_CHANGE}

# Évacuation annoncée aux habitants d'une commune : son autorité l'apprend (evacuations/service.py).
EVENEMENTS_AUTORITES |= {Evenement.EVACUATION_COMMUNE, Evenement.EVACUATION_COMMUNE_LEVEE}

PREFIXE_EXERCICE = "[EXERCICE] "


def notifier(
    db: Session,
    destinataires: Iterable[User],
    evenement: Evenement,
    message: str,
    objet_type: str | None = None,
    objet_id: int | None = None,
    exercice: bool = False,
) -> list[Notification]:
    """Crée une notification par destinataire (sans doublon) ; les exercices sont préfixés.
    Suite 2, tâche 14 (décision de l'utilisateur) : un signalement ou une intervention (et ses relances) porte aussi le
    marqueur quand le seul plan actif de son territoire est un exercice (plans/perimetre.py)."""
    if not exercice and objet_type in ("signalement", "intervention", "affectation", "renfort", "demande"):
        # Lot 1 (18/12) : nature du signalement d'origine, posée à sa création (plans/perimetre.py) ; un exercice n'est
        # jamais envoyé par SMS à un citoyen (sms/service.py, préfixe).
        from app.modules.plans.perimetre import marqueur_exercice_objet

        exercice = marqueur_exercice_objet(db, objet_type, objet_id)
    texte = f"{PREFIXE_EXERCICE}{message}" if exercice else message
    vus: set[int] = set()
    created = []
    envois = []
    for user in destinataires:
        if user is None or user.id in vus or not user.actif:
            continue
        if user.role_code in AUTORITES and evenement not in EVENEMENTS_AUTORITES:
            continue
        vus.add(user.id)
        notif = Notification(
            destinataire_id=user.id, evenement=evenement, message=texte, objet_type=objet_type, objet_id=objet_id
        )
        db.add(notif)
        created.append(notif)
        envois.append((notif, user))
    db.flush()
    # Suite 6 : SMS par la passerelle SMS Gate locale, si elle est activée et l'événement retenu (sinon, rien).
    from app.modules.sms.service import preparer

    preparer(db, evenement, envois)
    return created


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    def list(self, user: User, non_lues: bool = False, limit: int = 30, offset: int = 0) -> list[Notification]:
        stmt = select(Notification).where(Notification.destinataire_id == user.id)
        if non_lues:
            stmt = stmt.where(Notification.lu_le.is_(None))
        return list(self.db.scalars(stmt.order_by(Notification.id.desc()).limit(limit).offset(offset)))

    def count_unread(self, user: User) -> int:
        return self.db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.destinataire_id == user.id, Notification.lu_le.is_(None))
        ) or 0

    def mark_read(self, user: User, notification_id: int) -> Notification:
        notif = self.db.get(Notification, notification_id)
        if notif is None or notif.destinataire_id != user.id:
            raise NotFoundError("Notification introuvable.")
        if notif.lu_le is None:
            notif.lu_le = datetime.now(UTC)
            self.db.commit()
        return notif

    def mark_all_read(self, user: User) -> int:
        result = self.db.execute(
            update(Notification)
            .where(Notification.destinataire_id == user.id, Notification.lu_le.is_(None))
            .values(lu_le=datetime.now(UTC))
        )
        self.db.commit()
        return result.rowcount or 0
