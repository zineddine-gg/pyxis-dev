// Menu de l'espace professionnel : chaque rôle ne voit que ses écrans (OC-04, section 9.2).
// Une entrée apparaît si le rôle a l'une des permissions (et fait partie des rôles indiqués, le cas échéant).

import { can, delegationEnCours, ROLES_MODULE, type NiveauTerritoire, type Permission, type RoleCode, type User } from "../../domain/auth";

/** Variante d'une entrée pour un rôle, ou pour un rôle à un niveau (« directeur_module:wilaya »), prioritaire. */
type CleVariante = RoleCode | `${RoleCode}:${NiveauTerritoire}`;

export type ProMenuItem = {
  path: string;
  label: string;
  /** Phrase courte affichée sous le bouton de l'accueil. */
  description: string;
  icon: string;
  /** Vide : entrée ouverte à tout l'espace pro. */
  perms: Permission[];
  roles?: RoleCode[];
  /** Rôles de module (agent, PCO, PCF) : entrée réservée aux comptes de ce module, ou de ces modules (le serveur le
   *  vérifie aussi). */
  module?: number | number[];
  /** Libellé court pour la barre latérale (le libellé complet reste le titre de l'écran). */
  court?: string;
  /** Libellé et description propres à un rôle (ex. « Signalements du module » pour le directeur), ou à un rôle à un
   *  niveau de territoire (« directeur_module:commune ») : cette dernière passe en premier. */
  variants?: Partial<Record<CleVariante, { label: string; description: string; court?: string }>>;
  /** Sous-sections : l'entrée devient un menu déroulant (espace administrateur). Même permission que l'entrée. */
  children?: ProSubItem[];
};

export type ProSubItem = {
  path: string;
  label: string;
  /** Permission propre à la sous-section (sinon celle de l'entrée). */
  perms?: Permission[];
  /** Sous-section du mode démonstration : visible seulement si le serveur l'active (DEMO_HORLOGE=true). */
  demo?: boolean;
};

/** Écrans ouverts au directeur désigné pour le prochain semestre (droits de préparation), même sans rôle ; la
 *  commission du plan de ce semestre aussi (il y pointe sa présence et dépose ses remarques). */
const CHEMINS_PREPARATION = ["equipe", "fiche", "commission"];

/** L2 : écrans de conduite de la crise ouverts au représentant en cours du wali ou du président de l'APC (décret 19-59,
 *  art. 29 et 36), comme à l'autorité qu'il représente. Jamais : désignations, rédaction, commission, plan ORSEC. */
const CHEMINS_DELEGATION = ["situation", "tableau-situation", "interventions", "evacuations", "points-superieurs", "demandes", "plans"];

export const PRO_MENU: ProMenuItem[] = [
  { path: "", label: "Accueil", description: "", icon: "dashboard", perms: [] },
  // Agent de module
  { path: "taches", label: "Mes tâches", description: "Vos interventions et missions de zone : état et compte rendu", icon: "list", perms: ["agent:taches"] },
  { path: "appels", label: "Appels", description: "Confirmer votre participation à un plan", icon: "siren", perms: ["agent:taches"] },
  // Responsable (PCO) : alertes des citoyens et agents sur le terrain ; directeur (PCF) : situations remontées
  {
    path: "alertes",
    label: "Alertes du module",
    court: "Alertes",
    description: "Alertes de votre module et demandes de renfort de la Protection civile",
    icon: "inbox",
    perms: ["module:alertes_lire"],
  },
  {
    path: "interventions",
    label: "Interventions",
    description: "Interventions en cours, renforts, « hors de contrôle »",
    icon: "target",
    perms: ["intervention:lire"],
    variants: {
      directeur_module: {
        label: "Situations remontées",
        court: "Remontées",
        description: "Hors de contrôle déclarés par les PCO : demander le plan ORSEC au maire",
      },
      president_apc: { label: "Interventions", description: "Interventions des modules sur votre commune" },
      wali: { label: "Interventions", description: "Interventions des modules sur votre wilaya" },
      ministre: { label: "Interventions", description: "Interventions des modules dans le pays" },
    },
  },
  // OC-12 C5 (D31, élargie le 05/12) : coordination de l'intervention entre la Protection civile et TOUS les modules
  // engagés sur une alerte confirmée (périmètre, fil commun). Ouverte à tous les modules : le serveur ne montre à
  // chacun que les alertes où son module est engagé (les PCF et l'autorité lisent). Le chemin est gardé pour les liens
  // des notifications déjà envoyées.
  {
    path: "coordination-securite",
    label: "Coordination de l'intervention",
    description: "Périmètre de sécurité et messages entre la Protection civile et les modules engagés",
    icon: "barrier",
    perms: ["intervention:lire"],
    roles: ["responsable_module", "directeur_module", "president_apc", "wali", "ministre"],
  },
  // OC-12 C2 (D28) : évacuations. Le PCO de la Protection civile propose, l'autorité du plan décide (choix de
  // l'application : aucun texte ne dit qui décide) ; les PCO et PCF des modules prévenus voient les évacuations en
  // cours et accusent réception. Le serveur ne montre à chacun que ce qui le concerne.
  {
    path: "evacuations",
    label: "Évacuations",
    description: "Évacuations proposées, décidées et transmises aux modules ; accusés de réception",
    icon: "siren",
    perms: ["plan:lire"],
    roles: ["responsable_module", "directeur_module", "president_apc", "wali", "ministre"],
  },
  // OC-13 C5 (D41) : points de situation envoyés automatiquement au niveau supérieur (wali pour un plan communal,
  // ministre pour un plan de wilaya). Autorités seulement ; le serveur ne montre que ce que chacune reçoit ou envoie.
  {
    path: "points-superieurs",
    label: "Points de situation au niveau supérieur",
    court: "Points au niveau supérieur",
    description: "Points reçus des plans communaux et envoyés au ministre",
    icon: "journal",
    perms: ["plan:lire"],
    roles: ["president_apc", "wali", "ministre"],
    variants: {
      president_apc: { label: "Points de situation au niveau supérieur", court: "Points au niveau supérieur", description: "Points de situation envoyés au wali en votre nom" },
      ministre: { label: "Points de situation au niveau supérieur", court: "Points au niveau supérieur", description: "Points de situation reçus des plans de wilaya" },
    },
  },
  // OC-10 (D11, D12) : le directeur compose son équipe (deux suppléants, agents) et recense ses moyens. Ouvert aussi
  // au directeur désigné pour le prochain semestre (droits de préparation). Toujours au premier niveau du menu.
  {
    path: "equipe",
    label: "Mon équipe",
    description: "Mes deux suppléants (PCO), mes agents et mes moyens",
    icon: "users",
    perms: ["designation:equipe"],
    roles: ["directeur_module"],
  },
  {
    path: "agents",
    label: "Agents du module",
    court: "Agents",
    description: "Disponibilité et tâches de vos agents",
    icon: "users",
    perms: ["intervention:lire"],
    roles: ["responsable_module", "directeur_module"],
    variants: { directeur_module: { label: "Effectifs", description: "Les agents de votre module et leur disponibilité" } },
  },
  {
    path: "moyens",
    label: "Moyens",
    description: "Véhicules, engins et matériels du module, et leur état",
    icon: "truck",
    perms: ["moyen:gerer", "moyen:lire_tous"],
    variants: {
      directeur_module: { label: "Moyens", description: "Recenser les moyens matériels de votre module et leur état" },
      agent_module: { label: "Moyens du module", description: "Véhicules, engins et matériels de votre module" },
      president_apc: { label: "Moyens", description: "Moyens matériels des modules de votre commune" },
      wali: { label: "Moyens", description: "Moyens matériels des modules de votre wilaya" },
      ministre: { label: "Moyens", description: "Moyens matériels des modules dans le pays" },
    },
  },
  // Autorités (et lecture pour les rôles de module)
  {
    path: "situation",
    label: "Situation",
    description: "Carte : plans actifs, territoires en alerte, interventions",
    icon: "map",
    perms: ["plan:lire"],
  },
  {
    path: "tableau-situation",
    label: "Tableau de situation",
    court: "Tableau",
    description: "Modules mobilisés : interventions, agents, renforts et bilans",
    icon: "list",
    perms: ["plan:lire"],
    roles: ["president_apc", "wali", "ministre", "directeur_module"],
    variants: {
      directeur_module: {
        label: "Tableau de situation du PCF",
        description: "Modules mobilisés : interventions, agents, renforts, missions et bilans",
      },
    },
  },
  {
    path: "zones-risque",
    label: "Zones à risque",
    description: "Feux de forêts, inondations, séismes, sites industriels : carte et sources",
    icon: "map",
    perms: ["zone_risque:lire"],
    variants: {
      secretaire_general: { label: "Zones à risque", description: "Tenir à jour les zones à risque de votre territoire" },
    },
  },
  // OC-12 C3 (D29) : état de surveillance des zones (normale, surveillée, interdite), posé par le PCO de la
  // Protection civile ; lu par les modules et les autorités du territoire de la zone.
  {
    path: "zones-surveillees",
    label: "Zones surveillées",
    description: "État des zones à risque posé par la Protection civile ; historique",
    icon: "barrier",
    perms: ["zone_risque:lire"],
    roles: ["agent_module", "responsable_module", "directeur_module", "president_apc", "wali", "ministre"],
  },
  // OC-12 C4 (D30) : zones interdites que le module 2 « Sécurité et ordre public » est chargé de faire respecter
  // (prise en charge, mesures, agents) ; la Protection civile les suit. Le serveur vérifie module et territoire.
  {
    path: "zones-interdites",
    label: "Zones interdites",
    description: "Zones interdites d'accès à faire respecter : prise en charge, mesures, agents",
    icon: "barrier",
    perms: ["zone_risque:lire"],
    roles: ["responsable_module", "directeur_module"],
    module: [1, 2],
  },
  {
    path: "inondation",
    label: "Plan inondation",
    description: "Plan de la Protection civile : démarches des modules, sites d'hébergement, bilan feux de forêts",
    icon: "shield",
    perms: ["zone_risque:lire"],
  },
  {
    path: "demandes",
    label: "Demandes",
    description: "Demandes de déclenchement (hors de contrôle, niveau inférieur)",
    icon: "megaphone",
    perms: ["demande:traiter"],
  },
  {
    path: "plans",
    label: "Plan ORSEC",
    description: "Déclencher, changer la phase, lever ; effectifs par module",
    icon: "shield",
    perms: ["plan:declencher"],
  },
  // Information de la population (D16) : le président de l'APC (commune) ou le wali (wilaya) échange avec le PCF du
  // module 4 « Communication et information » de son territoire (avant le sprint 6 : le secrétaire général). Au
  // premier niveau du menu : c'est un travail de crise.
  {
    path: "communication",
    label: "Communication avec le module 4",
    court: "Module 4 — Information",
    description: "Dire au PCF du module 4 quelles informations donner à la population",
    icon: "megaphone",
    perms: ["information:echanger"],
    roles: ["president_apc", "wali", "directeur_module"],
    module: 4,
    variants: {
      "directeur_module:commune": {
        label: "Consignes du président de l'APC",
        court: "Consignes du P/APC",
        description: "Ce que le président de l'APC demande de communiquer à la population ; lui répondre",
      },
      "directeur_module:wilaya": {
        label: "Consignes du wali",
        court: "Consignes du wali",
        description: "Ce que le wali demande de communiquer à la population ; lui répondre",
      },
      directeur_module: {
        label: "Consignes de l'autorité",
        description: "Ce que le président de l'APC ou le wali demande de communiquer à la population ; lui répondre",
      },
    },
  },
  // OC-10 (D10) : le président de l'APC ou le wali désigne le directeur de chacun des 13 modules, par semestre.
  {
    path: "designations",
    label: "Désignations",
    description: "Désigner le directeur de chacun des 13 modules",
    icon: "users",
    perms: ["designation:directeur"],
  },
  // Sprint 3 : rédaction du plan ORSEC (secrétaire général, PCF, autorité), rapports de levée.
  {
    path: "redaction",
    label: "Rédaction du plan",
    description: "Fiches des 13 modules, relances, contrôles, soumission",
    icon: "list",
    perms: ["plan_orsec:coordonner", "plan_orsec:approuver"],
    variants: {
      president_apc: { label: "Plans rédigés", description: "Approuver le plan ORSEC communal par arrêté" },
      wali: { label: "Plans rédigés", description: "Approuver le plan de wilaya ; suivre les plans communaux" },
      ministre: { label: "Plans rédigés", description: "Plans ORSEC rédigés" },
    },
  },
  // OC-12 C1 (D27) : commission du plan. Le secrétaire général la convoque, rédige et clôt le procès-verbal,
  // exigé avant la soumission ; chaque directeur accuse réception, pointe sa présence et dépose ses remarques. Le président de
  // l'APC et le wali la lisent depuis la rédaction du plan (même page, même permission).
  {
    path: "commission",
    label: "Commission du plan",
    court: "Commission",
    description: "Convocation, présences, remarques des modules, procès-verbal",
    icon: "users",
    perms: ["plan_orsec:coordonner", "fiche:rediger", "plan_orsec:approuver"],
    roles: ["secretaire_general", "directeur_module"],
    variants: {
      directeur_module: {
        label: "Commission du plan",
        court: "Commission",
        description: "Convocation, présence et remarques de votre module ; procès-verbal",
      },
    },
  },
  {
    path: "consultation",
    label: "Consulter le plan",
    court: "Plan consultable",
    description: "Lire le canevas ORSEC officiel en arabe : cartes 01 à 11",
    icon: "journal",
    perms: ["fiche:lire", "plan_orsec:approuver", "plan_orsec:coordonner"],
  },
  {
    path: "scenarios-exercice",
    label: "Scénarios d'exercice IA",
    court: "Exercices IA",
    description: "Scénarios d'exercice ORSEC et simulations d'entraînement IA (art. 47, aucune alerte réelle)",
    icon: "shield",
    perms: ["plan:lire", "assistant:documents_gerer"],
    roles: ["responsable_module", "directeur_module", "president_apc", "wali", "secretaire_general", "admin"],
  },
  {
    path: "fiche",
    label: "Fiche du module",
    description: "Responsable, suppléants, agents et leurs deux numéros",
    icon: "list",
    perms: ["fiche:rediger", "fiche:lire"],
    // L'agent la consulte aussi, même hors ligne (sprint 4, D5).
    roles: ["directeur_module", "responsable_module", "agent_module"],
  },
  {
    path: "comptes-rendus",
    label: "Comptes rendus des modules",
    court: "Comptes rendus",
    description: "À la fin de chaque phase d'un plan : le compte rendu de votre module (rapport général)",
    icon: "journal",
    perms: ["rapport:compte_rendu"],
  },
  {
    path: "rapports",
    label: "Rapports de levée",
    court: "Rapports",
    description: "Rapports détaillés reçus ou établis à la levée d'un plan",
    icon: "journal",
    perms: ["rapport:lire"],
  },
  // OC-10 (D15) : historique des semestres (plans, désignations avec le rôle de l'époque, bilans), pour le secrétaire
  // général et les autorités ; l'administrateur a sa propre entrée (« Semestres ORSEC »), plus bas.
  {
    path: "semestres",
    label: "Historique des semestres",
    court: "Semestres",
    description: "Plans, désignations et bilans de chaque semestre",
    icon: "journal",
    perms: ["historique:lire"],
    roles: ["secretaire_general", "president_apc", "wali"],
  },
  // L6 (décret 19-59, art. 21) : bulletins de la cellule de veille de la wilaya. La cellule les émet ; autorités,
  // SG et Protection civile (module 1, choix de l'application) les lisent. Le serveur vérifie rôle et territoire.
  {
    path: "veille",
    label: "Bulletins de veille",
    court: "Veille",
    description: "Bulletins de la cellule de veille de la wilaya",
    icon: "bell",
    perms: ["veille:lire", "veille:emettre"],
    module: 1,
  },
  // L6 (art. 47) : programme annuel des exercices (l'autorité programme, arrête et lance, le SG lit). Correction du
  // 11/12 : le PCF de la Protection civile (module 1) donne son avis (« en concertation avec la protection civile »).
  {
    path: "exercices",
    label: "Exercices",
    description: "Programme annuel des exercices : programmer, lancer, annuler",
    icon: "target",
    perms: ["exercice:lire", "exercice:avis"],
    module: 1,
    variants: {
      directeur_module: { label: "Exercices", description: "Avis de la Protection civile sur les exercices programmés" },
    },
  },
  // Suite 9, tâche 65 : le PCF et le PCO d'un module lisent la note de leur module dans chaque exercice terminé (le
  // serveur filtre ; la note est calculée par des règles).
  {
    path: "notes-exercice",
    label: "Notes d'exercice",
    description: "La note de votre module dans chaque exercice terminé, et ce qui manquait",
    icon: "target",
    perms: [],
    roles: ["directeur_module", "responsable_module"],
  },
  // L6, partie soumise à un ordre de changement : sites d'hébergement provisoire du module 7 (art. 16).
  {
    path: "hebergement",
    label: "Hébergement provisoire",
    court: "Hébergement",
    description: "Sites d'hébergement du module 7 et leur occupation",
    icon: "home",
    perms: ["hebergement:lire"],
    module: 7,
  },
  // Tableau de bord des indicateurs clés (KPI)
  {
    path: "kpi",
    label: "Tableau de bord KPI",
    court: "KPI",
    description: "Signalements, gravité, temps de réponse et modules mobilisés",
    icon: "dashboard",
    perms: ["kpi:lire"],
  },
  // Suite 10, tâche 71 (revue IHM) : plans réels et plans d'exercice, en cours puis terminés, dans la partie « Plan ORSEC ».
  // Lecture seule : on entre dans un plan en cours par son espace ; le serveur ne renvoie que les plans lisibles.
  {
    path: "plans-reels",
    label: "Plans réels",
    description: "Plans déclenchés en cours et terminés, avec leur rapport de levée",
    icon: "shield",
    perms: ["plan:lire"],
  },
  {
    path: "plans-exercice",
    label: "Plans d'exercice",
    description: "Exercices joués comme en vrai : en cours et terminés",
    icon: "target",
    perms: ["plan:lire"],
  },
  // Administrateur : il gère sa wilaya. Chaque section : d'abord la liste, puis la page d'ajout.
  {
    path: "comptes",
    label: "Comptes",
    description: "Comptes de votre wilaya, rôles et rattachements",
    icon: "users",
    perms: ["compte:gerer"],
    children: [
      { path: "comptes", label: "Liste des comptes" },
      { path: "comptes/nouveau", label: "Créer un compte" },
      // Agents sans compte : les PCF en demandent la création.
      { path: "comptes/demandes", label: "Demandes des PCF" },
    ],
  },
  {
    path: "territoires",
    label: "Territoires",
    description: "Communes de votre wilaya et voisinage",
    icon: "map",
    perms: ["referentiel:gerer"],
    children: [
      { path: "territoires", label: "Liste des territoires" },
      { path: "territoires/ajouter", label: "Ajouter une commune" },
      { path: "territoires/voisinage", label: "Voisinage" },
    ],
  },
  { path: "historique", label: "Historique", description: "Signalements de votre wilaya ; bannir un auteur abusif", icon: "journal", perms: ["signalement:moderer"] },
  {
    path: "modules",
    label: "Modules",
    description: "13 modules, leurs organismes et les consignes aux citoyens",
    icon: "building",
    perms: ["referentiel:gerer"],
    children: [
      { path: "modules", label: "Modules et organismes" },
      { path: "modules/organisme", label: "Ajouter un organisme" },
      { path: "modules/types", label: "Consignes aux citoyens" },
    ],
  },
  // OC-10 (D13, D14, D15) : administrateur — plans en retard, historique des désignations et, seulement sur un serveur
  // de démonstration, l'horloge qui avance au prochain semestre.
  {
    path: "semestres",
    label: "Semestres ORSEC",
    description: "Plans en retard, historique des désignations, horloge de démonstration",
    icon: "settings",
    perms: ["historique:lire"],
    roles: ["admin"],
    children: [
      { path: "semestres/retards", label: "Plans en retard" },
      { path: "semestres", label: "Historique des désignations" },
      { path: "semestres/horloge", label: "Horloge (démo)", perms: ["horloge:demo"], demo: true },
    ],
  },
  { path: "profil", label: "Mes numéros", description: "Vos deux numéros joignables en cas d'urgence", icon: "phone", perms: [] },
  // Suite 4, tâche 27 : chacun voit et télécharge ses données (loi 18-07, art. 34 et 35).
  { path: "mes-donnees", label: "Mes données", description: "Tout ce que CADM garde sur vous ; rectification ou effacement", icon: "users", perms: [] },
  {
    path: "donnees-personnelles",
    label: "Données personnelles",
    description: "Demandes des citoyens (10 jours) et registre des violations",
    icon: "journal",
    perms: ["donnees:gerer"],
  },
  { path: "parametres", label: "Paramètres", description: "Délai de relance des demandes sans réponse", icon: "settings", perms: ["referentiel:gerer"] },
];

/** Toutes les pages routées de l'espace pro : entrées simples et sous-sections, avec la permission exigée. Une même
 *  page peut figurer dans deux menus (« semestres » : autorités et administrateur) : elle n'est routée qu'une fois. */
export const PRO_ROUTES: { path: string; perms: Permission[] }[] = PRO_MENU.filter((item) => item.path && item.perms.length > 0)
  .flatMap((item) =>
    item.children
      ? item.children.map((child) => ({ path: child.path, perms: child.perms ?? item.perms }))
      : [{ path: item.path, perms: item.perms }],
  )
  .filter((route, index, all) => all.findIndex((r) => r.path === route.path) === index);

/** Écran de préparation (Mon équipe, Fiche du module) d'un directeur désigné pour le prochain semestre : ouvert par
 *  ses droits de préparation, quel que soit son rôle d'aujourd'hui. */
function parPreparation(item: ProMenuItem, user: User): boolean {
  const preparation = user.permissions_preparation ?? [];
  return CHEMINS_PREPARATION.includes(item.path) && item.perms.some((p) => preparation.includes(p));
}

/** Écran de conduite de la crise ouvert par une délégation en cours (L2), avec la variante de l'autorité représentée. */
function parDelegation(item: ProMenuItem, user: User): boolean {
  if (!delegationEnCours(user) || !user.delegation || !CHEMINS_DELEGATION.includes(item.path)) return false;
  const droits = user.permissions_delegation ?? [];
  return item.perms.some((p) => droits.includes(p)) && (!item.roles || item.roles.includes(user.delegation.role_autorite));
}

export function menuFor(user: User): ProMenuItem[] {
  const roleDeModule = ROLES_MODULE.includes(user.role_code);
  return PRO_MENU.filter(
    (item) =>
      parPreparation(item, user) ||
      parDelegation(item, user) ||
      ((item.perms.length === 0 || can(user, ...item.perms)) &&
        (!item.roles || item.roles.includes(user.role_code)) &&
        (item.module === undefined ||
          !roleDeModule ||
          (user.module_numero !== null && ([] as number[]).concat(item.module).includes(user.module_numero)))),
  );
}

/** Sous-sections visibles : leur permission, et le mode démonstration du serveur pour l'horloge. */
export function sousSectionsDe(item: ProMenuItem, user: User, modeDemo: boolean): ProSubItem[] | undefined {
  return item.children?.filter((child) => (!child.perms || can(user, ...child.perms)) && (!child.demo || modeDemo));
}

function varianteDe(item: ProMenuItem, user: User) {
  const niveau = user.territoire_niveau ? item.variants?.[`${user.role_code}:${user.territoire_niveau}`] : undefined;
  return niveau ?? item.variants?.[user.role_code];
}

export function labelOf(item: ProMenuItem, user: User): { label: string; description: string } {
  const v = varianteDe(item, user);
  return v ? { label: v.label, description: v.description } : { label: item.label, description: item.description };
}

/** Libellé de la barre latérale : le plus court disponible. */
export function navLabelOf(item: ProMenuItem, user: User): string {
  const v = varianteDe(item, user);
  return v ? (v.court ?? v.label) : (item.court ?? item.label);
}

/* ---------- Menu hors plan : boutons simples et boutons à onglets (allègement du 17/12) ---------- */
// Demande de l'utilisateur (17/12) : les écrans de crise (situation, tableau, interventions de l'autorité, coordination,
// évacuations, points au niveau supérieur, communication avec le module 4, moyens de l'autorité, plan inondation) ne
// sont plus dans le menu de l'autorité : ils s'ouvrent dans l'espace d'un plan actif (/pro/plan-actif/…, voir
// espacePlan.ts). Hors plan, chaque rôle n'a que son travail courant. Un bouton « à onglets » ouvre la première page
// permise d'un groupe ; les autres pages du groupe sont des onglets au-dessus de la page (ongletsGroupe.tsx). Les
// adresses des pages ne changent pas : les liens des notifications et de l'assistant marchent toujours.

export type CleGroupe = "plan-orsec" | "zones" | "exercices" | "rapports" | "equipe" | "preparation";

/** Bouton à onglets : `libelle` est une clé de traduction ; `onglets`, les chemins des pages dans l'ordre ; `module` :
 *  groupe réservé aux comptes de ce module. */
export type ProGroupe = {
  cle: CleGroupe;
  libelle: string;
  icon: string;
  onglets: string[];
  module?: number;
  /** Suite 10, tâche 71 : pages ouvertes depuis un onglet (deuxième rangée d'onglets) ; l'onglet ouvre la première page
   *  permise de sa liste (la sienne d'abord). */
  sous?: Record<string, string[]>;
  /** Libellé (clé de traduction) d'un onglet, à la place du libellé de sa page. */
  libellesOnglets?: Record<string, string>;
  /** Page réservée aux comptes de module de ce module (les autres rôles la gardent si leurs droits l'ouvrent). */
  moduleDe?: Record<string, number>;
};

const ICONE_GROUPE: Record<CleGroupe, string> = {
  "plan-orsec": "shield",
  zones: "map",
  exercices: "target",
  rapports: "journal",
  equipe: "users",
  preparation: "users",
};

function groupe(cle: CleGroupe, onglets: string[], module?: number): ProGroupe {
  return { cle, libelle: `ep.g.${cle}`, icon: ICONE_GROUPE[cle], onglets, module };
}

/** Suite 10, tâche 71 (revue IHM, demande de Zineddine du 19/12) : une seule partie « Plan ORSEC » à 3 onglets : le plan
 *  (lecture, puis sa préparation selon le rôle), les plans réels (avec les rapports de levée et les indicateurs) et les
 *  plans d'exercice (avec le programme annuel, les scénarios et les notes). Chaque rôle n'y voit que les pages permises ;
 *  un onglet sans sa propre page ouvre la première page permise de sa deuxième rangée. */
const PLAN_ORSEC: ProGroupe = {
  ...groupe("plan-orsec", ["consultation", "plans-reels", "plans-exercice"]),
  sous: {
    consultation: ["redaction", "fiche", "commission", "designations", "comptes-rendus", "semestres"],
    "plans-reels": ["rapports", "kpi"],
    "plans-exercice": ["exercices", "scenarios-exercice", "notes-exercice"],
  },
  libellesOnglets: { consultation: "ep.t.plan", "plans-reels": "ep.t.reels", "plans-exercice": "ep.t.exercices" },
  // Avis sur les exercices et scénarios : parmi les PCF et les PCO, Protection civile (module 1) seulement, comme avant.
  moduleDe: { exercices: 1, "scenarios-exercice": 1 },
};

const ZONES = ["zones-risque", "zones-surveillees", "zones-interdites"];

/** Autorités (président de l'APC, wali, ministre). « demandes » n'apparaît que s'il y a des demandes en attente : un
 *  plan se déclenche seulement depuis une demande reçue (plus de bouton « Plan ORSEC » libre) ; un exercice se lance
 *  depuis Exercices. La veille (bulletins, mise en alerte du territoire) reste hors plan. */
const MENU_AUTORITE: (string | ProGroupe)[] = ["demandes", PLAN_ORSEC, groupe("zones", ZONES), "veille"];

/** Menu hors plan de chaque rôle, dans l'ordre (après l'accueil). Une page que le compte ne peut pas ouvrir est
 *  sautée ; un groupe réduit à une page devient un bouton simple. */
const MENU_HORS_PLAN: Partial<Record<RoleCode, (string | ProGroupe)[]>> = {
  // Agent : ses tâches et ses appels ; la fiche du module et les moyens n'ont rien à faire dans son menu.
  agent_module: ["taches", "appels"],
  // PCO : le travail d'avant le plan (alerte confirmée, renforts, coordination) reste hors plan.
  responsable_module: [
    "alertes",
    "interventions",
    "coordination-securite",
    groupe("equipe", ["equipe", "agents", "moyens", "hebergement"]),
    groupe("zones", ZONES),
    PLAN_ORSEC,
  ],
  // PCF : situations remontées et renforts (avant le plan), coordination, son équipe (équipe, effectifs, moyens) et le
  // plan ORSEC. La veille, le plan inondation, la situation et le tableau ne sont plus dans son menu.
  directeur_module: [
    "interventions",
    "coordination-securite",
    // PCF du module 4 : consignes de l'autorité, même hors plan (la cellule de veille parle au wali et au P/APC, qui
    // parlent au module 4). Les autres PCF ne l'ont pas (menuFor : module 4 seulement).
    "communication",
    groupe("equipe", ["equipe", "agents", "moyens", "hebergement"]),
    // Avis de la Protection civile sur les exercices (art. 47) : PCF du module 1 seulement (PLAN_ORSEC.moduleDe).
    PLAN_ORSEC,
    groupe("zones", ZONES),
  ],
  president_apc: MENU_AUTORITE,
  wali: MENU_AUTORITE,
  ministre: MENU_AUTORITE,
  secretaire_general: [PLAN_ORSEC, groupe("zones", ZONES), "veille"],
  veille: ["veille"],
};

/** Un onglet d'un bouton à onglets : ses pages permises, la première est celle qu'il ouvre. */
export type OngletGroupe = { chemin: string; libelle?: string; pages: ProMenuItem[] };
/** `items` : toutes les pages du groupe (onglets et deuxième rangée), dans l'ordre. */
export type ProEntree =
  | { type: "item"; item: ProMenuItem }
  | { type: "groupe"; groupe: ProGroupe; items: ProMenuItem[]; onglets: OngletGroupe[] };
export type EntreeGroupe = Extract<ProEntree, { type: "groupe" }>;

/** `demandesEnAttente` : au moins une demande de déclenchement attend ce compte (sinon pas de bouton « Demandes »). */
export type OptionsNavigation = { demandesEnAttente?: boolean };

/** Accueil, puis le menu hors plan du rôle ; le profil (« Mes numéros ») s'ouvre par les initiales, en haut. */
export function navigationFor(user: User, options: OptionsNavigation = {}): ProEntree[] {
  const items = menuFor(user).filter((i) => i.path !== "profil");
  // Espace administrateur : ses sections et sous-sections, comme avant.
  if (items.some((i) => i.children)) return items.map((item) => ({ type: "item", item }));
  const parChemin = new Map(items.map((i) => [i.path, i]));
  const places = new Set<string>();
  const entrees: ProEntree[] = [];
  const ajouter = (entree: string | ProGroupe) => {
    if (typeof entree === "string") {
      const item = parChemin.get(entree);
      if (!item || places.has(entree) || (entree === "demandes" && !options.demandesEnAttente)) return;
      places.add(entree);
      entrees.push({ type: "item", item });
      return;
    }
    if (entree.module !== undefined && user.module_numero !== entree.module) return;
    const roleDeModule = ROLES_MODULE.includes(user.role_code);
    const prendre = (chemin: string): ProMenuItem[] => {
      const item = parChemin.get(chemin);
      const reserve = entree.moduleDe?.[chemin];
      if (!item || places.has(chemin) || (reserve !== undefined && roleDeModule && user.module_numero !== reserve)) return [];
      places.add(chemin);
      return [item];
    };
    const onglets: OngletGroupe[] = entree.onglets.flatMap((chemin) => {
      const pages = [chemin, ...(entree.sous?.[chemin] ?? [])].flatMap(prendre);
      return pages.length > 0 ? [{ chemin, libelle: entree.libellesOnglets?.[chemin], pages }] : [];
    });
    const membres = onglets.flatMap((o) => o.pages);
    if (membres.length === 1) entrees.push({ type: "item", item: membres[0] });
    else if (membres.length > 1) {
      entrees.push({ type: "groupe", groupe: { ...entree, onglets: membres.map((m) => m.path) }, items: membres, onglets });
    }
  };
  ajouter("");
  (MENU_HORS_PLAN[user.role_code] ?? []).forEach(ajouter);
  // L2 : le représentant en cours d'une autorité traite les demandes de déclenchement comme elle ; le reste de la
  // conduite de la crise est dans l'espace du plan.
  if (delegationEnCours(user)) ajouter("demandes");
  // OC-10 : le directeur désigné pour le prochain semestre garde son équipe, sa fiche et la commission (celles qui ne
  // sont pas déjà dans son menu), ouvertes par ses droits de préparation seulement (l'agent n'y gagne pas la fiche).
  ajouter(groupe("preparation", CHEMINS_PREPARATION.filter((chemin) => {
    const item = parChemin.get(chemin);
    return !!item && parPreparation(item, user);
  })));
  // Suite 4, tâche 27 : chacun voit ses données (loi 18-07).
  ajouter("mes-donnees");
  return entrees;
}

/** Bouton à onglets dont la page fait partie (onglets au-dessus de la page), s'il a au moins deux pages. */
export function groupeDe(user: User, path: string): EntreeGroupe | undefined {
  return navigationFor(user, { demandesEnAttente: true }).find(
    (e): e is EntreeGroupe => e.type === "groupe" && e.groupe.onglets.includes(path),
  );
}
