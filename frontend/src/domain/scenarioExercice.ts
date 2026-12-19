// Suite 9, tâche 68 : scénario de l'exercice, préparé pour l'exercice programmé (type, territoire et modules du
// programme), relu et validé par le pilote ; « Démarrer » envoie le signalement de départ d'exercice, puis les
// événements prévus partent à l'heure (moteur par règles, jamais de conseil). Les joueurs ne voient pas le scénario.

export type NatureInjection = "nouveau_signalement" | "aggravation" | "axe_coupe" | "reseau_coupe";
export type StatutInjection = "prevue" | "injectee" | "annulee" | "echec";

export type EvenementScenario = {
  id: number | null;
  ordre: number;
  phase: "urgence" | "rehabilitation";
  nature: NatureInjection;
  nature_fr: string;
  nature_ar: string;
  minutes: number;
  parametres: { reseau?: string; motif?: string };
  statut: StatutInjection;
  raison: string;
  heure_prevue: string | null;
  injectee_le: string | null;
};

export type ScenarioExercice = {
  exercice_id: number;
  scenario_id: number;
  statut: "brouillon" | "valide" | "rejete";
  source: "ia" | "regles";
  type_code: string;
  modules_cibles: { urgence?: number[]; rehabilitation?: number[] };
  modules_retires: number[];
  etapes_ecartees: number;
  signalement_depart: { commune_id?: number; nombre_personnes?: number };
  resume_ia: { titre?: string; objectif_pedagogique?: string; contexte_initial?: string };
  evenements: EvenementScenario[];
  demarre_le: string | null;
  cree_le: string;
  valide_le: string | null;
};

export function tonInjection(statut: StatutInjection): "info" | "success" | "neutral" | "danger" {
  return statut === "injectee" ? "success" : statut === "echec" ? "danger" : statut === "annulee" ? "neutral" : "info";
}
