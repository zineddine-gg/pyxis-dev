// Cas d'usage du lot L4, tâche A : le PCF décide et envoie ses agents, le PCO lui demande des agents et des moyens, les
// PCF d'un plan s'écrivent. Chaque action prévient les écrans ouverts (announce).

import { demandesPcfApi } from "../data/demandesPcfApi";
import type {
  DemandeInterneIn,
  MotifDecisionPcf,
  MotifRefusPcf,
  MoyenChoisi,
  PhraseMessagePcf,
} from "../domain/demandesPcf";
import { announce, useLiveAsync } from "./live";

/** Renforts d'un autre module à décider et demandes de ses PCO (rien à charger si le compte n'est pas un PCF). */
export const useRenfortsADecider = (actif = true) =>
  useLiveAsync(() => (actif ? demandesPcfApi.renfortsADecider() : Promise.resolve([])), [actif]);
export const useDemandesInternesATraiter = (actif = true) =>
  useLiveAsync(() => (actif ? demandesPcfApi.aTraiter() : Promise.resolve([])), [actif]);
export const useRessourcesPcf = (actif = true) =>
  useLiveAsync(() => (actif ? demandesPcfApi.ressources() : Promise.resolve(null)), [actif]);
export const useOptionsDemandeInterne = (interventionId: number) =>
  useLiveAsync(() => demandesPcfApi.optionsInterne(interventionId), [interventionId]);
export const useFilPcf = (planId: number) => useLiveAsync(() => demandesPcfApi.fil(planId), [planId]);
export const useDecisionsPcf = (planId: number) => useLiveAsync(() => demandesPcfApi.decisions(planId), [planId]);

export const demandesPcfActions = {
  envoyerRenfort: (id: number, agents: number[], moyens: MoyenChoisi[]) =>
    demandesPcfApi.envoyerRenfort(id, agents, moyens).then(announce),
  refuserRenfort: (id: number, motif: MotifRefusPcf, precision: string) =>
    demandesPcfApi.refuserRenfort(id, motif, precision).then(announce),
  demander: (interventionId: number, data: DemandeInterneIn) => demandesPcfApi.demander(interventionId, data).then(announce),
  envoyerInterne: (id: number, agents: number[], moyens: MoyenChoisi[]) =>
    demandesPcfApi.envoyerInterne(id, agents, moyens).then(announce),
  refuserInterne: (id: number, motif: MotifRefusPcf, precision: string) =>
    demandesPcfApi.refuserInterne(id, motif, precision).then(announce),
  ecrire: (planId: number, phrase: PhraseMessagePcf, precision: string) =>
    demandesPcfApi.ecrire(planId, phrase, precision).then(announce),
  decider: (planId: number, motif: MotifDecisionPcf, precision: string, modules: number[]) =>
    demandesPcfApi.decider(planId, motif, precision, modules).then(announce),
};
