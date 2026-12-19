// L6 (EQ02-455), partie soumise à un ordre de changement : sites d'hébergement provisoire du module 7 (décret 19-59,
// art. 16 ; loi 24-04, art. 68). Les sites viennent des documents de la Protection civile ; rien n'est pré-rempli.

export type MotifRetrait = "ferme" | "inadapte" | "doublon" | "autre";
export const MOTIFS_RETRAIT: MotifRetrait[] = ["ferme", "inadapte", "doublon", "autre"];
export const NOM_MAX = 160;
export const SOURCE_MAX = 300;
export const CAPACITE_MAX = 100000;

export type SiteHebergement = {
  id: number;
  territoire_id: number;
  territoire_nom: string;
  nom: string;
  capacite: number;
  source_document: string;
  cree_par: string;
  cree_le: string;
  actif: boolean;
  retire_le: string | null;
  motif_retrait: MotifRetrait | null;
  motif_retrait_libelle: string | null;
  /** Suite 9, tâche 67a : position sur la carte, placée par le PCF du module 7 (vide tant qu'il ne l'a pas placée). */
  latitude?: number | null;
  longitude?: number | null;
};

export type SiteDuPlan = {
  site: SiteHebergement;
  ouvert: boolean;
  deja_ouvert: boolean;
  occupation: number;
  ouvert_le: string | null;
  maj_le: string | null;
  ferme_le: string | null;
};

export type HebergementPlan = {
  plan_id: number;
  exercice: boolean;
  sites: SiteDuPlan[];
  sites_ouverts: number;
  capacite_ouverte: number;
  occupation: number;
};

export type SiteIn = { nom: string; capacite: number; source_document: string };
