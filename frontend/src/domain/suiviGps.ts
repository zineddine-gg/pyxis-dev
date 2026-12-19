// Suite, tâche 13 : suivi en direct des PCO, des PCF et des agents pendant un plan déclenché (choix de l'application,
// loi 25-11 : seulement pendant le service, GPS avec l'accord du compte, traces supprimées 30 jours après la levée).

export type FonctionSuivie = "pco" | "pcf" | "agent";

export type PositionEnvoyee = {
  latitude: number;
  longitude: number;
  source: "gps" | "carte";
  precision_m?: number | null;
  /** Heure de la position sur l'appareil (file d'attente hors ligne). */
  releve_le: string;
};

export type EtatSuivi = {
  suivi_possible: boolean;
  en_service: boolean;
  plans: { id: number; libelle: string; exercice: boolean }[];
  accord: boolean;
  derniere_position_le: string | null;
};

export type EnvoiSuivi = { enregistrees: number; ignorees: number; refusees: number; plans: number[] };

export type PositionVisible = {
  compte_id: number;
  nom: string;
  fonction: FonctionSuivie;
  module_numero: number | null;
  module_nom: string | null;
  latitude: number;
  longitude: number;
  source: "gps" | "carte";
  precision_m: number | null;
  releve_le: string;
  moi: boolean;
};

export type SuiviPlan = {
  plan_id: number;
  actif: boolean;
  exercice: boolean;
  portee: "autorite" | "pcf" | "pco";
  positions: PositionVisible[];
  peut_telecharger: boolean;
  traces_supprimees_le: string | null;
  rafraichissement_secondes: number;
  lu_le: string;
};

export type AgentProche = {
  id: number;
  nom_complet: string;
  disponible: boolean;
  occupe: boolean;
  occupe_reel?: boolean;
  distance_km: number | null;
  position_le: string | null;
};

export type AgentsProches = { agents: AgentProche[] };

/** Rôles dont la position peut être suivie (jamais un citoyen ni une autorité). */
export const ROLES_SUIVIS = ["agent_module", "responsable_module", "directeur_module"] as const;

/** Distance en mètres entre deux points (formule de haversine). */
export function distanceM(a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }): number {
  const r = 6_371_000;
  const rad = (x: number) => (x * Math.PI) / 180;
  const dLat = rad(b.latitude - a.latitude);
  const dLon = rad(b.longitude - a.longitude);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.latitude)) * Math.cos(rad(b.latitude)) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
}

/** « il y a … » : durée écoulée en minutes entières (0 = à l'instant). */
export function minutesDepuis(iso: string, maintenant: number): number {
  return Math.max(0, Math.floor((maintenant - new Date(iso).getTime()) / 60_000));
}

/** Range les agents du choix d'un renfort du plus proche au plus loin du lieu (ordre donné par le serveur) ; ceux
 * qu'il ne connaît pas, ou sans position, gardent leur ordre, à la fin. */
export function ordonnerParProximite<T extends { id: number }>(agents: T[], proches: AgentProche[] | undefined): T[] {
  if (!proches) return agents;
  const rang = new Map(proches.filter((p) => p.distance_km !== null).map((p, i) => [p.id, i]));
  return agents
    .map((a, i) => ({ a, i, r: rang.get(a.id) ?? Number.MAX_SAFE_INTEGER }))
    .sort((x, y) => x.r - y.r || x.i - y.i)
    .map((x) => x.a);
}
