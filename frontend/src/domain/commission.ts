// OC-12 C1 (D27) : commission du plan ORSEC. Le secrétaire général convoque (date, lieu, ordre du jour en points
// prédéfinis) ; chaque directeur désigné d'un module du territoire accuse réception de la convocation, pointe « Je suis
// présent » (de 30 minutes avant l'heure jusqu'à la clôture) et, présent, dépose les remarques de son module ; le
// secrétariat (module 1, Protection civile, art. 8) rédige le brouillon du procès-verbal, le secrétaire général le
// relit et le clôt ; le plan n'est pas soumis sans procès-verbal clos.
// Aucun vote ni position « d'accord / pas d'accord » : aucun texte ne le prévoit. La base légale affichée est celle que
// renvoie le serveur.

export type EtatReunion = "convoquee" | "pv_clos" | "annulee";

/** Mêmes bornes que le serveur (redaction/commission.py). */
export const LIEU_MIN = 3;
export const LIEU_MAX = 200;
export const PRECISION_ODJ_MAX = 1000;
export const MOTIF_MIN = 5;
export const MOTIF_MAX = 1000;
export const REMARQUE_MIN = 5;
export const REMARQUE_MAX = 2000;
export const TEXTE_PV_MIN = 20;
export const TEXTE_PV_MAX = 10000;

/** Codes des points de l'ordre du jour (POINTS_ORDRE_DU_JOUR du serveur) ; « autre » demande une précision. */
export const POINT_AUTRE = "autre";

/** Motifs prédéfinis d'une annulation (choix de l'écran ; le texte envoyé est le libellé, avec la précision dictée). */
export const MOTIFS_ANNULATION = ["date", "report", "indisponibilite", "plan", "autre"] as const;
export type MotifAnnulation = (typeof MOTIFS_ANNULATION)[number];

/** Phrases prédéfinies du texte du procès-verbal, ajoutées au texte d'un clic (libellés dans i18n). */
export const PHRASES_PV = ["examen", "remarques", "fiches", "moyens", "suite", "aucune"] as const;

export type ModuleCommission = {
  module_id: number;
  module_numero: number;
  module_nom: string;
  module_nom_arabe?: string;
};

export type Convocation = ModuleCommission & {
  /** Directeur prévenu (ou qui a lu ou pointé) ; vide si le module n'a pas de directeur désigné. */
  directeur: string | null;
  convoque: boolean;
  lue_le: string | null;
  present_le: string | null;
};

export type Remarque = ModuleCommission & {
  id: number;
  auteur: string;
  texte: string;
  fiche_id: number | null;
  fiche_module_numero: number | null;
  creee_le: string;
  peut_retirer?: boolean;
};

export type PresentPv = ModuleCommission & { directeur: string | null; present_le: string | null };
export type AbsentPv = ModuleCommission & { directeur: string | null; convocation_lue: boolean };

/** Contenu du procès-verbal : figé à la clôture ; provisoire tant que la réunion est convoquée. Les listes sont
 *  facultatives : un procès-verbal clos avant cette règle ne les a pas. */
export type ProcesVerbal = {
  numero: number;
  plan_id: number;
  plan_reference: string;
  plan: string;
  version: number;
  president: string;
  secretariat: string;
  convoquee_le: string | null;
  date_reunion: string | null;
  lieu: string;
  ordre_du_jour: string;
  points_odj?: string[];
  precision_odj?: string | null;
  presents?: PresentPv[];
  absents?: AbsentPv[];
  remarques?: Remarque[];
  texte?: string | null;
  clos_par: string | null;
  clos_le: string | null;
  base_legale: string;
};

export type Reunion = {
  id: number;
  plan_id: number;
  numero: number;
  etat: EtatReunion;
  etat_libelle: string;
  convoquee_par: string;
  convoquee_le: string;
  date_reunion: string;
  /** Le pointage ouvre 30 minutes avant la réunion. */
  pointage_des: string;
  lieu: string;
  ordre_du_jour: string;
  points_odj: string[];
  precision_odj: string | null;
  convocations: Convocation[];
  presents: number;
  /** Numéros des modules absents : le PV ne se clôt que si tous les modules sont présents. */
  absents: number[];
  remarques: Remarque[];
  /** Brouillon du texte du procès-verbal (secrétariat et secrétaire général seulement, réunion convoquée). */
  texte_pv: string | null;
  /** Secrétariat de la commission (décret 19-59, art. 8) : « Protection civile (module 1) — nom du directeur ». */
  secretariat: string;
  /** La personne connectée tient le secrétariat (directeur du module 1) : présences et brouillon du PV. */
  est_secretaire: boolean;
  peut_pointer_pour: boolean;
  motif_annulation: string | null;
  pv_clos_le: string | null;
  pv_clos_par: string | null;
  pv: ProcesVerbal | null;
  /** Module dont la personne connectée est le directeur désigné sur le territoire du plan. */
  mon_module_id: number | null;
  ma_convocation_lue: boolean;
  je_suis_present: boolean;
  peut_accuser_lecture: boolean;
  peut_pointer: boolean;
  pointage_ouvert: boolean;
  peut_remarquer: boolean;
  peut_rediger_pv: boolean;
  peut_cloturer: boolean;
  peut_annuler: boolean;
  peut_reconvoquer: boolean;
};

export type PointOrdreDuJour = { code: string; libelle: string };
export type FicheCommission = ModuleCommission & { id: number };

/** Raison du blocage de la soumission par la commission, en code (traduit par l'écran) et paramètres. */
export type CodeBlocageCommission = "reunion_ouverte" | "aucun_pv" | "renvoi" | "fiche_validee" | "semestre";
export type BlocageCommission = {
  code: CodeBlocageCommission;
  /** Renvoi par l'autorité ou validation de la fiche. */
  date: string | null;
  /** Module de la fiche validée après le PV. */
  module: number | null;
  /** Semestre du plan (libellé français, année et numéro). */
  semestre: string | null;
  annee: number | null;
  semestre_numero: 1 | 2 | null;
};

export type Commission = {
  plan_id: number;
  plan_etat: string;
  reunions: Reunion[];
  pv_clos: boolean;
  /** Ce qui bloque la soumission du plan du côté de la commission ; vide si rien ne bloque. */
  blocage: string | null;
  /** Même raison en code, pour l'afficher dans la langue de l'écran. */
  blocage_raison: BlocageCommission | null;
  peut_convoquer: boolean;
  /** Choix prédéfinis : points de l'ordre du jour, fiches du plan (pour une remarque sur une fiche). */
  points_odj: PointOrdreDuJour[];
  fiches: FicheCommission[];
};

export type ConvocationIn = {
  /** Heure d'Algérie, sans fuseau (AAAA-MM-JJTHH:MM) : le serveur l'interprète ainsi. */
  date_reunion: string;
  lieu: string;
  points: string[];
  precision: string | null;
};

export type RemarqueIn = { texte: string; fiche_id: number | null };

/** Plan proposé dans l'écran de la commission (liste des plans, ou fiches du directeur désigné d'avance). */
export type PlanCommission = { id: number; libelle: string; territoire: string | null; version: number | null; etat: string };

/** Ordre de choix du plan affiché : celui en rédaction d'abord. */
const PRIORITE_ETAT = ["en_redaction", "soumis", "approuve", "en_vigueur", "archive"];

export function trierPlans(plans: PlanCommission[]): PlanCommission[] {
  const rang = (etat: string) => {
    const i = PRIORITE_ETAT.indexOf(etat);
    return i < 0 ? PRIORITE_ETAT.length : i;
  };
  return [...plans].sort((a, b) => rang(a.etat) - rang(b.etat) || (b.version ?? 0) - (a.version ?? 0) || b.id - a.id);
}

/** Texte saisi : bornes du serveur (espaces de début et de fin non comptés). */
export function texteValide(texte: string, minimum: number, maximum: number): boolean {
  const n = texte.trim().length;
  return n >= minimum && n <= maximum;
}

/** Ajoute une phrase à la fin d'un texte (nouvelle ligne si le texte n'est pas vide). */
export function ajouterPhrase(texte: string, phrase: string): string {
  const debut = texte.trimEnd();
  return debut ? `${debut}\n${phrase}` : phrase;
}

/** Remarques regroupées par module, dans l'ordre des numéros. */
export function parModule<T extends ModuleCommission>(lignes: T[]): { module: ModuleCommission; lignes: T[] }[] {
  const groupes = new Map<number, { module: ModuleCommission; lignes: T[] }>();
  for (const ligne of [...lignes].sort((a, b) => a.module_numero - b.module_numero)) {
    const groupe = groupes.get(ligne.module_id) ?? { module: ligne, lignes: [] };
    groupe.lignes.push(ligne);
    groupes.set(ligne.module_id, groupe);
  }
  return [...groupes.values()];
}
