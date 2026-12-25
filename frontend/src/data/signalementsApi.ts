import type { ActionsIA, AlerteModule, DetailGroupe, Gravite, NatureRejet, NouveauSignalement, Signalement, Statut, Suggestion } from "../domain/signalement";
import { request, requestBlob } from "./http";

/** Suite 11, tâche 86 : clé unique du signalement et, pour un envoi différé, heures du téléphone (action, envoi). */
export type EnvoiSignalement = { cle: string; fait_le?: string; envoye_le?: string };

function toFormData(input: NouveauSignalement, envoi?: EnvoiSignalement): FormData {
  const form = new FormData();
  if (envoi) {
    form.set("cle_envoi", envoi.cle);
    if (envoi.fait_le) form.set("fait_le", envoi.fait_le);
    if (envoi.envoye_le) form.set("envoye_le", envoi.envoye_le);
  }
  form.set("categorie", input.categorie);
  form.set("description", input.description);
  if (input.commune_id) form.set("commune_id", String(input.commune_id));
  if (input.adresse) form.set("adresse", input.adresse);
  if (input.latitude !== undefined && input.longitude !== undefined) {
    form.set("latitude", String(input.latitude));
    form.set("longitude", String(input.longitude));
    form.set("source_position", input.source_position ?? "manuelle");
  }
  form.set("nombre_personnes", String(input.nombre_personnes));
  if (input.photo) form.set("photo", input.photo);
  return form;
}

export const signalementsApi = {
  create: (input: NouveauSignalement, envoi?: EnvoiSignalement) =>
    request<Signalement>("/api/signalements", { method: "POST", form: toFormData(input, envoi) }),
  mine: (statut?: Statut) => request<Signalement[]>("/api/signalements/mes", { query: { statut } }),
  get: (id: number) => request<AlerteModule>(`/api/signalements/${id}`),
  photo: (id: number) => requestBlob(`/api/signalements/${id}/photo`),
  /** Alertes de son module sur son territoire (responsable, directeur). */
  alertesModule: (statut?: Statut) => request<AlerteModule[]>("/api/module/alertes", { query: { statut } }),
  suggerer: (s: Pick<Signalement, "description" | "degats" | "nombre_personnes">) =>
    request<Suggestion>("/api/signalements/suggerer", {
      method: "POST",
      json: { description: s.description, degats: s.degats, nombre_personnes: s.nombre_personnes },
    }),
  /** Propositions de mesures par l'IA, contextualisées par le signalement (EQ02-385). */
  actionsIA: (id: number, categorie: string, gravite: Gravite) =>
    request<ActionsIA>(`/api/signalements/${id}/actions-ia`, {
      method: "POST",
      json: { categorie, gravite },
    }),
  confirm: (id: number, gravite: Gravite, motif?: string, categorie?: string) =>
    request<AlerteModule>(`/api/signalements/${id}/confirmer`, {
      method: "POST",
      json: { gravite, motif: motif || null, categorie: categorie || null },
    }),
  /** Suite 7, tâche 49 : le PCO de la Protection civile corrige le type (liste et motif prédéfinis). */
  corrigerType: (id: number, categorie: string, motif: string, precision: string) =>
    request<AlerteModule>(`/api/signalements/${id}/corriger-type`, {
      method: "POST",
      json: { categorie, motif, precision: precision.trim() },
    }),
  /** `nature` : exigée pour un signalement réel ; `volontaires` : lesquels, quand l'alerte en réunit plusieurs. */
  reject: (id: number, motif: string, nature: NatureRejet | null, volontaires: number[] | undefined, version: string) =>
    request<AlerteModule>(`/api/signalements/${id}/rejeter`, {
      method: "POST",
      json: { motif, nature, signalements_volontaires: volontaires ?? null, version },
    }),
  /** Signalements d'une même catastrophe (25/12). */
  groupe: (id: number) => request<DetailGroupe>(`/api/signalements/${id}/groupe`),
  rattacher: (id: number, principalId: number) =>
    request<AlerteModule>(`/api/signalements/${id}/rattacher`, { method: "POST", json: { principal_id: principalId } }),
  detacher: (id: number) => request<AlerteModule>(`/api/signalements/${id}/detacher`, { method: "POST" }),
};
