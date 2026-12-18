// Suite 9, tâche 67b : accès à l'API des outils métier des modules 6, 9, 11, 5, 3 et 13.

import type {
  Degat,
  DegatIn,
  DegatsPlan,
  DistributionsPlan,
  EtatReseau,
  EtatReseauSecteur,
  EvacuationSanitaire,
  GraviteDegat,
  Hopital,
  NatureDistribution,
  PointDistribution,
  QualiteEau,
  RapportDegats,
  ReseauIn,
  ReseauxPlan,
  SantePlan,
} from "../domain/outilsTerrain";
import { request } from "./http";

const plan = (id: number) => `/api/plans/${id}`;
const post = <T>(url: string, json: unknown) => request<T>(url, { method: "POST", json });

export const outilsTerrainApi = {
  reseaux: (planId: number) => request<ReseauxPlan>(`${plan(planId)}/reseaux`),
  creerReseau: (planId: number, data: ReseauIn) => post<EtatReseauSecteur>(`${plan(planId)}/reseaux`, data),
  etatReseau: (id: number, etat: EtatReseau, qualite: QualiteEau | null, foyers_touches: number | null) =>
    post<EtatReseauSecteur>(`/api/reseaux/${id}/etat`, { etat, qualite, foyers_touches }),
  distributions: (planId: number) => request<DistributionsPlan>(`${plan(planId)}/distributions`),
  creerDistribution: (planId: number, nom: string, nature: NatureDistribution, latitude: number, longitude: number) =>
    post<PointDistribution>(`${plan(planId)}/distributions`, { nom, nature, latitude, longitude }),
  etatDistribution: (id: number, ouvert: boolean, personnes_servies: number) =>
    post<PointDistribution>(`/api/distributions/${id}/etat`, { ouvert, personnes_servies }),
  sante: (planId: number) => request<SantePlan>(`${plan(planId)}/sante`),
  ajouterHopital: (planId: number, etablissement: string, lits_total: number, lits_libres: number) =>
    post<Hopital>(`${plan(planId)}/sante/hopitaux`, { etablissement, lits_total, lits_libres }),
  places: (id: number, lits_total: number, lits_libres: number) =>
    post<Hopital>(`/api/sante/hopitaux/${id}/places`, { lits_total, lits_libres }),
  evacuer: (planId: number, hopital_id: number, depart: string, blesses: number) =>
    post<EvacuationSanitaire>(`${plan(planId)}/sante/evacuations`, { hopital_id, depart, blesses }),
  arriver: (id: number) => post<EvacuationSanitaire>(`/api/sante/evacuations/${id}/arriver`, {}),
  degats: (planId: number) => request<DegatsPlan>(`${plan(planId)}/degats`),
  ajouterDegat: (planId: number, data: DegatIn) => post<Degat>(`${plan(planId)}/degats`, data),
  corrigerDegat: (id: number, gravite: GraviteDegat, nombre: number, cout_estime: number | null) =>
    post<Degat>(`/api/degats/${id}`, { gravite, nombre, cout_estime }),
  remettreRapport: (planId: number, observation: string) =>
    post<RapportDegats>(`${plan(planId)}/degats/rapport`, { observation }),
};
