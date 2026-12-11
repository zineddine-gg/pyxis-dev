// Habillage de l'espace connecté : celui du front de l'équipe, « rc » (espace responsable : rôles de la chaîne
// ORSEC) ou « ad » (espace administrateur). Les composants partagés lisent ici le préfixe de leurs classes.

import { createContext, useContext } from "react";

export type Space = "rc" | "ad";

export const SpaceContext = createContext<Space>("rc");

export function useSpace(): Space {
  return useContext(SpaceContext);
}

export type BtnVariant = "primary" | "soft" | "danger";

/** Classes d'un bouton de l'espace courant (rc-btn rc-btn--primary, ad-btn ad-btn--soft…). */
export function btn(space: Space, variant: BtnVariant = "soft", small = false): string {
  return `${space}-btn ${space}-btn--${variant}${small ? ` ${space}-btn--small` : ""}`;
}
