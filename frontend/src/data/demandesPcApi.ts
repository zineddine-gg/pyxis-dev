// Accès à l'API de la suite 9, tâche 66 : préparation des modules et demandes de la Protection civile à un module.

import type {
  DemandePc,
  DemandePcIn,
  DemandesPcPlan,
  EtatPreparation,
  MotifAnnulationDpc,
  MotifImpossible,
  MotifPasPret,
  MotifRefusDemandePc,
  PreparationPlan,
} from "../domain/demandesPc";
import { request } from "./http";

const post = <T>(path: string, json: unknown) => request<T>(path, { method: "POST", json });

export const demandesPcApi = {
  preparation: (planId: number) => request<PreparationPlan>(`/api/plans/${planId}/preparation`),
  declarer: (planId: number, etat: EtatPreparation, motif_code: MotifPasPret | null, precision: string) =>
    post<PreparationPlan>(`/api/plans/${planId}/preparation`, { etat, motif_code, precision }),
  demandes: (planId: number) => request<DemandesPcPlan>(`/api/plans/${planId}/demandes-pc`),
  demander: (planId: number, data: DemandePcIn) => post<DemandePc>(`/api/plans/${planId}/demandes-pc`, data),
  transmettre: (id: number) => post<DemandePc>(`/api/demandes-pc/${id}/transmettre`, {}),
  refuser: (id: number, motif_code: MotifRefusDemandePc, precision: string) =>
    post<DemandePc>(`/api/demandes-pc/${id}/refuser`, { motif_code, precision }),
  engager: (id: number, agents: number[]) => post<DemandePc>(`/api/demandes-pc/${id}/engager`, { agents }),
  rendreCompte: (id: number, resultat: "faite" | "impossible", motif_code: MotifImpossible | null, precision: string) =>
    post<DemandePc>(`/api/demandes-pc/${id}/compte-rendu`, { resultat, motif_code, precision }),
  annuler: (id: number, motif_code: MotifAnnulationDpc, precision: string) =>
    post<DemandePc>(`/api/demandes-pc/${id}/annuler`, { motif_code, precision }),
};
