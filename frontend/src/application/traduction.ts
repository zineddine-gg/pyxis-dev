// Traduction locale d'un texte libre (français, arabe, kabyle, anglais) : état du service, traductions gardées en mémoire
// pour la page (un même texte n'est traduit qu'une fois) et reconnaissance simple de la langue d'un texte.

import { tokenStore } from "../data/http";
import { traductionApi, type EtatTraduction, type LangueTraduction, type Traduction } from "../data/traductionApi";
import { useAsync } from "./useAsync";

export type { LangueTraduction } from "../data/traductionApi";

const INDISPONIBLE: EtatTraduction = { disponible: false, message: "", langues: [], taille_max: 4000 };

// L'état est demandé une fois pour toute la page (plusieurs textes traduisibles), et seulement avec un compte connecté.
let etat: Promise<EtatTraduction> | null = null;
export const useEtatTraduction = () =>
  useAsync(() => {
    if (!tokenStore.get()) return Promise.resolve(INDISPONIBLE);
    etat ??= traductionApi.etat().catch(() => {
      etat = null;
      return INDISPONIBLE;
    });
    return etat;
  }, []);

// Traductions déjà faites pendant cette visite (en mémoire seulement, jamais stockées sur l'appareil).
const deja = new Map<string, Promise<Traduction>>();

export function traduire(texte: string, cible: LangueTraduction, source: LangueTraduction | "auto" = "auto"): Promise<Traduction> {
  const cle = `${source}|${cible}|${texte}`;
  let promesse = deja.get(cle);
  if (!promesse) {
    promesse = traductionApi.traduire(texte, cible, source).catch((err: unknown) => {
      deja.delete(cle);
      throw err;
    });
    deja.set(cle, promesse);
    if (deja.size > 200) deja.delete(deja.keys().next().value as string);
  }
  return promesse;
}

const ARABE = /[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]/g;
// Avec ε et γ grecs, souvent tapés à la place de ɛ et ɣ.
const LETTRES_KABYLES = /[ɛɣḍṭẓṛṣḥčǧţƐƔḌṬẒṚṢḤČǦŢεγΕΓ]/;
const MOTS_KABYLES = new Set([
  "ad", "ur", "deg", "seg", "akken", "acu", "amek", "anida", "maca", "ihi", "yella", "tella", "llan", "azul",
  "tanemmirt", "ttxil", "tura", "assa", "azekka", "aman", "axxam", "tamurt", "taddart", "tamdint", "times", "imdanen",
]);

const MOTS_ANGLAIS = new Set([
  "the", "and", "is", "are", "was", "were", "of", "to", "in", "with", "for", "from", "at", "by", "this", "that",
  "there", "we", "they", "have", "has", "had", "not", "near", "please", "help", "people", "injured", "fire",
  "flood", "house", "houses", "road", "water", "village", "need", "our", "my", "it", "be", "been", "will", "can",
]);
const MOTS_FRANCAIS = new Set([
  "le", "la", "les", "de", "des", "du", "et", "est", "sont", "un", "une", "dans", "sur", "avec", "pour", "pas",
  "nous", "vous", "il", "elle", "ils", "au", "aux", "ce", "cette", "qui", "que", "feu", "maison", "maisons",
  "près", "route", "eau", "blessés", "secours", "par", "en", "ne", "se", "son", "sa", "ses",
]);

/** Langue probable d'un texte (même règle simple que le serveur) : écriture arabe, lettres ou mots kabyles, mots
 * anglais plus nombreux que les français, sinon français. */
export function langueProbable(texte: string): LangueTraduction {
  const arabe = (texte.match(ARABE) ?? []).length;
  const lettres = (texte.match(/\p{L}/gu) ?? []).length;
  if (arabe && arabe >= lettres - arabe) return "ar";
  if (LETTRES_KABYLES.test(texte)) return "kab";
  const mots = (texte.toLowerCase().match(/\p{L}+/gu) ?? []);
  const kabyles = mots.filter((m) => MOTS_KABYLES.has(m)).length;
  if (kabyles >= 2 || (kabyles === 1 && mots.length <= 4)) return "kab";
  const anglais = mots.filter((m) => MOTS_ANGLAIS.has(m)).length;
  return anglais > mots.filter((m) => MOTS_FRANCAIS.has(m)).length ? "en" : "fr";
}
