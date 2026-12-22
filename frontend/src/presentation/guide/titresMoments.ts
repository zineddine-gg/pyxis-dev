// EQ02-484 : titres des quatre moments d'une fiche du guide.
import type { Texte } from "./guideContenu";
import type { MomentGuide } from "./modules/typesModule";

export const TITRES_MOMENTS: Record<MomentGuide, Texte> = {
  avant: { fr: "Avant la crise", ar: "قبل الأزمة" },
  alerte: { fr: "Une alerte arrive", ar: "عند وصول إنذار" },
  plan: { fr: "Pendant le plan ORSEC", ar: "أثناء مخطط ORSEC" },
  apres: { fr: "Après", ar: "بعد ذلك" },
};
