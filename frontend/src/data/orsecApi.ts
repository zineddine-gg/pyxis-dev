// Accès à l'API de la chaîne ORSEC : référentiel, interventions, plans, demandes, appels, notifications,
// administration. Une fonction par endpoint ; aucun écran n'appelle fetch directement.

import type {
  AgentModule,
  AlerteTerritoire,
  Appel,
  AuteurSignalement,
  DossierFauxSignalements,
  MotifBannissement,
  Cloture,
  Demande,
  DemandeRenforts,
  Effectifs,
  EntreeJournal,
  EtatAffectation,
  EtatMission,
  EtatMoyen,
  Intervention,
  LigneHistorique,
  Module,
  MotifRejetRenfort,
  Moyen,
  NiveauAlerte,
  Notification,
  OptionsRenfort,
  Organisme,
  Parametres,
  Phase,
  Plan,
  Referentiel,
  RenfortRecu,
  Situation,
  SituationPublique,
  TableauSituation,
  Tache,
  Territoire,
  TypeCatastrophe,
  TypeMoyen,
  Voisinage,
  GravitePlan,
  MotifGravite,
} from "../domain/orsec";
import type { EvacuationIn } from "../domain/evacuation";
import { request } from "./http";

const post = <T>(path: string, json: unknown = {}) => request<T>(path, { method: "POST", json });
const patch = <T>(path: string, json: unknown) => request<T>(path, { method: "PATCH", json });

export const referentielApi = {
  get: () => request<Referentiel>("/api/referentiel"),
  territoires: (type?: string, parent_id?: number) =>
    request<Territoire[]>("/api/territoires", { query: { type, parent_id } }),
  organismes: (module_id?: number) => request<Organisme[]>("/api/organismes", { query: { module_id } }),
};

export const interventionsApi = {
  list: (actives = false) => request<Intervention[]>("/api/interventions", { query: { actives: actives || undefined } }),
  get: (id: number) => request<Intervention>(`/api/interventions/${id}`),
  launch: (signalement_id: number, agents: number[]) => post<Intervention>("/api/interventions", { signalement_id, agents }),
  assign: (id: number, agents: number[]) => post<Intervention>(`/api/interventions/${id}/agents`, { agents }),
  renfortOptions: (id: number) => request<OptionsRenfort>(`/api/interventions/${id}/renforts/options`),
  askRenforts: (id: number, demande: DemandeRenforts) => post<Intervention>(`/api/interventions/${id}/renforts`, demande),
  renfortsRecus: () => request<RenfortRecu[]>("/api/demandes-renfort/recus"),
  acceptRenfort: (id: number, agents: number[]) => post<RenfortRecu>(`/api/demandes-renfort/${id}/accepter`, { agents }),
  refuseRenfort: (id: number, motif: string) => post<RenfortRecu>(`/api/demandes-renfort/${id}/refuser`, { motif }),
  /** L1 : demandes du PCO qui attendent la validation de ce PCF (module demandeur, même territoire). */
  renfortsAValider: () => request<RenfortRecu[]>("/api/demandes-renfort/a-valider"),
  validateRenfort: (id: number) => post<RenfortRecu>(`/api/demandes-renfort/${id}/valider`, {}),
  rejectRenfort: (id: number, motif_code: MotifRejetRenfort, precision: string) =>
    post<RenfortRecu>(`/api/demandes-renfort/${id}/rejeter`, { motif_code, precision }),
  outOfControl: (id: number, motif: string) =>
    post<{ intervention: Intervention; demande: Demande | null; pcf: string[] }>(`/api/interventions/${id}/hors-controle`, { motif }),
  requestEscalation: (id: number, motif: string) => post<Intervention>(`/api/interventions/${id}/escalade`, { motif }),
  requestPlan: (id: number, motif: string) =>
    post<{ intervention: Intervention; demande: Demande }>(`/api/interventions/${id}/demande-plan`, { motif }),
  close: (id: number, cloture?: Cloture) => post<Intervention>(`/api/interventions/${id}/cloturer`, cloture),
  moduleAgents: () => request<AgentModule[]>("/api/module/agents"),
};

/**
 * Joint à chaque action de l'agent : identifiant unique ; pour une action faite hors ligne, son heure et l'heure de
 * l'envoi selon le téléphone (le serveur corrige ainsi le décalage de son horloge).
 */
export type EnvoiAgent = { action_id?: string; fait_le?: string; envoye_le?: string };

/** Écrans de l'agent : au-delà de ce délai, le serveur est jugé injoignable et l'action part en file. */
export const DELAI_AGENT = 10_000;

export const agentApi = {
  tasks: () => request<Tache[]>("/api/agents/moi/taches", { timeoutMs: DELAI_AGENT }),
  updateTask: (id: number, changes: { etat?: EtatAffectation; compte_rendu?: string } & EnvoiAgent) =>
    request<Tache>(`/api/affectations/${id}`, { method: "PATCH", json: changes, timeoutMs: DELAI_AGENT }),
  updateMission: (id: number, etat: EtatMission, envoi: EnvoiAgent = {}) =>
    request<Tache>(`/api/missions-renfort/${id}`, { method: "PATCH", json: { etat, ...envoi }, timeoutMs: DELAI_AGENT }),
  alertPco: (id: number, niveau: NiveauAlerte, message: string, envoi: EnvoiAgent = {}) =>
    request<Tache>(`/api/affectations/${id}/alerte`, { method: "POST", json: { niveau, message, ...envoi }, timeoutMs: DELAI_AGENT }),
  calls: () => request<Appel[]>("/api/agents/moi/appels", { timeoutMs: DELAI_AGENT }),
  confirmCall: (id: number, envoi: EnvoiAgent = {}) =>
    request<Appel>(`/api/participations/${id}/confirmer`, { method: "POST", json: envoi, timeoutMs: DELAI_AGENT }),
  declineCall: (id: number, envoi: EnvoiAgent = {}) =>
    request<Appel>(`/api/participations/${id}/indisponible`, { method: "POST", json: envoi, timeoutMs: DELAI_AGENT }),
};

export const plansApi = {
  list: (etat?: "declenche" | "leve") => request<Plan[]>("/api/plans", { query: { etat } }),
  actifs: () => request<Plan[]>("/api/plans/actifs"),
  get: (id: number) => request<Plan>(`/api/plans/${id}`),
  /** L3 : `evacuation` : zone d'évacuation décidée au déclenchement (types C1, C2, C4, C5, C6, C9). */
  trigger: (type_code: string, motif: string, exercice: boolean, gravite?: GravitePlan, evacuation?: EvacuationIn | null) =>
    post<Plan>("/api/plans", { type_code, motif, exercice, gravite: gravite ?? null, evacuation: evacuation ?? null }),
  /** L1 : l'autorité (ou son représentant) change la gravité du plan : motif prédéfini, précision facultative. */
  gravite: (id: number, gravite: GravitePlan, motif_code: MotifGravite, precision = "") =>
    post<Plan>(`/api/plans/${id}/gravite`, { gravite, motif_code, precision }),
  phase: (id: number, phase: Phase) => post<Plan>(`/api/plans/${id}/phase`, { phase }),
  lift: (id: number, motif: string) => post<Plan>(`/api/plans/${id}/lever`, { motif }),
  staffing: (id: number) => request<Effectifs>(`/api/plans/${id}/effectifs`),
  tableauSituation: (id: number) => request<TableauSituation>(`/api/plans/${id}/tableau-situation`),
  alertes: () => request<AlerteTerritoire[]>("/api/alertes-territoires"),
  situation: () => request<Situation>("/api/situation"),
  publique: () => request<SituationPublique>("/api/situation/publique"),
};

export const demandesApi = {
  list: (etat?: Demande["etat"]) => request<Demande[]>("/api/demandes", { query: { etat } }),
  get: (id: number) => request<Demande>(`/api/demandes/${id}`),
  /** Le président de l'APC demande le plan de wilaya ; le wali demande le plan national. */
  requestUpper: (motif: string, type_code?: string) => post<Demande>("/api/demandes", { motif, type_code }),
  /** L3 : `evacuation` : zone d'évacuation décidée en acceptant la demande (types C1, C2, C4, C5, C6, C9). */
  process: (id: number, accepter: boolean, motif?: string, gravite?: GravitePlan, evacuation?: EvacuationIn | null) =>
    post<{ demande: Demande; plan: Plan | null }>(`/api/demandes/${id}/traiter`, {
      accepter, motif: motif || null, gravite: gravite ?? null, evacuation: evacuation ?? null,
    }),
};

export const notificationsApi = {
  list: (non_lues = false) => request<Notification[]>("/api/notifications", { query: { non_lues: non_lues || undefined } }),
  count: () => request<{ non_lues: number }>("/api/notifications/compteur"),
  markRead: (id: number) => post<Notification>(`/api/notifications/${id}/lu`),
  markAllRead: () => post<{ non_lues: number }>("/api/notifications/lues"),
};

export const adminApi = {
  createTerritoire: (input: { nom: string; code?: string; type: string; parent_id?: number | null; latitude?: number | null; longitude?: number | null }) =>
    post<Territoire>("/api/territoires", input),
  updateTerritoire: (id: number, changes: Partial<Pick<Territoire, "nom" | "code" | "latitude" | "longitude">>) =>
    patch<Territoire>(`/api/territoires/${id}`, changes),
  voisinages: () => request<Voisinage[]>("/api/admin/voisinages"),
  addVoisinage: (territoire_a_id: number, territoire_b_id: number) =>
    post<Voisinage>("/api/admin/voisinages", { territoire_a_id, territoire_b_id }),
  removeVoisinage: (id: number) => request<void>(`/api/admin/voisinages/${id}`, { method: "DELETE" }),
  modules: () => request<Module[]>("/api/admin/modules"),
  updateModule: (id: number, changes: { nom?: string; nom_arabe?: string }) => patch<Module>(`/api/admin/modules/${id}`, changes),
  createOrganisme: (input: { nom: string; sigle: string; module_id: number }) => post<Organisme>("/api/organismes", input),
  updateOrganisme: (id: number, changes: Partial<Pick<Organisme, "nom" | "sigle" | "module_id" | "actif">>) =>
    patch<Organisme>(`/api/organismes/${id}`, changes),
  types: () => request<TypeCatastrophe[]>("/api/admin/types"),
  updateType: (code: string, changes: { libelle?: string; consignes?: string }) =>
    patch<TypeCatastrophe>(`/api/admin/types/${code}`, changes),
  parametres: () => request<Parametres>("/api/admin/parametres"),
  updateParametres: (changes: Partial<Parametres>) => patch<Parametres>("/api/admin/parametres", changes),
  journal: (filters: { action?: string; objet_type?: string } = {}) => request<EntreeJournal[]>("/api/journal", { query: filters }),
  /** Signalements de la wilaya de l'administrateur, avec leurs auteurs. */
  historique: (statut?: string) => request<LigneHistorique[]>("/api/admin/signalements", { query: { statut } }),
  fauxSignalements: () => request<DossierFauxSignalements[]>("/api/admin/signalements/a-traiter"),
  ignorerFaux: (userId: number) => post<AuteurSignalement>(`/api/admin/signalements/auteurs/${userId}/ignorer`),
  bannir: (userId: number, motif: MotifBannissement, precision: string) =>
    post<AuteurSignalement>(`/api/admin/signalements/auteurs/${userId}/bannir`, { motif, precision }),
  reactiver: (userId: number) => post<AuteurSignalement>(`/api/admin/signalements/auteurs/${userId}/reactiver`),
};

export const moyensApi = {
  list: (etat?: EtatMoyen) => request<Moyen[]>("/api/moyens", { query: { etat }, timeoutMs: 15_000 }),
  create: (input: { designation: string; type: TypeMoyen; etat?: EtatMoyen; quantite?: number }) => post<Moyen>("/api/moyens", input),
  update: (id: number, changes: { designation?: string; etat?: EtatMoyen }) => patch<Moyen>(`/api/moyens/${id}`, changes),
  /** L4 (tâche C) : date du contrôle (vide : aujourd'hui) et état constaté. */
  controler: (id: number, input: { controle_le?: string; etat?: EtatMoyen }) => post<Moyen>(`/api/moyens/${id}/controle`, input),
};
