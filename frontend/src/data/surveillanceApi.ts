// Accès à l'API de la surveillance des zones à risque (OC-12 C3, D29) : liste, détail et historique, changement
// d'état (PCO de la Protection civile), signalements reçus dans la zone (Protection civile) ; missions de surveillance
// confiées aux agents (envoi et suivi par le PCO, « Mes tâches » de l'agent).

import type {
  AgentMission,
  EtatSurveillance,
  MissionMaj,
  MissionZone,
  SignalementsZone,
  ZoneSurveillance,
  ZoneSurveillanceDetail,
} from "../domain/surveillance";
import { request } from "./http";

const base = "/api/zones-risque";

export const surveillanceApi = {
  /** Sans état : zones surveillées et interdites. */
  liste: (etat: EtatSurveillance | null) => request<ZoneSurveillance[]>(`${base}/surveillance`, { query: { etat: etat ?? undefined } }),
  detail: (zoneId: number) => request<ZoneSurveillanceDetail>(`${base}/${zoneId}/surveillance`),
  /** Motif prédéfini et précision dictée ; `etat_actuel` : l'état affiché à l'écran (409 si la zone a changé entre-temps). */
  changer: (zoneId: number, etat: EtatSurveillance, motif_code: string, precision: string, etat_actuel: EtatSurveillance,
    mesures: string[] = [], mesures_precision = "", fermeture_reelle = false) =>
    request<ZoneSurveillanceDetail>(`${base}/${zoneId}/surveillance`, {
      method: "POST",
      json: { etat, motif_code, precision, etat_actuel, mesures, mesures_precision, fermeture_reelle },
    }),
  /** Protection civile : demande d'interdiction au module 2 (zone surveillée). */
  demanderInterdiction: (zoneId: number, motif_code: string, precision: string, etat_actuel: EtatSurveillance,
    fermeture_reelle = false) =>
    request<ZoneSurveillanceDetail>(`${base}/${zoneId}/demande-interdiction`, {
      method: "POST", json: { motif_code, precision, etat_actuel, fermeture_reelle },
    }),
  /** Protection civile : demande de levée au module 2. */
  demanderLevee: (zoneId: number, motif_code: string, precision: string) =>
    request<ZoneSurveillanceDetail>(`${base}/${zoneId}/demande-levee`, { method: "POST", json: { motif_code, precision } }),
  signalements: (zoneId: number, limit: number, offset: number) =>
    request<SignalementsZone>(`${base}/${zoneId}/signalements`, { query: { limit, offset } }),
  missions: (zoneId: number) => request<MissionZone[]>(`${base}/${zoneId}/missions`),
  agentsMission: (zoneId: number) => request<AgentMission[]>(`${base}/${zoneId}/missions/agents`),
  envoyer: (zoneId: number, code: string, agents: number[], consigne: string) =>
    request<MissionZone[]>(`${base}/${zoneId}/missions`, { method: "POST", json: { code, agents, consigne } }),
  mesMissions: () => request<MissionZone[]>("/api/agents/moi/missions-zone"),
  majMission: (missionId: number, maj: MissionMaj) =>
    request<MissionZone>(`/api/missions-zone/${missionId}`, { method: "PATCH", json: maj }),
};
