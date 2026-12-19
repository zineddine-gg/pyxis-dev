// Suite 9, tâche 67a : outils métier des modules 4, 7, 12, 2 et 8. Chaque outil est un choix de l'application, à
// écrire dans un futur OC ; les champs sont vides et remplis par le module, aucune donnée n'est inventée.

import { conduitCrise, type User } from "./auth";

export type ModeleCommunique = "evacuation" | "site_ouvert" | "route_fermee" | "numero_utile" | "retour_normale" | "dementi";
export const MODELES_COMMUNIQUE: ModeleCommunique[] = [
  "evacuation", "site_ouvert", "route_fermee", "numero_utile", "retour_normale", "dementi",
];
export type EtatCommunique = "a_valider" | "envoye" | "refuse";
export type MotifRefusCommunique = "information_inexacte" | "pas_encore_annoncable" | "a_reformuler" | "deja_annonce" | "autre";
export const MOTIFS_REFUS_COMMUNIQUE: MotifRefusCommunique[] = [
  "information_inexacte", "pas_encore_annoncable", "a_reformuler", "deja_annonce", "autre",
];
export const CHAMP_MAX = 200;
export const PRECISION_OUTILS_MAX = 500;

export type Communique = {
  id: number;
  reference: string;
  plan_id: number;
  exercice: boolean;
  modele_code: ModeleCommunique;
  champs: Record<string, string>;
  texte_fr: string;
  texte_ar: string;
  sms: boolean;
  etat: EtatCommunique;
  redacteur_fonction: string;
  cree_le: string;
  decide_le: string | null;
  motif_code: MotifRefusCommunique | null;
  motif_libelle: string | null;
  motif_precision: string;
  nb_citoyens: number;
};

export type ModeleOut = { code: ModeleCommunique; champs: string[]; fr: string; ar: string };

export type CommuniquesPlan = {
  plan_id: number;
  exercice: boolean;
  peut_rediger: boolean;
  peut_valider: boolean;
  modeles: ModeleOut[];
  motifs_refus: Record<string, string>;
  communiques: Communique[];
};

export type EtatAxe = "ferme" | "devie" | "degage";
export const ETATS_AXE: EtatAxe[] = ["ferme", "devie", "degage"];
export type ConsigneAxe = "eviter_axe" | "suivre_deviation" | "laisser_passage_secours" | "circulation_retablie";
export type Point = [number, number];

export type Axe = {
  id: number;
  plan_id: number;
  exercice: boolean;
  module_numero: number;
  nom: string;
  points: Point[];
  etat: EtatAxe;
  deviation: string;
  consigne_code: ConsigneAxe;
  consigne_fr: string;
  consigne_ar: string;
  maj_le: string;
  maj_fonction: string;
};

export type AxesPlan = {
  plan_id: number;
  exercice: boolean;
  peut_ecrire: boolean;
  module_numero: number | null;
  consignes: Record<ConsigneAxe, { fr: string; ar: string }>;
  consignes_par_etat: Record<EtatAxe, ConsigneAxe[]>;
  axes: Axe[];
};

export type AxeIn = { nom: string; points: Point[]; etat: EtatAxe; deviation: string; consigne_code: ConsigneAxe };

export type EtatRotation = "prevue" | "en_route" | "arrivee" | "annulee";
export type MotifAnnulationRotation = "plus_necessaire" | "vehicule_indisponible" | "axe_coupe" | "site_plein" | "autre";
export const MOTIFS_ANNULATION_ROTATION: MotifAnnulationRotation[] = [
  "plus_necessaire", "vehicule_indisponible", "axe_coupe", "site_plein", "autre",
];

export type Rotation = {
  id: number;
  reference: string;
  plan_id: number;
  exercice: boolean;
  site_id: number;
  evacuation_id: number | null;
  depart: string;
  personnes: number;
  vehicules: number;
  etat: EtatRotation;
  cree_le: string;
  parti_le: string | null;
  arrive_le: string | null;
  annule_le: string | null;
  motif_code: MotifAnnulationRotation | null;
  motif_libelle: string | null;
};

export type RotationsPlan = {
  plan_id: number;
  exercice: boolean;
  peut_ecrire: boolean;
  motifs_annulation: Record<string, string>;
  rotations: Rotation[];
};

export type RotationIn = { site_id: number; evacuation_id: number | null; depart: string; personnes: number; vehicules: number };

export type LienEvacuation = {
  id: number;
  evacuation_id: number;
  evacuation_reference: string;
  zone_libelle: string;
  site_id: number;
  personnes_prevues: number;
  lie_le: string;
};

export type DroitOutil = { lire: boolean; ecrire: boolean };
export type DroitsOutils = {
  plan_id: number;
  communiques: DroitOutil;
  valider_communiques: boolean;
  axes: DroitOutil;
  rotations: DroitOutil;
  evacuations_sites: DroitOutil;
  /** Tâche 67b. */
  reseaux: DroitOutil;
  distributions: DroitOutil;
  sante: DroitOutil;
  degats: DroitOutil;
};

export type OutilsCitoyen = {
  communiques: { id: number; reference: string; texte_fr: string; texte_ar: string; envoye_le: string | null }[];
  sites: { id: number; nom: string; latitude: number | null; longitude: number | null; places_libres: number }[];
  axes: { id: number; nom: string; points: Point[]; etat: EtatAxe; deviation: string; consigne_fr: string; consigne_ar: string }[];
  /** Tâche 67b : secteurs où l'eau du robinet n'est pas potable, points de distribution ouverts. */
  eau: { id: number; secteur: string; qualite: string; consigne_fr: string; consigne_ar: string }[];
  distributions: { id: number; nom: string; nature: string; latitude: number; longitude: number }[];
};

/** Aperçu d'un communiqué à partir du modèle et des champs saisis (le serveur fait le même rendu). */
export function apercu(modele: ModeleOut | undefined, champs: Record<string, string>, lang: string): string {
  if (!modele) return "";
  const gabarit = lang === "ar" ? modele.ar : modele.fr;
  return gabarit.replace(/\{(\w+)\}/g, (_, cle: string) => (champs[cle] ?? "").trim() || "…");
}

export function tonRotation(etat: EtatRotation): "info" | "warning" | "success" | "neutral" {
  return etat === "prevue" ? "info" : etat === "en_route" ? "warning" : etat === "arrivee" ? "success" : "neutral";
}

export function tonAxe(etat: EtatAxe): "danger" | "warning" | "success" {
  return etat === "ferme" ? "danger" : etat === "devie" ? "warning" : "success";
}

/** Modules qui lisent au moins un outil (le serveur reste juge) : Protection civile, 2, 4, 7, 8, 12 (tâche 67a) et
 *  3, 5, 6, 9, 11, 13 (tâche 67b). */
export const MODULES_OUTILS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13];

/** Onglet « Outils des modules » : l'autorité (ou son représentant), le PCF ou le PCO d'un module qui a un outil. */
export function voitLesOutils(user: User | null | undefined): boolean {
  if (!user) return false;
  if (conduitCrise(user)) return true;
  const pc = user.role_code === "directeur_module" || user.role_code === "responsable_module";
  return pc && user.module_numero != null && MODULES_OUTILS.includes(user.module_numero);
}
