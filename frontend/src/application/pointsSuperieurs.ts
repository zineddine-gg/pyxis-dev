// Cas d'usage des points de situation au niveau supérieur (OC-13 C5, D41) : liste des points reçus ou envoyés, détail,
// onglet du suivi d'un plan, envoi par l'autorité du plan. Un envoi prévient les écrans ouverts, qui se rechargent.

import { pointsSuperieursApi } from "../data/pointsSuperieursApi";
import type { FiltrePoints, MotifPointSuperieur } from "../domain/pointsSuperieurs";
import { announce, useLiveAsync } from "./live";

export const usePointsSuperieurs = (sens: FiltrePoints) => useLiveAsync(() => pointsSuperieursApi.liste(sens), [sens]);

export const usePointSuperieur = (id: number | null) =>
  useLiveAsync(() => (id ? pointsSuperieursApi.detail(id) : Promise.resolve(null)), [id]);

export const usePointsSuperieursDuPlan = (planId: number | null) =>
  useLiveAsync(() => (planId ? pointsSuperieursApi.duPlan(planId) : Promise.resolve(null)), [planId]);

export const pointsSuperieursActions = {
  envoyer: (planId: number, motif: MotifPointSuperieur, precision: string) =>
    pointsSuperieursApi.envoyer(planId, motif, precision).then(announce),
  telecharger: (id: number, reference: string) => pointsSuperieursApi.pdf(id, reference),
};
