// L2 (11/12) : représentant du wali ou du président de l'APC pour la conduite de la crise (décret 19-59, art. 29 et
// 36 : le PCF est dirigé par l'autorité « ou son représentant »).
// - « Mon représentant » (wali, président de l'APC) : choisir un compte de son territoire dans la liste du serveur,
//   dates (30 jours au plus), motif en puces et précision facultative (choix rapides, dictée) ; liste et révocation.
// - Bandeau du représentant : « Vous représentez … jusqu'au … », sur tout l'espace professionnel pendant la délégation.

import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { useCandidatsDelegation, useDelegations, delegationActions } from "../../application/delegations";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import { delegationEnCours, type User } from "../../domain/auth";
import {
  DUREE_MAX_JOURS,
  erreurDelegation,
  MOTIFS_DELEGATION,
  PRECISION_AUTRE_MIN,
  PRECISION_DELEGATION_MAX,
  versChampDate,
  type DelegationAutorite,
  type EtatDelegation,
  type MotifDelegation,
} from "../../domain/delegations";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Chips, Empty, Field, Panel, type Tone } from "./ui";
import { useConfirmer } from "./useConfirmer";

const TON_ETAT: Record<EtatDelegation, Tone> = { a_venir: "info", en_cours: "success", expiree: "neutral", revoquee: "neutral" };

/* ---------------------------------------------------------------- bandeau du représentant */

export function BandeauDelegation({ user }: { user: User }) {
  const { t, tc, lang } = useI18n();
  if (!delegationEnCours(user) || !user.delegation) return null;
  const d = user.delegation;
  return (
    <p className="pro-banner tone-warning is-compact is-wide" role="status">
      <span>
        {t(`del.banner.${d.role_autorite}`, { territoire: tc(d.territoire_nom), nom: d.autorite_nom, fin: formatDateTime(d.fin, lang) })}
      </span>{" "}
      <Link to="/pro/plans">{t("del.banner.go")}</Link>
    </p>
  );
}

/* ---------------------------------------------------------------- section « Mon représentant » */

export function MonRepresentant() {
  const { t } = useI18n();
  const delegations = useDelegations();
  const [ouvert, setOuvert] = useState(false);
  const enCours = delegations.data?.find((d) => d.etat === "en_cours");
  return (
    <Panel title={t("del.title")}>
      <p className="pro-sub">{t("del.lead")}</p>
      <p className="pro-sub">{t("del.choice")}</p>
      {delegations.error && <p className="pro-banner tone-danger is-compact">{delegations.error}</p>}
      {enCours && <LigneDelegation d={enCours} revocable />}
      <details className="pro-plus" open={ouvert} onToggle={(e) => setOuvert((e.currentTarget as HTMLDetailsElement).open)}>
        <summary>{t("del.new")}</summary>
        {ouvert && <NouvelleDelegation onDone={() => setOuvert(false)} />}
      </details>
      <details className="pro-plus">
        <summary>{t("del.list")}</summary>
        {delegations.data && delegations.data.length === 0 && <Empty>{t("del.empty")}</Empty>}
        {delegations.data?.map((d) => <LigneDelegation key={d.id} d={d} revocable={d.etat === "en_cours" || d.etat === "a_venir"} />)}
      </details>
    </Panel>
  );
}

/** Délégations dont le compte est (ou a été) le représentant : lecture seule. */
export function MesDelegationsRecues() {
  const { t } = useI18n();
  const delegations = useDelegations();
  if (!delegations.data?.length) return null;
  return (
    <details className="pro-plus">
      <summary>{t("del.mine")}</summary>
      {delegations.data.map((d) => <LigneDelegation key={d.id} d={d} revocable={false} />)}
    </details>
  );
}

function LigneDelegation({ d, revocable }: { d: DelegationAutorite; revocable: boolean }) {
  const confirmer = useConfirmer();
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  const date = (iso: string) => formatDateTime(iso, lang);

  async function revoquer() {
    if (!(await confirmer(t("del.revokeConfirm", { nom: d.delegue_nom })))) return;
    setPending(true);
    try {
      await delegationActions.revoquer(d.id);
      notify(t("del.revoked"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="pro-callout">
      <p>
        <strong>{d.delegue_nom}</strong> · {tc(d.delegue_role_libelle)} <Badge tone={TON_ETAT[d.etat]}>{t(`del.etat.${d.etat}`)}</Badge>
      </p>
      <p className="pro-sub">
        {t("del.period", { debut: date(d.debut), fin: date(d.fin) })} · {t(`del.motif.${d.motif}`)}
        {d.precision && ` — ${d.precision}`}
      </p>
      {d.revoquee_le && <p className="pro-sub">{t("del.revokedBy", { date: date(d.revoquee_le), nom: d.revoquee_par ?? "" })}</p>}
      {revocable && (
        <div className="pro-form__actions">
          <button type="button" className={btn(space, "danger", true)} disabled={pending} onClick={revoquer}>
            {t("del.revoke")}
          </button>
        </div>
      )}
    </div>
  );
}

function NouvelleDelegation({ onDone }: { onDone: () => void }) {
  const { t, tc } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const candidats = useCandidatsDelegation();
  // Bornes calculées une fois à l'ouverture du formulaire : fin proposée dans deux jours.
  const [bornes] = useState(() => {
    const maintenant = new Date();
    return { min: versChampDate(maintenant), fin: versChampDate(new Date(maintenant.getTime() + 2 * 86_400_000)) };
  });
  const [delegue, setDelegue] = useState<number | null>(null);
  const [debut, setDebut] = useState("");
  const [fin, setFin] = useState(bornes.fin);
  const [motif, setMotif] = useState<MotifDelegation | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const min = bornes.min;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const cle = erreurDelegation({ delegue_id: delegue, debut, fin, motif, precision });
    if (cle) {
      setErreur(t(cle));
      return;
    }
    setErreur(null);
    setPending(true);
    try {
      await delegationActions.creer({
        delegue_id: delegue as number,
        ...(debut ? { debut: new Date(debut).toISOString() } : {}),
        fin: new Date(fin).toISOString(),
        motif: motif as MotifDelegation,
        precision: precision.trim(),
      });
      notify(t("del.ok"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  if (candidats.error) return <p className="pro-banner tone-danger is-compact">{candidats.error}</p>;
  if (!candidats.data) return null;
  if (candidats.data.length === 0) return <Empty>{t("del.noCandidates")}</Empty>;

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("del.delegue")} hint={t("del.delegueHint")} wide>
        <select className="pro-input" value={delegue ?? ""} onChange={(e) => setDelegue(Number(e.target.value) || null)}>
          <option value="">{t("del.pick")}</option>
          {candidats.data.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nom_complet} — {tc(c.role_libelle)}
              {c.module_numero ? ` (${t("s3.module", { n: c.module_numero })})` : ""}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t("del.debut")} hint={t("del.debutHint")}>
        <input className="pro-input" type="datetime-local" min={min} value={debut} onChange={(e) => setDebut(e.target.value)} />
      </Field>
      <Field label={t("del.fin")} hint={t("del.finHint", { n: DUREE_MAX_JOURS })}>
        <input className="pro-input" type="datetime-local" min={min} required value={fin} onChange={(e) => setFin(e.target.value)} />
      </Field>
      <Field label={t("del.motif")} wide>
        <Chips<MotifDelegation | "">
          label={t("del.motif")}
          value={motif}
          onChange={setMotif}
          options={MOTIFS_DELEGATION.map((m) => ({ value: m, label: t(`del.motif.${m}`) }))}
        />
      </Field>
      <Field label={t("del.precision")} hint={t("del.precisionHint", { min: PRECISION_AUTRE_MIN, max: PRECISION_DELEGATION_MAX })} wide>
        <PhrasesRapides groupe="delegation" value={precision} onChange={setPrecision} maxLength={PRECISION_DELEGATION_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_DELEGATION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !delegue || !motif}>
          {pending ? t("del.doing") : t("del.do")}
        </button>
      </div>
    </form>
  );
}
