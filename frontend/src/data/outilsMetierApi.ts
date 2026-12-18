// Suite 9, tâche 67a : accès à l'API des outils métier des modules 4, 7, 12, 2 et 8.

import type {
  Axe,
  AxeIn,
  AxesPlan,
  Communique,
  CommuniquesPlan,
  ConsigneAxe,
  DroitsOutils,
  EtatAxe,
  LienEvacuation,
  ModeleCommunique,
  OutilsCitoyen,
  Rotation,
  RotationIn,
  RotationsPlan,
} from "../domain/outilsMetier";
import { request } from "./http";

const plan = (id: number) => `/api/plans/${id}`;

export const outilsMetierApi = {
  droits: (planId: number) => request<DroitsOutils>(`${plan(planId)}/outils/droits`),
  communiques: (planId: number) => request<CommuniquesPlan>(`${plan(planId)}/communiques`),
  rediger: (planId: number, modele_code: ModeleCommunique, champs: Record<string, string>, sms: boolean) =>
    request<Communique>(`${plan(planId)}/communiques`, { method: "POST", json: { modele_code, champs, sms } }),
  valider: (id: number) => request<Communique>(`/api/communiques/${id}/valider`, { method: "POST", json: {} }),
  refuser: (id: number, motif_code: string, precision: string) =>
    request<Communique>(`/api/communiques/${id}/refuser`, { method: "POST", json: { motif_code, precision } }),
  axes: (planId: number) => request<AxesPlan>(`${plan(planId)}/axes`),
  creerAxe: (planId: number, data: AxeIn) => request<Axe>(`${plan(planId)}/axes`, { method: "POST", json: data }),
  etatAxe: (id: number, etat: EtatAxe, deviation: string, consigne_code: ConsigneAxe) =>
    request<Axe>(`/api/axes/${id}/etat`, { method: "POST", json: { etat, deviation, consigne_code } }),
  rotations: (planId: number) => request<RotationsPlan>(`${plan(planId)}/rotations`),
  creerRotation: (planId: number, data: RotationIn) =>
    request<Rotation>(`${plan(planId)}/rotations`, { method: "POST", json: data }),
  partir: (id: number) => request<Rotation>(`/api/rotations/${id}/partir`, { method: "POST", json: {} }),
  arriver: (id: number) => request<Rotation>(`/api/rotations/${id}/arriver`, { method: "POST", json: {} }),
  annulerRotation: (id: number, motif_code: string, precision: string) =>
    request<Rotation>(`/api/rotations/${id}/annuler`, { method: "POST", json: { motif_code, precision } }),
  liens: (planId: number) => request<LienEvacuation[]>(`${plan(planId)}/evacuations-sites`),
  lier: (planId: number, siteId: number, evacuation_id: number, personnes_prevues: number) =>
    request<LienEvacuation>(`${plan(planId)}/hebergement/${siteId}/evacuations`, {
      method: "POST", json: { evacuation_id, personnes_prevues },
    }),
  delier: (id: number) => request<void>(`/api/evacuations-sites/${id}/retirer`, { method: "POST", json: {} }),
  citoyen: () => request<OutilsCitoyen>("/api/situation/outils"),
};
