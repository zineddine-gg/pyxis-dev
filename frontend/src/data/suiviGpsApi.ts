// Accès à l'API du suivi en direct (suite, tâche 13).

import type { AgentsProches, EnvoiSuivi, EtatSuivi, PositionEnvoyee, SuiviPlan } from "../domain/suiviGps";
import { download, request } from "./http";

export const suiviGpsApi = {
  etat: () => request<EtatSuivi>("/api/suivi/etat"),
  envoyer: (positions: PositionEnvoyee[]) =>
    request<EnvoiSuivi>("/api/suivi/positions", { method: "POST", json: { positions }, timeoutMs: 20_000 }),
  lire: (planId: number) => request<SuiviPlan>(`/api/plans/${planId}/suivi`),
  agentsProches: (latitude: number, longitude: number) =>
    request<AgentsProches>("/api/suivi/agents-proches", { query: { latitude, longitude } }),
  telecharger: (planId: number, format: "csv" | "gpx") =>
    download(`/api/plans/${planId}/suivi/traces.${format}`, `suivi-plan-${planId}.${format}`),
};
