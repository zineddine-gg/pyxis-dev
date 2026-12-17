// Bilan feux de forêts 2024-2025 de la DPC de Béjaïa (référentiel du plan d'intervention de la Protection civile,
// documents fournis). Sorti du plan inondation (17/12) : il s'ouvre dans l'espace d'un plan « Feux de forêts » et, hors
// plan, dans Rapports > KPI. Bloc replié par défaut ; rien n'est affiché si le serveur refuse le référentiel.

import { useI18n } from "../../application/i18n";
import { useReferentielInondation } from "../../application/sprint3";
import { hectaresDuMois } from "../../domain/inondation";
import { useSpace } from "./space";
import { Kpi, KpiRow } from "./ui";

/** `ouvert` : bloc déplié d'office (vue dédiée de l'espace du plan). */
export function BilanFeux({ ouvert = false }: { ouvert?: boolean }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const ref = useReferentielInondation();
  const b = ref.data?.bilan_feux;
  if (!b) return null;
  const nb = (v: number) => v.toLocaleString(lang === "ar" ? "ar-DZ" : "fr-FR", { maximumFractionDigits: 1 });
  return (
    <section className="op-section">
      <details className="pro-plus" open={ouvert}>
        <summary>{t("pi.bilan")}</summary>
        <p className="pro-sub">{t("pi.bilanLead")}</p>
        {b.annees.map((a) => (
          <div key={a.annee}>
            <h3 className="op-h3">
              {a.annee} <small className="pro-sub">({a.periode})</small>
            </h3>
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
                  <th>{t("pi.m.mois")}</th>
                  <th>{t("pi.k.feux")}</th>
                  <th>{t("pi.m.interventions")}</th>
                  <th>{t("pi.m.forets")}</th>
                  <th>{t("pi.m.maquis")}</th>
                  <th>{t("pi.m.broussailles")}</th>
                  <th>{t("pi.m.total")}</th>
                </tr>
              </thead>
              <tbody>
                {b.mois_2024.map((m) => (
                  <tr key={m.mois}>
                    <td>{m.mois} 2024</td>
                    <td>{m.feux}</td>
                    <td>{m.interventions}</td>
                    <td>{nb(m.forets)}</td>
                    <td>{nb(m.maquis)}</td>
                    <td>{nb(m.broussailles)}</td>
                    <td>{nb(hectaresDuMois(m))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="pro-sub">
            {t("pi.pertes", {
              fumee: b.pertes_2024.intoxications_fumee,
              maisons: b.pertes_2024.habitations_touchees,
              foin: nb(b.pertes_2024.bottes_foin),
              arbres: nb(b.natures_2024.arbres_fruitiers),
            })}
          </p>
        </details>
        {ref.data && <p className="pro-sub pi-source">{t("pi.source")} : {ref.data.source}.</p>}
      </details>
    </section>
  );
}
