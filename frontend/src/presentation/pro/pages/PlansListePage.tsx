// Suite 10, tâche 71 (revue IHM, demande de Zineddine du 19/12) : onglets « Plans réels » et « Plans d'exercice » de la
// partie « Plan ORSEC ». Une liste courte : les plans en cours d'abord (« Entrer » dans l'espace du plan), puis les plans
// terminés, repliés. Lecture seule : rien ne se décide ici. Le serveur ne renvoie que les plans lisibles par le compte.

import { useNavigate, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { useRafraichissement } from "../../../application/live";
import { usePlans, usePlansActifs } from "../../../application/orsec";
import { ongletSuivi } from "../../../domain/suiviPlan";
import { BoutonDeclencherPlan } from "../declencherPlan";
import { plansDeLEspace } from "../espacePlan";
import { LignePlan } from "../espacePlanContexte";
import { Empty, PageHead } from "../ui";
import { PlanDrawer, PlanList } from "./PlanConsolePage";

/** Plans terminés montrés (les plus récents d'abord, comme le serveur les renvoie). */
const TERMINES_MAX = 20;

export default function PlansListePage({ exercice }: { exercice: boolean }) {
  const { user } = useAuth();
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const actifs = usePlansActifs();
  const leves = usePlans("leve");
  useRafraichissement((actifs.data?.length ?? 0) > 0, actifs.reload);
  if (!user) return null;
  const nature = (p: { exercice: boolean }) => !!p.exercice === exercice;
  const enCours = (actifs.data ?? []).filter(nature);
  // Plans en cours où le compte a un espace (on y entre) ; les autres se lisent dans le tiroir.
  const avecEspace = plansDeLEspace(user, enCours);
  const enLecture = enCours.filter((p) => !avecEspace.includes(p));
  const termines = (leves.data ?? []).filter(nature);
  const focus = Number(params.get("id")) || null;
  const cle = exercice ? "exercice" : "reels";

  return (
    <div className="rc-page">
      <PageHead title={t(`pr.titre.${cle}`)} lead={t(`pr.lead.${cle}`)} />
      {/* 20/12 : « Plans réels » : le P/APC ou le wali (ou son représentant) peut déclencher un plan seul. */}
      {!exercice && <BoutonDeclencherPlan />}

      <section className="op-section">
        <h2 className="op-h2">{t("pr.enCours")}</h2>
        {actifs.error && <p className="pro-banner tone-danger is-compact">{actifs.error}</p>}
        {!actifs.data && !actifs.error && <p className="pro-sub" role="status">{t("s3.loading")}</p>}
        {actifs.data && enCours.length === 0 && <Empty>{t(`pr.aucun.${cle}`)}</Empty>}
        {avecEspace.length > 0 && (
          <div className="ep-lignes">
            {avecEspace.map((p) => (
              <LignePlan key={p.id} plan={p} />
            ))}
          </div>
        )}
        {/* Plan en cours sans espace pour ce compte : sa lecture dans la carte de situation (tiroir en lecture seule). */}
        {enLecture.length > 0 && <PlanList plans={enLecture} onOpen={(p) => navigate(`/pro/situation?plan=${p.id}`)} />}
      </section>

      {termines.length > 0 && (
        <section className="op-section">
          <details className="pro-plus">
            <summary>{t("pr.termines", { n: termines.length })}</summary>
            <PlanList plans={termines.slice(0, TERMINES_MAX)} onOpen={(p) => setParams({ id: String(p.id) })} />
          </details>
        </section>
      )}

      {/* Plan terminé : sa lecture (dates, motifs, main courante, points de situation), sans décision. */}
      {focus && <PlanDrawer id={focus} onglet={ongletSuivi(params.get("onglet"))} onClose={() => setParams({})} />}
    </div>
  );
}
