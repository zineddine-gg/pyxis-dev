// Accès à l'API du sprint 3 : rapports de levée, rédaction du plan ORSEC, numéros d'urgence, dictée vocale.

import type { User } from "../domain/auth";
import type {
  ChampCompteRendu,
  CompteModule,
  CompteRendu,
  Controle,
  DemandeComptes,
  PersonneACreer,
  VerificationComptes,
  EtatDictee,
  Fiche,
  FicheResume,
  ImportCsv,
  MoyenFiche,
  Personne,
  PlanOrsec,
  Rapport,
  RapportResume, DocumentPlan,
  EtatMesureReleve, EvenementHistoriqueSaisi,
  MotifRetraitHistorique, HistoriqueCatastrophes, SuiviReleve, ActeScan, PreparationPlan } from "../domain/redaction";
import type { InondationPublic, PlanInondationRef, ReferentielInondation, SuiviInondation } from "../domain/inondation";
import type { TerritoireGere, ZoneRisque, ZoneRisqueIn } from "../domain/risques";
import { download, request, requestBlob, tokenStore, upload } from "./http";

const post = <T>(path: string, json: unknown = {}) => request<T>(path, { method: "POST", json });

export type BrouillonIaCompteRendu = Record<ChampCompteRendu, string>;

export type SyntheseIaRapport = {
  synthese: string;
  points_cles: string[];
  recommandations: string[];
};

export const rapportsApi = {
  list: () => request<RapportResume[]>("/api/rapports"),
  get: (id: number) => request<Rapport>(`/api/rapports/${id}`),
  /** Suite 13, tâche 103 : date à laquelle l'autorité a transmis le rapport par ses canaux. */
  noterTransmission: (id: number, jour: string) =>
    request<Rapport>(`/api/rapports/${id}/transmission`, { method: "PUT", json: { transmis_le: jour } }),
  pdf: (id: number, reference: string) => download(`/api/rapports/${id}/pdf`, `${reference}.pdf`),
  syntheseIa: (id: number, langue: "fr" | "ar" = "fr") =>
    post<SyntheseIaRapport>(`/api/rapports/${id}/synthese-ia`, { langue }),
};

export const comptesRendusApi = {
  list: () => request<CompteRendu[]>("/api/comptes-rendus"),
  save: (id: number, data: Partial<Record<ChampCompteRendu, string>>) =>
    request<CompteRendu>(`/api/comptes-rendus/${id}`, { method: "PATCH", json: data }),
  remettre: (id: number, data: Partial<Record<ChampCompteRendu, string>>) => post<CompteRendu>(`/api/comptes-rendus/${id}/remettre`, data),
  brouillonIa: (id: number, langue: "fr" | "ar" = "fr") =>
    post<BrouillonIaCompteRendu>(`/api/comptes-rendus/${id}/brouillon-ia`, { langue }),
};

export type FicheChanges = Partial<{
  responsable: Personne;
  suppleants: Personne[];
  membres: Personne[];
  missions: string[];
  missions_releve: string[];
  moyens: MoyenFiche[];
}>;

export const redactionApi = {
  plans: () => request<PlanOrsec[]>("/api/plans-orsec"),
  plan: (id: number) => request<PlanOrsec>(`/api/plans-orsec/${id}`),
  /** OC-10 : `periode` « prochaine » pendant la préparation du prochain semestre (défaut : semestre en cours). */
  ouvrir: (echeance: string | null, periode: "en_cours" | "prochaine" = "en_cours") =>
    post<PlanOrsec>("/api/plans-orsec", { echeance, periode }),
  relancer: (id: number, message: string, moduleIds?: number[]) =>
    post<FicheResume[]>(`/api/plans-orsec/${id}/relancer`, { message, module_ids: moduleIds ?? null }),
  controles: (id: number) => request<Controle[]>(`/api/plans-orsec/${id}/controles`),
  soumettre: (id: number) => post<PlanOrsec>(`/api/plans-orsec/${id}/soumettre`),
  decider: (id: number, approuver: boolean, arrete?: string, motif?: string, deliberation?: { numero: string; date: string }) =>
    post<PlanOrsec>(`/api/plans-orsec/${id}/decision`, {
      approuver, arrete_numero: arrete || null, motif: motif || null,
      deliberation_numero: deliberation?.numero || null, deliberation_date: deliberation?.date || null,
    }),
  /** L5 : scan signé et cacheté du plan (autorité, avant d'approuver) ou du plan visé (wali, avant de viser). */
  deposerScan: (id: number, quoi: "plan" | "visa", fichier: File) => {
    const form = new FormData();
    form.append("fichier", fichier);
    return upload<PlanOrsec>(`/api/plans-orsec/${id}/scan-${quoi}`, form);
  },
  scan: (plan: PlanOrsec, quoi: "plan" | "visa") =>
    download(`/api/plans-orsec/${plan.id}/scan-${quoi}`, `${plan.reference}-${quoi === "plan" ? "plan-signe" : "visa"}`),
  /** Complément de la tâche 51 : scan d'un acte signé (délibération, arrêté de désignation, arrêté d'approbation). */
  deposerScanActe: (id: number, quoi: ActeScan, fichier: File) => {
    const form = new FormData();
    form.append("fichier", fichier);
    return upload<PlanOrsec>(`/api/plans-orsec/${id}/scans-actes/${quoi}`, form);
  },
  scanActe: (plan: PlanOrsec, quoi: ActeScan) =>
    download(`/api/plans-orsec/${plan.id}/scans-actes/${quoi}`, `${plan.reference}-${quoi.replace("_", "-")}`),
  /** Suite 13, tâche 100 : ce qui doit être prêt avant de soumettre le plan. */
  preparation: (id: number) => request<PreparationPlan>(`/api/plans-orsec/${id}/preparation`),
  declarerAucuneCatastrophe: (id: number, declare: boolean) =>
    request<PreparationPlan>(`/api/plans-orsec/${id}/preparation/aucune-catastrophe`, { method: "PUT", json: { declare } }),
  ecrireSynthese: (id: number, texte: string | null) =>
    request<PreparationPlan>(`/api/plans-orsec/${id}/preparation/synthese`, { method: "PUT", json: { texte } }),
  joindreSynthese: (id: number, fichier: File) => {
    const form = new FormData();
    form.append("fichier", fichier);
    return upload<PreparationPlan>(`/api/plans-orsec/${id}/preparation/synthese/piece`, form);
  },
  retirerPieceSynthese: (id: number) =>
    request<PreparationPlan>(`/api/plans-orsec/${id}/preparation/synthese/piece`, { method: "DELETE" }),
  pieceSynthese: (plan: PlanOrsec) =>
    download(`/api/plans-orsec/${plan.id}/preparation/synthese/piece`, `${plan.reference}-synthese-risques`),
  imageSynthese: (id: number) => requestBlob(`/api/plans-orsec/${id}/preparation/synthese/piece`),
  /** Signature et cachet du secrétariat du plan communal, en dernier, après le visa du wali. */
  viserSecretariat: (id: number) => post<PlanOrsec>(`/api/plans-orsec/${id}/visa-secretariat`, {}),
  /** L5 : historique des catastrophes du territoire (fiche 01). */
  historique: (id: number) => request<HistoriqueCatastrophes>(`/api/plans-orsec/${id}/historique`),
  ajouterHistorique: (id: number, evenement: EvenementHistoriqueSaisi) =>
    post<HistoriqueCatastrophes>(`/api/plans-orsec/${id}/historique`, evenement),
  retirerHistorique: (id: number, evenementId: number, motif: MotifRetraitHistorique, precision: string) =>
    post<HistoriqueCatastrophes>(`/api/plans-orsec/${id}/historique/${evenementId}/retirer`, { motif, precision: precision || null }),
  // Le wali vise, il ne refuse pas (décret 19-59, art. 10 ; OC-15).
  viser: (id: number) => post<PlanOrsec>(`/api/plans-orsec/${id}/visa`, { viser: true }),
  exportPdf: (plan: PlanOrsec) => download(`/api/plans-orsec/${plan.id}/export.pdf`, `${plan.reference}.pdf`),
  exportJson: (plan: PlanOrsec) => download(`/api/plans-orsec/${plan.id}/export.json`, `${plan.reference}.json`),
  modeleCsv: () => download("/api/plans-orsec/modele.csv", "modele_agents_module.csv"),
  fiche: (id: number) => request<Fiche>(`/api/fiches/${id}`),
  /** D48 : plan complet dans l'ordre du canevas (fiches lisibles, directeurs désignés, commission, SG). */
  document: (id: number) => request<DocumentPlan>(`/api/plans-orsec/${id}/document`, { timeoutMs: 20_000 }),
  monModule: () => request<Fiche[]>("/api/fiches/mon-module", { timeoutMs: 15_000 }),
  comptes: (id: number) => request<CompteModule[]>(`/api/fiches/${id}/comptes`),
  moyensModule: (id: number) => request<MoyenFiche[]>(`/api/fiches/${id}/moyens`),
  pcf: (id: number) => request<{ id: number; nom_complet: string; telephone: string | null; telephone2: string | null }[]>(`/api/fiches/${id}/pcf`),
  affecter: (id: number, redacteurId: number) => post<Fiche>(`/api/fiches/${id}/affecter`, { redacteur_id: redacteurId }),
  modifier: (id: number, changes: FicheChanges) => request<Fiche>(`/api/fiches/${id}`, { method: "PATCH", json: changes }),
  remettre: (id: number) => post<Fiche>(`/api/fiches/${id}/remettre`),
  revoir: (id: number, valider: boolean, commentaire?: string) =>
    post<Fiche>(`/api/fiches/${id}/revue`, { valider, commentaire: commentaire || null }),
  importer: (id: number, fichier: File) => {
    const form = new FormData();
    form.append("fichier", fichier);
    return upload<ImportCsv>(`/api/fiches/${id}/import`, form);
  },
  appliquer: (importId: number, remplacer: boolean) => post<Fiche>(`/api/fiches/imports/${importId}/appliquer`, { remplacer }),
  /** Agents sans compte : vérifier (envoyer = false) ou demander leur création à l'administrateur. */
  comptesACreer: (id: number, personnes: PersonneACreer[], envoyer: boolean) =>
    post<VerificationComptes>(`/api/fiches/${id}/comptes-a-creer`, { personnes, envoyer }),
};

export const demandesComptesApi = {
  list: () => request<DemandeComptes[]>("/api/demandes-comptes"),
  communes: () => request<{ id: number; nom: string }[]>("/api/demandes-comptes/communes"),
  csv: (d: DemandeComptes) => download(`/api/demandes-comptes/${d.id}/csv`, `comptes_a_creer_${d.id}.csv`),
  traiter: (id: number, creer: boolean, motif?: string) =>
    post<DemandeComptes>(`/api/demandes-comptes/${id}/traiter`, { creer, motif: motif || null }),
};

export const zonesRisqueApi = {
  list: (params: { type_code?: string; niveau?: string; retirees?: boolean } = {}) => {
    const q = new URLSearchParams();
    if (params.type_code) q.set("type_code", params.type_code);
    if (params.niveau) q.set("niveau", params.niveau);
    if (params.retirees) q.set("retirees", "true");
    const qs = q.toString();
    return request<ZoneRisque[]>(`/api/zones-risque${qs ? `?${qs}` : ""}`);
  },
  territoires: () => request<TerritoireGere[]>("/api/zones-risque/territoires"),
  creer: (data: ZoneRisqueIn) => post<ZoneRisque>("/api/zones-risque", data),
  modifier: (id: number, data: Partial<ZoneRisqueIn>) => request<ZoneRisque>(`/api/zones-risque/${id}`, { method: "PATCH", json: data }),
  retirer: (id: number, motif: string) => post<ZoneRisque>(`/api/zones-risque/${id}/retirer`, { motif }),
};

// Plan d'intervention inondation de la DPC : référentiel, plans « Inondations » actifs, suivi des démarches.
/** L5 : suivi des mesures de relèvement d'un plan déclenché. */
export const releveApi = {
  /** Suite 13, tâche 104 : l'autorité charge un module déjà mobilisé d'une mesure que personne ne suit. */
  designer: (planId: number, mesure: string, module: number) =>
    request<SuiviReleve>(`/api/plans/${planId}/releve/${mesure}/module`, { method: "PUT", json: { module } }),
  lire: (planId: number) => request<SuiviReleve>(`/api/plans/${planId}/releve`),
  modifier: (planId: number, mesure: string, etat: EtatMesureReleve, commentaire: string) =>
    request<SuiviReleve>(`/api/plans/${planId}/releve/${mesure}`, { method: "PUT", json: { etat, commentaire: commentaire || null } }),
};

export const inondationApi = {
  referentiel: () => request<ReferentielInondation>("/api/inondation/referentiel"),
  public: () => request<InondationPublic>("/api/inondation/public"),
  plans: () => request<PlanInondationRef[]>("/api/inondation/plans"),
  suivi: (planId: number) => request<SuiviInondation>(`/api/inondation/plans/${planId}`),
  cocher: (planId: number, module: number, code: string, fait: boolean) =>
    post<SuiviInondation>(`/api/inondation/plans/${planId}/actions`, { module, code, fait }),
};

export const profilApi = {
  /** Suite 4, tâche 29 : les jetons déjà donnés sont refusés ; la session en cours garde la main avec le nouveau. */
  motDePasse: async (actuel: string, nouveau: string) => {
    const { access_token } = await request<{ access_token: string }>("/api/auth/me/mot-de-passe", {
      method: "PATCH",
      json: { actuel, nouveau },
    });
    tokenStore.remplacer(access_token);
  },
  telephones: (telephone: string | null, telephone2: string | null) =>
    request<User>("/api/auth/me/telephones", { method: "PATCH", json: { telephone, telephone2 } }),
};

export const dicteeApi = {
  etat: () => request<EtatDictee>("/api/dictee/etat"),
  /** Un enregistrement ou un morceau de la dictée en direct ; « contexte » : fin du texte déjà dicté (continuité). */
  transcrire: (audio: Blob, duree: number, langue: string, contexte?: string) => {
    const form = new FormData();
    form.append("audio", audio, "dictee.wav");
    form.append("duree", String(duree));
    form.append("langue", langue);
    if (contexte) form.append("contexte", contexte);
    return upload<{ texte: string; langue: string; duree: number }>("/api/dictee", form);
  },
};
