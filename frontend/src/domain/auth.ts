// Comptes, rôles, permissions et rattachements (miroir de backend/app/core/access : huit rôles de l'OC-04,
// le secrétaire général du sprint 3 et le compte sans rôle du sprint 6, en attente de désignation).

import type { DelegationAutorite } from "./delegations";
import { delegationValide } from "./delegations";
import type { Designation, Periode } from "./designations";

export type RoleCode =
  | "citoyen"
  | "agent_module"
  | "responsable_module"
  | "directeur_module"
  | "president_apc"
  | "wali"
  | "ministre"
  | "admin"
  | "secretaire_general"
  // Sprint 6 (D9) : compte créé par l'administrateur, sans aucune permission jusqu'à sa désignation.
  | "sans_role"
  // L6 (décret 19-59, art. 21) : cellule de veille de la wilaya.
  | "veille";

export type Permission =
  | "signalement:creer"
  | "signalement:lire_propres"
  | "module:alertes_lire"
  | "signalement:valider"
  | "intervention:lire"
  | "intervention:gerer"
  | "intervention:hors_controle"
  | "agent:taches"
  | "demande:traiter"
  | "plan:declencher"
  | "plan:lire"
  | "effectifs:lire"
  | "compte:gerer"
  | "role:lire"
  | "referentiel:gerer"
  // Suite 4, tâche 27 : demandes des citoyens sur leurs données et registre des violations (administrateur).
  | "donnees:gerer"
  | "journal:lire"
  | "signalement:moderer"
  | "moyen:gerer"
  | "moyen:lire_tous"
  | "plan_orsec:coordonner"
  | "fiche:rediger"
  | "fiche:lire"
  | "plan_orsec:approuver"
  | "rapport:lire"
  | "rapport:compte_rendu"
  // Zones à risque : tous les comptes les consultent, le secrétaire général les tient à jour.
  | "zone_risque:lire"
  | "zone_risque:gerer"
  // Information de la population (D16) : président de l'APC ou wali ↔ PCF du module 4 de son territoire (contrôlé
  // par le serveur).
  | "information:echanger"
  // Assistant IA ORSEC (D8) et gestion des sources documentaires
  | "assistant:interroger"
  | "assistant:documents_gerer"
  // OC-10 : le secrétaire général désigne les directeurs, le directeur son équipe ; historique des semestres ;
  // horloge de démonstration (administrateur, seulement si le serveur l'active).
  | "designation:directeur"
  | "designation:equipe"
  | "historique:lire"
  | "horloge:demo"
  | "kpi:lire"
  // L6 : programme des exercices (art. 47), bulletins de veille (art. 21), hébergement provisoire du module 7 (OC).
  | "exercice:programmer"
  | "exercice:lire"
  | "exercice:avis"
  | "veille:emettre"
  | "veille:lire"
  | "hebergement:gerer"
  | "hebergement:lire";

export type NiveauTerritoire = "commune" | "wilaya" | "national";

/** Profil d'un compte créé sans rôle : futur directeur ou suppléant (fixe + deux mobiles), ou agent (deux mobiles). */
export type ProfilCompte = "responsable" | "agent";

export type User = {
  id: number;
  nom_complet: string;
  email: string;
  telephone: string | null;
  /** Second numéro joignable en cas d'urgence (sprint 3). */
  telephone2: string | null;
  /** Sprint 6 (D9) : numéro fixe (9 chiffres) d'un futur directeur ou suppléant ; null sinon. */
  telephone_fixe?: string | null;
  /** Sprint 6 (D9) : profil choisi par l'administrateur pour un compte créé sans rôle. */
  profil?: ProfilCompte | null;
  role_code: RoleCode;
  role_libelle: string;
  role_groupe: string;
  organisme_id: number | null;
  organisme_nom: string | null;
  module_id: number | null;
  module_numero: number | null;
  module_nom: string | null;
  territoire_id: number | null;
  territoire_nom: string | null;
  territoire_niveau: NiveauTerritoire | null;
  disponible: boolean;
  actif: boolean;
  permissions: Permission[];
  cree_le: string;
  /** Vrai titre de l'autorité du module au niveau du compte (« Directeur de la Santé et de la Population »). */
  module_autorite?: string;
  /** Directeur de module : titre et fonction, « … — PCF du module 3 » (vide pour les autres rôles). */
  libelle_pcf?: string;
  // OC-10 : donnés par GET /api/auth/me seulement (pas par la connexion).
  /** Semestre en cours (« ORSEC S2 2026 »). */
  periode_en_cours?: Periode | null;
  /** Désignation qui donne les droits actuels. */
  designation?: Designation | null;
  /** Désignation prévue pour le prochain semestre (page d'attente d'un compte sans rôle). */
  designation_prochaine?: Designation | null;
  /** Directeur désigné d'avance pour le prochain semestre (même sans rôle aujourd'hui). */
  role_preparation?: "directeur_module" | null;
  /** Droits de préparation de ce directeur : son équipe et la fiche de son module pour le prochain semestre. */
  permissions_preparation?: Permission[];
  /** L2 : délégation en cours dont le compte est le représentant du wali ou du président de l'APC (décret 19-59,
   *  art. 29 et 36), et droits de conduite de la crise qu'elle donne, sur le territoire délégué seulement. */
  delegation?: DelegationAutorite | null;
  permissions_delegation?: Permission[];
};

export type RoleInfo = {
  code: RoleCode;
  libelle: string;
  groupe: string;
  description: string;
  permissions: { code: Permission; libelle: string }[];
};

/** Les dix rôles (huit de l'OC-04, le secrétaire général et le compte sans rôle), par famille. */
export const ROLE_GROUPS: { groupe: string; roles: [RoleCode, string][] }[] = [
  // Sprint 6 (D9) : chaque personne reçoit d'abord un compte sans rôle ; ses droits viennent avec sa désignation.
  { groupe: "En attente de désignation", roles: [["sans_role", "Compte sans rôle"]] },
  { groupe: "Population", roles: [["citoyen", "Citoyen"]] },
  {
    groupe: "Module d'intervention",
    roles: [
      ["agent_module", "Agent de module"],
      ["responsable_module", "Responsable de module (PCO)"],
      ["directeur_module", "Directeur de module (PCF)"],
    ],
  },
  {
    groupe: "Autorité",
    roles: [
      ["president_apc", "Président de l'APC"],
      ["wali", "Wali"],
      ["ministre", "Ministre de l'Intérieur"],
      ["secretaire_general", "Secrétaire général"],
      ["veille", "Cellule de veille"],
    ],
  },
  { groupe: "Administration", roles: [["admin", "Administrateur"]] },
];

export const ROLE_LABELS = Object.fromEntries(ROLE_GROUPS.flatMap((g) => g.roles)) as Record<RoleCode, string>;

export const ROLES_MODULE: RoleCode[] = ["agent_module", "responsable_module", "directeur_module"];
export const AUTORITES: RoleCode[] = ["president_apc", "wali", "ministre"];

/** Rattachements exigés par le serveur, rappelés dans le formulaire de l'administrateur. */
export const REQUIRES_MODULE: RoleCode[] = ROLES_MODULE;
export const REQUIRES_TERRITOIRE: Partial<Record<RoleCode, NiveauTerritoire[]>> = {
  agent_module: ["commune"],
  // OC-10 : les suppléants d'un directeur de wilaya sont rattachés à la wilaya (miroir du serveur).
  responsable_module: ["commune", "wilaya"],
  directeur_module: ["commune", "wilaya"],
  president_apc: ["commune"],
  wali: ["wilaya"],
  ministre: ["national"],
  admin: ["wilaya"],
  secretaire_general: ["commune", "wilaya"],
  // Pas de module avant la désignation : seulement la wilaya ou une de ses communes.
  sans_role: ["commune", "wilaya"],
  // L6 : la cellule de veille est celle de la wilaya.
  veille: ["wilaya"],
};

/** Rôles qu'un administrateur peut attribuer : ni administrateur, ni ministre (hors de sa wilaya). OC-10 : plus les
 *  rôles de module (directeur, suppléant, agent), qui se donnent par désignation (le serveur refuse, 403). */
export const ROLES_ATTRIBUABLES: RoleCode[] = [
  "sans_role",
  "citoyen",
  "president_apc",
  "wali",
  "secretaire_general",
  "veille",
];

/** Droits du rôle, plus les droits de préparation d'un directeur désigné d'avance (son équipe et la fiche de son
 *  module pour le prochain semestre ; le serveur vérifie l'unité et le semestre). */
export function can(user: User | null | undefined, ...perms: Permission[]): boolean {
  if (!user) return false;
  const preparation = user.permissions_preparation ?? [];
  const delegation = delegationEnCours(user) ? (user.permissions_delegation ?? []) : [];
  return perms.some((p) => user.permissions.includes(p) || preparation.includes(p) || delegation.includes(p));
}

/** L2 : le compte représente-t-il en ce moment le wali ou le président de l'APC ? (le serveur tranche) */
export function delegationEnCours(user: { delegation?: DelegationAutorite | null } | null | undefined): boolean {
  return !!user && delegationValide(user.delegation);
}

/** Rôle sous lequel le compte conduit la crise : celui de l'autorité qu'il représente pendant une délégation en cours,
 *  sinon le sien. À n'utiliser que pour les écrans de conduite de la crise (jamais désignations ni plan ORSEC). */
export function roleDeCrise<R extends string>(user: { role_code: R; delegation?: DelegationAutorite | null }): R | "president_apc" | "wali" {
  return delegationValide(user.delegation) ? user.delegation.role_autorite : user.role_code;
}

/** Autorité du territoire ou son représentant en cours (conduite de la crise). */
export function conduitCrise(user: User | null | undefined): boolean {
  return isAutorite(user) || delegationEnCours(user);
}

/** Directeur désigné pour le prochain semestre : il prépare déjà son équipe, même sans rôle aujourd'hui. */
export function prepare(user: User | null | undefined): boolean {
  return !!user && (user.permissions_preparation?.length ?? 0) > 0;
}

export function isPopulation(user: User): boolean {
  return user.role_code === "citoyen";
}

export function isAutorite(user: User | null | undefined): boolean {
  return !!user && AUTORITES.includes(user.role_code);
}

/** Compte créé sans rôle (D9) : il se connecte, lit son profil et attend sa désignation. */
export function isSansRole(user: User | null | undefined): boolean {
  return !!user && user.role_code === "sans_role";
}

/** Écran d'arrivée de chaque rôle après connexion (le compte sans rôle : page d'attente, COMPTE_EN_ATTENTE_PATH). */
export function homePathFor(user: User): string {
  if (isSansRole(user)) return "/compte-en-attente";
  return isPopulation(user) ? "/dashboard" : "/pro";
}

export type RegisterInput = {
  nom_complet: string;
  email: string;
  telephone?: string;
  mot_de_passe: string;
  role: RoleCode;
  commune_id?: number | null;
  // Suite 4, tâche 27 (loi 18-07, art. 7 et 8) : les deux cases obligatoires de l'inscription.
  notice_lue: boolean;
  majeur_ou_accord: boolean;
};

export type AccountInput = {
  nom_complet: string;
  email: string;
  /** null : numéro retiré du compte. */
  telephone?: string | null;
  telephone2?: string | null;
  /** Compte sans rôle : fixe (profil « responsable ») ; telephone et telephone2 sont alors les deux mobiles. */
  telephone_fixe?: string | null;
  profil?: ProfilCompte | null;
  mot_de_passe: string;
  role_code: RoleCode;
  module_id?: number | null;
  territoire_id?: number | null;
};

export type AccountUpdate = Partial<Omit<AccountInput, "mot_de_passe">> & {
  actif?: boolean;
  mot_de_passe?: string;
};

/** Rôles qu'un visiteur peut choisir lui-même à l'inscription. */
export const SELF_REGISTRATION_ROLES: RoleCode[] = ["citoyen"];
