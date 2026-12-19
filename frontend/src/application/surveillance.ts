// Cas d'usage de la surveillance des zones (OC-12 C3, D29) : liste filtrée, détail d'une zone, signalements reçus dans
// la zone, changement d'état, missions de surveillance des agents. Un changement prévient les écrans ouverts, qui se
// rechargent.

import { surveillanceApi } from "../data/surveillanceApi";
import type { EtatSurveillance, FiltreSurveillance, MissionMaj } from "../domain/surveillance";
import { announce, useLiveAsync } from "./live";

/** `actif` faux : rien n'est demandé (compte qui ne lit pas la surveillance). */
export const useZonesSurveillance = (filtre: FiltreSurveillance, actif = true) =>
  useLiveAsync(
    () => (actif ? surveillanceApi.liste(filtre === "actives" ? null : filtre) : Promise.resolve([])),
    [filtre, actif],
  );

export const useZoneSurveillance = (zoneId: number | null) =>
  useLiveAsync(() => (zoneId ? surveillanceApi.detail(zoneId) : Promise.resolve(null)), [zoneId]);

/** Signalements reçus dans la zone : seulement si le serveur l'autorise (`peut_voir_signalements`). */
export const useSignalementsZone = (zoneId: number | null, actif: boolean, limit: number, offset: number) =>
  useLiveAsync(
    () => (zoneId && actif ? surveillanceApi.signalements(zoneId, limit, offset) : Promise.resolve(null)),
    [zoneId, actif, limit, offset],
  );

/** Missions de la zone : seulement si le serveur l'autorise (`peut_suivre_missions`). */
export const useMissionsZone = (zoneId: number | null, actif: boolean) =>
  useLiveAsync(() => (zoneId && actif ? surveillanceApi.missions(zoneId) : Promise.resolve(null)), [zoneId, actif]);

/** Agents que le PCO peut envoyer (`peut_envoyer_agents`). */
export const useAgentsMission = (zoneId: number | null, actif: boolean) =>
  useLiveAsync(() => (zoneId && actif ? surveillanceApi.agentsMission(zoneId) : Promise.resolve(null)), [zoneId, actif]);

/** Missions de surveillance de l'agent (« Mes tâches »). */
export const useMesMissionsZone = () => useLiveAsync(() => surveillanceApi.mesMissions(), []);

export const surveillanceActions = {
  changer: (zoneId: number, etat: EtatSurveillance, motifCode: string, precision: string, etatAffiche: EtatSurveillance,
    mesures: string[] = [], mesuresPrecision = "", fermetureReelle = false) =>
    surveillanceApi.changer(zoneId, etat, motifCode, precision, etatAffiche, mesures, mesuresPrecision, fermetureReelle)
      .then(announce),
  demanderInterdiction: (zoneId: number, motifCode: string, precision: string, etatAffiche: EtatSurveillance,
    fermetureReelle = false) =>
    surveillanceApi.demanderInterdiction(zoneId, motifCode, precision, etatAffiche, fermetureReelle).then(announce),
  demanderLevee: (zoneId: number, motifCode: string, precision: string) =>
    surveillanceApi.demanderLevee(zoneId, motifCode, precision).then(announce),
  envoyer: (zoneId: number, code: string, agents: number[], consigne: string) =>
    surveillanceApi.envoyer(zoneId, code, agents, consigne).then(announce),
  majMission: (missionId: number, maj: MissionMaj) => surveillanceApi.majMission(missionId, maj).then(announce),
};
