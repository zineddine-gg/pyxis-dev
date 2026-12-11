// L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47).
// - L'autorité du territoire (président de l'APC, wali) programme un exercice : date et type de risque en puces ;
//   le serveur rappelle l'exercice 7 jours avant (choix de l'application) à l'autorité et au secrétaire général.
// - À partir de la date prévue, l'autorité lance l'exercice : le plan du type prévu est déclenché en exercice
//   (marqueur « [EXERCICE] » partout). Elle peut aussi l'annuler avec un motif en puces et une précision dictée.
// - Le secrétaire général et le wali (communes de sa wilaya) lisent le programme.
// - Correction du 11/12 (art. 47 : programme établi « en concertation avec les services de la protection civile ») :
//   le PCF du module 1 du territoire donne son avis (favorable, ou avec réserves en puces + dictée) ; l'autorité
//   arrête ensuite l'exercice, et seul un exercice arrêté se lance (choix de l'application, contrôlé par le serveur).
// - Art. 48 : à la levée du plan d'exercice, le rapport de levée existant est relié à l'exercice (lien « Rapport »).
// Les scénarios et l'entraînement par l'IA sont du ressort de l'équipe IA (IA1, IA2, IA4) : rien ici.

import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { exerciceActions, useExercices } from "../../../application/exercices";
import { useI18n } from "../../../application/i18n";
import { useAuth } from "../../../application/auth/useAuth";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import {
  aujourdhuiChamp,
  AVIS_PC,
  MOTIFS_ANNULATION,
  PRECISION_AUTRE_MIN,
  PRECISION_MAX,
  RAPPEL_JOURS,
  type AvisPc,
  type Exercice,
  type MotifAnnulation,
  type StatutExercice,
} from "../../../domain/exercices";
import { TYPES_RISQUE } from "../../../domain/risques";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import { formatDate, formatDateTime } from "../../format";
import { btn, useSpace } from "../space";
import { ErreurChargement } from "../suiviPlan";
import { useToast } from "../useToast";
import { Badge, Chips, Empty, Field, PageHead, Panel, type Tone } from "../ui";

const TON: Record<StatutExercice, Tone> = { prevu: "info", lance: "success", annule: "neutral" };

export default function ExercicesPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [annee] = useState(() => new Date().getFullYear());
  const [vue, setVue] = useState<string>(String(annee));
  const exercices = useExercices(Number(vue));
  const programmeur = can(user, "exercice:programmer");
  // PCF de la Protection civile (module 1) : avis sur les exercices de son territoire (le serveur le vérifie aussi).
  const protectionCivile = user?.role_code === "directeur_module" && user.module_numero === 1 && can(user, "exercice:avis");
  const [ouvert, setOuvert] = useState(false);

  return (
    <div className="rc-page">
      <PageHead title={t("ex.title")} lead={t(protectionCivile ? "ex.leadPc" : "ex.lead")}
        leadPlus={<p>{t("ex.leadPlus", { n: RAPPEL_JOURS })}</p>} />
      {programmeur && (
        <Panel>
          <details className="pro-plus" open={ouvert} onToggle={(e) => setOuvert((e.currentTarget as HTMLDetailsElement).open)}>
            <summary>{t("ex.new")}</summary>
            {ouvert && <Programmer onDone={() => setOuvert(false)} />}
          </details>
        </Panel>
      )}
      <Chips<string>
        label={t("ex.year")}
        value={vue}
        onChange={setVue}
        options={[annee, annee + 1].map((a) => ({ value: String(a), label: t("ex.yearOf", { annee: a }) }))}
      />
      {exercices.error && <ErreurChargement message={exercices.error} onReload={exercices.reload} />}
      {!exercices.data && !exercices.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {exercices.data?.length === 0 && <Empty>{t("ex.empty")}</Empty>}
      {exercices.data && exercices.data.length > 0 && (
        <ul className="op-list">
          {exercices.data.map((e) => (
            <li key={e.id}>
              <LigneExercice e={e} gerable={programmeur && e.territoire_id === user?.territoire_id}
                avisable={protectionCivile && e.territoire_id === user?.territoire_id}
                rapportLisible={can(user, "rapport:lire")} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Programmer({ onDone }: { onDone: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [min] = useState(() => aujourdhuiChamp());
  const [date, setDate] = useState("");
  const [type, setType] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!date || !type) {
      setErreur(t("ex.missing"));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await exerciceActions.programmer(date, type);
      notify(t("ex.ok"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("ex.date")} hint={t("ex.dateHint")}>
        <input className="pro-input" type="date" min={min} required value={date} onChange={(e) => setDate(e.target.value)} />
      </Field>
      <Field label={t("ex.type")} wide>
        <Chips<string> label={t("ex.type")} value={type} onChange={setType}
          options={TYPES_RISQUE.map((c) => ({ value: c, label: t(`zr.type.${c}`) }))} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !date || !type}>
          {pending ? t("ex.doing") : t("ex.do")}
        </button>
      </div>
    </form>
  );
}

function LigneExercice({ e, gerable, avisable, rapportLisible }: {
  e: Exercice;
  gerable: boolean;
  avisable: boolean;
  rapportLisible: boolean;
}) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  const [annulation, setAnnulation] = useState(false);
  const [avis, setAvis] = useState(false);
  const jourVenu = e.date_prevue <= aujourdhuiChamp();
  const prevu = e.statut === "prevu";
  const arrete = e.arrete_le !== null;

  async function arreter() {
    if (!window.confirm(t("ex.arreterConfirm"))) return;
    setPending(true);
    try {
      await exerciceActions.arreter(e.id);
      notify(t("ex.arreteOk"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  // Avis toujours manquant (exercice programmé avant la correction, PCF désigné ensuite…) : l'autorité le redemande.
  async function relancerAvis() {
    setPending(true);
    try {
      await exerciceActions.relancerAvis(e.id);
      notify(t("ex.avis.relanceOk"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  async function lancer() {
    if (!window.confirm(t("ex.launchConfirm", { type: t(`zr.type.${e.type_code}`) }))) return;
    setPending(true);
    try {
      await exerciceActions.lancer(e.id);
      notify(t("ex.launched"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="pro-callout">
      <p>
        <strong>{formatDate(e.date_prevue, lang)}</strong> · {t(`zr.type.${e.type_code}`)}{" "}
        <Badge tone={TON[e.statut]}>{t(`ex.statut.${e.statut}`)}</Badge>
      </p>
      <p className="pro-sub">
        {tc(e.territoire_nom)}
        {e.plan_id && (
          <>
            {" · "}
            <Link to={`/pro/plans?id=${e.plan_id}`}>{t("ex.plan", { ref: e.plan_reference ?? "" })}</Link>
          </>
        )}
        {e.motif_annulation && ` · ${t(`ex.motif.${e.motif_annulation}`)}${e.precision_annulation ? ` — ${e.precision_annulation}` : ""}`}
      </p>
      {e.avis_pc ? (
        <p className="pro-sub">
          {t("ex.avis.label")} :{" "}
          <Badge tone={e.avis_pc === "favorable" ? "success" : "warning"}>{t(`ex.avis.${e.avis_pc}`)}</Badge>{" "}
          {t("ex.avis.par", { nom: e.avis_par ?? "", date: e.avis_le ? formatDateTime(e.avis_le, lang) : "" })}
          {e.avis_precision && ` — ${e.avis_precision}`}
        </p>
      ) : (
        prevu && <p className="pro-sub"><Badge tone="warning">{t("ex.avis.attendu")}</Badge></p>
      )}
      {arrete && e.arrete_le && (
        <p className="pro-sub">{t("ex.arretePar", { nom: e.arrete_par ?? "", date: formatDateTime(e.arrete_le, lang) })}</p>
      )}
      {e.plan_id && (
        <p className="pro-sub">
          {e.rapport_id && e.rapport_reference
            ? rapportLisible
              ? <Link to={`/pro/rapports?id=${e.rapport_id}`}>{t("ex.rapport", { ref: e.rapport_reference })}</Link>
              : t("ex.rapport", { ref: e.rapport_reference })
            : t("ex.rapportAttendu")}
        </p>
      )}
      {avisable && prevu && !arrete && (
        <div className="pro-form__actions">
          <button type="button" className={btn(space, e.avis_pc ? "soft" : "primary", true)} onClick={() => setAvis((v) => !v)}>
            {t(e.avis_pc ? "ex.avis.change" : "ex.avis.give")}
          </button>
        </div>
      )}
      {avis && avisable && prevu && !arrete && <DonnerAvis e={e} onDone={() => setAvis(false)} />}
      {gerable && prevu && (
        <div className="pro-form__actions">
          {arrete ? (
            <button type="button" className={btn(space, "primary", true)} disabled={pending || !jourVenu} onClick={lancer}
              title={jourVenu ? undefined : t("ex.notYet")}>
              {t("ex.launch")}
            </button>
          ) : (
            <button type="button" className={btn(space, "primary", true)} disabled={pending || !e.avis_pc} onClick={arreter}
              title={e.avis_pc ? undefined : t("ex.attendreAvis")}>
              {t("ex.arreter")}
            </button>
          )}
          {!arrete && !e.avis_pc && (
            <button type="button" className={btn(space, "soft", true)} disabled={pending} onClick={relancerAvis}>
              {t("ex.avis.relancer")}
            </button>
          )}
          <button type="button" className={btn(space, "soft", true)} onClick={() => setAnnulation((v) => !v)}>
            {t("ex.cancel")}
          </button>
        </div>
      )}
      {gerable && prevu && !arrete && !e.avis_pc && <p className="pro-sub">{t("ex.attendreAvis")}</p>}
      {gerable && prevu && arrete && !jourVenu && <p className="pro-sub">{t("ex.notYet")}</p>}
      {annulation && <Annuler e={e} onDone={() => setAnnulation(false)} />}
    </div>
  );
}

/** PCF de la Protection civile : avis en puces ; réserves en choix rapides et dictée (obligatoires pour des réserves). */
function DonnerAvis({ e, onDone }: { e: Exercice; onDone: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [avis, setAvis] = useState<AvisPc | "">(e.avis_pc ?? "");
  const [precision, setPrecision] = useState(e.avis_precision ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!avis) return;
    if (avis === "reserves" && precision.trim().length < PRECISION_AUTRE_MIN) {
      setErreur(t("ex.avis.precisionRequired", { min: PRECISION_AUTRE_MIN }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await exerciceActions.avis(e.id, avis, precision.trim());
      notify(t("ex.avis.ok"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("ex.avis.label")} wide>
        <Chips<AvisPc | ""> label={t("ex.avis.label")} value={avis} onChange={setAvis}
          options={AVIS_PC.map((a) => ({ value: a, label: t(`ex.avis.${a}`) }))} />
      </Field>
      <Field label={t("ex.avis.precision")} wide>
        <PhrasesRapides groupe="avisExercice" value={precision} onChange={setPrecision} maxLength={PRECISION_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !avis}>{t("ex.avis.do")}</button>
      </div>
    </form>
  );
}

function Annuler({ e, onDone }: { e: Exercice; onDone: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifAnnulation | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!motif) return;
    if (motif === "autre" && precision.trim().length < PRECISION_AUTRE_MIN) {
      setErreur(t("ex.precisionRequired", { min: PRECISION_AUTRE_MIN }));
      return;
    }
    setPending(true);
    try {
      await exerciceActions.annuler(e.id, motif, precision.trim());
      notify(t("ex.cancelled"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("ex.motifLabel")} wide>
        <Chips<MotifAnnulation | ""> label={t("ex.motifLabel")} value={motif} onChange={setMotif}
          options={MOTIFS_ANNULATION.map((m) => ({ value: m, label: t(`ex.motif.${m}`) }))} />
      </Field>
      <Field label={t("ex.precision")} wide>
        <PhrasesRapides groupe="annulationExercice" value={precision} onChange={setPrecision} maxLength={PRECISION_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "danger")} disabled={pending || !motif}>{t("ex.cancelDo")}</button>
      </div>
    </form>
  );
}
