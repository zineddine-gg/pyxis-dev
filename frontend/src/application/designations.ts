// Cas d'usage de l'OC-10 : semestre en cours et préparation du suivant, désignations du secrétaire général et du
// directeur, historique, retards, horloge de démonstration. Chaque action prévient les écrans ouverts (announce), qui
// se rechargent d'eux-mêmes, comme ailleurs.

import { designationsApi, horlogeApi, periodesApi, type DesignerInput } from "../data/designationsApi";
import type { User } from "../domain/auth";
import type { MotifBascule, Periode, PeriodeCode, TypeAvis } from "../domain/designations";
import { announce, useLiveAsync } from "./live";

/** Semestre en cours, prochain semestre, préparation, mode démonstration. Un compte sans rôle n'y a pas accès (403) :
 *  rien n'est demandé pour lui. */
export const useEtatCycle = (user: User | null | undefined) => {
  const sansRole = !user || user.role_code === "sans_role";
  return useLiveAsync(() => (sansRole ? Promise.resolve(null) : periodesApi.etat()), [sansRole]);
};

export const useUnites = (periode: PeriodeCode | null) =>
  useLiveAsync(() => (periode ? designationsApi.unites(periode) : Promise.resolve(null)), [periode]);

export const useMonEquipe = (periode: PeriodeCode | undefined) => useLiveAsync(() => designationsApi.monEquipe(periode), [periode]);

export const useMesDesignations = () => useLiveAsync(() => designationsApi.moi(), []);

export const usePeriodesHistorique = (territoireId: number | null | undefined) =>
  useLiveAsync(() => periodesApi.liste(territoireId), [territoireId]);

export const useAvis = (filtres: { type?: TypeAvis; periode_id?: number; territoire_id?: number | null }, actif = true) => {
  const { type, periode_id, territoire_id } = filtres;
  return useLiveAsync(
    () => (actif ? periodesApi.avis({ type, periode_id, territoire_id }) : Promise.resolve(null)),
    [actif, type, periode_id, territoire_id],
  );
};

export const useHistoriqueDesignations = (
  filtres: { periode_id?: number; module_id?: number; territoire_id?: number | null },
  actif = true,
) => {
  const { periode_id, module_id, territoire_id } = filtres;
  return useLiveAsync(
    () => (actif ? designationsApi.historique({ periode_id, module_id, territoire_id }) : Promise.resolve(null)),
    [actif, periode_id, module_id, territoire_id],
  );
};

export const useHorloge = () => useLiveAsync(() => horlogeApi.get(), []);

export const designationActions = {
  candidats: designationsApi.candidats,
  designer: (input: DesignerInput) => designationsApi.designer(input).then(announce),
  retirer: (id: number, motif: string) => designationsApi.retirer(id, motif).then(announce),
  basculerSuppleant: (id: number, motif: MotifBascule, precision: string | null) =>
    designationsApi.basculerSuppleant(id, motif, precision).then(announce),
  reprendre: () => designationsApi.reprendre().then(announce),
  /** Désignations du compte (écran des comptes de l'administrateur : rôle en lecture seule). */
  duCompte: (compteId: number) => designationsApi.historique({ compte_id: compteId }),
};

export const horlogeActions = {
  avancer: (prochaine: Periode) => horlogeApi.avancer(prochaine).then(announce),
  preparation: (prochaine: Periode) => horlogeApi.preparation(prochaine).then(announce),
  reelle: () => horlogeApi.reelle().then(announce),
};
