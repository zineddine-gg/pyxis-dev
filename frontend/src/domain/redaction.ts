// Sprint 3 : rapport de levée, rédaction du plan ORSEC (secrétaire général, PCF, autorité), dictée vocale.

import type { CachetActe } from "./cachets";
import type { BlocageCommission } from "./commission";
import type { Periode } from "./designations";
import type { ModuleParType } from "./orsec";

/** Moyens humains (canevas) : cadre, agent de maîtrise, agent d'exécution. */
export type Categorie = "cadre" | "maitrise" | "execution";
export const CATEGORIES: Categorie[] = ["cadre", "maitrise", "execution"];

/** Personne de la fiche : toujours un compte du module (compte_id). Nom, prénom, e-mail, organisme et numéros
 * viennent du compte ; le PCF indique la fonction dans le module et la catégorie. */
export type Personne = {
  compte_id?: number | null;
  nom: string;
  prenom: string;
  fonction: string;
  categorie: Categorie | "";
  organisme: string;
  commune: string;
  telephone: string;
  telephone2: string;
  email: string;
  /** Numéro fixe (bureau) du compte, relu par le serveur à la lecture d'une fiche (consultation du plan). */
  telephone_fixe?: string;
};

/** Compte du module proposé au PCF (le responsable est un PCF ou un PCO). */
export type CompteModule = Personne & { role: string; role_libelle: string; peut_etre_responsable: boolean };

export const PERSONNE_VIDE: Personne = {
  compte_id: null, nom: "", prenom: "", fonction: "", categorie: "", organisme: "", commune: "", telephone: "", telephone2: "", email: "",
};

export const estVide = (p: Personne | undefined | null) => !p || (!p.compte_id && !p.nom && !p.prenom && !p.email);

/** État d'un moyen (annexe 2) : mêmes codes que l'inventaire du module. */
export type EtatMoyen = "disponible" | "indisponible";

/** `nature` : type du moyen (vehicule, engin, materiel, equipe, medical) ; `moyen_id` : repris de l'inventaire du module. */
export type MoyenFiche = {
  designation: string;
  nature: string;
  quantite: number;
  etat: EtatMoyen;
  localisation: string;
  moyen_id?: number | null;
};

export type EtatFiche = "a_remplir" | "remise" | "a_corriger" | "validee";
// OC-10 : « approuve » = plan du prochain semestre approuvé, en vigueur le jour de la bascule.
// Décret 19-59, art. 10 : « vise_attente » = plan communal approuvé par le P/APC, en attente du visa du wali.
export type EtatPlanOrsec = "en_redaction" | "soumis" | "vise_attente" | "approuve" | "en_vigueur" | "archive";

export type FicheResume = {
  id: number;
  module_id: number;
  module_numero: number;
  module_nom: string;
  module_nom_arabe: string;
  etat: EtatFiche;
  etat_libelle: string;
  redacteur: string | null;
  redacteur_id: number | null;
  nb_agents: number;
  nb_suppleants: number;
  relances: number;
  remise_le: string | null;
  validee_le: string | null;
  commentaire: string | null;
  /** Fiche 03 : titre du responsable du module (le PCF) au niveau du plan, et texte complet du document. */
  autorite?: string;
  autorite_detail?: string;
  /** OC-10 : rôle du rédacteur au semestre du plan (anciens plans : le rôle de l'époque). */
  redacteur_libelle_epoque?: string;
};

export type Fiche = FicheResume & {
  plan_id: number;
  plan: string;
  plan_etat: EtatPlanOrsec;
  responsable: Personne;
  suppleants: Personne[];
  membres: Personne[];
  missions: string[];
  /** L5 : missions de la phase de relèvement (les autres sont celles de l'urgence). */
  missions_releve?: string[];
  moyens: MoyenFiche[];
  moyens_humains: Record<Categorie, number>;
  peut_modifier: boolean;
  peut_remettre: boolean;
  peut_revoir: boolean;
  peut_valider: boolean;
};

export type PlanOrsec = {
  id: number;
  reference: string;
  libelle: string;
  territoire_id: number;
  territoire: string;
  niveau: "commune" | "wilaya";
  version: number;
  etat: EtatPlanOrsec;
  etat_libelle: string;
  echeance: string | null;
  ouvert_par: string;
  ouvert_le: string;
  soumis_le: string | null;
  decide_par: string | null;
  decide_le: string | null;
  arrete_numero: string | null;
  /** L5 : délibération de l'APC / APW et scans signés et cachetés du plan et du visa (fiche 10). */
  deliberation_numero?: string | null;
  deliberation_date?: string | null;
  scan_plan?: boolean;
  scan_plan_le?: string | null;
  scan_visa?: boolean;
  scan_visa_le?: string | null;
  peut_deposer_scan_plan?: boolean;
  /** Complément de la tâche 51 : actes signés joints par l'autorité (acte → date du dépôt), visa du secrétariat du
   *  plan (chef de l'unité de la Protection civile) et tableau « التحيين » d'après les versions approuvées. */
  scans_actes?: Partial<Record<ActeScan, string>>;
  peut_deposer_scan_acte?: boolean;
  peut_viser_secretariat?: boolean;
  mises_a_jour?: MiseAJour[];
  motif_renvoi: string | null;
  en_vigueur_le: string | null;
  /** Révision au plus tard (décret 19-59, art. 46) et prochain rappel au secrétaire général. */
  revision_avant?: string | null;
  prochain_rappel?: string | null;
  /** Rapports de levée et d'exercice rattachés au plan (art. 48). */
  rapports?: RapportRattache[];
  fiches: FicheResume[];
  peut_coordonner: boolean;
  peut_approuver: boolean;
  /** Visa du wali sur le plan communal (décret 19-59, art. 10). */
  vise_par?: string | null;
  vise_le?: string | null;
  peut_viser?: boolean;
  /** Suite 7, tâche 51 : cachet et signature figés à l'approbation et au visa (images lues avec les droits du plan). */
  cachets?: CachetActe[];
  /** Plan approuvé (et visé s'il est communal) ou archivé : plus modifiable, la révision passe par une nouvelle version. */
  verrouille?: boolean;
  /** OC-12 C1 (D27) : ce qui bloque la soumission du côté de la commission (pas de procès-verbal clos ou frais, réunion
   *  encore ouverte) ; vide si rien ne bloque ou si le plan n'est plus en rédaction. */
  commission_blocage?: string | null;
  /** Même raison en code, pour l'afficher dans la langue de l'écran. */
  commission_blocage_raison?: BlocageCommission | null;
  /** OC-10 : semestre du plan (null : ancien plan sans semestre) ; plan du prochain semestre. */
  periode?: Periode | null;
  plan_futur?: boolean;
  /** Consultation du plan : numéro et nom de la wilaya (couverture), position du territoire (carte de la fiche 01). */
  wilaya_numero?: string | null;
  wilaya_nom?: string | null;
  latitude?: number | null;
  longitude?: number | null;
};

export type RapportRattache = { id: number; reference: string; plan_reference: string; type: string; exercice: boolean; cree_le: string };

export type Controle = {
  code: string;
  libelle: string;
  ok: boolean;
  bloquant: boolean;
  details: string[];
  /** Suite 2, tâche 15 : les mêmes détails en arabe (noms et numéros inchangés). */
  details_ar?: string[];
  nombre: number;
};

/** Agent sans compte, dont le PCF demande la création à l'administrateur. E-mail par défaut nomprenom@cadm.dz ;
 * mot de passe initial : nomprenom suivi de l'année de création (donné une fois le compte créé). */
export type PersonneACreer = {
  nom: string;
  prenom: string;
  fonction: string;
  categorie: Categorie | "";
  telephone: string;
  telephone2: string;
  commune_id: number | null;
  commune?: string;
  email?: string;
  statut?: "a_creer" | "cree" | "refuse" | "";
  compte_id?: number | null;
  annee?: number | null;
  ligne?: number | null;
  mot_de_passe_initial?: string | null;
};

export const PERSONNE_A_CREER_VIDE: PersonneACreer = {
  nom: "", prenom: "", fonction: "", categorie: "execution", telephone: "", telephone2: "", commune_id: null,
};

export type DemandeComptes = {
  id: number;
  fiche_id: number | null;
  demandeur: string;
  module_numero: number;
  module_nom: string;
  territoire: string;
  etat: "en_attente" | "traitee" | "refusee";
  etat_libelle: string;
  motif_refus: string | null;
  cree_le: string;
  traitee_le: string | null;
  traitee_par: string | null;
  lignes: PersonneACreer[];
  peut_traiter: boolean;
};

export type VerificationComptes = {
  lignes: PersonneACreer[];
  erreurs: { rang: number; ligne?: number; message: string }[];
  demande: DemandeComptes | null;
};

export type ImportCsv = {
  id: number;
  fiche_id: number;
  nom_fichier: string;
  lignes: Personne[];
  erreurs: { ligne: number; message: string }[];
  /** Agents du fichier sans compte : à faire créer par l'administrateur. */
  a_creer: PersonneACreer[];
  applique: boolean;
};

export type RapportResume = {
  id: number;
  reference: string;
  plan_id: number;
  plan: string;
  niveau: "commune" | "wilaya" | "national";
  exercice: boolean;
  destinataire: string;
  destinataire_role: string;
  destinataire_territoire: string | null;
  auteur: string;
  cree_le: string;
  /** Suite 13, tâche 103 : aucun compte du destinataire ; l'autorité du plan transmet le rapport par ses canaux. */
  sans_destinataire: boolean;
  transmis_le: string | null;
  transmis_par: string | null;
  peut_noter_transmission: boolean;
};

export type PhaseRapport = { phase: string; libelle: string; debut: string | null; fin: string | null; duree_minutes: number | null };

export type ModuleRapport = {
  numero: number;
  nom: string;
  mobilise_le: string | null;
  libere_le: string | null;
  duree_minutes: number | null;
  appeles: number;
  confirmes: number;
  indisponibles: number;
  agents: { nom: string; etat: "present" | "indisponible" | "sans_reponse" }[];
  /** L1 : « attente » si le module n'a jamais été engagé sur le terrain ; heure du premier engagement. */
  etat?: "attente" | "engage";
  engage_le?: string | null;
};

export type ContenuRapport = {
  reference?: string;
  destinataire?: string;
  exercice: boolean;
  /** L6 (art. 47 et 48) : exercice du programme annuel dont ce plan est la simulation. */
  exercice_programme?: { id: number; date_prevue: string; avis_pc: string | null; avis_precision: string | null; arrete_le: string | null } | null;
  // Suite 9, tâche 65 : bilan de l'exercice joint au rapport (note calculée par des règles), une fois l'exercice terminé.
  bilan_exercice?: {
    exercice_id: number; note: number; chaine: number; modules: number; autorite: number; version: string;
    calcule_le: string; notes_modules: { module: number; note: number }[]; commentaire_fr: string; commentaire_ar: string;
  } | null;
  plan: {
    reference: string;
    libelle: string;
    niveau: string;
    territoire: string;
    type_code: string;
    type_nom: string;
    motif: string;
    origine: string | null;
    declenche_par: string;
    declenche_le: string | null;
    leve_par: string | null;
    leve_le: string | null;
    motif_levee: string | null;
    duree_minutes: number | null;
  };
  phases: PhaseRapport[];
  modules: ModuleRapport[];
  effectifs: { appeles: number; confirmes: number; indisponibles: number };
  interventions: { total: number; hors_controle: number; appuis: { module: string; etat: string; intervention: number }[] };
  plan_englobant: string | null;
  plans_englobes: { reference: string; libelle: string; etat: string }[];
  alertes: { territoire: string; raison: string; debut: string | null; levee: string | null }[];
  chronologie: { date: string | null; action: string; acteur: string }[];
  /** L4 (tâche C) : registre des réquisitions (absent des rapports levés avant). */
  requisitions?: RequisitionRapport[];
  /** Suite, tâche 8 : registre des décisions des PCF (absent des rapports levés avant). */
  decisions_pcf?: DecisionPcfRapport[];
  /** L3 : évacuations signalées « non faites » par la Protection civile et leur traitement (absent des rapports levés
   * avant L3). Jamais les précisions dictées. */
  anomalies_evacuation?: AnomalieEvacuationRapport[];
  /** L5 : suivi des mesures de relèvement à la levée (null si le plan n'est jamais passé en relèvement ; absent des
   * rapports levés avant L5). Les rapports levés avant la relecture du 12/12 portent les anciens codes de mesure : on
   * affiche alors le libellé (français) du serveur. */
  releve?: MesureReleveRapport[] | null;
};

export type DecisionPcfRapport = {
  date: string | null;
  module: number;
  module_nom: string;
  /** Fonction de l'auteur au moment de la décision (jamais son nom). */
  fonction: string;
  motif_code: string;
  motif: string;
  precision: string;
  modules: number[];
};

export type MesureReleveRapport = {
  code: string;
  libelle: string;
  modules: {
    numero: number;
    nom: string;
    nom_arabe?: string;
    etat: EtatMesureReleve;
    etat_libelle: string;
    commentaire: string | null;
    maj_le: string | null;
    designe?: boolean;
  }[];
};

/** L3 : une « évacuation non faite » dans le rapport de levée. Les codes manquent dans les rapports d'avant la relecture
 * du 12/12 : on affiche alors les libellés (français) du serveur. */
export type AnomalieEvacuationRapport = {
  reference: string;
  evacuation: string;
  nature: string;
  motif: string;
  territoire: string;
  signalee_par: string;
  signalee_le: string | null;
  traitee_le: string | null;
  traitement: string;
  nature_code?: string;
  motif_code?: string;
  traitement_code?: string;
};

/** L4 (tâche C) : une réquisition dans le rapport de levée (décret 19-59, art. 42 ; loi 24-04, art. 70). */
export type RequisitionRapport = {
  id: number;
  nature: "personne" | "moyen";
  categorie: string;
  categorie_libelle: string;
  designation: string;
  quantite: number;
  proprietaire: string;
  motif_code: string;
  motif: string;
  reference_arrete: string;
  debut: string;
  fin_prevue: string;
  restitue_le: string | null;
  etat_retour_code: string | null;
  etat_retour: string | null;
  etat_retour_precision: string;
};

/** Compte rendu d'un module pour une phase du plan (urgence, relèvement), rédigé par son PCF. */
export type CompteRendu = {
  id: number;
  /** Rapport de levée : absent tant que le plan n'est pas levé (compte rendu de la phase d'urgence). */
  rapport_id: number | null;
  rapport: string | null;
  plan_id: number;
  plan: string;
  plan_reference: string;
  plan_actif: boolean;
  /** Relecture des lots 0-1 : plan d'exercice (brouillon par l'IA coupé tant qu'il est actif). */
  plan_exercice?: boolean;
  /** urgence (phase d'urgence) | rehabilitation */
  phase: string;
  phase_libelle: string;
  module_numero: number;
  module_nom: string;
  redacteur: string | null;
  /** Titre du PCF qui rédige (« Directeur de la Santé et de la Population »), au niveau du plan. */
  autorite?: string;
  etat: "a_rediger" | "remis";
  actions: string;
  ressources_humaines: string;
  moyens_materiels: string;
  bilan: string;
  difficultes: string;
  remis_le: string | null;
};

export type ChampCompteRendu = "actions" | "ressources_humaines" | "moyens_materiels" | "bilan" | "difficultes";
export const CHAMPS_COMPTE_RENDU: ChampCompteRendu[] = ["actions", "ressources_humaines", "moyens_materiels", "bilan", "difficultes"];

/** Rapport général : le rapport de levée et les comptes rendus des PCF des modules mobilisés. */
export type Rapport = RapportResume & { contenu: ContenuRapport; comptes_rendus: CompteRendu[] };

export type EtatDictee = {
  disponible: boolean;
  message: string;
  duree_max_secondes: number;
  /** Langues de dictée (sprint 4, D4) et modèle renforcé pour l'arabe. */
  langues?: string[];
  arabe_renforce?: boolean;
  /** Dictée en kabyle disponible (modèle local, choisi explicitement). */
  kabyle?: boolean;
  /** Tâche 62 : dictée en darija algérienne disponible (modèle Whisper affiné, choisie explicitement). */
  darija?: boolean;
};

/** Numéro algérien : mobile 05/06/07 + 8 chiffres ou fixe 02 à 04 + 7 chiffres. */
export function telephoneValide(value: string): boolean {
  return /^(0[567]\d{8}|0[234]\d{7})$/.test(value.replace(/\D/g, ""));
}

export function dureeLisible(minutes: number | null | undefined, lang = "fr"): string {
  if (minutes === null || minutes === undefined) return "—";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  const hu = lang === "ar" ? "سا" : "h";
  const mu = lang === "ar" ? "د" : "min";
  return h ? `${h} ${hu} ${String(m).padStart(2, "0")}` : `${m} ${mu}`;
}

/** D48 : le plan entier en un appel (écran de consultation). */
export type DesignationDoc = { module_numero: number; nom_complet: string; libelle: string; designe_par: string | null; designe_le: string; etat: string };
export type CommissionDoc = { reunion_id: number; date_reunion: string; lieu: string; pv_clos_le: string | null; pv_clos_par: string | null; presents: number; convoques: number };
/** Directeur qui ne pouvait plus exercer, remplacé par son suppléant n° 1 pendant le semestre (fiche 10). */
export type BasculeDoc = {
  module_numero: number;
  ancien_nom: string;
  nouveau_nom: string;
  motif: "deces" | "cessation_fonctions" | "incapacite_durable" | "mutation";
  motif_libelle: string;
  precision: string | null;
  par: string;
  faite_le: string;
};
/** L4 (tâche C) : moyen de l'inventaire signalé à la fiche 09 (indisponible, jamais contrôlé, contrôle dépassé). */
export type MoyenSignale = {
  moyen_id: number;
  module_numero: number;
  designation: string;
  type: string;
  quantite: number;
  commune: string;
  etat: string;
  raison: "indisponible" | "jamais_controle" | "controle_depasse";
  controle_le: string | null;
  controle_echeance: string | null;
};
export type DocumentPlan = {
  plan: PlanOrsec;
  fiches: Fiche[];
  designations: DesignationDoc[];
  /** Absent d'un serveur plus ancien. */
  bascules?: BasculeDoc[];
  commission: CommissionDoc | null;
  secretaires_generaux: string[];
  /** L4 (tâche C) : absents d'un serveur plus ancien. */
  moyens_a_signaler?: MoyenSignale[];
  controle_moyens_mois?: number;
  /** Date du calcul de la liste (pour un plan figé : date de la copie) ; null : non calculée (plan figé avant la
   * suite 4, sans copie). */
  moyens_calcules_le?: string | null;
  /** Suite 3, tâche 20 : plan de wilaya, réserves de la wilaya (fiche 10 du canevas de wilaya). */
  reserves?: ReserveDoc[];
  /** Fiche 02 : modules par type et par phase, tels qu'à l'approbation pour un plan figé ; absent d'un serveur plus ancien. */
  modules_par_type?: ModuleParType[];
  /** Suite 4, tâche 26 : date de la copie figée à l'approbation définitive ; null : document calculé à la demande. */
  fige_le?: string | null;
};

/** Réserve de la wilaya (moyen de type « reserve ») : l'aspect (hébergement, secours en nature, médical) n'est pas
 * enregistré dans l'application. */
export type ReserveDoc = {
  moyen_id: number;
  module_numero: number | null;
  designation: string;
  quantite: number;
  commune: string;
  etat: string;
};

/** L5 : une ligne de l'historique des catastrophes du territoire (fiche 01). */
export type BilanHistorique = Partial<Record<"deces" | "blesses" | "disparus" | "sinistres" | "heberges", number>>;
export type LigneHistorique = {
  source: "rapport" | "saisie";
  id: number;
  reference: string | null;
  date: string;
  territoire: string;
  type_code: string;
  type_libelle: string;
  gravite: "normale" | "critique";
  bilan: BilanHistorique | null;
  precision: string | null;
  saisi_par: string | null;
  peut_retirer: boolean;
};
export type HistoriqueCatastrophes = { lignes: LigneHistorique[]; peut_saisir: boolean };
export type EvenementHistoriqueSaisi = {
  date_evenement: string;
  type_code: string;
  gravite: "normale" | "critique";
  bilan: BilanHistorique | null;
  precision: string | null;
};

/** L5 : suivi des mesures de relèvement d'un plan déclenché. */
/** Correction L5-2 : motifs prédéfinis du retrait d'un événement saisi (précision obligatoire pour « autre »). */
export const MOTIFS_RETRAIT_HISTORIQUE = ["doublon", "erreur_saisie", "hors_territoire", "non_confirme", "autre"] as const;
export type MotifRetraitHistorique = (typeof MOTIFS_RETRAIT_HISTORIQUE)[number];

export type EtatMesureReleve = "non_commence" | "en_cours" | "fait";
export type SuiviModuleReleve = {
  numero: number;
  nom: string;
  mobilise: boolean;
  peut_avancer: boolean;
  nom_arabe?: string;
  etat: EtatMesureReleve;
  etat_libelle: string;
  commentaire: string | null;
  maj_le: string | null;
  peut_modifier: boolean;
  /** Suite 13, tâche 104 : chargé de la mesure par l'autorité. */
  designe: boolean;
};
export type MesureReleve = {
  code: string;
  libelle: string;
  faits: number;
  total: number;
  modules: SuiviModuleReleve[];
  /** Suite 13, tâche 104 : fausse, la mesure est « non attribuée » ; l'autorité désigne un module déjà mobilisé. */
  attribuee: boolean;
  peut_designer: boolean;
  candidats: { numero: number; nom: string; nom_arabe: string }[];
};
export type SuiviReleve = {
  plan_id: number;
  reference: string;
  libelle: string;
  actif: boolean;
  phase: string;
  en_releve: boolean;
  mesures: MesureReleve[];
};

/* ---------------------------------------------------------------- suite 13, tâche 100 */

/** Ce qui doit être prêt avant de soumettre le plan (décret 19-59, art. 9). */
export type PreparationPlan = {
  zones: number;
  evenements: number;
  aucune_catastrophe_le: string | null;
  synthese: string | null;
  synthese_le: string | null;
  /** Type du document joint (application/pdf, image/jpeg, image/png), null sans document. */
  piece: string | null;
  peut_modifier: boolean;
  synthese_min: number;
  synthese_max: number;
};

/* ---------------------------------------------------------------- complément de la tâche 51 (suite 7) */

/** Actes signés du dossier d'approbation, joints par l'autorité (scans PDF ou image). */
export const ACTES_SCAN = ["deliberation", "arrete_designation", "arrete_approbation"] as const;
export type ActeScan = (typeof ACTES_SCAN)[number];

/** Intitulés arabes des actes (document du plan toujours en arabe). */
export const ACTES_SCAN_AR: Record<ActeScan, string> = {
  deliberation: "مداولة المجلس الشعبي المصادقة على المخطط (نسخة موقعة)",
  arrete_designation: "قرار تعيين مسؤولي المقاييس الثلاثة عشر (نسخة موقعة)",
  arrete_approbation: "قرار المصادقة على المخطط (نسخة موقعة)",
};

export type ChampFiche = "responsable" | "suppleants" | "membres" | "missions" | "missions_releve" | "moyens";

/** Une ligne du tableau « التحيين » : version approuvée définitivement, modules dont la fiche a changé. */
export type MiseAJour = {
  version: number;
  le: string;
  arrete_numero: string | null;
  premiere: boolean;
  modules: { module: number; champs: ChampFiche[] }[];
};

const CHAMPS_AR: Record<ChampFiche, string> = {
  responsable: "المسؤول",
  suppleants: "المستخلفون",
  membres: "الأعضاء",
  missions: "مهام مرحلة الاستعجال",
  missions_releve: "مهام مرحلة التعافي",
  moyens: "الوسائل المادية",
};

/** Fiches du canevas où paraît chaque champ (choix de l'application, d'après le rendu du plan). */
const FICHES_DU_CHAMP: Record<ChampFiche, string[]> = {
  responsable: ["03", "09"],
  suppleants: ["03", "09"],
  membres: ["09"],
  missions: ["07"],
  missions_releve: ["07"],
  moyens: ["08", "09"],
};

/** Cellules d'une ligne « التحيين » : رقم البطاقة، المراجعة، التعديل (la date est formatée par l'écran). */
export function ligneMiseAJour(m: MiseAJour): { fiches: string; revision: string; modification: string } {
  const revision = `النسخة ${m.version}${m.arrete_numero ? `، قرار رقم ${m.arrete_numero}` : ""}`;
  if (m.premiere) return { fiches: "كل البطاقات", revision, modification: "الإعداد الأول للمخطط في التطبيق" };
  if (m.modules.length === 0) return { fiches: "—", revision, modification: "لا تغيير في بطاقات المقاييس" };
  const fiches = [...new Set(m.modules.flatMap((x) => x.champs.flatMap((c) => FICHES_DU_CHAMP[c] ?? [])))].sort();
  const modification = m.modules
    .map((x) => `المقياس ${x.module}: ${x.champs.map((c) => CHAMPS_AR[c] ?? c).join("، ")}`)
    .join("؛ ");
  return { fiches: fiches.join("، "), revision, modification };
}
