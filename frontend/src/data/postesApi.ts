// Accès à l'API des postes de commandement (L4, EQ02-453) : tente du PCO, poste fixe du PCF, accord de géolocalisation.

import type {
  AccordPosition,
  EmplacementFixe,
  EmplacementTente,
  MotifDepart,
  MotifDeplacement,
  MotifFermeture,
  PositionSaisie,
  PosteCarte,
  PosteCommandement,
  PostesPlan,
  PresenceTente,
} from "../domain/postes";
import { request } from "./http";

const poste = (id: number) => `/api/postes-commandement/${id}`;

export const postesApi = {
  duPlan: (planId: number) => request<PostesPlan>(`/api/plans/${planId}/postes`),
  carte: () => request<PosteCarte[]>("/api/postes-commandement"),
  installer: (planId: number, position: PositionSaisie, emplacement: EmplacementTente, precision: string) =>
    request<PosteCommandement>(`/api/plans/${planId}/postes/tentes`, { method: "POST", json: { position, emplacement, precision } }),
  deplacer: (id: number, position: PositionSaisie, motif: MotifDeplacement, precision: string) =>
    request<PosteCommandement>(`${poste(id)}/deplacer`, { method: "POST", json: { position, motif, precision } }),
  fermer: (id: number, motif: MotifFermeture, precision: string) =>
    request<PosteCommandement>(`${poste(id)}/fermer`, { method: "POST", json: { motif, precision } }),
  rejoindre: (id: number) => request<PresenceTente>(`${poste(id)}/rejoindre`, { method: "POST", json: {} }),
  quitter: (id: number, motif: MotifDepart, precision: string) =>
    request<PresenceTente>(`${poste(id)}/quitter`, { method: "POST", json: { motif, precision } }),
  posteFixe: (
    planId: number,
    position: PositionSaisie,
    emplacement: EmplacementFixe | null,
    motif: MotifDeplacement | null,
    precision: string,
  ) =>
    request<PosteCommandement>(`/api/plans/${planId}/postes/fixe`, {
      method: "PUT",
      json: { position, emplacement, motif, precision },
    }),
  accord: () => request<AccordPosition>("/api/postes-commandement/accord-position"),
  changerAccord: (accord: boolean) =>
    request<AccordPosition>("/api/postes-commandement/accord-position", { method: "PUT", json: { accord } }),
};

export type ErreurGps = "refusee" | "indisponible" | "non_supportee";

/** Lit une fois la position de l'appareil (appelé seulement après l'accord du responsable). */
export function positionAppareil(): Promise<PositionSaisie> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
      reject(new Error("non_supportee" satisfies ErreurGps));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        resolve({
          latitude: Number(pos.coords.latitude.toFixed(6)),
          longitude: Number(pos.coords.longitude.toFixed(6)),
          source: "gps",
          precision_m: Math.round(pos.coords.accuracy),
        }),
      (err) => reject(new Error((err.code === err.PERMISSION_DENIED ? "refusee" : "indisponible") satisfies ErreurGps)),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20_000 },
    );
  });
}
