// Suivi d'un plan ORSEC déclenché (OC-13) : points de situation des PCO vers le PCF (C1, D37), bilan du plan, module
// supplémentaire mobilisé par l'autorité (C6, D42) et main courante (C4, D40). Miroir de backend/app/modules/plans
// (schemas.py, points_situation.py, main_courante.py). Le serveur reste juge des droits : les règles ci-dessous ne
// servent qu'à ne pas montrer un bouton qu'il refuserait.

import { roleDeCrise, type User } from "./auth";
import type { Phase, Plan, PlanRef, TerritoireRef } from "./orsec";

/* ---------- Onglets du suivi (console du plan, lien d'une notification : ?onglet=) ---------- */

// OC-13 C7 (D43) : « retards » (comptes rendus en retard : autorité, PCF), « agents » (agents sans réponse : PCO, PCF).
// OC-12 C2 (D28) : onglet « Évacuations ».
// « superieur » : points de situation envoyés au wali ou au ministre (OC-13 C5, D41).
export type OngletSuivi =
  | "bilan"
  | "points"
  | "evacuations"
  | "main-courante"
  | "messages-pcf"
  | "decisions-pcf"
  // Suite 9, tâche 66 : préparation des modules mobilisés, demandes de la Protection civile à un module.
  | "preparation"
  | "demandes-pc"
  | "retards"
  | "agents"
  | "superieur"
  | "outils";

// L4 (tâche A) : « messages-pcf » = fil des PCF du plan (PCF des modules mobilisés, autorité en lecture).
export const ONGLETS_SUIVI: OngletSuivi[] = [
  "bilan",
  "points",
  "evacuations",
  "main-courante",
  "messages-pcf",
  "decisions-pcf",
  "preparation",
  "demandes-pc",
  "retards",
  "agents",
  "superieur",
  // Suite 9, tâche 67a : outils métier des modules (communiqués, axes, rotations, sites).
  "outils",
];

export function ongletSuivi(valeur: string | null): OngletSuivi | null {
  return ONGLETS_SUIVI.includes(valeur as OngletSuivi) ? (valeur as OngletSuivi) : null;
}

/* ---------- Points de situation (D37) ---------- */

/** Chiffres d'un point de situation : des nombres, jamais un nom de personne (choix de l'application ;
 * loi 25-11). */
export const CHIFFRES = ["deces", "blesses", "disparus", "sinistres", "heberges"] as const;
export type Chiffre = (typeof CHIFFRES)[number];

/** Mêmes bornes que le serveur (plans/schemas.py : PointSituationIn). */
export const CHIFFRE_MAX = 1_000_000;
/** Précision dictée des moyens engagés, ou d'un besoin. */
export const PRECISION_POINT_MAX = 500;
/** Précision d'un besoin sans mission choisie : 3 caractères au moins (règle du serveur). */
export const PRECISION_BESOIN_MIN = 3;
export const MOYENS_POINT_MAX = 50;

/** Moyen choisi dans l'inventaire du module, avec la quantité engagée (1 à la quantité recensée). */
export type MoyenEngageIn = { moyen_id: number; quantite: number };
/** Aide attendue d'un autre module : codes des missions prédéfinies de ce module, précision dictée. */
export type BesoinModuleIn = { module_numero: number; missions: string[]; precision: string };

/** Moyens et besoins se choisissent dans des listes ; les anciens textes libres ne sont plus envoyés. */
export type PointSituationIn = Record<Chiffre, number> & {
  moyens: MoyenEngageIn[];
  precision_moyens: string;
  besoins_modules: BesoinModuleIn[];
};

export type MoyenEngage = { moyen_id: number | null; libelle: string; type: string; quantite: number };
export type BesoinModule = {
  module_numero: number;
  module_nom: string;
  missions: { code: string; texte: string }[];
  precision: string;
};

/** Listes du formulaire (GET /api/plans/{id}/points-situation/options). */
export type MoyenRecense = { id: number; designation: string; type: string; etat: string; quantite: number; commune: string };
export type MissionProposee = { code: string; texte: string; origine: "dpc" | "equipe"; reference: string };
export type ModuleBesoinOption = { numero: number; nom: string; nom_arabe: string; mobilise: boolean; missions: MissionProposee[] };
/** L6 (partie OC hébergement) : totaux des sites d'hébergement provisoire ouverts pour le plan, saisis par le module 7. */
export type OccupationHebergement = { sites_ouverts: number; capacite: number; occupation: number; maj_le: string | null };

export type OptionsPoint = {
  type_code: string;
  moyens: MoyenRecense[];
  modules: ModuleBesoinOption[];
  /** PCO du module 7 : occupation des sites ouverts de son territoire (à reprendre dans « hébergés »). */
  hebergement?: OccupationHebergement | null;
};

/** Un besoin sans mission choisie doit être précisé. */
export function besoinComplet(b: BesoinModuleIn): boolean {
  const n = b.precision.trim().length;
  return n <= PRECISION_POINT_MAX && (b.missions.length > 0 || n >= PRECISION_BESOIN_MIN);
}

/** Quantité saisie : entier de 1 à la quantité recensée. */
export function quantiteValide(quantite: number, recensee: number): boolean {
  return Number.isInteger(quantite) && quantite >= 1 && quantite <= Math.max(1, recensee);
}

export type PointSituation = Record<Chiffre, number> & {
  id: number;
  plan_id: number;
  module_numero: number;
  module_nom: string;
  territoire: TerritoireRef;
  auteur: string;
  cree_le: string;
  /** Précision dictée des moyens (texte libre des moyens pour un point ancien). */
  moyens_engages: string;
  /** Texte libre des besoins d'un point ancien ; vide pour un point structuré. */
  besoins: string;
  moyens: MoyenEngage[];
  besoins_modules: BesoinModule[];
};

export type Bilan = {
  plan: PlanRef;
  phase: Phase;
  /** L1 : gravité du plan et rythme qui en découle (la phase de relèvement prime) ; délai attendu en minutes. */
  gravite?: "normale" | "critique";
  regime?: "critique" | "normale" | "releve";
  intervalle_minutes: number;
  /** Dernier point du PCO de la Protection civile du territoire du plan (la référence du bilan). */
  protection_civile: PointSituation | null;
  /** Dernier point de chaque module (et de chaque territoire pour un plan de wilaya). */
  derniers_points: PointSituation[];
  /** Minutes au-delà de l'intervalle sans point de la Protection civile ; null hors phase d'urgence ou plan levé. */
  retard_minutes: number | null;
  /** L6 : occupation des sites d'hébergement provisoire ouverts pour le plan (null : aucun site ouvert). */
  hebergement?: OccupationHebergement | null;
};

/** Chiffre saisi : entier de 0 à CHIFFRE_MAX (champ vide = 0, comme le serveur). */
export function chiffreValide(texte: string): boolean {
  if (texte.trim() === "") return true;
  if (!/^\d+$/.test(texte.trim())) return false;
  return Number(texte) <= CHIFFRE_MAX;
}

/** Module du compte connecté mobilisé (non libéré) sur le plan. */
export function monModuleMobilise(user: User, plan: Plan): boolean {
  return user.module_numero !== null && plan.modules.some((m) => m.numero === user.module_numero && !m.libere_le);
}

/** Le PCO d'un module mobilisé (et le directeur de la Protection civile, qui dirige le PCO), sur le territoire du plan ou en dessous, envoie un point tant que le plan est actif. Un
 *  PCO de wilaya sur un plan communal lit seulement (le serveur le refuse aussi). */
export function peutEnvoyerPoint(user: User, plan: Plan): boolean {
  const pco = user.role_code === "responsable_module" || (user.role_code === "directeur_module" && user.module_numero === 1);
  if (!pco || plan.etat !== "declenche" || !monModuleMobilise(user, plan)) return false;
  if (user.territoire_id === plan.territoire.id) return true;
  if (plan.niveau === "national") return true;
  return plan.niveau === "wilaya" && user.territoire_niveau === "commune";
}

/** Bilan : autorité et PCF ; le PCO ne lit que les points de son module. */
export function litLeBilan(user: User): boolean {
  return ["president_apc", "wali", "ministre", "directeur_module"].includes(roleDeCrise(user));
}

/* ---------- Modules en attente puis engagés (L1) ---------- */
// Le module supplémentaire ajouté par l'autorité (D42) est retiré : les anciens modules marqués « supplémentaire »
// restent affichés avec leur motif (codes ampleur, besoin_specifique, nouveau_risque, demande_pco, autre).

/** Motifs prédéfinis (même listes que le serveur) : le PCF engage son module sur le terrain, ou le remet en attente. */
export const MOTIFS_ENGAGEMENT = ["besoin_pc", "necessite_evidente", "renfort_valide"] as const;
export type MotifEngagement = (typeof MOTIFS_ENGAGEMENT)[number];
export const MOTIFS_ATTENTE = ["mission_terminee", "plus_de_besoin", "relais_autre_module", "autre"] as const;
export type MotifAttente = (typeof MOTIFS_ATTENTE)[number];
/** Précision d'un motif : obligatoire pour « autre » (5 caractères au moins, règle du serveur), 500 au plus. */
export const PRECISION_AUTRE_MIN = 5;
export const PRECISION_MOTIF_MAX = 500;

/** Erreur de saisie d'un motif prédéfini, ou null : un motif choisi ; précision obligatoire pour « autre », bornée. */
export function erreurMotif(code: string, precision: string): "choisir" | "preciser" | null {
  if (!code) return "choisir";
  const n = precision.trim().length;
  if (n > PRECISION_MOTIF_MAX) return "preciser";
  if (code === "autre" && n < PRECISION_AUTRE_MIN) return "preciser";
  return null;
}

/** Module mobilisé (non libéré) resté en attente : il se prépare et envoie ses points, sans agents sur le terrain. */
export const enAttente = (m: { etat?: string; libere_le: string | null }) => !m.libere_le && m.etat === "attente";

/** Précision tapée après le libellé du motif prédéfini (« Libellé : précision »), pour l'afficher traduite. */
export function precisionDuMotif(motif: string | null | undefined): string {
  if (!motif) return "";
  const i = motif.indexOf(" : ");
  return i < 0 ? "" : motif.slice(i + 3);
}

/* ---------- Main courante (D40) ---------- */

export const CATEGORIES_MAIN_COURANTE = [
  "phase",
  "signalement",
  "intervention",
  "renfort",
  "hors_controle",
  "point_situation",
  "compte_rendu",
  "module",
  // OC-12 C2 (D28)
  "evacuation",
  // L4 : tente du PCO et poste fixe du PCF
  "poste",
  // L4 (tâche A) : messages entre PCF (lus par les PCF et l'autorité ; le serveur les retire pour un PCO)
  "message",
  // L4 (tâche C) : réquisitions de l'autorité (lues par les PCF et l'autorité ; le serveur les retire pour un PCO)
  "requisition",
  // Suite, tâche 8 : décisions des PCF (un PCO ne lit que celles qui concernent son module)
  "decision",
  // Suite 2, tâche 14 : suivi en direct (début du suivi d'un compte ; traces lues par l'autorité seulement)
  "suivi",
  // Suite 9, tâche 66 : demandes de la Protection civile (un module ne lit que les lignes de son module)
  "demande_pc",
] as const;
export type CategorieMainCourante = (typeof CATEGORIES_MAIN_COURANTE)[number];

/** Lignes chargées à chaque fois (le serveur en accepte 200 au plus). */
export const MAIN_COURANTE_PAGE = 50;

export type EntreeMainCourante = {
  id: number;
  date: string;
  categorie: CategorieMainCourante;
  categorie_libelle: string;
  titre: string;
  libelle: string;
  module_numero: number | null;
  module_nom: string | null;
  territoire: TerritoireRef | null;
  /** Fonction de l'auteur (« PCO du module 1 — El Kseur »), jamais son nom. */
  acteur: string;
};

export type MainCourante = {
  plan: PlanRef;
  exercice: boolean;
  declenche_le: string;
  leve_le: string | null;
  total: number;
  limit: number;
  offset: number;
  entrees: EntreeMainCourante[];
};
