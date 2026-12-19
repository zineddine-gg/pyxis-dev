// Cas d'usage de la suite 9, tâche 67b : réseaux (modules 6, 9, 11), distribution (modules 5 et 9), santé en chiffres
// (module 3), dégâts (module 13). Chaque action prévient les écrans ouverts.

import { outilsTerrainApi as api } from "../data/outilsTerrainApi";
import type { DegatIn, EtatReseau, GraviteDegat, NatureDistribution, QualiteEau, ReseauIn } from "../domain/outilsTerrain";
import { announce, useLiveAsync } from "./live";

const si = <T,>(actif: boolean, load: () => Promise<T>) => (actif ? load() : Promise.resolve(null));

export const useReseaux = (planId: number, actif: boolean) => useLiveAsync(() => si(actif, () => api.reseaux(planId)), [planId, actif]);
export const useDistributions = (planId: number, actif: boolean) =>
  useLiveAsync(() => si(actif, () => api.distributions(planId)), [planId, actif]);
export const useSante = (planId: number, actif: boolean) => useLiveAsync(() => si(actif, () => api.sante(planId)), [planId, actif]);
export const useDegats = (planId: number, actif: boolean) => useLiveAsync(() => si(actif, () => api.degats(planId)), [planId, actif]);

export const terrainActions = {
  creerReseau: (planId: number, data: ReseauIn) => api.creerReseau(planId, data).then(announce),
  etatReseau: (id: number, etat: EtatReseau, qualite: QualiteEau | null, foyers: number | null) =>
    api.etatReseau(id, etat, qualite, foyers).then(announce),
  creerDistribution: (planId: number, nom: string, nature: NatureDistribution, lat: number, lng: number) =>
    api.creerDistribution(planId, nom, nature, lat, lng).then(announce),
  etatDistribution: (id: number, ouvert: boolean, servies: number) => api.etatDistribution(id, ouvert, servies).then(announce),
  ajouterHopital: (planId: number, etablissement: string, total: number, libres: number) =>
    api.ajouterHopital(planId, etablissement, total, libres).then(announce),
  places: (id: number, total: number, libres: number) => api.places(id, total, libres).then(announce),
  evacuer: (planId: number, hopitalId: number, depart: string, blesses: number) =>
    api.evacuer(planId, hopitalId, depart, blesses).then(announce),
  arriver: (id: number) => api.arriver(id).then(announce),
  ajouterDegat: (planId: number, data: DegatIn) => api.ajouterDegat(planId, data).then(announce),
  corrigerDegat: (id: number, gravite: GraviteDegat, nombre: number, cout: number | null) =>
    api.corrigerDegat(id, gravite, nombre, cout).then(announce),
  remettreRapport: (planId: number, observation: string) => api.remettreRapport(planId, observation).then(announce),
};
