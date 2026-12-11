// L6 : cas d'usage du programme des exercices et des bulletins de veille. Chaque action prévient les écrans ouverts.

import { exercicesApi, veilleApi } from "../data/exercicesApi";
import type { AvisPc, BulletinIn, MotifAnnulation, MotifLeveeVeille } from "../domain/exercices";
import { announce, useLiveAsync } from "./live";

export const useExercices = (annee?: number) => useLiveAsync(() => exercicesApi.liste(annee), [annee]);

export const exerciceActions = {
  programmer: (date: string, type: string) => exercicesApi.programmer(date, type).then(announce),
  annuler: (id: number, motif: MotifAnnulation, precision: string) => exercicesApi.annuler(id, motif, precision).then(announce),
  lancer: (id: number) => exercicesApi.lancer(id).then(announce),
  avis: (id: number, avis: AvisPc, precision: string) => exercicesApi.avis(id, avis, precision).then(announce),
  arreter: (id: number) => exercicesApi.arreter(id).then(announce),
  relancerAvis: (id: number) => exercicesApi.relancerAvis(id).then(announce),
};

export const useBulletins = (enCours = false) => useLiveAsync(() => veilleApi.liste(enCours), [enCours]);
export const useChoixVeille = (actif: boolean) =>
  useLiveAsync(() => (actif ? veilleApi.choix() : Promise.resolve(null)), [actif]);

export const veilleActions = {
  emettre: (data: BulletinIn) => veilleApi.emettre(data).then(announce),
  lever: (id: number, motif: MotifLeveeVeille, precision: string) => veilleApi.lever(id, motif, precision).then(announce),
};
