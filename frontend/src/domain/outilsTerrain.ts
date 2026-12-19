// Suite 9, tâche 67b : outils métier des modules 6, 9 et 11 (réseaux par secteur, qualité de l'eau reliée à la
// consigne au citoyen), 5 et 9 (points de distribution), 3 (places à l'hôpital et évacuations sanitaires, en chiffres
// seulement : aucun nom, loi 25-11) et 13 (recensement des dégâts, coûts, rapport du module). Chaque outil est un choix
// de l'application, à écrire dans un futur OC ; les champs sont vides et remplis par le module.

export type Reseau = "electricite" | "gaz" | "eau" | "telecom";
export const RESEAUX: Reseau[] = ["electricite", "gaz", "eau", "telecom"];
export type EtatReseau = "normal" | "perturbe" | "coupe";
export const ETATS_RESEAU: EtatReseau[] = ["normal", "perturbe", "coupe"];
export type QualiteEau = "potable" | "a_bouillir" | "non_potable";
export const QUALITES_EAU: QualiteEau[] = ["potable", "a_bouillir", "non_potable"];

export type EtatReseauSecteur = {
  id: number;
  plan_id: number;
  exercice: boolean;
  module_numero: number;
  reseau: Reseau;
  secteur: string;
  etat: EtatReseau;
  qualite: QualiteEau | null;
  foyers_touches: number | null;
  consigne_fr: string;
  consigne_ar: string;
  maj_le: string;
  maj_fonction: string;
};
export type ReseauxPlan = {
  plan_id: number;
  exercice: boolean;
  reseaux_ecriture: Reseau[];
  consignes_eau: Record<string, { fr: string; ar: string }>;
  reseaux: EtatReseauSecteur[];
};
export type ReseauIn = { reseau: Reseau; secteur: string; etat: EtatReseau; qualite: QualiteEau | null; foyers_touches: number | null };

export type NatureDistribution = "eau" | "vivres" | "non_alimentaire";
export type PointDistribution = {
  id: number;
  plan_id: number;
  exercice: boolean;
  module_numero: number;
  nom: string;
  nature: NatureDistribution;
  latitude: number;
  longitude: number;
  ouvert: boolean;
  personnes_servies: number;
  maj_le: string;
  maj_fonction: string;
};
export type DistributionsPlan = {
  plan_id: number;
  exercice: boolean;
  module_numero: number | null;
  natures_ecriture: NatureDistribution[];
  points: PointDistribution[];
};

export type Hopital = { id: number; etablissement: string; lits_total: number; lits_libres: number; maj_le: string; maj_fonction: string };
export type EvacuationSanitaire = {
  id: number;
  reference: string;
  hopital_id: number;
  etablissement: string;
  depart: string;
  blesses: number;
  etat: "en_route" | "arrivee";
  cree_le: string;
  arrive_le: string | null;
};
export type SantePlan = {
  plan_id: number;
  exercice: boolean;
  peut_ecrire: boolean;
  lits_total: number;
  lits_libres: number;
  blesses_en_route: number;
  hopitaux: Hopital[];
  evacuations: EvacuationSanitaire[];
};

export type CategorieDegat = "habitations" | "batiments_publics" | "routes_ouvrages" | "reseaux" | "agriculture" | "commerces";
export const CATEGORIES_DEGATS: CategorieDegat[] = [
  "habitations", "batiments_publics", "routes_ouvrages", "reseaux", "agriculture", "commerces",
];
export type GraviteDegat = "legers" | "moyens" | "graves" | "detruit";
export const GRAVITES_DEGATS: GraviteDegat[] = ["legers", "moyens", "graves", "detruit"];
export type Degat = {
  id: number;
  lieu: string;
  categorie: CategorieDegat;
  gravite: GraviteDegat;
  nombre: number;
  cout_estime: number | null;
  maj_le: string;
  maj_fonction: string;
};
export type TotauxDegats = {
  par_categorie: Record<string, { nombre: number; cout: number; par_gravite: Record<string, number> }>;
  nombre_total: number;
  cout_total: number;
  lignes: number;
  lignes_sans_cout: number;
};
export type RapportDegats = { id: number; reference: string; totaux: TotauxDegats; observation: string; remis_le: string; remis_fonction: string };
export type DegatsPlan = {
  plan_id: number;
  exercice: boolean;
  peut_ecrire: boolean;
  totaux: TotauxDegats;
  lignes: Degat[];
  rapports: RapportDegats[];
};
export type DegatIn = { lieu: string; categorie: CategorieDegat; gravite: GraviteDegat; nombre: number; cout_estime: number | null };

export function tonReseau(etat: EtatReseau): "success" | "warning" | "danger" {
  return etat === "normal" ? "success" : etat === "perturbe" ? "warning" : "danger";
}

/** Nombre entier saisi (vide → null) ; NaN ou négatif → undefined (refusé par l'écran avant le serveur). */
export function entier(texte: string): number | null | undefined {
  if (texte.trim() === "") return null;
  const n = Number(texte);
  return Number.isInteger(n) && n >= 0 ? n : undefined;
}
