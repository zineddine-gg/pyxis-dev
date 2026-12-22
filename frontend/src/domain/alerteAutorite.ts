// L3 (EQ02-452) : mise en alerte d'un territoire par son autorité (wali ou président de l'APC, ou son représentant),
// pour un type de catastrophe, sans déclencher le plan. Motif prédéfini et précision dictée ; la levée aussi. Les
// modules du type sont prévenus, les citoyens reçoivent les consignes du type ; pour une wilaya, le ministre est prévenu
// (sans compte : le wali lui transmet le document). Le déclenchement du plan du même type clôt l'alerte. Les listes
// ci-dessous sont celles du serveur, qui reste juge (droits, validation).

import type { TerritoireRef } from "./orsec";

/** Motifs de mise en alerte : cas des art. 27 (wilaya) et 34 (commune) du décret 19-59 ; le serveur donne ceux du niveau
 * du territoire dans les options (`motifs`). Les PPI et les sites sensibles sont hors du périmètre de l'application. */
export const MOTIFS_ALERTE = [
  "menace", "plan_commune_declenche", "plan_wilaya_limitrophe", "plan_commune_limitrophe", "bulletin_veille", "autre",
] as const;
export type MotifAlerte = (typeof MOTIFS_ALERTE)[number];

export const MOTIFS_LEVEE_ALERTE = ["menace_ecartee", "retour_normale", "autre"] as const;
export type MotifLeveeAlerte = (typeof MOTIFS_LEVEE_ALERTE)[number];

export type AlerteAutorite = {
  id: number;
  reference: string;
  territoire: TerritoireRef;
  type_code: string;
  type_libelle: string;
  motif_code: MotifAlerte;
  precision: string;
  exercice: boolean;
  debut: string;
  mise_par: string;
  active: boolean;
  /** Wilaya : comptes du ministre prévenus (0 : aucun compte, document à transmettre) ; null : commune. */
  ministre_prevenus: number | null;
  a_transmettre: boolean;
  levee_le: string | null;
  levee_motif_code: MotifLeveeAlerte | "plan_declenche" | null;
  levee_precision: string;
  plan_id: number | null;
  peut_lever: boolean;
};

export type TypeAlerteOption = {
  code: string;
  libelle: string;
  /** Consignes du type saisies par l'administrateur (envoyées aux citoyens). */
  consignes: boolean;
  /** Bloquent une alerte RÉELLE : plan réel déclenché, alerte réelle en cours (un exercice ne la bloque pas). */
  plan_actif: boolean;
  en_alerte: boolean;
  /** Bloque une alerte d'EXERCICE : tout plan du type déclenché ou toute alerte du type en cours. */
  bloque_exercice: boolean;
};

export type OptionsAlerte = {
  territoire: TerritoireRef;
  types: TypeAlerteOption[];
  motifs: Record<string, string>;
  motifs_levee: Record<string, string>;
};

export type AlerteAutoriteIn = {
  type_code: string;
  motif_code: MotifAlerte;
  precision: string;
  exercice: boolean;
};

/** Alerte de l'autorité vue par le citoyen (hors exercices), avec les consignes du type. */
export type AlerteCitoyen = {
  reference: string;
  territoire: TerritoireRef;
  type: string;
  /** Suite 5 : code du type, pour l'afficher dans la langue de l'écran. */
  type_code?: string | null;
  consignes: string;
  /** Version arabe connue du serveur (absente si le texte a été réécrit). */
  consignes_ar?: string | null;
  debut: string;
  latitude: number | null;
  longitude: number | null;
};

/** Alerte réelle : ni plan réel actif ni alerte réelle en cours (un exercice ne la bloque pas). Alerte d'exercice : ni
 * plan ni alerte du type en cours (relecture L3 du 12/12 ; le serveur reste juge). */
export const typeAlertable = (t: TypeAlerteOption, exercice = false) =>
  exercice ? !t.bloque_exercice : !t.plan_actif && !t.en_alerte;
