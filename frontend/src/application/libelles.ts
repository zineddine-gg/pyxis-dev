// Suite 5 : noms envoyés en français par le serveur, affichés dans la langue de l'écran.

import type { Lang } from "./i18n";

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

/** Traduction d'une clé, ou `defaut` si la clé n'existe pas. */
export function ouDefaut(t: Traduire, cle: string, defaut: string, vars?: Record<string, string | number>): string {
  const texte = t(cle, vars);
  return texte === cle ? defaut : texte;
}

/** Nom d'un type de catastrophe : libellé du serveur en français ; nom arabe d'après le code en arabe. */
export function nomType(t: Traduire, lang: Lang, code: string | null | undefined, libelle: string | null | undefined): string {
  if (lang !== "ar" || !code) return libelle ?? "";
  return ouDefaut(t, `zr.type.${code}`, libelle ?? "");
}

/** Consignes d'un type de catastrophe dans la langue de l'écran (français si aucune version arabe n'est connue). */
export function consignesDe(lang: Lang, c: { consignes: string | null; consignes_ar?: string | null }): string {
  return (lang === "ar" && c.consignes_ar) || c.consignes || "";
}

/** Libellé d'un plan (« Plan communal — El Kseur ») : celui du serveur en français, recomposé en arabe. Le nom du
 *  territoire reste celui du référentiel (aucun nom arabe n'y est saisi). */
export function libellePlan(
  t: Traduire,
  lang: Lang,
  plan: { libelle: string; niveau: string; territoire: { nom: string } },
): string {
  if (lang !== "ar") return plan.libelle;
  return t("dom.plan", { niveau: ouDefaut(t, `dom.niveau.${plan.niveau}`, plan.niveau), territoire: plan.territoire.nom });
}
