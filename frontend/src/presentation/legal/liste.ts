// Tâche 61 : les quatre pages légales, dans l'ordre des liens en bas de chaque écran.
import { CONDITIONS_PATH, CONFIDENTIALITE_PATH, COOKIES_PATH, MENTIONS_LEGALES_PATH } from "../../config";

export const PAGES_LEGALES = [
  { to: MENTIONS_LEGALES_PATH, label: "leg.lien.mentions" },
  { to: CONFIDENTIALITE_PATH, label: "leg.lien.confidentialite" },
  { to: CONDITIONS_PATH, label: "leg.lien.conditions" },
  { to: COOKIES_PATH, label: "leg.lien.cookies" },
] as const;
