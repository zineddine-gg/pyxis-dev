// Cas d'usage du suivi d'un plan déclenché (OC-13) : points de situation, bilan, main courante ; L1 : le PCF engage
// son module sur le terrain ou le remet en attente.
// Chaque action prévient les écrans ouverts (console du plan, carte de situation, notifications), qui se rechargent.

import { suiviPlanApi } from "../data/suiviPlanApi";
import type { CategorieMainCourante, MotifAttente, MotifEngagement, PointSituationIn } from "../domain/suiviPlan";
import { announce, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

export const usePointsSituation = (planId: number | null) =>
  useLiveAsync(() => (planId ? suiviPlanApi.points(planId) : Promise.resolve(null)), [planId]);

/** Listes du formulaire de point de situation (chargées à l'ouverture du formulaire). */
export const useOptionsPoint = (planId: number) => useAsync(() => suiviPlanApi.optionsPoint(planId), [planId]);

export const useBilan = (planId: number | null) =>
  useLiveAsync(() => (planId ? suiviPlanApi.bilan(planId) : Promise.resolve(null)), [planId]);

export const useMainCourante = (planId: number | null, categorie: CategorieMainCourante | null, limit: number, offset: number) =>
  useLiveAsync(
    () => (planId ? suiviPlanApi.mainCourante(planId, categorie, limit, offset) : Promise.resolve(null)),
    [planId, categorie, limit, offset],
  );

export const suiviPlanActions = {
  envoyerPoint: (planId: number, data: PointSituationIn) => suiviPlanApi.envoyerPoint(planId, data).then(announce),
  engagerModule: (planId: number, numero: number, motif: MotifEngagement, precision: string) =>
    suiviPlanApi.engagerModule(planId, numero, motif, precision).then(announce),
  mettreEnAttente: (planId: number, numero: number, motif: MotifAttente, precision: string) =>
    suiviPlanApi.mettreEnAttente(planId, numero, motif, precision).then(announce),
};
