// Accès à l'API des zones interdites (OC-12 C4, D30) : carte publique (sans compte, sans donnée personnelle), zones
// interdites confiées au module 2 (lecture, prise en charge avec ses mesures).

import type { ChargeInterdiction, CommunePublique, EvacuationPublique, MesureInterdiction, ZoneInterditePublique } from "../domain/interdiction";
import type { ConsignesType, RisquesCommune } from "../domain/risquesCommune";
import { request } from "./http";

const base = "/api/zones-risque/interdictions";

export const interdictionsApi = {
  /** Route publique : aucune donnée envoyée, pas même la position. */
  publiques: () => request<ZoneInterditePublique[]>("/api/public/zones-interdites"),
  /** Évacuations en cours (route publique) : lieu, rayon, consignes et date. */
  evacuations: () => request<EvacuationPublique[]>("/api/public/evacuations"),
  /** Communes (route publique) : leur centre sert à repérer la commune du citoyen, dans son navigateur. */
  communes: () =>
    request<CommunePublique[]>("/api/territoires", { query: { type: "commune" } }),
  /** L5 : zones à risque et consignes réelles d'une commune (route publique). */
  risquesCommune: (communeId: number) => request<RisquesCommune>(`/api/public/risques-commune/${communeId}`),
  /** Suite 11, tâche 85 : consignes par type de risque, sans compte ni commune (seulement celles saisies). */
  consignes: () => request<ConsignesType[]>("/api/public/consignes"),
  charges: (ouvertes: boolean) => request<ChargeInterdiction[]>(base, { query: { ouvertes } }),
  charge: (id: number) => request<ChargeInterdiction>(`${base}/${id}`),
  prendre: (id: number, mesures: MesureInterdiction[], precision: string) =>
    request<ChargeInterdiction>(`${base}/${id}/prise`, { method: "POST", json: { mesures, precision } }),
};
