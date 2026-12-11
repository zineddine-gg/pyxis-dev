// Cas d'usage du registre des réquisitions (L4, EQ02-454, tâche C). Chaque action prévient les écrans ouverts.

import { requisitionsApi } from "../data/requisitionsApi";
import type { RequisitionSaisie, RestitutionSaisie } from "../domain/requisitions";
import { announce, useLiveAsync } from "./live";

export const useRegistreRequisitions = (planId: number) => useLiveAsync(() => requisitionsApi.registre(planId), [planId]);

export const requisitionActions = {
  enregistrer: (planId: number, saisie: RequisitionSaisie) => requisitionsApi.enregistrer(planId, saisie).then(announce),
  restituer: (id: number, saisie: RestitutionSaisie) => requisitionsApi.restituer(id, saisie).then(announce),
};
