// Accès à l'API des évacuations (OC-12 C2, D28) : évacuations d'un plan, formulaire, proposition ou décision directe,
// décision, refus, levée, retrait, accusé de réception. L3 : formulaire de déclenchement, « évacuation non faite »
// signalée par la Protection civile et traitée par l'autorité.

import type {
  AnomalieEvacuation,
  DecisionIn,
  Evacuation,
  EvacuationIn,
  MotifLevee,
  MotifRefus,
  MotifTraitementAnomalie,
  OptionsDeclenchement,
  OptionsEvacuation,
  SignalementAnomalieIn,
} from "../domain/evacuation";
import { request } from "./http";

const base = "/api/evacuations";

export const evacuationsApi = {
  /** Évacuations lisibles sur les plans du territoire du compte ; en cours (proposées ou décidées) ou toutes. */
  liste: (enCours: boolean) => request<Evacuation[]>(base, { query: { en_cours: enCours } }),
  duPlan: (planId: number) => request<Evacuation[]>(`/api/plans/${planId}/evacuations`),
  options: (planId: number) => request<OptionsEvacuation>(`/api/plans/${planId}/evacuations/options`),
  creer: (planId: number, data: EvacuationIn) =>
    request<Evacuation>(`/api/plans/${planId}/evacuations`, { method: "POST", json: data }),
  detail: (id: number) => request<Evacuation>(`${base}/${id}`),
  decider: (id: number, data: DecisionIn) => request<Evacuation>(`${base}/${id}/decider`, { method: "POST", json: data }),
  refuser: (id: number, motif_code: MotifRefus, precision: string) =>
    request<Evacuation>(`${base}/${id}/refuser`, { method: "POST", json: { motif_code, precision } }),
  lever: (id: number, motif_code: MotifLevee, precision: string) =>
    request<Evacuation>(`${base}/${id}/lever`, { method: "POST", json: { motif_code, precision } }),
  retirer: (id: number) => request<Evacuation>(`${base}/${id}/retirer`, { method: "POST" }),
  accuser: (id: number) => request<Evacuation>(`${base}/${id}/accuser-reception`, { method: "POST" }),
  /** L3 : listes du formulaire de déclenchement (territoire de l'autorité, type choisi). */
  optionsDeclenchement: (typeCode: string) =>
    request<OptionsDeclenchement>("/api/plans/evacuation-au-declenchement/options", { query: { type_code: typeCode } }),
  signaler: (id: number, data: SignalementAnomalieIn) =>
    request<AnomalieEvacuation>(`${base}/${id}/anomalies`, { method: "POST", json: data }),
  traiter: (anomalieId: number, motif_code: MotifTraitementAnomalie, precision: string) =>
    request<AnomalieEvacuation>(`${base}/anomalies/${anomalieId}/traiter`, { method: "POST", json: { motif_code, precision } }),
  anomaliesDuPlan: (planId: number, ouvertes: boolean) =>
    request<AnomalieEvacuation[]>(`/api/plans/${planId}/anomalies-evacuation`, { query: { ouvertes } }),
};
