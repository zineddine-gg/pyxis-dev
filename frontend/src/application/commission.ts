// Cas d'usage de la commission du plan ORSEC (OC-12 C1, D27) : plans proposés, réunions d'un plan, actions du
// secrétaire général et des directeurs de module. Chaque action prévient les écrans ouverts (rédaction du plan,
// notifications), qui se rechargent ; pendant une réunion convoquée, l'écran se recharge aussi toutes les 10 secondes
// (présences et remarques en direct).

import { useEffect } from "react";
import { commissionApi } from "../data/commissionApi";
import { redactionApi } from "../data/sprint3Api";
import type { Permission, User } from "../domain/auth";
import { trierPlans, type ConvocationIn, type PlanCommission, type RemarqueIn } from "../domain/commission";
import { announce, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

/** Permissions de rôle qui donnent la liste des plans du territoire (secrétaire général, directeur, autorité). */
const LISTE_DES_PLANS: Permission[] = ["plan_orsec:coordonner", "plan_orsec:approuver", "fiche:rediger"];

/** Plans dont la personne connectée peut voir la commission, celui en rédaction d'abord. Le directeur désigné pour
 *  le prochain semestre, encore sans rôle, n'a pas la liste des plans : ses plans sont ceux de ses fiches. */
export function usePlansCommission(user: User | null) {
  const parRole = !!user && LISTE_DES_PLANS.some((p) => user.permissions.includes(p));
  return useLiveAsync(async (): Promise<PlanCommission[]> => {
    if (!user) return [];
    if (parRole) {
      const plans = await redactionApi.plans();
      return trierPlans(plans.map((p) => ({ id: p.id, libelle: p.libelle, territoire: p.territoire, version: p.version, etat: p.etat })));
    }
    const fiches = await redactionApi.monModule();
    const plans = new Map<number, PlanCommission>();
    for (const f of fiches) {
      if (!plans.has(f.plan_id)) plans.set(f.plan_id, { id: f.plan_id, libelle: f.plan, territoire: null, version: null, etat: f.plan_etat });
    }
    return trierPlans([...plans.values()]);
  }, [user?.id, parRole]);
}

/** Suivi en direct : intervalle de rechargement pendant une réunion convoquée. */
const DIRECT_MS = 10_000;

export function useCommission(planId: number | null) {
  const etat = useLiveAsync(() => (planId ? commissionApi.get(planId) : Promise.resolve(null)), [planId]);
  const ouverte = !!etat.data?.reunions.some((r) => r.etat === "convoquee");
  const { reload } = etat;
  useEffect(() => {
    if (!ouverte) return;
    const minuteur = window.setInterval(reload, DIRECT_MS);
    return () => window.clearInterval(minuteur);
  }, [ouverte, reload]);
  return etat;
}

/** Plan d'une réunion (lien d'une notification : seul l'identifiant de la réunion est connu). Les plans sont essayés
 *  dans l'ordre proposé (celui en rédaction d'abord) ; un plan illisible est passé. Le résultat rappelle la liste des
 *  plans cherchés (`cle`) : un résultat obtenu sur une liste encore incomplète n'est pas pris pour le bon. */
export function usePlanDeReunion(reunionId: number | null, planIds: number[]) {
  const cle = planIds.join(",");
  return useAsync(async (): Promise<{ cle: string; planId: number | null }> => {
    if (!reunionId) return { cle, planId: null };
    for (const id of cle ? cle.split(",").map(Number) : []) {
      try {
        const commission = await commissionApi.get(id);
        if (commission.reunions.some((r) => r.id === reunionId)) return { cle, planId: id };
      } catch {
        // Plan illisible pour ce compte : le suivant.
      }
    }
    return { cle, planId: null };
  }, [reunionId, cle]);
}

export const commissionActions = {
  convoquer: (planId: number, data: ConvocationIn) => commissionApi.convoquer(planId, data).then(announce),
  lecture: (planId: number, reunionId: number) => commissionApi.lecture(planId, reunionId).then(announce),
  presence: (planId: number, reunionId: number) => commissionApi.presence(planId, reunionId).then(announce),
  remarque: (planId: number, reunionId: number, data: RemarqueIn) => commissionApi.remarque(planId, reunionId, data).then(announce),
  retirerRemarque: (planId: number, reunionId: number, remarqueId: number) =>
    commissionApi.retirerRemarque(planId, reunionId, remarqueId).then(announce),
  textePv: (planId: number, reunionId: number, texte: string) => commissionApi.textePv(planId, reunionId, texte).then(announce),
  pointerPour: (planId: number, reunionId: number, ficheId: number) =>
    commissionApi.pointerPour(planId, reunionId, ficheId).then(announce),
  cloturer: (planId: number, reunionId: number, textePv: string) =>
    commissionApi.cloturer(planId, reunionId, textePv).then(announce),
  reconvoquer: (planId: number, reunionId: number, dateReunion: string, lieu: string | null) =>
    commissionApi.reconvoquer(planId, reunionId, dateReunion, lieu).then(announce),
  annuler: (planId: number, reunionId: number, motif: string) => commissionApi.annuler(planId, reunionId, motif).then(announce),
};
