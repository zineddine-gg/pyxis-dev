// L3 (EQ02-452) : mise en alerte d'un territoire par son autorité, sans déclencher le plan.
// - `AlertesAutoriteConsole` (console de l'autorité) : alertes en cours, « Mettre en alerte » (wali ou président de
//   l'APC, ou son représentant : type, motif prédéfini, précision dictée, exercice) et levée (motif prédéfini,
//   précision dictée) ; document à transmettre au ministre quand il n'a pas de compte (alerte de wilaya) ;
// - `BandeauxAlertesAutorite` (situation des modules) : territoires mis en alerte par leur autorité.
// Le serveur vérifie les droits et les valeurs ; l'écran n'affiche que les actions qu'il permet (`peut_lever`).

import { nomType } from "../../application/libelles";
import { useState, type FormEvent } from "react";
import { alerteAutoriteActions, useAlertesAutorite, useOptionsAlerte } from "../../application/alertesAutorite";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  MOTIFS_ALERTE,
  MOTIFS_LEVEE_ALERTE,
  typeAlertable,
  type AlerteAutorite,
  type MotifAlerte,
  type MotifLeveeAlerte,
} from "../../domain/alerteAutorite";
import { precisionValide, PRECISION_MAX } from "../../domain/evacuation";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Chips, Field } from "./ui";
import { useConfirmer } from "./useConfirmer";

/** Motif traduit, suivi de la précision dictée. */
function motifTexte(t: (k: string) => string, cle: string, precision: string): string {
  return [t(cle), precision.trim()].filter(Boolean).join(" : ");
}

/** Console de l'autorité : alertes en cours et « Mettre en alerte » (`peutMettre` : wali ou président de l'APC). */
export function AlertesAutoriteConsole({ peutMettre }: { peutMettre: boolean }) {
  const { t } = useI18n();
  const space = useSpace();
  const alertes = useAlertesAutorite();
  const [formulaire, setFormulaire] = useState(false);
  const liste = alertes.data ?? [];
  if (!peutMettre && liste.length === 0) return null;

  return (
    <section className="op-section" aria-label={t("l3.al.title")}>
      <h2 className="op-h2">{t("l3.al.title")}</h2>
      <p className="pro-sub">{t("l3.al.lead")}</p>
      {alertes.error && <p className="pro-banner tone-danger is-compact">{alertes.error}</p>}
      {liste.length === 0 && alertes.data && <p className="pro-sub">{t("l3.al.none")}</p>}
      <ul className="op-list">
        {liste.map((a) => (
          <li key={a.id}>
            <AlerteLigne alerte={a} />
          </li>
        ))}
      </ul>
      {peutMettre && !formulaire && (
        <div className="s3-actions">
          <button type="button" className={btn(space, "primary")} onClick={() => setFormulaire(true)}>
            {t("l3.al.mettre")}
          </button>
        </div>
      )}
      {peutMettre && formulaire && <MettreEnAlerteForm onDone={() => setFormulaire(false)} />}
    </section>
  );
}

function AlerteLigne({ alerte: a }: { alerte: AlerteAutorite }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  const [levee, setLevee] = useState(false);
  return (
    <div className="pro-callout tone-warning">
      <div className="op-drawer__badges">
        <Badge tone="warning">{t("l3.al.enAlerte")}</Badge>
        {a.exercice && <Badge tone="info">{t("ev.exercise")}</Badge>}
        {a.a_transmettre && <Badge tone="danger">{t("l3.al.aTransmettre")}</Badge>}
      </div>
      <strong>
        {a.reference} · {a.territoire.nom} · {nomType(t, lang, a.type_code, a.type_libelle)}
      </strong>
      <p className="pro-sub">
        {t("l3.al.par", { f: a.mise_par, date: formatDateTime(a.debut, lang) })} ·{" "}
        {motifTexte(t, `l3.al.motif.${a.motif_code}`, a.precision)}
      </p>
      {a.ministre_prevenus !== null && (
        <p className="pro-sub">{a.a_transmettre ? t("l3.al.ministreSansCompte") : t("l3.al.ministrePrevenu")}</p>
      )}
      <div className="s3-actions">
        {a.a_transmettre && (
          <button
            type="button"
            className={btn(space, "soft")}
            onClick={() => alerteAutoriteActions.telecharger(a).catch((err) => fail(errorMessage(err)))}
          >
            {t("l3.al.pdf")}
          </button>
        )}
        {a.peut_lever && !levee && (
          <button type="button" className={btn(space, "soft")} onClick={() => setLevee(true)}>
            {t("l3.al.lever")}
          </button>
        )}
      </div>
      {a.peut_lever && levee && <LeverAlerteForm alerte={a} onDone={() => setLevee(false)} />}
    </div>
  );
}

function MettreEnAlerteForm({ onDone }: { onDone: () => void }) {
  const confirmer = useConfirmer();
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const options = useOptionsAlerte(true);
  const [type, setType] = useState("");
  const [motif, setMotif] = useState<MotifAlerte | "">("");
  const [precision, setPrecision] = useState("");
  const [exercice, setExercice] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const choisi = options.data?.types.find((ty) => ty.code === type);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!type) return setErreur(t("l3.al.errType"));
    if (!motif || !precisionValide(motif, precision)) return setErreur(t("ev.form.errPrecision", { max: PRECISION_MAX }));
    const territoire = options.data?.territoire.nom ?? "";
    if (!(await confirmer(t(exercice ? "l3.al.confirmExercice" : "l3.al.confirm", { t: territoire, type: choisi ? nomType(t, lang, choisi.code, choisi.libelle) : type })))) return;
    setPending(true);
    setErreur(null);
    try {
      const a = await alerteAutoriteActions.mettre({ type_code: type, motif_code: motif, precision: precision.trim(), exercice });
      notify(t(a.a_transmettre ? "l3.al.okATransmettre" : "l3.al.ok", { ref: a.reference }));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t("l3.al.mettre")}</strong>
      <p className="pro-sub is-wide">{t("l3.al.formLead")}</p>
      {options.error && <p className="pro-banner tone-danger is-compact is-wide">{options.error}</p>}
      <Field label={t("l3.al.type")} wide>
        <select className="pro-input" value={type} onChange={(ev) => setType(ev.target.value)}>
          <option value="">{t("l3.al.typeChoose")}</option>
          {options.data?.types.map((ty) => (
            <option key={ty.code} value={ty.code} disabled={!typeAlertable(ty, exercice)}>
              {ty.code} — {nomType(t, lang, ty.code, ty.libelle)}
              {ty.plan_actif
                ? ` (${t("l3.al.typePlan")})`
                : ty.en_alerte
                  ? ` (${t("l3.al.typeAlerte")})`
                  : exercice && ty.bloque_exercice
                    ? ` (${t("l3.al.typeExercice")})`
                    : ""}
            </option>
          ))}
        </select>
      </Field>
      {choisi && !choisi.consignes && <p className="pro-sub is-wide">{t("l3.al.sansConsignes")}</p>}
      <Field label={t("ev.form.motif")} wide>
        <Chips<MotifAlerte | "">
          label={t("ev.form.motif")}
          value={motif}
          onChange={setMotif}
          options={MOTIFS_ALERTE.filter((m) => m in (options.data?.motifs ?? {})).map((m) => ({ value: m, label: t(`l3.al.motif.${m}`) }))}
        />
      </Field>
      <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      <label className="pro-check is-wide">
        <input
          type="checkbox"
          checked={exercice}
          onChange={(ev) => {
            setExercice(ev.target.checked);
            // Le type choisi peut ne plus être permis pour cette nature d'alerte : on le retire.
            if (choisi && !typeAlertable(choisi, ev.target.checked)) setType("");
          }}
        />
        <i aria-hidden="true" />
        <span>{t("ev.exercise")}</span>
      </label>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="button" className={btn(space, "soft")} disabled={pending} onClick={onDone}>
          {t("common.cancel")}
        </button>
        <button type="submit" className={btn(space, "danger")} disabled={pending || !type || !motif}>
          {pending ? t("ev.form.sending") : t("l3.al.envoyer")}
        </button>
      </div>
    </form>
  );
}

function LeverAlerteForm({ alerte: a, onDone }: { alerte: AlerteAutorite; onDone: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifLeveeAlerte | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!motif || !precisionValide(motif, precision)) return setErreur(t("ev.form.errPrecision", { max: PRECISION_MAX }));
    setPending(true);
    setErreur(null);
    try {
      await alerteAutoriteActions.lever(a.id, motif, precision.trim());
      notify(t("l3.al.leveeOk", { ref: a.reference }));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("l3.al.leveeMotif")} wide>
        <Chips<MotifLeveeAlerte | "">
          label={t("l3.al.leveeMotif")}
          value={motif}
          onChange={setMotif}
          options={MOTIFS_LEVEE_ALERTE.map((m) => ({ value: m, label: t(`l3.al.levee.${m}`) }))}
        />
      </Field>
      <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="button" className={btn(space, "soft")} disabled={pending} onClick={onDone}>
          {t("common.cancel")}
        </button>
        <button type="submit" className={btn(space, "primary")} disabled={pending || !motif}>
          {pending ? t("ev.form.sending") : t("l3.al.lever")}
        </button>
      </div>
    </form>
  );
}

/** Situation des modules : territoires mis en alerte par leur autorité (sans plan). */
export function BandeauxAlertesAutorite() {
  const { t, lang } = useI18n();
  const alertes = useAlertesAutorite();
  return (
    <>
      {(alertes.data ?? []).map((a) => (
        <p key={`alerte-autorite-${a.id}`} className="pro-banner tone-warning" role="status">
          <strong>{t("l3.al.bandeau", { t: a.territoire.nom, type: a.type_libelle })}</strong>{" "}
          <span>
            {t("l3.al.bandeauSuite", { date: formatDateTime(a.debut, lang) })}
            {a.exercice && ` · ${t("ev.exercise")}`}
          </span>
        </p>
      ))}
    </>
  );
}
