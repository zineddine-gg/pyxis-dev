// Tableau de situation du PCF (D38) : pour chaque module mobilisé par le plan, ses interventions, ses agents,
// ses renforts (avec leur ancienneté), ses missions, ses comptes rendus et son dernier bilan. Ouvert à l'autorité
// et au PCF des modules mobilisés. Pendant un plan actif, l'écran se rafraîchit toutes les 15 secondes (D44).
// Suite 11, tâche 88 (P2 de la revue IHM) : modules triés par urgence : d'abord hors de contrôle, puis renfort sans
// réponse depuis plus de 30 min, puis point de situation en retard ; les modules sans rien à signaler sont repliés
// sur une ligne, les modules libérés en bas.

import { useSearchParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import { libellePlan, nomType } from "../../../application/libelles";
import { useNomModule } from "../../../application/nomModule";
import { useRafraichissement } from "../../../application/live";
import { usePlansActifsSi, useTableauSituation } from "../../../application/orsec";
import {
  type EtatIntervention,
  type SituationModule,
  type TableauSituation,
} from "../../../domain/orsec";
import { formatDateTime } from "../../format";
import { PrioritesSecours } from "../PrioritesSecours";
import { ConseilsIA } from "../ConseilsIA";
import { Badge, Dl, Empty, Kpi, KpiRow, PageHead, type Tone } from "../ui";

const TONE_INTERVENTION: Record<EtatIntervention, Tone> = {
  en_cours: "info",
  maitrisee: "success",
  hors_controle: "danger",
  terminee: "neutral",
};

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

/** Ancienneté d'un renfort, calculée depuis sa date de création. */
function anciennete(t: Traduire, iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000));
  if (minutes < 60) return t("tsit.ilYaMin", { n: minutes });
  const heures = Math.round(minutes / 60);
  if (heures < 24) return t("tsit.ilYaH", { n: heures });
  return t("tsit.ilYaJ", { n: Math.round(heures / 24) });
}

/** Suite 11, tâche 88 : seuil d'un renfort sans réponse (décision du chef de projet du 19/12). */
const RENFORT_EN_ATTENTE_MS = 30 * 60_000;

type Urgence = "hors_controle" | "renfort" | "point" | null;

function urgenceDe(m: SituationModule, maintenant: number): Urgence {
  if (!m.mobilise) return null;
  if (m.interventions.some((i) => i.etat === "hors_controle")) return "hors_controle";
  if (m.renforts.some((r) => (r.etat === "a_valider" || r.etat === "envoyee") && maintenant - new Date(r.cree_le).getTime() > RENFORT_EN_ATTENTE_MS))
    return "renfort";
  if (m.point_en_retard) return "point";
  return null;
}

const RANG: Record<NonNullable<Urgence>, number> = { hors_controle: 0, renfort: 1, point: 2 };

/** Ordre d'affichage : urgences (dans l'ordre ci-dessus), puis modules sans rien à signaler, puis modules libérés ;
 *  à rang égal, l'ordre des numéros. */
function trierParUrgence(modules: SituationModule[], maintenant: number): { module: SituationModule; urgence: Urgence }[] {
  const rang = (m: SituationModule, u: Urgence) => (!m.mobilise ? 4 : u ? RANG[u] : 3);
  return modules
    .map((m) => ({ module: m, urgence: urgenceDe(m, maintenant) }))
    .sort((a, b) => rang(a.module, a.urgence) - rang(b.module, b.urgence) || a.module.numero - b.module.numero);
}

/** `planId` : tableau d'un plan fixé (espace du plan, 17/12) : ni liste des plans, ni « Changer de plan ». */
export default function TableauSituationPage({ planId: planFixe }: { planId?: number } = {}) {
  const { t, lang } = useI18n();
  const nomModule = useNomModule();
  const [params, setParams] = useSearchParams();
  const planId = planFixe ?? (Number(params.get("id")) || null);
  const board = useTableauSituation(planId);
  // Plan fixé (espace du plan) : la liste des plans actifs ne sert pas, elle n'est pas lue.
  const plans = usePlansActifsSi(planFixe === undefined);
  // D44 : tant que le plan est actif (et l'onglet visible), le tableau est relu toutes les 15 s.
  useRafraichissement(board.data?.etat === "declenche", board.reload);

  if (!planId) {
    return (
      <div className="rc-page">
        <PageHead title={t("tsit.titre")} lead={t("tsit.lead")} leadPlus={t("tsit.leadPlus")} />
        {/* Suite 4, tâche 28 : ordre de priorité de la loi 24-04, art. 68 (aide, ne bloque rien). */}
        <PrioritesSecours />
        <section className="op-section">
          <h2 className="op-h2">{t("tsit.plansActifs")}</h2>
          {plans.error && <p className="pro-banner tone-danger is-compact">{plans.error}</p>}
          {plans.data?.length ? (
            <ul className="op-list">
              {plans.data.map((p) => (
                <li key={p.id}>
                  <button type="button" className="op-row grav-4" onClick={() => setParams({ id: String(p.id) })}>
                    <span className="op-row__main">
                      <span className="op-row__ref">
                        {p.reference}
                        {p.exercice && t("tsit.exercice")}
                      </span>
                      <strong>{libellePlan(t, lang, p)}</strong>
                      <span className="op-row__desc">{nomType(t, lang, p.type.code, p.type.libelle)}</span>
                    </span>
                    <span className="op-row__side">
                      <Badge tone="danger">{t(`dom.phase.${p.phase}`)}</Badge>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>{t("tsit.aucunPlan")}</Empty>
          )}
        </section>
      </div>
    );
  }

  return (
    <div className="rc-page">
      <PageHead title={t("tsit.titre")} lead={t("tsit.leadPlan")} />
      <PrioritesSecours />
      {board.error && <p className="pro-banner tone-danger is-compact">{board.error}</p>}
      {board.data && (
        <>
          <PlanHead board={board.data} onBack={planFixe ? undefined : () => setParams({})} />
          {/* Suite 6, tâche 44 : conseils de l'IA (aide à la décision). */}
          {planId !== null && (
            <ConseilsIA
              key={`cia-${planId}`}
              planId={planId}
              exercice={board.data.exercice}
              cas={board.data.etat === "declenche" ? ["point_situation", "oublis"] : ["apres_levee"]}
            />
          )}
          {board.data.modules.length === 0 && <Empty>{t("tsit.aucunModule")}</Empty>}
          {trierParUrgence(board.data.modules, new Date(board.data.genere_le).getTime()).map(({ module, urgence }) =>
            urgence ? (
              <ModuleBoard key={module.numero} module={module} urgence={urgence} />
            ) : (
              // Rien à signaler, ou module libéré : une ligne, le détail s'ouvre au clic.
              <details key={module.numero} className={`pro-plus tsit-replie${module.mobilise ? "" : " is-closed"}`}>
                <summary>
                  M{module.numero} · {nomModule(module.numero, module.nom)} —{" "}
                  {t(module.mobilise ? "s11.tsit.rien" : "tsit.libere")}
                </summary>
                <ModuleBoard module={module} urgence={null} />
              </details>
            ),
          )}
        </>
      )}
    </div>
  );
}

function PlanHead({ board, onBack }: { board: TableauSituation; onBack?: () => void }) {
  const { t, lang } = useI18n();
  const appeles = board.modules.reduce((n, m) => n + m.appeles, 0);
  const confirmes = board.modules.reduce((n, m) => n + m.confirmes, 0);
  const interventions = board.modules.reduce((n, m) => n + m.interventions.length, 0);
  const renforts = board.modules.reduce((n, m) => n + m.renforts.length, 0);
  return (
    <section className="op-section">
      <div className="rc-actions" style={{ justifyContent: "space-between" }}>
        <div>
          <span className="plan-console__live">
            <i aria-hidden="true" /> {board.etat === "declenche" ? t("tsit.enCours") : t("tsit.leve")}
            {board.exercice && t("tsit.exercice")}
          </span>
          <h2 className="op-h2">{libellePlan(t, lang, { ...board.plan, libelle: board.libelle })}</h2>
          <p className="pro-sub">
            {t("tsit.phaseDeclenche", { phase: t(`dom.phase.${board.phase}`), date: formatDateTime(board.declenche_le, lang) })}
          </p>
        </div>
        {onBack && (
          <button type="button" className="rc-btn rc-btn--soft" onClick={onBack}>
            {t("tsit.changerPlan")}
          </button>
        )}
      </div>
      <KpiRow>
        <Kpi
          label={t("tsit.modules")}
          value={board.modules.length}
          sub={t("tsit.modulesSub", {
            m: board.modules.filter((m) => m.mobilise).length,
            e: board.modules.filter((m) => m.mobilise && m.etat !== "attente").length,
          })}
        />
        <Kpi label={t("tsit.agents")} value={confirmes} sub={t("tsit.appelesSub", { n: appeles })} tone="info" />
        <Kpi label={t("tsit.interventions")} value={interventions} tone={interventions ? "warning" : "neutral"} />
        <Kpi label={t("tsit.renforts")} value={renforts} tone={renforts ? "info" : "neutral"} />
      </KpiRow>
      <p className="pro-sub">{t("tsit.actualise", { date: formatDateTime(board.genere_le, lang) })}</p>
    </section>
  );
}

function ModuleBoard({ module: m, urgence }: { module: SituationModule; urgence: Urgence }) {
  const { t, tc, lang } = useI18n();
  const nomModule = useNomModule();
  const enCours = m.interventions.filter((i) => i.etat === "en_cours" || i.etat === "hors_controle").length;
  return (
    <section className={`op-section${m.mobilise ? "" : " is-closed"}`}>
      <div className="rc-actions" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 className="op-h2">
            M{m.numero} · {nomModule(m.numero, m.nom)}
          </h2>
          <p className="pro-sub">{m.autorite ? t("tsit.pcf", { nom: tc(m.autorite) }) : t("tsit.pcfModule")}</p>
        </div>
        {/* L1 : un module mobilisé est en attente (il se prépare) ou engagé sur le terrain par son PCF. */}
        <span className="op-inline">
          {/* Suite 11, tâche 88 : pourquoi le module est en haut du tableau. */}
          {urgence && <Badge tone={urgence === "hors_controle" ? "danger" : "warning"}>{t(`s11.tsit.urgence.${urgence}`)}</Badge>}
          <Badge tone={!m.mobilise ? "neutral" : m.etat === "attente" ? "warning" : "success"}>
            {t(!m.mobilise ? "tsit.libere" : m.etat === "attente" ? "tsit.attente" : "tsit.engage")}
          </Badge>
        </span>
      </div>
      {m.mobilise && m.etat !== "attente" && m.engage_le && (
        <p className="pro-sub">{t("tsit.engageDepuis", { date: formatDateTime(m.engage_le, lang) })}</p>
      )}

      <KpiRow>
        <Kpi label={t("tsit.appeles")} value={m.appeles} />
        <Kpi label={t("tsit.confirmes")} value={m.confirmes} tone="success" />
        <Kpi label={t("tsit.interventions")} value={m.interventions.length} sub={t("tsit.enCoursSub", { n: enCours })} tone={enCours ? "warning" : "neutral"} />
        <Kpi label={t("tsit.renforts")} value={m.renforts.length} tone={m.renforts.length ? "info" : "neutral"} />
      </KpiRow>

      {m.dernier_bilan ? (
        <div className="pro-callout tone-info">
          <strong>{m.dernier_bilan_le ? t("tsit.dernierBilanLe", { date: formatDateTime(m.dernier_bilan_le, lang) }) : t("tsit.dernierBilan")}</strong>{" "}
          {m.dernier_bilan}
        </div>
      ) : (
        <p className="pro-sub">{t("tsit.aucunBilan")}</p>
      )}

      <details className="pro-plus" open={m.interventions.length > 0}>
        <summary>{t("tsit.interventionsN", { n: m.interventions.length })}</summary>
        {m.interventions.length ? (
          <div className="rc-table-wrap">
            <table className="rc-table">
              <thead>
                <tr>
                  <th>{t("tsit.reference")}</th>
                  <th>{t("tsit.etat")}</th>
                  <th>{t("tsit.commune")}</th>
                  <th>{t("tsit.categorie")}</th>
                  <th>{t("tsit.debut")}</th>
                </tr>
              </thead>
              <tbody>
                {m.interventions.map((i) => (
                  <tr key={i.id}>
                    <td>{i.reference}</td>
                    <td>
                      <Badge tone={TONE_INTERVENTION[i.etat]}>{t(`dom.etatIntervention.${i.etat}`)}</Badge>
                    </td>
                    <td>{i.commune}</td>
                    <td>{tc(i.categorie)}</td>
                    <td>{formatDateTime(i.debut, lang)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="pro-sub">{t("tsit.aucuneIntervention")}</p>
        )}
      </details>

      <details className="pro-plus" open={m.renforts.length > 0}>
        <summary>{t("tsit.renfortsN", { n: m.renforts.length })}</summary>
        {m.renforts.length ? (
          <ul className="pro-list">
            {m.renforts.map((r) => (
              <li key={r.id}>
                <strong>{t("tsit.renfort", { id: r.id })}</strong> — {t("tsit.renfortModule", { n: r.module.numero, nom: nomModule(r.module.numero, r.module.nom) })}{" "}
                · {t(`dom.etatRenfort.${r.etat}`)} · {t(`dom.urgence.${r.urgence}`)} ·{" "}
                <em>{t("tsit.cree", { quand: anciennete(t, r.cree_le) })}</em>
                {r.missions.length > 0 && (
                  <ul className="pro-list">
                    {r.missions.map((mission) => (
                      <li key={mission.id}>
                        {mission.texte} — {t(`dom.etatMission.${mission.etat}`)}
                        {mission.agent ? ` (${mission.agent})` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="pro-sub">{t("tsit.aucunRenfort")}</p>
        )}
      </details>

      <details className="pro-plus">
        <summary>{t("tsit.agentsN", { n: m.agents.length })}</summary>
        {m.agents.length ? (
          <div className="rc-table-wrap">
            <table className="rc-table">
              <thead>
                <tr>
                  <th>{t("tsit.agent")}</th>
                  <th>{t("tsit.etat")}</th>
                  <th>{t("tsit.commune")}</th>
                  <th>{t("tsit.telephone")}</th>
                </tr>
              </thead>
              <tbody>
                {m.agents.map((a) => (
                  <tr key={a.id}>
                    <td>{a.nom}</td>
                    <td>
                      <Badge tone={a.etat === "confirme" ? "success" : a.etat === "indisponible" ? "danger" : "neutral"}>
                        {t(`dom.etatParticipation.${a.etat}`)}
                      </Badge>
                    </td>
                    <td>{a.commune ?? "—"}</td>
                    <td>{a.telephone ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="pro-sub">{t("tsit.aucunAgent")}</p>
        )}
      </details>

      <details className="pro-plus" open={m.comptes_rendus.some((c) => c.etat !== "remis")}>
        <summary>{t("tsit.crN", { n: m.comptes_rendus.length })}</summary>
        {m.comptes_rendus.length ? (
          <ul className="pro-list">
            {m.comptes_rendus.map((c) => (
              <li key={c.id}>
                <strong>{t(`dom.phase.${c.phase}`)}</strong> ·{" "}
                <Badge tone={c.etat === "remis" ? "success" : "warning"}>
                  {t(c.etat === "remis" ? "tsit.remis" : "tsit.aRediger")}
                </Badge>
                {c.remis_le && ` · ${formatDateTime(c.remis_le, lang)}`}
                {c.bilan && (
                  <Dl
                    items={[
                      [t("tsit.bilan"), c.bilan],
                      ...(c.actions ? ([[t("tsit.actions"), c.actions]] as [string, string][]) : []),
                      ...(c.difficultes ? ([[t("tsit.difficultes"), c.difficultes]] as [string, string][]) : []),
                    ]}
                  />
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="pro-sub">{t("tsit.aucunCr")}</p>
        )}
      </details>

      {m.mobilise_le && (
        <p className="pro-sub">
          {t("tsit.mobiliseLe", { date: formatDateTime(m.mobilise_le, lang) })}
          {m.libere_le ? t("tsit.libereLe", { date: formatDateTime(m.libere_le, lang) }) : ""}
        </p>
      )}
    </section>
  );
}
