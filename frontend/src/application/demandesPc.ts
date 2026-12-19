// Cas d'usage de la suite 9, tâche 66 : le PCF d'un module déclare sa préparation ; la Protection civile demande une
// action de la liste fermée ; le module engage ses agents et rend compte. Chaque action prévient les écrans ouverts.

import { demandesPcApi } from "../data/demandesPcApi";
import type {
  DemandePcIn,
  EtatPreparation,
  MotifAnnulationDpc,
  MotifImpossible,
  MotifPasPret,
  MotifRefusDemandePc,
} from "../domain/demandesPc";
import { announce, useLiveAsync } from "./live";

export const usePreparation = (planId: number) => useLiveAsync(() => demandesPcApi.preparation(planId), [planId]);
export const useDemandesPc = (planId: number) => useLiveAsync(() => demandesPcApi.demandes(planId), [planId]);

export const demandesPcActions = {
  declarer: (planId: number, etat: EtatPreparation, motif: MotifPasPret | null, precision: string) =>
    demandesPcApi.declarer(planId, etat, motif, precision).then(announce),
  demander: (planId: number, data: DemandePcIn) => demandesPcApi.demander(planId, data).then(announce),
  transmettre: (id: number) => demandesPcApi.transmettre(id).then(announce),
  refuser: (id: number, motif: MotifRefusDemandePc, precision: string) =>
    demandesPcApi.refuser(id, motif, precision).then(announce),
  engager: (id: number, agents: number[]) => demandesPcApi.engager(id, agents).then(announce),
  rendreCompte: (id: number, resultat: "faite" | "impossible", motif: MotifImpossible | null, precision: string) =>
    demandesPcApi.rendreCompte(id, resultat, motif, precision).then(announce),
  annuler: (id: number, motif: MotifAnnulationDpc, precision: string) =>
    demandesPcApi.annuler(id, motif, precision).then(announce),
};
