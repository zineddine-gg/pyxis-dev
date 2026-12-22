"""Référentiel des rôles et des permissions (ordre de changement n° 04), synchronisé en base au démarrage.

L'OC-04 recentre la plateforme sur la chaîne du plan ORSEC : huit rôles. Les rôles des sprints 1 et 2
sont gardés dans `AncienRole` pour migrer les comptes existants ; ils ne peuvent plus être attribués.
"""

from enum import StrEnum


class RoleCode(StrEnum):
    CITOYEN = "citoyen"
    AGENT_MODULE = "agent_module"
    RESPONSABLE_MODULE = "responsable_module"
    DIRECTEUR_MODULE = "directeur_module"
    PRESIDENT_APC = "president_apc"
    WALI = "wali"
    MINISTRE = "ministre"
    ADMIN = "admin"
    # Sprint 3 : coordonne la rédaction du plan ORSEC de sa commune ou de sa wilaya.
    SECRETAIRE_GENERAL = "secretaire_general"
    # Sprint 6 (D9) : compte créé par l'administrateur, en attente de désignation (directeur, suppléant ou agent
    # d'un module). Aucune permission : il se connecte et lit son profil, rien d'autre.
    SANS_ROLE = "sans_role"
    # L6 (décret 19-59, art. 21) : cellule de veille de la wilaya. Elle émet les bulletins de veille (type de risque,
    # niveau, zone, durée) ; le bulletin prévient les autorités concernées. Rattachée à la wilaya.
    VEILLE = "veille"


class AncienRole(StrEnum):
    """Rôles retirés par l'OC-04 (voir app/migrations.py pour leur correspondance)."""

    AGRICULTEUR = "agriculteur"
    EXPLOITANT_SITE = "exploitant_site"
    PREVISIONNISTE = "previsionniste"
    AGENT_FORESTIER = "agent_forestier"
    GESTIONNAIRE = "gestionnaire"
    RESPONSABLE_PC = "responsable_pc"
    AGENT_PC = "agent_pc"
    CHEF_ENGIN = "chef_engin"
    POLICE = "police"
    GENDARMERIE = "gendarmerie"
    RESPONSABLE_MEDICAL = "responsable_medical"
    MEDECIN_URGENTISTE = "medecin_urgentiste"
    RESPONSABLE_EVACUATIONS = "responsable_evacuations"
    AGENT_ORGANISME = "agent_organisme"


class Perm(StrEnum):
    # Citoyen
    SIGNALEMENT_CREER = "signalement:creer"
    SIGNALEMENT_LIRE_PROPRES = "signalement:lire_propres"
    # KPI (tableau de bord)
    KPI_LIRE = "kpi:lire"
    # Modules (responsable PCO, directeur PCF, agents)
    MODULE_ALERTES_LIRE = "module:alertes_lire"
    SIGNALEMENT_VALIDER = "signalement:valider"
    INTERVENTION_LIRE = "intervention:lire"
    INTERVENTION_GERER = "intervention:gerer"
    HORS_CONTROLE_DECLARER = "intervention:hors_controle"
    PLAN_DEMANDER = "plan:demander"
    AGENT_TACHES = "agent:taches"
    # Autorités (président de l'APC, wali, ministre)
    DEMANDE_TRAITER = "demande:traiter"
    PLAN_DECLENCHER = "plan:declencher"
    PLAN_LIRE = "plan:lire"
    EFFECTIFS_LIRE = "effectifs:lire"
    # Administration (l'administrateur gère sa wilaya)
    COMPTE_GERER = "compte:gerer"
    ROLE_LIRE = "role:lire"
    REFERENTIEL_GERER = "referentiel:gerer"
    JOURNAL_LIRE = "journal:lire"
    SIGNALEMENT_MODERER = "signalement:moderer"

    # Moyens matériels : le PCO gère ceux de son module dans sa commune ; PCF et autorités les consultent.
    MOYEN_GERER = "moyen:gerer"
    MOYEN_LIRE_TOUS = "moyen:lire_tous"

    # Rédaction du plan ORSEC (sprint 3) : le secrétaire général coordonne, chaque PCF remplit la fiche de
    # son module (noms, prénoms, deux numéros des agents), l'autorité approuve ; le PCO consulte sa fiche.
    PLAN_COORDONNER = "plan_orsec:coordonner"
    FICHE_REDIGER = "fiche:rediger"
    FICHE_LIRE = "fiche:lire"
    PLAN_APPROUVER = "plan_orsec:approuver"
    # Rapport de levée (art. 48) : destinataire et auteur.
    RAPPORT_LIRE = "rapport:lire"
    # À la levée, chaque PCF d'un module mobilisé rédige le compte rendu de son module (rapport général).
    COMPTE_RENDU_REDIGER = "rapport:compte_rendu"
    # Zones à risque (D15, canevas communal 01.ب et 11-01) : tous les comptes les consultent, le secrétaire
    # général de la commune ou de la wilaya les tient à jour.
    ZONE_RISQUE_LIRE = "zone_risque:lire"
    ZONE_RISQUE_GERER = "zone_risque:gerer"
    # Information de la population (D16) : le président de l'APC (plan communal) ou le wali (plan de wilaya) dit au
    # PCF du module 4 « Communication et information » de son territoire quelles informations donner ; le PCF lui
    # répond. Le service n'ouvre l'échange qu'au PCF du module 4 (les PCF des autres modules ont la permission par
    # leur rôle, sans y avoir accès). Avant le sprint 6, c'était le secrétaire général : ses messages restent lisibles.
    INFORMATION_ECHANGER = "information:echanger"
    # Assistant IA ORSEC (D8)
    ASSISTANT_INTERROGER = "assistant:interroger"
    ASSISTANT_DOCUMENTS_GERER = "assistant:documents_gerer"
    # Sprint 6 (OC-10) : désignations en cascade et cycle semestriel du plan ORSEC (S1, S2).
    # Le secrétaire général désigne le directeur (PCF) de chacun des 13 modules de son territoire ; le directeur
    # désigne ses deux suppléants (PCO) et ses agents. L'historique (rôles par semestre, anciens plans, plans non
    # remis à temps) est lu par le SG, les autorités et l'administrateur. L'horloge de démonstration n'existe que si
    # le serveur est lancé avec DEMO_HORLOGE=true.
    DESIGNATION_DIRECTEUR = "designation:directeur"
    DESIGNATION_EQUIPE = "designation:equipe"
    HISTORIQUE_LIRE = "historique:lire"
    HORLOGE_DEMO = "horloge:demo"
    # L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47), cellule de veille de la wilaya (art. 21)
    # et sites d'hébergement provisoire du module 7 (art. 16 ; loi 24-04, art. 68 ; partie à faire passer par un OC).
    EXERCICE_PROGRAMMER = "exercice:programmer"
    EXERCICE_LIRE = "exercice:lire"
    # Correction L6 (11/12, art. 47) : avis de la Protection civile sur un exercice (PCF du module 1).
    EXERCICE_AVIS = "exercice:avis"
    VEILLE_EMETTRE = "veille:emettre"
    VEILLE_LIRE = "veille:lire"
    HEBERGEMENT_GERER = "hebergement:gerer"
    HEBERGEMENT_LIRE = "hebergement:lire"
    # Suite 4, tâche 27 (loi 25-11) : l'administrateur de la wilaya suit les demandes de
    # rectification ou d'effacement des citoyens de sa wilaya et tient le registre des violations de données.
    DONNEES_GERER = "donnees:gerer"


# code -> (libellé, groupe, description)
ROLES: dict[RoleCode, tuple[str, str, str]] = {
    RoleCode.CITOYEN: ("Citoyen", "Population", "Signale une catastrophe, suit ses signalements et reçoit les consignes de sa commune."),
    RoleCode.AGENT_MODULE: ("Agent de module", "Module d'intervention", "Indique sa disponibilité, suit ses tâches, rend compte, alerte son PCO et répond aux appels."),
    RoleCode.RESPONSABLE_MODULE: ("Responsable de module (PCO)", "Module d'intervention", "Reçoit les alertes des citoyens, confirme, envoie ses agents et prévient le PCF si la situation lui échappe."),
    RoleCode.DIRECTEUR_MODULE: ("Directeur de module (PCF)", "Module d'intervention", "Reçoit les situations hors de contrôle des PCO et demande au président de l'APC de déclencher le plan ORSEC."),
    RoleCode.PRESIDENT_APC: ("Président de l'APC", "Autorité", "Dirige les opérations de secours de la commune (décret exécutif n° 19-59) et déclenche le plan communal."),
    RoleCode.WALI: ("Wali", "Autorité", "Dirige les opérations de secours de la wilaya et déclenche le plan de wilaya."),
    RoleCode.MINISTRE: ("Ministre de l'Intérieur", "Autorité", "Dirige les opérations de secours au niveau national et déclenche le plan national."),
    RoleCode.ADMIN: ("Administrateur", "Administration", "Gère les comptes, les communes et les signalements de sa wilaya."),
    RoleCode.SECRETAIRE_GENERAL: (
        "Secrétaire général",
        "Autorité",
        "Coordonne la rédaction et la révision annuelle du plan ORSEC de sa commune ou de sa wilaya, et tient à jour les zones à risque.",
    ),
    RoleCode.SANS_ROLE: (
        "Compte sans rôle",
        "En attente de désignation",
        "Compte créé par l'administrateur : il recevra ses droits à sa désignation (directeur, suppléant ou agent d'un module).",
    ),
    RoleCode.VEILLE: (
        "Cellule de veille",
        "Autorité",
        "Émet les bulletins de veille de la wilaya (type de risque, niveau, zone, durée) ; les autorités concernées sont prévenues.",
    ),
}

PERMISSIONS: dict[Perm, str] = {
    Perm.SIGNALEMENT_CREER: "Créer un signalement de catastrophe",
    Perm.SIGNALEMENT_LIRE_PROPRES: "Consulter ses propres signalements et leur statut",
    Perm.MODULE_ALERTES_LIRE: "Consulter les alertes citoyennes transmises au module",
    Perm.SIGNALEMENT_VALIDER: "Confirmer ou rejeter un signalement et qualifier sa gravité",
    Perm.INTERVENTION_LIRE: "Consulter les interventions et les alertes du terrain",
    Perm.INTERVENTION_GERER: "Lancer une intervention, affecter des agents, demander un appui, clôturer",
    Perm.HORS_CONTROLE_DECLARER: "Déclarer une situation « hors de contrôle » et prévenir le PCF",
    Perm.PLAN_DEMANDER: "Demander au président de l'APC de déclencher le plan ORSEC",
    Perm.AGENT_TACHES: "Disponibilité, tâches, comptes rendus, alerte du PCO et réponse aux appels",
    Perm.DEMANDE_TRAITER: "Accepter ou refuser une demande de déclenchement",
    Perm.PLAN_DECLENCHER: "Déclencher, changer la phase et lever le plan de son niveau",
    Perm.PLAN_LIRE: "Consulter les plans actifs et les territoires en alerte",
    Perm.EFFECTIFS_LIRE: "Consulter les effectifs d'un plan",
    Perm.COMPTE_GERER: "Créer, modifier et désactiver les comptes de sa wilaya (jamais un administrateur)",
    Perm.ROLE_LIRE: "Consulter les rôles et leurs permissions",
    Perm.REFERENTIEL_GERER: "Gérer les communes et le voisinage de sa wilaya, les modules, les types et les paramètres",
    Perm.JOURNAL_LIRE: "Consulter le journal des décisions",
    Perm.DONNEES_GERER: "Suivre les demandes des citoyens sur leurs données et tenir le registre des violations",
    Perm.SIGNALEMENT_MODERER: "Consulter l'historique des signalements de sa wilaya et bannir un auteur abusif",
    Perm.MOYEN_GERER: "Recenser les moyens matériels de son module sur son territoire et indiquer leur état (PCO, PCF)",
    Perm.MOYEN_LIRE_TOUS: "Consulter les moyens matériels : ceux de son module (agent, PCF) ou de son territoire (autorité)",
    Perm.PLAN_COORDONNER: "Ouvrir la rédaction du plan ORSEC, relancer les PCF, revoir les fiches et soumettre le plan",
    Perm.FICHE_REDIGER: "Remplir la fiche de son module (responsable, suppléants, agents et leurs deux numéros, missions, moyens)",
    Perm.FICHE_LIRE: "Consulter la fiche de son module dans le plan ORSEC en vigueur",
    Perm.PLAN_APPROUVER: "Approuver le plan ORSEC rédigé de son territoire ou le renvoyer au secrétaire général",
    Perm.RAPPORT_LIRE: "Consulter les rapports de levée reçus ou établis",
    Perm.COMPTE_RENDU_REDIGER: "Rédiger et remettre, avant la levée du plan, le compte rendu de son module pour chaque phase (actions, ressources humaines et matérielles, bilan)",
    Perm.ZONE_RISQUE_LIRE: "Consulter les zones à risque de sa wilaya (feux de forêts, inondations, séismes, glissements, sites industriels)",
    Perm.ZONE_RISQUE_GERER: "Ajouter, modifier et retirer (avec motif) les zones à risque de sa commune ou de sa wilaya",
    Perm.INFORMATION_ECHANGER: "Échanger, entre le président de l'APC (commune) ou le wali (wilaya) et le PCF du module 4 du même territoire, sur les informations à donner à la population",
    Perm.ASSISTANT_INTERROGER: "Poser des questions à l'assistant IA ORSEC",
    Perm.ASSISTANT_DOCUMENTS_GERER: "Ajouter ou supprimer des documents dans l'assistant IA ORSEC",
    Perm.DESIGNATION_DIRECTEUR: "Désigner le directeur (PCF) de chacun des 13 modules de son territoire, pour le semestre en cours ou le prochain",
    Perm.DESIGNATION_EQUIPE: "Désigner ses deux suppléants (PCO) et ses agents ; recenser les moyens de son module",
    Perm.HISTORIQUE_LIRE: "Consulter l'historique des désignations par semestre, les anciens plans et les plans non remis à temps",
    Perm.HORLOGE_DEMO: "Avancer l'horloge au semestre suivant (mode démonstration seulement)",
    Perm.KPI_LIRE: "Accéder au tableau de bord des indicateurs clés (KPI)",
    Perm.EXERCICE_PROGRAMMER: "Programmer les exercices de l'année de son territoire, les lancer (plan déclenché en exercice) ou les annuler",
    Perm.EXERCICE_LIRE: "Consulter le programme annuel des exercices de son territoire",
    Perm.EXERCICE_AVIS: (
        "Avis de la Protection civile sur les exercices de son territoire : droit accordé au rôle de directeur de "
        "module, utilisable par le seul PCF du module 1 (contrôlé par le serveur ; les 12 autres PCF sont refusés)"
    ),
    Perm.VEILLE_EMETTRE: "Émettre et lever les bulletins de veille de sa wilaya",
    Perm.VEILLE_LIRE: "Consulter les bulletins de veille qui concernent son territoire",
    Perm.HEBERGEMENT_GERER: "Module 7 : recenser les sites d'hébergement provisoire (d'après les documents de la Protection civile), les ouvrir pendant un plan et tenir leur occupation",
    Perm.HEBERGEMENT_LIRE: "Consulter les sites d'hébergement provisoire de son territoire et leur occupation",
}

_AUTORITE = {
    Perm.DEMANDE_TRAITER, Perm.PLAN_DECLENCHER, Perm.PLAN_LIRE, Perm.EFFECTIFS_LIRE, Perm.INTERVENTION_LIRE,
    Perm.MOYEN_LIRE_TOUS, Perm.PLAN_APPROUVER, Perm.RAPPORT_LIRE,
    Perm.ASSISTANT_INTERROGER, Perm.ASSISTANT_DOCUMENTS_GERER,
}

ROLE_PERMISSIONS: dict[RoleCode, set[Perm]] = {
    RoleCode.CITOYEN: {Perm.SIGNALEMENT_CREER, Perm.SIGNALEMENT_LIRE_PROPRES, Perm.ASSISTANT_INTERROGER},
    # L'agent consulte les moyens de son module (ce qui est disponible pour intervenir).
    # Sprint 4 (D5) : l'agent consulte la fiche de son module dans le plan en vigueur, aussi hors ligne.
    RoleCode.AGENT_MODULE: {Perm.AGENT_TACHES, Perm.MOYEN_LIRE_TOUS, Perm.FICHE_LIRE, Perm.ASSISTANT_INTERROGER},
    RoleCode.RESPONSABLE_MODULE: {
        Perm.MODULE_ALERTES_LIRE,
        Perm.SIGNALEMENT_VALIDER,
        Perm.INTERVENTION_LIRE,
        Perm.INTERVENTION_GERER,
        Perm.HORS_CONTROLE_DECLARER,
        Perm.PLAN_LIRE,
        Perm.EFFECTIFS_LIRE,
        Perm.MOYEN_GERER,
        Perm.FICHE_LIRE,
        Perm.ASSISTANT_INTERROGER,
    },
    # Le PCF ne traite pas les alertes des citoyens (c'est le PCO) : il reçoit les situations hors de contrôle.
    RoleCode.DIRECTEUR_MODULE: {
        Perm.INTERVENTION_LIRE,
        Perm.PLAN_DEMANDER,
        Perm.PLAN_LIRE,
        Perm.EFFECTIFS_LIRE,
        Perm.MOYEN_LIRE_TOUS,
        Perm.MOYEN_GERER,
        Perm.FICHE_REDIGER,
        Perm.FICHE_LIRE,
        Perm.COMPTE_RENDU_REDIGER,
        Perm.INFORMATION_ECHANGER,
        Perm.ASSISTANT_INTERROGER,
        Perm.ASSISTANT_DOCUMENTS_GERER,
        # OC-10 (D11, D12) : il désigne ses deux suppléants et ses agents.
        Perm.DESIGNATION_EQUIPE,
    },
    # D16 : le président de l'APC et le wali disent au PCF du module 4 quoi annoncer (pas le ministre : plan national
    # hors périmètre).
    RoleCode.PRESIDENT_APC: _AUTORITE | {Perm.DESIGNATION_DIRECTEUR, Perm.INFORMATION_ECHANGER, Perm.HISTORIQUE_LIRE, Perm.KPI_LIRE},
    RoleCode.WALI: _AUTORITE | {Perm.DESIGNATION_DIRECTEUR, Perm.INFORMATION_ECHANGER, Perm.HISTORIQUE_LIRE, Perm.KPI_LIRE},
    RoleCode.MINISTRE: set(_AUTORITE) | {Perm.KPI_LIRE},
    RoleCode.ADMIN: {
        Perm.COMPTE_GERER,
        Perm.REFERENTIEL_GERER,
        Perm.JOURNAL_LIRE,
        Perm.SIGNALEMENT_MODERER,
        Perm.ASSISTANT_INTERROGER,
        Perm.ASSISTANT_DOCUMENTS_GERER,
        # OC-10 : liste des semestres, des plans en retard et des désignations de sa wilaya ; horloge de démonstration.
        Perm.HISTORIQUE_LIRE,
        Perm.HORLOGE_DEMO,
        Perm.KPI_LIRE,
        Perm.DONNEES_GERER,
    },
    RoleCode.SECRETAIRE_GENERAL: {
        Perm.PLAN_COORDONNER,
        Perm.FICHE_LIRE,
        Perm.RAPPORT_LIRE,
        Perm.ZONE_RISQUE_GERER,
        Perm.ASSISTANT_INTERROGER,
        Perm.ASSISTANT_DOCUMENTS_GERER,
        # Il rappelle que c'est le moment du plan et lit l'historique ; l'autorité désigne les directeurs.
        Perm.HISTORIQUE_LIRE,
        Perm.KPI_LIRE,
    },
    # En attente de désignation : aucune permission (D9).
    RoleCode.SANS_ROLE: set(),
    # L6 : la cellule de veille émet et lit les bulletins ; rien d'autre (ni plan, ni zones à modifier).
    RoleCode.VEILLE: {Perm.VEILLE_EMETTRE, Perm.VEILLE_LIRE},
}
# L6 : exercices (l'autorité programme, le secrétaire général lit), bulletins de veille (autorités, SG, PCO et PCF lisent)
# et hébergement provisoire (PCO et PCF : le service n'ouvre la gestion qu'au module 7 ; autorités et SG lisent).
for _code in (RoleCode.PRESIDENT_APC, RoleCode.WALI):
    ROLE_PERMISSIONS[_code] |= {Perm.EXERCICE_PROGRAMMER, Perm.EXERCICE_LIRE}
ROLE_PERMISSIONS[RoleCode.SECRETAIRE_GENERAL].add(Perm.EXERCICE_LIRE)
# Correction L6 (art. 47) : le module n'est pas dans le rôle, donc le droit est accordé à tous les directeurs de module ;
# le service (`ExerciceService._pcf_secours`) ne laisse lire le programme et donner l'avis qu'au PCF du module 1
# (Protection civile), et le menu ne montre l'écran qu'à lui. La matrice des droits ne filtre pas par module : la
# description le dit.
ROLE_PERMISSIONS[RoleCode.DIRECTEUR_MODULE].add(Perm.EXERCICE_AVIS)
for _code in (RoleCode.PRESIDENT_APC, RoleCode.WALI, RoleCode.MINISTRE, RoleCode.SECRETAIRE_GENERAL,
              RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE):
    ROLE_PERMISSIONS[_code].add(Perm.VEILLE_LIRE)
for _code in (RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE):
    ROLE_PERMISSIONS[_code] |= {Perm.HEBERGEMENT_GERER, Perm.HEBERGEMENT_LIRE}
for _code in (RoleCode.PRESIDENT_APC, RoleCode.WALI, RoleCode.SECRETAIRE_GENERAL):
    ROLE_PERMISSIONS[_code].add(Perm.HEBERGEMENT_LIRE)
# Tous les comptes consultent les zones à risque de leur wilaya (information de prévention), sauf le compte sans rôle.
for _code, _perms in ROLE_PERMISSIONS.items():
    if _code != RoleCode.SANS_ROLE:
        _perms.add(Perm.ZONE_RISQUE_LIRE)


AUTORITES = {RoleCode.PRESIDENT_APC, RoleCode.WALI, RoleCode.MINISTRE}
ROLES_MODULE = {RoleCode.AGENT_MODULE, RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
# OC-10 : droits de préparation d'un directeur désigné pour le prochain semestre (avant son entrée en fonction).
PERMISSIONS_PREPARATION = [Perm.DESIGNATION_EQUIPE, Perm.FICHE_REDIGER, Perm.FICHE_LIRE]

# L2 (11/12) : représentant du wali ou du président de l'APC (décret 19-59, art. 29 et 36). Comptes qui peuvent l'être
# (choix de l'application : le secrétaire général, un directeur ou un suppléant de module du même territoire ; ni
# citoyen, ni agent, ni administrateur, ni autre autorité) et droits de crise qu'il reçoit pendant la délégation, sur le
# territoire délégué seulement (les services vérifient le territoire). Jamais : désignations, approbation ou visa du
# plan ORSEC, commission.
ROLES_DELEGUES = frozenset({RoleCode.SECRETAIRE_GENERAL, RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE})
PERMISSIONS_DELEGUEES = frozenset({
    Perm.PLAN_DECLENCHER, Perm.DEMANDE_TRAITER, Perm.PLAN_LIRE, Perm.EFFECTIFS_LIRE, Perm.INTERVENTION_LIRE,
    # Suite 13, tâche 103 : il reçoit les rapports de levée adressés à l'autorité, donc il peut les ouvrir.
    Perm.RAPPORT_LIRE,
})

# Niveau du plan dont chaque autorité est responsable (décret n° 19-59).
NIVEAU_AUTORITE: dict[RoleCode, str] = {
    RoleCode.PRESIDENT_APC: "commune",
    RoleCode.WALI: "wilaya",
    RoleCode.MINISTRE: "national",
}
AUTORITE_DU_NIVEAU = {niveau: role for role, niveau in NIVEAU_AUTORITE.items()}

# Rôle qu'un visiteur peut choisir lui-même à l'inscription.
SELF_REGISTRATION_ROLES = {RoleCode.CITOYEN}

# Rattachements obligatoires : module et niveau(x) de territoire acceptés.
REQUIRES_MODULE = ROLES_MODULE
REQUIRES_TERRITOIRE: dict[RoleCode, set[str]] = {
    RoleCode.AGENT_MODULE: {"commune"},
    # OC-10 : les suppléants (PCO) d'un directeur de wilaya sont rattachés à la wilaya.
    RoleCode.RESPONSABLE_MODULE: {"commune", "wilaya"},
    RoleCode.DIRECTEUR_MODULE: {"commune", "wilaya"},
    RoleCode.PRESIDENT_APC: {"commune"},
    RoleCode.WALI: {"wilaya"},
    RoleCode.MINISTRE: {"national"},
    RoleCode.SECRETAIRE_GENERAL: {"commune", "wilaya"},
    # L'administrateur gère une wilaya : ses comptes, ses communes, ses signalements.
    RoleCode.ADMIN: {"wilaya"},
    # D9 : le compte sans rôle est rattaché à la wilaya ou à une de ses communes (pas de module avant la désignation).
    RoleCode.SANS_ROLE: {"commune", "wilaya"},
    # L6 : la cellule de veille est celle de la wilaya (art. 21).
    RoleCode.VEILLE: {"wilaya"},
}
# Le citoyen peut indiquer sa commune pour recevoir les consignes ; ce n'est pas obligatoire.
OPTIONAL_TERRITOIRE: dict[RoleCode, set[str]] = {RoleCode.CITOYEN: {"commune"}}