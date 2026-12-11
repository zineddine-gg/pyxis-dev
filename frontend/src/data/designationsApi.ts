// Accès à l'API de l'OC-10 : semestres ORSEC, désignations (secrétaire général → directeur → suppléants et agents),
// historique, avis (rappels, plans non remis) et horloge de démonstration de l'administrateur.

import type {
  ActionHorloge,
  Avis,
  Bascule,
  Candidat,
  Designation,
  EtatCycle,
  Horloge,
  MonEquipe,
  MotifBascule,
  Periode,
  PeriodeCode,
  PeriodeHistorique,
  Reprise,
  RoleDesigne,
  TypeAvis,
  Unite,
} from "../domain/designations";
import { request } from "./http";

const post = <T>(path: string, json: unknown = {}) => request<T>(path, { method: "POST", json });

export type DesignerInput = {
  periode: PeriodeCode;
  role_code: RoleDesigne;
  /** Un compte proposé par /candidats (jamais de saisie libre). */
  compte_id: number;
  /** Obligatoire pour le secrétaire général ; le directeur désigne dans son unité. */
  module_id?: number;
};

export const periodesApi = {
  etat: () => request<EtatCycle>("/api/periodes/etat"),
  liste: (territoireId?: number | null) => request<PeriodeHistorique[]>("/api/periodes", { query: { territoire_id: territoireId } }),
  avis: (filtres: { type?: TypeAvis; periode_id?: number; territoire_id?: number | null } = {}) =>
    request<Avis[]>("/api/periodes/avis", { query: filtres }),
};

export const designationsApi = {
  unites: (periode: PeriodeCode) => request<Unite[]>("/api/designations/unites", { query: { periode } }),
  candidats: (filtres: { role: RoleDesigne; periode: PeriodeCode; module_id?: number; q?: string }) =>
    request<Candidat[]>("/api/designations/candidats", { query: filtres }),
  designer: (input: DesignerInput) => post<Designation>("/api/designations", input),
  retirer: (id: number, motif: string) => post<Designation>(`/api/designations/${id}/retirer`, { motif }),
  /** Le directeur ne peut plus exercer : son suppléant n° 1 prend le commandement (P/APC ou wali). */
  basculerSuppleant: (id: number, motif: MotifBascule, precision: string | null) =>
    post<Bascule>(`/api/designations/${id}/bascule-suppleant`, { motif, precision }),
  reprendre: () => post<Reprise>("/api/designations/reprendre", { periode: "prochaine" }),
  monEquipe: (periode?: PeriodeCode) => request<MonEquipe>("/api/designations/mon-equipe", { query: { periode } }),
  moi: () => request<Designation[]>("/api/designations/moi"),
  historique: (filtres: { periode_id?: number; module_id?: number; q?: string; territoire_id?: number | null; compte_id?: number } = {}) =>
    request<Designation[]>("/api/designations/historique", { query: filtres }),
};

/** `vers` doit être exactement le prochain semestre : un double clic ne fait pas sauter deux semestres (409). */
const vers = (p: Periode) => ({ vers: { annee: p.annee, semestre: p.semestre } });

export const horlogeApi = {
  get: () => request<Horloge>("/api/admin/horloge"),
  avancer: (prochaine: Periode) => post<ActionHorloge>("/api/admin/horloge/avancer", vers(prochaine)),
  preparation: (prochaine: Periode) => post<ActionHorloge>("/api/admin/horloge/preparation", vers(prochaine)),
  reelle: () => post<ActionHorloge>("/api/admin/horloge/reelle"),
};
