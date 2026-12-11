// Réglages que chacun fait sur son propre compte : commune du citoyen, disponibilité de l'agent,
// alerte sonore et notifications de l'appareil.

import { authApi } from "../data/authApi";
import { storage } from "../data/storage";
import { announce } from "./live";

const SON_KEY = "cadm-alerte-son";

export const profilActions = {
  /** Le citoyen choisit sa commune : il reçoit les consignes quand elle est en plan. */
  choisirCommune: (communeId: number | null) => authApi.setCommune(communeId).then(announce),
  changerDisponibilite: (disponible: boolean) => authApi.setDisponibilite(disponible).then(announce),
};

export const alertePreferences = {
  sonActive: () => storage.get(SON_KEY) !== "0",
  setSonActive: (value: boolean) => storage.set(SON_KEY, value ? "1" : "0"),
};

/** Notifications de l'appareil (fenêtre du système, même quand l'onglet est en arrière-plan). */
export const notificationsAppareil = {
  disponibles: () => typeof window !== "undefined" && "Notification" in window,
  autorisees: () => notificationsAppareil.disponibles() && Notification.permission === "granted",
  refusees: () => notificationsAppareil.disponibles() && Notification.permission === "denied",
  demander: async (): Promise<boolean> => {
    if (!notificationsAppareil.disponibles()) return false;
    return (await Notification.requestPermission()) === "granted";
  },
};
