// Points de situation envoyés au niveau supérieur (OC-13 C5, D41 ; RG-O18, RG-O19). Miroir de
// backend/app/modules/plans (points_superieurs.py, schemas.py). Décret 19-59 : le P/APC informe le wali (art. 35) et lui
// rend compte régulièrement (art. 37) ; le wali rend compte au ministre (art. 30). Les moments d'envoi (chaque
// changement de phase, puis toutes les 6 h), le contenu et l'envoi par l'autorité sont des choix de l'application.
// Le serveur reste juge des droits : les règles ci-dessous ne servent qu'à ne pas montrer ce qu'il refuserait.

import { roleDeCrise, type User } from "./auth";
import type { PlanRef } from "./orsec";
import type { Chiffre } from "./suiviPlan";

export type OriginePoint = "phase" | "intervalle" | "manuel";
export type SensPoint = "recu" | "envoye";
export type FiltrePoints = "recus" | "envoyes" | "tous";

/** Motifs prédéfinis d'un envoi par l'autorité (même liste que le serveur) ; « autre » exige une précision. */
export const MOTIFS_POINT_SUPERIEUR = ["evolution", "demande_superieur", "nouveaux_besoins", "avant_reunion", "autre"] as const;
export type MotifPointSuperieur = (typeof MOTIFS_POINT_SUPERIEUR)[number];

export const PRECISION_POINT_SUP_MAX = 500;
export const PRECISION_POINT_SUP_MIN = 5;

/** Dernier point d'un module, tel qu'envoyé (figé). Chiffres et listes : aucun nom, aucune précision dictée. */
export type PointModuleEnvoye = Record<Chiffre, number> & {
  module_numero: number;
  module_nom: string;
  module_nom_arabe: string;
  territoire_id: number;
  territoire: string;
  latitude: number | null;
  longitude: number | null;
  cree_le: string | null;
  moyens: { libelle: string; quantite: number }[];
  /** `module_nom_arabe` et `missions_codes` : absents des points envoyés avant leur ajout. Le texte des missions
   *  (référentiel des renforts) n'existe qu'en français. */
  besoins: { module_numero: number; module_nom: string; module_nom_arabe?: string; missions: string[]; missions_codes?: string[] }[];
};

export type ContenuPointSuperieur = {
  plan: {
    id: number;
    reference: string;
    libelle: string;
    niveau: string;
    territoire: string;
    territoire_id: number;
    latitude: number | null;
    longitude: number | null;
    type_code: string;
    type_libelle: string;
    phase: string;
    declenche_le: string | null;
    exercice: boolean;
    plan_englobant: { reference: string; libelle: string } | null;
    plans_englobes: { reference: string; libelle: string; phase: string }[];
  };
  emetteur: string;
  protection_civile: PointModuleEnvoye | null;
  derniers_points: PointModuleEnvoye[];
  // L1 : `etat` en attente ou engagé sur le terrain (absent des points d'avant L1 : engagé).
  modules_mobilises: { numero: number; nom: string; nom_arabe: string; supplementaire: boolean; etat?: "attente" | "engage" }[];
  besoins: { module_numero: number; module_nom: string; module_nom_arabe?: string; demandeurs: number[]; missions: string[] }[];
  intervalle_points_minutes: number;
  retard_minutes: number | null;
};

export type PointSuperieur = {
  id: number;
  reference: string;
  plan: PlanRef;
  destinataire_niveau: "wilaya" | "national" | string;
  /** Libellé français du serveur ; l'écran compose le sien (niveau + wilaya) dans sa langue. */
  destinataire: string;
  destinataire_territoire?: string | null;
  origine: OriginePoint;
  origine_libelle: string;
  phase: string;
  phase_precedente: string | null;
  cree_le: string;
  /** Fonction de l'autorité (jamais son nom) pour un envoi à la main ; null pour un envoi automatique. */
  envoye_par: string | null;
  motif_code: MotifPointSuperieur | null;
  motif_libelle: string | null;
  precision: string;
  contenu: ContenuPointSuperieur;
  destinataires: number;
  /** Aucun compte actif au niveau supérieur : l'autorité du plan le transmet par ses canaux (PDF). */
  a_transmettre: boolean;
  sens: SensPoint;
};

export type PointsSuperieursPlan = {
  plan: PlanRef;
  destinataire_niveau: string | null;
  destinataire: string | null;
  destinataire_territoire?: string | null;
  comptes_destinataires: number;
  intervalle_minutes: number;
  dernier_le: string | null;
  prochain_le: string | null;
  peut_envoyer: boolean;
  ecart_minutes: number;
  sens: SensPoint;
  points: PointSuperieur[];
};

/** Autorités seulement (président de l'APC, wali, ministre). */
export function litLesPointsSuperieurs(user: User): boolean {
  // L2 : le représentant en cours du wali ou du président de l'APC aussi.
  return ["president_apc", "wali", "ministre"].includes(roleDeCrise(user));
}

/** Filtres proposés : le ministre ne fait que recevoir, le président de l'APC qu'envoyer, le wali les deux. */
export function filtresPour(user: User): FiltrePoints[] {
  const role = roleDeCrise(user);
  if (role === "ministre") return ["recus"];
  if (role === "president_apc") return ["envoyes"];
  return ["recus", "envoyes", "tous"];
}

export function precisionPointValide(motif: MotifPointSuperieur | "", precision: string): boolean {
  const texte = precision.trim();
  if (texte.length > PRECISION_POINT_SUP_MAX) return false;
  return motif !== "autre" || texte.length >= PRECISION_POINT_SUP_MIN;
}

/** Territoires des derniers points, avec leurs coordonnées (pour la carte) : un par territoire, le plus grave d'abord. */
export function territoiresDuPoint(c: ContenuPointSuperieur): { id: number; nom: string; pos: [number, number]; modules: number[]; deces: number; blesses: number }[] {
  const parId = new Map<number, { id: number; nom: string; pos: [number, number]; modules: number[]; deces: number; blesses: number }>();
  for (const p of c.derniers_points) {
    if (p.latitude == null || p.longitude == null) continue;
    const t = parId.get(p.territoire_id) ?? { id: p.territoire_id, nom: p.territoire, pos: [p.latitude, p.longitude] as [number, number], modules: [], deces: 0, blesses: 0 };
    t.modules.push(p.module_numero);
    t.deces = Math.max(t.deces, p.deces);
    t.blesses = Math.max(t.blesses, p.blesses);
    parId.set(p.territoire_id, t);
  }
  if (parId.size === 0 && c.plan.latitude != null && c.plan.longitude != null) {
    parId.set(c.plan.territoire_id, { id: c.plan.territoire_id, nom: c.plan.territoire, pos: [c.plan.latitude, c.plan.longitude], modules: [], deces: 0, blesses: 0 });
  }
  return [...parId.values()].sort((a, b) => b.deces - a.deces || b.blesses - a.blesses);
}

/** Onglet « Niveau supérieur » du suivi d'un plan : l'autorité du plan (ce qui part en son nom) et l'autorité
 *  destinataire (le wali pour un plan communal, le ministre pour un plan de wilaya). */
export function voitNiveauSuperieur(user: User, plan: { niveau: string }): boolean {
  const role = roleDeCrise(user);
  if (plan.niveau === "commune") return role === "president_apc" || role === "wali";
  if (plan.niveau === "wilaya") return role === "wali" || role === "ministre";
  return false;
}
