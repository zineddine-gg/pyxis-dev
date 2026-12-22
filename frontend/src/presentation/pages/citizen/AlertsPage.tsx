import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import WarningCard from "../../components/WarningCard";
import IncidentMapModal from "../../components/IncidentMapModal";
import EvacuationsEnCours from "../../components/EvacuationsEnCours";
import ZonesInterditesSection from "../../components/ZonesInterditesSection";
import OutilsCitoyenSection from "../../components/OutilsCitoyenSection";
import type { MapItem } from "../../components/IncidentMapModal";
import { type Severity, type Warning } from "../../../domain/warning";
import { resolveCoords, useDonneesBejaia, useWarnings } from "../../../application/citizen/content";
import { useI18n } from "../../../application/i18n";
import { libellePlan } from "../../../application/libelles";
import { SUBMIT_REPORT_PATH } from "../../../config";
import "./AlertsPage.css";
import "../../components/SituationBanner.css";

const SEVERITY_ORDER: Severity[] = ["Low", "Medium", "High", "Critical"];


/** Recherche insensible aux accents : « bejaia » retrouve « Béjaïa ». */
function normalizeText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase("fr");
}

function AlertsPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { t, tc, lang } = useI18n();
  // Vue citoyenne : plans ORSEC déclenchés par l'autorité et territoires mis en alerte (API, OC-04).
  const { data, error, loading, bandeaux } = useWarnings();
  const bejaia = useDonneesBejaia();
  const verifiedWarnings = (data ?? []).filter((warning) => warning.verification === "verified");
  const [severity, setSeverity] = useState<"all" | Severity>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mapItem, setMapItem] = useState<MapItem | null>(null);

  const query = (searchParams.get("q") ?? "").trim();
  const normalizedQuery = normalizeText(query);

  const buildWarningItem = (warning: Warning): MapItem => ({
    id: `warning-${warning.id}`,
    title: tc(warning.title),
    meta: `${tc(warning.location)} · ${tc(warning.issuedAt)}`,
    tone: warning.verification,
    position: warning.position ?? resolveCoords(warning.location, bejaia.data),
    description: tc(warning.description),
    source: tc(warning.source),
    badges: [
      {
        label: t("alerts.mapBadge", {
          level: t(`severity.${warning.severity.toLowerCase()}`),
        }),
        className: `sev-${warning.severity.toLowerCase()}`,
      },
      {
        label:
          warning.verification === "verified"
            ? t("verification.verified")
            : t("verification.unverified"),
        className: warning.verification === "verified" ? "pill--ok" : "pill--warn",
      },
    ],
  });

  // La recherche de la landing arrive ici sous la forme /alerts?q=…
  const matchesQuery = (warning: Warning) => {
    if (!normalizedQuery) return true;
    return normalizeText(
      [
        warning.title,
        warning.location,
        warning.source,
        warning.description,
        tc(warning.title),
        tc(warning.location),
        tc(warning.source),
        tc(warning.description),
      ].join(" "),
    ).includes(normalizedQuery);
  };

  const searchWarnings = verifiedWarnings.filter(matchesQuery);
  const filteredWarnings = searchWarnings.filter(
    (warning) => severity === "all" || warning.severity === severity,
  );

  const clearSearch = () => {
    const next = new URLSearchParams(searchParams);
    next.delete("q");
    setSearchParams(next, { replace: true });
  };

  const openWarning = (warning: Warning) => {
    setSelectedId(`warning-${warning.id}`);
    setMapItem(buildWarningItem(warning));
  };

  const closeMap = () => {
    setSelectedId(null);
    setMapItem(null);
  };

  return (
    <main className="alerts-page">
      <header className="alerts-hero">
        <div className="alerts-hero-text">
          <p className="alerts-hero-eyebrow">{t("alerts.eyebrow")}</p>
          <h1>{t("alerts.title")}</h1>
          <p className="alerts-hero-lead">{t("alerts.lead")}</p>
        </div>

        <div className="alerts-hero-aside">
          <button
            type="button"
            className="alerts-hero-cta"
            onClick={() => navigate(SUBMIT_REPORT_PATH)}
          >
            {t("alerts.create")}
          </button>
        </div>
      </header>

      <div className="alerts-layout">
        <aside className="alerts-filter" aria-label={t("alerts.filterAria")}>
          <div className="alerts-filter-group">
            <p className="alerts-filter-title">{t("alerts.severity")}</p>
            <ul className="alerts-filter-list">
              <li>
                <button
                  type="button"
                  className={`alerts-filter-btn${severity === "all" ? " is-active" : ""}`}
                  aria-pressed={severity === "all"}
                  onClick={() => setSeverity("all")}
                >
                  {t("alerts.allSeverities")}
                  <span className="alerts-filter-count">{searchWarnings.length}</span>
                </button>
              </li>
              {SEVERITY_ORDER.map((value) => (
                <li key={value}>
                  <button
                    type="button"
                    className={`alerts-filter-btn${severity === value ? " is-active" : ""}`}
                    aria-pressed={severity === value}
                    onClick={() => setSeverity(value)}
                  >
                    {t(`severity.${value.toLowerCase()}`)}
                    <span className="alerts-filter-count">
                      {searchWarnings.filter((warning) => warning.severity === value).length}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </aside>

        <section className="alerts-content">
          {/* Évacuations en cours : lieu à quitter, consignes et carte (décret 19-59, art. 16). */}
          <EvacuationsEnCours />
          {/* Alerte de la wilaya : un bandeau, pas une alerte de chacune de ses communes. */}
          {bandeaux.map((a) => (
            <div key={`bandeau-${a.territoire.id}`} className="situation-banner is-alerte" role="status">
              <span className="situation-banner__dot" aria-hidden="true" />
              <div className="situation-banner__text">
                <strong>
                  {t(a.territoire.niveau === "wilaya" ? "alerteNiveau.wilaya" : "alerteNiveau.autre", {
                    nom: tc(a.territoire.nom),
                  })}
                </strong>
                <span>
                  {t("alerteNiveau.source", { plans: a.raisons.map((r) => libellePlan(t, lang, r.plan_source)).join(", ") })}{" "}
                  {t("alerteNiveau.liste")}
                </span>
              </div>
            </div>
          ))}

          {query && (
            <div className="alerts-search">
              <span role="status">{t("alerts.searchNote", { query })}</span>
              <button type="button" className="alerts-search-clear" onClick={clearSearch}>
                {t("alerts.clearSearch")}
              </button>
            </div>
          )}

          {/* Suite 10, tâche 74 (revue IHM, P1) : jamais « 0 alerte » avant la réponse du serveur (réseau faible) ; en
              cas d'erreur, l'erreur seule, sans « Aucune alerte ». */}
          <p className="alerts-summary" role="status">
            {loading && !data
              ? t("cit.chargement")
              : !error && t(filteredWarnings.length === 1 ? "alerts.count" : "alerts.countPlural", { count: filteredWarnings.length })}
          </p>

          {error && <p className="alerts-empty" role="alert">{error}</p>}
          {(loading && !data) || (error && !data) ? null : filteredWarnings.length > 0 ? (
            <div className="alerts-grid">
              {filteredWarnings.map((warning) => (
                <WarningCard
                  key={warning.id}
                  warning={warning}
                  active={selectedId === `warning-${warning.id}`}
                  onClick={() => openWarning(warning)}
                />
              ))}
            </div>
          ) : (
            <div className="alerts-empty">
              <p>
                {query && severity === "all"
                  ? t("alerts.emptySearch", { query })
                  : !query && severity === "all"
                    ? t("p2.alertes.aucune")
                    : t("alerts.empty")}
              </p>
              {query && (
                <button type="button" className="alerts-search-clear" onClick={clearSearch}>
                  {t("alerts.clearSearch")}
                </button>
              )}
            </div>
          )}

          <p className="alerts-note">{t("alerts.note")}</p>

          {/* OC-12 C4 (D30) : zones interdites d'accès (carte publique) et avertissement si le citoyen partage sa
              position (calcul dans le navigateur). */}
          <ZonesInterditesSection />

          {/* Suite 9, tâche 67a : communiqués, sites ouverts et routes à éviter (citoyen connecté, plan réel). */}
          <OutilsCitoyenSection />
        </section>
      </div>

      {mapItem && <IncidentMapModal item={mapItem} onClose={closeMap} />}
    </main>
  );
}

export default AlertsPage;
