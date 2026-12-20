// Accès à l'API des évacuations (OC-12 C2, D28) : évacuations d'un plan, formulaire, proposition ou décision directe,
// décision, refus, levée, retrait, accusé de réception. L3 : formulaire de déclenchement, « évacuation non faite »
// signalée par la Protection civile et traitée par l'autorité.

import type {
  AnomalieEvacuation,
  AnomalieEvacuationIA,
  DecisionIn,
  Evacuation,
  EvacuationIn,
  MotifEvacuationNonFaite,
  MotifLevee,
  MotifRefus,
  MotifTraitementAnomalie,
  OptionsDeclenchement,
  OptionsEvacuation,
  PropositionZone,
  SignalementAnomalieIn,
  VerificationAnomalieIA,
} from "../domain/evacuation";
import { request } from "./http";

const base = "/api/evacuations";
const baseIA = "/api/anomalies-evacuation-ia";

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
  /** Suite 10, tâche 70 : zone proposée (IA ou règles) pour l'acceptation d'une demande, pendant un plan, ou au
   * déclenchement direct. 409 pendant un exercice (IA d'aide muette). */
  propositionZoneDemande: (demandeId: number) => request<PropositionZone>(`/api/zone-evacuation/demandes/${demandeId}`),
  propositionZonePlan: (planId: number) => request<PropositionZone>(`/api/zone-evacuation/plans/${planId}`),
  /** 20/12 : déclenchement direct par le P/APC ou le wali (sans demande) : zone autour du centre du territoire. */
  propositionZoneDeclenchement: (typeCode: string) =>
    request<PropositionZone>("/api/zone-evacuation/declenchement", { query: { type_code: typeCode } }),
  signaler: (id: number, data: SignalementAnomalieIn) =>
    request<AnomalieEvacuation>(`${base}/${id}/anomalies`, { method: "POST", json: data }),
  traiter: (anomalieId: number, motif_code: MotifTraitementAnomalie, precision: string) =>
    request<AnomalieEvacuation>(`${base}/anomalies/${anomalieId}/traiter`, { method: "POST", json: { motif_code, precision } }),
  anomaliesDuPlan: (planId: number, ouvertes: boolean) =>
    request<AnomalieEvacuation[]>(`/api/plans/${planId}/anomalies-evacuation`, { query: { ouvertes } }),
  // IA3 : contrôle des évacuations par l'IA (loi 24-04, art. 3), à part des anomalies de L3.
  anomaliesIA: () => request<AnomalieEvacuationIA[]>(baseIA),
  declarerNonFaite: (planId: number, motif_code: MotifEvacuationNonFaite, precision: string) =>
    request<AnomalieEvacuationIA>(`/api/plans/${planId}/anomalies-evacuation-ia/non-faite`, {
      method: "POST",
      json: { motif_code, precision },
    }),
  verifierIA: (planId: number) =>
    request<VerificationAnomalieIA>(`/api/plans/${planId}/anomalies-evacuation-ia/verifier`, { method: "POST", json: {} }),
  acquitterIA: (anomalieId: number) =>
    request<AnomalieEvacuationIA>(`${baseIA}/${anomalieId}/acquitter`, { method: "POST" }),
};
