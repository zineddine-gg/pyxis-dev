// L4 (EQ02-454, tâche C) : registre des réquisitions d'un plan déclenché (décret 19-59, art. 42 ; loi 24-04, art. 70).
// Tenu par l'autorité du plan (P/APC ou wali, ou son représentant) ; lu par l'autorité et les PCF des modules mobilisés.
// Listes prédéfinies (catégories, motifs, états au retour) : choix de l'application ; mêmes codes que le serveur
// (requisitions/models.py). Le serveur reste juge des droits et des saisies.

export const NATURES_REQUISITION = ["moyen", "personne"] as const;
export type NatureRequisition = (typeof NATURES_REQUISITION)[number];

export const CATEGORIES_MOYEN_REQ = ["vehicule", "engin", "materiel", "local", "terrain", "ravitaillement", "autre"] as const;
export const CATEGORIES_PERSONNE_REQ = ["sante", "technicien", "conducteur", "autre"] as const;
export const MOTIFS_REQUISITION = ["secours", "soins", "hebergement", "transport", "travaux", "ravitaillement", "autre"] as const;
export type MotifRequisition = (typeof MOTIFS_REQUISITION)[number];
export const ETATS_RETOUR_MOYEN = ["bon_etat", "usure", "endommage", "detruit", "autre"] as const;
export const ETATS_RETOUR_PERSONNE = ["liberee", "autre"] as const;
/** États au retour qui exigent une précision (dommage à décrire). */
export const ETATS_A_PRECISER = ["endommage", "detruit", "autre"];

export const DESIGNATION_REQ_MAX = 120;
export const PROPRIETAIRE_REQ_MAX = 120;
export const ARRETE_REQ_MAX = 60;
export const PRECISION_REQ_MAX = 300;
export const PRECISION_REQ_MIN = 5;
export const QUANTITE_REQ_MAX = 99_999;

export type Requisition = {
  id: number;
  plan_id: number;
  nature: NatureRequisition;
  categorie: string;
  categorie_libelle: string;
  designation: string;
  quantite: number;
  proprietaire: string;
  motif_code: string;
  motif_libelle: string;
  motif_precision: string;
  reference_arrete: string;
  debut: string;
  fin_prevue: string;
  exercice: boolean;
  cree_par: string;
  au_nom_de: string | null;
  cree_le: string;
  restituee: boolean;
  restitue_le: string | null;
  restitue_par: string | null;
  etat_retour_code: string | null;
  etat_retour_libelle: string | null;
  etat_retour_precision: string | null;
  /** Fin prévue dépassée sans restitution. */
  depassee: boolean;
};

export type RegistreRequisitions = {
  plan_id: number;
  actif: boolean;
  exercice: boolean;
  peut_gerer: boolean;
  requisitions: Requisition[];
};

export type RequisitionSaisie = {
  nature: NatureRequisition;
  categorie: string;
  designation: string;
  quantite: number;
  proprietaire: string;
  motif_code: string;
  motif_precision: string;
  reference_arrete: string;
  /** Heure d'Algérie sans fuseau (champ datetime-local). */
  debut: string;
  fin_prevue: string;
};

export type RestitutionSaisie = { etat_retour: string; precision: string; restitue_le?: string };

export const categoriesDe = (nature: NatureRequisition): readonly string[] =>
  nature === "personne" ? CATEGORIES_PERSONNE_REQ : CATEGORIES_MOYEN_REQ;
export const etatsRetourDe = (nature: NatureRequisition): readonly string[] =>
  nature === "personne" ? ETATS_RETOUR_PERSONNE : ETATS_RETOUR_MOYEN;

/** Contrôle de l'écran (le serveur refait tout) : code de l'erreur à afficher, sinon null. */
export function erreurRequisition(s: RequisitionSaisie): string | null {
  if (!categoriesDe(s.nature).includes(s.categorie)) return "categorie";
  if (s.designation.trim().length < 2) return "designation";
  if (s.proprietaire.trim().length < 2) return "proprietaire";
  if (!Number.isInteger(s.quantite) || s.quantite < 1 || s.quantite > QUANTITE_REQ_MAX) return "quantite";
  if (!(MOTIFS_REQUISITION as readonly string[]).includes(s.motif_code)) return "motif";
  if (s.motif_code === "autre" && s.motif_precision.trim().length < PRECISION_REQ_MIN) return "preciser";
  if (s.reference_arrete.trim().length < 2) return "arrete";
  if (!s.debut || !s.fin_prevue) return "dates";
  if (s.fin_prevue <= s.debut) return "fin";
  return null;
}

export function erreurRestitution(nature: NatureRequisition, s: RestitutionSaisie): string | null {
  if (!etatsRetourDe(nature).includes(s.etat_retour)) return "etat";
  if (ETATS_A_PRECISER.includes(s.etat_retour) && s.precision.trim().length < PRECISION_REQ_MIN) return "preciser";
  return null;
}

/** Valeur d'un champ datetime-local à l'heure d'Algérie (UTC+1), décalée de `heures`. */
export function heureAlgerie(heures = 0): string {
  const d = new Date(Date.now() + (1 + heures) * 3_600_000);
  return d.toISOString().slice(0, 16);
}
