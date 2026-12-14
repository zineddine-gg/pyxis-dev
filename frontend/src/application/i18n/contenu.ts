import { COM_MENU_AR } from "./commission";
import { CONTENT_AR } from "./content";
import { DES_MENU_AR } from "./designations";
import { ECH_MENU_AR } from "./echanges";
import type { Lang } from "./index";
import { PSUP_MENU_AR } from "./pointsSuperieurs";
import { MENU_AR } from "./sprint3";
import { S2_MENU_AR } from "./suite2Menu";
import { SUIVI_MENU_AR } from "./suivi";

/** Traduit un contenu venu des données (noms de territoires, menus) ; en français, le texte reste tel quel.
 * Sert au fournisseur de langue et aux documents toujours en arabe (plan ORSEC). */
export function traduireContenu(lang: Lang, text: string): string {
  if (lang !== "ar") return text;
  return (
    CONTENT_AR[text] ?? MENU_AR[text] ?? ECH_MENU_AR[text] ?? DES_MENU_AR[text] ?? COM_MENU_AR[text] ??
    SUIVI_MENU_AR[text] ?? PSUP_MENU_AR[text] ?? S2_MENU_AR[text] ?? text
  );
}
