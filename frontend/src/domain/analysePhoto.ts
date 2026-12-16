// Suite 5, tâche 34 : analyse de la photo d'un signalement par l'IA locale. Une aide à la vérification seulement :
// elle ne confirme, ne rejette, ne classe et ne retarde jamais un signalement (seule la Protection civile décide).

export const ELEMENTS = [
  "feu",
  "fumee",
  "inondation",
  "batiment_effondre",
  "batiment_fissure",
  "route_effondree",
  "route_bloquee",
  "pont_endommage",
  "glissement_terrain",
  "accident_vehicules",
  "arbre_ou_poteau_tombe",
  "pollution_visible",
  "neige_ou_verglas",
] as const;
export type Element = (typeof ELEMENTS)[number];
export type Confiance = "forte" | "moyenne" | "faible";
export type OuiNon = "oui" | "non" | "incertain";
export type EtatAnalyse = "en_attente" | "en_cours" | "terminee" | "echec";
export type AvisCode = "juste" | "en_partie_juste" | "fausse";

export type ResultatAnalyse = {
  elements: { element: Element; confiance: Confiance }[];
  degats_visibles: "aucun" | "legers" | "importants" | "impossible_a_dire";
  passage: "libre" | "gene" | "coupe" | "non_visible";
  personnes_visibles: OuiNon;
  personnes_en_danger: OuiNon;
  qualite: "bonne" | "faible" | "inexploitable";
  hors_sujet: boolean;
  description: string;
};

export type Croisement = {
  type: {
    accord: "accord" | "ecart" | "rien_de_visible" | "non_comparable";
    type_declare: string;
    elements_attendus: string[];
    elements_autres: string[];
  };
  cause: { type_code: string; source: "plan" | "signalements"; nombre: number; a_verifier: true } | null;
};

export type AnalysePhoto = {
  signalement_id: number;
  etat: EtatAnalyse;
  resultat: ResultatAnalyse | null;
  croisement: Croisement | null;
  modele: string | null;
  duree_ms: number | null;
  essais: number;
  erreur: string | null;
  cree_le: string;
  termine_le: string | null;
  avis: { avis: AvisCode; motif: string | null; precision: string | null; le: string } | null;
  peut_relancer: boolean;
  peut_donner_avis: boolean;
  /** Suite 7, tâche 49 : PCO de la Protection civile, signalement ni rejeté ni clos. */
  peut_corriger_type?: boolean;
  /** Types proposés d'après l'écart (bouton « Corriger le type : … »). */
  types_proposes?: string[];
  mention_fr: string;
  mention_ar: string;
};

export const AVIS: AvisCode[] = ["juste", "en_partie_juste", "fausse"];
/** Motifs de l'avis : mêmes codes que le serveur (analyse_photo/referentiels.py). */
export const MOTIFS_AVIS = [
  "element_oublie",
  "element_en_trop",
  "confiance_mal_placee",
  "degats_mal_estimes",
  "passage_mal_estime",
  "personnes_mal_estimees",
  "piege",
  "hors_sujet_mal_juge",
  "photo_inexploitable",
  "autre",
] as const;
export const PRECISION_MAX = 500;

const RANG: Record<Confiance, number> = { forte: 0, moyenne: 1, faible: 2 };

/** Éléments vus, du plus sûr au moins sûr (l'ordre de la liste fermée départage). */
export function elementsTries(resultat: ResultatAnalyse): ResultatAnalyse["elements"] {
  return [...resultat.elements].sort(
    (a, b) => RANG[a.confiance] - RANG[b.confiance] || ELEMENTS.indexOf(a.element) - ELEMENTS.indexOf(b.element),
  );
}

/** Analyse pas encore finie : la fiche se met à jour par le flux en direct. */
export function enAttente(etat: EtatAnalyse | undefined): boolean {
  return etat === "en_attente" || etat === "en_cours";
}

/** Motif obligatoire sauf pour « juste » ; « autre » demande une précision. Rend la clé du message d'erreur. */
export function erreurAvis(avis: AvisCode | null, motif: string | null, precision: string): string | null {
  if (!avis) return "ap.avis.choisir";
  if (avis !== "juste" && !motif) return "ap.avis.motifRequis";
  if (motif === "autre" && !precision.trim()) return "ap.avis.precisionRequise";
  return null;
}
