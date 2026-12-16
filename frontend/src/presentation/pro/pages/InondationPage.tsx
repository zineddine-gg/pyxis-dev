// Plan d'intervention « Inondation » 2024-2025 de la DPC de Béjaïa : démarches des modules (fiche 03-01) pendant
// un plan « Inondations », cochées par le PCF (alertes, PCF) et le PCO (au PCO) de chaque module ; texte du plan
// (déclencheurs, phases, fiches des 9 modules engagés), sites d'hébergement (fiche 09-03), bilan feux 2024-2025.
// Pour alléger l'écran : son propre module d'abord, les autres repliés ; les documents de référence (texte du plan,
// sites, bilan feux) sont des blocs fermés par défaut.

import { useState, type ReactNode } from "react";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n, type Lang } from "../../../application/i18n";
import { inondationActions, usePlansInondation, useReferentielInondation, useSuiviInondation } from "../../../application/sprint3";
import { errorMessage } from "../../../application/useAsync";
import { hectaresDuMois, type ModuleRef, type ModuleSuivi, type ReferentielInondation } from "../../../domain/inondation";
import { formatDateTime } from "../../format";
import { useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Empty, Field, Kpi, KpiRow, Meter, PageHead, type Tone } from "../ui";

const ROLE_TONE: Record<string, Tone> = { directeur_module: "role", responsable_module: "info" };

export default function InondationPage() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const space = useSpace();
  const ref = useReferentielInondation();
  const plans = usePlansInondation();
  const [choisi, setChoisi] = useState<number | null>(null);
  const liste = plans.data ?? [];
  const planId = choisi ?? liste[0]?.id ?? null;
  const r = ref.data;

  return (
    <div className={space === "ad" ? "ad-page" : "rc-page"}>
      <PageHead title={t("pi.title")} lead={t("pi.leadShort")} />
      <details className="pro-plus">
        <summary>{t("ux3.moreDetails")}</summary>
        <p className="pro-sub">{t("pi.lead")}</p>
      </details>
      {(ref.error || plans.error) && <p className="pro-banner tone-danger is-compact">{ref.error ?? plans.error}</p>}

      <section className="op-section">
        <h2 className="op-h2">{t("pi.suivi")}</h2>
        {plans.data && liste.length === 0 && <Empty>{t("pi.noPlan")}</Empty>}
        {liste.length > 1 && (
          <Field label={t("pi.plan")}>
            <select className="pro-input" value={planId ?? ""} onChange={(e) => setChoisi(Number(e.target.value))}>
              {liste.map((p) => <option key={p.id} value={p.id}>{p.reference} — {p.libelle}</option>)}
            </select>
          </Field>
        )}
        {planId !== null && <Suivi planId={planId} />}
      </section>

      {r && <PlanDpc r={r} moduleNumero={user?.module_numero ?? null} />}
      {r && <Sites r={r} communeParDefaut={user?.territoire_nom ?? null} />}
      {r && <Bilan r={r} lang={lang} />}
      {r && <p className="pro-sub pi-source">{t("pi.source")} : {r.source}.</p>}
    </div>
  );
}

/** Section de référence repliée : le titre sert de résumé, le contenu s'ouvre au clic. */
function SectionRepliee({ titre, children }: { titre: string; children: ReactNode }) {
  return (
    <section className="op-section">
      <details className="pro-plus">
        <summary>{titre}</summary>
        {children}
      </details>
    </section>
  );
}

/** Démarches de la fiche 03-01 pour un plan : une case par action, cochée par le rôle que le plan désigne. */
function Suivi({ planId }: { planId: number }) {
  const { t, lang } = useI18n();
  const { fail } = useToast();
  const suivi = useSuiviInondation(planId);
  const [pending, setPending] = useState<string | null>(null);
  const s = suivi.data;
  if (!s) return suivi.error ? <p className="pro-banner tone-danger is-compact">{suivi.error}</p> : <p className="pro-sub">{t("s3.loading")}</p>;

  async function cocher(m: ModuleSuivi, code: string, fait: boolean) {
    if (!s) return;
    setPending(code);
    try {
      await inondationActions.cocher(s.plan_id, m.numero, code, fait);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(null);
    }
  }

  // Son propre module d'abord ; les autres modules sont repliés (l'autorité, sans module, les voit tous).
  const miens = s.modules.filter((m) => m.est_mon_module);
  const autres = s.modules.filter((m) => !m.est_mon_module);

  const ligne = (m: ModuleSuivi) => (
    <li key={m.numero} className={`pi-module${m.est_mon_module ? " is-mine" : ""}${m.mobilise ? "" : " is-off"}`}>
      <details open={m.est_mon_module}>
        <summary>
          <span className="pi-module__name">
            <strong>{t("s3.module", { n: m.numero })}</strong> {m.nom} <small>({t("pi.fiche", { n: m.fiche })})</small>
          </span>
          <span className="pi-module__state">
            {m.est_mon_module && <Badge tone="role">{t("pi.mine")}</Badge>}
            {!m.mobilise && <Badge tone="neutral">{t("pi.notMobilised")}</Badge>}
          </span>
          <Meter value={m.faites} max={m.total} tone={m.faites === m.total ? "success" : "info"} label={`${m.faites}/${m.total}`} />
        </summary>
        {m.phases.map((p) => (
          <div key={p.code} className="pi-phase">
            <h4>{t(`pi.ph.${p.code}`)} <small>{p.faites}/{p.total}</small></h4>
            <ul className="pi-actions">
              {p.actions.map((a) => (
                <li key={a.code} className={a.fait ? "is-done" : ""}>
                  {p.peut_cocher ? (
                    <label>
                      <input type="checkbox" checked={a.fait} disabled={pending === a.code}
                        onChange={(e) => void cocher(m, a.code, e.target.checked)} />
                      <span>{a.libelle}</span>
                    </label>
                  ) : (
                    <span><span aria-hidden="true">{a.fait ? "☑" : "☐"}</span> {a.libelle}</span>
                  )}
                  {a.fait && a.fait_par && (
                    <small className="pro-sub">{t("s3.by", { who: a.fait_par })}{a.fait_le ? ` · ${formatDateTime(a.fait_le, lang)}` : ""}</small>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </details>
    </li>
  );

  return (
    <div className="pi-suivi">
      <p>
        <strong>{s.reference}</strong> · {s.libelle} · {formatDateTime(s.declenche_le, lang)}{" "}
        <Badge tone={s.actif ? "danger" : "neutral"}>{s.actif ? t(`pi.phase.${s.phase}`) : t("pi.lifted")}</Badge>
        {s.exercice && <> <Badge tone="warning">{t("s3.exercise")}</Badge></>}
      </p>
      {miens.length > 0 ? (
        <>
          <ul className="pi-modules">{miens.map(ligne)}</ul>
          {autres.length > 0 && (
            <details className="pro-plus">
              <summary>{t("pi.otherModules", { n: autres.length })}</summary>
              <ul className="pi-modules">{autres.map(ligne)}</ul>
            </details>
          )}
        </>
      ) : (
        <ul className="pi-modules">{autres.map(ligne)}</ul>
      )}
    </div>
  );
}

function PlanDpc({ r, moduleNumero }: { r: ReferentielInondation; moduleNumero: number | null }) {
  const { t, lang } = useI18n();
  const mien = r.modules.find((m) => m.numero === moduleNumero) ?? null;
  const autres = r.modules.filter((m) => m !== mien);
  return (
    <SectionRepliee titre={t("pi.plan.title")}>
      <p className="pro-sub">{t("pi.plan.lead")}</p>
      <details className="pi-box">
        <summary>{t("pi.triggers")}</summary>
        <ul>{r.declencheurs.map((d) => <li key={d}>{d}</li>)}</ul>
      </details>
      {r.phases.map((p) => (
        <details key={p.code} className="pi-box">
          <summary>{p.titre} <Badge tone={ROLE_TONE[p.role] ?? "neutral"}>{lang === "ar" ? t(`s2a.role.${p.role}`) : p.role_libelle}</Badge> <small>p. {p.page}</small></summary>
          <p className="pro-sub">{p.consigne}</p>
          <ol>{p.actions.map((a) => <li key={a.code}>{a.libelle}</li>)}</ol>
          {p.suite && <p className="pro-sub">{p.suite}</p>}
        </details>
      ))}
      <h3 className="op-h3">{t("pi.modules")}</h3>
      {mien && <ModuleFiche m={mien} open mine />}
      {mien ? (
        autres.length > 0 && (
          <details className="pro-plus">
            <summary>{t("pi.otherModules", { n: autres.length })}</summary>
            {autres.map((m) => <ModuleFiche key={m.numero} m={m} />)}
          </details>
        )
      ) : (
        autres.map((m) => <ModuleFiche key={m.numero} m={m} />)
      )}
    </SectionRepliee>
  );
}

function ModuleFiche({ m, open = false, mine = false }: { m: ModuleRef; open?: boolean; mine?: boolean }) {
  const { t } = useI18n();
  return (
    <details className={`pi-box${mine ? " is-mine" : ""}`} open={open}>
      <summary>
        <strong>{t("s3.module", { n: m.numero })}</strong> {m.nom} <small>{t("pi.fiche", { n: m.fiche })}</small>
        {mine && <> <Badge tone="role">{t("pi.mine")}</Badge></>}
      </summary>
      <p className="pro-sub">{t("pi.authority")} : {m.autorite}. {t("pi.team")} : {m.equipe}.</p>
      <ul>{m.missions.map((x) => <li key={x}>{x}</li>)}</ul>
      {m.unites.length > 0 && <><h4>{m.unites_titre}</h4><p>{m.unites.join(" · ")}</p></>}
      {m.moyens.length > 0 && <><h4>{m.moyens_titre}</h4><ul>{m.moyens.map((x) => <li key={x}>{x}</li>)}</ul></>}
    </details>
  );
}

function Sites({ r, communeParDefaut }: { r: ReferentielInondation; communeParDefaut: string | null }) {
  const { t } = useI18n();
  const communes = [...new Set(r.sites.map((s) => s.commune))].sort((a, b) => a.localeCompare(b));
  const [commune, setCommune] = useState(communeParDefaut && communes.includes(communeParDefaut) ? communeParDefaut : "toutes");
  const rows = r.sites.filter((s) => commune === "toutes" || s.commune === commune);
  return (
    <SectionRepliee titre={t("pi.sites")}>
      <p className="pro-sub">{t("pi.sitesLead")}</p>
      <Field label={t("pi.commune")}>
        <select className="pro-input" value={commune} onChange={(e) => setCommune(e.target.value)}>
          <option value="toutes">{t("pi.allCommunes", { n: communes.length })}</option>
          {communes.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </Field>
      <ul className="pi-sites">
        {rows.map((s) => (
          <li key={`${s.secteur}-${s.commune}`}>
            <strong>{s.commune}</strong> <small className="pro-sub">{t("pi.sector", { s: s.secteur })}</small>
            <span>{s.sites.join(" · ")}</span>
          </li>
        ))}
      </ul>
    </SectionRepliee>
  );
}

function Bilan({ r, lang }: { r: ReferentielInondation; lang: Lang }) {
  const { t } = useI18n();
  const space = useSpace();
  const b = r.bilan_feux;
  const nb = (v: number) => v.toLocaleString(lang === "ar" ? "ar-DZ" : "fr-FR", { maximumFractionDigits: 1 });
  return (
    <SectionRepliee titre={t("pi.bilan")}>
      <p className="pro-sub">{t("pi.bilanLead")}</p>
      {b.annees.map((a) => (
        <div key={a.annee}>
          <h3 className="op-h3">{a.annee} <small className="pro-sub">({a.periode})</small></h3>
          <KpiRow>
            <Kpi label={t("pi.k.feux")} value={nb(a.feux)} tone="danger" />
            <Kpi label={t("pi.k.ha")} value={nb(a.hectares)} sub={t("pi.k.haSub")} tone="warning" />
            <Kpi label={t("pi.k.importants")} value={nb(a.importants)} sub={b.note} tone="neutral" />
          </KpiRow>
        </div>
      ))}
      <details className="pro-plus">
        <summary>{t("pi.byMonth")}</summary>
        <div className={`${space}-table-wrap`}>
          <table className={`${space}-table pi-table`}>
            <thead>
              <tr>
                <th>{t("pi.m.mois")}</th><th>{t("pi.k.feux")}</th><th>{t("pi.m.interventions")}</th>
                <th>{t("pi.m.forets")}</th><th>{t("pi.m.maquis")}</th><th>{t("pi.m.broussailles")}</th><th>{t("pi.m.total")}</th>
              </tr>
            </thead>
            <tbody>
              {b.mois_2024.map((m) => (
                <tr key={m.mois}>
                  <td>{m.mois} 2024</td><td>{m.feux}</td><td>{m.interventions}</td>
                  <td>{nb(m.forets)}</td><td>{nb(m.maquis)}</td><td>{nb(m.broussailles)}</td><td>{nb(hectaresDuMois(m))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="pro-sub">
          {t("pi.pertes", {
            fumee: b.pertes_2024.intoxications_fumee, maisons: b.pertes_2024.habitations_touchees,
            foin: nb(b.pertes_2024.bottes_foin), arbres: nb(b.natures_2024.arbres_fruitiers),
          })}
        </p>
      </details>
    </SectionRepliee>
  );
}
