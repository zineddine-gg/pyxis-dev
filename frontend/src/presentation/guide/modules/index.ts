// EQ02-484 : les 13 modules du guide. Chaque fiche est chargée à la demande (le guide reste léger).
import { MODULES_ORSEC_AR } from "../../../application/i18n/modulesOrsec";
import type { Texte } from "../guideContenu";
import type { ModuleGuide } from "./typesModule";

/** Noms officiels, dans l'ordre des numéros (référentiel de l'application). */
export const NOMS_MODULES: { numero: number; nom: Texte }[] = Object.entries(MODULES_ORSEC_AR).map(([fr, ar], i) => ({
  numero: i + 1,
  nom: { fr, ar },
}));

const FICHES: Record<number, () => Promise<ModuleGuide>> = {
  1: () => import("./m01").then((m) => m.MODULE_1),
  2: () => import("./m02").then((m) => m.MODULE_2),
  3: () => import("./m03").then((m) => m.MODULE_3),
  4: () => import("./m04").then((m) => m.MODULE_4),
  5: () => import("./m05").then((m) => m.MODULE_5),
  6: () => import("./m06").then((m) => m.MODULE_6),
  7: () => import("./m07").then((m) => m.MODULE_7),
  8: () => import("./m08").then((m) => m.MODULE_8),
  9: () => import("./m09").then((m) => m.MODULE_9),
  10: () => import("./m10").then((m) => m.MODULE_10),
  11: () => import("./m11").then((m) => m.MODULE_11),
  12: () => import("./m12").then((m) => m.MODULE_12),
  13: () => import("./m13").then((m) => m.MODULE_13),
};

export const chargerModule = (numero: number): Promise<ModuleGuide> => FICHES[numero]();
