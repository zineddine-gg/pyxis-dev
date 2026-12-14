// Accès à l'API du registre des réquisitions (L4, EQ02-453, tâche C).

import type { RegistreRequisitions, Requisition, RequisitionSaisie, RestitutionSaisie } from "../domain/requisitions";
import { request } from "./http";

export const requisitionsApi = {
  registre: (planId: number) => request<RegistreRequisitions>(`/api/plans/${planId}/requisitions`),
  enregistrer: (planId: number, saisie: RequisitionSaisie) =>
    request<Requisition>(`/api/plans/${planId}/requisitions`, { method: "POST", json: saisie }),
  restituer: (id: number, saisie: RestitutionSaisie) =>
    request<Requisition>(`/api/requisitions/${id}/restituer`, { method: "POST", json: saisie }),
};
