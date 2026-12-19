// Suite, tâche 13 : envoi de la position pendant le service (choix de l'application, loi 25-11).
//
// - seulement si le serveur dit que le compte est en service (plan déclenché ET compte engagé) ; jamais un citoyen ;
// - GPS seulement avec l'accord du compte (le même que pour les postes de commandement, révocable) ; sans accord, la
//   personne peut choisir son point sur la carte ;
// - rythme : une position toutes les 45 s (entre 30 et 60 s), ou dès que l'appareil a bougé d'environ 50 m (au plus
//   une toutes les 10 s) ;
// - hors ligne : les positions attendent dans une file propre au compte (stockage du navigateur) et partent dans leur
//   ordre au retour du réseau ; le serveur ignore un doublon.

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, RESEAU_CHANGE } from "../data/http";
import { postesApi } from "../data/postesApi";
import { storage } from "../data/storage";
import { suiviGpsApi } from "../data/suiviGpsApi";
import { distanceM, type EtatSuivi, type PositionEnvoyee } from "../domain/suiviGps";

export const INTERVALLE_ENVOI_MS = 45_000;
export const DISTANCE_ENVOI_M = 50;
export const ECART_MIN_MS = 10_000;
const ETAT_MS = 60_000;
const FILE_MAX = 500;
const LOT_MAX = 120;

const cleFile = (compteId: number) => `cadm-suivi-file-${compteId}`;

function lireFile(compteId: number): PositionEnvoyee[] {
  return storage.getJson<PositionEnvoyee[]>(cleFile(compteId), []);
}

function ecrireFile(compteId: number, file: PositionEnvoyee[]): void {
  if (file.length) storage.set(cleFile(compteId), JSON.stringify(file.slice(-FILE_MAX)));
  else storage.remove(cleFile(compteId));
}

export type ErreurSuivi = "gps_refuse" | "gps_indisponible" | "refusee" | null;

export type SuiviPosition = {
  etat: EtatSuivi | null;
  /** Positions gardées hors ligne, pas encore reçues par le serveur. */
  enAttente: number;
  /** Heure de la dernière position reçue par le serveur. */
  derniereEnvoi: string | null;
  erreur: ErreurSuivi;
  message: string | null;
  changerAccord: (accord: boolean) => Promise<void>;
  envoyerPoint: (latitude: number, longitude: number) => Promise<void>;
};

export function useSuiviPosition(compteId: number, suivi: boolean): SuiviPosition {
  const [etat, setEtat] = useState<EtatSuivi | null>(null);
  const [enAttente, setEnAttente] = useState(() => lireFile(compteId).length);
  const [derniereEnvoi, setDerniereEnvoi] = useState<string | null>(null);
  const [erreur, setErreur] = useState<ErreurSuivi>(null);
  const [message, setMessage] = useState<string | null>(null);
  const dernier = useRef<{ pos: PositionEnvoyee; quand: number } | null>(null);
  const fix = useRef<PositionEnvoyee | null>(null);
  const enCours = useRef(false);

  const chargerEtat = useCallback(() => {
    if (!suivi) return;
    suiviGpsApi
      .etat()
      .then((e) => {
        setEtat(e);
        if (e.derniere_position_le) setDerniereEnvoi((d) => (d && d > e.derniere_position_le! ? d : e.derniere_position_le));
      })
      .catch(() => undefined);
  }, [suivi]);

  const envoyer = useCallback(
    async (nouvelles: PositionEnvoyee[]) => {
      const file = [...lireFile(compteId), ...nouvelles];
      ecrireFile(compteId, file);
      setEnAttente(file.length);
      if (enCours.current || !file.length) return;
      enCours.current = true;
      try {
        let reste = file;
        while (reste.length) {
          const lot = reste.slice(0, LOT_MAX);
          try {
            await suiviGpsApi.envoyer(lot);
            setErreur(null);
            setMessage(null);
            setDerniereEnvoi(lot[lot.length - 1].releve_le);
          } catch (err) {
            if (err instanceof ApiError && err.status === 0) break; // hors ligne : la file attend le réseau
            if (err instanceof ApiError && err.status === 409) chargerEtat(); // plus en service, ou GPS sans accord
            setErreur("refusee");
            setMessage(err instanceof Error ? err.message : null);
          }
          reste = reste.slice(lot.length);
          ecrireFile(compteId, reste);
        }
        setEnAttente(reste.length);
      } finally {
        enCours.current = false;
      }
    },
    [compteId, chargerEtat],
  );

  // État du service : au chargement, chaque minute et au retour du réseau.
  useEffect(() => {
    if (!suivi) return;
    chargerEtat();
    const minuteur = window.setInterval(chargerEtat, ETAT_MS);
    const surReseau = () => {
      chargerEtat();
      void envoyer([]);
    };
    window.addEventListener(RESEAU_CHANGE, surReseau);
    window.addEventListener("online", surReseau);
    return () => {
      window.clearInterval(minuteur);
      window.removeEventListener(RESEAU_CHANGE, surReseau);
      window.removeEventListener("online", surReseau);
    };
  }, [suivi, chargerEtat, envoyer]);

  const actif = !!(suivi && etat?.en_service && etat.accord);

  // GPS : seulement en service et avec l'accord du compte.
  useEffect(() => {
    if (!actif) return;
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) return;
    const surFix = (p: GeolocationPosition) => {
      const position: PositionEnvoyee = {
        latitude: Number(p.coords.latitude.toFixed(6)),
        longitude: Number(p.coords.longitude.toFixed(6)),
        source: "gps",
        precision_m: Math.round(p.coords.accuracy),
        releve_le: new Date(p.timestamp || Date.now()).toISOString(),
      };
      fix.current = position;
      setErreur((e) => (e === "gps_refuse" || e === "gps_indisponible" ? null : e));
      const precedent = dernier.current;
      const ecoule = precedent ? p.timestamp - precedent.quand : Infinity;
      const bouge = precedent ? distanceM(precedent.pos, position) >= DISTANCE_ENVOI_M : true;
      if (ecoule >= INTERVALLE_ENVOI_MS || (bouge && ecoule >= ECART_MIN_MS)) {
        dernier.current = { pos: position, quand: p.timestamp || Date.now() };
        void envoyer([position]);
      }
    };
    const surErreur = (e: GeolocationPositionError) =>
      setErreur(e.code === e.PERMISSION_DENIED ? "gps_refuse" : "gps_indisponible");
    const id = navigator.geolocation.watchPosition(surFix, surErreur, {
      enableHighAccuracy: true,
      maximumAge: 15_000,
      timeout: 30_000,
    });
    // Appareil immobile : le navigateur ne donne plus de nouvelle position ; la dernière repart toutes les 45 s.
    const minuteur = window.setInterval(() => {
      const precedent = dernier.current;
      if (!fix.current || (precedent && Date.now() - precedent.quand < INTERVALLE_ENVOI_MS)) return;
      const position = { ...fix.current, releve_le: new Date().toISOString() };
      dernier.current = { pos: position, quand: Date.now() };
      void envoyer([position]);
    }, INTERVALLE_ENVOI_MS);
    return () => {
      navigator.geolocation.clearWatch(id);
      window.clearInterval(minuteur);
    };
  }, [actif, envoyer]);

  const changerAccord = useCallback(
    async (accord: boolean) => {
      await postesApi.changerAccord(accord);
      if (!accord) {
        fix.current = null;
        dernier.current = null;
      }
      chargerEtat();
    },
    [chargerEtat],
  );

  const envoyerPoint = useCallback(
    (latitude: number, longitude: number) =>
      envoyer([{ latitude, longitude, source: "carte", releve_le: new Date().toISOString() }]),
    [envoyer],
  );

  return { etat, enAttente, derniereEnvoi, erreur, message, changerAccord, envoyerPoint };
}
