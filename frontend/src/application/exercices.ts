// L6 : cas d'usage du programme des exercices et des bulletins de veille. Chaque action prévient les écrans ouverts.

import { exercicesApi, veilleApi } from "../data/exercicesApi";
import type { AvisPc, BulletinIn, MotifAnnulation, MotifInterruption, MotifLeveeVeille, SignalementExerciceIn } from "../domain/exercices";
import { announce, useLiveAsync } from "./live";

export const useExercices = (annee?: number) => useLiveAsync(() => exercicesApi.liste(annee), [annee]);

export const exerciceActions = {
  programmer: (date: string, type: string) => exercicesApi.programmer(date, type).then(announce),
  annuler: (id: number, motif: MotifAnnulation, precision: string) => exercicesApi.annuler(id, motif, precision).then(announce),
  lancer: (id: number) => exercicesApi.lancer(id).then(announce),
  avis: (id: number, avis: AvisPc, precision: string) => exercicesApi.avis(id, avis, precision).then(announce),
  arreter: (id: number) => exercicesApi.arreter(id).then(announce),
  relancerAvis: (id: number) => exercicesApi.relancerAvis(id).then(announce),
  signaler: (id: number, data: SignalementExerciceIn) => exercicesApi.signaler(id, data).then(announce),
  terminer: (id: number) => exercicesApi.terminer(id).then(announce),
  interrompre: (id: number, motif: MotifInterruption, precision: string) => exercicesApi.interrompre(id, motif, precision).then(announce),
  // Suite 9, tâche 65 : le pilote recalcule la note et constate les actions que la machine ne voit pas.
  recalculer: (id: number) => exercicesApi.recalculer(id).then(announce),
  constater: (id: number, code: string, fait: boolean) => exercicesApi.constater(id, code, fait).then(announce),
  // Suite 9, tâche 68 : scénario de l'exercice (pilote).
  genererScenario: (id: number, langue: string) => exercicesApi.genererScenario(id, langue).then(announce),
  validerScenario: (id: number, approuver: boolean, communeId: number | null) =>
    exercicesApi.validerScenario(id, approuver, communeId).then(announce),
  demarrer: (id: number) => exercicesApi.demarrer(id).then(announce),
};

/** Suite 9, tâche 65 : bilan d'un exercice terminé, chargé à l'ouverture. */
export const useBilanExercice = (id: number, actif: boolean) =>
  useLiveAsync(() => (actif ? exercicesApi.bilan(id) : Promise.resolve(null)), [id, actif]);
export const useConstatsExercice = (id: number, actif: boolean) =>
  useLiveAsync(() => (actif ? exercicesApi.constats(id) : Promise.resolve([])), [id, actif]);
export const useMesNotesExercice = () => useLiveAsync(() => exercicesApi.mesNotes(), []);

/** Suite 9, tâche 68 : scénario de l'exercice, lu par le pilote seulement. */
export const useScenarioExercice = (id: number, actif: boolean) =>
  useLiveAsync(() => (actif ? exercicesApi.scenario(id) : Promise.resolve(null)), [id, actif]);

/** Suite 13, tâche 102 : rapports d'exercice (art. 48) et communes sans exercice dans l'année (art. 47). */
export const useRapportsExercice = () => useLiveAsync(() => exercicesApi.rapports(), []);
export const useRapportExercice = (id: number) => useLiveAsync(() => exercicesApi.rapport(id), [id]);
export const useSansExercice = (annee: number, actif: boolean) =>
  useLiveAsync(() => (actif ? exercicesApi.sansExercice(annee) : Promise.resolve(null)), [annee, actif]);

/** Lot 1 : signalements envoyés par le pilote (lecture seulement s'il pilote l'exercice). */
export const useSignalementsExercice = (id: number | null) =>
  useLiveAsync(() => (id ? exercicesApi.signalements(id) : Promise.resolve([])), [id]);

export const useBulletins = (enCours = false) => useLiveAsync(() => veilleApi.liste(enCours), [enCours]);
export const useChoixVeille = (actif: boolean) =>
  useLiveAsync(() => (actif ? veilleApi.choix() : Promise.resolve(null)), [actif]);

export const veilleActions = {
  emettre: (data: BulletinIn) => veilleApi.emettre(data).then(announce),
  lever: (id: number, motif: MotifLeveeVeille, precision: string) => veilleApi.lever(id, motif, precision).then(announce),
};
