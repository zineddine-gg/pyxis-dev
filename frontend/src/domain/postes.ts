// L4 (EQ02-453) : postes de commandement d'un plan déclenché (décret 19-59, art. 31 et 38). Le PCO est une tente
// installée sur le terrain par la Protection civile (les PCO des autres modules engagés la rejoignent) ; les PCF se
// regroupent au poste fixe. Positions : GPS de l'appareil (avec l'accord du responsable) ou point choisi sur la carte,
// avec l'historique des déplacements. Listes prédéfinies : choix de l'application.

export const EMPLACEMENTS_TENTE = ["pres_sinistre", "acces_routier", "place_publique", "terrain_degage", "autre"] as const;
/** Lieux prédéfinis du poste fixe : le serveur donne ceux du territoire, avec leur position (`lieux_fixes`). */
export const EMPLACEMENTS_FIXE = ["siege_autorite", "siege_protection_civile", "daira", "centre_culturel"] as const;
export const MOTIFS_DEPLACEMENT = ["evolution_sinistre", "securite", "acces", "rapprochement", "autre"] as const;
export const MOTIFS_FERMETURE = ["intervention_terminee", "regroupement", "autre"] as const;
export const MOTIFS_DEPART = ["mission_terminee", "retour_module", "autre"] as const;

export type EmplacementTente = (typeof EMPLACEMENTS_TENTE)[number];
export type EmplacementFixe = (typeof EMPLACEMENTS_FIXE)[number];
export type MotifDeplacement = (typeof MOTIFS_DEPLACEMENT)[number];
export type MotifFermeture = (typeof MOTIFS_FERMETURE)[number];
export type MotifDepart = (typeof MOTIFS_DEPART)[number];

/** Précision obligatoire pour « autre » (5 caractères au moins, comme le serveur), 300 au plus. */
export const PRECISION_POSTE_MIN = 5;
export const PRECISION_POSTE_MAX = 300;

export type SourcePosition = "gps" | "carte";
/** Poste fixe : position connue du lieu, ou centre du territoire faute de document. */
export type SourcePoste = SourcePosition | "lieu" | "centre";
export type LieuFixe = { code: EmplacementFixe; latitude: number; longitude: number; source: "lieu" | "centre" };

export type PositionSaisie = {
  latitude: number;
  longitude: number;
  source: SourcePosition;
  precision_m?: number | null;
};

export type PositionPoste = {
  latitude: number;
  longitude: number;
  source: SourcePoste;
  precision_m: number | null;
  motif_code: string;
  motif: string;
  auteur: string;
  cree_le: string;
};

export type PresenceTente = {
  id: number;
  pco_id: number;
  nom: string;
  fonction: string;
  module_numero: number;
  module_nom: string;
  territoire_nom: string;
  arrivee_le: string;
  depart_le: string | null;
  motif_depart_code: string | null;
  motif_depart: string | null;
  /** Direction du PCO (décret 19-59, art. 31 et 38) : directeur de la Protection civile, ou son suppléant sans lui. */
  role_pco: "directeur" | "delegation" | null;
};

export type PosteCommandement = {
  id: number;
  plan_id: number;
  nature: "tente" | "fixe";
  territoire_id: number;
  territoire_nom: string;
  module_numero: number | null;
  latitude: number;
  longitude: number;
  source: SourcePoste;
  precision_m: number | null;
  emplacement_code: string;
  emplacement: string;
  emplacement_precision: string;
  installe_par: string;
  installe_le: string;
  deplace_le: string | null;
  ouvert: boolean;
  ferme_le: string | null;
  motif_fermeture_code: string | null;
  motif_fermeture: string | null;
  presences: PresenceTente[];
  /** Du plus récent au plus ancien : la première ligne est la position actuelle. */
  historique: PositionPoste[];
  actions: { gerer: boolean; rejoindre: boolean; quitter: boolean };
};

export type PcfAttendu = { module_numero: number; module_nom: string; nom: string; fonction: string };

export type PostesPlan = {
  plan_id: number;
  plan_libelle: string;
  actif: boolean;
  tentes: PosteCommandement[];
  poste_fixe: PosteCommandement | null;
  lieux_fixes: LieuFixe[];
  pcf: PcfAttendu[];
  peut_installer: boolean;
  peut_poste_fixe: boolean;
  dans_tente: number | null;
  accord_position: boolean;
};

export type PosteCarte = { plan_id: number; plan_libelle: string; exercice: boolean; poste: PosteCommandement };

export type AccordPosition = { accord: boolean; donne_le: string | null };

/** Erreur de saisie d'un motif : null si correct. */
export function erreurMotifPoste(code: string, precision: string): "choisir" | "preciser" | null {
  if (!code) return "choisir";
  if (code === "autre" && precision.trim().length < PRECISION_POSTE_MIN) return "preciser";
  return null;
}

/** Présents en ce moment dans une tente. */
export const presents = (poste: PosteCommandement) => poste.presences.filter((p) => !p.depart_le);
