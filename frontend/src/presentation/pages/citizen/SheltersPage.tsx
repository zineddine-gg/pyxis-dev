// Abris & secours (citoyen) : sites d'hébergement d'urgence (fiche 09-03), unités de la Protection civile et
// établissements de santé (fiches 04-05 et 07-02), voies systématiquement inondées, d'après le plan d'intervention
// « Inondation » 2024-2025 de la DPC de Béjaïa. Par commune de la wilaya : la plus proche de la position transmise
// par l'accueil (?lat=&lng=), sinon celle du compte, sinon Béjaïa. Sans site ou sans unité dans la commune : les
// plus proches.

import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { autourDe, communeLaPlusProche, lienCarte, useDonneesBejaia } from "../../../application/citizen/content";
import { useI18n, type Lang } from "../../../application/i18n";
import type { Coords } from "../../../domain/geo";
import "./SheltersPage.css";

const DEFAUT = "Béjaïa";

/** Reads a coordinate from the URL, ignoring missing or out-of-range values. */
function parseCoord(value: string | null, min: number, max: number): number | null {
  if (value === null || value.trim() === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= min && parsed <= max ? parsed : null;
}

function formatKm(km: number, lang: Lang): string {
  const texte = km.toFixed(km < 10 ? 1 : 0);
  return lang === "ar" ? `${texte.replace(".", "٫")} كم` : `${texte.replace(".", ",")} km`;
}

function ShelterIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m3 9.5 9-7 9 7" />
      <path d="M5.5 9.5V21h13V9.5" />
      <path d="M10 21v-6h4v6" />
    </svg>
  );
}

function PostIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 8.5v7M8.5 12h7" />
    </svg>
  );
}

function RouteIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="6" cy="19" r="2.5" />
      <circle cx="18" cy="5" r="2.5" />
      <path d="M8.5 19H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h6" />
    </svg>
  );
}

export default function SheltersPage() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const lat = parseCoord(searchParams.get("lat"), -90, 90);
  const lng = parseCoord(searchParams.get("lng"), -180, 180);
  const position = useMemo<Coords | null>(() => (lat !== null && lng !== null ? [lat, lng] : null), [lat, lng]);

  const bejaia = useDonneesBejaia();
  const d = bejaia.data;
  const communes = d?.communes ?? [];
  const proche = d && position ? communeLaPlusProche(d, position) : null;
  const [choix, setChoix] = useState<string | null>(null);
  const commune = choix ?? proche?.nom ?? user?.territoire_nom ?? DEFAUT;
  const centre = communes.find((c) => c.nom === commune)?.centre ?? null;
  const autour = useMemo(() => (d && centre ? autourDe(d, centre) : null), [d, centre]);

  const sites = autour?.sites ?? null;
  const sitesAilleurs = sites !== null && sites.commune !== commune;
  const secours = autour?.secours ?? [];
  const secoursAilleurs = secours.length > 0 && secours.every((s) => s.commune !== commune);
  const voies = autour?.voies ?? [];

  return (
    <main className="res-page">
      <header className="res-hero">
        <div className="res-hero-text">
          <p className="res-hero-eyebrow">{t("resources.eyebrow")}</p>
          <h1>{t("resources.title")}</h1>
          <p className="res-hero-lead">{t("resources.lead")}</p>
          <label className="res-pick">
            <span>{t("resources.commune")}</span>
            <select value={commune} onChange={(e) => setChoix(e.target.value)}>
              {!communes.some((c) => c.nom === commune) && <option value={commune}>{commune}</option>}
              {communes.map((c) => <option key={c.id} value={c.nom}>{c.nom}</option>)}
            </select>
          </label>
          {proche && choix === null && (
            <p className="res-hero-geo">
              <span className="res-hero-geo-dot" aria-hidden="true" />
              {t("resources.aroundMe")}
              <Link to="/resources">{t("resources.resetPosition")}</Link>
            </p>
          )}
        </div>

        <div className="res-hero-aside">
          <p className="res-hero-alert">
            <span className="res-hero-alert-dot" aria-hidden="true" />
            {t("resources.emergency")}
          </p>
          <Link className="res-hero-link" to="/contacts">
            {t("resources.allNumbers")}
            <span aria-hidden="true">→</span>
          </Link>
        </div>
      </header>

      {bejaia.error && <p className="res-note">{bejaia.error}</p>}

      <section className="res-section cardSec" aria-labelledby="res-shelters">
        <header className="res-section-head">
          <h2 id="res-shelters">{t("resources.sheltersTitle")}</h2>
          <p>
            {/* Suite 10, tâche 74 : pas « aucun site » avant la réponse du serveur. */}
            {!bejaia.data && !bejaia.error ? t("cit.chargement")
              : !sites ? t("resources.sheltersNone")
              : sitesAilleurs ? t("resources.sheltersNear", { commune: sites.commune, distance: formatKm(sites.km, lang) })
                : t("resources.sheltersLead", { secteur: sites.secteur })}
          </p>
        </header>
        <ul className="res-list">
          {(sites?.sites ?? []).map((nom) => (
            <li key={nom} className="res-row">
              <span className="res-row__icon" aria-hidden="true"><ShelterIcon /></span>
              <span className="res-row__body">
                <span className="res-row__name">{nom}</span>
                <span className="res-row__meta">{sites?.commune}</span>
              </span>
              <span className="res-row__side">
                <a className="res-itin" href={lienCarte(nom, sites?.commune ?? commune)} target="_blank" rel="noreferrer"
                  aria-label={t("resources.routeAria", { name: nom })}>
                  {t("resources.itinerary")} <span aria-hidden="true">→</span>
                </a>
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="res-section cardSec" aria-labelledby="res-posts">
        <header className="res-section-head">
          <h2 id="res-posts">{t("resources.postsTitle")}</h2>
          <p>{secoursAilleurs ? t("resources.postsNear") : t("resources.postsLead")}</p>
        </header>
        <ul className="res-list">
          {secours.map((s) => (
            <li key={`${s.nom}-${s.commune}`} className="res-row">
              <span className="res-row__icon" aria-hidden="true"><PostIcon /></span>
              <span className="res-row__body">
                <span className="res-row__name">{s.nom}</span>
                <span className="res-row__meta">{t(s.nature === "sante" ? "resources.sante" : "resources.pc")}</span>
              </span>
              <span className="res-row__side">
                {secoursAilleurs && (
                  <span className="res-chip">{t("resources.postsAt", { distance: formatKm(s.km, lang), commune: s.commune })}</span>
                )}
                <a className="res-itin" href={lienCarte(s.nom, s.commune)} target="_blank" rel="noreferrer"
                  aria-label={t("resources.routeAria", { name: s.nom })}>
                  {t("resources.itinerary")} <span aria-hidden="true">→</span>
                </a>
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="res-section cardSec" aria-labelledby="res-routes">
        <header className="res-section-head">
          <h2 id="res-routes">{t("resources.roadsTitle")}</h2>
          <p>{!bejaia.data && !bejaia.error ? t("cit.chargement") : voies.length > 0 ? t("resources.roadsLead") : t("resources.roadsNone")}</p>
        </header>
        {voies.length > 0 && (
          <ul className="res-list">
            {voies.map((v) => (
              <li key={v.voie} className="res-row">
                <span className="res-row__icon" aria-hidden="true"><RouteIcon /></span>
                <span className="res-row__body">
                  <span className="res-row__name">{v.voie}</span>
                  <span className="res-row__meta">{v.commune}</span>
                </span>
                <span className="res-row__side"><span className="res-chip res-chip--partial">{t("resources.flooded")}</span></span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="res-note">
        {t("resources.note")}
        <Link to="/consignes">{t("nav.consignes")}</Link>
        {t("resources.noteAfter")}
      </p>
    </main>
  );
}
