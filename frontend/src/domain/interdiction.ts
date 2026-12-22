// Zones interdites (OC-12 C4, D30, BF44, RG-O45). Miroir de backend/app/modules/risques/interdiction.py et router.py.
// Choix de l'application (aucun texte ne prévoit d'interdiction d'accès pendant une catastrophe) :
// - la carte publique montre les zones « interdite » sans donnée personnelle ;
// - le citoyen n'est averti que s'il accepte de partager sa position ; le calcul « dans ou près d'une zone » est fait
//   ici, dans son navigateur (fonctions pures ci-dessous) : la position n'est ni envoyée ni gardée (loi 25-11) ;
// - le module 2 « Sécurité et ordre public » de chaque territoire concerné est chargé de faire respecter l'interdiction.

import { distanceKm, type Coords } from "./geo";

/** Seuil de proximité : averti à moins de 200 m du bord d'une zone (choix de l'application, pas des textes). */
export const SEUIL_PROXIMITE_M = 200;
/** Zone sans tracé : la position n'est rattachée à une commune que si le centre de celle-ci est à moins de 10 km
 *  (choix de l'application, faute de limites des communes dans la base). Au-delà (hors de la wilaya, loin de toute
 *  commune connue), la position n'est dans aucune commune : aucun avertissement « vous êtes dans la zone ». */
export const DISTANCE_MAX_COMMUNE_KM = 10;
/** Rechargement de la carte publique : toutes les minutes (choix de l'application). */
export const RAFRAICHISSEMENT_PUBLIC_MS = 60_000;

export type CommunePublique = { id: number; nom: string; latitude: number | null; longitude: number | null };

/** Zone interdite de la carte publique : rien de personnel (ni auteur, ni précision dictée). */
export type ZoneInterditePublique = {
  id: number;
  libelle: string;
  type_code: string;
  territoire: string;
  territoire_type: string;
  /** Emprise en cercle ; null pour une zone qui couvre tout un territoire. */
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  territoire_latitude: number | null;
  territoire_longitude: number | null;
  /** Zone sans emprise : les communes qu'elle couvre (avec leur centre). */
  communes: CommunePublique[];
  /** Motif prédéfini (clé `zs.motif.<code>`) ; jamais le texte libre. */
  motif_code: string | null;
  depuis: string | null;
};

/** Évacuation en cours de la carte publique : lieu à quitter, consignes et date ; rien sur les personnes ni les modules. */
export type EvacuationPublique = {
  id: number;
  zone: string | null;
  /** Communes dont les habitants sont prévenus ; `wilaya` seulement si elle est concernée tout entière. */
  communes: string[];
  wilaya: string | null;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  consignes: { fr: string; ar: string }[];
  depuis: string | null;
};

export type Situation = "dedans" | "proche";
export type ZoneSituee = { zone: ZoneInterditePublique; situation: Situation; distance_m: number };

const enCercle = (z: ZoneInterditePublique) => z.latitude !== null && z.longitude !== null && !!z.rayon_m;

/** Commune la plus proche d'une position (parmi celles dont le centre est connu), à moins de `maxKm` de son centre. */
export function communeLaPlusProche(
  position: Coords,
  communes: CommunePublique[],
  maxKm = DISTANCE_MAX_COMMUNE_KM,
): CommunePublique | null {
  let meilleure: CommunePublique | null = null;
  let distance = maxKm;
  for (const c of communes) {
    if (c.latitude === null || c.longitude === null) continue;
    const km = distanceKm(position, [c.latitude, c.longitude]);
    if (km < distance) [meilleure, distance] = [c, km];
  }
  return meilleure;
}

/** Zones où se trouve la position, ou dont elle est à moins de `seuil` mètres du bord ; les plus proches d'abord.
 *  Zone en cercle : distance au centre moins le rayon. Zone qui couvre tout un territoire (pas de contour connu) :
 *  la position y est si sa commune (la commune de la wilaya dont le centre est le plus proche, `toutesCommunes`) est
 *  l'une des communes couvertes — approximation choisie par l'application, faute de limites des communes. */
export function situer(
  position: Coords,
  zones: ZoneInterditePublique[],
  toutesCommunes: CommunePublique[],
  seuil = SEUIL_PROXIMITE_M,
): ZoneSituee[] {
  const maCommune = communeLaPlusProche(position, toutesCommunes);
  const out: ZoneSituee[] = [];
  for (const zone of zones) {
    if (enCercle(zone)) {
      const bord = distanceKm(position, [zone.latitude as number, zone.longitude as number]) * 1000 - (zone.rayon_m as number);
      if (bord <= 0) out.push({ zone, situation: "dedans", distance_m: 0 });
      else if (bord <= seuil) out.push({ zone, situation: "proche", distance_m: Math.round(bord) });
    } else if (maCommune && zone.communes.some((c) => c.id === maCommune.id)) {
      out.push({ zone, situation: "dedans", distance_m: 0 });
    }
  }
  return out.sort((a, b) => (a.situation === b.situation ? a.distance_m - b.distance_m : a.situation === "dedans" ? -1 : 1));
}

/** Lieux d'une zone sur la carte : son centre ; pour une zone sans tracé, le centre de chacune de ses communes (à
 *  défaut, celui de son territoire). */
export function lieuxDe(z: ZoneInterditePublique): Coords[] {
  if (z.latitude !== null && z.longitude !== null) return [[z.latitude, z.longitude]];
  const communes = z.communes.filter((c) => c.latitude !== null && c.longitude !== null);
  if (communes.length > 0) return communes.map((c) => [c.latitude as number, c.longitude as number]);
  return z.territoire_latitude !== null && z.territoire_longitude !== null ? [[z.territoire_latitude, z.territoire_longitude]] : [];
}

/** Clé qui change quand la liste des zones où l'on est (ou près desquelles on est) change : un nouvel avertissement
 *  du navigateur n'est montré qu'à ce moment-là, pas à chaque position reçue. */
export const cleSituation = (zones: ZoneSituee[]) => zones.map((z) => `${z.zone.id}:${z.situation}`).join("|");

/* ------------------------------------------------------------------ module 2 : charges de l'interdiction */

/** Mesures prédéfinies du PCO du module 2 (MESURES_INTERDICTION du serveur). */
export const MESURES_INTERDICTION = [
  "barrages_acces",
  "patrouilles",
  "signalisation",
  "deviation",
  "eloignement_public",
  "passage_secours",
] as const;
export type MesureInterdiction = (typeof MESURES_INTERDICTION)[number];
export const PRECISION_CHARGE_MAX = 1000;

export const ETATS_CHARGE = ["a_prendre", "prise", "levee"] as const;
export type EtatCharge = (typeof ETATS_CHARGE)[number];

export type ChargeInterdiction = {
  id: number;
  libelle_charge: string;
  etat: EtatCharge;
  etat_libelle: string;
  /** Territoire dont le module 2 est chargé de l'interdiction. */
  territoire_id: number;
  territoire: string;
  zone_id: number;
  zone_libelle: string;
  zone_type_code: string;
  zone_territoire: string;
  zone_territoire_type: string;
  zone_etat: "normale" | "surveillee" | "interdite";
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  territoire_latitude: number | null;
  territoire_longitude: number | null;
  motif_code: string | null;
  motif: string | null;
  confiee_par: string;
  cree_le: string;
  prise_par: string | null;
  prise_le: string | null;
  mesures: MesureInterdiction[];
  precision: string | null;
  mesures_le: string | null;
  relance_le: string | null;
  retard_le: string | null;
  levee_le: string | null;
  levee_etat: string | null;
  missions_ouvertes: number;
  peut_prendre: boolean;
};

export const chargeOuverte = (c: ChargeInterdiction) => c.etat !== "levee";
