// Libellés de l'OC-10 dans la langue de l'écran : semestre (« ORSEC S1 2027 », « ORSEC س1 2027 »), lieu de l'unité,
// rôle de l'époque d'une désignation, couleur de son état.

import type { I18nContextValue } from "../../application/i18n";
import type { Designation, EtatDesignation, Periode } from "../../domain/designations";
import type { Tone } from "./ui";

type Traduire = Pick<I18nContextValue, "t" | "tc" | "lang">;

export const ETAT_DESIGNATION_TONE: Record<EtatDesignation, Tone> = {
  prevue: "info",
  en_vigueur: "success",
  reconduite: "warning",
  terminee: "neutral",
  retiree: "neutral",
};

/** « ORSEC S1 2027 » ; en arabe « ORSEC س1 2027 ». */
export function libellePeriode({ t }: Pick<Traduire, "t">, p: Pick<Periode, "semestre" | "annee"> | null | undefined): string {
  return p ? t("cycle.libelle", { s: p.semestre, annee: p.annee }) : "";
}

/** « S1 2027 » ; en arabe « س1 2027 ». */
export function courtPeriode({ t }: Pick<Traduire, "t">, p: Pick<Periode, "semestre" | "annee"> | null | undefined): string {
  return p ? t("cycle.court", { s: p.semestre, annee: p.annee }) : "";
}

/** Lieu de l'unité : « Amizour », « wilaya de Béjaïa » (traduit). */
export function lieuUnite({ t, tc }: Traduire, nom: string, niveau: "commune" | "wilaya"): string {
  return niveau === "wilaya" ? t("des.lieu.wilaya", { nom: tc(nom) }) : tc(nom);
}

/** Rôle de l'époque : le libellé recopié par le serveur (français), recomposé dans la langue de l'écran. */
export function libelleDesignation(i18n: Traduire, d: Designation): string {
  if (i18n.lang === "fr") return d.libelle;
  const lieu = lieuUnite(i18n, d.territoire_nom, d.territoire_niveau);
  if (d.role_code === "directeur_module") {
    const titre = d.libelle.split(" — PCF")[0];
    return i18n.t("s3.pcf.line", { titre: i18n.tc(titre), n: d.module_numero });
  }
  return i18n.t(d.role_code === "responsable_module" ? "des.lib.suppleant" : "des.lib.agent", { n: d.module_numero, lieu });
}
