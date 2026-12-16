// Suite 7, tâche 51 : cachet et signature scannés de l'autorité (P/APC, wali, représentant désigné), copiés et figés
// sur le plan ORSEC au moment de l'approbation et du visa. Le serveur contrôle les droits, le format, la taille et
// ré-encode l'image ; l'écran ne fait que proposer et afficher.

export const SORTES_IMAGE = ["cachet", "signature"] as const;
export type SorteImage = (typeof SORTES_IMAGE)[number];

export type ActeCachet = "approbation" | "visa";

/** Formats acceptés (le serveur vérifie aussi le contenu du fichier) et taille maximale (choix de l'application). */
export const TYPES_IMAGE_ACCEPTES = ["image/png", "image/jpeg"] as const;
export const TAILLE_MAX_KO = 1024;

export type MesImages = {
  /** « autorite » (P/APC, wali), « representant » (délégation en cours), null : pas de dépôt possible. */
  qualite: "autorite" | "representant" | null;
  cachet: string | null;
  signature: string | null;
};

/** Copie figée au moment de l'acte (fiche 10 du plan). */
export type CachetActe = {
  acte: ActeCachet;
  nom: string;
  role_code: string;
  territoire: string;
  le: string;
  cachet: boolean;
  signature: boolean;
};

/** Contrôle avant l'envoi (le serveur refait tout) : PNG ou JPEG, 1 Mo au plus. Renvoie une clé de message ou null. */
export function erreurFichierImage(fichier: { type: string; size: number }): "s7.cs.format" | "s7.cs.lourd" | null {
  if (!(TYPES_IMAGE_ACCEPTES as readonly string[]).includes(fichier.type)) return "s7.cs.format";
  if (fichier.size > TAILLE_MAX_KO * 1024) return "s7.cs.lourd";
  return null;
}

/** Qualité de l'auteur de l'acte, en arabe (document du plan toujours en arabe). */
export function qualiteAr(roleCode: string): string {
  if (roleCode === "wali") return "الوالي";
  if (roleCode === "president_apc") return "رئيس المجلس الشعبي البلدي";
  return "ممثل السلطة";
}
