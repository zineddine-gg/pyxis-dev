// L2 (11/12) : représentant du wali ou du président de l'APC pour la conduite de la crise (décret 19-59, art. 29 et
// 36 : le PCF est dirigé par l'autorité « ou son représentant »). Délégation datée (30 jours au plus), motif prédéfini,
// une seule à la fois par territoire, révocable : choix de l'application. Le serveur contrôle tout.

export const MOTIFS_DELEGATION = ["absence", "deplacement", "empechement", "autre"] as const;
export type MotifDelegation = (typeof MOTIFS_DELEGATION)[number];

/** Durée maximale d'une délégation (jours) ; au-delà, l'autorité en crée une nouvelle. */
export const DUREE_MAX_JOURS = 30;
export const PRECISION_DELEGATION_MAX = 300;
export const PRECISION_AUTRE_MIN = 5;

export type EtatDelegation = "a_venir" | "en_cours" | "expiree" | "revoquee";

export type DelegationAutorite = {
  id: number;
  territoire_id: number;
  territoire_nom: string;
  territoire_niveau: "commune" | "wilaya" | "national";
  autorite_id: number;
  autorite_nom: string;
  /** Rôle de l'autorité représentée : le représentant ouvre ses écrans de crise. */
  role_autorite: "president_apc" | "wali";
  delegue_id: number;
  delegue_nom: string;
  delegue_role_libelle: string;
  debut: string;
  fin: string;
  motif: MotifDelegation;
  motif_libelle: string;
  precision: string;
  cree_le: string;
  revoquee_le: string | null;
  revoquee_par: string | null;
  etat: EtatDelegation;
};

/** Compte du territoire que l'autorité peut désigner (liste du serveur, jamais de saisie libre d'un nom). */
export type CompteDelegable = {
  id: number;
  nom_complet: string;
  role_code: string;
  role_libelle: string;
  module_numero: number | null;
};

export type DelegationInput = {
  delegue_id: number;
  /** Absent : tout de suite. */
  debut?: string;
  fin: string;
  motif: MotifDelegation;
  precision: string;
};

/** Valeur d'un champ <input type="datetime-local"> (heure locale, à la minute). */
export function versChampDate(date: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}T${p(date.getHours())}:${p(date.getMinutes())}`;
}

/** Erreur de saisie (clé i18n) ou null ; le serveur refait tous les contrôles. */
export function erreurDelegation(
  v: { delegue_id: number | null; debut: string; fin: string; motif: MotifDelegation | ""; precision: string },
  maintenant: Date = new Date(),
): string | null {
  if (!v.delegue_id) return "del.err.delegue";
  if (!v.motif) return "del.err.motif";
  const texte = v.precision.trim();
  if (texte.length > PRECISION_DELEGATION_MAX) return "del.err.precisionLongue";
  if (v.motif === "autre" && texte.length < PRECISION_AUTRE_MIN) return "del.err.precision";
  const debut = v.debut ? new Date(v.debut) : maintenant;
  const fin = new Date(v.fin);
  if (Number.isNaN(fin.getTime()) || Number.isNaN(debut.getTime())) return "del.err.dates";
  if (debut.getTime() < maintenant.getTime() - 5 * 60_000) return "del.err.passe";
  if (fin.getTime() <= Math.max(debut.getTime(), maintenant.getTime())) return "del.err.ordre";
  if (fin.getTime() - Math.max(debut.getTime(), maintenant.getTime()) > DUREE_MAX_JOURS * 86_400_000) return "del.err.duree";
  return null;
}

/** Le wali ou le président de l'APC : peut-il désigner un représentant ? (le serveur vérifie tout) */
export function designeUnRepresentant(user: { role_code: string } | null | undefined): boolean {
  return !!user && ["president_apc", "wali"].includes(user.role_code);
}

/** La délégation donne-t-elle encore des droits ? (en cours et pas encore finie à l'heure du navigateur) */
export function delegationValide(d: DelegationAutorite | null | undefined, maintenant: number = Date.now()): d is DelegationAutorite {
  return !!d && d.etat === "en_cours" && new Date(d.fin).getTime() > maintenant;
}
