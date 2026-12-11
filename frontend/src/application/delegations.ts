// Cas d'usage des délégations (L2) : liste, candidats, création et révocation. Chaque action prévient les écrans
// ouverts (announce), qui se rechargent d'eux-mêmes.

import { delegationsApi } from "../data/delegationsApi";
import type { DelegationInput } from "../domain/delegations";
import { announce, useLiveAsync } from "./live";

export const useDelegations = (actif = true) =>
  useLiveAsync(() => (actif ? delegationsApi.liste() : Promise.resolve(null)), [actif]);

export const useCandidatsDelegation = (actif = true) =>
  useLiveAsync(() => (actif ? delegationsApi.candidats() : Promise.resolve(null)), [actif]);

export const delegationActions = {
  creer: (input: DelegationInput) => delegationsApi.creer(input).then(announce),
  revoquer: (id: number) => delegationsApi.revoquer(id).then(announce),
};
