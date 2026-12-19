// Rafraîchissement des écrans ouverts : une action (décision, mission, alerte…) prévient les listes
// et les compteurs qui se rechargent alors d'eux-mêmes.

import { useEffect, useRef, useState, type DependencyList } from "react";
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

/** Suite 11, tâche 87 (décision du chef de projet, point 7) : quand le flux en temps réel est ouvert, il annonce les
 *  changements ; l'interrogation ne s'arrête pas (prudence), elle passe à 60 secondes au plus. Flux coupé : le rythme
 *  de chaque écran est gardé. */
export const INTERVALLE_FLUX_OUVERT_MS = 60_000;

export function intervalleSelonFlux(intervalMs: number, fluxOuvert: boolean): number {
  return fluxOuvert ? Math.max(intervalMs, INTERVALLE_FLUX_OUVERT_MS) : intervalMs;
}

/**
 * Rafraîchissement périodique (D44) : pendant un plan actif, la carte et les tableaux se rechargent toutes les
 * 15 secondes, même sans action locale. L'onglet masqué ne consomme rien ; au retour, l'écran se remet à jour.
 * Suite 11, tâche 87 : 60 secondes quand le flux en temps réel est ouvert.
 */
export function useRafraichissement(actif: boolean, recharger: () => void, intervalDemande = 15_000) {
  const fluxOuvert = useFluxOuvert();
  const intervalMs = intervalleSelonFlux(intervalDemande, fluxOuvert);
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

/* ---------- Suite 2, tâche 14 : la carte du suivi en direct suit le flux en temps réel (tâche 7) ---------- */

const FLUX = "cadm:flux";
const SUIVI = "cadm:suivi";
let fluxEnDirect = false;

/** Le flux en temps réel vient de s'ouvrir ou de se couper. */
export function signalerFlux(ouvert: boolean) {
  if (fluxEnDirect === ouvert) return;
  fluxEnDirect = ouvert;
  window.dispatchEvent(new Event(FLUX));
}

/** Une position du suivi est arrivée : les cartes du suivi ouvertes se rechargent. */
export function annoncerSuivi() {
  window.dispatchEvent(new Event(SUIVI));
}

/** Vrai tant que le flux en temps réel est ouvert. */
export function useFluxOuvert(): boolean {
  const [ouvert, setOuvert] = useState(fluxEnDirect);
  useEffect(() => {
    const surChangement = () => setOuvert(fluxEnDirect);
    window.addEventListener(FLUX, surChangement);
    surChangement();
    return () => window.removeEventListener(FLUX, surChangement);
  }, []);
  return ouvert;
}

/**
 * Carte du suivi : rechargée à chaque position annoncée par le flux ; quand le flux est coupé, l'interrogation
 * périodique (`useRafraichissement`) reprend en secours.
 */
export function useSuiviEnDirect(actif: boolean, recharger: () => void, intervalMs: number) {
  const ouvert = useFluxOuvert();
  const recharge = useRef(recharger);
  useEffect(() => {
    recharge.current = recharger;
  }, [recharger]);
  useEffect(() => {
    if (!actif) return;
    const surPosition = () => {
      if (document.visibilityState !== "hidden") recharge.current();
    };
    window.addEventListener(SUIVI, surPosition);
    return () => window.removeEventListener(SUIVI, surPosition);
  }, [actif]);
  useRafraichissement(actif && !ouvert, recharger, intervalMs);
  return ouvert;
}

/* ---------- Suite 5, tâche 34 : l'analyse d'une photo a changé (événement `analyse_photo` du flux) ---------- */

const ANALYSE_PHOTO = "cadm:analyse-photo";

export function annoncerAnalysePhoto() {
  window.dispatchEvent(new Event(ANALYSE_PHOTO));
}

/**
 * Bloc de l'analyse d'une photo : rechargé à chaque changement annoncé par le flux ; quand le flux est coupé et que
 * l'analyse n'est pas finie, l'interrogation périodique prend le relais.
 */
export function useAnalysePhotoEnDirect(enAttente: boolean, recharger: () => void, intervalMs = 15_000) {
  const ouvert = useFluxOuvert();
  const recharge = useRef(recharger);
  useEffect(() => {
    recharge.current = recharger;
  }, [recharger]);
  useEffect(() => {
    const surChangement = () => {
      if (document.visibilityState !== "hidden") recharge.current();
    };
    window.addEventListener(ANALYSE_PHOTO, surChangement);
    return () => window.removeEventListener(ANALYSE_PHOTO, surChangement);
  }, []);
  useRafraichissement(enAttente && !ouvert, recharger, intervalMs);
}
