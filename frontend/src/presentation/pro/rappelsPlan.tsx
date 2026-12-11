// Rappels d'un plan déclenché (OC-13 C7, D43), deux onglets du suivi du plan :
// - « Comptes rendus en retard » (autorité, PCF) : comptes rendus demandés aux PCF et pas encore remis, ancienneté,
//   rappels envoyés, récapitulatif adressé à l'autorité ; un module sans PCF est signalé (personne ne peut rédiger) ;
// - « Agents sans réponse » (PCO : ses agents ; PCF : ceux de son module, en lecture) : appels restés sans réponse,
//   rappel automatique, relance par le PCO avec un message prédéfini, des phrases toutes prêtes et une précision dictée.
// Les délais (6 h et 15 min par défaut) sont des choix de l'application, réglables par l'administrateur. Le serveur
// reste juge des droits : un refus s'affiche tel qu'il le renvoie.

import { useState, type FormEvent } from "react";
import { useI18n } from "../../application/i18n";
import { rappelsActions, useAgentsSansReponse, useComptesRendusRetard } from "../../application/rappels";
import { errorMessage } from "../../application/useAsync";
import type { Plan } from "../../domain/orsec";
import {
  MESSAGES_RELANCE,
  PRECISION_RELANCE_MAX,
  PRECISION_RELANCE_MIN,
  dureeMinutes,
  erreurRelance,
  relancable,
  type AgentSansReponse,
  type CompteRenduRetard,
  type MessageRelance,
} from "../../domain/rappels";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Chips, Drawer, Empty, Field, Kpi, KpiRow } from "./ui";

function useDuree() {
  const { t } = useI18n();
  return (total: number) => {
    const { heures, minutes } = dureeMinutes(total);
    if (heures === 0) return t("common.durationM", { minutes });
    return minutes === 0 ? t("common.durationH", { hours: heures }) : t("common.durationHM", { hours: heures, minutes: String(minutes).padStart(2, "0") });
  };
}

function Erreur({ message, onReload }: { message: string; onReload: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  return (
    <div className="pro-banner tone-danger is-compact suivi-erreur" role="alert">
      <span>{message}</span>
      <button type="button" className={btn(space, "soft", true)} onClick={onReload}>{t("sp.reload")}</button>
    </div>
  );
}

/* ---------------------------------------------------------------- comptes rendus en retard */

function etatCompteRendu(c: CompteRenduRetard): { tone: "danger" | "warning" | "neutral"; cle: string } {
  if (!c.pcf) return { tone: "danger", cle: "rp.cr.noPcf" };
  if (c.signale_autorite) return { tone: "danger", cle: "rp.cr.reported" };
  if (c.en_retard) return { tone: "warning", cle: "rp.cr.late" };
  if (c.au_fil_de_la_phase) return { tone: "neutral", cle: "rp.cr.duringPhase" };
  return { tone: "neutral", cle: "rp.cr.onTime" };
}

export function ComptesRendusRetardVue({ plan }: { plan: Plan }) {
  const { t, tc, lang } = useI18n();
  const duree = useDuree();
  const donnees = useComptesRendusRetard(plan.id);
  const d = donnees.data;
  if (donnees.error) return <Erreur message={donnees.error} onReload={donnees.reload} />;
  if (!d) return <p className="pro-sub">{t("s3.loading")}</p>;
  const retards = d.comptes_rendus.filter((c) => c.en_retard);
  const signales = d.comptes_rendus.filter((c) => c.signale_autorite);
  const sansPcf = d.comptes_rendus.filter((c) => !c.pcf);

  return (
    <>
      {retards.length > 0 ? (
        <p className="pro-banner tone-danger" role="alert">
          <strong>{t("rp.cr.lateCount", { n: retards.length })}</strong>{" "}
          <span>{t("rp.cr.blocks")}</span>
        </p>
      ) : (
        <p className="pro-banner tone-success is-compact" role="status">
          {d.comptes_rendus.length > 0 ? t("rp.cr.noneLate") : t("rp.cr.noneWaiting")}
        </p>
      )}
      <p className="pro-sub">
        {t("rp.cr.rule", { d: duree(d.delai_minutes), d2: duree(2 * d.delai_minutes) })} {t("rp.cr.ruleRelevement")}{" "}
        {d.dernier_recapitulatif_le && t("rp.cr.lastRecap", { date: formatDateTime(d.dernier_recapitulatif_le, lang) })}
      </p>
      <KpiRow>
        <Kpi label={t("rp.cr.kpi.waiting")} value={d.comptes_rendus.length} />
        <Kpi label={t("rp.cr.kpi.late")} value={retards.length} tone={retards.length ? "warning" : "neutral"} />
        <Kpi label={t("rp.cr.kpi.reported")} value={signales.length} tone={signales.length ? "danger" : "neutral"} />
        <Kpi label={t("rp.cr.kpi.noPcf")} value={sansPcf.length} tone={sansPcf.length ? "danger" : "neutral"} />
      </KpiRow>
      {d.comptes_rendus.length === 0 ? (
        <Empty>{plan.phase === "urgence" ? t("rp.cr.emptyUrgence") : t("rp.cr.empty")}</Empty>
      ) : (
        <div className="rc-table-wrap">
          <table className="rc-table">
            <caption className="suivi-sr">{t("rp.tab.retards")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("sp.module")}</th>
                <th scope="col">{t("rp.cr.phase")}</th>
                <th scope="col">{t("rp.cr.pcf")}</th>
                <th scope="col">{t("rp.cr.asked")}</th>
                <th scope="col">{t("rp.cr.reminders")}</th>
                <th scope="col">{t("rp.state")}</th>
              </tr>
            </thead>
            <tbody>
              {d.comptes_rendus.map((c) => {
                const etat = etatCompteRendu(c);
                return (
                  <tr key={c.compte_rendu_id}>
                    <td>
                      <strong>{c.module_numero}.</strong> {lang === "ar" && c.module_nom_arabe ? c.module_nom_arabe : c.module_nom}
                    </td>
                    <td>{t(c.phase === "urgence" ? "rp.phase.urgence" : "rp.phase.rehabilitation")}</td>
                    <td>
                      {c.pcf ?? "—"}
                      {c.autorite && <small className="pro-sub"> · {tc(c.autorite)}</small>}
                    </td>
                    <td>
                      {formatDateTime(c.demande_le, lang)}
                      <small className="pro-sub"> · {t("rp.ago", { d: duree(c.minutes) })}</small>
                    </td>
                    <td>
                      {c.rappels}
                      {c.dernier_rappel_le && (
                        <small className="pro-sub"> · {t("rp.cr.lastReminder", { date: formatDateTime(c.dernier_rappel_le, lang) })}</small>
                      )}
                    </td>
                    <td>
                      <Badge tone={etat.tone}>{t(etat.cle)}</Badge>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="pro-sub">{t("rp.choice")}</p>
    </>
  );
}

/* ---------------------------------------------------------------- agents sans réponse */

export function AgentsSansReponseVue({ plan }: { plan: Plan }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const duree = useDuree();
  const donnees = useAgentsSansReponse(plan.id);
  const [choix, setChoix] = useState<Set<number>>(new Set());
  const [relance, setRelance] = useState<AgentSansReponse[] | null>(null);
  const d = donnees.data;
  if (donnees.error) return <Erreur message={donnees.error} onReload={donnees.reload} />;
  if (!d) return <p className="pro-sub">{t("s3.loading")}</p>;
  const retards = d.agents.filter((a) => a.en_retard);
  const choisis = d.agents.filter((a) => choix.has(a.participation_id));
  const relancables = (liste: AgentSansReponse[]) => liste.filter((a) => relancable(a, d.relance_minutes));

  function basculer(id: number) {
    setChoix((avant) => {
      const apres = new Set(avant);
      if (apres.has(id)) apres.delete(id);
      else apres.add(id);
      return apres;
    });
  }

  return (
    <>
      {retards.length > 0 ? (
        <p className="pro-banner tone-danger" role="alert">
          <strong>{t("rp.ag.lateCount", { n: retards.length, d: duree(d.delai_minutes) })}</strong>
        </p>
      ) : (
        <p className="pro-banner tone-success is-compact" role="status">
          {d.agents.length > 0 ? t("rp.ag.noneLate", { d: duree(d.delai_minutes) }) : t("rp.ag.none")}
        </p>
      )}
      <p className="pro-sub">{t("rp.ag.rule", { d: duree(d.delai_minutes) })}</p>
      {!d.peut_relancer && plan.etat === "declenche" && <p className="pro-sub">{t("rp.ag.readOnly")}</p>}
      {d.peut_relancer && d.agents.length > 0 && (
        <div className="s3-actions">
          <button
            type="button"
            className={btn(space, "primary")}
            disabled={relancables(retards).length === 0}
            onClick={() => setRelance(relancables(retards))}
          >
            {t("rp.ag.remindLate", { n: relancables(retards).length })}
          </button>
          <button
            type="button"
            className={btn(space)}
            disabled={relancables(choisis).length === 0}
            onClick={() => setRelance(relancables(choisis))}
          >
            {t("rp.ag.remindSelected", { n: relancables(choisis).length })}
          </button>
        </div>
      )}
      {d.agents.length === 0 ? (
        <Empty>{t("rp.ag.none")}</Empty>
      ) : (
        <div className="rc-table-wrap">
          <table className="rc-table">
            <caption className="suivi-sr">{t("rp.tab.agents")}</caption>
            <thead>
              <tr>
                {d.peut_relancer && <th scope="col">{t("rp.ag.select")}</th>}
                <th scope="col">{t("rp.ag.agent")}</th>
                <th scope="col">{t("rp.ag.phone")}</th>
                <th scope="col">{t("rp.ag.called")}</th>
                <th scope="col">{t("rp.ag.reminders")}</th>
                <th scope="col">{t("rp.state")}</th>
              </tr>
            </thead>
            <tbody>
              {d.agents.map((a) => (
                <tr key={a.participation_id}>
                  {d.peut_relancer && (
                    <td>
                      <input
                        type="checkbox"
                        checked={choix.has(a.participation_id)}
                        onChange={() => basculer(a.participation_id)}
                        aria-label={t("rp.ag.selectOne", { who: a.agent })}
                      />
                    </td>
                  )}
                  <td>
                    <strong>{a.agent}</strong>
                    <small className="pro-sub">
                      {" "}· {t("sp.moduleN", { n: a.module_numero })}
                      {a.commune && ` · ${tc(a.commune)}`}
                    </small>
                  </td>
                  <td>{a.telephone ? <a href={`tel:${a.telephone}`} dir="ltr">{a.telephone}</a> : "—"}</td>
                  <td>
                    {formatDateTime(a.appele_le, lang)}
                    <small className="pro-sub"> · {t("rp.ago", { d: duree(a.minutes) })}</small>
                  </td>
                  <td>
                    {a.rappel_agent_le && <Badge tone="info">{t("rp.ag.autoReminder")}</Badge>}{" "}
                    {a.relances_pco > 0 && (
                      <small className="pro-sub">
                        {t("rp.ag.pcoReminders", { n: a.relances_pco })}
                        {a.relance_pco_le && ` · ${formatDateTime(a.relance_pco_le, lang)}`}
                      </small>
                    )}
                    {!a.rappel_agent_le && a.relances_pco === 0 && "—"}
                  </td>
                  <td>
                    <Badge tone={a.en_retard ? "danger" : "neutral"}>{t(a.en_retard ? "rp.ag.late" : "rp.ag.waiting")}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="pro-sub">{t("rp.choice")}</p>
      {relance && (
        <RelanceDialog
          plan={plan}
          agents={relance}
          onClose={(fait) => {
            setRelance(null);
            if (fait) setChoix(new Set());
          }}
        />
      )}
    </>
  );
}

/** Le PCO relance ses agents : message prédéfini, phrases toutes prêtes et précision dictée (obligatoire pour
 *  « autre »). */
function RelanceDialog({ plan, agents, onClose }: { plan: Plan; agents: AgentSansReponse[]; onClose: (fait: boolean) => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [message, setMessage] = useState<MessageRelance | "">("repondre");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const ids = agents.map((a) => a.participation_id);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const invalide = erreurRelance(ids, message, precision);
    if (invalide === "agents") return setErreur(t("rp.rel.noAgent"));
    if (invalide === "message" || !message) return setErreur(t("rp.rel.chooseMessage"));
    if (invalide === "preciser") {
      return setErreur(t("rp.rel.precisionError", { min: PRECISION_RELANCE_MIN, max: PRECISION_RELANCE_MAX }));
    }
    setPending(true);
    setErreur(null);
    try {
      const res = await rappelsActions.relancer(plan.id, { participation_ids: ids, message_code: message, precision: precision.trim() });
      notify(t("rp.rel.done", { n: res.relances, deja: res.deja_repondu, tot: res.trop_recents }));
      onClose(true);
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("rp.rel.title")}
      onClose={() => onClose(false)}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={() => onClose(false)}>{t("s3.cancel")}</button>
          <button type="submit" form="relance-agents-form" className={btn(space, "primary")} disabled={pending}>
            {pending ? t("sp.sending") : t("rp.rel.send", { n: agents.length })}
          </button>
        </div>
      }
    >
      <form id="relance-agents-form" className="pro-form" onSubmit={submit} noValidate>
        <p className="pro-sub is-wide">{t("rp.rel.lead")}</p>
        <ul className="op-list is-wide">
          {agents.map((a) => (
            <li key={a.participation_id}>
              <div className="op-row is-static">
                <span className="op-row__main">
                  <strong>{a.agent}</strong>
                  {a.telephone && <span className="op-row__desc" dir="ltr">{a.telephone}</span>}
                </span>
              </div>
            </li>
          ))}
        </ul>
        <Field label={t("rp.rel.message")} hint={t("rp.rel.messageHint")} wide>
          <Chips<MessageRelance | "">
            label={t("rp.rel.message")}
            value={message}
            onChange={setMessage}
            options={MESSAGES_RELANCE.map((code) => ({ value: code, label: t(`rp.msg.${code}`) }))}
          />
        </Field>
        {message && message !== "autre" && <p className="pro-banner tone-info is-compact is-wide">{t(`rp.msgText.${message}`)}</p>}
        <Field
          label={t(message === "autre" ? "rp.rel.precisionRequired" : "rp.rel.precision")}
          hint={t("rp.rel.precisionHint", { max: PRECISION_RELANCE_MAX })}
          wide
        >
          <PhrasesRapides groupe="relanceAgent" value={precision} onChange={setPrecision} maxLength={PRECISION_RELANCE_MAX} />
          <TexteDictable rows={2} maxLength={PRECISION_RELANCE_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      </form>
    </Drawer>
  );
}
