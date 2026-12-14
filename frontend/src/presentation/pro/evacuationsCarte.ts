// Évacuations sur les cartes et dans les listes (OC-12 C2, D28) : tons et couleurs de chaque état, libellé de la zone
// (jamais de texte libre), couches d'une liste d'évacuations pour ProMap.

import type { EtatEvacuation, Evacuation } from "../../domain/evacuation";
import { type MapPoint, type MapZone, type Tone } from "./ui";
import { MAP_COLORS } from "../couleurs";

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

export const TONE_EVACUATION: Record<EtatEvacuation, Tone> = {
  proposee: "warning",
  decidee: "danger",
  refusee: "neutral",
  levee: "success",
  retiree: "neutral",
};
export const COULEUR_EVACUATION: Record<EtatEvacuation, string> = {
  proposee: MAP_COLORS.warning,
  decidee: MAP_COLORS.danger,
  refusee: MAP_COLORS.neutral,
  levee: MAP_COLORS.success,
  retiree: MAP_COLORS.neutral,
};

export const zoomPour = (m: number) => Math.max(10, Math.min(16, Math.round(16 - Math.log2(m / 150))));

/** « Zone « Berchiche » » ou « Cercle de 500 m » : jamais de texte libre. */
export function zoneTexte(t: Traduire, e: Pick<Evacuation, "zone_id" | "zone_libelle" | "rayon_m">): string {
  return e.zone_libelle ? t("ev.zone.ref", { z: e.zone_libelle }) : t("ev.zone.circle", { r: e.rayon_m ?? 0 });
}

/** Couches d'une liste d'évacuations : cercle (zone tracée), sinon point au centre de la commune. */
export function couchesEvacuations(
  evacuations: Evacuation[],
  t: Traduire,
  onOpen?: (id: number) => void,
): { zones: MapZone[]; points: MapPoint[] } {
  const zones: MapZone[] = [];
  const points: MapPoint[] = [];
  for (const e of evacuations) {
    const label = zoneTexte(t, e);
    const sub = `${t(`ev.etat.${e.etat}`)} · ${t(`ev.motif.${e.motif_code}`)} · ${e.territoire.nom}`;
    const onClick = onOpen ? () => onOpen(e.id) : undefined;
    if (e.latitude !== null && e.longitude !== null && e.rayon_m) {
      zones.push({ id: `ev-${e.id}`, pos: [e.latitude, e.longitude], radius: e.rayon_m, color: COULEUR_EVACUATION[e.etat], label, sub, solid: e.etat === "decidee", onClick });
    } else if (e.territoire_latitude !== null && e.territoire_longitude !== null) {
      points.push({ id: `ev-${e.id}`, pos: [e.territoire_latitude, e.territoire_longitude], color: COULEUR_EVACUATION[e.etat], label, sub, size: 10, onClick });
    }
  }
  return { zones, points };
}

