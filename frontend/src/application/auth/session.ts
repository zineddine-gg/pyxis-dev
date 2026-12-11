// Lecture synchrone de la session pour la page d'accueil publique (écrite en JavaScript, hors contexte React).

import { tokenStore } from "../../data/http";

/** Un jeton est conservé : le visiteur est connecté (le profil est rechargé par AuthProvider). */
export function isAuthenticated(): boolean {
  return Boolean(tokenStore.get());
}
