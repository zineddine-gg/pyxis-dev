// Suite 11, tâche 89a : fabrique d'une carte chargée à la demande (voir aLaDemande.tsx). Fichier sans JSX, à part des
// composants, pour le rechargement à chaud de Vite.

import { createElement, lazy, type ComponentProps, type ComponentType } from "react";
import { CarteChargee } from "./aLaDemande";

/** Composant chargé à la demande, avec le cadre d'attente. La hauteur du cadre est celle passée à la carte
 *  (`height`), sinon `hauteur`. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function aLaDemande<C extends ComponentType<any>>(charger: () => Promise<{ default: C }>, hauteur?: number | string) {
  const Charge = lazy(charger);
  function ALaDemande(props: ComponentProps<C>) {
    const h = (props as { height?: number | string }).height ?? hauteur;
    return createElement(CarteChargee, { hauteur: h }, createElement(Charge, props));
  }
  return ALaDemande;
}
