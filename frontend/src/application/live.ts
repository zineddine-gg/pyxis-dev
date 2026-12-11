// Rafraîchissement des écrans ouverts : une action (décision, mission, alerte…) prévient les listes
// et les compteurs qui se rechargent alors d'eux-mêmes.

import { useEffect, useRef, type DependencyList } from "react";
import { useAsync, type AsyncState } from "./useAsync";

const CHANGED = "cadm:data-changed";

export function announce<T>(result: T): T {
  window.dispatchEvent(new Event(CHANGED));
  return result;
}

export function useLiveAsync<T>(load: () => Promise<T>, deps: DependencyList): AsyncState<T> {
  const state = useAsync(load, deps);
  const { reload } = state;
  useEffect(() => {
    window.addEventListener(CHANGED, reload);
    return () => window.removeEventListener(CHANGED, reload);
  }, [reload]);
  return state;
}

/**
 * Rafraîchissement périodique (D44) : pendant un plan actif, la carte et les tableaux se rechargent toutes les
 * 15 secondes, même sans action locale. L'onglet masqué ne consomme rien ; au retour, l'écran se remet à jour.
 */
export function useRafraichissement(actif: boolean, recharger: () => void, intervalMs = 15_000) {
  const recharge = useRef(recharger);
  useEffect(() => {
    recharge.current = recharger;
  }, [recharger]);
  useEffect(() => {
    if (!actif) return;
    const minuteur = window.setInterval(() => {
      if (document.visibilityState !== "hidden") recharge.current();
    }, intervalMs);
    const surRetour = () => {
      if (document.visibilityState === "visible") recharge.current();
    };
    document.addEventListener("visibilitychange", surRetour);
    return () => {
      window.clearInterval(minuteur);
      document.removeEventListener("visibilitychange", surRetour);
    };
  }, [actif, intervalMs]);
}
