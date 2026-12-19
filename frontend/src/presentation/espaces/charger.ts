// Suite 11, tâche 89a : où se trouve chaque espace. Un seul endroit, pour que l'écran et le préchargement (hors ligne)
// demandent les mêmes fichiers.

export const CHARGER = {
  landing: () => import("./landing"),
  citoyen: () => import("./citoyen"),
  pro: () => import("./pro"),
  admin: () => import("./admin"),
  // Cartes : à part, chargées quand un écran les affiche.
  cartePro: () => import("../pro/carte"),
  carteOutils: () => import("../components/CarteOutilsLeaflet"),
  miniCarte: () => import("../components/MiniMapLeaflet"),
};

/** Hors ligne (BF22) : une fois l'écran affiché et le navigateur au repos, on charge en arrière-plan les autres pages de
 *  l'espace de la personne connectée, pour que le service worker les garde. Sans cela, une page jamais ouverte avec
 *  le réseau ne s'ouvrirait pas hors ligne. Seulement pour l'espace professionnel (agents sur le terrain) ; le
 *  citoyen ne télécharge rien de plus que ce qu'il ouvre. */
export function prechargerEspaces(espaces: (keyof typeof CHARGER)[]) {
  const lancer = () => espaces.forEach((e) => void CHARGER[e]().catch(() => undefined));
  const ric = (window as { requestIdleCallback?: (f: () => void, o?: { timeout: number }) => number }).requestIdleCallback;
  const id = ric ? ric(lancer, { timeout: 10_000 }) : window.setTimeout(lancer, 3_000);
  return () => {
    const cic = (window as { cancelIdleCallback?: (id: number) => void }).cancelIdleCallback;
    if (ric && cic) cic(id);
    else window.clearTimeout(id);
  };
}
