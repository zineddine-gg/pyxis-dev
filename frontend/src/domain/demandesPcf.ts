// L4 (EQ02-453, tâche A) : ce que le PCF décide et envoie, et ce que les PCF se disent pendant un plan.
// Décision de l'utilisateur (11/12) : les PCF parlent aux PCF et déploient les agents ; les PCO demandent.
// - Renfort d'un autre module : validé par le PCF du module qui demande, il part au PCF du module demandé, qui envoie
//   ses agents (choisis par leur nom) et ses moyens, ou refuse avec un motif prédéfini.
// - Demande interne : le PCO demande à son PCF un nombre d'agents et des moyens de l'inventaire de son module ; le PCF
//   choisit les agents par leur nom, ajuste les quantités et envoie, ou refuse.
// - Messages entre PCF : un fil par plan déclenché (phrase prédéfinie, précision dictée).
// Listes prédéfinies : choix de l'application (mêmes codes que le serveur, demandes_pcf/models.py).

import type { AgentRef, ModuleRef, SignalementResume } from "./orsec";

/** Motifs prédéfinis du PCO qui demande des agents et des moyens à son PCF ; « autre » exige une précision. */
export const MOTIFS_DEMANDE_INTERNE = [
  "effectifs_insuffisants",
  "extension_sinistre",
  "releve",
  "materiel_manquant",
  "nouvelle_mission",
  "autre",
] as const;
export type MotifDemandeInterne = (typeof MOTIFS_DEMANDE_INTERNE)[number];

/** Motifs prédéfinis du PCF qui refuse (demande interne ou renfort d'un autre module) ; « autre » exige une précision. */
export const MOTIFS_REFUS_PCF = [
  "aucun_agent_disponible",
  "moyens_engages_ailleurs",
  "hors_attributions",
  "delai_trop_long",
  "situation_maitrisee",
  "autre",
] as const;
export type MotifRefusPcf = (typeof MOTIFS_REFUS_PCF)[number];

/** Phrases prédéfinies des messages entre PCF ; « autre » exige une précision. */
export const PHRASES_MESSAGE_PCF = [
  "point_moyens",
  "besoin_appui",
  "agents_disponibles",
  "coordination_terrain",
  "releve_equipes",
  "bien_recu",
  "autre",
] as const;
export type PhraseMessagePcf = (typeof PHRASES_MESSAGE_PCF)[number];

/** Suite, tâche 8 : motifs prédéfinis des décisions d'un PCF (choix de l'application) ; « autre » exige une précision. */
export const MOTIFS_DECISION_PCF = [
  "engager_agents",
  "redeployer_moyens",
  "demander_renfort",
  "suspendre_action",
  "reprendre_action",
  "relever_equipes",
  "coordonner_modules",
  "autre",
] as const;
export type MotifDecisionPcf = (typeof MOTIFS_DECISION_PCF)[number];

/** Mêmes bornes que le serveur. */
export const NB_AGENTS_MAX = 100;
export const PRECISION_PCF_MAX = 500;
export const QUANTITE_MAX = 9999;

export type EtatDemandeInterne = "a_traiter" | "servie" | "refusee" | "annulee";
export const ETATS_DEMANDE_INTERNE: EtatDemandeInterne[] = ["a_traiter", "servie", "refusee", "annulee"];

/** Moyen demandé ou envoyé (désignation recopiée : la ligne reste lisible si l'inventaire change). */
export type LigneMoyenPcf = {
  moyen_id: number | null;
  libelle: string;
  type: string;
  quantite_demandee: number | null;
  quantite_envoyee: number | null;
};

export type DemandeInterne = {
  id: number;
  reference: string;
  intervention_id: number;
  module: ModuleRef;
  etat: EtatDemandeInterne;
  cree_le: string;
  urgence: "immediat" | "des_que_possible";
  nb_agents: number;
  motif_code: MotifDemandeInterne;
  motif: string;
  demandeur: AgentRef;
  lignes: LigneMoyenPcf[];
  traite_par: AgentRef | null;
  traite_le: string | null;
  agents_envoyes: AgentRef[];
  refus_code: MotifRefusPcf | null;
  motif_refus: string | null;
  relances: number;
};

/** Vue du PCF : le signalement et l'intervention en plus. */
export type DemandeInterneRecue = DemandeInterne & {
  signalement: SignalementResume;
  intervention_reference: string;
  responsable: AgentRef;
};

export type MoyenInventaire = { id: number; designation: string; type: string; quantite: number; etat: string; commune: string };

/** Agent du module du PCF : `occupe` = déjà en mission (un agent n'a qu'une mission à la fois). */
export type AgentChoix = {
  id: number;
  nom_complet: string;
  telephone: string | null;
  commune: string | null;
  disponible: boolean;
  occupe: boolean;
  /** Relecture des lots 0-1 : déjà sur une mission réelle (seul compteur regardé pour un renfort réel). */
  occupe_reel?: boolean;
};

export type RessourcesPcf = { agents: AgentChoix[]; moyens: MoyenInventaire[] };

export type OptionsDemandeInterne = { pcf: AgentRef[]; moyens: MoyenInventaire[]; en_attente: DemandeInterne | null };

export type MoyenChoisi = { moyen_id: number; quantite: number };

export type DemandeInterneIn = {
  nb_agents: number;
  moyens: MoyenChoisi[];
  motif_code: MotifDemandeInterne;
  precision: string;
  urgence: "immediat" | "des_que_possible";
};

export type MessagePcf = {
  id: number;
  cree_le: string;
  module: ModuleRef;
  territoire: string | null;
  auteur: string;
  phrase_code: PhraseMessagePcf;
  phrase: string;
  precision: string;
  exercice: boolean;
  de_moi: boolean;
};

export type FilPcf = { plan_id: number; actif: boolean; exercice: boolean; peut_ecrire: boolean; messages: MessagePcf[] };

/** Suite, tâche 8 : une décision d'un PCF (modules concernés par leur numéro). */
export type DecisionPcf = {
  id: number;
  cree_le: string;
  module: ModuleRef;
  territoire: string | null;
  auteur: string;
  motif_code: MotifDecisionPcf;
  motif: string;
  precision: string;
  modules: number[];
  exercice: boolean;
  de_moi: boolean;
};

export type RegistreDecisionsPcf = {
  plan_id: number;
  actif: boolean;
  exercice: boolean;
  peut_decider: boolean;
  modules_possibles: ModuleRef[];
  decisions: DecisionPcf[];
};

/** Un moyen peut être choisi : recensé, pas indisponible (même règle que le serveur). */
export const moyenChoisissable = (m: MoyenInventaire) => m.etat !== "indisponible";

/** Quantité entière de 1 à la quantité recensée. */
export const quantiteOk = (q: number, m: MoyenInventaire) => Number.isInteger(q) && q >= 1 && q <= Math.max(1, m.quantite);

/** Occupé pour la cible : toute mission pour un exercice, une mission réelle seulement pour le réel (règle du 14/12). */
export const agentOccupe = (a: AgentChoix, exercice = true) => (exercice ? a.occupe : (a.occupe_reel ?? a.occupe));

/** Un agent peut être envoyé : disponible et sans autre mission ouverte (du réel, si la cible est réelle). */
export const agentEnvoyable = (a: AgentChoix, exercice = true) => a.disponible && !agentOccupe(a, exercice);

/** La demande du PCO : un nombre d'agents ou au moins un moyen. */
export const demandeComplete = (nb: number, moyens: MoyenChoisi[]) => nb > 0 || moyens.length > 0;

/** « 2 × Motopompe, 1 × Barrières » : quantités demandées ou envoyées. */
export function resumeMoyens(lignes: LigneMoyenPcf[], envoyes: boolean): string {
  return lignes
    .map((l) => [envoyes ? l.quantite_envoyee : l.quantite_demandee, l.libelle] as const)
    .filter(([q]) => !!q)
    .map(([q, libelle]) => `${q} × ${libelle}`)
    .join(", ");
}
