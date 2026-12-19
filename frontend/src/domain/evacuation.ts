// Évacuations pendant un plan déclenché (OC-12 C2, D28, BF42, RG-O44).
// L3 (EQ02-452) : l'évacuation est décidée par l'autorité du plan seule (président de l'APC ou wali, ou leur
// représentant) : au déclenchement pour les types de TYPES_EVACUATION_DECLENCHEMENT, ou pendant le plan ; elle la lève.
// La Protection civile ne la propose plus : elle signale une évacuation « non faite » ou « pas commencée » (anomalie),
// que l'autorité marque traitée. Les propositions enregistrées avant L3 restent lisibles et se décident ou se refusent.
// Les listes ci-dessous sont les mêmes que celles du serveur, qui reste juge (droits, validation).

import { roleDeCrise, type User } from "./auth";
import type { DelegationAutorite } from "./delegations";
import type { PlanRef, TerritoireRef } from "./orsec";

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

/** L3 : types dont le déclenchement exige la zone d'évacuation (choix de l'application, comme le serveur). */
export const TYPES_EVACUATION_DECLENCHEMENT = ["C1", "C2", "C4", "C5", "C6", "C9"] as const;
export const evacuationAuDeclenchement = (typeCode: string) =>
  (TYPES_EVACUATION_DECLENCHEMENT as readonly string[]).includes(typeCode);

/** L3 : « évacuation non faite » signalée par la Protection civile. */
export const NATURES_ANOMALIE = ["non_faite", "pas_commencee"] as const;
export type NatureAnomalie = (typeof NATURES_ANOMALIE)[number];
export const MOTIFS_ANOMALIE = ["refus_habitants", "acces_impossible", "moyens_insuffisants", "population_non_prevenue", "autre"] as const;
export type MotifAnomalie = (typeof MOTIFS_ANOMALIE)[number];
export const MOTIFS_TRAITEMENT_ANOMALIE = ["evacuation_relancee", "moyens_envoyes", "forces_ordre", "evacuation_faite", "autre"] as const;
export type MotifTraitementAnomalie = (typeof MOTIFS_TRAITEMENT_ANOMALIE)[number];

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

export type AnomalieEvacuation = {
  id: number;
  reference: string;
  evacuation_id: number;
  evacuation_reference: string;
  plan_id: number;
  exercice: boolean;
  nature: NatureAnomalie;
  motif_code: MotifAnomalie;
  precision: string;
  latitude: number | null;
  longitude: number | null;
  territoire: string | null;
  signalee_par: ActeurEvacuation | null;
  signalee_le: string;
  ouverte: boolean;
  traitee_par: ActeurEvacuation | null;
  traitee_le: string | null;
  traitement_motif_code: MotifTraitementAnomalie | null;
  traitement_precision: string;
  peut_traiter: boolean;
};

export type SignalementAnomalieIn = {
  nature: NatureAnomalie;
  motif_code: MotifAnomalie;
  precision: string;
  latitude?: number | null;
  longitude?: number | null;
};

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
  /** L3 : décidée dans le formulaire de déclenchement du plan. */
  au_declenchement: boolean;
  /** Suite 10, tâche 70 : origine de la zone (vide : avant la tâche 70) et raison écrite de la proposition. */
  zone_origine?: OrigineZone | "";
  zone_raison?: string;
  anomalies: AnomalieEvacuation[];
  anomalies_ouvertes: number;
  peut_signaler: boolean;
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

/** Listes du formulaire d'évacuation (pendant le plan ou au déclenchement). */
export type ListesEvacuation = {
  centre_latitude: number | null;
  centre_longitude: number | null;
  modules: ModuleOption[];
  zones: ZoneOption[];
  communes: { id: number; nom: string; latitude: number | null; longitude: number | null }[];
};

export type OptionsEvacuation = ListesEvacuation & {
  plan: PlanRef;
  /** L3 : seule l'autorité du plan saisit (la Protection civile ne propose plus). */
  role: "decider";
};

/** L3 : formulaire de déclenchement : listes pour le territoire de l'autorité et le type choisi. */
export type OptionsDeclenchement = ListesEvacuation & {
  territoire: TerritoireRef;
  type_code: string;
  au_declenchement: boolean;
  types_au_declenchement: string[];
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
  /** Suite 10, tâche 70 : d'où vient la zone, et raison écrite de la proposition (recopiée pour la traçabilité). */
  zone_origine?: OrigineZone | null;
  zone_raison?: string;
};

/** Suite 10, tâche 70 : la zone vient de la proposition (IA ou règles), gardée, modifiée ou refusée, ou d'un tracé. */
export type OrigineZone =
  | "ia_gardee"
  | "ia_modifiee"
  | "ia_refusee"
  | "regles_gardee"
  | "regles_modifiee"
  | "regles_refusee"
  | "manuelle";

/** Suite 10, tâche 70 : zone proposée par l'IA (ou les règles), que l'autorité garde, modifie ou refuse. */
export type PropositionZone = {
  origine: "ia" | "regles";
  echec: string | null;
  type_code: string;
  au_declenchement: boolean;
  mode: "zone" | "cercle";
  zone_id: number | null;
  zone_libelle: string;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  raison: string;
  raison_ar: string | null;
  // Suite 11, tâche 82 : arabe écrit par les règles quand le modèle ne l'a pas donné.
  raison_ar_regles?: boolean;
  lieux_cites: string[];
  centre_source: "signalement" | "territoire" | "aucun";
  thinkhazard: { niveau: "VLO" | "LOW" | "MED" | "HIG" | null; aleas: Record<string, string>; citation: string; division: string; recupere_le: string | null } | null;
  faits_ons: { couvert: boolean; cours_eau_m?: number | null; constructions?: number; equipements?: Record<string, number> };
  donnees_manquantes: string[];
  donnees_manquantes_ia: string[];
  regles_rayon_m: number;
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
export const modulesParDefaut = (options: ListesEvacuation) =>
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
 *  (le wali ne décide pas sur un plan communal). L3 : la Protection civile ne propose plus. */
export function peutSaisir(user: SaisieUser | null, plan: SaisiePlan): boolean {
  if (!user) return false;
  const actif = plan.actif ?? plan.etat === "declenche";
  if (!actif) return false;
  // L2 : le représentant en cours décide comme l'autorité qu'il représente, sur le territoire délégué.
  const role = roleDeCrise(user);
  if (!["president_apc", "wali"].includes(role)) return false;
  if (!plan.territoire || user.territoire_id === undefined) return true;
  return plan.territoire.id === user.territoire_id && plan.niveau === (role === "wali" ? "wilaya" : "commune");
}

/** L3 : PCO ou PCF de la Protection civile (le serveur dit, par `peut_signaler`, sur quelles évacuations). */
export const estProtectionCivile = (user: { role_code: string; module_numero: number | null } | null) =>
  !!user && ["responsable_module", "directeur_module"].includes(user.role_code) && user.module_numero === MODULE_SECOURS;

/** Communes qu'on peut choisir pour une évacuation d'un plan de wilaya : toutes pour un cercle, celles que concerne une
 *  zone de wilaya, aucune pour une zone de commune (c'est la sienne). */
export function communesChoisissables(options: ListesEvacuation, zone: ZoneOption | null): ListesEvacuation["communes"] {
  if (!zone) return options.communes;
  if (zone.territoire_type === "commune") return [];
  return options.communes.filter((c) => zone.communes.includes(c.id));
}

// ------------------------------------------------------------------ IA3 : contrôle des évacuations par l'IA
// (loi 24-04, art. 3). Simple signalement au PCF, à part des « évacuations non faites » de L3 (AnomalieEvacuation).

export const MOTIFS_EVACUATION_NON_FAITE = [
  "acces_bloque",
  "moyens_insuffisants",
  "refus_population",
  "hebergement_indisponible",
  "danger_immediat",
  "autre",
] as const;
export type MotifEvacuationNonFaite = (typeof MOTIFS_EVACUATION_NON_FAITE)[number];

export type AnomalieEvacuationIA = {
  id: number;
  reference: string;
  plan: PlanRef;
  territoire: { id: number; nom: string; niveau: string };
  type_anomalie: "evacuation_non_faite" | "evacuation_manquante";
  gravite: "haute" | "moyenne";
  statut: "signalee" | "acquittee";
  exercice: boolean;
  motif_code: MotifEvacuationNonFaite | null;
  precision: string;
  raison: string;
  raison_ar: string | null;
  recommandation_humaine: string;
  recommandation_humaine_ar: string | null;
  risques_loi_24_04: number[];
  sources: string[];
  declaree_par: ActeurEvacuation | null;
  signalee_le: string;
  acquittee_par: ActeurEvacuation | null;
  acquittee_le: string | null;
  destinataires_notifies: number;
  action_automatique: boolean;
  mention_gouvernance: string;
  mention_gouvernance_ar: string | null;
  peut_acquitter: boolean;
};

export type VerificationAnomalieIA = {
  anomalie_detectee: boolean;
  deja_signalee: boolean;
  anomalie: AnomalieEvacuationIA | null;
  raison: string;
  raison_ar: string | null;
  recommandation_humaine: string;
  recommandation_humaine_ar: string | null;
  risques_loi_24_04: number[];
  action_automatique: boolean;
  mention_gouvernance: string;
  mention_gouvernance_ar: string | null;
  sources: string[];
};

/** Comptes qui voient les signalements de l'IA : l'autorité (ou son représentant), le ministre, la Protection civile. */
export const voitAnomaliesIA = (user: User | null) =>
  !!user && (estProtectionCivile(user) || ["president_apc", "wali", "ministre"].includes(roleDeCrise(user)));

/** Seule la Protection civile (module 1 : PCO ou PCF) déclare « évacuation non faite » sur un plan actif. */
export const peutDeclarerNonFaite = (user: User | null, plan: { actif?: boolean; etat?: string }) =>
  estProtectionCivile(user) && (plan.actif ?? plan.etat === "declenche");

/** Lancer le contrôle : la Protection civile, ou l'autorité sur son plan (le serveur vérifie toujours). */
export const peutVerifierIA = (user: User | null, plan: Parameters<typeof peutSaisir>[1]) =>
  peutDeclarerNonFaite(user, plan) || peutSaisir(user, plan);
