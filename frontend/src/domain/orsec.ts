// Chaîne du plan ORSEC (OC-04) : référentiel, interventions, demandes, plans, alertes, appels, notifications.
// Miroir des modules de l'API (backend/app/modules).

import type { DemandeInterne, LigneMoyenPcf, MotifRefusPcf } from "./demandesPcf";
import type { NiveauTerritoire } from "./auth";
import type { Gravite } from "./signalement";
import type { AlerteCitoyen } from "./alerteAutorite";

/* ---------- Référentiel ---------- */

export type Territoire = {
  id: number;
  code: string | null;
  nom: string;
  type: NiveauTerritoire;
  parent_id: number | null;
  parent_nom: string | null;
  latitude: number | null;
  longitude: number | null;
  demo: boolean;
};

export type TerritoireRef = { id: number; nom: string; niveau: NiveauTerritoire };

export type Voisinage = { id: number; niveau: NiveauTerritoire; territoire_a: TerritoireRef; territoire_b: TerritoireRef };

export type Module = {
  id: number;
  numero: number;
  nom: string;
  nom_arabe: string;
  organismes: string[];
  /** Autorité qui dirige le module (le PCF), selon le niveau du territoire (document du cours). */
  autorite_wilaya?: string;
  autorite_commune?: string;
};

export type Organisme = {
  id: number;
  nom: string;
  sigle: string;
  module: string;
  module_id: number | null;
  module_numero: number | null;
  territoire_id: number | null;
  territoire_nom: string | null;
  actif: boolean;
};

export type TypeCatastrophe = {
  code: string;
  libelle: string;
  consignes: string;
  evenements: { code: string; libelle: string }[];
};

/** indicatifs_fixe (sprint 6, D9) : indicatifs acceptés pour le fixe des comptes créés sans rôle (034 pour Béjaïa). */
export type Referentiel = { modules: Module[]; types: TypeCatastrophe[]; modules_par_type?: ModuleParType[]; indicatifs_fixe?: string[] };

/** Fiche 02 du plan : un module engagé pour une catégorie de catastrophe et une phase. */
export type ModuleParType = { type_code: string; etape: Phase; module_numero: number };

export type Parametres = {
  delai_relance_minutes: number;
  // Suite 4, tâche 27 (loi 25-11) : notice « Confidentialité » et durées de conservation (choix de l'application).
  responsable_traitement?: string | null;
  contact_donnees?: string | null;
  duree_signalements_mois?: number;
  duree_comptes_inactifs_mois?: number;
  duree_journal_mois?: number;
  duree_ip_journal_acces_jours?: number;
  // Tâche 61 : pages légales (éditeur, directeur de la publication, hébergeur, déclaration à l'autorité nationale).
  editeur_application?: string | null;
  responsable_publication?: string | null;
  hebergeur?: string | null;
  numero_declaration_anpdp?: string | null;
  // OC-13 C1 (D37), C3 (D39), OC-12 C4 (D30), OC-13 C7 (D43) : délais réglables par l'administrateur.
  point_situation_minutes: number;
  relance_renfort_immediat_minutes: number;
  relance_renfort_minutes: number;
  relance_interdiction_minutes: number;
  rappel_compte_rendu_minutes: number;
  appel_sans_reponse_minutes: number;
  // OC-13 C5 (D41) : intervalle des points de situation envoyés au wali ou au ministre.
  point_superieur_minutes: number;
  // L1 (11/12) : délais selon la gravité du plan et sa phase (les deux réglages ci-dessus = urgence « normale »).
  point_situation_critique_minutes?: number;
  point_situation_releve_minutes?: number;
  point_superieur_critique_minutes?: number;
  point_superieur_releve_minutes?: number;
  // L4 (tâche C) : délai entre deux contrôles d'un moyen de l'inventaire, en mois (1 à 36 ; 6 par défaut).
  controle_moyens_mois?: number;
  // Lot 1 (18/12, choix de l'application) : qui pilote un exercice (secrétaire général par défaut).
  pilote_exercice?: PiloteExercice;
  // Suite 9, tâche 64 : délais indicatifs du référentiel des actions attendues (choix de l'application).
  delai_confirmation_minutes?: number;
  delai_intervention_minutes?: number;
  delai_sur_place_minutes?: number;
  delai_hors_controle_minutes?: number;
  delai_engagement_minutes?: number;
  delai_accuse_evacuation_minutes?: number;
  delai_demande_pc_minutes?: number;
  // Suite 9, tâche 65 : poids de la note d'un exercice (choix de l'application) ; le serveur vérifie les totaux.
  note_poids_chaine?: number;
  note_poids_modules?: number;
  note_poids_autorite?: number;
  note_poids_reactivite?: number;
  note_poids_etapes?: number;
  note_poids_comptes_rendus?: number;
  note_poids_coordination?: number;
  note_poids_conformite?: number;
  // Suite 11, tâche 82 : rayons de base (mètres) de la zone proposée par les règles (choix de l'application).
  zone_rayon_c1_m?: number;
  zone_rayon_c2_m?: number;
  zone_rayon_c3_m?: number;
  zone_rayon_c4_m?: number;
  zone_rayon_c5_m?: number;
  zone_rayon_c6_m?: number;
  zone_rayon_c7_m?: number;
  zone_rayon_c8_m?: number;
  zone_rayon_c9_m?: number;
  zone_rayon_c10_m?: number;
  zone_rayon_defaut_m?: number;
  // 25/12 : signalements d'une même catastrophe et faux signalements (choix de l'application).
  regroupement_actif?: boolean;
  regroupement_rayons?: Record<string, number>;
  signalements_max_par_heure?: number;
  seuil_fausses_alertes?: number;
};

export const PILOTES_EXERCICE = ["secretaire_general", "autorite"] as const;
export type PiloteExercice = (typeof PILOTES_EXERCICE)[number];

/* ---------- Historique des signalements (administrateur) ---------- */

// Suite 3, tâche 18 : motifs prédéfinis du bannissement (même liste que le serveur ; choix de l'application).
export const MOTIFS_BANNISSEMENT = ["faux_repetes", "malveillant", "propos_injurieux", "autre"] as const;
export type MotifBannissement = (typeof MOTIFS_BANNISSEMENT)[number];
export const PRECISION_BANNISSEMENT_MAX = 500;

export type AuteurSignalement = {
  id: number;
  nom_complet: string;
  email: string;
  role_code: string;
  actif: boolean;
  signalements: number;
  rejetes: number;
  /** Rejets classés « fausse alerte volontaire » par la Protection civile. */
  volontaires: number;
};

/** Auteur de fausses alertes volontaires à bannir ou à ignorer, avec les preuves (25/12). */
export type DossierFauxSignalements = {
  auteur: AuteurSignalement;
  alerte_le: string;
  comptes_meme_numero: number;
  preuves: {
    id: number;
    reference: string;
    cree_le: string;
    commune: string;
    categorie_libelle: string;
    description: string;
    motif_decision: string | null;
  }[];
};

export type LigneHistorique = {
  id: number;
  reference: string;
  cree_le: string;
  categorie_libelle: string;
  description: string;
  commune: string;
  statut: string;
  gravite: number | null;
  motif_decision: string | null;
  nature_rejet: "bonne_foi" | "volontaire" | null;
  auteur: AuteurSignalement;
};

/* ---------- Moyens matériels ---------- */

/** L4 (tâche C) : « reserve » = réserve de la wilaya (loi 24-04, art. 77 à 79), nom et quantité libres, saisie par un
 * compte de la wilaya seulement, sans nomenclature officielle. */
export type TypeMoyen = "vehicule" | "engin" | "materiel" | "equipe" | "medical" | "reserve";
export type EtatMoyen = "disponible" | "engage" | "indisponible";

export const TYPES_MOYEN: Record<TypeMoyen, string> = {
  vehicule: "Véhicule",
  engin: "Engin",
  materiel: "Matériel",
  equipe: "Équipe",
  medical: "Moyen médical",
  reserve: "Réserve de la wilaya",
};
/** Types qu'une fiche du plan ORSEC reprend : une réserve de la wilaya n'est pas un moyen de module. */
export const TYPES_MOYEN_FICHE = (Object.keys(TYPES_MOYEN) as TypeMoyen[]).filter((t) => t !== "reserve");
export const ETATS_MOYEN: Record<EtatMoyen, string> = {
  disponible: "Disponible",
  engage: "Engagé",
  indisponible: "Indisponible",
};

export type Moyen = {
  id: number;
  designation: string;
  type: TypeMoyen;
  organisme_id: number;
  organisme_nom: string;
  module_numero: number | null;
  commune: string;
  territoire_id: number | null;
  etat: EtatMoyen;
  /** Nombre d'unités identiques (ex. 50 tentes). */
  quantite: number;
  modifie_le: string;
  /** L4 (tâche C) : date du dernier contrôle (décret 19-59, art. 46 al. 3), échéance, « à contrôler ». */
  controle_le?: string | null;
  controle_echeance?: string | null;
  a_controler?: boolean;
};

/* ---------- Interventions ---------- */

export type EtatIntervention = "en_cours" | "maitrisee" | "hors_controle" | "terminee";
export const ETATS_INTERVENTION: Record<EtatIntervention, string> = {
  en_cours: "En cours",
  maitrisee: "Maîtrisée",
  hors_controle: "Hors de contrôle",
  terminee: "Terminée",
};

export type EtatAffectation = "affecte" | "en_route" | "sur_place" | "termine";
export const ETATS_AFFECTATION: Record<EtatAffectation, string> = {
  affecte: "Affecté",
  en_route: "En route",
  sur_place: "Sur place",
  termine: "Terminé",
};
export const ORDRE_AFFECTATION: EtatAffectation[] = ["affecte", "en_route", "sur_place", "termine"];

/** Ce que l'agent de terrain annonce à son PCO (le message radio). */
export type NiveauAlerte = "hors_controle" | "tres_grave";
export const NIVEAUX_ALERTE: Record<NiveauAlerte, string> = { hors_controle: "Hors de contrôle", tres_grave: "Très grave" };
export type AlerteTerrain = { niveau: NiveauAlerte; message: string; le: string };

export type ModuleRef = { id: number; numero: number; nom: string };
export type AgentRef = { id: number; nom_complet: string; telephone: string | null };

export type SignalementResume = {
  id: number;
  reference: string;
  categorie_libelle: string;
  type_code: string | null;
  description: string;
  commune_id: number | null;
  commune: string;
  adresse: string | null;
  latitude: number | null;
  longitude: number | null;
  nombre_personnes: number;
  gravite: Gravite | null;
  gravite_libelle: string | null;
  statut: string;
  /** Lot 1 (18/12) : signalement d'exercice et son exercice du programme. */
  exercice?: boolean;
  exercice_id?: number | null;
};

export type Affectation = {
  id: number;
  agent: AgentRef;
  etat: EtatAffectation;
  compte_rendu: string | null;
  alerte: AlerteTerrain | null;
  affecte_le: string;
  /** Heure réelle du dernier changement d'état (celle du téléphone si l'agent était hors ligne). */
  etat_le?: string | null;
  maj_le: string;
};

export type Intervention = {
  id: number;
  reference: string;
  etat: EtatIntervention;
  debut: string;
  fin: string | null;
  motif_hors_controle: string | null;
  /** Le PCO a déclaré « hors de contrôle » et le PCF a été prévenu à cette date. */
  pcf_saisi_le: string | null;
  /** Dernière demande de déclenchement envoyée au président de l'APC pour cette intervention. */
  demande: { id: number; reference: string; etat: Demande["etat"]; territoire: string; auteur: string | null } | null;
  /** Plan ORSEC réel déjà déclenché pour ce type de catastrophe (dans le détail seulement). */
  plan_couvrant?: { id: number; libelle: string; niveau: "commune" | "wilaya" | "national"; territoire: { nom: string } } | null;
  /** Le PCF a demandé au président de l'APC l'escalade au plan de wilaya. */
  escalade_le?: string | null;
  module: ModuleRef;
  responsable: AgentRef;
  signalement: SignalementResume;
  affectations: Affectation[];
  /** Renforts demandés par la Protection civile depuis cette intervention (OC-11). */
  appuis: Renfort[];
  /** Demandes de renfort auxquelles cette intervention répond. */
  renforts_recus: Renfort[];
  retour_commentaire: string | null;
  /** L4 : demandes d'agents et de moyens du PCO à son PCF. */
  demandes_internes?: DemandeInterne[];
};

/* ---------- Renforts de la Protection civile (OC-11) ---------- */

export type UrgenceRenfort = "immediat" | "des_que_possible";
export const URGENCES: Record<UrgenceRenfort, string> = { immediat: "Immédiat", des_que_possible: "Dès que possible" };

// L1 (décret 19-59, art. 32 et 39) : la demande du PCO passe d'abord par son PCF (« a_valider »), qui la transmet au
// module demandé (« envoyee ») ou la refuse avec un motif prédéfini (« rejetee »).
export type EtatRenfort = "a_valider" | "envoyee" | "acceptee" | "refusee" | "rejetee" | "annulee";
export const ETATS_RENFORT: Record<EtatRenfort, string> = {
  a_valider: "Validation du PCF attendue",
  rejetee: "Refusé par le PCF",
  envoyee: "Réponse attendue",
  acceptee: "En renfort",
  refusee: "Impossible",
  annulee: "Annulé",
};

/** L1 : motifs prédéfinis du refus d'un renfort par le PCF (même liste que le serveur) ; « autre » exige une précision. */
export const MOTIFS_REJET_RENFORT = ["moyens_suffisants", "module_non_adapte", "deja_sur_place", "situation_maitrisee", "autre"] as const;
export type MotifRejetRenfort = (typeof MOTIFS_REJET_RENFORT)[number];

export type EtatMission = "a_faire" | "en_cours" | "faite";
export const ETATS_MISSION: Record<EtatMission, string> = { a_faire: "À faire", en_cours: "En cours", faite: "Faite" };

/** « dpc » : rattachée à une mission officielle de la DPC ; « equipe » : proposition de l'équipe ; « libre » : écrite à la main. */
export type OrigineMission = "dpc" | "equipe" | "libre";

export type MissionRenfort = {
  id: number;
  texte: string;
  origine: OrigineMission;
  reference: string | null;
  modifiee: boolean;
  etat: EtatMission;
  etat_le: string | null;
  agent: string | null;
  utile: boolean | null;
};

export type Renfort = {
  id: number;
  intervention_id: number;
  module: ModuleRef;
  etat: EtatRenfort;
  cree_le: string;
  urgence: UrgenceRenfort;
  message: string | null;
  perimetre_rayon_m: number | null;
  rdv_lat: number | null;
  rdv_lng: number | null;
  rdv_texte: string | null;
  motif_refus: string | null;
  repondu_le: string | null;
  repondu_par: AgentRef | null;
  demandeur: AgentRef;
  missions: MissionRenfort[];
  /** L1 : « pcf » (validée par le PCF), « implicite » (demandée par le PCF lui-même), « sans_pcf » (aucun PCF joignable),
   * « sans_reponse » (transmise d'office : le PCF n'a pas répondu à ses relances). */
  validation?: "pcf" | "implicite" | "sans_pcf" | "sans_reponse" | null;
  valide_par?: AgentRef | null;
  valide_le?: string | null;
  rejet_code?: MotifRejetRenfort | null;
  motif_rejet?: string | null;
  transmise_le?: string | null;
  relances_pcf?: number;
  /** Relances du module demandé (D39) ; L4 : de son PCF quand il décide. */
  relances?: number;
  /** L4 : « pcf » = décidé par le PCF du module demandé (vide : son PCO répond, circuit de l'OC-11). */
  circuit?: "pcf" | null;
  refus_code?: MotifRefusPcf | null;
  /** L4 : moyens envoyés avec les agents par le PCF du module demandé. */
  moyens_envoyes?: LigneMoyenPcf[];
};

export type RenfortRecu = Renfort & {
  signalement: SignalementResume;
  demande_reference: string;
  intervention_renfort_id: number | null;
};

export type SuggestionMission = { code: string; texte: string; origine: OrigineMission; reference: string };
export type OptionRenfort = { module: ModuleRef; joignable: boolean; derniere: Renfort | null; suggestions: SuggestionMission[] };
export type OptionsRenfort = { type_code: string | null; type_libelle: string | null; modules: OptionRenfort[] };

/** Sans `code` : mission écrite à la main ; avec un code, le texte a pu être modifié. */
export type MissionDemandee = { code: string | null; texte: string };
export type DemandeRenforts = {
  renforts: { module_id: number; missions: MissionDemandee[]; message: string | null }[];
  urgence: UrgenceRenfort;
  perimetre_rayon_m: number | null;
  rdv_lat: number | null;
  rdv_lng: number | null;
  rdv_texte: string | null;
};
export type Cloture = { avis: { mission_id: number; utile: boolean }[]; commentaire: string | null };

export type Tache = {
  id: number;
  etat: EtatAffectation;
  compte_rendu: string | null;
  alerte: AlerteTerrain | null;
  affecte_le: string;
  etat_le?: string | null;
  intervention_id: number;
  intervention_reference: string;
  intervention_etat: EtatIntervention;
  module: ModuleRef;
  responsable: AgentRef;
  signalement: SignalementResume;
  /** Missions demandées par la Protection civile (absent des données gardées hors ligne avant l'OC-11). */
  renforts?: Renfort[];
};

export type AgentModule = {
  id: number;
  nom_complet: string;
  telephone: string | null;
  commune: string | null;
  disponible: boolean;
  taches_en_cours: number;
  /** Relecture des lots 0-1 : missions réelles seulement (une tâche d'exercice ne rend pas l'agent occupé pour le réel). */
  taches_reelles?: number;
};

/** Missions qui comptent pour la cible : toutes pour un exercice, les réelles seulement pour le réel (règle du 14/12). */
export const tachesPour = (a: AgentModule, exercice: boolean) => (exercice ? a.taches_en_cours : (a.taches_reelles ?? a.taches_en_cours));

/* ---------- Demandes et plans ---------- */

/** Deux phases : urgence (code « urgence ») puis relèvement (reconstruction) ; la levée clôt le relèvement. */
export type Phase = "urgence" | "rehabilitation";
export const PHASES: Record<Phase, string> = { urgence: "Urgence", rehabilitation: "Relèvement" };
export const PHASE_NOM: Record<Phase, string> = { urgence: "phase d'urgence", rehabilitation: "phase de relèvement" };

export const NIVEAUX: Record<NiveauTerritoire, string> = { commune: "communal", wilaya: "de wilaya", national: "national" };

export type TypeRef = { code: string; libelle: string };

/** L1 (11/12) : gravité d'un plan, fixée au déclenchement (choix de l'autorité, ou signalement « critique »), modifiable
 * par l'autorité ou son représentant. Elle règle le rythme des points de situation ; la phase de relèvement prime. */
export type GravitePlan = "normale" | "critique";
export type RegimePlan = "critique" | "normale" | "releve";
export const GRAVITES_PLAN: GravitePlan[] = ["normale", "critique"];
/** Motifs prédéfinis d'un changement de gravité (« autre » exige une précision) : mêmes codes que le serveur. */
export const MOTIFS_GRAVITE = ["aggravation", "victimes", "extension", "stabilisation", "autre"] as const;
export type MotifGravite = (typeof MOTIFS_GRAVITE)[number];

export type PlanRef = {
  id: number;
  reference: string;
  libelle: string;
  niveau: NiveauTerritoire;
  territoire: TerritoireRef;
  actif: boolean;
  exercice: boolean;
  type_code?: string | null;
  type_libelle?: string | null;
};

export type Plan = {
  id: number;
  reference: string;
  libelle: string;
  niveau: NiveauTerritoire;
  territoire: TerritoireRef;
  latitude: number | null;
  longitude: number | null;
  type: TypeRef;
  consignes: string;
  phase: Phase;
  etat: "declenche" | "leve";
  exercice: boolean;
  /** Lot 1 (18/12) : exercice du programme dont le plan d'exercice est issu (ses signalements seulement). */
  exercice_id?: number | null;
  motif: string;
  declenche_par: string;
  declenche_le: string;
  leve_le: string | null;
  leve_par: string | null;
  motif_levee: string | null;
  plan_englobant: PlanRef | null;
  plans_englobes: PlanRef[];
  /** L1 : gravité, son dernier changement, rythme qui en découle et délais attendus (minutes). */
  gravite?: GravitePlan;
  gravite_le?: string | null;
  regime?: RegimePlan;
  delai_point_minutes?: number | null;
  delai_superieur_minutes?: number | null;
  /** `autorite` : titre de l'autorité qui dirige le module (le PCF) au niveau du plan. */
  // OC-13 C6 (D42, retiré par L1) : `supplementaire` et `motif` d'un ancien module ajouté par l'autorité, encore lus.
  // L1 : `etat` (en attente ou engagé sur le terrain), dernier changement et son motif ; `pilotable` : le compte qui lit
  // est le PCF du module et peut l'engager ou le remettre en attente.
  modules: {
    numero: number;
    nom: string;
    mobilise_le: string;
    libere_le: string | null;
    autorite?: string;
    supplementaire?: boolean;
    motif?: string | null;
    /** Code du motif prédéfini (D42) ; vide pour un ancien motif en texte. */
    motif_code?: string | null;
    etat?: "attente" | "engage";
    engage_le?: string | null;
    etat_le?: string | null;
    etat_motif_code?: string | null;
    etat_motif?: string | null;
    pilotable?: boolean;
  }[];
  demande_origine_id: number | null;
  peut_gerer: boolean;
  /** Suite 3 : la levée reste à l'autorité du plan (le wali décide sur un plan communal rattaché sans le lever). */
  peut_lever?: boolean;
  /** Suite 3 : le compte décide au titre du plan qui englobe celui-ci (wali sur un plan communal rattaché). */
  par_autorite_englobante?: boolean;
  /** L4 : le compte lit le fil des messages entre PCF de ce plan (règle du serveur). */
  peut_lire_messages_pcf?: boolean;
  /** Suite, tâche 8 : le compte lit le registre des décisions des PCF (même règle que le serveur). */
  peut_lire_decisions_pcf?: boolean;
  /** Suite 9, tâche 66 : onglets « Préparation des modules » et « Demandes de la PC » (le serveur dit qui les lit). */
  peut_lire_preparation?: boolean;
  peut_lire_demandes_pc?: boolean;
  /** Contrôle de la levée : comptes rendus attendus des deux phases, avec leur état. */
  comptes_rendus: CompteRenduAttendu[];
  /** Vrai une fois remis tous les comptes rendus (plan en relèvement) ; sinon `levee_raison` dit ce qui manque. */
  levee_possible: boolean;
  levee_raison: string | null;
  /** Suite 2, tâche 15 : la même raison en arabe. */
  levee_raison_ar?: string | null;
};

/** Raison du refus de la levée dans la langue de l'écran (le français si le serveur n'a pas donné l'arabe). */
export function raisonLevee(plan: Pick<Plan, "levee_raison" | "levee_raison_ar">, lang: string): string | null {
  return lang === "ar" && plan.levee_raison_ar ? plan.levee_raison_ar : plan.levee_raison;
}

/** a_venir : demandé au passage en relèvement ; non_demande : rattrapé à la levée ; a_rediger ; remis. */
export type EtatCompteRenduAttendu = "a_venir" | "a_rediger" | "non_demande" | "remis";

export type CompteRenduAttendu = {
  phase: Phase;
  phase_libelle: string;
  module_numero: number;
  module_nom: string;
  etat: EtatCompteRenduAttendu;
  compte_rendu_id: number | null;
  redacteur: string | null;
  remis_le: string | null;
  /** Faux : aucun compte de PCF du module sur le territoire du plan, personne ne peut rédiger. */
  pcf: boolean;
  /** Titre du PCF qui rédige (« Directeur de la Santé et de la Population »), au niveau du plan. */
  autorite?: string;
};

export type OrigineDemande = "hors_controle" | "demande_apc" | "demande_wali" | "proposition_auto";

export type Demande = {
  id: number;
  reference: string;
  niveau: NiveauTerritoire;
  territoire: TerritoireRef;
  origine: OrigineDemande;
  origine_libelle: string;
  auteur: string | null;
  type: TypeRef | null;
  motif: string;
  exercice: boolean;
  etat: "en_attente" | "acceptee" | "refusee";
  motif_refus: string | null;
  cree_le: string;
  traitee_le: string | null;
  traitee_par: string | null;
  relances: number;
  intervention_id: number | null;
  signalement_id: number | null;
  peut_traiter: boolean;
};

export const ETATS_DEMANDE: Record<Demande["etat"], string> = {
  en_attente: "En attente",
  acceptee: "Acceptée",
  refusee: "Refusée",
};

export type AlerteTerritoire = {
  territoire: TerritoireRef;
  latitude: number | null;
  longitude: number | null;
  raisons: { raison: "limitrophe" | "niveau_superieur"; debut: string; plan_source: PlanRef }[];
};

/**
 * Affichage des alertes : la cascade met en alerte les communes limitrophes et le niveau supérieur (la wilaya). Une
 * alerte de wilaya (ou plus haut) s'affiche en bandeau, sans colorier la wilaya ni ses communes : sinon toutes les
 * communes de la wilaya paraîtraient en alerte. Seules les communes réellement en alerte sont dessinées.
 */
export function partagerAlertes<T extends { territoire: TerritoireRef }>(alertes: T[]): { bandeaux: T[]; communes: T[] } {
  return {
    bandeaux: alertes.filter((a) => a.territoire.niveau !== "commune"),
    communes: alertes.filter((a) => a.territoire.niveau === "commune"),
  };
}

export type Effectifs = {
  plan: PlanRef;
  total_appeles: number;
  total_confirmes: number;
  modules: {
    numero: number;
    nom: string;
    /** Titre de l'autorité qui dirige le module (le PCF) au niveau du plan. */
    autorite?: string;
    mobilise: boolean;
    /** L1 : mobilisation en cours en attente ou engagée sur le terrain (vide si libéré). */
    etat?: "attente" | "engage" | null;
    appeles: number;
    confirmes: number;
    indisponibles: number;
    liberes: number;
    agents: {
      participation_id: number;
      agent: string;
      telephone: string | null;
      commune: string | null;
      etat: EtatParticipation;
      appele_le: string;
      confirme_le: string | null;
    }[];
  }[];
};

export type EtatParticipation = "appele" | "confirme" | "indisponible" | "libere";
export const ETATS_PARTICIPATION: Record<EtatParticipation, string> = {
  appele: "Appelé",
  confirme: "Confirmé",
  indisponible: "Indisponible",
  libere: "Libéré",
};

export type Appel = {
  id: number;
  etat: EtatParticipation;
  appele_le: string;
  confirme_le: string | null;
  libere_le: string | null;
  module: string;
  plan: PlanRef;
  type: string;
  phase: Phase;
};

/** Bandeau du citoyen. */
export type Situation = {
  commune: TerritoireRef | null;
  plan: PlanRef | null;
  type: string | null;
  /** Suite 5 : code du type, pour l'afficher dans la langue de l'écran. */
  type_code?: string | null;
  consignes: string | null;
  /** Version arabe connue du serveur (absente si le texte a été réécrit). */
  consignes_ar?: string | null;
  en_alerte: boolean;
  alerte_source: PlanRef | null;
  /** L1 : tous les plans actifs qui couvrent la commune (plusieurs types de catastrophe en même temps). */
  plans?: { plan: PlanRef; type: string; type_code?: string | null; consignes: string; consignes_ar?: string | null }[];
  /** L3 : alertes mises par l'autorité de la commune ou de sa wilaya (sans plan), avec les consignes du type. */
  alertes_autorite?: AlerteCitoyen[];
};

/** Information publique : plans déclenchés et territoires en alerte. */
export type SituationPublique = {
  plans: {
    plan: PlanRef;
    type: string;
    type_code?: string | null;
    consignes: string;
    consignes_ar?: string | null;
    phase: Phase;
    autorite: string;
    declenche_le: string;
    latitude: number | null;
    longitude: number | null;
  }[];
  alertes: AlerteTerritoire[];
  /** L3 : territoires mis en alerte par leur autorité (sans plan), hors exercices. */
  alertes_autorite?: AlerteCitoyen[];
};

/** Tableau de situation du PCF (D38) : un plan, l'état de chaque module mobilisé et son dernier bilan. */
export type SituationAgent = {
  id: number;
  nom: string;
  telephone: string | null;
  commune: string | null;
  etat: EtatParticipation;
};

export type SituationIntervention = {
  id: number;
  reference: string;
  etat: EtatIntervention;
  debut: string;
  commune: string;
  categorie: string;
  gravite: number | null;
};

export type SituationCompteRendu = {
  id: number;
  phase: Phase;
  etat: "a_rediger" | "remis";
  remis_le: string | null;
  actions: string;
  ressources_humaines: string;
  moyens_materiels: string;
  bilan: string;
  difficultes: string;
};

export type SituationModule = {
  numero: number;
  nom: string;
  autorite: string;
  mobilise: boolean;
  mobilise_le: string | null;
  libere_le: string | null;
  appeles: number;
  confirmes: number;
  agents: SituationAgent[];
  interventions: SituationIntervention[];
  /** Renforts demandés ou reçus : `cree_le` donne l'ancienneté. */
  renforts: Renfort[];
  comptes_rendus: SituationCompteRendu[];
  dernier_bilan: string | null;
  dernier_bilan_le: string | null;
  /** L1 : mobilisation en cours en attente ou engagée sur le terrain (vide si libéré) ; heure du premier engagement. */
  etat?: "attente" | "engage" | null;
  engage_le?: string | null;
  /** Suite 11, tâche 88 : point de situation en retard (mêmes règles que le rappel). */
  point_en_retard?: boolean;
};

export type TableauSituation = {
  plan: PlanRef;
  libelle: string;
  phase: Phase;
  etat: "declenche" | "leve";
  exercice: boolean;
  declenche_le: string;
  modules: SituationModule[];
  genere_le: string;
};

/* ---------- Notifications et journal ---------- */

export type Notification = {
  id: number;
  evenement: string;
  message: string;
  /** Suite 2, tâche 15 : version arabe calculée par le serveur (null si le texte n'en a pas). */
  message_ar?: string | null;
  objet_type: string | null;
  objet_id: number | null;
  cree_le: string;
  lu_le: string | null;
};

/** Texte d'une notification dans la langue de l'écran ; le français quand il n'a pas de version arabe. */
export function texteNotification(n: Pick<Notification, "message" | "message_ar">, lang: string): string {
  return lang === "ar" && n.message_ar ? n.message_ar : n.message;
}

export type EntreeJournal = {
  id: number;
  date: string;
  acteur: string | null;
  action: string;
  objet_type: string;
  objet_id: number | null;
  details: Record<string, unknown>;
};

/* ---------- Alertes sonores ---------- */

/** Événements qui déclenchent la sirène et la fenêtre d'alerte : un plan touche la personne directement. */
export const EVENEMENTS_SIRENE = [
  "CONSIGNES", // citoyen : plan déclenché sur sa commune
  "EVACUATION_CITOYENS", // citoyen : l'autorité ordonne d'évacuer un lieu de sa commune (choix de l'application)
  "EVACUATION_COMMUNE", // autorité et Protection civile de la commune dont les habitants sont prévenus
  "APPEL", // agent : appelé sur un plan
  "PLAN_DECLENCHE", // rôles des modules mobilisés, autorités
  "DEMANDE_DECLENCHEMENT", // autorité saisie
  "RELANCE_DEMANDE",
  "PROPOSITION_ESCALADE",
  "MISE_EN_ALERTE",
  "ALERTE_TERRAIN", // PCO : un agent sur place signale une situation hors de contrôle ou très grave
  "HORS_CONTROLE", // PCF : un PCO déclare la situation hors de contrôle
  "RENFORT_IMMEDIAT", // PCO : la Protection civile demande un renfort immédiat
  "RELANCE_RENFORT", // PCO : un renfort demandé est toujours sans réponse (OC-13 C3, D39)
  "RENFORT_A_VALIDER", // PCF : son PCO demande un renfort, à valider ou refuser (L1)
  "RELANCE_VALIDATION_RENFORT", // PCF : un renfort de son PCO attend toujours sa validation (L1)
  "RENFORT_A_DECIDER", // PCF du module demandé : renfort à accepter (en envoyant ses agents) ou refuser (L4)
  "RENFORT_A_DIRIGER", // PCO du module demandé : son PCF envoie ses agents, il les dirige sur place (L4)
  "DEMANDE_INTERNE", // PCF : son PCO demande des agents et des moyens en plus (L4)
  "RELANCE_DEMANDE_INTERNE", // PCF : demande de son PCO toujours sans réponse ; PCO : demande restée sans réponse (L4)
  "INTERDICTION_A_FAIRE_RESPECTER", // PCO du module 2 : zone interdite à faire respecter (OC-12 C4, D30)
  "RELANCE_INTERDICTION", // PCO du module 2 : zone interdite toujours sans prise en charge (OC-12 C4, D30)
  "RAPPEL_APPEL", // agent : appel du plan resté sans réponse (OC-13 C7, D43)
  "RELANCE_APPEL", // agent : son PCO le relance (OC-13 C7, D43)
  "EVACUATION_PROPOSEE", // autorité : la Protection civile propose une évacuation, à décider (OC-12 C2, D28)
  "EVACUATION_DECIDEE", // PCO et PCF des modules prévenus : évacuation décidée (OC-12 C2, D28)
  "ALERTE_AUTORITE", // PCO et PCF des modules du type : territoire mis en alerte par son autorité, sans plan (L3)
  "EVACUATION_NON_FAITE", // autorité : la Protection civile signale une évacuation non faite ou pas commencée (L3)
  "ANOMALIE_EVACUATION_IA", // PCF de la Protection civile, autorité : signalement de l'IA, à vérifier (IA3)
];

/** Événements signalés par un bip court (sans fenêtre d'alerte). */
export const EVENEMENTS_BIP = [
  "NOUVEAU_SIGNALEMENT",
  "SIGNALEMENT_AGGRAVE", // PCO de la Protection civile : plus de personnes touchées sur une alerte déjà connue (25/12)
  "SIGNALEMENT_REJOINT", // PCO de la Protection civile : un signalement de plus sur une alerte déjà traitée (25/12)
  "FAUX_SIGNALEMENTS", // administrateur : auteurs de fausses alertes volontaires à traiter (25/12)
  "ALERTE_CONFIRMEE",
  "DEMANDE_APPUI",
  "RENFORT_REPONSE",
  "AFFECTATION",
  "DEMANDE_TRANSMISE",
  "CHANGEMENT_PHASE",
  "RENFORT_SANS_REPONSE", // PCF : renfort resté sans réponse malgré les relances (OC-13 C3, D39)
  "RENFORT_REFUSE", // PCF : le module demandé refuse le renfort (OC-13 C3, D39)
  "MISSION_ZONE", // agent : envoyé surveiller une zone (OC-12 C3, D29)
  "MISSION_ZONE_COMPTE_RENDU", // PCO : compte rendu d'un agent envoyé sur une zone (OC-12 C3, D29)
  "INTERDICTION_SANS_REPONSE", // PCF du module 2, Protection civile : zone interdite sans prise en charge (D30)
  "INTERDICTION_PRISE_EN_CHARGE", // Protection civile : le module 2 fait respecter l'interdiction (D30)
  "INTERDICTION_LEVEE", // PCO du module 2 : la zone n'est plus interdite (D30)
  "RAPPEL_COMPTE_RENDU", // PCF : compte rendu de son module toujours pas remis (OC-13 C7, D43)
  "COMPTES_RENDUS_EN_RETARD", // autorité : récapitulatif des comptes rendus en retard (OC-13 C7, D43)
  "APPELS_SANS_REPONSE", // PCO : agents de son module sans réponse à l'appel (OC-13 C7, D43)
  "EVACUATION_REFUSEE", // Protection civile : l'autorité refuse l'évacuation proposée (OC-12 C2, D28)
  "EVACUATION_LEVEE", // modules prévenus : fin de l'évacuation (OC-12 C2, D28)
  "EVACUATION_RETIREE", // autorité : la Protection civile retire sa proposition (OC-12 C2, D28)
  "POINT_SUPERIEUR", // wali, ministre : point de situation d'un plan du niveau inférieur (OC-13 C5, D41)
  "POINT_SUPERIEUR_A_TRANSMETTRE", // autorité du plan : point à transmettre, aucun compte du destinataire (D41)
  "DELEGATION_DONNEE", // représentant, SG : le wali ou le président de l'APC désigne son représentant (L2)
  "DELEGATION_REVOQUEE", // représentant, SG : fin de la délégation (L2)
  "ACTE_REPRESENTANT", // wali, président de l'APC : action faite en son nom par son représentant (L2)
  "RENFORT_REJETE", // PCO de la Protection civile : son PCF refuse de transmettre le renfort (L1)
  "RENFORT_TRANSMIS", // PCO qui demande, PCF du module demandé : renfort validé et transmis (L1)
  "MODULE_ENGAGE", // autorité, PCO du module, Protection civile : module engagé sur le terrain (L1)
  "MODULE_EN_ATTENTE", // autorité, PCO du module, Protection civile : module remis en attente (L1)
  "GRAVITE_PLAN", // PCO et PCF des modules mobilisés, autorité : gravité du plan changée, nouveau rythme (L1)
  "ALERTE_AUTORITE_LEVEE", // modules du type, citoyens : fin de l'alerte de l'autorité (L3)
  "ALERTE_A_TRANSMETTRE", // wali : aucun compte du ministre, document de la mise en alerte à transmettre (L3)
  "ANOMALIE_EVACUATION_TRAITEE", // Protection civile : l'autorité a traité l'évacuation non faite signalée (L3)
  "TENTE_PCO_INSTALLEE", // PCF de la Protection civile, autorité, PCO des modules mobilisés : tente installée (L4)
  "TENTE_PCO_DEPLACEE", // mêmes comptes et PCO présents : la tente change de place (L4)
  "TENTE_PCO_FERMEE", // PCO présents, PCF de la Protection civile, autorité : tente fermée (L4)
  "PCO_REJOINT_TENTE", // PCO de la Protection civile, PCF du module : un PCO rejoint la tente (L4)
  "PCO_QUITTE_TENTE", // PCO de la Protection civile, PCF du module : un PCO quitte la tente (L4)
  "POSTE_FIXE_POSITION", // PCF des modules mobilisés, PCO de la Protection civile, autorité : poste fixe (L4)
  "DEMANDE_INTERNE_REPONSE", // PCO : son PCF envoie les agents et moyens demandés, ou refuse (L4)
  "MESSAGE_PCF", // PCF des modules mobilisés : message d'un autre PCF du plan (L4)
  "EXERCICE_PROGRAMME", // SG : exercice programmé par l'autorité (L6, art. 47)
  "EXERCICE_RAPPEL", // autorité, SG : exercice dans 7 jours ou moins (L6)
  "EXERCICE_ANNULE", // SG, PCF du module 1 (sollicité pour l'avis) : exercice annulé (L6)
  "BULLETIN_VEILLE", // autorités, SG, Protection civile : bulletin de la cellule de veille (L6, art. 21)
  "BULLETIN_VEILLE_LEVE", // mêmes destinataires : bulletin levé (L6)
  "EXERCICE_AVIS_DEMANDE", // PCF du module 1 : avis demandé sur un exercice programmé (L6, art. 47)
  "EXERCICE_AVIS_DONNE", // autorité : avis de la Protection civile donné, l'exercice peut être arrêté (L6)
  "EXERCICE_ARRETE", // SG, PCF du module 1 : exercice arrêté au programme par l'autorité (L6)
  "DECISION_AUTORITE_ENGLOBANTE", // président de l'APC : décision du wali sur son plan rattaché (suite 3)
  "DECISION_PCF", // PCF d'un module concerné : décision d'un autre PCF du plan (suite, tâche 8)
  "EXERCICE_A_ARRETER", // autorité : plan réel déclenché pendant un exercice du même type (suite 2, tâche 14)
  "TRACES_SUIVI_TELECHARGEES", // président de l'APC : traces du suivi de son plan téléchargées par le wali (suite 2)
  "DEMANDE_ACTION_PC", // PCF d'un module : la Protection civile lui demande une action de la liste (suite 9, tâche 66)
  "DEMANDE_ACTION_PC_REPONSE", // Protection civile (ou module) : suite d'une demande de la PC (suite 9, tâche 66)
  "MODULE_PAS_PRET", // PCF de la Protection civile : un module mobilisé se déclare pas prêt (suite 9, tâche 66)
  "COMMUNIQUE_A_VALIDER", // autorité : communiqué du module 4 à valider (suite 9, tâche 67a)
  "EVACUATION_CITOYENS_LEVEE", // citoyen : fin de l'évacuation d'un lieu de sa commune
  "EVACUATION_COMMUNE_LEVEE",
  "COMMUNIQUE_OFFICIEL", // citoyen : communiqué validé par l'autorité (suite 9, tâche 67a)
  "COMMUNIQUE_DECIDE", // module 4 : communiqué validé ou refusé (suite 9, tâche 67a)
  "DEGATS_RAPPORT_REMIS", // autorité : rapport des dégâts remis par le module 13 (suite 9, tâche 67b)
];

