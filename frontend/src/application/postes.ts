// Cas d'usage des postes de commandement (L4, EQ02-454). Chaque action prévient les écrans ouverts (announce).

import { postesApi } from "../data/postesApi";
import type {
  EmplacementFixe,
  EmplacementTente,
  MotifDepart,
  MotifDeplacement,
  MotifFermeture,
  PositionSaisie,
} from "../domain/postes";
import { announce, useLiveAsync } from "./live";

export const usePostesPlan = (planId: number) => useLiveAsync(() => postesApi.duPlan(planId), [planId]);

/** Postes ouverts des plans que le compte lit (carte de la situation) ; rien à charger si `actif` est faux. */
export const usePostesCarte = (actif = true) =>
  useLiveAsync(() => (actif ? postesApi.carte() : Promise.resolve([])), [actif]);

export const posteActions = {
  installer: (planId: number, position: PositionSaisie, emplacement: EmplacementTente, precision: string) =>
    postesApi.installer(planId, position, emplacement, precision).then(announce),
  deplacer: (id: number, position: PositionSaisie, motif: MotifDeplacement, precision: string) =>
    postesApi.deplacer(id, position, motif, precision).then(announce),
  fermer: (id: number, motif: MotifFermeture, precision: string) => postesApi.fermer(id, motif, precision).then(announce),
  rejoindre: (id: number) => postesApi.rejoindre(id).then(announce),
  quitter: (id: number, motif: MotifDepart, precision: string) => postesApi.quitter(id, motif, precision).then(announce),
  posteFixe: (
    planId: number,
    position: PositionSaisie,
    emplacement: EmplacementFixe | null,
    motif: MotifDeplacement | null,
    precision: string,
  ) => postesApi.posteFixe(planId, position, emplacement, motif, precision).then(announce),
  changerAccord: (accord: boolean) => postesApi.changerAccord(accord).then(announce),
};
