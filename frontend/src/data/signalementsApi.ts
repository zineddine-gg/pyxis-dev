import type { ActionsIA, AlerteModule, Gravite, NouveauSignalement, Signalement, Statut, Suggestion } from "../domain/signalement";
import { request, requestBlob } from "./http";

function toFormData(input: NouveauSignalement): FormData {
  const form = new FormData();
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
  create: (input: NouveauSignalement) =>
    request<Signalement>("/api/signalements", { method: "POST", form: toFormData(input) }),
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
  reject: (id: number, motif: string) =>
    request<AlerteModule>(`/api/signalements/${id}/rejeter`, { method: "POST", json: { motif } }),
};
