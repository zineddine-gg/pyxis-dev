// Espace du plan (17/12) : état partagé par le menu, le bandeau des plans actifs et l'accueil (voir
// espacePlanContexte.tsx, qui le remplit).

import { createContext, useContext } from "react";
import type { Plan } from "../../domain/orsec";

export type EspacePlanValeur = {
  /** Plans actifs lus par le compte. */
  plans: Plan[];
  /** Plans actifs qui ouvrent un espace au compte. */
  espace: Plan[];
  /** Demandes de déclenchement qui attendent ce compte. */
  demandesEnAttente: number;
  /** Vrai une fois les plans lus (pour ne pas conclure trop tôt qu'un plan n'existe pas). */
  charge: boolean;
  reload: () => void;
};

export const EspacePlanContexte = createContext<EspacePlanValeur>({
  plans: [],
  espace: [],
  demandesEnAttente: 0,
  charge: false,
  reload: () => undefined,
});

export function useEspacePlan(): EspacePlanValeur {
  return useContext(EspacePlanContexte);
}

/** Adresse d'une page pro (« interventions », « zones-surveillees »…) suivie de sa recherche (« ?id=12 »). Hors de
 *  l'espace du plan : l'adresse habituelle. Dans l'espace : la vue de l'espace qui montre cette page, pour ne pas en
 *  sortir sans le dire ; `null` si l'espace ne la montre pas (l'écran n'affiche alors pas de lien). */
/** Ce qui rattache une alerte, une intervention ou une demande à un plan : son signalement (type et commune). */
export type SignalementDuPlan = {
  type_code: string | null;
  commune_id: number | null;
  /** Lot 1 : nature du signalement (exercice) et son exercice du programme. */
  exercice?: boolean;
  exercice_id?: number | null;
};

export type LienPro = (page: string, recherche?: string) => string | null;

export const LienProContexte = createContext<LienPro>((page, recherche = "") => `/pro/${page}${recherche}`);

export function useLienPro(): LienPro {
  return useContext(LienProContexte);
}
