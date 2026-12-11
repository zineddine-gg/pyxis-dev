// L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47).
// - L'autorité du territoire (président de l'APC, wali) programme un exercice : date et type de risque en puces ;
//   le serveur rappelle l'exercice 7 jours avant (choix de l'application) à l'autorité et au secrétaire général.
// - À partir de la date prévue, l'autorité lance l'exercice : le plan du type prévu est déclenché en exercice
//   (marqueur « [EXERCICE] » partout). Elle peut aussi l'annuler avec un motif en puces et une précision dictée.
// - Le secrétaire général et le wali (communes de sa wilaya) lisent le programme.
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
  MOTIFS_ANNULATION,
  PRECISION_AUTRE_MIN,
  PRECISION_MAX,
  RAPPEL_JOURS,
  type Exercice,
  type MotifAnnulation,
  type StatutExercice,
} from "../../../domain/exercices";
import { TYPES_RISQUE } from "../../../domain/risques";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import { formatDate } from "../../format";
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
  const [ouvert, setOuvert] = useState(false);

  return (
    <div className="rc-page">
      <PageHead title={t("ex.title")} lead={t("ex.lead")} leadPlus={<p>{t("ex.leadPlus", { n: RAPPEL_JOURS })}</p>} />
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
              <LigneExercice e={e} gerable={programmeur && e.territoire_id === user?.territoire_id} />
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

function LigneExercice({ e, gerable }: { e: Exercice; gerable: boolean }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  const [annulation, setAnnulation] = useState(false);
  const jourVenu = e.date_prevue <= aujourdhuiChamp();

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
      {gerable && e.statut === "prevu" && (
        <div className="pro-form__actions">
          <button type="button" className={btn(space, "primary", true)} disabled={pending || !jourVenu} onClick={lancer}
            title={jourVenu ? undefined : t("ex.notYet")}>
            {t("ex.launch")}
          </button>
          <button type="button" className={btn(space, "soft", true)} onClick={() => setAnnulation((v) => !v)}>
            {t("ex.cancel")}
          </button>
        </div>
      )}
      {gerable && e.statut === "prevu" && !jourVenu && <p className="pro-sub">{t("ex.notYet")}</p>}
      {annulation && <Annuler e={e} onDone={() => setAnnulation(false)} />}
    </div>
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
