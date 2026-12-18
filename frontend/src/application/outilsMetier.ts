// Cas d'usage de la suite 9, tâche 67a : communiqués du module 4 (validés par l'autorité), état des axes (modules 2 et
// 8), rotations de transport (module 12), évacuations orientées vers un site (module 7), vue du citoyen. Chaque action
// prévient les écrans ouverts.

import { outilsMetierApi } from "../data/outilsMetierApi";
import type { AxeIn, ConsigneAxe, EtatAxe, ModeleCommunique, RotationIn } from "../domain/outilsMetier";
import { announce, useLiveAsync } from "./live";

export const useDroitsOutils = (planId: number) => useLiveAsync(() => outilsMetierApi.droits(planId), [planId]);
export const useCommuniques = (planId: number, actif: boolean) =>
  useLiveAsync(() => (actif ? outilsMetierApi.communiques(planId) : Promise.resolve(null)), [planId, actif]);
export const useAxes = (planId: number, actif: boolean) =>
  useLiveAsync(() => (actif ? outilsMetierApi.axes(planId) : Promise.resolve(null)), [planId, actif]);
export const useRotations = (planId: number, actif: boolean) =>
  useLiveAsync(() => (actif ? outilsMetierApi.rotations(planId) : Promise.resolve(null)), [planId, actif]);
export const useLiensEvacuation = (planId: number, actif: boolean) =>
  useLiveAsync(() => (actif ? outilsMetierApi.liens(planId) : Promise.resolve(null)), [planId, actif]);
export const useOutilsCitoyen = (actif: boolean) =>
  useLiveAsync(() => (actif ? outilsMetierApi.citoyen() : Promise.resolve(null)), [actif]);

export const outilsActions = {
  rediger: (planId: number, modele: ModeleCommunique, champs: Record<string, string>, sms: boolean) =>
    outilsMetierApi.rediger(planId, modele, champs, sms).then(announce),
  valider: (id: number) => outilsMetierApi.valider(id).then(announce),
  refuser: (id: number, motif: string, precision: string) => outilsMetierApi.refuser(id, motif, precision).then(announce),
  creerAxe: (planId: number, data: AxeIn) => outilsMetierApi.creerAxe(planId, data).then(announce),
  etatAxe: (id: number, etat: EtatAxe, deviation: string, consigne: ConsigneAxe) =>
    outilsMetierApi.etatAxe(id, etat, deviation, consigne).then(announce),
  creerRotation: (planId: number, data: RotationIn) => outilsMetierApi.creerRotation(planId, data).then(announce),
  partir: (id: number) => outilsMetierApi.partir(id).then(announce),
  arriver: (id: number) => outilsMetierApi.arriver(id).then(announce),
  annulerRotation: (id: number, motif: string, precision: string) =>
    outilsMetierApi.annulerRotation(id, motif, precision).then(announce),
  lier: (planId: number, siteId: number, evacuationId: number, personnes: number) =>
    outilsMetierApi.lier(planId, siteId, evacuationId, personnes).then(announce),
  delier: (id: number) => outilsMetierApi.delier(id).then(announce),
};
