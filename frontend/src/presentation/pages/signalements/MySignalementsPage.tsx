// Mes signalements : même écran que « Mes signalements » du front de l'équipe (MyReportsPage), branché sur l'API.
// Le détail s'ouvre dans une fenêtre ; /mes-signalements/:id l'ouvre directement (lien des notifications).

import { useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import { useAnalysePhotoActive } from "../../../application/analysePhoto";
import { useAuth } from "../../../application/auth/useAuth";
import { useFileSignalements } from "../../../application/fileSignalements";
import { useMesSignalements, usePhotoUrl } from "../../../application/signalements";
import type { Signalement, Statut } from "../../../domain/signalement";
import { MY_REPORTS_PATH, SUBMIT_REPORT_PATH } from "../../../config";
import Modal from "../../components/Modal";
import { MiniMap } from "../../components/SignalementBits";
import "./MyReportsPage.css";

/** Les cinq étapes du suivi affichées au citoyen (frise de l'équipe). */
const ETAPES = ["received", "verifying", "assigned", "in-progress", "closed"] as const;
type Etape = (typeof ETAPES)[number];
type Filter = "all" | Etape;

/** Statut de la chaîne ORSEC → étape vue par le citoyen. */
function etapeDe(statut: Statut): Etape {
  switch (statut) {
    case "non_verifie":
      return "verifying";
    case "confirme":
      return "assigned";
    case "en_intervention":
    case "hors_controle":
      return "in-progress";
    default:
      return "closed";
  }
}

const GRAVITE_CLASSE = { 1: "low", 2: "medium", 3: "high", 4: "critical" } as const;

function MySignalementsPage() {
  const { t, tc, lang } = useI18n();
  const location = useLocation();
  const navigate = useNavigate();
  const { id } = useParams();
  const { data, error, loading, reload } = useMesSignalements();
  const reports = useMemo(() => data ?? [], [data]);
  const [filter, setFilter] = useState<Filter>("all");
  const created = (location.state as { created?: string } | null)?.created;
  // Suite 11, tâche 86 : signalements faits sans réseau, en attente d'envoi sur ce téléphone.
  const { user } = useAuth();
  const file = useFileSignalements(user?.id ?? null);
  const misEnFile = (location.state as { enFile?: boolean } | null)?.enFile === true;
  const [notice, setNotice] = useState<string | null>(created ?? null);
  const selected = id ? reports.find((s) => s.id === Number(id)) ?? null : null;

  const counts = useMemo(() => {
    const next = Object.fromEntries(ETAPES.map((etape) => [etape, 0])) as Record<Etape, number>;
    reports.forEach((s) => {
      next[etapeDe(s.statut)] += 1;
    });
    return next;
  }, [reports]);

  const activeCount = reports.filter((s) => etapeDe(s.statut) !== "closed").length;
  const visible = filter === "all" ? reports : reports.filter((s) => etapeDe(s.statut) === filter);

  const dateFormatter = useMemo(
    () => new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-DZ", { dateStyle: "medium", timeStyle: "short" }),
    [lang],
  );
  const formatDate = (iso: string) => dateFormatter.format(new Date(iso));

  const placeLabel = (s: Signalement) =>
    [s.adresse, s.commune, s.wilaya]
      .filter((part): part is string => typeof part === "string" && part.trim().length > 0)
      .filter((part, index, all) => all.indexOf(part) === index)
      .map((part) => tc(part))
      .join(" · ");

  const open = (s: Signalement) => navigate(`${MY_REPORTS_PATH}/${s.id}`);
  const close = () => navigate(MY_REPORTS_PATH);

  return (
    <main className="reports-page">
      <header className="reports-hero">
        <div className="reports-hero-text">
          <p className="reports-hero-eyebrow">{t("reports.eyebrow")}</p>
          <h1>{t("reports.title")}</h1>
          <p className="reports-hero-lead">{t("reports.lead")}</p>
        </div>

        <div className="reports-hero-aside">
          <Link to={SUBMIT_REPORT_PATH} className="reports-hero-cta">
            {t("reports.new")}
          </Link>
        </div>
      </header>

      {notice && (
        <div className="reports-notice" role="status">
          <span>{t("reports.submitted", { id: notice })}</span>
          <button type="button" className="reports-notice-close" aria-label={t("common.close")} onClick={() => setNotice(null)}>
            ×
          </button>
        </div>
      )}

      {misEnFile && file.enFile.some((s) => s.statut === "en_attente") && (
        <div className="reports-notice" role="status">
          <span>{t("s11.hl.misEnFile")}</span>
        </div>
      )}

      {file.enFile.length > 0 && (
        <section className="reports-file" aria-label={t("s11.hl.titre")}>
          <h2>{t("s11.hl.titre")}</h2>
          <ul>
            {file.enFile.map((s) => (
              <li key={s.cle} className={s.statut === "refuse" ? "is-refuse" : undefined}>
                <strong>{s.signalement.description.trim() || tc(s.signalement.categorie)}</strong>
                <span>{t("s11.hl.faitLe", { date: formatDate(s.fait_le) })}</span>
                <span role="status">{s.statut === "refuse" ? t("s11.hl.refuse", { motif: s.motif ?? "" }) : (s.motif ?? t("s11.hl.enFile"))}</span>
                {s.statut === "refuse" && (
                  <button type="button" className="reports-notice-close" onClick={() => file.retirer(s.cle)}>
                    {t("s11.hl.retirer")}
                  </button>
                )}
              </li>
            ))}
          </ul>
          {file.enFile.some((s) => s.statut === "en_attente") && (
            <button type="button" className="reports-hero-cta" onClick={file.reessayer}>
              {t("s11.hl.reessayer")}
            </button>
          )}
        </section>
      )}

      {error && (
        <div className="reports-notice" role="alert">
          <span>{error}</span>
          <button type="button" className="reports-notice-close" onClick={reload}>
            {t("common.retry")}
          </button>
        </div>
      )}

      <section className="reports-stats" aria-label={t("reports.summary")}>
        <div className="reports-stat">
          <span>{reports.length}</span>
          <small>{t("reports.total")}</small>
        </div>
        <div className="reports-stat reports-stat--active">
          <span>{activeCount}</span>
          <small>{t("reports.active")}</small>
        </div>
        <div className="reports-stat reports-stat--closed">
          <span>{counts.closed}</span>
          <small>{t("reports.closed")}</small>
        </div>
      </section>

      <div className="reports-filters" role="group" aria-label={t("reports.filterAria")}>
        <button
          type="button"
          className={`reports-filter${filter === "all" ? " is-active" : ""}`}
          aria-pressed={filter === "all"}
          onClick={() => setFilter("all")}
        >
          {t("reports.all")}
          <span className="reports-filter-count">{reports.length}</span>
        </button>

        {ETAPES.map((etape) => (
          <button
            key={etape}
            type="button"
            className={`reports-filter${filter === etape ? " is-active" : ""}`}
            aria-pressed={filter === etape}
            onClick={() => setFilter(etape)}
          >
            {t(`reports.status.${etape}`)}
            <span className="reports-filter-count">{counts[etape]}</span>
          </button>
        ))}
      </div>

      <p className="reports-count">
        {loading && !data
          ? t("common.loading")
          : t(visible.length === 1 ? "reports.count" : "reports.countPlural", { count: visible.length })}
      </p>

      {visible.length > 0 ? (
        <ul className="reports-list">
          {visible.map((s) => {
            const current = ETAPES.indexOf(etapeDe(s.statut));
            return (
              <li key={s.id}>
                <article className="report-card">
                  <div className="report-card__head">
                    <span className="report-ref">{s.reference}</span>
                    <span className={`report-status report-status--${etapeDe(s.statut)}`}>{t(`statut.${s.statut}`)}</span>
                  </div>

                  <h2 className="report-card__title">{s.categorie_libelle}</h2>
                  <p className="report-card__desc">{s.description}</p>

                  <dl className="report-card__meta">
                    <div>
                      <dt>{t("reports.type")}</dt>
                      <dd>{s.type_libelle ?? s.categorie_libelle}</dd>
                    </div>
                    <div>
                      <dt>{t("reports.severity")}</dt>
                      <dd className={s.gravite ? `report-sev report-sev--${GRAVITE_CLASSE[s.gravite]}` : undefined}>
                        {s.gravite_libelle ?? t("reports.stepPending")}
                      </dd>
                    </div>
                    <div>
                      <dt>{t("reports.location")}</dt>
                      <dd>{placeLabel(s)}</dd>
                    </div>
                    <div>
                      <dt>{t("reports.createdAt")}</dt>
                      <dd>{formatDate(s.cree_le)}</dd>
                    </div>
                  </dl>

                  <div className="report-card__foot">
                    <div
                      className="report-progress"
                      role="img"
                      aria-label={t("reports.progress", { current: current + 1, total: ETAPES.length })}
                    >
                      {ETAPES.map((etape, index) => (
                        <span
                          key={etape}
                          className={`report-progress-step${index <= current ? " is-done" : ""}${index === current ? " is-current" : ""}`}
                        />
                      ))}
                    </div>
                    <button type="button" className="report-card__detail" onClick={() => open(s)}>
                      {t("reports.detail")}
                    </button>
                  </div>
                </article>
              </li>
            );
          })}
        </ul>
      ) : (
        !loading && (
          <div className="reports-empty">
            <p>{reports.length === 0 ? t("reports.empty") : t("reports.emptyFiltered")}</p>
            <Link to={SUBMIT_REPORT_PATH} className="ui-btn ui-btn--primary ui-btn--md">
              {t("reports.create")}
            </Link>
          </div>
        )
      )}

      {selected && <ReportDetail s={selected} formatDate={formatDate} placeLabel={placeLabel(selected)} onClose={close} />}
    </main>
  );
}

function ReportDetail({
  s,
  formatDate,
  placeLabel,
  onClose,
}: {
  s: Signalement;
  formatDate: (iso: string) => string;
  placeLabel: string;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const photo = usePhotoUrl(s.id, s.a_photo);
  const analyseActive = useAnalysePhotoActive();
  const current = ETAPES.indexOf(etapeDe(s.statut));
  // Dates connues : l'envoi, puis la décision du PCO (vérification).
  const dates: Partial<Record<Etape, string>> = { received: s.cree_le, ...(s.decide_le ? { verifying: s.decide_le } : {}) };

  return (
    <Modal title={s.reference} onClose={onClose}>
      <div className="report-detail">
        <div className="report-detail__badges">
          <span className={`report-status report-status--${etapeDe(s.statut)}`}>{t(`statut.${s.statut}`)}</span>
          {s.gravite && <span className={`report-sev report-sev--${GRAVITE_CLASSE[s.gravite]}`}>{s.gravite_libelle}</span>}
          <span className="report-detail__type">{s.type_libelle ?? s.categorie_libelle}</span>
        </div>

        <h3>{s.categorie_libelle}</h3>
        {/* Suite 7, tâche 49 : le citoyen voit le nouveau type, sans le nom du PCO ni le détail. */}
        {s.type_corrige && <p className="report-detail__ia">{t("s7.ct.citoyen")}</p>}
        <p className="report-detail__desc">{s.description}</p>

        <dl className="report-detail__meta">
          <div>
            <dt>{t("reports.location")}</dt>
            <dd>{placeLabel}</dd>
          </div>
          <div>
            <dt>{t("reports.createdAt")}</dt>
            <dd>{formatDate(s.cree_le)}</dd>
            {/* Suite 11, tâche 86 : heure réelle d'un signalement fait sans réseau. */}
            {s.signale_le && <dd>{t("s11.hl.signaleLe", { date: formatDate(s.signale_le) })}</dd>}
          </div>
          {s.latitude != null && s.longitude != null && (
            <div>
              <dt>{t("reports.gps")}</dt>
              <dd>
                {s.latitude.toFixed(5)}, {s.longitude.toFixed(5)}
              </dd>
            </div>
          )}
          <div>
            <dt>{t("detail.people")}</dt>
            <dd>{s.nombre_personnes}</dd>
          </div>
          {s.module_nom && (
            <div>
              <dt>{t("detail.module")}</dt>
              <dd>{s.module_nom}</dd>
            </div>
          )}
        </dl>

        {s.motif_decision && (
          <div className="report-detail__message">
            <strong>{t("reports.teamMessage")}</strong>
            <p>{s.motif_decision}</p>
          </div>
        )}

        {s.latitude != null && s.longitude != null && <MiniMap lat={s.latitude} lng={s.longitude} height={180} />}
        {s.a_photo && photo && <img className="report-detail__photo" src={photo} alt={t("detail.photo")} />}
        {/* Suite 5, tâche 34 : la photo peut être analysée par une IA sur nos serveurs ; la Protection civile décide. */}
        {s.a_photo && analyseActive && <p className="report-detail__ia">{t("ap.citoyen")}</p>}

        <h4>{t("reports.timeline")}</h4>
        <ol className="report-timeline">
          {ETAPES.map((etape, index) => {
            const state = index < current ? "done" : index === current ? "current" : "pending";
            const date = dates[etape];
            return (
              <li key={etape} className={`report-timeline__item report-timeline__item--${state}`}>
                <span className="report-timeline__dot" aria-hidden="true" />
                <div>
                  <strong>{etape === "closed" && s.statut === "rejete" ? t("statut.rejete") : t(`reports.status.${etape}`)}</strong>
                  <span>{date ? formatDate(date) : state === "pending" ? t("reports.stepPending") : "—"}</span>
                </div>
              </li>
            );
          })}
        </ol>

        <div className="report-detail__actions">
          <button type="button" className="ui-btn ui-btn--secondary ui-btn--md" onClick={onClose}>
            {t("common.close")}
          </button>
          <Link to={SUBMIT_REPORT_PATH} className="ui-btn ui-btn--primary ui-btn--md">
            {t("reports.create")}
          </Link>
        </div>
      </div>
    </Modal>
  );
}

export default MySignalementsPage;
