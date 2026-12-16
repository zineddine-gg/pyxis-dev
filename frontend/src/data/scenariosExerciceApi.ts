// Client API pour les scénarios d'exercice IA (IA1 / art. 47 décret 19-59, lié à L6 EQ02-455).
import { request } from "./http";

export type EtapeDeroule = {
  horaire: string;
  phase: string;
  evenement: string;
  modules_impliques: string[];
  actions_a_jouer: string[];
  resultat_attendu: string;
};

export type ScenarioExerciceContenu = {
  titre?: string;
  mention_exercice?: string;
  est_exercice?: boolean;
  objectif_pedagogique?: string;
  contexte_initial?: string;
  deroule_minute?: EtapeDeroule[];
  resultats_attendus_globaux?: string[];
  sources?: string[];
};

export type ScenarioExercice = {
  id: number;
  titre: string;
  type_risque: string;
  territoire: string;
  niveau: "commune" | "wilaya";
  duree_heures: number;
  langue: "fr" | "ar";
  est_exercice: boolean;
  mention_exercice: string;
  statut: "brouillon" | "valide" | "rejete";
  contenu: ScenarioExerciceContenu;
  sources: string[];
  cree_par: string;
  cree_le: string;
  valide_par: string | null;
  valide_le: string | null;
  commentaire_validation: string | null;
};

export type GenererScenarioExerciceIn = {
  type_risque: string;
  territoire: string;
  niveau: "commune" | "wilaya";
  duree_heures: number;
  langue: "fr" | "ar";
};

// ------------------------------------------------------------------ IA4 : Simulation d'entraînement

export type ReponseSimulation = {
  id: number;
  auteur: string;
  module_code: string;
  action_realisee: string;
  repondu_le: string;
  delai_reponse_minutes: number;
};

export type EvenementSimulation = {
  id: number;
  ordre: number;
  horaire: string;
  delai_minutes: number;
  phase: string;
  evenement: string;
  modules_attendus: string[];
  actions_a_jouer: string[];
  resultat_attendu: string;
  heure_prevue: string;
  statut: "programme" | "envoye";
  envoye_le: string | null;
  reponses: ReponseSimulation[];
};

export type DetailEtapeBilan = {
  horaire: string;
  phase: string;
  nb_reponses: number;
  delai_moyen_minutes: number | null;
  modules_repondus: string[];
  modules_manquants: string[];
  appreciation: string;
};

export type BilanSimulation = {
  est_exercice: boolean;
  mention_exercice: string;
  notifications_reelles_envoyees: number;
  note_sur_20: number;
  appreciation_globale: string;
  delai_moyen_minutes: number | null;
  taux_participation_modules_pct: number;
  modules_oublies: string[];
  etapes_manquees: string[];
  points_forts: string[];
  ce_qui_a_manque: string[];
  recommandations: string[];
  synthese: string;
  details_etapes: DetailEtapeBilan[];
  sources: string[];
};

export type SimulationExercice = {
  id: number;
  reference: string;
  scenario_id: number;
  scenario_titre: string;
  type_risque: string;
  territoire: string;
  sources: string[];
  plan_id: number | null;
  plan_reference: string | null;
  est_exercice: boolean;
  mention_exercice: string;
  statut: "en_cours" | "terminee";
  vitesse: "demo" | "accelere" | "temps_reel";
  notifications_reelles_envoyees: number;
  lancee_par: string;
  lancee_le: string;
  cloturee_par: string | null;
  cloturee_le: string | null;
  evenements: EvenementSimulation[];
  bilan_ia: BilanSimulation | null;
};

export const scenariosExerciceApi = {
  list: (params?: { type_risque?: string; statut?: string }) =>
    request<ScenarioExercice[]>("/api/scenarios-exercice", { query: params }),
  get: (id: number) => request<ScenarioExercice>(`/api/scenarios-exercice/${id}`),
  generer: (body: GenererScenarioExerciceIn) =>
    request<ScenarioExercice>("/api/scenarios-exercice/generer", { method: "POST", json: body }),
  valider: (id: number, approuver: boolean, commentaire?: string) =>
    request<ScenarioExercice>(`/api/scenarios-exercice/${id}/valider`, {
      method: "POST",
      json: { approuver, commentaire: commentaire || null },
    }),
  supprimer: (id: number) =>
    request<{ deleted: boolean; id: number }>(`/api/scenarios-exercice/${id}`, { method: "DELETE" }),
  // IA4 : Simulations d'entraînement
  listerSimulations: () => request<SimulationExercice[]>("/api/scenarios-exercice/simulations"),
  detailSimulation: (simId: number) => request<SimulationExercice>(`/api/scenarios-exercice/simulations/${simId}`),
  lancerSimulation: (scenarioId: number, body: { plan_id?: number | null; vitesse: "demo" | "accelere" | "temps_reel" }) =>
    request<SimulationExercice>(`/api/scenarios-exercice/${scenarioId}/simuler`, { method: "POST", json: body }),
  injecterSuivant: (simId: number) =>
    request<SimulationExercice>(`/api/scenarios-exercice/simulations/${simId}/injecter-suivant`, { method: "POST" }),
  repondreSimulation: (simId: number, evenementId: number, body: { module_code: string; action_realisee: string }) =>
    request<SimulationExercice>(`/api/scenarios-exercice/simulations/${simId}/evenements/${evenementId}/repondre`, {
      method: "POST",
      json: body,
    }),
  cloturerSimulation: (simId: number) =>
    request<SimulationExercice>(`/api/scenarios-exercice/simulations/${simId}/cloturer`, { method: "POST" }),
};
