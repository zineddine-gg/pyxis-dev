// Suite 7, tâche 50 : proposition de moyens au PCO.
import type { PropositionMoyens, ReferentielProposition, ValidationProposition } from "../domain/propositionMoyens";
import { request } from "./http";

export const propositionMoyensApi = {
  derniere: (signalementId: number) =>
    request<PropositionMoyens | null>(`/api/signalements/${signalementId}/proposition-moyens`),
  proposer: (signalementId: number) =>
    request<PropositionMoyens>(`/api/signalements/${signalementId}/proposition-moyens`, { method: "POST" }),
  valider: (id: number, choix: ValidationProposition) =>
    request<PropositionMoyens>(`/api/propositions-moyens/${id}/valider`, { method: "POST", json: choix }),
  avis: (id: number, avis: string, motif: string, precision: string) =>
    request<PropositionMoyens>(`/api/propositions-moyens/${id}/avis`, {
      method: "PUT",
      json: { avis, motif, precision },
    }),
  referentiel: () => request<ReferentielProposition>("/api/propositions-moyens/referentiel"),
};
