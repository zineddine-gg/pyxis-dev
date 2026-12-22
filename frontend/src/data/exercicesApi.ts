// L6 : accès à l'API du programme des exercices (décret 19-59, art. 47) et des bulletins de veille (art. 21).

import type {
  AvisPc, Bulletin, BulletinIn, ChoixVeille, Exercice, MotifAnnulation, MotifInterruption, MotifLeveeVeille, RapportExercice,
  RapportExerciceResume, SansExercice, SignalementExercice, SignalementExerciceIn,
} from "../domain/exercices";
import type { Bilan, Constat, NoteDeMonModule } from "../domain/noteExercice";
import type { ScenarioExercice } from "../domain/scenarioExercice";
import { ApiError, download, request } from "./http";

export const exercicesApi = {
  /** Autorité et secrétaire général : les exercices de leur territoire (et des communes de la wilaya). */
  liste: (annee?: number) => request<Exercice[]>(`/api/exercices${annee ? `?annee=${annee}` : ""}`),
  programmer: (date_prevue: string, type_code: string) =>
    request<Exercice>("/api/exercices", { method: "POST", json: { date_prevue, type_code } }),
  annuler: (id: number, motif: MotifAnnulation, precision: string) =>
    request<Exercice>(`/api/exercices/${id}/annuler`, { method: "POST", json: { motif, precision } }),
  /** PCF de la Protection civile (module 1) du territoire : avis sur l'exercice (art. 47). */
  avis: (id: number, avis: AvisPc, precision: string) =>
    request<Exercice>(`/api/exercices/${id}/avis`, { method: "POST", json: { avis, precision } }),
  /** L'autorité redemande l'avis de la Protection civile tant qu'il manque. */
  relancerAvis: (id: number) => request<Exercice>(`/api/exercices/${id}/avis/relancer`, { method: "POST", json: {} }),
  /** L'autorité arrête l'exercice au programme, après l'avis de la Protection civile. */
  arreter: (id: number) => request<Exercice>(`/api/exercices/${id}/arreter`, { method: "POST", json: {} }),
  /** Lot 1 : le pilote lance l'exercice (sans plan) à partir de la date prévue (exercice arrêté). */
  lancer: (id: number) => request<Exercice>(`/api/exercices/${id}/lancer`, { method: "POST", json: {} }),
  /** Lot 1 : le pilote envoie un signalement d'exercice, routé à la Protection civile comme un vrai. */
  signaler: (id: number, data: SignalementExerciceIn) =>
    request<SignalementExercice>(`/api/exercices/${id}/signalements`, { method: "POST", json: data }),
  signalements: (id: number) => request<SignalementExercice[]>(`/api/exercices/${id}/signalements`),
  /** Lot 1 : le pilote termine l'exercice (après la levée du plan d'exercice). */
  terminer: (id: number) => request<Exercice>(`/api/exercices/${id}/terminer`, { method: "POST", json: {} }),
  interrompre: (id: number, motif: MotifInterruption, precision: string) =>
    request<Exercice>(`/api/exercices/${id}/interrompre`, { method: "POST", json: { motif, precision } }),
  /** Suite 13, tâche 102 : rapport de chaque exercice fini (art. 48), communes sans exercice (art. 47). */
  rapports: () => request<RapportExerciceResume[]>("/api/exercices/rapports"),
  rapport: (id: number) => request<RapportExercice>(`/api/exercices/${id}/rapport`),
  rapportPdf: (id: number, reference: string) => download(`/api/exercices/${id}/rapport/pdf`, `${reference}.pdf`),
  sansExercice: (annee: number) => request<SansExercice>(`/api/exercices/communes-sans-exercice?annee=${annee}`),
  /** Suite 9, tâche 65 : bilan d'un exercice terminé (tout, ou la note de son module pour un PCF ou un PCO). */
  bilan: (id: number) => request<Bilan>(`/api/exercices/${id}/bilan`),
  recalculer: (id: number) => request<Bilan>(`/api/exercices/${id}/bilan/recalculer`, { method: "POST", json: {} }),
  constats: (id: number) => request<Constat[]>(`/api/exercices/${id}/constats`),
  constater: (id: number, code: string, fait: boolean) =>
    request<Constat[]>(`/api/exercices/${id}/constats`, { method: "POST", json: { code, fait } }),
  mesNotes: () => request<NoteDeMonModule[]>("/api/exercices/notes/miennes"),
  /** Suite 9, tâche 68 : scénario de l'exercice (pilote seulement) ; null s'il n'y en a pas encore. */
  scenario: (id: number) => request<ScenarioExercice>(`/api/exercices/${id}/scenario`).catch((e: unknown) => {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }),
  genererScenario: (id: number, langue: string) =>
    request<ScenarioExercice>(`/api/exercices/${id}/scenario`, { method: "POST", json: { langue } }),
  validerScenario: (id: number, approuver: boolean, commune_id: number | null) =>
    request<ScenarioExercice>(`/api/exercices/${id}/scenario/valider`, { method: "POST", json: { approuver, commune_id } }),
  demarrer: (id: number) => request<ScenarioExercice>(`/api/exercices/${id}/demarrer`, { method: "POST", json: {} }),
};

export const veilleApi = {
  liste: (enCours = false) => request<Bulletin[]>(`/api/veille/bulletins${enCours ? "?en_cours=true" : ""}`),
  choix: () => request<ChoixVeille>("/api/veille/choix"),
  emettre: (data: BulletinIn) => request<Bulletin>("/api/veille/bulletins", { method: "POST", json: data }),
  lever: (id: number, motif: MotifLeveeVeille, precision: string) =>
    request<Bulletin>(`/api/veille/bulletins/${id}/lever`, { method: "POST", json: { motif, precision } }),
};
