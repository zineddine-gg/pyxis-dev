// Suite 7, tâche 51 : cachet et signature de l'autorité (profil) et copies figées sur le plan (fiche 10).
import { useEffect, useState } from "react";
import { cachetsApi } from "../data/cachetsApi";
import { redactionApi } from "../data/sprint3Api";
import type { ActeCachet, SorteImage } from "../domain/cachets";
import { announce, useLiveAsync } from "./live";

export function useMesImages() {
  return useLiveAsync(() => cachetsApi.moi(), []);
}

export const cachetActions = {
  deposer: (sorte: SorteImage, fichier: File) => cachetsApi.deposer(sorte, fichier).then(announce),
  retirer: (sorte: SorteImage) => cachetsApi.retirer(sorte).then(announce),
};

/** URL locale d'une image protégée (lue avec le jeton) ; null tant qu'elle n'est pas chargée ou si elle manque. */
function useImageProtegee(charger: (() => Promise<Blob>) | null, cle: string): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!charger) return;
    let objectUrl: string | null = null;
    let alive = true;
    charger()
      .then((blob) => {
        if (!alive) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => alive && setUrl(null));
    return () => {
      alive = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      setUrl(null);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle]);
  return url;
}

/** Image du profil ; `version` (date du dépôt) force la relecture après un remplacement. */
export function useMonImage(sorte: SorteImage, version: string | null): string | null {
  return useImageProtegee(version ? () => cachetsApi.monImage(sorte) : null, `${sorte}|${version ?? ""}`);
}

/** Suite 13, tâche 100 : image jointe comme synthèse de l'analyse des risques (`version` : date du dépôt). */
export function useImageSynthese(planId: number | null, version: string | null): string | null {
  return useImageProtegee(planId && version ? () => redactionApi.imageSynthese(planId) : null, `synthese|${planId}|${version}`);
}

/** Copie figée sur le plan ; rien n'est demandé si l'acte n'a pas d'image de cette sorte. */
export function useImageDuPlan(planId: number, acte: ActeCachet, sorte: SorteImage, presente: boolean): string | null {
  return useImageProtegee(presente ? () => cachetsApi.imageDuPlan(planId, acte, sorte) : null,
    `${planId}|${acte}|${sorte}|${presente}`);
}
