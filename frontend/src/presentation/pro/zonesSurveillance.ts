// Zones surveillées (OC-12 C3, D29) : couleurs et tons de chaque état, motif traduit et emprise d'une zone pour sa
// carte (partagés par la page des zones surveillées et les missions de surveillance des agents).

import type { EtatSurveillance, MissionZone, ZoneSurveillance } from "../../domain/surveillance";
import { type Tone } from "./ui";
import { MAP_COLORS } from "../couleurs";

export const TONE_ETAT: Record<EtatSurveillance, Tone> = { normale: "success", surveillee: "warning", interdite: "danger" };
export const COULEUR_ETAT: Record<EtatSurveillance, string> = {
  normale: MAP_COLORS.success,
  surveillee: MAP_COLORS.warning,
  // Violet des zones interdites (D30), distinct du rouge des plans et des alertes.
  interdite: MAP_COLORS.interdite,
};

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

/** Motif d'un changement d'état, traduit : libellé du motif prédéfini et précision ; sans code (ancien changement),
 *  le texte reçu du serveur. */
export function motifTexte(t: Traduire, code: string | null, precision: string | null, motif: string | null): string | null {
  if (!code) return motif;
  return [t(`zs.motif.${code}`), precision].filter(Boolean).join(" : ");
}

export type Emprise = {
  id: number;
  libelle: string;
  etat: EtatSurveillance;
  territoire: string;
  territoireType: string;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  territoire_latitude: number | null;
  territoire_longitude: number | null;
};

export const empriseDeZone = (z: ZoneSurveillance): Emprise => ({
  id: z.zone_id,
  libelle: z.libelle,
  etat: z.etat,
  territoire: z.territoire,
  territoireType: z.territoire_type,
  latitude: z.latitude,
  longitude: z.longitude,
  rayon_m: z.rayon_m,
  territoire_latitude: z.territoire_latitude,
  territoire_longitude: z.territoire_longitude,
});

export const empriseDeMission = (m: MissionZone): Emprise => ({
  id: m.zone_id,
  libelle: m.zone_libelle,
  etat: m.zone_etat,
  territoire: m.zone_territoire,
  territoireType: m.zone_territoire_type,
  latitude: m.latitude,
  longitude: m.longitude,
  rayon_m: m.rayon_m,
  territoire_latitude: m.territoire_latitude,
  territoire_longitude: m.territoire_longitude,
});
