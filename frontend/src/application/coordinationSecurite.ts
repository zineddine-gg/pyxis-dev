// Cas d'usage de la coordination de l'intervention (OC-12 C5, D31) : la Protection civile et tous les modules engagés
// sur une alerte confirmée ; fil de messages commun, périmètre de sécurité. Chaque action prévient les écrans ouverts,
// qui se rechargent.

import { coordinationSecuriteApi } from "../data/coordinationSecuriteApi";
import type { MessageIn, PerimetreIn } from "../domain/coordinationSecurite";
import { announce, useLiveAsync } from "./live";

export const useCoordinations = () => useLiveAsync(() => coordinationSecuriteApi.liste(), []);

export const useCoordination = (signalementId: number | null) =>
  useLiveAsync(() => (signalementId ? coordinationSecuriteApi.detail(signalementId) : Promise.resolve(null)), [signalementId]);

export const coordinationActions = {
  ecrire: (signalementId: number, data: MessageIn) => coordinationSecuriteApi.ecrire(signalementId, data).then(announce),
  perimetre: (signalementId: number, data: PerimetreIn) => coordinationSecuriteApi.perimetre(signalementId, data).then(announce),
};
