// Évacuations pendant un plan déclenché (OC-12 C2, D28, BF42, RG-O44).
// AUCUN TEXTE ne dit qui décide une évacuation : le circuit est un choix de l'application (point à confirmer n° 3 de
// l'OC-12). Le PCO de la Protection civile propose ; l'autorité du plan (président de l'APC ou wali) décide ou refuse,
// ou décide directement ; elle lève l'évacuation. Les listes ci-dessous sont les mêmes que celles du serveur, qui reste
// juge (droits, validation).

import { roleDeCrise, type User } from "./auth";
import type { DelegationAutorite } from "./delegations";
import type { PlanRef } from "./orsec";

export type EtatEvacuation = "proposee" | "decidee" | "refusee" | "levee" | "retiree";

export const MOTIFS_EVACUATION = [
  "montee_eaux",
  "front_feu",
  "effondrement",
  "fuite_gaz",
  "glissement_terrain",
  "repliques",
  "autre",
] as const;
export type MotifEvacuation = (typeof MOTIFS_EVACUATION)[number];

export const CONSIGNES_EVACUATION = [
  "point_regroupement",
  "itineraire",
  "vulnerables_dabord",
  "couper_gaz_electricite",
  "hebergement_provisoire",
  "transport_sans_vehicule",
  "recensement",
] as const;
export type ConsigneEvacuation = (typeof CONSIGNES_EVACUATION)[number];

export const MOTIFS_REFUS = ["danger_maitrise", "mise_a_l_abri", "zone_a_preciser", "accueil_insuffisant", "autre"] as const;
export type MotifRefus = (typeof MOTIFS_REFUS)[number];

export const MOTIFS_LEVEE = ["danger_ecarte", "zone_securisee", "retour_autorise", "autre"] as const;
export type MotifLevee = (typeof MOTIFS_LEVEE)[number];

export const PRECISION_MAX = 1000;
/** « autre » exige une précision d'au moins 3 caractères (comme le serveur). */
export const PRECISION_AUTRE_MIN = 3;
export const RAYON_MIN = 50;
export const RAYON_MAX = 20000;
/** Rayons proposés d'un clic (mètres) ; le rayon reste modifiable. */
export const RAYONS_PROPOSES = [200, 500, 1000, 2000] as const;
/** Le module 1 « Secours, sauvetage et évacuation » est toujours prévenu. */
export const MODULE_SECOURS = 1;

export type ActeurEvacuation = { nom_complet: string; fonction: string };

export type Evacuation = {
  id: number;
  reference: string;
  plan: PlanRef;
  territoire: { id: number; nom: string; niveau: string };
  territoire_latitude: number | null;
  territoire_longitude: number | null;
  etat: EtatEvacuation;
  exercice: boolean;
  zone_id: number | null;
  zone_libelle: string;
  zone_type_code: string | null;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  motif_code: MotifEvacuation;
  precision: string;
  consignes: ConsigneEvacuation[];
  consigne_precision: string;
  modules: { numero: number; nom: string; nom_arabe: string }[];
  accuses: { module_numero: number; territoire: string; par: string; le: string }[];
  proposee_par: ActeurEvacuation | null;
  proposee_le: string | null;
  decidee_par: ActeurEvacuation | null;
  decidee_le: string | null;
  refusee_par: ActeurEvacuation | null;
  refusee_le: string | null;
  refus_motif_code: MotifRefus | null;
  refus_precision: string;
  levee_par: ActeurEvacuation | null;
  levee_le: string | null;
  levee_motif_code: MotifLevee | "plan_leve" | null;
  levee_precision: string;
  cree_le: string;
  peut_decider: boolean;
  peut_lever: boolean;
  peut_retirer: boolean;
  peut_accuser: boolean;
  accuse: boolean;
};

export type ModuleOption = {
  numero: number;
  nom: string;
  nom_arabe: string;
  mobilise: boolean;
  par_defaut: boolean;
  obligatoire: boolean;
};

export type ZoneOption = {
  id: number;
  libelle: string;
  type_code: string;
  niveau: string;
  territoire: string;
  territoire_id: number;
  /** « commune » : la commune évacuée est celle de la zone (le serveur refuse une autre commune). */
  territoire_type: string;
  /** Zone de wilaya : communes du plan qu'elle concerne, les seules qu'on peut choisir. */
  communes: number[];
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  territoire_latitude: number | null;
  territoire_longitude: number | null;
  etat_surveillance: string;
};

export type OptionsEvacuation = {
  plan: PlanRef;
  role: "proposer" | "decider";
  centre_latitude: number | null;
  centre_longitude: number | null;
  modules: ModuleOption[];
  zones: ZoneOption[];
  communes: { id: number; nom: string; latitude: number | null; longitude: number | null }[];
};

export type EvacuationIn = {
  zone_id?: number | null;
  latitude?: number | null;
  longitude?: number | null;
  rayon_m?: number | null;
  commune_id?: number | null;
  motif_code: MotifEvacuation;
  precision: string;
  consignes: ConsigneEvacuation[];
  consigne_precision: string;
  modules: number[];
};

export type DecisionIn = {
  modules: number[];
  consignes: ConsigneEvacuation[];
  consigne_precision: string;
};

/** Comptes qui peuvent ouvrir l'écran des évacuations (le serveur filtre ensuite par module et par territoire). */
export function voitLesEvacuations(user: User): boolean {
  // L2 : le représentant en cours du wali ou du président de l'APC aussi.
  return ["responsable_module", "directeur_module", "president_apc", "wali", "ministre"].includes(roleDeCrise(user));
}

export const enCours = (e: Evacuation) => e.etat === "proposee" || e.etat === "decidee";

export function rayonValide(valeur: string): boolean {
  const n = Number(valeur);
  return Number.isInteger(n) && n >= RAYON_MIN && n <= RAYON_MAX;
}

/** Précision obligatoire pour « autre », jamais plus de PRECISION_MAX caractères. */
export function precisionValide(code: string, precision: string): boolean {
  const texte = precision.trim();
  if (texte.length > PRECISION_MAX) return false;
  return code !== "autre" || texte.length >= PRECISION_AUTRE_MIN;
}

/** Modules cochés par défaut : ceux du serveur (1, 2, 7, 12, et 3 s'il est mobilisé). */
export const modulesParDefaut = (options: OptionsEvacuation) =>
  options.modules.filter((m) => m.par_defaut || m.obligatoire).map((m) => m.numero);

/** Coche ou décoche un module ; le module 1 reste toujours coché. */
export function basculerModule(liste: number[], numero: number): number[] {
  if (numero === MODULE_SECOURS) return liste;
  return liste.includes(numero) ? liste.filter((n) => n !== numero) : [...liste, numero].sort((a, b) => a - b);
}

type SaisieUser = {
  role_code: string;
  module_numero: number | null;
  territoire_id?: number | null;
  territoire_niveau?: string | null;
  /** L2 : représentant en cours de l'autorité de son territoire. */
  delegation?: DelegationAutorite | null;
};
type SaisiePlan = { etat?: string; actif?: boolean; niveau?: string; territoire?: { id: number } };

/** Le compte peut-il saisir une évacuation sur ce plan ? (le serveur tranche ; ceci évite une requête refusée) Mêmes
 *  règles que le serveur quand le plan est connu : l'autorité décide sur un plan de son territoire, de son niveau
 *  (le wali ne décide pas sur un plan communal) ; le PCO de la Protection civile propose sur le plan de sa commune ou
 *  de sa wilaya, ou sur un plan de wilaya s'il est PCO d'une commune. */
export function peutSaisir(user: SaisieUser | null, plan: SaisiePlan): boolean {
  if (!user) return false;
  const actif = plan.actif ?? plan.etat === "declenche";
  if (!actif) return false;
  // L2 : le représentant en cours décide comme l'autorité qu'il représente, sur le territoire délégué.
  const role = roleDeCrise(user);
  const autorite = ["president_apc", "wali"].includes(role);
  const pco = user.role_code === "responsable_module" && user.module_numero === MODULE_SECOURS;
  if (!autorite && !pco) return false;
  if (!plan.territoire || user.territoire_id === undefined) return true;
  const sien = plan.territoire.id === user.territoire_id;
  if (autorite && sien && plan.niveau === (role === "wali" ? "wilaya" : "commune")) return true;
  if (!pco) return false;
  return sien || (plan.niveau === "wilaya" && user.territoire_niveau === "commune");
}

/** Communes qu'on peut choisir pour une évacuation d'un plan de wilaya : toutes pour un cercle, celles que concerne une
 *  zone de wilaya, aucune pour une zone de commune (c'est la sienne). */
export function communesChoisissables(options: OptionsEvacuation, zone: ZoneOption | null): OptionsEvacuation["communes"] {
  if (!zone) return options.communes;
  if (zone.territoire_type === "commune") return [];
  return options.communes.filter((c) => zone.communes.includes(c.id));
}
