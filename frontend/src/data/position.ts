// Position du navigateur et avertissements du navigateur (OC-12 C4, D30). La position reste dans la mémoire de la page :
// elle n'est jamais envoyée au serveur ni enregistrée (loi 18-07). Seul l'accord de la personne est gardé :
// - compte connecté : pour CE compte seulement (localStorage, clé propre au compte), effacé à sa déconnexion ;
// - visiteur sans compte : pour l'onglet seulement (sessionStorage).
// Ainsi, sur un appareil partagé, la personne suivante n'hérite jamais de l'accord d'une autre (choix de l'application).

import type { Coords } from "../domain/geo";
import { sessionStore, storage } from "./storage";

const CLE_ACCORD = "cadm-accord-position-zones";
const cleAccord = (compte: number | null) => `${CLE_ACCORD}:${compte ?? "visiteur"}`;

export type PositionLue = { coords: Coords; precision_m: number };
export type ErreurPosition = "refusee" | "indisponible" | "non_supportee";

export const accordPosition = {
  lire: (compte: number | null): boolean => {
    // Ancienne clé (accord pour tout le navigateur, sans compte) : jamais reprise, effacée.
    storage.remove(CLE_ACCORD);
    return (compte === null ? sessionStore.get(cleAccord(null)) : storage.get(cleAccord(compte))) === "oui";
  },
  donner: (compte: number | null) =>
    compte === null ? sessionStore.set(cleAccord(null), "oui") : storage.set(cleAccord(compte), "oui"),
  retirer: (compte: number | null) =>
    compte === null ? sessionStore.remove(cleAccord(null)) : storage.remove(cleAccord(compte)),
};

/** Suit la position tant que l'accord est donné ; rend la fonction qui arrête le suivi. */
export function suivrePosition(onPosition: (p: PositionLue) => void, onErreur: (e: ErreurPosition) => void): () => void {
  if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
    onErreur("non_supportee");
    return () => undefined;
  }
  const id = navigator.geolocation.watchPosition(
    (pos) => onPosition({ coords: [pos.coords.latitude, pos.coords.longitude], precision_m: Math.round(pos.coords.accuracy) }),
    (err) => onErreur(err.code === err.PERMISSION_DENIED ? "refusee" : "indisponible"),
    { enableHighAccuracy: true, maximumAge: 30_000, timeout: 30_000 },
  );
  return () => navigator.geolocation.clearWatch(id);
}

/** Avertissements du navigateur (en plus du bandeau) : demandés seulement quand le citoyen active l'avertissement. */
export const avertissementNavigateur = {
  disponible: () => typeof window !== "undefined" && "Notification" in window,
  permis: () => avertissementNavigateur.disponible() && Notification.permission === "granted",
  demander: async (): Promise<boolean> => {
    if (!avertissementNavigateur.disponible()) return false;
    if (Notification.permission === "granted") return true;
    if (Notification.permission === "denied") return false;
    try {
      return (await Notification.requestPermission()) === "granted";
    } catch {
      return false;
    }
  },
  montrer: (titre: string, texte: string) => {
    if (!avertissementNavigateur.permis()) return;
    try {
      new Notification(titre, { body: texte, tag: "cadm-zone-interdite" });
    } catch {
      // Certains navigateurs mobiles refusent les notifications hors d'un service worker : le bandeau suffit.
    }
  },
};
