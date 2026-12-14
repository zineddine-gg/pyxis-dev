// Zones interdites sur les cartes de l'espace professionnel (OC-12 C4, D30) : cercles violets (ou points au centre des
// communes d'une zone sans tracé), avec leur entrée de légende. Données de la route publique : toutes les cartes les
// montrent, quel que soit le rôle.

import { lieuxDe, type ZoneInterditePublique } from "../../domain/interdiction";
import { type MapPoint, type MapZone } from "./ui";
import { MAP_COLORS } from "../couleurs";

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

/** `cliquable` : les zones dont la page s'ouvre pour ce compte (par défaut toutes) ; les autres n'ont que leur
 *  infobulle. */
export function couchesInterdites(
  zones: ZoneInterditePublique[],
  t: Traduire,
  onClick?: (z: ZoneInterditePublique) => void,
  cliquable: (z: ZoneInterditePublique) => boolean = () => true,
): { zones: MapZone[]; points: MapPoint[] } {
  const cercles: MapZone[] = [];
  const points: MapPoint[] = [];
  for (const z of zones) {
    const sub = [t("zi.legend"), z.motif_code ? t(`zs.motif.${z.motif_code}`) : null].filter(Boolean).join(" · ");
    const clic = onClick && cliquable(z) ? () => onClick(z) : undefined;
    if (z.latitude !== null && z.longitude !== null && z.rayon_m) {
      cercles.push({
        id: `interdite-${z.id}`, pos: [z.latitude, z.longitude], radius: z.rayon_m, color: MAP_COLORS.interdite,
        label: z.libelle, sub, solid: true, onClick: clic,
      });
    } else {
      lieuxDe(z).forEach((pos, i) =>
        points.push({ id: `interdite-${z.id}-${i}`, pos, color: MAP_COLORS.interdite, label: z.libelle, sub, size: 10, onClick: clic }),
      );
    }
  }
  return { zones: cercles, points };
}

export const legendeInterdite = (t: Traduire) => ({ color: MAP_COLORS.interdite, label: t("zi.legend") });
