// Accès à l'API de la commission du plan ORSEC (OC-12 C1, D27) : réunions, accusé de lecture et pointage des
// directeurs, remarques des modules présents, texte et clôture du procès-verbal par le secrétaire général.

import type { Commission, ConvocationIn, RemarqueIn, Reunion } from "../domain/commission";
import { request } from "./http";

const base = (planId: number) => `/api/plans-orsec/${planId}/commission`;
const reunion = (planId: number, reunionId: number) => `${base(planId)}/reunions/${reunionId}`;
const post = <T>(path: string, json: unknown = {}) => request<T>(path, { method: "POST", json });

export const commissionApi = {
  get: (planId: number) => request<Commission>(base(planId)),
  reunion: (planId: number, reunionId: number) => request<Reunion>(reunion(planId, reunionId)),
  /** Secrétaire général. */
  convoquer: (planId: number, data: ConvocationIn) => post<Reunion>(`${base(planId)}/reunions`, data),
  /** Directeur désigné d'un module du territoire : accusé de lecture de la convocation. */
  lecture: (planId: number, reunionId: number) => post<Reunion>(`${reunion(planId, reunionId)}/lecture`),
  /** Directeur : « Je suis présent ». */
  presence: (planId: number, reunionId: number) => post<Reunion>(`${reunion(planId, reunionId)}/presence`),
  /** Directeur d'un module présent : remarque (éventuellement sur une fiche du plan). */
  remarque: (planId: number, reunionId: number, data: RemarqueIn) => post<Reunion>(`${reunion(planId, reunionId)}/remarques`, data),
  retirerRemarque: (planId: number, reunionId: number, remarqueId: number) =>
    request<Reunion>(`${reunion(planId, reunionId)}/remarques/${remarqueId}`, { method: "DELETE" }),
  /** Secrétaire général : brouillon du texte du procès-verbal. */
  textePv: (planId: number, reunionId: number, texte: string) =>
    request<Reunion>(`${reunion(planId, reunionId)}/texte-pv`, { method: "PUT", json: { texte } }),
  // Le secrétariat (module 1, art. 8) pointe la présence d'un autre module (fiche du plan).
  pointerPour: (planId: number, reunionId: number, ficheId: number) =>
    post<Reunion>(`${reunion(planId, reunionId)}/presence/${ficheId}`, {}),
  cloturer: (planId: number, reunionId: number, textePv: string) =>
    post<Reunion>(`${reunion(planId, reunionId)}/cloturer`, { texte_pv: textePv }),
  /** Secrétaire général : modules absents, réunion annulée et commission convoquée à nouveau. */
  reconvoquer: (planId: number, reunionId: number, dateReunion: string, lieu: string | null) =>
    post<Reunion>(`${reunion(planId, reunionId)}/reconvoquer`, { date_reunion: dateReunion, lieu }),
  annuler: (planId: number, reunionId: number, motif: string) => post<Reunion>(`${reunion(planId, reunionId)}/annuler`, { motif }),
};
