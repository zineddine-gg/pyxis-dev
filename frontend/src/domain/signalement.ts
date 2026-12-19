// Signalements (miroir de backend/app/modules/signalements).

import type { RoleCode } from "./auth";

/** État d'un signalement dans la chaîne ORSEC (OC-04). */
export type Statut =
  | "non_verifie"
  | "confirme"
  | "rejete"
  | "en_intervention"
  | "maitrise"
  | "hors_controle"
  | "clos";

export type SourcePosition = "gps" | "manuelle";

export type Personne = { id: number; nom_complet: string; role_code: RoleCode };

export type Signalement = {
  id: number;
  reference: string;
  categorie: string;
  categorie_libelle: string;
  type_code: string | null;
  type_libelle: string | null;
  description: string;
  commune_id: number | null;
  wilaya: string;
  commune: string;
  adresse: string | null;
  latitude: number | null;
  longitude: number | null;
  source_position: SourcePosition | null;
  nombre_personnes: number;
  degats: string[];
  a_photo: boolean;
  statut: Statut;
  gravite: Gravite | null;
  gravite_libelle: string | null;
  module_nom: string | null;
  motif_decision: string | null;
  decide_le: string | null;
  decide_par: Personne | null;
  auteur: Personne;
  cree_le: string;
  /** Suite 11, tâche 86 : heure réelle d'un signalement fait hors ligne (null : envoyé tout de suite). */
  signale_le?: string | null;
  /** Suite 7, tâche 49 : type corrigé par la Protection civile (le citoyen voit le nouveau type). */
  type_corrige?: boolean;
  /** Lot 1 (18/12) : signalement d'exercice (bandeau « EXERCICE », IA d'aide cachée) et son exercice du programme. */
  exercice?: boolean;
  exercice_id?: number | null;
  source?: string;
};

export type InterventionResume = {
  id: number;
  reference: string;
  module_id: number;
  module_numero: number;
  module_nom: string;
  responsable: string;
  etat: string;
};

/** Vue du module : modules alertés et interventions déjà lancées. */
export type AlerteModule = Signalement & {
  modules_alertes: number[];
  interventions: InterventionResume[];
  /** Suite 7, tâche 49 : historique du type, du plus ancien au plus récent. */
  corrections_type?: CorrectionType[];
};

/* ---------- Suite 7, tâche 49 : correction du type par le PCO de la Protection civile ---------- */

/** Types d'événement proposés (mêmes codes et même ordre que EVENEMENTS, signalements/referentiels.py). */
export const TYPES_EVENEMENT = [
  "seisme",
  "glissement_terrain",
  "inondation",
  "submersion_marine",
  "tempete",
  "froid_neige",
  "canicule",
  "tempete_sable",
  "incendie_foret",
  "accident_industriel",
  "fuite_gaz",
  "radiologique",
  "epidemie",
  "epizootie",
  "pollution",
  "accident_route",
  "rassemblement",
] as const;

/** Motifs prédéfinis de la correction (MOTIFS_CORRECTION_TYPE côté serveur). */
export const MOTIFS_CORRECTION_TYPE = ["photo", "appel_verification", "constat_sur_place"] as const;
export type MotifCorrectionType = (typeof MOTIFS_CORRECTION_TYPE)[number];
export const PRECISION_CORRECTION_MAX = 300;

export type CorrectionType = {
  ancienne_categorie: string;
  ancien_libelle: string;
  nouvelle_categorie: string;
  nouveau_libelle: string;
  motif: string;
  motif_libelle: string;
  motif_libelle_ar: string;
  precision: string;
  auteur: Personne | null;
  le: string;
};

/** Type et gravité proposés au PCO : une aide, jamais appliquée sans son action (RG05). */
export type Suggestion = { categorie: string; gravite: Gravite; confiance: number; explication: string };

/** Mesures proposées par l'IA (EQ02-385) : consultatives, chacune avec sa source ORSEC. */
export type MesureIA = { mesure: string; pertinence: string; source: string | null };
export type ActionsIA = { mesures: MesureIA[]; sources: string[]; abstention: boolean };

/** Sous ce seuil, le serveur n'a reconnu aucun mot du texte et renvoie une valeur par défaut : on ne propose rien. */
export const CONFIANCE_MIN_SUGGESTION = 0.7;

/** Formulaire du citoyen : pas de choix d'organisme, la plateforme route vers les modules. */
export type NouveauSignalement = {
  categorie: string;
  description: string;
  commune_id?: number;
  adresse?: string;
  latitude?: number;
  longitude?: number;
  source_position?: SourcePosition;
  nombre_personnes: number;
  photo?: File | null;
};

export type Gravite = 1 | 2 | 3 | 4;
export const GRAVITES: Record<Gravite, string> = { 1: "Faible", 2: "Modérée", 3: "Grave", 4: "Critique" };

export const STATUTS: Statut[] = ["non_verifie", "confirme", "en_intervention", "hors_controle", "maitrise", "rejete"];

/** Signalement sur lequel un module peut encore lancer une intervention. */
export const STATUTS_INTERVENABLES: Statut[] = ["confirme", "en_intervention", "hors_controle"];

export const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const PHOTO_MAX_MB = 5;
