// Suite 7, tâche 51 : cachet et signature de l'autorité. Les images sont protégées : elles passent par l'API avec le
// jeton (jamais par une adresse publique).
import type { ActeCachet, MesImages, SorteImage } from "../domain/cachets";
import { request, requestBlob, upload } from "./http";

export const cachetsApi = {
  moi: () => request<MesImages>("/api/cachets/moi"),
  deposer: (sorte: SorteImage, fichier: File) => {
    const form = new FormData();
    form.append("fichier", fichier);
    return upload<MesImages>(`/api/cachets/moi/${sorte}`, form);
  },
  retirer: (sorte: SorteImage) => request<MesImages>(`/api/cachets/moi/${sorte}`, { method: "DELETE" }),
  monImage: (sorte: SorteImage) => requestBlob(`/api/cachets/moi/${sorte}/image`),
  imageDuPlan: (planId: number, acte: ActeCachet, sorte: SorteImage) =>
    requestBlob(`/api/cachets/plans/${planId}/${acte}/${sorte}`),
};
