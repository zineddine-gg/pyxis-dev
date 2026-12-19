// IA3 : contrôle des évacuations par l'IA (loi 24-04, art. 3), en tête de l'écran des évacuations. L'IA signale au PCF
// une évacuation manquante, ou « non faite » déclarée par la Protection civile ; elle ne décide rien (aucune action
// automatique). À part des « évacuations non faites » de L3, signalées sur une évacuation précise (evacuations.tsx).
// Réservé à l'autorité du plan et à la Protection civile ; le serveur vérifie toujours les droits.

import { useState, type FormEvent } from "react";
import { useAuth } from "../../application/auth/useAuth";
import { evacuationActions, useAnomaliesIA } from "../../application/evacuations";
import { useI18n } from "../../application/i18n";
import { usePlansActifs } from "../../application/orsec";
import { errorMessage } from "../../application/useAsync";
import {
  MOTIFS_EVACUATION_NON_FAITE,
  PRECISION_MAX,
  peutDeclarerNonFaite,
  peutVerifierIA,
  precisionValide,
  type AnomalieEvacuationIA,
  type MotifEvacuationNonFaite,
} from "../../domain/evacuation";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { Badge, Chips, Field } from "./ui";
import { useToast } from "./useToast";

type Info = { tone: "success" | "warning" | "danger"; texte: string };

export function ControleIaEvacuations() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const space = useSpace();
  const toast = useToast();
  const plans = usePlansActifs();
  const anomalies = useAnomaliesIA();
  const [planId, setPlanId] = useState<number | null>(null);
  const [formOuvert, setFormOuvert] = useState(false);
  const [motif, setMotif] = useState<MotifEvacuationNonFaite | "">("");
  const [precision, setPrecision] = useState("");
  const [pending, setPending] = useState(false);
  const [info, setInfo] = useState<Info | null>(null);

  // Relecture des lots 0-1 : pendant un exercice, l'IA qui aide est muette (le serveur refuse, 409) : plans réels seulement.
  const verifiables = (plans.data ?? []).filter((p) => !p.exercice && peutVerifierIA(user, p));
  const choisi = verifiables.find((p) => p.id === planId) ?? (verifiables.length === 1 ? verifiables[0] : null);
  const peutDeclarer = verifiables.some((p) => peutDeclarerNonFaite(user, p));
  const liste = anomalies.data ?? [];
  const actives = liste.filter((a) => a.statut === "signalee").length;

  async function agir(action: () => Promise<Info>) {
    setPending(true);
    setInfo(null);
    try {
      setInfo(await action());
    } catch (err) {
      setInfo({ tone: "danger", texte: errorMessage(err) });
    } finally {
      setPending(false);
    }
  }

  const verifier = (id: number) =>
    agir(async () => {
      const res = await evacuationActions.verifierIA(id);
      toast.notify(t(!res.anomalie_detectee ? "evia.ok.rien" : res.deja_signalee ? "evia.ok.deja" : "evia.ok.detectee"));
      return { tone: res.anomalie_detectee ? "warning" : "success", texte: (lang === "ar" && res.raison_ar) || res.raison };
    });

  function declarer(ev: FormEvent) {
    ev.preventDefault();
    if (!choisi || !motif) return;
    if (!precisionValide(motif, precision)) {
      setInfo({ tone: "danger", texte: t("ev.form.errPrecision", { max: PRECISION_MAX }) });
      return;
    }
    void agir(async () => {
      const creee = await evacuationActions.declarerNonFaite(choisi.id, motif, precision.trim());
      setFormOuvert(false);
      setMotif("");
      setPrecision("");
      return { tone: "success", texte: t("evia.ok.declare", { ref: creee.reference }) };
    });
  }

  const acquitter = (a: AnomalieEvacuationIA) =>
    agir(async () => {
      await evacuationActions.acquitterIA(a.id);
      return { tone: "success", texte: t("evia.ok.acquitter", { ref: a.reference }) };
    });

  if (verifiables.length === 0 && liste.length === 0) return null;

  return (
    <section className="pro-callout" aria-label={t("evia.title")}>
      <span className="op-drawer__badges">
        <strong>{t("evia.title")}</strong>
        <Badge tone={actives > 0 ? "danger" : "neutral"}>{actives > 0 ? t("evia.actives", { n: actives }) : t("evia.aucune")}</Badge>
      </span>
      <p className="pro-sub">{t("evia.lead")}</p>

      {verifiables.length > 1 && (
        <Chips<string>
          label={t("evia.plan")}
          value={choisi ? String(choisi.id) : ""}
          onChange={(v) => setPlanId(Number(v))}
          options={verifiables.map((p) => ({ value: String(p.id), label: `${p.exercice ? `[${t("ev.exercise")}] ` : ""}${p.libelle} · ${p.type.libelle}` }))}
        />
      )}
      {verifiables.length > 0 && (
        <div className="s3-actions">
          <button type="button" className={btn(space, "primary")} disabled={pending || !choisi} onClick={() => choisi && verifier(choisi.id)}>
            {t(pending ? "evia.analyse" : "evia.verifier")}
          </button>
          {peutDeclarer && !formOuvert && (
            <button type="button" className={btn(space, "soft")} disabled={pending} onClick={() => setFormOuvert(true)}>
              {t("evia.declarer")}
            </button>
          )}
        </div>
      )}
      {anomalies.error && <p className="pro-banner tone-danger is-compact" role="alert">{anomalies.error}</p>}
      {info && <p className={`pro-banner tone-${info.tone} is-compact`} role="status">{info.texte}</p>}

      {formOuvert && peutDeclarer && (
        <form className="pro-form" onSubmit={declarer} noValidate>
          <strong className="is-wide">{t("evia.form.title")}</strong>
          <p className="pro-sub is-wide">{t("evia.form.lead")}</p>
          <Field label={t("evia.form.motif")} wide>
            <Chips<MotifEvacuationNonFaite | "">
              label={t("evia.form.motif")}
              value={motif}
              onChange={setMotif}
              options={MOTIFS_EVACUATION_NON_FAITE.map((m) => ({ value: m, label: t(`evia.motif.${m}`) }))}
            />
          </Field>
          <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
            <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
          </Field>
          <div className="pro-form__actions">
            <button type="button" className={btn(space, "soft")} disabled={pending} onClick={() => setFormOuvert(false)}>
              {t("common.cancel")}
            </button>
            <button type="submit" className={btn(space, "danger")} disabled={pending || !choisi || !motif}>
              {pending ? t("ev.form.sending") : t("evia.form.envoyer")}
            </button>
          </div>
        </form>
      )}

      {liste.length > 0 && (
        <ul className="op-journal">
          {liste.map((a) => (
            <li key={a.id}>
              <AnomalieIA anomalie={a} pending={pending} onAcquitter={() => acquitter(a)} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function AnomalieIA({ anomalie: a, pending, onAcquitter }: { anomalie: AnomalieEvacuationIA; pending: boolean; onAcquitter: () => void }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const texte = (fr: string, ar: string | null) => (lang === "ar" && ar) || fr;
  return (
    <div className="suivi-texte">
      <span className="op-drawer__badges">
        <strong>{a.reference}</strong>
        <Badge tone={a.type_anomalie === "evacuation_non_faite" ? "danger" : "warning"}>{t(`evia.type.${a.type_anomalie}`)}</Badge>
        <Badge tone={a.statut === "signalee" ? "warning" : "success"}>{t(`evia.statut.${a.statut}`)}</Badge>
        {a.exercice && <Badge tone="info">{t("ev.exercise")}</Badge>}
      </span>
      <p className="pro-sub">
        {a.plan.reference} · {a.territoire.nom} · {formatDateTime(a.signalee_le, lang)}
      </p>
      <p>{texte(a.raison, a.raison_ar)}</p>
      {a.recommandation_humaine && (
        <p className="pro-sub">
          <strong>{t("evia.attention")}</strong> {texte(a.recommandation_humaine, a.recommandation_humaine_ar)}
        </p>
      )}
      <p className="pro-note">
        {texte(a.mention_gouvernance, a.mention_gouvernance_ar)}
        {a.risques_loi_24_04.length > 0 && ` · ${t("evia.risques", { n: a.risques_loi_24_04.join(", ") })}`}
      </p>
      {a.acquittee_par && a.acquittee_le && (
        <p className="pro-sub">{t("evia.acquitteePar", { who: a.acquittee_par.nom_complet, date: formatDateTime(a.acquittee_le, lang) })}</p>
      )}
      {a.peut_acquitter && (
        <div className="s3-actions">
          <button type="button" className={btn(space, "soft")} disabled={pending} onClick={onAcquitter}>
            {t("evia.acquitter")}
          </button>
        </div>
      )}
    </div>
  );
}
