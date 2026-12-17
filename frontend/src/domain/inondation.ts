// Plan d'intervention « Inondation » 2024-2025 de la DPC de Béjaïa : référentiel (fiches 02, 03-01, 04 à 12,
// 09-03), information publique (sites d'hébergement, secours, voies inondées) et suivi des démarches d'un plan C2.

/** Type de catastrophe « Inondations » (miroir de backend/app/modules/inondation/service.py : TYPE_INONDATION). Le plan
 *  inondation ne s'ouvre que dans l'espace d'un plan de ce type. */
export const TYPE_INONDATION = "C2";

/** Type de catastrophe « Feux de forêts » (seed : C4). Le bilan feux de forêts 2024-2025 de la DPC de Béjaïa s'ouvre
 *  dans l'espace d'un plan de ce type, et hors plan dans Rapports > KPI. */
export const TYPE_FEUX_FORETS = "C4";

export type ActionInondation = { code: string; libelle: string; fait: boolean; fait_par: string | null; fait_le: string | null };
export type PhaseSuivi = { code: string; faites: number; total: number; peut_cocher: boolean; actions: ActionInondation[] };
export type ModuleSuivi = {
  numero: number; nom: string; fiche: string; mobilise: boolean; faites: number; total: number; est_mon_module: boolean;
  phases: PhaseSuivi[];
};
export type SuiviInondation = {
  plan_id: number; reference: string; libelle: string; actif: boolean; phase: string; exercice: boolean; declenche_le: string;
  modules: ModuleSuivi[];
};
export type PlanInondationRef = { id: number; reference: string; libelle: string; phase: string; exercice: boolean; declenche_le: string };

export type PhaseRef = {
  code: string; titre: string; role: string; role_libelle: string; page: number; consigne: string; suite: string;
  actions: { code: string; libelle: string }[];
};
export type ModuleRef = {
  numero: number; nom: string; fiche: string; intitule: string; equipe: string; autorite: string; missions: string[];
  unites_titre: string; unites: string[]; moyens_titre: string; moyens: string[];
};
export type SiteHebergement = { secteur: string; commune: string; sites: string[] };
export type MoisFeux = {
  mois: string; feux: number; interventions: number; forets: number; maquis: number; broussailles: number; recoltes: number; fourrages: number;
};
export type BilanFeux = {
  source: string;
  annees: { annee: number; periode: string; feux: number; hectares: number; importants: number }[];
  mois_2024: MoisFeux[];
  natures_2024: Record<string, number>;
  pertes_2024: Record<string, number>;
  note: string;
};
export type ReferentielInondation = {
  source: string; declencheurs: string[]; phases: PhaseRef[]; modules: ModuleRef[]; sites: SiteHebergement[];
  points_sensibles: { commune: string; point: string; structure: string }[]; bilan_feux: BilanFeux;
};
export type Secours = { nom: string; commune: string; nature: "protection_civile" | "sante" };
export type ZonePublique = {
  libelle: string; commune: string; type_code: string; niveau: "faible" | "moyen" | "eleve";
  latitude: number | null; longitude: number | null; rayon_m: number | null;
};
export type ActionSensibilisation = { date: string; commune: string; lieu: string; partenaires: string };
export type InondationPublic = {
  source: string; sites: SiteHebergement[]; secours: Secours[]; voies: { commune: string; voie: string }[];
  zones: ZonePublique[]; sensibilisation: ActionSensibilisation[];
};

/** Surface brûlée d'un mois (toutes natures), en hectares. */
export const hectaresDuMois = (m: MoisFeux) => m.forets + m.maquis + m.broussailles + m.recoltes + m.fourrages;
