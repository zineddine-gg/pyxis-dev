// Hors ligne (BF22, D5 et D6), d'abord pour l'agent, pour tous les comptes depuis la suite 12, tâche 95 : consultation des dernières données reçues, actions mises en file
// sans réseau puis envoyées seules, dans l'ordre et avec leur heure réelle, au retour de la connexion.
// Le serveur n'applique chaque action qu'une fois (identifiant unique) et refuse avec un motif celle qui n'est
// plus possible (intervention close, plan levé) : le refus reste affiché à l'agent, rien n'est perdu en silence.

import { useCallback, useEffect, useState, type DependencyList } from "react";
import { ApiError, envoyerRequeteGardee, heureCopieGardee, reseau, RESEAU_CHANGE } from "../data/http";
import {
  FILE_CHANGEE,
  fileEnvois,
  memoire,
  nouvelIdentifiant,
  proprietaire,
  type Envoi,
  type TypeEnvoi,
} from "../data/horsLigne";
import { interdictionsApi } from "../data/interdictionsApi";
import { agentApi, plansApi } from "../data/orsecApi";
import { outilsMetierApi } from "../data/outilsMetierApi";
import type { Appel, EtatAffectation, EtatMission, NiveauAlerte, Tache } from "../domain/orsec";
import { announce, useLiveAsync } from "./live";

export type { Envoi } from "../data/horsLigne";

/* ------------------------------------------------------------------ état du réseau */

/** Le serveur local répond-il ? (faux dès qu'un appel échoue, vrai dès qu'un appel passe) */
export function useJoignable(): boolean {
  const [joignable, setJoignable] = useState(reseau.joignable);
  useEffect(() => {
    const maj = () => setJoignable(reseau.joignable());
    window.addEventListener(RESEAU_CHANGE, maj);
    return () => window.removeEventListener(RESEAU_CHANGE, maj);
  }, []);
  return joignable;
}

/* ------------------------------------------------------------------ données gardées (D5) */

export type GardeeState<T> = {
  data: T | undefined;
  error: string | null;
  loading: boolean;
  reload: () => void;
  /** Heure de la dernière mise à jour reçue du serveur. */
  majLe: string | null;
  /** Vrai quand l'écran montre les données gardées faute de joindre le serveur. */
  horsLigne: boolean;
};

/**
 * Comme useLiveAsync, mais la dernière réponse est gardée sur le téléphone : sans réseau, l'écran affiche ces données
 * avec leur heure au lieu d'une erreur. Sans compte connecté, rien n'est gardé.
 */
export function useLiveGardee<T>(nom: string, load: () => Promise<T>, deps: DependencyList): GardeeState<T> {
  const state = useLiveAsync(async () => {
    try {
      const data = await load();
      // Suite 12, tâche 95 : la lecture elle-même a pu venir de la copie de l'appareil (serveur injoignable).
      const copie = heureCopieGardee(data);
      if (copie) return { data, le: copie, horsLigne: true };
      const gardee = memoire.set(nom, data);
      return { data, le: gardee.le, horsLigne: false };
    } catch (err) {
      const gardee = memoire.get<T>(nom);
      if (gardee && err instanceof ApiError && err.status === 0) return { data: gardee.data, le: gardee.le, horsLigne: true };
      throw err;
    }
  }, deps);
  const { reload } = state;
  useEffect(() => {
    // Le serveur répond de nouveau : l'écran se met à jour de lui-même.
    const maj = () => reseau.joignable() && reload();
    window.addEventListener(RESEAU_CHANGE, maj);
    return () => window.removeEventListener(RESEAU_CHANGE, maj);
  }, [reload]);
  return {
    data: state.data?.data,
    error: state.error,
    loading: state.loading,
    reload,
    majLe: state.data?.le ?? null,
    horsLigne: state.data?.horsLigne ?? false,
  };
}

/* ------------------------------------------------------------------ file des envois (D6) */

/**
 * Envoi direct (le serveur répond) : seulement l'identifiant, l'heure du serveur fait foi et l'horloge du téléphone
 * n'entre pas en jeu. Envoi différé : l'heure de l'action et celle de l'envoi selon le téléphone, pour que le serveur
 * corrige le décalage de son horloge.
 */
function envoyerAuServeur(e: Envoi, direct: boolean): Promise<unknown> {
  const envoi = direct
    ? { action_id: e.action_id }
    : { action_id: e.action_id, fait_le: e.fait_le, envoye_le: new Date().toISOString() };
  switch (e.type) {
    case "tache":
      return agentApi.updateTask(e.cible, { ...(e.corps as { etat?: EtatAffectation; compte_rendu?: string }), ...envoi });
    case "mission":
      return agentApi.updateMission(e.cible, e.corps.etat as EtatMission, envoi);
    case "alerte":
      return agentApi.alertPco(e.cible, e.corps.niveau as NiveauAlerte, String(e.corps.message ?? ""), envoi);
    case "appel_confirmer":
      return agentApi.confirmCall(e.cible, envoi);
    case "appel_decliner":
      return agentApi.declineCall(e.cible, envoi);
    case "requete":
      // Suite 12, tâche 95 : action de suivi d'un autre compte, renvoyée telle quelle avec son identifiant et ses heures.
      return envoyerRequeteGardee(e);
  }
}

/**
 * Le serveur a répondu sans accepter l'action, et la renvoyer n'y changera rien (motif métier, ou erreur du serveur) :
 * elle est montrée au lieu de bloquer la file. Réseau coupé (0), session expirée (401), délai (408), action encore en
 * cours de traitement (425), trop d'envois (429) ou serveur momentanément indisponible (503) : l'action reste en attente.
 */
const A_REESSAYER = [401, 408, 425, 429, 503];

function estUnRefus(err: unknown): err is ApiError {
  return err instanceof ApiError && err.status >= 400 && !A_REESSAYER.includes(err.status);
}

// Envois directs partis et pas encore revenus : la synchronisation ne les double pas et respecte l'ordre.
const enVol = new Set<string>();
let synchronisation: Promise<void> | null = null;

async function envoyerLaFile(): Promise<void> {
  let change = false;
  try {
    for (const envoi of fileEnvois.lister()) {
      if (envoi.statut !== "en_attente") continue;
      if (enVol.has(envoi.action_id)) break;
      try {
        await envoyerAuServeur(envoi, false);
        fileEnvois.retirer(envoi.action_id);
        change = true;
      } catch (err) {
        if (!estUnRefus(err)) break;
        fileEnvois.refuser(envoi.action_id, err.message);
        change = true;
      }
    }
  } finally {
    if (change) announce(null);
  }
}

/** Envoie les actions en attente, dans l'ordre ; s'arrête au premier échec de réseau. Un seul envoi à la fois. */
export function synchroniser(): Promise<void> {
  if (!synchronisation) {
    synchronisation = envoyerLaFile().finally(() => {
      synchronisation = null;
    });
  }
  return synchronisation;
}

const enAttente = () => fileEnvois.lister().filter((e) => e.statut === "en_attente");

/**
 * Lance la synchronisation automatique (tout compte connecté) : au retour du réseau, à chaque action mise en file, et
 * toutes les 10 secondes tant qu'il reste des envois (le Wi-Fi peut revenir sans que le navigateur le signale).
 */
export function demarrerSynchronisation(): () => void {
  const essayer = () => {
    if (enAttente().length > 0) void synchroniser();
  };
  const perdu = () => reseau.horsLigne();
  window.addEventListener("online", essayer);
  window.addEventListener("offline", perdu);
  window.addEventListener(RESEAU_CHANGE, essayer);
  window.addEventListener(FILE_CHANGEE, essayer);
  const minuteur = window.setInterval(essayer, 10_000);
  essayer();
  return () => {
    window.removeEventListener("online", essayer);
    window.removeEventListener("offline", perdu);
    window.removeEventListener(RESEAU_CHANGE, essayer);
    window.removeEventListener(FILE_CHANGEE, essayer);
    window.clearInterval(minuteur);
  };
}

/**
 * Fait une action de l'agent. Elle est d'abord écrite sur le téléphone (jamais seulement en mémoire), puis envoyée
 * tout de suite si le serveur répond et que rien n'attend avant elle ; sinon elle attend son tour dans la file.
 * Renvoie `differe` si elle attend. Un refus du serveur à l'envoi direct est montré tout de suite, comme avant.
 */
export async function executer(type: TypeEnvoi, cible: number, corps: Record<string, unknown>, libelle: string): Promise<{ differe: boolean }> {
  const envoi: Envoi = {
    action_id: nouvelIdentifiant(),
    type,
    cible,
    corps,
    fait_le: new Date().toISOString(),
    libelle,
    statut: "en_attente",
  };
  if (proprietaire() === null) {
    // Sans compte rattaché, rien n'est gardé sur l'appareil : envoi direct seulement.
    await envoyerAuServeur(envoi, true);
    announce(null);
    return { differe: false };
  }
  const direct = enAttente().length === 0 && reseau.joignable();
  fileEnvois.ajouter(envoi);
  if (!direct) {
    void synchroniser();
    return { differe: true };
  }
  enVol.add(envoi.action_id);
  try {
    await envoyerAuServeur(envoi, true);
    fileEnvois.retirer(envoi.action_id);
    announce(null);
    return { differe: false };
  } catch (err) {
    if (estUnRefus(err)) {
      fileEnvois.retirer(envoi.action_id);
      throw err;
    }
    // Réseau coupé ou délai dépassé : l'action reste dans la file, avec le même identifiant (si l'envoi est arrivé
    // malgré tout, le serveur ne l'appliquera pas deux fois).
    return { differe: true };
  } finally {
    enVol.delete(envoi.action_id);
  }
}

export function useFileEnvois(): { envois: Envoi[]; retirer: (actionId: string) => void; reessayer: () => void } {
  const [envois, setEnvois] = useState<Envoi[]>(fileEnvois.lister);
  useEffect(() => {
    const maj = () => setEnvois(fileEnvois.lister());
    window.addEventListener(FILE_CHANGEE, maj);
    window.addEventListener("storage", maj);
    return () => {
      window.removeEventListener(FILE_CHANGEE, maj);
      window.removeEventListener("storage", maj);
    };
  }, []);
  const retirer = useCallback((actionId: string) => fileEnvois.retirer(actionId), []);
  const reessayer = useCallback(() => void synchroniser(), []);
  return { envois, retirer, reessayer };
}

/* ------------------------------------------------------------------ affichage des actions en attente */

export type TacheVue = Tache & { enAttente: Envoi[] };
export type AppelVue = Appel & { enAttente: Envoi[] };

/** Les tâches telles que l'agent les a laissées : ses actions en attente sont déjà appliquées à l'écran. */
export function tachesVues(taches: Tache[], envois: Envoi[]): TacheVue[] {
  return taches.map((t) => {
    const miens = envois.filter((e) => e.statut === "en_attente" && (e.type === "tache" || e.type === "alerte") && e.cible === t.id);
    // Missions de renfort cochées sans réseau : affichées comme l'agent les a laissées.
    const missions = envois.filter((e) => e.statut === "en_attente" && e.type === "mission");
    const renforts = t.renforts?.map((r) => ({
      ...r,
      missions: r.missions.map((m) => {
        const derniere = missions.filter((e) => e.cible === m.id).at(-1);
        return derniere ? { ...m, etat: derniere.corps.etat as EtatMission } : m;
      }),
    }));
    let vue: TacheVue = { ...t, renforts, enAttente: miens };
    for (const e of miens) {
      if (e.type === "tache") {
        const corps = e.corps as { etat?: EtatAffectation; compte_rendu?: string };
        vue = { ...vue, etat: corps.etat ?? vue.etat, compte_rendu: corps.compte_rendu ?? vue.compte_rendu };
      } else {
        vue = { ...vue, alerte: { niveau: e.corps.niveau as NiveauAlerte, message: String(e.corps.message ?? ""), le: e.fait_le } };
      }
    }
    return vue;
  });
}

export function appelsVus(appels: Appel[], envois: Envoi[]): AppelVue[] {
  return appels.map((a) => {
    const miens = envois.filter((e) => e.statut === "en_attente" && e.type.startsWith("appel_") && e.cible === a.id);
    const dernier = miens.at(-1);
    const etat = dernier ? (dernier.type === "appel_confirmer" ? "confirme" : "indisponible") : a.etat;
    return { ...a, etat, enAttente: miens };
  });
}

/* ------------------------------------------------------------------ citoyen (suite 12, tâche 95) */

/**
 * Le citoyen garde de quoi se protéger sans réseau, même s'il n'a jamais ouvert ces écrans : consignes, abris ouverts
 * (places libres), routes coupées, communiqués, zones interdites, situation publique et risques de sa commune. Lu à la
 * connexion, en arrière-plan ; un échec ne change rien (la copie précédente reste).
 */
export function prechargerCitoyen(communeId: number | null | undefined): void {
  const lectures: Promise<unknown>[] = [
    interdictionsApi.consignes(),
    interdictionsApi.publiques(),
    outilsMetierApi.citoyen(),
    plansApi.publique(),
  ];
  if (communeId) lectures.push(interdictionsApi.risquesCommune(communeId));
  void Promise.allSettled(lectures);
}
