// Suite 9, tâche 66 : préparation des modules mobilisés et demandes précises de la Protection civile à un module.
// Miroir de backend/app/modules/demandes_pc (models.py, schemas.py). Le serveur reste juge des droits : les listes
// ci-dessous servent à proposer des puces, jamais du texte libre seul. Tout est un choix de l'application.

import type { ModuleRef } from "./coordinationSecurite";

/** Mêmes bornes que le serveur (demandes_pc/models.py). */
export const PRECISION_DPC_MAX = 500;
export const AGENTS_DPC_MAX = 50;

export const ETATS_PREPARATION = ["pret", "pas_pret"] as const;
export type EtatPreparation = (typeof ETATS_PREPARATION)[number];

export const MOTIFS_PAS_PRET = [
  "agents_insuffisants",
  "agents_en_route",
  "vehicules_indisponibles",
  "materiel_manquant",
  "acces_coupe",
  "autre",
] as const;
export type MotifPasPret = (typeof MOTIFS_PAS_PRET)[number];

export const MOTIFS_REFUS_DEMANDE_PC = ["deja_demandee", "plus_necessaire", "autre_module", "autre"] as const;
export type MotifRefusDemandePc = (typeof MOTIFS_REFUS_DEMANDE_PC)[number];

export const MOTIFS_IMPOSSIBLE = [
  "aucun_agent_disponible",
  "moyens_indisponibles",
  "acces_impossible",
  "danger_agents",
  "hors_attributions",
  "autre",
] as const;
export type MotifImpossible = (typeof MOTIFS_IMPOSSIBLE)[number];

export const MOTIFS_ANNULATION_DPC = ["plus_necessaire", "faite_autrement", "erreur_saisie", "autre"] as const;
export type MotifAnnulationDpc = (typeof MOTIFS_ANNULATION_DPC)[number];

export const ETATS_DEMANDE_PC = [
  "a_valider",
  "transmise",
  "en_cours",
  "faite",
  "impossible",
  "refusee",
  "annulee",
] as const;
export type EtatDemandePc = (typeof ETATS_DEMANDE_PC)[number];

export type AgentPreparation = { id: number; nom_complet: string; disponible: boolean; occupe: boolean };

export type DeclarationPreparation = {
  etat: EtatPreparation;
  motif_code: MotifPasPret | null;
  motif: string;
  precision: string;
  fonction: string;
  declare_le: string | null;
  exercice: boolean;
};

export type PreparationModule = {
  module: ModuleRef;
  agents_total: number;
  agents_disponibles: number;
  /** Noms : seulement pour le PCF du module (null pour les autres lecteurs). */
  agents: AgentPreparation[] | null;
  vehicules_prets: number;
  moyens_prets: number;
  declaration: DeclarationPreparation | null;
};

export type PreparationPlan = {
  plan_id: number;
  actif: boolean;
  exercice: boolean;
  peut_declarer: boolean;
  modules: PreparationModule[];
};

export type ActionPossible = { code: string; fr: string; ar: string };
export type ModuleDemandable = { module: ModuleRef; actions: ActionPossible[] };

export type DemandePc = {
  id: number;
  reference: string;
  module: ModuleRef;
  action_code: string;
  action_fr: string;
  action_ar: string;
  intervention_id: number | null;
  precision: string;
  etat: EtatDemandePc;
  exercice: boolean;
  demandeur_fonction: string;
  cree_le: string | null;
  transmise_le: string | null;
  engagee_le: string | null;
  termine_le: string | null;
  nb_agents: number;
  motif_code: string | null;
  motif_precision: string;
  peut_transmettre: boolean;
  peut_refuser: boolean;
  peut_engager: boolean;
  peut_rendre_compte: boolean;
  peut_annuler: boolean;
};

export type DemandesPcPlan = {
  plan_id: number;
  actif: boolean;
  exercice: boolean;
  peut_demander: boolean;
  modules: ModuleDemandable[];
  demandes: DemandePc[];
};

export type DemandePcIn = { module: number; action_code: string; intervention_id?: number | null; precision: string };

/** Une demande ouverte attend encore une suite (même liste que le serveur : OUVERTES). */
export const demandeOuverte = (d: Pick<DemandePc, "etat">) =>
  d.etat === "a_valider" || d.etat === "transmise" || d.etat === "en_cours";

/** Couleur du badge d'état. */
export function tonDemandePc(etat: EtatDemandePc): "warning" | "info" | "success" | "danger" | "neutral" {
  switch (etat) {
    case "a_valider":
      return "warning";
    case "transmise":
    case "en_cours":
      return "info";
    case "faite":
      return "success";
    case "impossible":
    case "refusee":
      return "danger";
    default:
      return "neutral";
  }
}

/** « Pas prêt » exige un motif ; « autre » exige une précision (même règle que le serveur, texte_motif). */
export function erreurPreparation(etat: EtatPreparation | "", motif: string, precision: string): "etat" | "motif" | "preciser" | null {
  if (!etat) return "etat";
  if (etat === "pret") return null;
  if (!motif) return "motif";
  if (motif === "autre" && !precision.trim()) return "preciser";
  return null;
}
