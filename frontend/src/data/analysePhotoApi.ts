// Suite 5, tâche 34 : routes de l'analyse de la photo d'un signalement (tâche 33).

import type { AnalysePhoto, AvisCode } from "../domain/analysePhoto";
import { ApiError, request } from "./http";

export const analysePhotoApi = {
  /** null si la fonction est désactivée, s'il n'y a pas d'analyse ou si le compte ne la lit pas (404). */
  lire: (id: number): Promise<AnalysePhoto | null> =>
    request<AnalysePhoto>(`/api/signalements/${id}/analyse-photo`).catch((e: unknown) => {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }),
  relancer: (id: number) => request<AnalysePhoto>(`/api/signalements/${id}/analyse-photo/relancer`, { method: "POST" }),
  avis: (id: number, avis: AvisCode, motif: string | null, precision: string) =>
    request<AnalysePhoto>(`/api/signalements/${id}/analyse-photo/avis`, {
      method: "PUT",
      json: { avis, motif, precision: precision.trim() || null },
    }),
};
