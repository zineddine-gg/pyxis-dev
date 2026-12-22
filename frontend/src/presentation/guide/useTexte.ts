// Texte du guide dans la langue choisie.
import { useI18n } from "../../application/i18n";
import type { Texte } from "./guideContenu";

export function useTexte() {
  const { lang } = useI18n();
  return (t: Texte) => (lang === "ar" ? t.ar : t.fr);
}
