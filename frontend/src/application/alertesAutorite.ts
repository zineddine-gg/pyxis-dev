// L3 : cas d'usage de la mise en alerte par l'autorité. Listes rechargées après chaque action (announce).

import { alertesAutoriteApi } from "../data/alertesAutoriteApi";
import type { AlerteAutorite, AlerteAutoriteIn, MotifLeveeAlerte } from "../domain/alerteAutorite";
import { announce, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

export const useAlertesAutorite = () => useLiveAsync(() => alertesAutoriteApi.liste(), []);

/** Formulaire « Mettre en alerte » ; `actif` faux : rien n'est demandé. */
export const useOptionsAlerte = (actif: boolean) =>
  useAsync(() => (actif ? alertesAutoriteApi.options() : Promise.resolve(null)), [actif]);

export const alerteAutoriteActions = {
  mettre: (data: AlerteAutoriteIn) => alertesAutoriteApi.mettre(data).then(announce),
  lever: (id: number, motif: MotifLeveeAlerte, precision: string) =>
    alertesAutoriteApi.lever(id, motif, precision).then(announce),
  telecharger: (a: AlerteAutorite) => alertesAutoriteApi.pdf(a),
};
