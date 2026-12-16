// Suite 7, tâche 50 : proposition de moyens au PCO (agents, tâches, renforts). L'IA conseille, le PCO décide.
export type Libelle = { code: string; fr: string; ar: string };

export type AgentPropose = { agent_id: number; nom: string; distance_km: number | null };
export type TacheProposee = { code: string; priorite: number };
export type MoyenPropose = { type: string; quantite: number };
export type RenfortPropose = {
  module_id: number;
  module_numero: number;
  module_nom: string;
  module_nom_ar: string;
  agents: number;
  moyens: MoyenPropose[];
  missions: { code: string; texte: string }[];
};

export type PropositionMoyens = {
  id: number;
  signalement_id: number;
  statut: "proposee" | "insuffisante" | "validee";
  mode: "ia" | "regles";
  repli: string | null;
  exercice: boolean;
  agents: AgentPropose[];
  taches: TacheProposee[];
  renforts: RenfortPropose[];
  retirees: { partie: string; motif: string }[];
  manques: string[];
  agents_libres: AgentPropose[];
  cree_le: string;
  valide_le: string | null;
  resultat: { intervention_id?: number; renforts?: { module_numero: number; etat: string }[] } | null;
  avis: "utile" | "pas_utile" | null;
  avis_motif: string | null;
};

export type ReferentielProposition = {
  taches: Libelle[];
  priorites: Libelle[];
  types_moyen: Libelle[];
  motifs_retrait: Libelle[];
  manques: Libelle[];
  motifs_avis: Record<"utile" | "pas_utile", Libelle[]>;
};

export type ValidationProposition = {
  agents: number[];
  taches: TacheProposee[];
  renforts: { module_id: number; agents: number; moyens: MoyenPropose[] }[];
};

export const AGENTS_PAR_LIGNE_MAX = 50;
export const PRECISION_AVIS_MAX = 500;

/** Libellé dans la langue de l'écran. */
export function libelle(liste: Libelle[] | undefined, code: string, lang: string): string {
  const l = liste?.find((x) => x.code === code);
  return l ? (lang === "ar" ? l.ar : l.fr) : code;
}

/** Retraits du serveur regroupés par motif (« 2 × module inexistant »). */
export function retraitsParMotif(retirees: { motif: string }[]): [string, number][] {
  const comptes = new Map<string, number>();
  for (const r of retirees) comptes.set(r.motif, (comptes.get(r.motif) ?? 0) + 1);
  return [...comptes.entries()];
}
