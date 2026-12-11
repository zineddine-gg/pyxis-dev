// L3 : accès à l'API de la mise en alerte par l'autorité (sans plan).

import type { AlerteAutorite, AlerteAutoriteIn, MotifLeveeAlerte, OptionsAlerte } from "../domain/alerteAutorite";
import { download, request } from "./http";

const base = "/api/alertes-autorite";

export const alertesAutoriteApi = {
  /** Alertes en cours sur le territoire du compte (et ceux qu'il contient ou qui le contiennent). */
  liste: () => request<AlerteAutorite[]>(base),
  options: () => request<OptionsAlerte>(`${base}/options`),
  mettre: (data: AlerteAutoriteIn) => request<AlerteAutorite>(base, { method: "POST", json: data }),
  detail: (id: number) => request<AlerteAutorite>(`${base}/${id}`),
  lever: (id: number, motif_code: MotifLeveeAlerte, precision: string) =>
    request<AlerteAutorite>(`${base}/${id}/lever`, { method: "POST", json: { motif_code, precision } }),
  /** Document de la mise en alerte (à transmettre au ministre quand il n'a pas de compte). */
  pdf: (a: AlerteAutorite) => download(`${base}/${a.id}/pdf`, `${a.reference}.pdf`),
};
