// OC-10 (sprint 6) : semestres ORSEC (S1, S2), désignations en cascade (le secrétaire général désigne le directeur de
// chaque module, le directeur ses deux suppléants et ses agents), bascule automatique au 1er janvier et au 1er juillet,
// rappels, plans non remis et historique. Miroir de backend/app/modules/designations (schemas.py).

/** Semestre visé par une désignation : celui en cours, ou le prochain (pendant la préparation). */
export type PeriodeCode = "en_cours" | "prochaine";

/** Rôles qui se donnent par désignation (l'administrateur ne les donne plus). */
export type RoleDesigne = "directeur_module" | "responsable_module" | "agent_module";

export type Periode = {
  id: number;
  annee: number;
  semestre: 1 | 2;
  code: "S1" | "S2";
  /** « ORSEC S1 2027 » (français) ; l'écran compose « ORSEC س1 2027 » en arabe (clé cycle.libelle). */
  libelle: string;
  debut: string;
  fin: string;
  /** Jour de la bascule (= début du semestre). */
  echeance: string;
  /** Début de la préparation, un mois et demi avant : 15/11 (S1) ou 15/05 (S2). */
  fenetre_debut: string;
};

export type EtatDesignation = "prevue" | "en_vigueur" | "reconduite" | "terminee" | "retiree";

export type Designation = {
  id: number;
  periode: Periode;
  compte_id: number;
  /** Nom à l'époque de la désignation. */
  nom_complet: string;
  /** Rôle à l'époque : « Directeur de la Santé et de la Population — PCF du module 3 ». */
  libelle: string;
  role_code: RoleDesigne;
  role_libelle: string;
  module_id: number;
  module_numero: number;
  /** Unité : commune ou wilaya du directeur (le territoire du plan ORSEC). */
  territoire_id: number;
  territoire_nom: string;
  territoire_niveau: "commune" | "wilaya";
  etat: EtatDesignation;
  etat_libelle: string;
  /** Nom de qui a désigné ; null : la plateforme (reprise, reconduction). */
  designe_par: string | null;
  designe_le: string;
  debut_le: string | null;
  fin_le: string | null;
  motif_fin: string | null;
  reconduite: boolean;
  origine_id: number | null;
  /** Faux : « compte désactivé — à remplacer ». */
  compte_actif: boolean;
};

/** Compte proposé (sans ses numéros : seulement s'ils sont complets). */
export type Candidat = {
  id: number;
  nom_complet: string;
  email: string;
  profil: "responsable" | "agent" | null;
  territoire_nom: string | null;
  role_actuel_libelle: string;
  numeros_complets: boolean;
  numeros: string[];
};

export type TypeAvis = "rappel_preparation" | "plan_en_retard" | "reconduction" | "bascule_reportee";

export type Avis = {
  id: number;
  periode: Periode;
  territoire_id: number;
  territoire_nom: string;
  type: TypeAvis;
  type_libelle: string;
  /** Reconduction : numéros des modules reconduits faute de directeur désigné. */
  modules: number[];
  message: string;
  cree_le: string;
  regle_le: string | null;
  regle: boolean;
};

export type EtatCycle = {
  aujourdhui: string;
  /** Le serveur est lancé avec DEMO_HORLOGE=true. */
  mode_demo: boolean;
  /** La base a été avancée par la démonstration (définitif). */
  horloge_avancee: boolean;
  en_cours: Periode;
  prochaine: Periode;
  fenetre_ouverte: boolean;
  /** Non null seulement pendant la préparation (bandeau de l'accueil du secrétaire général). */
  preparation: null | { ouverte: true; periode: Periode; echeance: string; plan_etat: string | null };
};

export type PlanDeclencheResume = {
  id: number;
  reference: string;
  libelle: string;
  exercice: boolean;
  declenche_le: string;
  leve_le: string | null;
  rapport_id: number | null;
};

export type PeriodeHistorique = {
  periode: Periode;
  territoire_id: number | null;
  territoire_nom: string | null;
  plan_orsec: null | { id: number; version: number; etat: string; etat_libelle: string; arrete_numero: string | null };
  plans_declenches: PlanDeclencheResume[];
};

export type Unite = {
  module_id: number;
  numero: number;
  nom: string;
  nom_arabe: string;
  /** Titre réel du directeur au niveau du territoire : « Directeur de la Santé et de la Population ». */
  titre_directeur: string;
  directeur: Designation | null;
  suppleants: Designation[];
  /** Directeur en fonction : le suppléant n° 1 qui prendrait le commandement (null : aucun suppléant en fonction). */
  suppleant_n1?: Designation | null;
  agents: number;
  /** Plan déclenché sur le territoire : remplacer ou retirer est refusé jusqu'à la levée. */
  bloque: boolean;
  /** Plan ORSEC du semestre approuvé ou en cours d'approbation : l'équipe ne change plus (raison donnée par le serveur). */
  plan_fige?: string | null;
  compte_inactif: boolean;
  reconduite: boolean;
};

export type MonEquipe = {
  unite: {
    module_id: number;
    numero: number;
    nom: string;
    titre_directeur: string;
    territoire_id: number;
    territoire_nom: string;
    niveau: "commune" | "wilaya";
  };
  periode: Periode;
  periode_code: PeriodeCode;
  directeur: Designation;
  suppleants: Designation[];
  agents: Designation[];
  /** Semestres où ce compte est directeur. */
  periodes_possibles: PeriodeCode[];
  bloque: boolean;
  plan_fige?: string | null;
  fenetre_ouverte: boolean;
};

/** Directeur qui ne peut plus exercer (décision du 11/12) : motifs prédéfinis, dans l'ordre du serveur (MOTIFS_BASCULE). */
export const MOTIFS_BASCULE = ["deces", "cessation_fonctions", "incapacite_durable", "mutation"] as const;
export type MotifBascule = (typeof MOTIFS_BASCULE)[number];
/** Précision facultative : 500 caractères au plus (comme le serveur). */
export const PRECISION_BASCULE_MAX = 500;

/** Le suppléant n° 1 a pris le commandement du module (réponse de /bascule-suppleant). */
export type Bascule = {
  id: number;
  module_numero: number;
  territoire_nom: string;
  periode_libelle: string;
  ancien_nom: string;
  nouveau_nom: string;
  motif: MotifBascule;
  motif_libelle: string;
  precision: string | null;
  par: string;
  faite_le: string;
  nouvelle: Designation;
};

export type Reprise = {
  creees: Designation[];
  non_reprises: { compte_id: number; nom: string; raison: string }[];
};

export type Horloge = {
  active: boolean;
  date_reelle: string;
  date_simulee: string | null;
  aujourdhui: string;
  en_cours: Periode;
  prochaine: Periode;
  fenetre_ouverte: boolean;
  horloge_avancee: boolean;
  /** Bouton facultatif « Aller au 15/05/2027 (préparation) » : la date, si elle est dans le futur. */
  preparation_date: string | null;
};

export type RapportBascule = {
  aujourdhui: string;
  periode: string;
  premier_passage: boolean;
  change: boolean;
  entrees_en_vigueur: string[];
  terminees: number;
  reconduites: number;
  retirees: number;
  reconductions: { territoire: string; modules: number[] }[];
  bascules_reportees: string[];
  plans_en_vigueur: string[];
  plans_reportes: string[];
  plans_archives: string[];
  retards: string[];
  rappels: string[];
  agents_avec_tache: string[];
  non_reconduits: string[];
};

export type ActionHorloge = { horloge: Horloge; message: string; rapport: RapportBascule | null };

/** Deux suppléants (PCO) au plus par module et par semestre (le serveur refuse le troisième). */
export const SUPPLEANTS_MAX = 2;

/** Motif obligatoire d'un retrait : 5 caractères au moins (comme le serveur). */
export const MOTIF_MIN = 5;

/** Une désignation « occupe » le semestre : le compte ne peut pas en avoir une autre pour ce semestre. */
export const ETATS_OCCUPANTS: EtatDesignation[] = ["prevue", "en_vigueur", "reconduite"];

/** Types d'avis montrés dans la vue des retards (le rappel de préparation va au seul secrétaire général). */
export const TYPES_RETARD: TypeAvis[] = ["plan_en_retard", "reconduction", "bascule_reportee"];

/** « 2027-01-01 » → « 01/01/2027 » (dates sans heure : pas de fuseau). */
export function jjmmaaaa(iso: string | null | undefined): string {
  if (!iso) return "";
  const [a, m, j] = iso.slice(0, 10).split("-");
  return a && m && j ? `${j}/${m}/${a}` : iso;
}

/** Une désignation encore active ou prévue peut être retirée (l'historique ne se modifie pas). */
/** Demande du 09/12 : aucune désignation ne se retire (directeur, suppléant, agent) ; elle vaut pour tout le
 *  semestre. Gardé pour les écrans qui affichaient le bouton : il n'apparaît plus. */
export function retirable(_d: Designation): boolean {
  return false;
}

/** Directeur désigné par le P/APC ou le wali : définitif pour le semestre (ni retrait, ni remplacement). Une reprise par
 *  la plateforme (sans auteur) peut encore recevoir la première désignation de l'autorité. */
export function definitive(d: Designation): boolean {
  return d.role_code === "directeur_module" && !!d.designe_par;
}
