// Cas d'usage des rappels d'un plan déclenché (OC-13 C7, D43) : comptes rendus en retard (autorité, PCF), agents sans
// réponse et relance par le PCO. Une relance prévient les écrans ouverts, qui se rechargent.

import { rappelsApi } from "../data/rappelsApi";
import type { RelanceIn } from "../domain/rappels";
import { announce, useLiveAsync } from "./live";

export const useComptesRendusRetard = (planId: number | null) =>
  useLiveAsync(() => (planId ? rappelsApi.comptesRendusRetard(planId) : Promise.resolve(null)), [planId]);

export const useAgentsSansReponse = (planId: number | null) =>
  useLiveAsync(() => (planId ? rappelsApi.agentsSansReponse(planId) : Promise.resolve(null)), [planId]);

export const rappelsActions = {
  relancer: (planId: number, data: RelanceIn) => rappelsApi.relancer(planId, data).then(announce),
};
