// Suite 7, tâche 50 : proposition de moyens au PCO. Rien n'est envoyé sans son clic « Valider ».
import { propositionMoyensApi } from "../data/propositionMoyensApi";
import type { ValidationProposition } from "../domain/propositionMoyens";
import { useAsync } from "./useAsync";
import { announce } from "./live";

export function useDerniereProposition(signalementId: number) {
  return useAsync(() => propositionMoyensApi.derniere(signalementId), [signalementId]);
}

export function useReferentielProposition() {
  return useAsync(() => propositionMoyensApi.referentiel(), []);
}

export const propositionActions = {
  proposer: (signalementId: number) => propositionMoyensApi.proposer(signalementId),
  valider: (id: number, choix: ValidationProposition) => propositionMoyensApi.valider(id, choix).then(announce),
  avis: (id: number, avis: string, motif: string, precision: string) => propositionMoyensApi.avis(id, avis, motif, precision),
};
