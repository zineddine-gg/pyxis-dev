// L6 (partie soumise à un OC) : accès à l'API des sites d'hébergement provisoire du module 7.

import type { HebergementPlan, MotifRetrait, SiteDuPlan, SiteHebergement, SiteIn } from "../domain/hebergement";
import { request } from "./http";

const plan = (planId: number) => `/api/plans/${planId}/hebergement`;

export const hebergementApi = {
  sites: () => request<SiteHebergement[]>("/api/hebergement/sites"),
  ajouter: (data: SiteIn) => request<SiteHebergement>("/api/hebergement/sites", { method: "POST", json: data }),
  retirer: (id: number, motif: MotifRetrait) =>
    request<SiteHebergement>(`/api/hebergement/sites/${id}/retirer`, { method: "POST", json: { motif } }),
  // Suite 9, tâche 67a : le PCF du module 7 place un site sur la carte.
  positionner: (id: number, latitude: number, longitude: number) =>
    request<SiteHebergement>(`/api/hebergement/sites/${id}/position`, { method: "PUT", json: { latitude, longitude } }),
  duPlan: (planId: number) => request<HebergementPlan>(plan(planId)),
  ouvrir: (planId: number, siteId: number) => request<SiteDuPlan>(`${plan(planId)}/${siteId}/ouvrir`, { method: "POST", json: {} }),
  occupation: (planId: number, siteId: number, occupation: number) =>
    request<SiteDuPlan>(`${plan(planId)}/${siteId}`, { method: "PUT", json: { occupation } }),
  fermer: (planId: number, siteId: number) => request<SiteDuPlan>(`${plan(planId)}/${siteId}/fermer`, { method: "POST", json: {} }),
};
