// Cas d'usage des évacuations (OC-12 C2, D28). Listes rechargées après chaque action de l'écran (announce) et toutes
// les 30 secondes : un module prévenu voit arriver une évacuation décidée sans recharger la page.

import { evacuationsApi } from "../data/evacuationsApi";
import type {
  DecisionIn,
  EvacuationIn,
  MotifEvacuationNonFaite,
  MotifLevee,
  MotifRefus,
  MotifTraitementAnomalie,
  SignalementAnomalieIn,
} from "../domain/evacuation";
import { announce, useLiveAsync, useRafraichissement } from "./live";
import { useAsync, type AsyncState } from "./useAsync";

const RAFRAICHISSEMENT_MS = 30_000;

function useRafraichi<T>(state: AsyncState<T>): AsyncState<T> {
  // Suite 11, tâche 87 : onglet masqué, rien ; flux en temps réel ouvert, toutes les 60 secondes.
  useRafraichissement(true, state.reload, RAFRAICHISSEMENT_MS);
  return state;
}

export const useEvacuations = (enCours: boolean) =>
  useRafraichi(useLiveAsync(() => evacuationsApi.liste(enCours), [enCours]));

export const useEvacuationsDuPlan = (planId: number) =>
  useRafraichi(useLiveAsync(() => evacuationsApi.duPlan(planId), [planId]));

export const useEvacuation = (id: number | null) =>
  useLiveAsync(() => (id ? evacuationsApi.detail(id) : Promise.resolve(null)), [id]);

/** Formulaire de l'autorité du plan ; `actif` faux : rien n'est demandé. */
export const useOptionsEvacuation = (planId: number, actif: boolean) =>
  useAsync(() => (actif ? evacuationsApi.options(planId) : Promise.resolve(null)), [planId, actif]);

/** L3 : listes du formulaire de déclenchement pour ce type ; rien tant que le type n'exige pas la zone. */
export const useOptionsDeclenchement = (typeCode: string, actif: boolean) =>
  useAsync(() => (actif && typeCode ? evacuationsApi.optionsDeclenchement(typeCode) : Promise.resolve(null)), [typeCode, actif]);

/** Suite 10, tâche 70 : zone proposée (IA ou règles) ; `source` absent : rien n'est demandé. Une fois, sans
 * rafraîchissement : la proposition ne doit pas changer sous les yeux de l'autorité. */
export type SourceZone = { demande: number } | { plan: number } | { declenchement: string };

export function usePropositionZone(source: SourceZone | null) {
  const cle = cleSource(source);
  const etat = useAsync(
    () =>
      (source === null
        ? Promise.resolve(null)
        : "demande" in source
          ? evacuationsApi.propositionZoneDemande(source.demande)
          : "plan" in source
            ? evacuationsApi.propositionZonePlan(source.plan)
            : evacuationsApi.propositionZoneDeclenchement(source.declenchement)
      ).then((proposition) => ({ cle, proposition })),
    [cle],
  );
  // 20/12 : quand la source change (autre type au déclenchement direct), l'ancienne proposition n'est jamais rendue,
  // même un instant : elle placerait la zone de l'ancien type.
  const aJour = etat.data !== undefined && etat.data.cle === cle;
  return {
    data: aJour ? etat.data!.proposition : undefined,
    error: aJour || !etat.loading ? etat.error : null,
    loading: etat.loading || !aJour,
    reload: etat.reload,
  };
}

/** Clé de la source : la proposition est redemandée seulement quand la source change (autre demande, autre type…). */
export function cleSource(source: SourceZone | null): string | null {
  if (source === null) return null;
  if ("demande" in source) return `d${source.demande}`;
  if ("plan" in source) return `p${source.plan}`;
  return `t${source.declenchement}`;
}

/** L3 : « évacuations non faites » encore ouvertes sur ce plan (badge de la console de l'autorité). */
export const useAnomaliesOuvertes = (planId: number) =>
  useRafraichi(useLiveAsync(() => evacuationsApi.anomaliesDuPlan(planId, true), [planId]));

/** IA3 : signalements de l'IA sur les plans lisibles par le compte. */
export const useAnomaliesIA = () => useRafraichi(useLiveAsync(() => evacuationsApi.anomaliesIA(), []));

export const evacuationActions = {
  creer: (planId: number, data: EvacuationIn) => evacuationsApi.creer(planId, data).then(announce),
  decider: (id: number, data: DecisionIn) => evacuationsApi.decider(id, data).then(announce),
  refuser: (id: number, motif: MotifRefus, precision: string) => evacuationsApi.refuser(id, motif, precision).then(announce),
  lever: (id: number, motif: MotifLevee, precision: string) => evacuationsApi.lever(id, motif, precision).then(announce),
  retirer: (id: number) => evacuationsApi.retirer(id).then(announce),
  accuser: (id: number) => evacuationsApi.accuser(id).then(announce),
  signaler: (id: number, data: SignalementAnomalieIn) => evacuationsApi.signaler(id, data).then(announce),
  traiter: (anomalieId: number, motif: MotifTraitementAnomalie, precision: string) =>
    evacuationsApi.traiter(anomalieId, motif, precision).then(announce),
  declarerNonFaite: (planId: number, motif: MotifEvacuationNonFaite, precision: string) =>
    evacuationsApi.declarerNonFaite(planId, motif, precision).then(announce),
  verifierIA: (planId: number) => evacuationsApi.verifierIA(planId).then(announce),
  acquitterIA: (anomalieId: number) => evacuationsApi.acquitterIA(anomalieId).then(announce),
};
