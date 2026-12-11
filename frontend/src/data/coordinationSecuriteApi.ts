// Accès à l'API de la coordination de l'intervention (OC-12 C5, D31) : la Protection civile et tous les modules
// engagés. Une coordination se lit par l'identifiant du signalement confirmé. Chemin général
// `/api/interventions/coordination` (l'ancien `/api/interventions/securite` reste servi par le serveur).

import type { Coordination, CoordinationResume, MessageIn, PerimetreIn } from "../domain/coordinationSecurite";
import { request } from "./http";

const base = "/api/interventions/coordination";

export const coordinationSecuriteApi = {
  liste: () => request<CoordinationResume[]>(base, { query: { limit: 200 } }),
  detail: (signalementId: number) => request<Coordination>(`${base}/${signalementId}`),
  /** PCO d'un module engagé (dont la Protection civile). */
  ecrire: (signalementId: number, data: MessageIn) =>
    request<Coordination>(`${base}/${signalementId}/messages`, { method: "POST", json: data }),
  /** PCO de la Protection civile seul. */
  perimetre: (signalementId: number, data: PerimetreIn) =>
    request<Coordination>(`${base}/${signalementId}/perimetre`, { method: "PUT", json: data }),
};
