// Tableau de situation du PCF (D38) : pour chaque module mobilisé par le plan, ses interventions, ses agents,
// ses renforts (avec leur ancienneté), ses missions, ses comptes rendus et son dernier bilan. Ouvert à l'autorité
// et au PCF des modules mobilisés. Pendant un plan actif, l'écran se rafraîchit toutes les 15 secondes (D44).

import { useSearchParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import { useRafraichissement } from "../../../application/live";
import { usePlansActifs, useTableauSituation } from "../../../application/orsec";
import {
  ETATS_INTERVENTION,
  ETATS_MISSION,
  ETATS_PARTICIPATION,
  ETATS_RENFORT,
  PHASES,
  URGENCES,
  type EtatIntervention,
  type SituationModule,
  type TableauSituation,
} from "../../../domain/orsec";
import { formatDateTime } from "../../format";
import { Badge, Dl, Empty, Kpi, KpiRow, PageHead, type Tone } from "../ui";

const TONE_INTERVENTION: Record<EtatIntervention, Tone> = {
  en_cours: "info",
  maitrisee: "success",
  hors_controle: "danger",
  terminee: "neutral",
};

/** Ancienneté d'un renfort, calculée depuis sa date de création. */
function anciennete(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000));
  if (minutes < 60) return `il y a ${minutes} min`;
  const heures = Math.round(minutes / 60);
  if (heures < 24) return `il y a ${heures} h`;
  return `il y a ${Math.round(heures / 24)} j`;
}

export default function TableauSituationPage() {
  const [params, setParams] = useSearchParams();
  const planId = Number(params.get("id")) || null;
  const board = useTableauSituation(planId);
  const plans = usePlansActifs();
  // D44 : tant que le plan est actif (et l'onglet visible), le tableau est relu toutes les 15 s.
  useRafraichissement(board.data?.etat === "declenche", board.reload);

  if (!planId) {
    return (
      <div className="rc-page">
        <PageHead
          title="Tableau de situation du PCF"
          lead="Suivre, module par module, les interventions, les agents, les renforts et les bilans d'un plan actif."
          leadPlus="Choisissez un plan : l'autorité voit tous ses modules ; un PCF ne voit que les plans où son module est mobilisé."
        />
        <section className="op-section">
          <h2 className="op-h2">Plans actifs</h2>
          {plans.error && <p className="pro-banner tone-danger is-compact">{plans.error}</p>}
          {plans.data?.length ? (
            <ul className="op-list">
              {plans.data.map((p) => (
                <li key={p.id}>
                  <button type="button" className="op-row grav-4" onClick={() => setParams({ id: String(p.id) })}>
                    <span className="op-row__main">
                      <span className="op-row__ref">
                        {p.reference}
                        {p.exercice && " · exercice"}
                      </span>
                      <strong>{p.libelle}</strong>
                      <span className="op-row__desc">{p.type.libelle}</span>
                    </span>
                    <span className="op-row__side">
                      <Badge tone="danger">{PHASES[p.phase]}</Badge>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Aucun plan actif sur votre territoire.</Empty>
          )}
        </section>
      </div>
    );
  }

  return (
    <div className="rc-page">
      <PageHead
        title="Tableau de situation du PCF"
        lead="Interventions, agents, renforts, missions et bilans des modules mobilisés."
      />
      {board.error && <p className="pro-banner tone-danger is-compact">{board.error}</p>}
      {board.data && (
        <>
          <PlanHead board={board.data} onBack={() => setParams({})} />
          {board.data.modules.length === 0 && <Empty>Aucun module mobilisé sur ce plan.</Empty>}
          {board.data.modules.map((module) => (
            <ModuleBoard key={module.numero} module={module} />
          ))}
        </>
      )}
    </div>
  );
}

function PlanHead({ board, onBack }: { board: TableauSituation; onBack: () => void }) {
  const { lang } = useI18n();
  const appeles = board.modules.reduce((n, m) => n + m.appeles, 0);
  const confirmes = board.modules.reduce((n, m) => n + m.confirmes, 0);
  const interventions = board.modules.reduce((n, m) => n + m.interventions.length, 0);
  const renforts = board.modules.reduce((n, m) => n + m.renforts.length, 0);
  return (
    <section className="op-section">
      <div className="rc-actions" style={{ justifyContent: "space-between" }}>
        <div>
          <span className="plan-console__live">
            <i aria-hidden="true" /> {board.etat === "declenche" ? "Plan en cours" : "Plan levé"}
            {board.exercice && " · exercice"}
          </span>
          <h2 className="op-h2">{board.libelle}</h2>
          <p className="pro-sub">
            Phase : {PHASES[board.phase]} · déclenché le {formatDateTime(board.declenche_le, lang)}
          </p>
        </div>
        <button type="button" className="rc-btn rc-btn--soft" onClick={onBack}>
          Changer de plan
        </button>
      </div>
      <KpiRow>
        <Kpi
          label="Modules"
          value={board.modules.length}
          sub={`${board.modules.filter((m) => m.mobilise).length} encore mobilisés, dont ${board.modules.filter((m) => m.mobilise && m.etat !== "attente").length} engagés`}
        />
        <Kpi label="Agents" value={confirmes} sub={`${appeles} appelés`} tone="info" />
        <Kpi label="Interventions" value={interventions} tone={interventions ? "warning" : "neutral"} />
        <Kpi label="Renforts" value={renforts} tone={renforts ? "info" : "neutral"} />
      </KpiRow>
      <p className="pro-sub">Actualisé {formatDateTime(board.genere_le, lang)} · rafraîchissement automatique toutes les 15 s.</p>
    </section>
  );
}

function ModuleBoard({ module: m }: { module: SituationModule }) {
  const { lang } = useI18n();
  const enCours = m.interventions.filter((i) => i.etat === "en_cours" || i.etat === "hors_controle").length;
  return (
    <section className={`op-section${m.mobilise ? "" : " is-closed"}`}>
      <div className="rc-actions" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 className="op-h2">
            M{m.numero} · {m.nom}
          </h2>
          <p className="pro-sub">{m.autorite ? `PCF : ${m.autorite}` : "PCF du module"}</p>
        </div>
        {/* L1 : un module mobilisé est en attente (il se prépare) ou engagé sur le terrain par son PCF. */}
        <Badge tone={!m.mobilise ? "neutral" : m.etat === "attente" ? "warning" : "success"}>
          {!m.mobilise ? "Libéré" : m.etat === "attente" ? "En attente" : "Engagé"}
        </Badge>
      </div>
      {m.mobilise && m.etat !== "attente" && m.engage_le && (
        <p className="pro-sub">Engagé sur le terrain depuis {formatDateTime(m.engage_le, lang)}</p>
      )}

      <KpiRow>
        <Kpi label="Appelés" value={m.appeles} />
        <Kpi label="Confirmés" value={m.confirmes} tone="success" />
        <Kpi label="Interventions" value={m.interventions.length} sub={`${enCours} en cours`} tone={enCours ? "warning" : "neutral"} />
        <Kpi label="Renforts" value={m.renforts.length} tone={m.renforts.length ? "info" : "neutral"} />
      </KpiRow>

      {m.dernier_bilan ? (
        <div className="pro-callout tone-info">
          <strong>Dernier bilan{m.dernier_bilan_le ? ` (${formatDateTime(m.dernier_bilan_le, lang)})` : ""} :</strong>{" "}
          {m.dernier_bilan}
        </div>
      ) : (
        <p className="pro-sub">Aucun bilan remis pour ce module.</p>
      )}

      <details className="pro-plus" open={m.interventions.length > 0}>
        <summary>Interventions ({m.interventions.length})</summary>
        {m.interventions.length ? (
          <div className="rc-table-wrap">
            <table className="rc-table">
              <thead>
                <tr>
                  <th>Référence</th>
                  <th>État</th>
                  <th>Commune</th>
                  <th>Catégorie</th>
                  <th>Début</th>
                </tr>
              </thead>
              <tbody>
                {m.interventions.map((i) => (
                  <tr key={i.id}>
                    <td>{i.reference}</td>
                    <td>
                      <Badge tone={TONE_INTERVENTION[i.etat]}>{ETATS_INTERVENTION[i.etat]}</Badge>
                    </td>
                    <td>{i.commune}</td>
                    <td>{i.categorie}</td>
                    <td>{formatDateTime(i.debut, lang)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="pro-sub">Aucune intervention pour ce module pendant le plan.</p>
        )}
      </details>

      <details className="pro-plus" open={m.renforts.length > 0}>
        <summary>Renforts et missions ({m.renforts.length})</summary>
        {m.renforts.length ? (
          <ul className="pro-list">
            {m.renforts.map((r) => (
              <li key={r.id}>
                <strong>Renfort {r.id}</strong> — module {r.module.numero} ({r.module.nom}) · {ETATS_RENFORT[r.etat]} ·{" "}
                {URGENCES[r.urgence]} · <em>créé {anciennete(r.cree_le)}</em>
                {r.missions.length > 0 && (
                  <ul className="pro-list">
                    {r.missions.map((mission) => (
                      <li key={mission.id}>
                        {mission.texte} — {ETATS_MISSION[mission.etat]}
                        {mission.agent ? ` (${mission.agent})` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="pro-sub">Aucun renfort demandé ou reçu par ce module.</p>
        )}
      </details>

      <details className="pro-plus">
        <summary>Agents appelés ({m.agents.length})</summary>
        {m.agents.length ? (
          <div className="rc-table-wrap">
            <table className="rc-table">
              <thead>
                <tr>
                  <th>Agent</th>
                  <th>État</th>
                  <th>Commune</th>
                  <th>Téléphone</th>
                </tr>
              </thead>
              <tbody>
                {m.agents.map((a) => (
                  <tr key={a.id}>
                    <td>{a.nom}</td>
                    <td>
                      <Badge tone={a.etat === "confirme" ? "success" : a.etat === "indisponible" ? "danger" : "neutral"}>
                        {ETATS_PARTICIPATION[a.etat]}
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
          <p className="pro-sub">Aucun agent appelé pour ce module.</p>
        )}
      </details>

      <details className="pro-plus" open={m.comptes_rendus.some((c) => c.etat !== "remis")}>
        <summary>Comptes rendus ({m.comptes_rendus.length})</summary>
        {m.comptes_rendus.length ? (
          <ul className="pro-list">
            {m.comptes_rendus.map((c) => (
              <li key={c.id}>
                <strong>{PHASES[c.phase]}</strong> ·{" "}
                <Badge tone={c.etat === "remis" ? "success" : "warning"}>
                  {c.etat === "remis" ? "Remis" : "À rédiger"}
                </Badge>
                {c.remis_le && ` · ${formatDateTime(c.remis_le, lang)}`}
                {c.bilan && (
                  <Dl
                    items={[
                      ["Bilan", c.bilan],
                      ...(c.actions ? ([["Actions", c.actions]] as [string, string][]) : []),
                      ...(c.difficultes ? ([["Difficultés", c.difficultes]] as [string, string][]) : []),
                    ]}
                  />
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="pro-sub">Aucun compte rendu demandé pour ce module.</p>
        )}
      </details>

      {m.mobilise_le && (
        <p className="pro-sub">
          Mobilisé le {formatDateTime(m.mobilise_le, lang)}
          {m.libere_le ? ` · libéré le ${formatDateTime(m.libere_le, lang)}` : ""}
        </p>
      )}
    </section>
  );
}
