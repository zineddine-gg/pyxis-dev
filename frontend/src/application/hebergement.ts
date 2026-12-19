// L6 (partie soumise à un OC) : cas d'usage des sites d'hébergement provisoire du module 7.

import { hebergementApi } from "../data/hebergementApi";
import type { MotifRetrait, SiteIn } from "../domain/hebergement";
import { announce, useLiveAsync } from "./live";

export const useSitesHebergement = () => useLiveAsync(() => hebergementApi.sites(), []);
export const useHebergementPlan = (planId: number | null) =>
  useLiveAsync(() => (planId ? hebergementApi.duPlan(planId) : Promise.resolve(null)), [planId]);

export const hebergementActions = {
  ajouter: (data: SiteIn) => hebergementApi.ajouter(data).then(announce),
  retirer: (id: number, motif: MotifRetrait) => hebergementApi.retirer(id, motif).then(announce),
  ouvrir: (planId: number, siteId: number) => hebergementApi.ouvrir(planId, siteId).then(announce),
  occupation: (planId: number, siteId: number, n: number) => hebergementApi.occupation(planId, siteId, n).then(announce),
  fermer: (planId: number, siteId: number) => hebergementApi.fermer(planId, siteId).then(announce),
  positionner: (id: number, lat: number, lng: number) => hebergementApi.positionner(id, lat, lng).then(announce),
};
