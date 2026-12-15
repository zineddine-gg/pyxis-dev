// Suite 5, tâche 34 : cas d'usage de l'analyse de la photo d'un signalement (aide à la vérification, jamais une
// décision). La fiche se met à jour par le flux en direct (événement `analyse_photo`).

import { analysePhotoApi } from "../data/analysePhotoApi";
import { confidentialiteApi } from "../data/donneesApi";
import { enAttente, type AvisCode } from "../domain/analysePhoto";
import { useAnalysePhotoEnDirect, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

/** Analyse de la photo d'un signalement ; `data` vaut null si rien n'est à afficher (fonction désactivée, pas
 * d'analyse, compte qui ne la lit pas). */
export function useAnalysePhoto(signalementId: number, aPhoto: boolean) {
  const etat = useLiveAsync(
    () => (aPhoto ? analysePhotoApi.lire(signalementId) : Promise.resolve(null)),
    [signalementId, aPhoto],
  );
  useAnalysePhotoEnDirect(aPhoto && enAttente(etat.data?.etat), etat.reload);
  return etat;
}

/** Vrai si l'analyse des photos est active sur ce serveur (la notice et la page du citoyen le disent). */
export function useAnalysePhotoActive(): boolean {
  const notice = useAsync(() => confidentialiteApi.notice(), []);
  return notice.data?.analyse_photo_active === true;
}

export const analysePhotoActions = {
  relancer: (id: number) => analysePhotoApi.relancer(id),
  avis: (id: number, avis: AvisCode, motif: string | null, precision: string) =>
    analysePhotoApi.avis(id, avis, motif, precision),
};
