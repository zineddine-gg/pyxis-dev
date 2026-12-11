// L6 : accès à l'API du programme des exercices (décret 19-59, art. 47) et des bulletins de veille (art. 21).

import type { AvisPc, Bulletin, BulletinIn, ChoixVeille, Exercice, MotifAnnulation, MotifLeveeVeille } from "../domain/exercices";
import { request } from "./http";

export const exercicesApi = {
  /** Autorité et secrétaire général : les exercices de leur territoire (et des communes de la wilaya). */
  liste: (annee?: number) => request<Exercice[]>(`/api/exercices${annee ? `?annee=${annee}` : ""}`),
  programmer: (date_prevue: string, type_code: string) =>
    request<Exercice>("/api/exercices", { method: "POST", json: { date_prevue, type_code } }),
  annuler: (id: number, motif: MotifAnnulation, precision: string) =>
    request<Exercice>(`/api/exercices/${id}/annuler`, { method: "POST", json: { motif, precision } }),
  /** PCF de la Protection civile (module 1) du territoire : avis sur l'exercice (art. 47). */
  avis: (id: number, avis: AvisPc, precision: string) =>
    request<Exercice>(`/api/exercices/${id}/avis`, { method: "POST", json: { avis, precision } }),
  /** L'autorité redemande l'avis de la Protection civile tant qu'il manque. */
  relancerAvis: (id: number) => request<Exercice>(`/api/exercices/${id}/avis/relancer`, { method: "POST", json: {} }),
  /** L'autorité arrête l'exercice au programme, après l'avis de la Protection civile. */
  arreter: (id: number) => request<Exercice>(`/api/exercices/${id}/arreter`, { method: "POST", json: {} }),
  /** Déclenche le plan du type prévu, en exercice, à partir de la date prévue (exercice arrêté). */
  lancer: (id: number) => request<Exercice>(`/api/exercices/${id}/lancer`, { method: "POST", json: {} }),
};

export const veilleApi = {
  liste: (enCours = false) => request<Bulletin[]>(`/api/veille/bulletins${enCours ? "?en_cours=true" : ""}`),
  choix: () => request<ChoixVeille>("/api/veille/choix"),
  emettre: (data: BulletinIn) => request<Bulletin>("/api/veille/bulletins", { method: "POST", json: data }),
  lever: (id: number, motif: MotifLeveeVeille, precision: string) =>
    request<Bulletin>(`/api/veille/bulletins/${id}/lever`, { method: "POST", json: { motif, precision } }),
};
