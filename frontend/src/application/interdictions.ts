// Cas d'usage des zones interdites (OC-12 C4, D30).
// - Citoyen : carte publique des zones interdites, rechargée toutes les minutes ; avertissement « vous êtes dans / près
//   d'une zone interdite » SEULEMENT s'il a donné son accord (bouton explicite, révocable). La position est suivie
//   dans la page et comparée aux zones dans le navigateur ; elle n'est jamais envoyée au serveur (loi 25-11).
// - Module 2 : zones interdites qui lui sont confiées, prise en charge avec ses mesures.

import { useEffect, useMemo, useSyncExternalStore } from "react";
import { interdictionsApi } from "../data/interdictionsApi";
import {
  accordPosition,
  avertissementNavigateur,
  suivrePosition,
  type ErreurPosition,
  type PositionLue,
} from "../data/position";
import {
  cleSituation,
  RAFRAICHISSEMENT_PUBLIC_MS,
  situer,
  type CommunePublique,
  type MesureInterdiction,
  type ZoneSituee,
} from "../domain/interdiction";
import { announce, useLiveAsync, useRafraichissement } from "./live";
import { useAsync } from "./useAsync";

/* ------------------------------------------------------------------ carte publique */

/** Zones interdites (route publique), rechargées toutes les minutes et après une action de l'écran. `actif` faux :
 *  rien n'est demandé (bandeau d'un citoyen qui n'a pas partagé sa position). */
export function useZonesInterdites(actif = true) {
  const state = useLiveAsync(() => (actif ? interdictionsApi.publiques() : Promise.resolve([])), [actif]);
  // Suite 11, tâche 87 : onglet masqué, rien ; flux en temps réel ouvert, toutes les 60 secondes au plus.
  useRafraichissement(actif, state.reload, RAFRAICHISSEMENT_PUBLIC_MS);
  return state;
}

/** Évacuations en cours (route publique), rechargées toutes les minutes comme les zones interdites. */
export function useEvacuationsEnCours() {
  const state = useLiveAsync(() => interdictionsApi.evacuations(), []);
  useRafraichissement(true, state.reload, RAFRAICHISSEMENT_PUBLIC_MS);
  return state;
}

// Les communes ne changent pas pendant la visite : chargées une fois.
let communes: Promise<CommunePublique[]> | null = null;
function chargerCommunes(): Promise<CommunePublique[]> {
  communes ??= interdictionsApi.communes().catch((err) => {
    communes = null;
    throw err;
  });
  return communes;
}

/* ------------------------------------------------------------------ position partagée (accord du citoyen) */

export type PartagePosition = {
  accord: boolean;
  position: PositionLue | null;
  erreur: ErreurPosition | null;
};

// Compte connecté dont l'accord est lu (null : visiteur) ; mis à jour par la session (AuthProvider).
let compte: number | null = null;
let etat: PartagePosition = { accord: accordPosition.lire(null), position: null, erreur: null };
const abonnes = new Set<() => void>();
let arreter: (() => void) | null = null;

function publier(suite: Partial<PartagePosition>) {
  etat = { ...etat, ...suite };
  abonnes.forEach((f) => f());
}

function demarrer() {
  if (arreter || !etat.accord) return;
  arreter = suivrePosition(
    (position) => publier({ position, erreur: null }),
    (erreur) => publier({ erreur }),
  );
}

function stopper() {
  arreter?.();
  arreter = null;
}

function abonner(f: () => void) {
  abonnes.add(f);
  demarrer();
  return () => {
    abonnes.delete(f);
    if (abonnes.size === 0) stopper();
  };
}

export const partagePosition = {
  /** Le citoyen accepte : la position est suivie dans la page ; les avertissements du navigateur sont demandés. */
  activer: async () => {
    accordPosition.donner(compte);
    publier({ accord: true, erreur: null });
    demarrer();
    await avertissementNavigateur.demander();
  },
  /** Le citoyen retire son accord : le suivi s'arrête et la position est oubliée. */
  retirer: () => {
    stopper();
    derniereSituation = "";
    accordPosition.retirer(compte);
    publier({ accord: false, position: null, erreur: null });
  },
  /** Le compte connecté change (connexion, autre compte, fin de session) : on lit l'accord de ce compte-là ; la
   *  position déjà lue est oubliée. */
  changerDeCompte: (id: number | null) => {
    if (id === compte) return;
    compte = id;
    stopper();
    derniereSituation = "";
    publier({ accord: accordPosition.lire(id), position: null, erreur: null });
    if (abonnes.size > 0) demarrer();
  },
  /** Déconnexion : l'accord du compte est effacé, la personne suivante devra donner le sien. */
  oublier: () => {
    partagePosition.retirer();
    partagePosition.changerDeCompte(null);
  },
};

export function usePartagePosition(): PartagePosition {
  return useSyncExternalStore(abonner, () => etat, () => etat);
}

// Dernière situation signalée par le navigateur, commune à tous les écrans ouverts (bandeau et page des alertes) : un
// seul avertissement par changement.
let derniereSituation = "";

/** Zones où se trouve le citoyen, ou près desquelles il est (rien sans son accord). Un avertissement du navigateur part
 *  quand cette liste change (pas à chaque position reçue). */
export function useAvertissementZones(titre: (z: ZoneSituee) => string, texte: (z: ZoneSituee) => string): {
  partage: PartagePosition;
  situees: ZoneSituee[];
} {
  const partage = usePartagePosition();
  const zones = useZonesInterdites(partage.accord);
  const toutes = useAsync(() => (partage.accord ? chargerCommunes() : Promise.resolve([])), [partage.accord]);
  const position = partage.position?.coords ?? null;
  const situees = useMemo(
    () => (partage.accord && position && zones.data ? situer(position, zones.data, toutes.data ?? []) : []),
    [partage.accord, position, zones.data, toutes.data],
  );
  const cle = cleSituation(situees);
  useEffect(() => {
    if (cle === derniereSituation) return;
    derniereSituation = cle;
    if (situees.length > 0) avertissementNavigateur.montrer(titre(situees[0]), texte(situees[0]));
    // Seulement quand la situation change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle]);
  return { partage, situees };
}

/* ------------------------------------------------------------------ module 2 */

export const useChargesInterdiction = (ouvertes: boolean) =>
  useLiveAsync(() => interdictionsApi.charges(ouvertes), [ouvertes]);

export const useChargeInterdiction = (id: number | null) =>
  useLiveAsync(() => (id ? interdictionsApi.charge(id) : Promise.resolve(null)), [id]);

export const interdictionActions = {
  prendre: (id: number, mesures: MesureInterdiction[], precision: string) =>
    interdictionsApi.prendre(id, mesures, precision).then(announce),
};
