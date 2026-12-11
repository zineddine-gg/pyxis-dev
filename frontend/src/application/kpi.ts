// Cas d'usage KPI : chargement asynchrone des indicateurs.

import { useCallback } from "react";
import { useAsync } from "./useAsync";
import { kpiApi } from "../data/kpiApi";

/** Libellé et nombre pour un niveau de gravité (null = non qualifié). */
export type KpiGravite = {
  gravite: number | null;
  libelle: string;
  total: number;
  pourcentage: number;
};

/** Module mobilisé et son activité sur la période. */
export type KpiModuleInfo = {
  module_id: number;
  module_nom: string;
  signalements: number;
  interventions: number;
};

/** Filtres facultatifs de l'écran : commune, type de catastrophe, événement, type de moyen. */
export type KpiFiltres = {
  commune_id: number | null;
  type_code: string | null;
  evenement: string | null;
  type_moyen: string | null;
};

/** Compteurs d'un bloc de disponibilité des moyens. */
export type KpiMoyenBloc = {
  total: number;
  disponibles: number;
  engages: number;
  indisponibles: number;
  taux_disponibilite: number;
};

/** Disponibilité pour un type de moyen. */
export type KpiMoyenType = KpiMoyenBloc & {
  type: string;
  libelle: string;
};

/** Disponibilité pour un module. */
export type KpiMoyenModule = KpiMoyenBloc & {
  module_id: number;
  module_numero: number;
  module_nom: string;
};

/** Instantané de la disponibilité des moyens de secours. */
export type KpiMoyens = KpiMoyenBloc & {
  par_type: KpiMoyenType[];
  par_module: KpiMoyenModule[];
};

/** États du tableau de bord KPI. */
export type KpiEtat = {
  periode: {
    debut: string;
    fin: string;
    granularite: string;
    fuseau: string;
  };
  filtres: KpiFiltres;
  resume: {
    signalements_total: number;
    signalements_crees: number;
    signalements_confirmes: number;
    signalements_rejetes: number;
    signalements_non_verifies: number;
    interventions_actives: number;
    modules_mobilises: number;
    temps_reponse_moyen_minutes: number;
    taux_prise_charge: number;
  };
  series: {
    signalements: { periode: string; total: number }[];
    decisions: { periode: string; confirmes: number; rejetees: number }[];
    gravite: {
      periode: string;
      g1: number;
      g2: number;
      g3: number;
      g4: number;
      non_qualifie: number;
    }[];
    temps_reponse: { periode: string; moyenne_minutes: number; nombre: number }[];
    mobilisation: { periode: string; modules_mobilises: number }[];
  };
  repartition_gravite: KpiGravite[];
  modules: KpiModuleInfo[];
  moyens: KpiMoyens;
};

export const KPI_FILTRES_VIDES: KpiFiltres = {
  commune_id: null,
  type_code: null,
  evenement: null,
  type_moyen: null,
};

const KPI_VIDE: KpiEtat = {
  periode: { debut: "", fin: "", granularite: "jour", fuseau: "UTC" },
  filtres: KPI_FILTRES_VIDES,
  resume: {
    signalements_total: 0,
    signalements_crees: 0,
    signalements_confirmes: 0,
    signalements_rejetes: 0,
    signalements_non_verifies: 0,
    interventions_actives: 0,
    modules_mobilises: 0,
    temps_reponse_moyen_minutes: 0,
    taux_prise_charge: 0,
  },
  series: {
    signalements: [],
    decisions: [],
    gravite: [],
    temps_reponse: [],
    mobilisation: [],
  },
  repartition_gravite: [],
  modules: [],
  moyens: {
    total: 0,
    disponibles: 0,
    engages: 0,
    indisponibles: 0,
    taux_disponibilite: 0,
    par_type: [],
    par_module: [],
  },
};

/** Hook KPI : charge les données pour la période, la granularité et les filtres demandés. */
export function useKpi(
  debut: string,
  fin: string,
  granularite: string = "jour",
  filtres: KpiFiltres = KPI_FILTRES_VIDES,
) {
  const { commune_id, type_code, evenement, type_moyen } = filtres;
  const load = useCallback(
    () => kpiApi.tableauDeBord(debut, fin, granularite, filtres),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [debut, fin, granularite, commune_id, type_code, evenement, type_moyen],
  );
  const state = useAsync<KpiEtat>(load, [debut, fin, granularite, commune_id, type_code, evenement, type_moyen]);

  return {
    etat: state.data ?? KPI_VIDE,
    loading: state.loading,
    error: state.error,
    reload: state.reload,
  };
}
