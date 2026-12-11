// Accès à l'API du tableau de bord KPI.

import type { KpiEtat, KpiFiltres } from "../application/kpi";
import { request } from "./http";

export const kpiApi = {
  /** Récupère le tableau de bord complet des KPI.
   *  Paramètres query : debut (ISO), fin (ISO), granularite (heure/jour/semaine),
   *  plus les filtres facultatifs commune_id, type_code, evenement et type_moyen.
   */
  tableauDeBord: (
    debut: string,
    fin: string,
    granularite: string = "jour",
    filtres?: KpiFiltres,
  ) =>
    request<KpiEtat>("/api/kpi/tableau-de-bord", {
      method: "GET",
      query: {
        debut,
        fin,
        granularite,
        commune_id: filtres?.commune_id ?? undefined,
        type_code: filtres?.type_code ?? undefined,
        evenement: filtres?.evenement ?? undefined,
        type_moyen: filtres?.type_moyen ?? undefined,
      },
    }),
};
