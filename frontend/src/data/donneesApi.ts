// Suite 4, tâche 27 : données personnelles (loi 25-11). Notice publique, « Mes données » du compte connecté,
// demandes de rectification ou d'effacement (art. 35) et registre des violations (art. 38 et 43).

import { download, request } from "./http";

export type Libelle = { code: string; fr: string; ar: string };

export type Confidentialite = {
  responsable_traitement: string | null;
  contact_donnees: string | null;
  duree_signalements_mois: number;
  duree_comptes_inactifs_mois: number;
  duree_journal_mois: number;
  duree_ip_journal_acces_jours: number;
  delai_reponse_jours: number;
  /** Suite 5 : l'analyse des photos des signalements par l'IA locale est active. */
  analyse_photo_active?: boolean;
  /** Tâche 61 : pages légales (vides : « à renseigner par l'administrateur »). */
  editeur_application?: string | null;
  responsable_publication?: string | null;
  hebergeur?: string | null;
  numero_declaration_anpdp?: string | null;
};

export type ReferentielDonnees = {
  types: Libelle[];
  motifs: Record<string, Libelle[]>;
  decisions: Libelle[];
  motifs_refus: Libelle[];
  natures_violation: Libelle[];
  mesures_violation: Libelle[];
};

export type DemandeDroits = {
  id: number;
  type: string;
  motif: string;
  precision: string | null;
  etat: "ouverte" | "faite" | "refusee";
  cree_le: string;
  echeance: string;
  traitee_le: string | null;
  motif_refus: string | null;
  reponse_precision: string | null;
};

export type DemandeDroitsAdmin = DemandeDroits & {
  demandeur_id: number;
  demandeur: string;
  commune: string | null;
  en_retard: boolean;
};

export type MesDonnees = {
  compte: Record<string, string | number | null>;
  signalements: Record<string, string | number | boolean | null>[];
  notifications: { evenement: string; message: string; cree_le: string | null; lu_le: string | null }[];
  demandes: DemandeDroits[];
  actions: { action: string; objet_type: string; objet_id: number | null; date: string | null }[];
  accords_geolocalisation: { donne_le: string | null; retire_le: string | null }[];
  positions: { plan_id: number; latitude: number; longitude: number; source: string; releve_le: string | null }[];
};

export type Violation = {
  id: number;
  date_violation: string;
  nature: string;
  nature_precision: string | null;
  personnes_touchees: number;
  mesures: string[];
  mesures_precision: string | null;
  autorite_prevenue: boolean;
  autorite_prevenue_le: string | null;
  cree_le: string;
  modifie_le: string;
};

export type ViolationInput = Omit<Violation, "id" | "cree_le" | "modifie_le">;

export const confidentialiteApi = {
  notice: () => request<Confidentialite>("/api/confidentialite"),
  referentiel: () => request<ReferentielDonnees>("/api/confidentialite/referentiel"),
};

export const mesDonneesApi = {
  donnees: () => request<MesDonnees>("/api/moi/donnees"),
  exporter: () => download("/api/moi/donnees/export", "mes-donnees.json"),
  demandes: () => request<DemandeDroits[]>("/api/moi/demandes"),
  demander: (type: string, motif: string, precision: string) =>
    request<DemandeDroits>("/api/moi/demandes", { method: "POST", json: { type, motif, precision: precision || null } }),
};

export const donneesAdminApi = {
  demandes: (etat?: string) => request<DemandeDroitsAdmin[]>("/api/admin/demandes-droits", { query: { etat } }),
  decider: (id: number, decision: string, motif_refus: string | null, precision: string) =>
    request<{ demande: DemandeDroitsAdmin; signalements_gardes: number }>(`/api/admin/demandes-droits/${id}/decision`, {
      method: "POST",
      json: { decision, motif_refus, precision: precision || null },
    }),
  violations: () => request<Violation[]>("/api/admin/violations"),
  ajouterViolation: (v: ViolationInput) => request<Violation>("/api/admin/violations", { method: "POST", json: v }),
  modifierViolation: (id: number, v: ViolationInput) =>
    request<Violation>(`/api/admin/violations/${id}`, { method: "PUT", json: v }),
};
