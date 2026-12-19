// L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47) et cellule de veille de la wilaya (art. 21).
// Miroir des schémas du serveur (backend/app/modules/exercices et veille).

export type StatutExercice = "prevu" | "lance" | "annule";
export type MotifAnnulation = "crise_reelle" | "meteo" | "moyens" | "report" | "autre";
/** Correction L6 (art. 47, « en concertation avec la protection civile ») : avis du PCF du module 1 (choix de
 *  l'application : deux avis possibles ; des réserves exigent une précision). */
export type AvisPc = "favorable" | "reserves";
export const AVIS_PC: AvisPc[] = ["favorable", "reserves"];

export type Exercice = {
  id: number;
  territoire_id: number;
  territoire_nom: string;
  territoire_niveau: string;
  annee: number;
  date_prevue: string;
  type_code: string;
  type_libelle: string;
  statut: StatutExercice;
  statut_libelle: string;
  cree_par: string;
  cree_le: string;
  plan_id: number | null;
  plan_reference: string | null;
  plan_actif: boolean;
  lance_le: string | null;
  annule_le: string | null;
  annule_par: string | null;
  motif_annulation: MotifAnnulation | null;
  motif_annulation_libelle: string | null;
  precision_annulation: string;
  rappel_le: string | null;
  avis_pc: AvisPc | null;
  avis_libelle: string | null;
  avis_precision: string;
  avis_par: string | null;
  avis_le: string | null;
  arrete_le: string | null;
  arrete_par: string | null;
  /** Art. 48 : rapport de levée du plan déclenché en exercice (créé à la levée du plan). */
  rapport_id: number | null;
  rapport_reference: string | null;
  /** Lot 1 (18/12) : le pilote (SG par défaut, réglage de l'administrateur) lance sans plan, envoie les signalements
   *  de l'exercice, puis le termine ; `pilote` est vrai pour le compte qui lit s'il pilote cet exercice. */
  lance_par?: string | null;
  termine_le?: string | null;
  termine_par?: string | null;
  en_cours?: boolean;
  pilote?: boolean;
  /** Relecture des lots 0-1 : fin (pilote ou autorité), plan d'exercice levé (le pilote termine), l'autorité qui lit
   *  peut interrompre l'exercice (le réel passe d'abord). */
  fin?: "terminee" | "interrompue" | null;
  jeu_fini?: boolean;
  peut_interrompre?: boolean;
};

/** Lot 1 : signalement envoyé par le pilote d'un exercice (suivi de son état). */
export type SignalementExercice = {
  id: number;
  reference: string;
  exercice_id: number | null;
  categorie: string;
  type_code: string | null;
  commune: string;
  statut: string;
  gravite: number | null;
  cree_le: string;
  decide_le: string | null;
};

/** Lot 1 : signalement de départ (mêmes champs que celui du citoyen : type prédéfini, dégâts prédéfinis, description
 *  dictée, commune du territoire de l'exercice). */
export type SignalementExerciceIn = {
  categorie: string;
  description: string;
  commune_id: number;
  nombre_personnes: number;
  degats: string[];
};

export const MOTIFS_ANNULATION: MotifAnnulation[] = ["crise_reelle", "meteo", "moyens", "report", "autre"];
export const PRECISION_MAX = 300;
export const PRECISION_AUTRE_MIN = 5;
/** Choix de l'application : rappel aux autorités et au secrétaire général 7 jours avant la date. */
export const RAPPEL_JOURS = 7;

export type NiveauVeille = "vigilance" | "vigilance_renforcee" | "danger";
export type SourceVeille = "meteo" | "hydrologie" | "sismique" | "feux" | "industriel" | "terrain" | "autre";
export type MotifLeveeVeille = "fin_menace" | "erreur" | "remplace" | "autre";
export type EtatBulletin = "a_venir" | "en_cours" | "expiree" | "levee";

export const NIVEAUX_VEILLE: NiveauVeille[] = ["vigilance", "vigilance_renforcee", "danger"];
export const SOURCES_VEILLE: SourceVeille[] = ["meteo", "hydrologie", "sismique", "feux", "industriel", "terrain", "autre"];
export const MOTIFS_LEVEE_VEILLE: MotifLeveeVeille[] = ["fin_menace", "erreur", "remplace", "autre"];

export type ZoneCitee = { id: number; libelle: string; type_code: string; etat_surveillance: string };

export type Bulletin = {
  id: number;
  reference: string;
  wilaya_id: number;
  wilaya_nom: string;
  auteur: string;
  type_code: string;
  type_libelle: string;
  niveau: NiveauVeille;
  niveau_libelle: string;
  source: SourceVeille;
  source_libelle: string;
  precision: string;
  commune_ids: number[];
  zones: ZoneCitee[];
  /** Correction L6 (11/12) : zones citées que ce bulletin a mises sous surveillance (elles étaient à l'état normal). */
  zones_surveillance: number[];
  debut: string;
  fin: string;
  cree_le: string;
  leve_le: string | null;
  leve_par: string | null;
  motif_levee: MotifLeveeVeille | null;
  motif_levee_libelle: string | null;
  etat: EtatBulletin;
};

export type BulletinIn = {
  type_code: string;
  niveau: NiveauVeille;
  source: SourceVeille;
  precision: string;
  commune_ids: number[];
  zone_ids: number[];
  /** Zones citées à mettre sous surveillance (sous-ensemble de `zone_ids`). */
  zones_surveillance: number[];
  duree_heures: number;
};

export type ChoixVeille = {
  wilaya: { id: number; nom: string };
  communes: { id: number; nom: string }[];
  zones: { id: number; libelle: string; type_code: string; territoire_id: number; etat_surveillance: string }[];
  durees_heures: number[];
};

/** Date du jour au format du champ date (AAAA-MM-JJ), heure locale. */
export function aujourdhuiChamp(d = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
