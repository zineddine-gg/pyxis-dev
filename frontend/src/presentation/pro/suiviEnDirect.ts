// Rafraîchissement du suivi des renforts, sorti de renforts.tsx pour que ce fichier n'exporte que des composants
// (suite, tâche 11).

import { useRafraichissement } from "../../application/live";

/** Recharge l'écran toutes les 10 secondes tant que des renforts avancent (suivi en direct). Suite 11, tâche 87 :
 *  onglet masqué, rien ; flux en temps réel ouvert, toutes les 60 secondes. */
export function useSuiviEnDirect(actif: boolean, recharger: () => void) {
  useRafraichissement(actif, recharger, 10_000);
}
