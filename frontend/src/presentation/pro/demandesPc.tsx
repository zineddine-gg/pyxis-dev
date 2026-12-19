// Suite 9, tâche 66 (décision du chef de projet du 18/12) : sur le terrain, la Protection civile intervient ; les autres
// modules se préparent et n'agissent qu'à sa demande, sans tâche autonome.
// - Préparation : agents disponibles (noms pour le PCF du module seulement), véhicules et moyens prêts de l'inventaire ;
//   le PCF déclare « prêt » ou « pas prêt » avec un motif prédéfini. Lue par la PC, le PCF du module et l'autorité.
// - Demandes : la PC choisit une action dans la liste fermée du module (référentiel de la tâche 64) ; circuit
//   PCO → PCF de la PC, puis PCF de la PC → PCF du module ; le module engage ses agents et répond « faite » ou
//   « impossible » avec un motif. Tout est tracé dans la main courante.
// Le serveur reste juge des droits : chaque bouton suit les droits qu'il renvoie, un refus s'affiche tel quel.

import { useState } from "react";
import { demandesPcActions, useDemandesPc, usePreparation } from "../../application/demandesPc";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  MOTIFS_ANNULATION_DPC,
  MOTIFS_IMPOSSIBLE,
  MOTIFS_PAS_PRET,
  MOTIFS_REFUS_DEMANDE_PC,
  PRECISION_DPC_MAX,
  demandeOuverte,
  erreurPreparation,
  tonDemandePc,
  type DemandePc,
  type EtatPreparation,
  type MotifPasPret,
  type PreparationModule,
} from "../../domain/demandesPc";
import type { Plan } from "../../domain/orsec";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { Badge, Chips, Empty, Field } from "./ui";
import { useToast } from "./useToast";

type T = (k: string, v?: Record<string, string | number>) => string;

/** Précision dictée (jamais seule : toujours après un choix dans une liste). */
function Precision({ value, onChange, autre }: { value: string; onChange: (v: string) => void; autre: boolean }) {
  const { t } = useI18n();
  return (
    <Field label={t(autre ? "sp.mod.precisionAutre" : "sp.mod.precision")}
      hint={t("sp.mod.precisionHint", { max: PRECISION_DPC_MAX })} wide>
      <TexteDictable rows={2} maxLength={PRECISION_DPC_MAX} value={value} onChange={onChange} />
    </Field>
  );
}

/** Motif prédéfini en puces, précision dictée (obligatoire pour « autre ») et bouton de validation. */
function MotifForm<M extends string>({ codes, prefixe, label, bouton, onValider, onFermer }: {
  codes: readonly M[];
  prefixe: string;
  label: string;
  bouton: string;
  onValider: (motif: M, precision: string) => Promise<void>;
  onFermer: () => void;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [motif, setMotif] = useState<M | "">("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function valider() {
    if (!motif) return setErr(t("sp.mod.reasonError"));
    if (motif === "autre" && !precision.trim()) return setErr(t("s9d.preciserAutre"));
    setErr(null);
    setPending(true);
    try {
      await onValider(motif, precision.trim());
      onFermer();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="pro-form">
      <Field label={label} wide>
        <Chips<M | ""> label={label} value={motif} onChange={setMotif}
          options={codes.map((code) => ({ value: code, label: t(`${prefixe}.${code}`) }))} />
      </Field>
      <Precision value={precision} onChange={setPrecision} autre={motif === "autre"} />
      {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
      <div className="rc-actions is-wide">
        <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void valider()}>{bouton}</button>
        <button type="button" className={btn(space, "soft")} onClick={onFermer}>{t("s9d.fermer")}</button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- préparation des modules */

function LigneModule({ m, t, lang }: { m: PreparationModule; t: T; lang: string }) {
  const d = m.declaration;
  return (
    <li>
      <span className="op-inline">
        <strong>{t("s9d.module", { n: m.module.numero })}</strong>
        {lang !== "ar" && <span className="pro-sub">{m.module.nom}</span>}
        {d ? (
          <Badge tone={d.etat === "pret" ? "success" : "danger"}>{t(`s9d.etat.${d.etat}`)}</Badge>
        ) : (
          <Badge tone="neutral">{t("s9d.nonDeclare")}</Badge>
        )}
        {d?.exercice && <Badge tone="info">{t("mp.exercice")}</Badge>}
      </span>
      <small className="pro-sub">
        {t("s9d.ressources", {
          dispo: m.agents_disponibles, total: m.agents_total, vehicules: m.vehicules_prets, moyens: m.moyens_prets,
        })}
      </small>
      {d && d.etat === "pas_pret" && (
        <p>
          {d.motif_code ? t(`s9d.pasPret.${d.motif_code}`) : d.motif}
          {d.precision && ` : ${d.precision}`}
        </p>
      )}
      {d?.declare_le && <small className="pro-sub">{formatDateTime(d.declare_le, lang)}</small>}
      {m.agents && m.agents.length > 0 && (
        <details>
          <summary>{t("s9d.agentsNoms", { n: m.agents.length })}</summary>
          <ul className="pro-list">
            {m.agents.map((a) => (
              <li key={a.id} className="op-inline">
                <span>{a.nom_complet}</span>
                <Badge tone={a.occupe ? "warning" : a.disponible ? "success" : "neutral"}>
                  {t(a.occupe ? "s9d.agent.occupe" : a.disponible ? "s9d.agent.dispo" : "s9d.agent.indispo")}
                </Badge>
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

/** Onglet « Préparation » du suivi du plan. */
export function PreparationModules({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const prep = usePreparation(plan.id);
  const [etat, setEtat] = useState<EtatPreparation | "">("");
  const [motif, setMotif] = useState<MotifPasPret | "">("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function declarer() {
    const invalide = erreurPreparation(etat, motif, precision);
    if (invalide || !etat) return setErr(t(`s9d.erreur.${invalide ?? "etat"}`));
    setErr(null);
    setPending(true);
    try {
      await demandesPcActions.declarer(plan.id, etat, etat === "pas_pret" ? motif || null : null, precision.trim());
      notify(t("s9d.declaree"));
      setEtat("");
      setMotif("");
      setPrecision("");
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  if (prep.error) return <p className="pro-banner tone-danger is-compact">{prep.error}</p>;
  if (!prep.data) return <p className="pro-sub">…</p>;
  const p = prep.data;
  return (
    <div>
      <p className="pro-sub">{t("s9d.prep.lead")}</p>
      {p.modules.length === 0 ? (
        <Empty>{t("s9d.prep.vide")}</Empty>
      ) : (
        <ul className="pro-list" aria-live="polite">
          {p.modules.map((m) => <LigneModule key={m.module.id} m={m} t={t} lang={lang} />)}
        </ul>
      )}
      {!p.actif ? (
        <p className="pro-banner tone-info is-compact">{t("s9d.ferme")}</p>
      ) : p.peut_declarer ? (
        <div className="pro-form">
          <Field label={t("s9d.prep.declarer")} wide>
            <Chips<EtatPreparation | ""> label={t("s9d.prep.declarer")} value={etat} onChange={setEtat}
              options={(["pret", "pas_pret"] as const).map((e) => ({ value: e, label: t(`s9d.etat.${e}`) }))} />
          </Field>
          {etat === "pas_pret" && (
            <Field label={t("s9d.prep.motif")} wide>
              <Chips<MotifPasPret | ""> label={t("s9d.prep.motif")} value={motif} onChange={setMotif}
                options={MOTIFS_PAS_PRET.map((code) => ({ value: code, label: t(`s9d.pasPret.${code}`) }))} />
            </Field>
          )}
          {etat && <Precision value={precision} onChange={setPrecision} autre={motif === "autre"} />}
          {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void declarer()}>
              {t("s9d.prep.envoyer")}
            </button>
          </div>
        </div>
      ) : (
        <p className="pro-sub">{t("s9d.lecture")}</p>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- demandes de la Protection civile */

type Ouvert = { id: number; quoi: "refuser" | "impossible" | "annuler" | "engager" } | null;

/** Agents du module à engager : les noms viennent de la préparation (seul le PCF du module les reçoit). */
function EngagerForm({ plan, d, onFermer }: { plan: Plan; d: DemandePc; onFermer: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const prep = usePreparation(plan.id);
  const [choisis, setChoisis] = useState<number[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const agents = prep.data?.modules.find((m) => m.module.id === d.module.id)?.agents ?? [];

  async function engager() {
    if (choisis.length === 0) return setErr(t("s9d.agentsError"));
    setErr(null);
    setPending(true);
    try {
      await demandesPcActions.engager(d.id, choisis);
      onFermer();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="pro-form">
      <div className={`${space}-field is-wide`} role="group" aria-label={t("s9d.agents")}>
        <span className={`${space}-field__label`}>{t("s9d.agents")}</span>
        {agents.length === 0 ? (
          <p className="pro-sub">{t("s9d.aucunAgent")}</p>
        ) : (
          <ul className="agent-picker">
            {agents.map((a) => {
              const libre = a.disponible && !a.occupe;
              return (
                <li key={a.id}>
                  <label>
                    <input type="checkbox" disabled={!libre} checked={choisis.includes(a.id)}
                      onChange={(e) => setChoisis(e.target.checked ? [...choisis, a.id] : choisis.filter((x) => x !== a.id))} />
                    <span className="agent-picker__who">
                      <strong>{a.nom_complet}</strong>
                      {!libre && <small>{t(a.occupe ? "s9d.agent.occupe" : "s9d.agent.indispo")}</small>}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
      <div className="rc-actions is-wide">
        <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void engager()}>
          {t("s9d.engager")}
        </button>
        <button type="button" className={btn(space, "soft")} onClick={onFermer}>{t("s9d.fermer")}</button>
      </div>
    </div>
  );
}

function LigneDemande({ plan, d, ouvert, setOuvert }: {
  plan: Plan;
  d: DemandePc;
  ouvert: Ouvert;
  setOuvert: (o: Ouvert) => void;
}) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [err, setErr] = useState<string | null>(null);
  const ici = ouvert?.id === d.id ? ouvert.quoi : null;
  const fermer = () => setOuvert(null);

  async function direct(action: () => Promise<unknown>, message: string) {
    setErr(null);
    try {
      await action();
      notify(t(message));
    } catch (e) {
      setErr(errorMessage(e));
    }
  }

  const motifTermine = d.motif_code
    ? t(`s9d.motif.${d.etat}.${d.motif_code}`) + (d.motif_precision ? ` : ${d.motif_precision}` : "")
    : "";
  return (
    <li>
      <span className="op-inline">
        <strong>{d.reference}</strong>
        <span>{t("s9d.module", { n: d.module.numero })}</span>
        <Badge tone={tonDemandePc(d.etat)}>{t(`s9d.etatDemande.${d.etat}`)}</Badge>
        {d.exercice && <Badge tone="info">{t("mp.exercice")}</Badge>}
        {d.cree_le && <span className="pro-sub">{formatDateTime(d.cree_le, lang)}</span>}
      </span>
      <p>
        {lang === "ar" ? d.action_ar : d.action_fr}
        {d.precision && ` : ${d.precision}`}
      </p>
      <small className="pro-sub">
        {t("s9d.par", { fonction: d.demandeur_fonction })}
        {d.nb_agents > 0 && ` · ${t("s9d.nbAgents", { n: d.nb_agents })}`}
      </small>
      {motifTermine && <p className="pro-sub">{motifTermine}</p>}
      {demandeOuverte(d) && (
        <div className="rc-actions">
          {d.peut_transmettre && (
            <button type="button" className={btn(space, "primary", true)}
              onClick={() => void direct(() => demandesPcActions.transmettre(d.id), "s9d.transmise")}>
              {t("s9d.transmettre")}
            </button>
          )}
          {d.peut_refuser && (
            <button type="button" className={btn(space, "soft", true)} onClick={() => setOuvert({ id: d.id, quoi: "refuser" })}>
              {t("s9d.refuser")}
            </button>
          )}
          {d.peut_engager && (
            <button type="button" className={btn(space, "primary", true)} onClick={() => setOuvert({ id: d.id, quoi: "engager" })}>
              {t("s9d.engagerAgents")}
            </button>
          )}
          {d.peut_rendre_compte && (
            <>
              <button type="button" className={btn(space, "primary", true)}
                onClick={() => void direct(() => demandesPcActions.rendreCompte(d.id, "faite", null, ""), "s9d.faiteOk")}>
                {t("s9d.faite")}
              </button>
              <button type="button" className={btn(space, "soft", true)} onClick={() => setOuvert({ id: d.id, quoi: "impossible" })}>
                {t("s9d.impossible")}
              </button>
            </>
          )}
          {d.peut_annuler && (
            <button type="button" className={btn(space, "soft", true)} onClick={() => setOuvert({ id: d.id, quoi: "annuler" })}>
              {t("s9d.annuler")}
            </button>
          )}
        </div>
      )}
      {err && <p className="pro-banner tone-danger is-compact" role="alert">{err}</p>}
      {ici === "engager" && <EngagerForm plan={plan} d={d} onFermer={fermer} />}
      {ici === "refuser" && (
        <MotifForm codes={MOTIFS_REFUS_DEMANDE_PC} prefixe="s9d.motif.refusee" label={t("s9d.motifRefus")}
          bouton={t("s9d.refuser")} onFermer={fermer}
          onValider={(m, p) => demandesPcActions.refuser(d.id, m, p).then(() => notify(t("s9d.refusee")))} />
      )}
      {ici === "impossible" && (
        <MotifForm codes={MOTIFS_IMPOSSIBLE} prefixe="s9d.motif.impossible" label={t("s9d.motifImpossible")}
          bouton={t("s9d.impossible")} onFermer={fermer}
          onValider={(m, p) => demandesPcActions.rendreCompte(d.id, "impossible", m, p).then(() => notify(t("s9d.impossibleOk")))} />
      )}
      {ici === "annuler" && (
        <MotifForm codes={MOTIFS_ANNULATION_DPC} prefixe="s9d.motif.annulee" label={t("s9d.motifAnnulation")}
          bouton={t("s9d.annuler")} onFermer={fermer}
          onValider={(m, p) => demandesPcActions.annuler(d.id, m, p).then(() => notify(t("s9d.annulee")))} />
      )}
    </li>
  );
}

/** Onglet « Demandes de la PC » du suivi du plan. */
export function DemandesPcPanneau({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useDemandesPc(plan.id);
  const [module, setModule] = useState("");
  const [action, setAction] = useState("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [ouvert, setOuvert] = useState<Ouvert>(null);

  async function demander() {
    if (!module || !action) return setErr(t("s9d.choisirAction"));
    setErr(null);
    setPending(true);
    try {
      await demandesPcActions.demander(plan.id, { module: Number(module), action_code: action, precision: precision.trim() });
      notify(t("s9d.demandee"));
      setAction("");
      setPrecision("");
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  if (vue.error) return <p className="pro-banner tone-danger is-compact">{vue.error}</p>;
  if (!vue.data) return <p className="pro-sub">…</p>;
  const v = vue.data;
  const choisi = v.modules.find((m) => String(m.module.numero) === module);
  return (
    <div>
      <p className="pro-sub">{t("s9d.dem.lead")}</p>
      {v.actif && v.peut_demander && (
        <div className="pro-form">
          <Field label={t("s9d.dem.module")} wide>
            <Chips<string> label={t("s9d.dem.module")} value={module}
              onChange={(m) => { setModule(m); setAction(""); }}
              options={v.modules.map((m) => ({ value: String(m.module.numero), label: t("s9d.module", { n: m.module.numero }) }))} />
          </Field>
          {choisi && (
            <Field label={t("s9d.dem.action")} wide>
              <Chips<string> label={t("s9d.dem.action")} value={action} onChange={setAction}
                options={choisi.actions.map((a) => ({ value: a.code, label: lang === "ar" ? a.ar : a.fr }))} />
            </Field>
          )}
          {action && <Precision value={precision} onChange={setPrecision} autre={false} />}
          {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void demander()}>
              {t("s9d.dem.envoyer")}
            </button>
          </div>
        </div>
      )}
      {!v.actif && <p className="pro-banner tone-info is-compact">{t("s9d.ferme")}</p>}
      {v.actif && !v.peut_demander && <p className="pro-sub">{t("s9d.dem.lecture")}</p>}
      {v.demandes.length === 0 ? (
        <Empty>{t("s9d.dem.vide")}</Empty>
      ) : (
        <ul className="pro-list" aria-live="polite">
          {[...v.demandes].reverse().map((d) => (
            <LigneDemande key={d.id} plan={plan} d={d} ouvert={ouvert} setOuvert={setOuvert} />
          ))}
        </ul>
      )}
    </div>
  );
}
