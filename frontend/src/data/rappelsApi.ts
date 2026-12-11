// Accès à l'API des rappels d'un plan déclenché (OC-13 C7, D43) : comptes rendus en retard, agents sans réponse et
// relance des agents par leur PCO.

import type { AgentsSansReponse, ComptesRendusRetard, RelanceIn, RelanceOut } from "../domain/rappels";
import { request } from "./http";

const base = (planId: number) => `/api/plans/${planId}`;

export const rappelsApi = {
  /** Autorité et PCF des modules mobilisés. */
  comptesRendusRetard: (planId: number) => request<ComptesRendusRetard>(`${base(planId)}/comptes-rendus-retard`),
  /** PCO : ses agents appelés sans réponse ; PCF : ceux de son module (lecture). */
  agentsSansReponse: (planId: number) => request<AgentsSansReponse>(`${base(planId)}/agents-sans-reponse`),
  /** PCO : relance de ses agents (message prédéfini, précision dictée). */
  relancer: (planId: number, data: RelanceIn) =>
    request<RelanceOut>(`${base(planId)}/agents-sans-reponse/relance`, { method: "POST", json: data }),
};
