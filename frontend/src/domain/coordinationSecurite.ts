// Coordination de l'intervention (OC-12 C5, D31, élargie le 05/12) : la Protection civile et TOUS les modules engagés
// sur une alerte confirmée (modules alertés de la case « Intervention » du type, module 2 associé, modules en renfort,
// modules qui ont une intervention). Miroir de backend/app/modules/coordination_securite/router.py. Les PCO des modules
// engagés s'écrivent (`peut_ecrire`) ; seule la Protection civile pose le périmètre (`peut_definir_perimetre`) ; les
// PCF et l'autorité lisent les situations qu'on leur montre déjà.

/** Mêmes bornes que le serveur (models.py et router.py). */
export const TEXTE_MAX = 1000;
export const CONSIGNE_MAX = 300;
export const RAYON_MIN = 50;
export const RAYON_MAX = 10_000;

/** Rayons proposés d'un clic (comme le périmètre des renforts, OC-11) ; une autre valeur reste possible. */
export const RAYONS = [100, 200, 500, 1000, 2000, 5000];

/** secours : PCO de la Protection civile ; securite : PCO du module 2 ; module : PCO d'un autre module engagé. */
export type RoleCoordination = "secours" | "securite" | "module" | "lecture";

/** Types de message, choisis dans une liste (mêmes codes que `CATEGORIES` côté serveur, models.py). */
export const CATEGORIES = [
  "information",
  "perimetre",
  "fermeture_route",
  "evacuation_secteur",
  "point_regroupement",
  "acces_secours",
  "besoin_appui",
  "point_terrain",
  "mission_terminee",
] as const;
export type CategorieMessage = (typeof CATEGORIES)[number];

/** Nombre de phrases toutes prêtes proposées par type (libellés `cs.tpl.<type>.<n>` dans l'i18n). */
export const MODELES_PAR_CATEGORIE: Record<CategorieMessage, number> = {
  information: 2,
  perimetre: 3,
  fermeture_route: 3,
  evacuation_secteur: 3,
  point_regroupement: 2,
  acces_secours: 2,
  besoin_appui: 3,
  point_terrain: 3,
  mission_terminee: 2,
};

/** Consignes toutes prêtes du périmètre (libellés `cs.consigne.<n>`). */
export const CONSIGNES_PERIMETRE = 5;

/** Pourquoi un module est engagé (calculé par le serveur). */
export type MotifEngagement = "secours" | "renfort" | "type" | "securite" | "intervention";

export type PersonneRef = { id: number; nom_complet: string };

export type ModuleRef = { id: number; numero: number; nom: string };

export type AlerteRef = {
  id: number;
  reference: string;
  commune_id: number | null;
  commune: string;
  type_code: string | null;
  type_libelle: string | null;
  gravite: number | null;
  statut: string;
  latitude: number | null;
  longitude: number | null;
  decide_le: string | null;
  /** Lot 1 : alerte d'exercice et son exercice du programme. */
  exercice?: boolean;
  exercice_id?: number | null;
};

export type Perimetre = {
  lat: number;
  lng: number;
  rayon_m: number;
  consigne: string | null;
  maj_le: string | null;
  maj_par: PersonneRef | null;
};

export type MessageSecurite = {
  id: number;
  cote: "secours" | "securite" | "module";
  cote_libelle: string;
  /** Module auteur (numéro seul pour un message d'avant l'élargissement). */
  module_numero: number | null;
  module: ModuleRef | null;
  auteur: PersonneRef;
  categorie: string;
  categorie_libelle: string;
  /** Numéros des modules visés ; vide : tous les modules engagés. */
  destinataires: number[];
  texte: string;
  cree_le: string;
};

export type ModuleEngage = { module: ModuleRef; motif: string; pco: PersonneRef[] };

export type InterventionResume = {
  id: number;
  reference: string;
  module_id: number;
  module_numero: number;
  module_nom: string;
  responsable: string;
  etat: string;
};

export type CoordinationResume = {
  signalement: AlerteRef;
  module_securite: ModuleRef | null;
  associe_le: string | null;
  mon_role: RoleCoordination;
  mon_module: ModuleRef | null;
  peut_ecrire: boolean;
  peut_definir_perimetre: boolean;
  perimetre: Perimetre | null;
  messages: number;
  dernier_message_le: string | null;
  modules_engages_nb: number;
};

export type Coordination = CoordinationResume & {
  modules_engages: ModuleEngage[];
  pco_secours: PersonneRef[];
  pco_securite: PersonneRef[];
  interventions: InterventionResume[];
  fil: MessageSecurite[];
};

export type PerimetreIn = { rayon_m: number; lat?: number; lng?: number; consigne?: string | null };

/** Message : texte (dicté ou choisi), type pris dans la liste, modules visés (absent : tous les modules engagés). */
export type MessageIn = { texte: string; categorie: CategorieMessage; destinataires?: number[] };

/** Alerte encore active (le serveur n'autorise l'écriture que sur celles-ci). */
export const STATUTS_ACTIFS = ["confirme", "en_intervention", "hors_controle"];

/** Rayon saisi : entier de RAYON_MIN à RAYON_MAX mètres. */
export function rayonValide(texte: string): boolean {
  if (!/^\d+$/.test(texte.trim())) return false;
  const n = Number(texte);
  return n >= RAYON_MIN && n <= RAYON_MAX;
}

/** Type connu de la liste (un message ancien ou inconnu se montre comme « information »). */
export function categorieConnue(code: string): CategorieMessage {
  return (CATEGORIES as readonly string[]).includes(code) ? (code as CategorieMessage) : "information";
}

/** Modules que l'auteur peut viser : les modules engagés, sauf le sien. */
export function modulesVisables(c: Coordination): ModuleRef[] {
  return c.modules_engages.map((m) => m.module).filter((m) => m.numero !== c.mon_module?.numero);
}
