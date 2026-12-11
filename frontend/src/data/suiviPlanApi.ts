// Accès à l'API du suivi d'un plan déclenché (OC-13) : points de situation et bilan (D37), main courante (D40) ;
// L1 : engagement d'un module par son PCF (le module supplémentaire D42 est retiré).

import type { Plan } from "../domain/orsec";
import type {
  Bilan,
  CategorieMainCourante,
  MainCourante,
  MotifAttente,
  MotifEngagement,
  OptionsPoint,
  PointSituation,
  PointSituationIn,
} from "../domain/suiviPlan";
import { request } from "./http";

const base = (planId: number) => `/api/plans/${planId}`;

export const suiviPlanApi = {
  /** Autorité et PCF : tous les points ; PCO : ceux de son module. Du plus récent au plus ancien. */
  points: (planId: number, limit = 50) => request<PointSituation[]>(`${base(planId)}/points-situation`, { query: { limit } }),
  /** PCO d'un module mobilisé : moyens recensés de son module, autres modules et leurs missions prédéfinies. */
  optionsPoint: (planId: number) => request<OptionsPoint>(`${base(planId)}/points-situation/options`),
  /** PCO d'un module mobilisé. */
  envoyerPoint: (planId: number, data: PointSituationIn) =>
    request<PointSituation>(`${base(planId)}/points-situation`, { method: "POST", json: data }),
  /** Autorité et PCF des modules mobilisés. */
  bilan: (planId: number) => request<Bilan>(`${base(planId)}/bilan`),
  /** PCF du module : engagé sur le terrain, avec un motif prédéfini et une précision facultative. */
  engagerModule: (planId: number, numero: number, motif_code: MotifEngagement, precision: string) =>
    request<Plan>(`${base(planId)}/modules/${numero}/engager`, { method: "POST", json: { motif_code, precision } }),
  /** PCF du module : remis en attente (refusé tant que des agents du module sont sur le terrain). */
  mettreEnAttente: (planId: number, numero: number, motif_code: MotifAttente, precision: string) =>
    request<Plan>(`${base(planId)}/modules/${numero}/attente`, { method: "POST", json: { motif_code, precision } }),
  mainCourante: (planId: number, categorie: CategorieMainCourante | null, limit: number, offset: number) =>
    request<MainCourante>(`${base(planId)}/main-courante`, {
      query: { categorie: categorie ?? undefined, ordre: "recent", limit, offset },
    }),
};
