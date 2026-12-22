// Contenus de l'espace citoyen, tous lus depuis l'API :
// - alertes : plans ORSEC déclenchés et territoires en état d'alerte ;
// - abris, secours, voies inondées, zones à risque, actions de sensibilisation : documents de la Protection civile
//   de la wilaya de Béjaïa (plan d'intervention inondation 2024-2025, bilan feux de forêts 2024) ;
// - communes : les 52 communes de la wilaya, avec leur centre.
// Seules les consignes générales restent des textes fixes de l'interface.

import { useMemo } from "react";
import { request } from "../../data/http";
import { mockConsignes } from "../../data/mock/consigne";
import { plansApi } from "../../data/orsecApi";
import { distanceKm, type Coords } from "../../domain/geo";
import type { EventItem } from "../../domain/event";
import type { InondationPublic, Secours, SiteHebergement, ZonePublique } from "../../domain/inondation";
import { useI18n } from "../i18n";
import { consignesDe, libellePlan, nomType } from "../libelles";
import { partagerAlertes, type PlanRef, type SituationPublique } from "../../domain/orsec";
import type { Warning } from "../../domain/warning";
import { useLiveAsync } from "../live";
import { useAsync } from "../useAsync";

export const consignes = mockConsignes;

/** Centre de la wilaya de Béjaïa : position par défaut quand un lieu n'a pas de coordonnées. */
export const CENTRE_BEJAIA: Coords = [36.7509, 5.0567];

export type CommuneBejaia = { id: number; nom: string; centre: Coords };
export type DonneesBejaia = InondationPublic & { communes: CommuneBejaia[] };

// Chargé une fois par visite : le référentiel ne change pas pendant la session.
let chargement: Promise<DonneesBejaia> | null = null;

function charger(): Promise<DonneesBejaia> {
  chargement ??= Promise.all([
    request<InondationPublic>("/api/inondation/public"),
    request<{ id: number; nom: string; latitude: number | null; longitude: number | null }[]>("/api/territoires?type=commune"),
  ])
    .then(([plan, territoires]) => ({
      ...plan,
      communes: territoires
        .filter((t) => t.latitude !== null && t.longitude !== null && !t.nom.includes("(test)"))
        .map((t) => ({ id: t.id, nom: t.nom, centre: [t.latitude, t.longitude] as Coords }))
        .sort((a, b) => a.nom.localeCompare(b.nom)),
    }))
    .catch((err) => {
      chargement = null;
      throw err;
    });
  return chargement;
}

/** Données de la Protection civile de Béjaïa pour la population (abris, secours, zones, communes). */
export function useDonneesBejaia() {
  return useAsync(charger, []);
}

export function communeLaPlusProche(d: DonneesBejaia, position: Coords): CommuneBejaia | null {
  let meilleure: CommuneBejaia | null = null;
  let distance = Infinity;
  for (const c of d.communes) {
    const km = distanceKm(position, c.centre);
    if (km < distance) [meilleure, distance] = [c, km];
  }
  return meilleure;
}

export type SecoursProche = Secours & { centre: Coords; km: number };
export type SitesProches = SiteHebergement & { centre: Coords; km: number };
export type ZoneProche = ZonePublique & { centre: Coords; rayon: number };
export type Autour = {
  commune: CommuneBejaia | null;
  /** Sites d'hébergement de la commune, sinon de la commune la plus proche qui en a. */
  sites: SitesProches | null;
  /** Secours de la commune, sinon les trois plus proches. */
  secours: SecoursProche[];
  /** Zones à risque situées (cercle) à moins de `rayonKm`. */
  zones: ZoneProche[];
  voies: { commune: string; voie: string }[];
};

/** Ce que le plan de la Protection civile prévoit autour d'un point de la wilaya. */
export function autourDe(d: DonneesBejaia, position: Coords, rayonKm = 15): Autour {
  const commune = communeLaPlusProche(d, position);
  const centreDe = (nom: string) => d.communes.find((c) => c.nom === nom)?.centre ?? null;
  const sites = d.sites
    .flatMap((s) => {
      const centre = centreDe(s.commune);
      return centre ? [{ ...s, centre, km: distanceKm(position, centre) }] : [];
    })
    .sort((a, b) => (a.commune === commune?.nom ? -1 : b.commune === commune?.nom ? 1 : a.km - b.km));
  const tous = d.secours
    .flatMap((s) => {
      const centre = centreDe(s.commune);
      return centre ? [{ ...s, centre, km: distanceKm(position, centre) }] : [];
    })
    .sort((a, b) => a.km - b.km);
  const locaux = tous.filter((s) => s.commune === commune?.nom);
  const zones = d.zones.flatMap((z) =>
    z.latitude !== null && z.longitude !== null && z.rayon_m
      ? [{ ...z, centre: [z.latitude, z.longitude] as Coords, rayon: z.rayon_m }]
      : [],
  ).filter((z) => distanceKm(position, z.centre) <= rayonKm);
  return {
    commune,
    sites: sites[0] ?? null,
    secours: locaux.length > 0 ? locaux : tous.slice(0, 3),
    zones,
    voies: d.voies.filter((v) => v.commune === commune?.nom),
  };
}

/** Recherche d'un lieu par son nom et sa commune (le plan ne donne pas de coordonnées). */
export function lienCarte(nom: string, commune: string): string {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${nom}, ${commune}, Béjaïa, Algérie`)}`;
}

/** Position d'un lieu cité par son nom : le centre de sa commune s'il est connu, sinon le centre de la wilaya. */
export function resolveCoords(location: string, d?: DonneesBejaia | null): Coords {
  for (const part of location.split(",").map((p) => p.trim()).filter(Boolean).reverse()) {
    const commune = d?.communes.find((c) => c.nom.toLowerCase() === part.toLowerCase());
    if (commune) return commune.centre;
  }
  return CENTRE_BEJAIA;
}

/** Campagne 2024 de sensibilisation aux feux de forêts de la Protection civile de Béjaïa, en événements. */
export function useEvents(lang: string) {
  const state = useDonneesBejaia();
  const data = useMemo<EventItem[] | undefined>(
    () =>
      state.data?.sensibilisation.map((a, i) => ({
        id: i + 1,
        title: "Sensibilisation à la prévention des feux de forêts",
        description: a.partenaires ? `${a.lieu}. Avec : ${a.partenaires}.` : `${a.lieu}.`,
        category: "Feux de forêts",
        date: /^\d{4}-\d{2}-\d{2}$/.test(a.date)
          ? new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-FR", { dateStyle: "long" }).format(new Date(a.date))
          : a.date,
        time: "",
        wilaya: "Béjaïa",
        commune: a.commune,
        location: a.lieu,
        organizer: "Protection civile de Béjaïa",
        status: "Ended",
      })),
    [state.data, lang],
  );
  return { ...state, data };
}

function formatDate(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-FR", { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(iso),
  );
}

type Textes = Pick<ReturnType<typeof useI18n>, "t" | "tc" | "lang">;

function toWarnings(situation: SituationPublique, { t, tc, lang }: Textes): Warning[] {
  const nomPlan = (plan: PlanRef) =>
    libellePlan(t, lang, { ...plan, territoire: { ...plan.territoire, nom: tc(plan.territoire.nom) } });
  const plans: Warning[] = situation.plans.map((p) => ({
    id: p.plan.id,
    title: t("cit.carte.plan", { plan: nomPlan(p.plan) }),
    description: `${nomType(t, lang, p.type_code, p.type)}. ${consignesDe(lang, p)}`,
    severity: "Critical",
    verification: "verified", // décision officielle de l'autorité compétente
    location: p.plan.territoire.nom,
    issuedAt: formatDate(p.declenche_le, lang),
    source: p.autorite,
    position: p.latitude !== null && p.longitude !== null ? [p.latitude, p.longitude] : undefined,
  }));
  // Alerte de wilaya : bandeau à part (voir useWarnings), pas une carte : seules les communes en alerte sont listées.
  const alertes: Warning[] = partagerAlertes(situation.alertes).communes.map((a, i) => {
    const source = a.raisons[0]?.plan_source;
    return {
      id: 100000 + i,
      title: t("cit.carte.alerte", { commune: tc(a.territoire.nom) }),
      description: source ? t("cit.carte.proximite", { plan: nomPlan(source) }) : "",
      severity: "High",
      verification: "verified",
      location: a.territoire.nom,
      issuedAt: a.raisons[0] ? formatDate(a.raisons[0].debut, lang) : "",
      source: t("cit.carte.source"),
      position: a.latitude !== null && a.longitude !== null ? [a.latitude, a.longitude] : undefined,
    };
  });
  return [...plans, ...alertes];
}

/** Plans déclenchés et communes en alerte, lus depuis l'API (route publique, hors exercices) ; `bandeaux` : alertes
 * d'une wilaya (ou plus haut), affichées en bandeau sans en faire une alerte de chacune de ses communes. */
export function useWarnings() {
  const { t, tc, lang } = useI18n();
  const state = useLiveAsync(() => plansApi.publique(), []);
  const data = useMemo(() => (state.data ? toWarnings(state.data, { t, tc, lang }) : undefined), [state.data, t, tc, lang]);
  const bandeaux = useMemo(() => (state.data ? partagerAlertes(state.data.alertes).bandeaux : []), [state.data]);
  return { ...state, data, bandeaux };
}
