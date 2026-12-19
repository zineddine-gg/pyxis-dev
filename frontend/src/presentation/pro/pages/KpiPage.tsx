// Tableau de bord des indicateurs clés (KPI) de la chaîne ORSEC.

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useI18n } from "../../../application/i18n";
import { periodeGlissee, useKpi, type KpiFiltres, type KpiGravite } from "../../../application/kpi";
import { useRafraichissement } from "../../../application/live";
import { useReferentiel, useTerritoires } from "../../../application/orsec";
import { BilanFeux } from "../bilanFeux";
import { btn, useSpace } from "../space";
import { Chips, Empty, Field, Kpi, KpiRow, PageHead, Panel, type Tone } from "../ui";

type Granularite = "heure" | "jour" | "semaine";
type Traducteur = (key: string, vars?: Record<string, string | number>) => string;

/** Valeurs de filtre conservées en texte : la chaîne vide signifie « tous ». */
type Brouillon = {
  debut: string;
  fin: string;
  granularite: Granularite;
  commune_id: string;
  type_code: string;
  evenement: string;
  type_moyen: string;
};

const TYPES_MOYEN = ["vehicule", "engin", "materiel", "equipe", "medical"] as const;

const GRANULARITES: { value: Granularite; label: string }[] = [
  { value: "heure", label: "kpi.granularite_heure" },
  { value: "jour", label: "kpi.granularite_jour" },
  { value: "semaine", label: "kpi.granularite_semaine" },
];

/** Date locale au format ISO court (AAAA-MM-JJ), sans décalage horaire. */
function isoLocal(date: Date): string {
  const annee = date.getFullYear();
  const mois = String(date.getMonth() + 1).padStart(2, "0");
  const jour = String(date.getDate()).padStart(2, "0");
  return `${annee}-${mois}-${jour}`;
}

function periodeParDefaut(): { debut: string; fin: string } {
  const fin = new Date();
  const debut = new Date(fin.getTime());
  debut.setDate(debut.getDate() - 6);
  return { debut: isoLocal(debut), fin: isoLocal(fin) };
}

function libelleGravite(gravite: number | null, t: Traducteur): string {
  if (gravite === 1) return t("kpi.gravite_faible");
  if (gravite === 2) return t("kpi.gravite_moderee");
  if (gravite === 3) return t("kpi.gravite_grave");
  if (gravite === 4) return t("kpi.gravite_critique");
  return t("kpi.gravite_non_qualifie");
}

/** Libellé traduit d'un type de moyen, avec repli sur le code reçu. */
function libelleMoyen(type: string, t: Traducteur): string {
  const cle = `kpi.moyen_${type}`;
  const libelle = t(cle);
  return libelle === cle ? type : libelle;
}

/** Libellé court d'une période pour l'axe horizontal. */
function labelPeriode(periode: string, granularite: Granularite): string {
  if (granularite === "heure") {
    const heure = periode.slice(11, 13);
    return heure ? `${heure}h` : periode;
  }
  if (granularite === "semaine") {
    return periode.replace(/^\d{4}-/, "");
  }
  const [, mois, jour] = periode.split("-");
  return mois && jour ? `${jour}/${mois}` : periode;
}

/** Courbe simple, tracée en SVG : pas de dépendance externe. */
function Courbe({
  points,
  granularite,
  vide,
  titre,
}: {
  points: { periode: string; total: number }[];
  granularite: Granularite;
  vide: string;
  /** Suite 10 (lot C, P2) : nom du graphique pour un lecteur d'écran. */
  titre: string;
}) {
  if (points.length === 0) return <Empty>{vide}</Empty>;

  const largeur = 760;
  const hauteur = 240;
  const marge = { haut: 18, droite: 18, bas: 30, gauche: 42 };
  const interneL = largeur - marge.gauche - marge.droite;
  const interneH = hauteur - marge.haut - marge.bas;
  const max = Math.max(1, ...points.map((point) => point.total));
  const x = (index: number) =>
    marge.gauche + (points.length === 1 ? interneL / 2 : (index / (points.length - 1)) * interneL);
  const y = (valeur: number) => marge.haut + interneH - (valeur / max) * interneH;
  const trace = points
    .map((point, index) => `${index === 0 ? "M" : "L"} ${x(index).toFixed(1)} ${y(point.total).toFixed(1)}`)
    .join(" ");
  const pasEtiquette = Math.max(1, Math.ceil(points.length / 8));

  return (
    <svg
      viewBox={`0 0 ${largeur} ${hauteur}`}
      role="img"
      aria-label={titre}
      style={{ width: "100%", height: "auto", overflow: "visible" }}
    >
      {[0, 0.25, 0.5, 0.75, 1].map((part) => {
        const yy = marge.haut + interneH - part * interneH;
        return (
          <g key={part}>
            <line
              x1={marge.gauche}
              x2={largeur - marge.droite}
              y1={yy}
              y2={yy}
              stroke="var(--color-border)"
              strokeOpacity={0.45}
            />
            <text
              x={marge.gauche - 8}
              y={yy + 4}
              textAnchor="end"
              fontSize={11}
              fill="var(--color-text-muted)"
            >
              {Math.round(max * part)}
            </text>
          </g>
        );
      })}

      <path d={trace} fill="none" stroke="var(--color-primary)" strokeWidth={2.5} strokeLinejoin="round" />

      {points.map((point, index) => (
        <g key={`${point.periode}-${index}`}>
          <circle cx={x(index)} cy={y(point.total)} r={4} fill="var(--color-primary)">
            <title>{`${point.periode} · ${point.total}`}</title>
          </circle>
          {(index % pasEtiquette === 0 || index === points.length - 1) && (
            <text
              x={x(index)}
              y={hauteur - 8}
              textAnchor="middle"
              fontSize={11}
              fill="var(--color-text-muted)"
            >
              {labelPeriode(point.periode, granularite)}
            </text>
          )}
        </g>
      ))}
    </svg>
  );
}

/** Barres groupées (confirmés / rejetés) par période. */
function BarresDecisions({
  points,
  granularite,
  labels,
  vide,
  titre,
}: {
  points: { periode: string; confirmes: number; rejetees: number }[];
  granularite: Granularite;
  labels: [string, string];
  vide: string;
  titre: string;
}) {
  if (points.length === 0) return <Empty>{vide}</Empty>;

  const largeur = 760;
  const hauteur = 220;
  const marge = { haut: 16, droite: 18, bas: 30, gauche: 42 };
  const interneL = largeur - marge.gauche - marge.droite;
  const interneH = hauteur - marge.haut - marge.bas;
  const max = Math.max(1, ...points.flatMap((point) => [point.confirmes, point.rejetees]));
  const groupe = interneL / Math.max(points.length, 1);
  const largeurBarre = Math.max(4, Math.min(18, groupe / 3));
  const pasEtiquette = Math.max(1, Math.ceil(points.length / 8));
  const echelle = (valeur: number) => (valeur / max) * interneH;

  return (
    <div>
      <svg
        viewBox={`0 0 ${largeur} ${hauteur}`}
        role="img"
        aria-label={`${titre} : ${labels[0]} ${points.reduce((n, p) => n + p.confirmes, 0)} · ${labels[1]} ${points.reduce((n, p) => n + p.rejetees, 0)}`}
        style={{ width: "100%", height: "auto", overflow: "visible" }}
      >
        {[0, 0.5, 1].map((part) => {
          const yy = marge.haut + interneH - part * interneH;
          return (
            <g key={part}>
              <line
                x1={marge.gauche}
                x2={largeur - marge.droite}
                y1={yy}
                y2={yy}
                stroke="var(--color-border)"
                strokeOpacity={0.45}
              />
              <text
                x={marge.gauche - 8}
                y={yy + 4}
                textAnchor="end"
                fontSize={11}
                fill="var(--color-text-muted)"
              >
                {Math.round(max * part)}
              </text>
            </g>
          );
        })}

        {points.map((point, index) => {
          const centre = marge.gauche + groupe * index + groupe / 2;
          const base = marge.haut + interneH;
          return (
            <g key={`${point.periode}-${index}`}>
              <rect
                x={centre - largeurBarre - 2}
                y={base - echelle(point.confirmes)}
                width={largeurBarre}
                height={echelle(point.confirmes)}
                fill="var(--color-success)"
                rx={2}
              >
                <title>{`${labels[0]} · ${point.confirmes}`}</title>
              </rect>
              <rect
                x={centre + 2}
                y={base - echelle(point.rejetees)}
                width={largeurBarre}
                height={echelle(point.rejetees)}
                fill="var(--color-danger)"
                rx={2}
              >
                <title>{`${labels[1]} · ${point.rejetees}`}</title>
              </rect>
              {(index % pasEtiquette === 0 || index === points.length - 1) && (
                <text
                  x={centre}
                  y={hauteur - 8}
                  textAnchor="middle"
                  fontSize={11}
                  fill="var(--color-text-muted)"
                >
                  {labelPeriode(point.periode, granularite)}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <p className="pro-sub" style={{ display: "flex", gap: 16, margin: "8px 0 0" }}>
        <span>
          <span style={{ color: "var(--color-success)" }}>■</span> {labels[0]}
        </span>
        <span>
          <span style={{ color: "var(--color-danger)" }}>■</span> {labels[1]}
        </span>
      </p>
    </div>
  );
}

/** Répartition par gravité sous forme de barres horizontales. */
function RepartitionGravite({ lignes, t }: { lignes: KpiGravite[]; t: Traducteur }) {
  const maximum = Math.max(1, ...lignes.map((ligne) => ligne.total));
  return (
    <div style={{ display: "grid", gap: 12 }}>
      {lignes.map((ligne) => (
        <div key={String(ligne.gravite)} style={{ display: "grid", gap: 4 }}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
            <span>{libelleGravite(ligne.gravite, t)}</span>
            <span style={{ color: "var(--color-text-muted)" }}>
              {ligne.total.toLocaleString()} · {t("kpi.percent", { pourcentage: ligne.pourcentage })}
            </span>
          </div>
          <div
            style={{
              height: 8,
              borderRadius: 999,
              overflow: "hidden",
              background: "var(--color-border)",
            }}
          >
            <div
              style={{
                width: `${Math.round((ligne.total / maximum) * 100)}%`,
                height: "100%",
                background:
                  ligne.gravite === 4
                    ? "var(--color-danger)"
                    : ligne.gravite === 3
                      ? "var(--color-warning)"
                      : ligne.gravite === 2
                        ? "var(--color-navy)"
                        : ligne.gravite === 1
                          ? "var(--color-success)"
                          : "var(--color-text-muted)",
              }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

export default function KpiPage() {
  const { t } = useI18n();
  const space = useSpace();
  const [defaut] = useState(periodeParDefaut);
  const [brouillon, setBrouillon] = useState<Brouillon>({
    debut: defaut.debut,
    fin: defaut.fin,
    granularite: "jour",
    commune_id: "",
    type_code: "",
    evenement: "",
    type_moyen: "",
  });
  const [periode, setPeriode] = useState<Brouillon>(brouillon);

  const filtres: KpiFiltres = {
    commune_id: periode.commune_id ? Number(periode.commune_id) : null,
    type_code: periode.type_code || null,
    evenement: periode.evenement || null,
    type_moyen: periode.type_moyen || null,
  };

  const { etat: kpi, premierChargement, actualisation, error, reload } = useKpi(
    periode.debut,
    periode.fin,
    periode.granularite,
    filtres,
  );
  // Suite, tâche 10 : pendant une crise (plan réel ou exercice déclenché dans le périmètre du compte), les indicateurs
  // se rechargent d'eux-mêmes, à l'intervalle donné par le serveur ; onglet masqué : rien, mise à jour au retour.
  const crise = kpi.crise;
  const enCrise = kpi.crise.plans_actifs + kpi.crise.exercices_actifs > 0;
  useRafraichissement(enCrise, reload, crise.rafraichissement_secondes * 1000);
  // Suite 2, tâche 14 : pendant une crise, une période qui finit aujourd'hui glisse d'elle-même au changement de jour.
  const jourSuivi = useRef(defaut.fin);
  const periodeLue = useRef(periode);
  useEffect(() => {
    periodeLue.current = periode;
  }, [periode]);
  useEffect(() => {
    if (!enCrise) return;
    const id = window.setInterval(() => {
      const aujourdhui = isoLocal(new Date());
      const g = periodeGlissee(periodeLue.current.debut, periodeLue.current.fin, jourSuivi.current, aujourdhui);
      jourSuivi.current = aujourdhui;
      if (!g) return;
      setPeriode((p) => ({ ...p, ...g }));
      setBrouillon((b) => ({ ...b, ...g }));
    }, 60_000);
    return () => window.clearInterval(id);
  }, [enCrise]);
  const heureLecture = kpi.lu_le
    ? new Date(kpi.lu_le).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
    : "";

  const referentiel = useReferentiel();
  const communes = useTerritoires("commune");
  const typesCatastrophe = referentiel.data?.types ?? [];
  const listeCommunes = communes.data ?? [];
  const evenements = brouillon.type_code
    ? (typesCatastrophe.find((type) => type.code === brouillon.type_code)?.evenements ?? [])
    : typesCatastrophe
        .flatMap((type) => type.evenements)
        .filter(
          (evenement, index, liste) =>
            liste.findIndex((autre) => autre.code === evenement.code) === index,
        );

  const resume = kpi.resume;
  const moyens = kpi.moyens;
  const toneTaux = (taux: number): Tone =>
    taux >= 80 ? "success" : taux >= 50 ? "info" : "warning";

  const carte = (label: string, value: ReactNode, sub?: string, tone?: Tone) => (
    <Kpi label={label} value={value} sub={sub} tone={tone} />
  );

  return (
    <div className="rc-page">
      <PageHead
        title={t("kpi.title")}
        lead={t("kpi.lead")}
        leadPlus={<p className="pro-sub">{t("kpi.leadLong")}</p>}
      />

      <Panel title={t("kpi.filters")}>
        <form
          className="pro-form"
          onSubmit={(event) => {
            event.preventDefault();
            setPeriode(brouillon);
          }}
        >
          <Field label={t("kpi.periode_debut")}>
            <input
              className="pro-input"
              type="date"
              value={brouillon.debut}
              max={brouillon.fin}
              onChange={(event) => setBrouillon({ ...brouillon, debut: event.target.value })}
            />
          </Field>
          <Field label={t("kpi.periode_fin")}>
            <input
              className="pro-input"
              type="date"
              value={brouillon.fin}
              min={brouillon.debut}
              onChange={(event) => setBrouillon({ ...brouillon, fin: event.target.value })}
            />
          </Field>
          <div className="pro-field is-wide">
            <span className="pro-field__label">{t("kpi.granularite")}</span>
            <Chips<Granularite>
              label={t("kpi.granularite")}
              options={GRANULARITES.map((option) => ({ value: option.value, label: t(option.label) }))}
              value={brouillon.granularite}
              onChange={(value) => setBrouillon({ ...brouillon, granularite: value })}
            />
          </div>
          <Field label={t("kpi.commune")}>
            <select
              className="pro-input"
              value={brouillon.commune_id}
              onChange={(event) => setBrouillon({ ...brouillon, commune_id: event.target.value })}
            >
              <option value="">{t("kpi.commune_toutes")}</option>
              {listeCommunes.map((commune) => (
                <option key={commune.id} value={commune.id}>
                  {commune.nom}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t("kpi.type")}>
            <select
              className="pro-input"
              value={brouillon.type_code}
              onChange={(event) =>
                setBrouillon({ ...brouillon, type_code: event.target.value, evenement: "" })
              }
            >
              <option value="">{t("kpi.type_tous")}</option>
              {typesCatastrophe.map((type) => (
                <option key={type.code} value={type.code}>
                  {type.code} · {type.libelle}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t("kpi.evenement")}>
            <select
              className="pro-input"
              value={brouillon.evenement}
              onChange={(event) => setBrouillon({ ...brouillon, evenement: event.target.value })}
            >
              <option value="">{t("kpi.evenement_tous")}</option>
              {evenements.map((evenement) => (
                <option key={evenement.code} value={evenement.code}>
                  {evenement.libelle}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t("kpi.type_moyen")}>
            <select
              className="pro-input"
              value={brouillon.type_moyen}
              onChange={(event) => setBrouillon({ ...brouillon, type_moyen: event.target.value })}
            >
              <option value="">{t("kpi.type_moyen_tous")}</option>
              {TYPES_MOYEN.map((type) => (
                <option key={type} value={type}>
                  {libelleMoyen(type, t)}
                </option>
              ))}
            </select>
          </Field>
          <div className="pro-form__actions">
            <button type="submit" className={btn(space, "primary")}>
              {t("kpi.appliquer")}
            </button>
            <button
              type="button"
              className={btn(space, "soft")}
              onClick={() => {
                const valeurs: Brouillon = {
                  ...defaut,
                  granularite: "jour",
                  commune_id: "",
                  type_code: "",
                  evenement: "",
                  type_moyen: "",
                };
                setBrouillon(valeurs);
                setPeriode(valeurs);
              }}
            >
              {t("kpi.reset")}
            </button>
          </div>
        </form>
      </Panel>

      {(enCrise || heureLecture) && (
        <p className={`pro-banner ${enCrise ? "tone-info" : "tone-neutral"} is-compact`}>
          {enCrise &&
            (crise.plans_actifs > 0
              ? t("kpi.crise_actualisation", { n: crise.plans_actifs, secondes: crise.rafraichissement_secondes })
              : t("kpi.crise_exercice", { n: crise.exercices_actifs, secondes: crise.rafraichissement_secondes }))}{" "}
          {heureLecture && t("kpi.mis_a_jour", { heure: heureLecture })}{" "}
          {actualisation && t("kpi.actualisation_en_cours")}
        </p>
      )}

      {error && (
        <p className="pro-banner tone-danger is-compact">
          {t("kpi.error")} {error}{" "}
          <button type="button" className={btn(space, "soft", true)} onClick={reload}>
            {t("common.retry")}
          </button>
        </p>
      )}

      {!premierChargement && (
        <KpiRow>
          {carte(t("kpi.signalements_total"), resume.signalements_total.toLocaleString())}
          {carte(t("kpi.confirmes"), resume.signalements_confirmes.toLocaleString(), undefined, "success")}
          {carte(t("kpi.rejetes"), resume.signalements_rejetes.toLocaleString(), undefined, "danger")}
          {carte(
            t("kpi.non_verifies"),
            resume.signalements_non_verifies.toLocaleString(),
            undefined,
            "warning",
          )}
          {carte(t("kpi.interventions_actives"), resume.interventions_actives.toLocaleString(), undefined, "info")}
          {carte(t("kpi.modules_mobilises"), resume.modules_mobilises.toLocaleString())}
          {carte(
            t("kpi.temps_reponse_moyen"),
            t("kpi.min", { minutes: Math.round(resume.temps_reponse_moyen_minutes) }),
          )}
          {carte(
            t("kpi.taux_prise_charge"),
            t("kpi.percent", { pourcentage: resume.taux_prise_charge }),
            undefined,
            resume.taux_prise_charge >= 80
              ? "success"
              : resume.taux_prise_charge >= 50
                ? "info"
                : "warning",
          )}
        </KpiRow>
      )}

      {premierChargement ? (
        <Panel>
          <p className="pro-sub">{t("kpi.loading")}</p>
        </Panel>
      ) : (
        <>
          <Panel
            title={t("kpi.evolution_signalements")}
            action={
              <span className="pro-sub">
                {t("kpi.evolution_hint", { granularite: t(`kpi.granularite_${periode.granularite}`) })}
              </span>
            }
          >
            <Courbe
              points={kpi.series.signalements}
              granularite={periode.granularite}
              vide={t("kpi.no_data")}
              titre={t("kpi.evolution_signalements")}
            />
          </Panel>

          <Panel title={t("kpi.decisions")} action={<span className="pro-sub">{t("kpi.decisions_hint")}</span>}>
            <BarresDecisions
              points={kpi.series.decisions}
              granularite={periode.granularite}
              labels={[t("kpi.confirmes_legend"), t("kpi.rejetees_legend")]}
              vide={t("kpi.no_data")}
              titre={t("kpi.decisions")}
            />
          </Panel>

          <Panel
            title={t("kpi.repartition_gravite")}
            action={<span className="pro-sub">{t("kpi.repartition_hint")}</span>}
          >
            <RepartitionGravite lignes={kpi.repartition_gravite} t={t} />
          </Panel>

          <Panel title={t("kpi.temps_reponse")} action={<span className="pro-sub">{t("kpi.temps_reponse_hint")}</span>}>
            <Courbe
              points={kpi.series.temps_reponse.map((point) => ({
                periode: point.periode,
                total: Math.round(point.moyenne_minutes),
              }))}
              granularite={periode.granularite}
              vide={t("kpi.no_data")}
              titre={t("kpi.temps_reponse")}
            />
          </Panel>

          <Panel title={t("kpi.modules_title")} action={<span className="pro-sub">{t("kpi.modules_hint")}</span>}>
            {kpi.modules.length === 0 ? (
              <Empty>{t("kpi.no_modules")}</Empty>
            ) : (
              <div className={`${space}-table-wrap`}>
                <table className={`${space}-table`}>
                  <thead>
                    <tr>
                      <th>{t("kpi.module")}</th>
                      <th>{t("kpi.signalements")}</th>
                      <th>{t("kpi.interventions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {kpi.modules.map((module) => (
                      <tr key={module.module_id}>
                        <td>
                          <strong>{module.module_nom}</strong>
                        </td>
                        <td>{module.signalements.toLocaleString()}</td>
                        <td>{module.interventions.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel
            title={t("kpi.moyens_title")}
            action={<span className="pro-sub">{t("kpi.moyens_hint")}</span>}
          >
            <KpiRow>
              {carte(t("kpi.moyens_total"), moyens.total.toLocaleString())}
              {carte(
                t("kpi.moyens_disponibles"),
                moyens.disponibles.toLocaleString(),
                undefined,
                "success",
              )}
              {carte(t("kpi.moyens_engages"), moyens.engages.toLocaleString(), undefined, "warning")}
              {carte(
                t("kpi.moyens_indisponibles"),
                moyens.indisponibles.toLocaleString(),
                undefined,
                "danger",
              )}
              {carte(
                t("kpi.moyens_taux"),
                t("kpi.percent", { pourcentage: moyens.taux_disponibilite }),
                undefined,
                toneTaux(moyens.taux_disponibilite),
              )}
            </KpiRow>

            {moyens.total === 0 ? (
              <Empty>{t("kpi.moyens_no_data")}</Empty>
            ) : (
              <>
                <h3 className="pro-h3">{t("kpi.moyens_par_type")}</h3>
                <div className={`${space}-table-wrap`}>
                  <table className={`${space}-table`}>
                    <thead>
                      <tr>
                        <th>{t("kpi.moyens_type")}</th>
                        <th>{t("kpi.moyens_total")}</th>
                        <th>{t("kpi.moyens_disponibles")}</th>
                        <th>{t("kpi.moyens_engages")}</th>
                        <th>{t("kpi.moyens_indisponibles")}</th>
                        <th>{t("kpi.moyens_taux")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {moyens.par_type.map((ligne) => (
                        <tr key={ligne.type}>
                          <td>
                            <strong>{libelleMoyen(ligne.type, t)}</strong>
                          </td>
                          <td>{ligne.total.toLocaleString()}</td>
                          <td>{ligne.disponibles.toLocaleString()}</td>
                          <td>{ligne.engages.toLocaleString()}</td>
                          <td>{ligne.indisponibles.toLocaleString()}</td>
                          <td>{t("kpi.percent", { pourcentage: ligne.taux_disponibilite })}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <h3 className="pro-h3">{t("kpi.moyens_par_module")}</h3>
                <div className={`${space}-table-wrap`}>
                  <table className={`${space}-table`}>
                    <thead>
                      <tr>
                        <th>{t("kpi.module")}</th>
                        <th>{t("kpi.moyens_total")}</th>
                        <th>{t("kpi.moyens_disponibles")}</th>
                        <th>{t("kpi.moyens_engages")}</th>
                        <th>{t("kpi.moyens_indisponibles")}</th>
                        <th>{t("kpi.moyens_taux")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {moyens.par_module.map((ligne) => (
                        <tr key={`${ligne.module_id}-${ligne.module_nom}`}>
                          <td>
                            <strong>{ligne.module_nom}</strong>
                          </td>
                          <td>{ligne.total.toLocaleString()}</td>
                          <td>{ligne.disponibles.toLocaleString()}</td>
                          <td>{ligne.engages.toLocaleString()}</td>
                          <td>{ligne.indisponibles.toLocaleString()}</td>
                          <td>{t("kpi.percent", { pourcentage: ligne.taux_disponibilite })}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </Panel>
        </>
      )}
      {/* 17/12 : bilan feux de forêts 2024-2025 de la DPC de Béjaïa (sorti du plan inondation), replié. */}
      <BilanFeux />
    </div>
  );
}
