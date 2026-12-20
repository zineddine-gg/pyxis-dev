// Suite 12, tâche 91 : installer CADM sur le téléphone (PWA, « Ajouter à l'écran d'accueil »).
// - Android (Chrome, Edge, Samsung Internet) : le navigateur envoie « beforeinstallprompt » quand l'application est
//   installable ; on le garde pour le bouton « Installer l'appli ». L'événement peut arriver avant l'écran React :
//   ce fichier est importé tout au début de main.tsx.
// - iPhone et iPad (Safari) : pas d'événement ; on explique « Partager » puis « Sur l'écran d'accueil ».
// - Rien n'est proposé si l'application est déjà installée (ouverte en plein écran) ou hors HTTPS (installation
//   impossible : règle des navigateurs, sauf localhost).

export type ModeInstallation = "android" | "iphone" | null;

interface EvenementInstallation extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

/** Bandeau fermé par l'utilisateur : réglage gardé dans ce navigateur (décrit sur la page « Cookies »). */
export const CLE_BANDEAU_FERME = "cadm-installer-masque";

let evenement: EvenementInstallation | null = null;
let installee = false;
const abonnes = new Set<() => void>();
const prevenir = () => abonnes.forEach((f) => f());

if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault(); // pas la petite barre du navigateur : notre bandeau, traduit, à la place
    evenement = e as EvenementInstallation;
    prevenir();
  });
  window.addEventListener("appinstalled", () => {
    installee = true;
    evenement = null;
    prevenir();
  });
}

export function abonner(f: () => void): () => void {
  abonnes.add(f);
  return () => {
    abonnes.delete(f);
  };
}

/** Ouverte depuis l'icône de l'écran d'accueil (plein écran) : déjà installée. */
export function estInstallee(): boolean {
  if (installee) return true;
  const ios = (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return ios || window.matchMedia?.("(display-mode: standalone)").matches === true;
}

function estAppareilApple(): boolean {
  const ua = navigator.userAgent;
  // iPad récents : se présentent comme un Mac, mais avec un écran tactile.
  return /iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1);
}

export function modeInstallation(): ModeInstallation {
  if (!window.isSecureContext || estInstallee()) return null;
  if (evenement) return "android";
  if (estAppareilApple()) return "iphone";
  return null;
}

/** Ouvre la fenêtre d'installation du navigateur (Android). Vrai si l'utilisateur a accepté. */
export async function installer(): Promise<boolean> {
  const e = evenement;
  if (!e) return false;
  evenement = null; // l'événement ne sert qu'une fois
  await e.prompt();
  const { outcome } = await e.userChoice;
  prevenir();
  return outcome === "accepted";
}

export function bandeauFerme(): boolean {
  try {
    return localStorage.getItem(CLE_BANDEAU_FERME) === "1";
  } catch {
    return false;
  }
}

export function fermerBandeau(): void {
  try {
    localStorage.setItem(CLE_BANDEAU_FERME, "1");
  } catch {
    /* stockage refusé (navigation privée) : le bandeau reviendra à la prochaine visite */
  }
  prevenir();
}
