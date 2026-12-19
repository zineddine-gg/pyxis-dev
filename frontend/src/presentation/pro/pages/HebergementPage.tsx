// L6 (EQ02-455), PARTIE SOUMISE À UN ORDRE DE CHANGEMENT : sites d'hébergement provisoire du module 7 (décret 19-59,
// art. 16 ; loi 24-04, art. 68). Écran à part, pour pouvoir le retirer sans toucher au reste de L6.
// - Le PCF du module 7 recense les sites de son territoire d'après les documents de la Protection civile (nom,
//   capacité, référence du document). Rien n'est pré-rempli : sans document, la liste reste vide.
// - Pendant un plan qui mobilise le module 7, son PCO ou son PCF ouvre un site, tient son occupation et le ferme ;
//   l'autorité et le secrétaire général lisent les totaux (sites ouverts, capacité, occupation).

import { useState, type FormEvent } from "react";
import { hebergementActions, useHebergementPlan, useSitesHebergement } from "../../../application/hebergement";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { usePlansActifs } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import {
  CAPACITE_MAX,
  MOTIFS_RETRAIT,
  NOM_MAX,
  SOURCE_MAX,
  type MotifRetrait,
  type SiteDuPlan,
  type SiteHebergement,
} from "../../../domain/hebergement";
import { formatDateTime } from "../../format";
import { btn, useSpace } from "../space";
import { ErreurChargement } from "../suiviPlan";
import { useToast } from "../useToast";
import { Badge, Chips, Empty, Field, Meter, PageHead, Panel } from "../ui";
import { useConfirmer } from "../useConfirmer";

const MODULE_HEBERGEMENT = 7;

export default function HebergementPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const module7 = user?.module_numero === MODULE_HEBERGEMENT && can(user, "hebergement:gerer");
  const recense = module7 && user?.role_code === "directeur_module";
  const sites = useSitesHebergement();
  const plans = usePlansActifs();
  const [planId, setPlanId] = useState<string>("");
  const [ajout, setAjout] = useState(false);
  const plan = planId || (plans.data?.length === 1 ? String(plans.data[0].id) : "");

  return (
    <div className="rc-page">
      <PageHead title={t("hb.title")} lead={t("hb.lead")} leadPlus={<p>{t("hb.leadPlus")}</p>} />
      {plans.data && plans.data.length > 0 && (
        <Panel title={t("hb.duringPlan")}>
          <Chips<string> label={t("hb.plan")} value={plan} onChange={setPlanId}
            options={plans.data.map((p) => ({ value: String(p.id), label: `${p.reference}${p.exercice ? ` · ${t("hb.exercise")}` : ""}` }))} />
          {plan && <OccupationPlan planId={Number(plan)} gerable={module7} />}
        </Panel>
      )}
      <Panel title={t("hb.sites")}>
        {sites.error && <ErreurChargement message={sites.error} onReload={sites.reload} />}
        {sites.data?.length === 0 && <Empty>{t("hb.empty")}</Empty>}
        {sites.data?.map((s) => <LigneSite key={s.id} s={s} retirable={recense} />)}
        {recense && (
          <details className="pro-plus" open={ajout} onToggle={(e) => setAjout((e.currentTarget as HTMLDetailsElement).open)}>
            <summary>{t("hb.add")}</summary>
            {ajout && <AjouterSite onDone={() => setAjout(false)} />}
          </details>
        )}
      </Panel>
    </div>
  );
}

function OccupationPlan({ planId, gerable }: { planId: number; gerable: boolean }) {
  const { t } = useI18n();
  const heb = useHebergementPlan(planId);
  if (heb.error) return <ErreurChargement message={heb.error} onReload={heb.reload} />;
  if (!heb.data) return <p className="pro-sub">{t("s3.loading")}</p>;
  const h = heb.data;
  return (
    <>
      <p className="pro-sub">
        {t("hb.totals", { ouverts: h.sites_ouverts, occupation: h.occupation, capacite: h.capacite_ouverte })}
      </p>
      {h.sites.length === 0 && <Empty>{t("hb.empty")}</Empty>}
      {h.sites.map((s) => <LigneSitePlan key={s.site.id} planId={planId} s={s} gerable={gerable} />)}
    </>
  );
}

function LigneSitePlan({ planId, s, gerable }: { planId: number; s: SiteDuPlan; gerable: boolean }) {
  const confirmer = useConfirmer();
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [valeur, setValeur] = useState(String(s.occupation));
  const [pending, setPending] = useState(false);

  async function faire(action: () => Promise<unknown>, ok: string) {
    setPending(true);
    try {
      await action();
      notify(t(ok));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  function enregistrer(e: FormEvent) {
    e.preventDefault();
    const n = Number(valeur);
    if (!Number.isInteger(n) || n < 0 || n > s.site.capacite) {
      fail(t("hb.occupationInvalid", { max: s.site.capacite }));
      return;
    }
    void faire(() => hebergementActions.occupation(planId, s.site.id, n), "hb.saved");
  }

  return (
    <div className="pro-callout">
      <p>
        <strong>{s.site.nom}</strong> · {t("hb.capacity", { n: s.site.capacite })}{" "}
        <Badge tone={s.ouvert ? "success" : "neutral"}>{t(s.ouvert ? "hb.open" : "hb.closed")}</Badge>
      </p>
      {s.ouvert && (
        <>
          <Meter value={s.occupation} max={s.site.capacite} label={t("hb.occupationOf", { n: s.occupation, max: s.site.capacite })} />
          <p className="pro-sub">
            {t("hb.occupationOf", { n: s.occupation, max: s.site.capacite })}
            {s.maj_le && ` · ${formatDateTime(s.maj_le, lang)}`}
          </p>
        </>
      )}
      {gerable && !s.ouvert && (
        <div className="pro-form__actions">
          <button type="button" className={btn(space, "primary", true)} disabled={pending}
            onClick={() => faire(() => hebergementActions.ouvrir(planId, s.site.id), "hb.opened")}>
            {t("hb.doOpen")}
          </button>
        </div>
      )}
      {gerable && s.ouvert && (
        <form className="pro-form" onSubmit={enregistrer} noValidate>
          <Field label={t("hb.occupation")} hint={t("hb.occupationHint", { max: s.site.capacite })}>
            <input className="pro-input" type="number" inputMode="numeric" min={0} max={s.site.capacite} value={valeur}
              onChange={(e) => setValeur(e.target.value)} />
          </Field>
          <div className="pro-form__actions">
            <button type="submit" className={btn(space, "primary", true)} disabled={pending}>{t("hb.save")}</button>
            <button type="button" className={btn(space, "soft", true)} disabled={pending}
              onClick={async () => (await confirmer(t("hb.closeConfirm", { nom: s.site.nom }))) &&
                faire(() => hebergementActions.fermer(planId, s.site.id), "hb.closedOk")}>
              {t("hb.doClose")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function LigneSite({ s, retirable }: { s: SiteHebergement; retirable: boolean }) {
  const { t, tc } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [retrait, setRetrait] = useState(false);
  const [motif, setMotif] = useState<MotifRetrait | "">("");

  async function retirer() {
    if (!motif) return;
    try {
      await hebergementActions.retirer(s.id, motif);
      notify(t("hb.removed"));
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  return (
    <div className="pro-callout">
      <p>
        <strong>{s.nom}</strong> · {tc(s.territoire_nom)} · {t("hb.capacity", { n: s.capacite })}
      </p>
      <p className="pro-sub">{t("hb.source", { doc: s.source_document })}</p>
      {retirable && !retrait && (
        <div className="pro-form__actions">
          <button type="button" className={btn(space, "soft", true)} onClick={() => setRetrait(true)}>{t("hb.remove")}</button>
        </div>
      )}
      {retrait && (
        <div className="pro-form">
          <Chips<MotifRetrait | ""> label={t("hb.removeWhy")} value={motif} onChange={setMotif}
            options={MOTIFS_RETRAIT.map((m) => ({ value: m, label: t(`hb.motif.${m}`) }))} />
          <div className="pro-form__actions">
            <button type="button" className={btn(space, "danger", true)} disabled={!motif} onClick={retirer}>{t("hb.removeDo")}</button>
          </div>
        </div>
      )}
    </div>
  );
}

function AjouterSite({ onDone }: { onDone: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [nom, setNom] = useState("");
  const [capacite, setCapacite] = useState("");
  const [source, setSource] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const n = Number(capacite);
    if (nom.trim().length < 3 || !Number.isInteger(n) || n < 1 || n > CAPACITE_MAX || source.trim().length < 5) {
      setErreur(t("hb.invalid"));
      return;
    }
    setPending(true);
    try {
      await hebergementActions.ajouter({ nom: nom.trim(), capacite: n, source_document: source.trim() });
      notify(t("hb.added"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <p className="pro-sub is-wide">{t("hb.addLead")}</p>
      <Field label={t("hb.nom")} wide>
        <input className="pro-input" maxLength={NOM_MAX} value={nom} onChange={(e) => setNom(e.target.value)} />
      </Field>
      <Field label={t("hb.capacite")}>
        <input className="pro-input" type="number" inputMode="numeric" min={1} max={CAPACITE_MAX} value={capacite}
          onChange={(e) => setCapacite(e.target.value)} />
      </Field>
      <Field label={t("hb.document")} hint={t("hb.documentHint")} wide>
        <input className="pro-input" maxLength={SOURCE_MAX} value={source} onChange={(e) => setSource(e.target.value)} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending}>{t("hb.addDo")}</button>
      </div>
    </form>
  );
}
