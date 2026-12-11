// L1 (11/12) : gravité d'un plan (normale ou critique) et rythme des points de situation qui en découle (choix de
// l'OC-13, délais réglés par l'administrateur ; la phase de relèvement prime). L'autorité du plan, ou son représentant,
// la change avec un motif prédéfini et une précision dictable.

import { useState, type FormEvent } from "react";
import { useI18n } from "../../application/i18n";
import { planActions } from "../../application/orsec";
import { errorMessage } from "../../application/useAsync";
import { GRAVITES_PLAN, MOTIFS_GRAVITE, type GravitePlan, type MotifGravite, type Plan } from "../../domain/orsec";
import { erreurMotif, PRECISION_AUTRE_MIN, PRECISION_MOTIF_MAX } from "../../domain/suiviPlan";
import TexteDictable from "../components/TexteDictable";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Chips, Drawer, Field } from "./ui";

type Traduire = (key: string, params?: Record<string, string | number>) => string;

/** 90 → « 1 h 30 », 15 → « 15 min » (mêmes textes que les points au niveau supérieur). */
function duree(t: Traduire, minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (!h) return t("psup.dur.m", { m });
  return m ? t("psup.dur.hm", { h, m: String(m).padStart(2, "0") }) : t("psup.dur.h", { h });
}

/** Badge de gravité et rythme des points (PCO → PCF, niveau supérieur) du plan. */
export function RythmePlan({ plan: p }: { plan: Plan }) {
  const { t } = useI18n();
  const gravite = p.gravite ?? "normale";
  const regime = p.regime ?? (p.phase === "rehabilitation" ? "releve" : gravite);
  return (
    <p className="pro-sub">
      <Badge tone={gravite === "critique" ? "danger" : "neutral"}>{t(`grav.badge.${gravite}`)}</Badge>{" "}
      {p.delai_point_minutes && p.delai_superieur_minutes
        ? t("grav.rythme", {
            r: t(`grav.regime.${regime}`),
            p: duree(t, p.delai_point_minutes),
            s: duree(t, p.delai_superieur_minutes),
          })
        : null}
      {p.phase === "rehabilitation" && gravite === "critique" && <> · {t("grav.releveNote")}</>}
    </p>
  );
}

/** Choix de la gravité au déclenchement (ou à l'acceptation d'une demande, avec « Selon le signalement »). */
export function ChoixGravite({
  value,
  onChange,
  auto = false,
}: {
  value: GravitePlan | "";
  onChange: (value: GravitePlan | "") => void;
  auto?: boolean;
}) {
  const { t } = useI18n();
  const options: { value: GravitePlan | ""; label: string }[] = [
    ...(auto ? [{ value: "" as const, label: t("grav.auto") }] : []),
    ...GRAVITES_PLAN.map((g) => ({ value: g, label: t(`grav.${g}`) })),
  ];
  return (
    <Field label={t("grav.label")} hint={t(auto ? "grav.demandeHint" : "grav.triggerHint")} wide>
      <Chips<GravitePlan | ""> label={t("grav.label")} value={value} onChange={onChange} options={options} />
    </Field>
  );
}

/** Bouton de l'autorité (ou de son représentant) : passer le plan en gravité critique, ou revenir en normale. */
export function ChangerGravite({ plan: p }: { plan: Plan }) {
  const { t } = useI18n();
  const [ouvert, setOuvert] = useState(false);
  if (!p.peut_gerer || p.etat !== "declenche") return null;
  const cible: GravitePlan = (p.gravite ?? "normale") === "critique" ? "normale" : "critique";
  return (
    <>
      <button type="button" className={`rc-btn ${cible === "critique" ? "rc-btn--danger" : "rc-btn--soft"}`} onClick={() => setOuvert(true)}>
        {t(cible === "critique" ? "grav.toCritique" : "grav.toNormale")}
      </button>
      {ouvert && <GraviteDialog plan={p} cible={cible} onClose={() => setOuvert(false)} />}
    </>
  );
}

function GraviteDialog({ plan, cible, onClose }: { plan: Plan; cible: GravitePlan; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  // Motifs proposés selon le sens : aggravation pour passer en critique, stabilisation pour revenir en normale.
  const proposes: readonly MotifGravite[] =
    cible === "critique" ? MOTIFS_GRAVITE.filter((m) => m !== "stabilisation") : (["stabilisation", "autre"] as const);
  const [motif, setMotif] = useState<string>("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const invalide = erreurMotif(motif, precision);
    if (invalide) {
      setErreur(invalide === "choisir" ? t("grav.motifError") : t("grav.precisionError", { min: PRECISION_AUTRE_MIN, max: PRECISION_MOTIF_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await planActions.changerGravite(plan.id, cible, motif as MotifGravite, precision.trim());
      notify(t("grav.done", { g: t(`grav.${cible}`) }));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t(cible === "critique" ? "grav.toCritique" : "grav.toNormale")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="gravite-form" className={btn(space, "primary")} disabled={pending}>
            {pending ? t("sp.sending") : t("grav.change")}
          </button>
        </div>
      }
    >
      <form id="gravite-form" className="pro-form" onSubmit={submit} noValidate>
        <p className="pro-sub is-wide">{t("grav.changeLead")}</p>
        <Field label={t("grav.motif")} hint={t("grav.motifHint")} wide>
          <Chips<string>
            label={t("grav.motif")}
            value={motif}
            onChange={setMotif}
            options={proposes.map((code) => ({ value: code, label: t(`grav.motif.${code}`) }))}
          />
        </Field>
        <Field label={t(motif === "autre" ? "grav.precisionAutre" : "grav.precision")} wide>
          <TexteDictable rows={2} maxLength={PRECISION_MOTIF_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      </form>
    </Drawer>
  );
}
