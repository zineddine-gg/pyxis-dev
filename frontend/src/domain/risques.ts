// Zones à risque (D15 ; canevas communal 01.ب et 11-01) : type C1 à C10, niveau, emprise, sources.

export type NiveauRisque = "faible" | "moyen" | "eleve";

export type SourceZone = { titre: string; url: string };

export type ZoneRisque = {
  id: number;
  territoire_id: number;
  territoire: string;
  territoire_type: "commune" | "wilaya" | "national";
  type_code: string;
  type_libelle: string;
  niveau: NiveauRisque;
  niveau_libelle: string;
  libelle: string;
  description: string;
  /** Centre et rayon (m) ; null : tout le territoire. */
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  communes: string[];
  sources: SourceZone[];
  /** Zone du référentiel (recherche documentaire) ou saisie par un secrétaire général. */
  reference: boolean;
  actif: boolean;
  motif_retrait: string | null;
  cree_par: string | null;
  modifie_le: string;
  peut_gerer: boolean;
};

export type ZoneRisqueIn = {
  territoire_id: number;
  type_code: string;
  niveau: NiveauRisque;
  libelle: string;
  description: string;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  communes: string[];
  sources: SourceZone[];
};

export type TerritoireGere = { id: number; nom: string; type: string; latitude: number | null; longitude: number | null };

export const NIVEAUX_RISQUE: NiveauRisque[] = ["eleve", "moyen", "faible"];
export const TYPES_RISQUE = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10"];

/** Couleur d'un type de risque sur la carte (feux en rouge, eau en bleu, sol en brun, industrie en violet). */
export const COULEUR_RISQUE: Record<string, string> = {
  C1: "#92400e",
  C2: "#0284c7",
  C3: "#0e7490",
  C4: "#dc2626",
  C5: "#7c3aed",
  C6: "#a21caf",
  C7: "#16a34a",
  C8: "#65a30d",
  C9: "#475569",
  C10: "#d97706",
};

// Contrôles côté interface (le serveur refait tout) : mêmes bornes que l'API.
export const RAYON_MIN = 100;
export const RAYON_MAX = 20000;

export function erreursZone(z: ZoneRisqueIn, cercle: boolean): string[] {
  const erreurs: string[] = [];
  if (!z.territoire_id) erreurs.push("territoire");
  if (!z.type_code) erreurs.push("type");
  if (z.libelle.trim().length < 5) erreurs.push("libelle");
  if (z.description.trim().length < 10) erreurs.push("description");
  if (cercle) {
    if (z.latitude === null || z.longitude === null || Number.isNaN(z.latitude) || Number.isNaN(z.longitude)) erreurs.push("centre");
    if (z.rayon_m === null || z.rayon_m < RAYON_MIN || z.rayon_m > RAYON_MAX) erreurs.push("rayon");
  }
  if (!z.sources.some((s) => s.titre.trim().length >= 3)) erreurs.push("source");
  if (z.sources.some((s) => s.url.trim() && !/^https?:\/\/\S{3,}$/.test(s.url.trim()))) erreurs.push("url");
  return erreurs;
}
