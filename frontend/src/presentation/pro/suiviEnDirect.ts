// Rafraîchissement du suivi des renforts, sorti de renforts.tsx pour que ce fichier n'exporte que des composants
// (suite, tâche 11).

import { useEffect } from "react";

/** Recharge l'écran toutes les 10 secondes tant que des renforts avancent (suivi en direct). */
export function useSuiviEnDirect(actif: boolean, recharger: () => void) {
  useEffect(() => {
    if (!actif) return;
    const minuteur = window.setInterval(recharger, 10_000);
    return () => window.clearInterval(minuteur);
  }, [actif, recharger]);
}
