// Points de situation au niveau supérieur (OC-13 C5, D41) : écran des autorités.
// - le wali : points reçus des plans communaux de sa wilaya, et points envoyés en son nom au ministre (plan de wilaya) ;
// - le ministre : points reçus des plans de wilaya ;
// - le président de l'APC : points envoyés en son nom au wali.
// Les points sont regroupés par plan, du plus récent au plus ancien ; le détail (?point=, lien des notifications)
// montre les chiffres, la carte des territoires qui ont rendu compte, les besoins et le document à télécharger.
// Rien à saisir ici : l'envoi d'un point de plus se fait depuis le suivi du plan (onglet « Niveau supérieur »).

import { useState } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { usePointsSuperieurs } from "../../../application/pointsSuperieurs";
import { filtresPour, type FiltrePoints, type PointSuperieur } from "../../../domain/pointsSuperieurs";
import { formatDateTime } from "../../format";
import { ListePointsSuperieurs, PointSuperieurDrawer } from "../pointsSuperieurs";
import { ErreurChargement } from "../suiviPlan";
import { Badge, Chips, Empty, PageHead } from "../ui";
import "../suivi.css";

/** Points regroupés par plan, dans l'ordre du point le plus récent de chaque plan. */
function parPlan(points: PointSuperieur[]): { planId: number; points: PointSuperieur[] }[] {
  const groupes = new Map<number, PointSuperieur[]>();
  for (const p of points) groupes.set(p.plan.id, [...(groupes.get(p.plan.id) ?? []), p]);
  return [...groupes.entries()].map(([planId, liste]) => ({ planId, points: liste }));
}

export default function PointsSuperieursPage() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const filtres = user ? filtresPour(user) : (["recus"] as FiltrePoints[]);
  const [filtre, setFiltre] = useState<FiltrePoints>(filtres[0]);
  const points = usePointsSuperieurs(filtre);
  const id = Number(params.get("point")) || null;
  const liste = points.data ?? [];

  return (
    <div className="rc-page">
      <PageHead title={t("psup.title")} lead={t("psup.lead")} leadPlus={<p>{t("psup.leadPlus")}</p>} />
      {filtres.length > 1 && (
        <Chips<FiltrePoints>
          label={t("psup.filter")}
          value={filtre}
          onChange={setFiltre}
          options={filtres.map((f) => ({ value: f, label: t(`psup.filtre.${f}`) }))}
        />
      )}
      {points.error && <ErreurChargement message={points.error} onReload={points.reload} />}
      {!points.data && !points.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {points.data && liste.length === 0 && <Empty>{t(`psup.empty.${filtre}`)}</Empty>}
      {parPlan(liste).map((g) => {
        const plan = g.points[0].plan;
        return (
          <section key={g.planId} className="suivi-plan" aria-label={plan.libelle}>
            <h3 className="op-h3">
              {plan.reference} · {plan.libelle}{" "}
              {plan.exercice && <Badge tone="info">{t("psup.exercise")}</Badge>}{" "}
              {!plan.actif && <Badge tone="neutral">{t("psup.planLeve")}</Badge>}
            </h3>
            <p className="pro-sub">{t("psup.byPlan", { n: g.points.length, date: formatDateTime(g.points[0].cree_le, lang) })}</p>
            <ListePointsSuperieurs points={g.points} onOpen={(n) => setParams({ point: String(n) })} avecPlan={false} />
          </section>
        );
      })}
      <p className="pro-sub">{t("psup.noNames")}</p>
      {id && <PointSuperieurDrawer key={id} id={id} onClose={() => setParams({})} />}
    </div>
  );
}
