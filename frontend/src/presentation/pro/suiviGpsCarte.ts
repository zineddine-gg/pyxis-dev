// Suite, tâche 13 : couleurs par module, libellés et points du suivi en direct (carte du plan).

import { minutesDepuis, type PositionVisible } from "../../domain/suiviGps";
import type { MapPoint } from "./ui";

export type Traduire = (key: string, params?: Record<string, string | number>) => string;

/** Une couleur par module (1 à 13), la même sur toutes les cartes du suivi. */
export const COULEURS_MODULES: Record<number, string> = {
  1: "#dc2626",
  2: "#1d4ed8",
  3: "#4d7c0f",
  4: "#0e7490",
  5: "#a16207",
  6: "#7c3aed",
  7: "#db2777",
  8: "#0f766e",
  9: "#ea580c",
  10: "#475569",
  11: "#65a30d",
  12: "#0284c7",
  13: "#9333ea",
};
export const COULEUR_SANS_MODULE = "#64748b";

export const couleurModule = (numero: number | null) =>
  (numero !== null && COULEURS_MODULES[numero]) || COULEUR_SANS_MODULE;

/** « il y a 4 min » (ou « à l'instant »). */
export function ilYa(iso: string, maintenant: number, t: Traduire): string {
  const minutes = minutesDepuis(iso, maintenant);
  if (minutes < 1) return t("gps.ilya.instant");
  if (minutes < 60) return t("gps.ilya.min", { n: minutes });
  return t("gps.ilya.h", { h: Math.floor(minutes / 60), m: minutes % 60 });
}

export function pointsSuivi(positions: PositionVisible[], maintenant: number, t: Traduire, tc: (s: string) => string): MapPoint[] {
  return positions.map((p) => ({
    id: `suivi-${p.compte_id}`,
    pos: [p.latitude, p.longitude],
    color: couleurModule(p.module_numero),
    // Plus gros pour le PCF et le PCO, plus petit pour un agent ; position ancienne (plus de 10 min) plus petite.
    size: (p.fonction === "agent" ? 6 : 9) - (minutesDepuis(p.releve_le, maintenant) > 10 ? 2 : 0),
    label: `${p.moi ? t("gps.moi") : p.nom} · ${t(`gps.f.${p.fonction}`)}${p.module_numero ? ` M${p.module_numero}` : ""}`,
    sub: [
      ilYa(p.releve_le, maintenant, t),
      p.source === "gps" ? t("gps.source.gps", { m: p.precision_m ?? "?" }) : t("gps.source.carte"),
      p.module_nom ? tc(p.module_nom) : null,
    ]
      .filter(Boolean)
      .join(" · "),
  }));
}

/** Légende : les modules présents sur la carte, dans l'ordre. */
export function legendeModules(positions: PositionVisible[], t: Traduire, tc: (s: string) => string) {
  const vus = new Map<number | null, string | null>();
  for (const p of positions) if (!vus.has(p.module_numero)) vus.set(p.module_numero, p.module_nom);
  return [...vus.entries()]
    .sort(([a], [b]) => (a ?? 99) - (b ?? 99))
    .map(([numero, nom]) => ({
      color: couleurModule(numero),
      label: numero ? t("gps.legend.module", { n: numero, nom: nom ? tc(nom) : "" }) : t("gps.legend.sans"),
    }));
}
