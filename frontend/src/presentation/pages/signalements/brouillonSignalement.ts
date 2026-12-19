// Suite 10, tâche 74 (revue IHM, P1) : brouillon du signalement gardé sur le téléphone, et photo réduite avant l'envoi.
// Le brouillon ne contient que ce que le citoyen a écrit ou choisi (pas la photo) ; il reste sur l'appareil.

const CLE = "cadm-brouillon-signalement";
/** Plus grand côté d'une photo envoyée, et qualité JPEG (comme la caméra intégrée, CameraCapture). */
const COTE_MAX = 1600;
const QUALITE = 0.82;
/** En dessous, la photo part telle quelle. */
const TAILLE_SANS_REDUCTION = 600 * 1024;

export type Brouillon = Partial<Record<
  "categorie" | "description" | "commune_id" | "wilaya_id" | "adresse" | "latitude" | "longitude" | "nombre_personnes",
  string
>>;

export function lireBrouillon(): Brouillon | null {
  try {
    const brut = window.localStorage.getItem(CLE);
    if (!brut) return null;
    const lu = JSON.parse(brut) as unknown;
    if (!lu || typeof lu !== "object") return null;
    const propre: Brouillon = {};
    for (const [cle, valeur] of Object.entries(lu)) {
      if (typeof valeur === "string") propre[cle as keyof Brouillon] = valeur;
    }
    // Un brouillon vide (rien d'écrit) ne compte pas.
    return propre.categorie || propre.description?.trim() || propre.adresse?.trim() ? propre : null;
  } catch {
    return null;
  }
}

export function garderBrouillon(valeurs: Brouillon): void {
  try {
    window.localStorage.setItem(CLE, JSON.stringify(valeurs));
  } catch {
    // Stockage plein ou interdit : le formulaire marche sans brouillon.
  }
}

export function effacerBrouillon(): void {
  try {
    window.localStorage.removeItem(CLE);
  } catch {
    // Rien à faire.
  }
}

/** Photo trop lourde : redessinée au plus 1 600 px de côté, en JPEG. En cas d'échec, la photo d'origine. */
export async function reduirePhoto(file: File): Promise<File> {
  if (file.size <= TAILLE_SANS_REDUCTION || !file.type.startsWith("image/")) return file;
  try {
    const image = await createImageBitmap(file);
    const echelle = Math.min(1, COTE_MAX / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * echelle);
    canvas.height = Math.round(image.height * echelle);
    canvas.getContext("2d")?.drawImage(image, 0, 0, canvas.width, canvas.height);
    image.close();
    const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, "image/jpeg", QUALITE));
    if (!blob || blob.size >= file.size) return file;
    const nom = file.name.replace(/\.[^.]+$/, "") || "photo";
    return new File([blob], `${nom}.jpg`, { type: "image/jpeg" });
  } catch {
    return file;
  }
}
