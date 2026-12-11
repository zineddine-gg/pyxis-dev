// Rappels des comptes rendus et des appels sans réponse (OC-13 C7, D43). Miroir de backend/app/modules/plans
// (rappels.py, schemas.py). Les délais et les messages prédéfinis sont des choix de l'application (aucun texte ne les
// fixe), réglables par l'administrateur pour les délais. Le serveur reste juge des droits : les règles ci-dessous ne
// servent qu'à ne pas montrer un écran ou un bouton qu'il refuserait.

import { roleDeCrise, type User } from "./auth";
import type { PlanRef } from "./orsec";

/* ---------- Comptes rendus en retard (autorité, PCF) ---------- */

export type CompteRenduRetard = {
  compte_rendu_id: number;
  phase: "urgence" | "rehabilitation" | string;
  phase_libelle: string;
  module_numero: number;
  module_nom: string;
  module_nom_arabe?: string;
  /** Titre du PCF qui rédige, au niveau du plan. */
  autorite: string;
  /** Nom du PCF ; null : aucun compte de PCF sur le territoire, personne ne peut le rédiger. */
  pcf: string | null;
  demande_le: string;
  minutes: number;
  /** Délai dépassé : le PCF est rappelé. */
  en_retard: boolean;
  /** Double délai dépassé : l'autorité en reçoit le récapitulatif. */
  signale_autorite: boolean;
  /** Compte rendu du relèvement : rédigé au fil de la phase, dû à la levée seulement (jamais « en retard » avant). */
  au_fil_de_la_phase?: boolean;
  rappels: number;
  dernier_rappel_le: string | null;
};

export type ComptesRendusRetard = {
  plan: PlanRef;
  delai_minutes: number;
  dernier_recapitulatif_le: string | null;
  comptes_rendus: CompteRenduRetard[];
};

/** Autorité du plan (ou d'un niveau supérieur) et PCF des modules mobilisés. */
export function litLesRetards(user: User): boolean {
  return ["president_apc", "wali", "ministre", "directeur_module"].includes(roleDeCrise(user));
}

/* ---------- Agents sans réponse (PCO, PCF) ---------- */

export type AgentSansReponse = {
  participation_id: number;
  agent: string;
  telephone: string | null;
  commune: string | null;
  module_numero: number;
  module_nom: string;
  appele_le: string;
  minutes: number;
  /** Délai dépassé : l'agent a reçu un rappel et le PCO la liste. */
  en_retard: boolean;
  rappel_agent_le: string | null;
  pco_prevenu_le: string | null;
  relance_pco_le: string | null;
  relances_pco: number;
};

export type AgentsSansReponse = {
  plan: PlanRef;
  delai_minutes: number;
  /** Écart minimal entre deux relances du même agent. */
  relance_minutes: number;
  peut_relancer: boolean;
  agents: AgentSansReponse[];
};

/** PCO (ses agents, avec la relance) et PCF (les agents de son module, en lecture). */
export function voitLesAgentsSansReponse(user: User): boolean {
  return ["responsable_module", "directeur_module"].includes(user.role_code) && user.module_numero !== null;
}

/** Messages prédéfinis de la relance (même liste que le serveur) ; « autre » exige une précision dictée. */
export const MESSAGES_RELANCE = ["repondre", "rejoindre", "appeler_pco", "joignable", "autre"] as const;
export type MessageRelance = (typeof MESSAGES_RELANCE)[number];
export const PRECISION_RELANCE_MIN = 5;
export const PRECISION_RELANCE_MAX = 300;

export type RelanceIn = { participation_ids: number[]; message_code: MessageRelance; precision: string };
export type RelanceOut = { relances: number; deja_repondu: number; trop_recents: number };

/** Erreur de saisie de la relance, ou null. */
export function erreurRelance(ids: number[], code: MessageRelance | "", precision: string): "agents" | "message" | "preciser" | null {
  if (ids.length === 0) return "agents";
  if (!code) return "message";
  const n = precision.trim().length;
  if (n > PRECISION_RELANCE_MAX) return "preciser";
  if (code === "autre" && n < PRECISION_RELANCE_MIN) return "preciser";
  return null;
}

/** Relance possible maintenant : pas déjà relancé il y a moins de `ecart` minutes. */
export function relancable(agent: AgentSansReponse, ecart: number, maintenant = Date.now()): boolean {
  if (!agent.relance_pco_le) return true;
  return maintenant - new Date(agent.relance_pco_le).getTime() >= ecart * 60_000;
}

/** « 45 min », « 6 h », « 13 h 05 » (même forme que les messages du serveur). */
export function dureeMinutes(minutes: number): { heures: number; minutes: number } {
  const m = Math.max(0, Math.floor(minutes));
  return { heures: Math.floor(m / 60), minutes: m % 60 };
}
