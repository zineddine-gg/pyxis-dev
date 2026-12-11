// Accès à l'API des points de situation envoyés au niveau supérieur (OC-13 C5, D41) : au wali pour un plan communal,
// au ministre pour un plan de wilaya.

import type { FiltrePoints, MotifPointSuperieur, PointSuperieur, PointsSuperieursPlan } from "../domain/pointsSuperieurs";
import { download, request } from "./http";

export const pointsSuperieursApi = {
  /** Autorité : points reçus, envoyés en son nom, ou les deux ; du plus récent au plus ancien. */
  liste: (sens: FiltrePoints, limit = 100) => request<PointSuperieur[]>("/api/points-superieurs", { query: { sens, limit } }),
  detail: (id: number) => request<PointSuperieur>(`/api/points-superieurs/${id}`),
  /** Document PDF du point (à transmettre quand le destinataire n'a pas de compte). */
  pdf: (id: number, reference: string) => download(`/api/points-superieurs/${id}/pdf`, `${reference}.pdf`),
  /** Onglet du suivi d'un plan : points envoyés, prochain envoi automatique, envoi possible. */
  duPlan: (planId: number) => request<PointsSuperieursPlan>(`/api/plans/${planId}/points-superieurs`),
  /** Autorité du plan : un point de plus, motif prédéfini et précision dictée. */
  envoyer: (planId: number, motif_code: MotifPointSuperieur, precision: string) =>
    request<PointSuperieur>(`/api/plans/${planId}/points-superieurs`, { method: "POST", json: { motif_code, precision } }),
};
