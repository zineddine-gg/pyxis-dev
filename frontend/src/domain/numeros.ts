// Numéros des comptes créés sans rôle (sprint 6, D9) : même contrôle que le serveur
// (backend/app/modules/auth/numeros.py), pour prévenir l'administrateur avant l'envoi. Le serveur vérifie de toute façon.
// - responsable (futur directeur ou suppléant) : un fixe et deux mobiles ; agent : deux mobiles, pas de fixe ;
// - fixe : 9 chiffres commençant par l'indicatif de la wilaya (034 pour Béjaïa, réglage du serveur) ;
// - mobile : 10 chiffres commençant par 05, 06 ou 07 ; les deux mobiles sont différents ;
// - espaces, points et tirets acceptés entre les chiffres ; le numéro est envoyé en chiffres seuls.

import type { ProfilCompte } from "./auth";

export const PROFILS_COMPTE: ProfilCompte[] = ["responsable", "agent"];
export const LONGUEUR_FIXE = 9;
export const LONGUEUR_MOBILE = 10;
export const PREFIXES_MOBILE = ["05", "06", "07"];
/** Si le serveur ne donne pas sa liste (ancienne version) : l'indicatif de Béjaïa. */
export const INDICATIFS_FIXE_DEFAUT = ["034"];

/** Erreur à traduire : clé du fichier i18n de l'administration et valeurs du message. */
export type ErreurNumero = { cle: string; vars?: Record<string, string | number> };
export type NumerosVerifies = { profil: ProfilCompte; telephone_fixe: string | null; telephone: string; telephone2: string };
/** Nom du champ dans les messages : la clé i18n « admin.sansRole.fixe », « admin.sansRole.mobile1 »… */
export type ChampNumero = "fixe" | "mobile1" | "mobile2";

const PERMIS = /^[0-9 .-]+$/;

class Refus extends Error {
  readonly erreur: ErreurNumero;

  constructor(erreur: ErreurNumero) {
    super(erreur.cle);
    this.erreur = erreur;
  }
}

/** Chiffres seuls, ou null pour un champ vide ; refuse tout autre caractère que les séparateurs permis. */
function chiffres(valeur: string | null | undefined, champ: ChampNumero): string | null {
  const texte = (valeur ?? "").trim();
  if (!texte) return null;
  if (!PERMIS.test(texte)) throw new Refus({ cle: "admin.sansRole.err.caracteres", vars: { champ, valeur: texte } });
  return texte.replace(/[ .-]/g, "");
}

function fixe(valeur: string | null | undefined, indicatifs: string[]): string | null {
  const n = chiffres(valeur, "fixe");
  if (n === null) return null;
  const texte = (valeur ?? "").trim();
  if (n.length !== LONGUEUR_FIXE)
    throw new Refus({ cle: "admin.sansRole.err.longueurFixe", vars: { valeur: texte, n: n.length, attendu: LONGUEUR_FIXE } });
  if (!indicatifs.some((i) => n.startsWith(i)))
    throw new Refus({ cle: "admin.sansRole.err.indicatif", vars: { valeur: texte, liste: indicatifs.join(" / ") } });
  return n;
}

function mobile(valeur: string | null | undefined, champ: ChampNumero): string {
  const n = chiffres(valeur, champ);
  if (n === null) throw new Refus({ cle: "admin.sansRole.err.mobileManquant", vars: { champ } });
  const texte = (valeur ?? "").trim();
  if (n.length !== LONGUEUR_MOBILE)
    throw new Refus({ cle: "admin.sansRole.err.longueurMobile", vars: { champ, valeur: texte, n: n.length, attendu: LONGUEUR_MOBILE } });
  if (!PREFIXES_MOBILE.some((p) => n.startsWith(p)))
    throw new Refus({ cle: "admin.sansRole.err.prefixeMobile", vars: { champ, valeur: texte } });
  return n;
}

/** Contrôle le profil et les numéros d'un compte sans rôle ; renvoie les numéros en chiffres seuls, ou la première
 *  erreur (même ordre que le serveur : profil, fixe, mobile 1, mobile 2, mobiles identiques). */
export function verifierNumeros(
  profil: string,
  valeurs: { fixe: string; mobile1: string; mobile2: string },
  indicatifs: string[] = INDICATIFS_FIXE_DEFAUT,
): { numeros: NumerosVerifies } | { erreur: ErreurNumero } {
  try {
    if (!PROFILS_COMPTE.includes(profil as ProfilCompte)) throw new Refus({ cle: "admin.sansRole.err.profil" });
    const p = profil as ProfilCompte;
    if (p === "agent" && chiffres(valeurs.fixe, "fixe") !== null) throw new Refus({ cle: "admin.sansRole.err.fixeAgent" });
    const f = fixe(valeurs.fixe, indicatifs.length ? indicatifs : INDICATIFS_FIXE_DEFAUT);
    if (p === "responsable" && f === null) throw new Refus({ cle: "admin.sansRole.err.fixeManquant" });
    const m1 = mobile(valeurs.mobile1, "mobile1");
    const m2 = mobile(valeurs.mobile2, "mobile2");
    if (m1 === m2) throw new Refus({ cle: "admin.sansRole.err.mobilesIdentiques" });
    return { numeros: { profil: p, telephone_fixe: f, telephone: m1, telephone2: m2 } };
  } catch (err) {
    if (err instanceof Refus) return { erreur: err.erreur };
    throw err;
  }
}

/** Affichage lisible : « 034 12 34 56 », « 0770 12 34 56 » (le numéro reste enregistré en chiffres seuls). */
export function formatNumero(numero: string | null | undefined): string {
  const n = (numero ?? "").replace(/\D/g, "");
  if (n.length === LONGUEUR_FIXE) return `${n.slice(0, 3)} ${n.slice(3, 5)} ${n.slice(5, 7)} ${n.slice(7)}`;
  if (n.length === LONGUEUR_MOBILE) return `${n.slice(0, 4)} ${n.slice(4, 6)} ${n.slice(6, 8)} ${n.slice(8)}`;
  return numero ?? "";
}
