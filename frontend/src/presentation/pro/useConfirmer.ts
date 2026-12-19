// Suite 11, tâche 89b : question « Êtes-vous sûr ? » de l'espace pro, dans une fenêtre traduite (français ou arabe,
// sens de lecture compris) au lieu de la boîte du navigateur (window.confirm), dont les boutons restent dans la langue
// du téléphone.

import { createContext, useContext } from "react";

export type OptionsConfirmer = {
  /** Libellé du bouton qui confirme ; défaut : « Confirmer ». */
  confirmer?: string;
  /** Action qui supprime, arrête ou retire : bouton rouge. */
  danger?: boolean;
};

export type Confirmer = (message: string, options?: OptionsConfirmer) => Promise<boolean>;

export const ConfirmerContext = createContext<Confirmer | null>(null);

/** Pose la question et rend `true` si la personne confirme. Hors de l'espace pro (pas de fenêtre prête), la boîte du
 *  navigateur. */
export function useConfirmer(): Confirmer {
  const confirmer = useContext(ConfirmerContext);
  return confirmer ?? ((message: string) => Promise.resolve(window.confirm(message)));
}
