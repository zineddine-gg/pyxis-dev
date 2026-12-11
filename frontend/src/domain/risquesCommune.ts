// L5 : page citoyenne « Risques de ma commune » (route publique, sans compte, sans donnée personnelle).

export type PorteeZone = "commune" | "wilaya" | "partagee" | "cercle";

export type ZoneRisqueCommune = {
  id: number;
  libelle: string;
  type_code: string;
  type_libelle: string;
  /** eleve | moyen | faible */
  niveau: string;
  niveau_libelle: string;
  description: string;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  territoire: string;
  /** commune : sur la commune ; wilaya : toute la wilaya ; partagee : zone d'une commune voisine qui la cite ;
   *  cercle : zone de la wilaya dont le cercle touche la commune. */
  portee: PorteeZone;
  sources: { titre: string; url: string }[];
};

/** Consignes réelles d'un type de catastrophe, saisies par l'administrateur (vide : aucune saisie). */
export type ConsignesType = { code: string; libelle: string; consignes: string };

export type RisquesCommune = {
  commune: { id: number; nom: string; wilaya: string | null; latitude: number | null; longitude: number | null };
  zones: ZoneRisqueCommune[];
  types: ConsignesType[];
};

/** Lignes d'une consigne saisie : une étape par ligne non vide (puces et numéros retirés). */
export function etapesConsigne(texte: string): string[] {
  return texte
    .split(/\r?\n/)
    .map((l) => l.replace(/^\s*(?:[-•*]|\d+[.)])\s*/, "").trim())
    .filter((l) => l !== "");
}
