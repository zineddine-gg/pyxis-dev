// Évacuations (OC-12 C2, D28, BF42, RG-O44) : composants partagés par l'écran des évacuations et l'onglet
// « Évacuations » du suivi d'un plan. L3 (EQ02-452), choix de l'application :
// - l'autorité du plan décide seule : zone choisie SUR LA CARTE (zone à risque du référentiel, ou cercle dont elle
//   clique le centre et choisit le rayon), motif prédéfini et précision dictée, consignes à cocher, modules à prévenir
//   (cochés par défaut : 1, 2, 7, 12 et la santé si elle est mobilisée ; le module 1 toujours). Le même formulaire sert
//   au déclenchement du plan (`FormulaireEvacuation`) ; elle lève l'évacuation ;
// - la Protection civile ne propose plus : elle signale une évacuation « non faite » ou « pas commencée » (motif
//   prédéfini, précision dictée, position facultative), que l'autorité marque traitée ; les propositions enregistrées
//   avant L3 restent lisibles et l'autorité les décide ou les refuse ;
// - chaque module prévenu voit l'évacuation en cours avec sa carte et accuse réception.
// Le serveur vérifie les droits et les valeurs ; l'écran n'affiche que les actions qu'il permet (`peut_*`).

import { useState, type FormEvent, type ReactNode } from "react";
import { evacuationActions, useEvacuation, useEvacuationsDuPlan, useOptionsEvacuation, usePropositionZone } from "../../application/evacuations";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  CONSIGNES_EVACUATION,
  MODULE_SECOURS,
  MOTIFS_ANOMALIE,
  MOTIFS_EVACUATION,
  MOTIFS_LEVEE,
  MOTIFS_REFUS,
  MOTIFS_TRAITEMENT_ANOMALIE,
  NATURES_ANOMALIE,
  PRECISION_MAX,
  RAYONS_PROPOSES,
  RAYON_MAX,
  RAYON_MIN,
  basculerModule,
  communesChoisissables,
  enCours,
  modulesParDefaut,
  peutSaisir,
  precisionValide,
  rayonValide,
  type AnomalieEvacuation,
  type ConsigneEvacuation,
  type Evacuation,
  type EvacuationIn,
  type ListesEvacuation,
  type MotifAnomalie,
  type MotifEvacuation,
  type MotifLevee,
  type MotifRefus,
  type MotifTraitementAnomalie,
  type NatureAnomalie,
  type OptionsEvacuation,
  type OrigineZone,
  type PropositionZone,
} from "../../domain/evacuation";
import type { Coords } from "../../domain/geo";
import type { Plan } from "../../domain/orsec";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { ErreurChargement } from "./suiviPlan";
import { useToast } from "./useToast";
import { COULEUR_EVACUATION, TONE_EVACUATION, couchesEvacuations, zoneTexte, zoomPour } from "./evacuationsCarte";
import { Badge, Chips, Dl, Drawer, Empty, Field, Legend, ProMap, type MapPoint, type MapZone } from "./ui";
import { MAP_COLORS } from "../couleurs";
import "./suivi.css";

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

/** Motif traduit, suivi de la précision dictée. */
function motifAvecPrecision(t: Traduire, cle: string, precision: string): string {
  return [t(cle), precision.trim()].filter(Boolean).join(" : ");
}

/* ---------------------------------------------------------------- carte */

export function CarteEvacuations({ evacuations, onOpen, height = 320 }: { evacuations: Evacuation[]; onOpen?: (id: number) => void; height?: number }) {
  const { t } = useI18n();
  const couches = couchesEvacuations(evacuations, t, onOpen);
  if (couches.zones.length + couches.points.length === 0) return null;
  const etats = Array.from(new Set(evacuations.map((e) => e.etat)));
  return (
    <details className="pro-plus" open>
      <summary>{t("ev.map", { n: couches.zones.length + couches.points.length })}</summary>
      <div className="map-legend-row">
        <Legend items={etats.map((etat) => ({ color: COULEUR_EVACUATION[etat], label: t(`ev.etat.${etat}`) }))} />
      </div>
      <ProMap points={couches.points} zones={couches.zones} height={height} fit />
    </details>
  );
}

/** Carte d'une seule évacuation, centrée sur sa zone. */
function CarteEvacuation({ e }: { e: Evacuation }) {
  const { t } = useI18n();
  const couches = couchesEvacuations([e], t);
  if (couches.zones.length > 0) {
    const centre: Coords = [e.latitude as number, e.longitude as number];
    return <ProMap key={`${e.id}-${e.etat}`} height={240} center={centre} zoom={zoomPour(e.rayon_m ?? 500)} zones={couches.zones} points={[]} />;
  }
  if (couches.points.length > 0) {
    return (
      <>
        <p className="pro-sub">{t("ev.mapNone")}</p>
        <ProMap key={`${e.id}-${e.etat}`} height={240} center={couches.points[0].pos} zoom={13} points={couches.points} />
      </>
    );
  }
  return null;
}

/* ---------------------------------------------------------------- liste */

export function ListeEvacuations({ evacuations, onOpen, avecPlan = true }: { evacuations: Evacuation[]; onOpen: (id: number) => void; avecPlan?: boolean }) {
  const { t, lang } = useI18n();
  return (
    <ul className="op-list">
      {evacuations.map((e) => (
        <li key={e.id}>
          <button type="button" className={`op-row grav-${e.etat === "decidee" ? 4 : e.etat === "proposee" ? 3 : 1}`} onClick={() => onOpen(e.id)}>
            <span className="op-row__main">
              <span className="op-row__ref">
                {e.reference}
                {avecPlan && ` · ${e.plan.libelle}`}
              </span>
              <strong>{t("ev.where", { zone: zoneTexte(t, e), t: e.territoire.nom })}</strong>
              <span className="op-row__desc">{t(`ev.motif.${e.motif_code}`)}</span>
              <span className="op-row__meta">
                {formatDateTime(e.decidee_le ?? e.proposee_le ?? e.cree_le, lang)} ·{" "}
                {t("ev.f.modules")} : {e.modules.map((m) => m.numero).join(", ")}
              </span>
            </span>
            <span className="op-row__side">
              {e.exercice && <Badge tone="info">{t("ev.exercise")}</Badge>}
              <Badge tone={TONE_EVACUATION[e.etat]}>{t(`ev.etat.${e.etat}`)}</Badge>
              {e.au_declenchement && <Badge tone="neutral">{t("l3.ev.auDeclenchement")}</Badge>}
              {e.anomalies_ouvertes > 0 && <Badge tone="danger">{t("l3.ano.badge", { n: e.anomalies_ouvertes })}</Badge>}
              {e.accuse && <Badge tone="success">{t("ev.ack.done")}</Badge>}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/* ---------------------------------------------------------------- détail */

export function EvacuationDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const { t } = useI18n();
  const detail = useEvacuation(id);
  const e = detail.data;
  return (
    <Drawer title={e ? `${e.reference} · ${zoneTexte(t, e)}` : t("ev.title")} onClose={onClose}>
      {detail.error && <ErreurChargement message={detail.error} onReload={detail.reload} />}
      {!e && !detail.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {e && <EvacuationDetail evacuation={e} />}
    </Drawer>
  );
}

function EvacuationDetail({ evacuation: e }: { evacuation: Evacuation }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [pending, setPending] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);

  async function agir(action: () => Promise<unknown>, ok: string) {
    setPending(true);
    setErreur(null);
    try {
      await action();
      notify(t(ok));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const etapes: string[] = [];
  const date = (d: string | null) => (d ? formatDateTime(d, lang) : "");
  if (e.proposee_par) etapes.push(t("ev.h.proposee", { who: e.proposee_par.nom_complet, f: e.proposee_par.fonction, date: date(e.proposee_le) }));
  if (e.etat === "retiree" && e.proposee_par) etapes.push(t("ev.h.retiree"));
  if (e.decidee_par)
    etapes.push(
      t(e.proposee_par ? "ev.h.decidee" : e.au_declenchement ? "l3.ev.h.declenchement" : "ev.h.direct", {
        who: e.decidee_par.nom_complet,
        f: e.decidee_par.fonction,
        date: date(e.decidee_le),
      }),
    );
  if (e.refusee_par) etapes.push(t("ev.h.refusee", { who: e.refusee_par.nom_complet, f: e.refusee_par.fonction, date: date(e.refusee_le) }));
  if (e.levee_le)
    etapes.push(
      e.levee_motif_code === "plan_leve" || !e.levee_par
        ? t("ev.h.leveePlan", { date: date(e.levee_le) })
        : t("ev.h.levee", { who: e.levee_par.nom_complet, f: e.levee_par.fonction, date: date(e.levee_le) }),
    );

  const consignes = e.consignes.map((c) => t(`ev.consigne.${c}`));

  return (
    <div className="op-drawer suivi-detail">
      <div className="op-drawer__badges">
        <Badge tone={TONE_EVACUATION[e.etat]}>{t(`ev.etat.${e.etat}`)}</Badge>
        {e.exercice && <Badge tone="info">{t("ev.exercise")}</Badge>}
        <Badge tone="neutral">{e.territoire.nom}</Badge>
      </div>
      <p className="pro-sub">{t("ev.choice")}</p>
      <section aria-label={t("ev.f.zone")}>
        <CarteEvacuation e={e} />
      </section>
      <Dl
        items={[
          [t("ev.f.plan"), e.plan.libelle],
          [t("ev.f.territory"), e.territoire.nom],
          [t("ev.f.zone"), zoneTexte(t, e)],
          [t("ev.f.reason"), <span key="motif" className="suivi-texte">{motifAvecPrecision(t, `ev.motif.${e.motif_code}`, e.precision)}</span>],
          [
            t("ev.f.instructions"),
            consignes.length || e.consigne_precision ? (
              <span key="consignes" className="suivi-texte">{[...consignes, e.consigne_precision].filter(Boolean).join(" ; ")}</span>
            ) : (
              "—"
            ),
          ],
          ...(e.refus_motif_code
            ? ([[t("ev.f.refusal"), <span key="refus" className="suivi-texte">{motifAvecPrecision(t, `ev.refus.${e.refus_motif_code}`, e.refus_precision)}</span>]] as [string, ReactNode][])
            : []),
          ...(e.levee_motif_code
            ? ([[t("ev.f.lifting"), <span key="levee" className="suivi-texte">{motifAvecPrecision(t, `ev.levee.${e.levee_motif_code}`, e.levee_precision)}</span>]] as [string, ReactNode][])
            : []),
          // Suite 10, tâche 70 : d'où vient la zone, et raison de la proposition (sous un repli : elle peut être longue).
          ...(e.zone_origine
            ? ([[t("zp.origineLabel"), (
                <span key="origine" className="suivi-texte">
                  {t(`zp.origine.${e.zone_origine}`)}
                  {e.zone_raison && (
                    <details className="pro-plus">
                      <summary>{t("zp.raisonProposition")}</summary>
                      <span dir="ltr">{e.zone_raison}</span>
                    </details>
                  )}
                </span>
              )]] as [string, ReactNode][])
            : []),
        ]}
      />

      <h4>{t("ev.f.modules")}</h4>
      <ul className="op-journal">
        {e.modules.map((m) => {
          const accuses = e.accuses.filter((x) => x.module_numero === m.numero);
          const nom = lang === "ar" && m.nom_arabe ? m.nom_arabe : m.nom;
          return (
            <li key={m.numero}>
              <span>
                <strong>{m.numero}</strong> · {nom}
                {(e.etat === "decidee" || e.etat === "levee") && (
                  <>
                    {" — "}
                    {accuses.length > 0
                      ? accuses.map((x) => t("ev.ackBy", { n: x.module_numero, t: x.territoire, who: x.par, date: formatDateTime(x.le, lang) }))
                          .join(" ; ")
                      : t("ev.ackWaiting", { n: m.numero })}
                  </>
                )}
              </span>
            </li>
          );
        })}
      </ul>

      <h4>{t("ev.history")}</h4>
      <ol className="op-journal">
        {etapes.map((texte) => (
          <li key={texte}>
            <span>{texte}</span>
          </li>
        ))}
      </ol>

      {(e.anomalies.length > 0 || e.peut_signaler) && (
        <>
          <h4>{t("l3.ano.title")}</h4>
          {e.anomalies.length === 0 && <p className="pro-sub">{t("l3.ano.none")}</p>}
          <ul className="op-journal">
            {e.anomalies.map((a) => (
              <li key={a.id}>
                <Anomalie anomalie={a} />
              </li>
            ))}
          </ul>
          {e.peut_signaler && <SignalementForm key={`s-${e.id}`} evacuation={e} />}
        </>
      )}

      {erreur && (
        <p className="pro-banner tone-danger is-compact" role="alert">
          {erreur}
        </p>
      )}
      <div className="s3-actions">
        {e.peut_accuser && (
          <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => agir(() => evacuationActions.accuser(e.id), "ev.ack.ok")}>
            {t("ev.ack.do")}
          </button>
        )}
        {e.accuse && <Badge tone="success">{t("ev.ack.done")}</Badge>}
        {e.peut_retirer && (
          <button type="button" className={btn(space, "soft")} disabled={pending} onClick={() => agir(() => evacuationActions.retirer(e.id), "ev.withdraw.ok")}>
            {t("ev.withdraw")}
          </button>
        )}
      </div>

      {e.peut_decider && <DecisionForm key={`d-${e.id}`} evacuation={e} />}
      {e.peut_decider && <MotifForm key={`r-${e.id}`} evacuation={e} type="refus" />}
      {e.peut_lever && <MotifForm key={`l-${e.id}`} evacuation={e} type="levee" />}
      {!e.peut_decider && !e.peut_lever && enCours(e) && !e.peut_accuser && !e.peut_retirer && !e.peut_signaler && <p className="pro-sub">{t("ev.readOnly")}</p>}
      {!enCours(e) && <p className="pro-sub">{t("ev.closed")}</p>}
    </div>
  );
}

/* ---------------------------------------------------------------- L3 : évacuation non faite */

/** Une anomalie signalée par la Protection civile : nature, motif, auteur ; traitement par l'autorité. */
function Anomalie({ anomalie: a }: { anomalie: AnomalieEvacuation }) {
  const { t, lang } = useI18n();
  return (
    <div className="suivi-texte">
      <span className="op-drawer__badges">
        <Badge tone={a.ouverte ? "danger" : "success"}>{t(a.ouverte ? "l3.ano.ouverte" : "l3.ano.traitee")}</Badge>
        <Badge tone="warning">{t(`l3.ano.nature.${a.nature}`)}</Badge>
        {a.exercice && <Badge tone="info">{t("ev.exercise")}</Badge>}
      </span>
      <strong>{a.reference}</strong> · {motifAvecPrecision(t, `l3.ano.motif.${a.motif_code}`, a.precision)}
      <br />
      {t("l3.ano.par", {
        who: a.signalee_par?.nom_complet ?? "—",
        f: a.signalee_par?.fonction ?? "",
        date: formatDateTime(a.signalee_le, lang),
      })}
      {a.latitude !== null && a.longitude !== null && ` · ${t("l3.ano.position", { lat: a.latitude.toFixed(5), lng: a.longitude.toFixed(5) })}`}
      {!a.ouverte && a.traitement_motif_code && (
        <>
          <br />
          {t("l3.ano.traiteePar", {
            who: a.traitee_par?.nom_complet ?? "—",
            date: a.traitee_le ? formatDateTime(a.traitee_le, lang) : "",
            motif: motifAvecPrecision(t, `l3.ano.traitement.${a.traitement_motif_code}`, a.traitement_precision),
          })}
        </>
      )}
      {a.peut_traiter && <TraitementForm key={`t-${a.id}`} anomalie={a} />}
    </div>
  );
}

/** PCO ou PCF de la Protection civile : l'évacuation n'est pas faite ou pas commencée ; motif prédéfini, précision
 *  dictée (obligatoire pour « autre »), position facultative cliquée sur la carte. */
function SignalementForm({ evacuation: e }: { evacuation: Evacuation }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [nature, setNature] = useState<NatureAnomalie | "">("");
  const [motif, setMotif] = useState<MotifAnomalie | "">("");
  const [precision, setPrecision] = useState("");
  const [position, setPosition] = useState<Coords | null>(null);
  const [ouvert, setOuvert] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (!ouvert) {
    return (
      <div className="s3-actions">
        <button type="button" className={btn(space, "danger")} onClick={() => setOuvert(true)}>
          {t("l3.ano.signaler")}
        </button>
      </div>
    );
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!nature) return setErreur(t("l3.ano.errNature"));
    if (!motif || !precisionValide(motif, precision)) return setErreur(t("ev.form.errPrecision", { max: PRECISION_MAX }));
    setPending(true);
    setErreur(null);
    try {
      await evacuationActions.signaler(e.id, {
        nature,
        motif_code: motif,
        precision: precision.trim(),
        latitude: position?.[0] ?? null,
        longitude: position?.[1] ?? null,
      });
      notify(t("l3.ano.ok"));
      setOuvert(false);
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const centre: Coords | undefined =
    position ??
    (e.latitude !== null && e.longitude !== null
      ? [e.latitude, e.longitude]
      : e.territoire_latitude !== null && e.territoire_longitude !== null
        ? [e.territoire_latitude, e.territoire_longitude]
        : undefined);
  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t("l3.ano.signaler")}</strong>
      <p className="pro-sub is-wide">{t("l3.ano.lead")}</p>
      <Field label={t("l3.ano.nature")} wide>
        <Chips<NatureAnomalie | "">
          label={t("l3.ano.nature")}
          value={nature}
          onChange={setNature}
          options={NATURES_ANOMALIE.map((n) => ({ value: n, label: t(`l3.ano.nature.${n}`) }))}
        />
      </Field>
      <Field label={t("ev.form.motif")} wide>
        <Chips<MotifAnomalie | "">
          label={t("ev.form.motif")}
          value={motif}
          onChange={setMotif}
          options={MOTIFS_ANOMALIE.map((m) => ({ value: m, label: t(`l3.ano.motif.${m}`) }))}
        />
      </Field>
      <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      <div className="is-wide">
        <p className="pro-sub">{t("l3.ano.positionHint")}</p>
        <ProMap
          points={position ? [{ id: "position", pos: position, color: MAP_COLORS.danger, label: t("l3.ano.positionLabel") }] : []}
          zones={
            e.latitude !== null && e.longitude !== null && e.rayon_m
              ? [{ id: "zone", pos: [e.latitude, e.longitude], radius: e.rayon_m, color: COULEUR_EVACUATION[e.etat], label: zoneTexte(t, e) }]
              : []
          }
          height={220}
          center={centre}
          zoom={14}
          onPick={setPosition}
        />
        {position && (
          <button type="button" className={btn(space, "soft")} onClick={() => setPosition(null)}>
            {t("l3.ano.positionClear")}
          </button>
        )}
      </div>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="button" className={btn(space, "soft")} disabled={pending} onClick={() => setOuvert(false)}>
          {t("common.cancel")}
        </button>
        <button type="submit" className={btn(space, "danger")} disabled={pending || !nature || !motif}>
          {pending ? t("ev.form.sending") : t("l3.ano.envoyer")}
        </button>
      </div>
    </form>
  );
}

/** L'autorité du plan marque l'anomalie traitée : motif prédéfini et précision dictée. */
function TraitementForm({ anomalie: a }: { anomalie: AnomalieEvacuation }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifTraitementAnomalie | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!motif || !precisionValide(motif, precision)) return setErreur(t("ev.form.errPrecision", { max: PRECISION_MAX }));
    setPending(true);
    setErreur(null);
    try {
      await evacuationActions.traiter(a.id, motif, precision.trim());
      notify(t("l3.ano.traiterOk"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t("l3.ano.traiter")}</strong>
      <Field label={t("l3.ano.traitementMotif")} wide>
        <Chips<MotifTraitementAnomalie | "">
          label={t("l3.ano.traitementMotif")}
          value={motif}
          onChange={setMotif}
          options={MOTIFS_TRAITEMENT_ANOMALIE.map((m) => ({ value: m, label: t(`l3.ano.traitement.${m}`) }))}
        />
      </Field>
      <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !motif}>
          {pending ? t("ev.form.sending") : t("l3.ano.traiter")}
        </button>
      </div>
    </form>
  );
}

/* ---------------------------------------------------------------- choix communs */

function ModulesACocher({ modules, value, onChange }: { modules: { numero: number; nom: string; nom_arabe: string; mobilise?: boolean }[]; value: number[]; onChange: (v: number[]) => void }) {
  const { t, lang } = useI18n();
  return (
    <fieldset className="pro-fieldset is-wide">
      <legend className="pro-field__label">{t("ev.form.modules")}</legend>
      <p className="pro-sub">{t("ev.form.modulesHint")}</p>
      <div className="pro-choice-grid">
        {/* Lot 0 (18/12) : seuls les modules mobilisés du plan peuvent être prévenus (le serveur refuse les autres). */}
        {modules.filter((m) => m.mobilise !== false || m.numero === MODULE_SECOURS).map((m) => {
          const coche = m.numero === MODULE_SECOURS || value.includes(m.numero);
          return (
            <label key={m.numero} className={`pro-choice${coche ? " is-active" : ""}`}>
              <input type="checkbox" checked={coche} disabled={m.numero === MODULE_SECOURS} onChange={() => onChange(basculerModule(value, m.numero))} />
              <span>
                {m.numero} · {lang === "ar" && m.nom_arabe ? m.nom_arabe : m.nom}
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

function ConsignesACocher({ value, onChange }: { value: ConsigneEvacuation[]; onChange: (v: ConsigneEvacuation[]) => void }) {
  const { t } = useI18n();
  const basculer = (c: ConsigneEvacuation) => onChange(value.includes(c) ? value.filter((x) => x !== c) : [...value, c]);
  return (
    <fieldset className="pro-fieldset is-wide">
      <legend className="pro-field__label">{t("ev.form.consignes")}</legend>
      <div className="pro-choice-grid">
        {CONSIGNES_EVACUATION.map((c) => (
          <label key={c} className={`pro-choice${value.includes(c) ? " is-active" : ""}`}>
            <input type="checkbox" checked={value.includes(c)} onChange={() => basculer(c)} />
            <span>{t(`ev.consigne.${c}`)}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/* ---------------------------------------------------------------- décision, refus, levée */

/** L'autorité décide une proposition : modules prévenus (ceux proposés, modifiables) et consignes. */
function DecisionForm({ evacuation: e }: { evacuation: Evacuation }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const options = useOptionsEvacuation(e.plan.id, true);
  const [modules, setModules] = useState<number[]>(e.modules.map((m) => m.numero));
  const [consignes, setConsignes] = useState<ConsigneEvacuation[]>(e.consignes);
  const [precision, setPrecision] = useState(e.consigne_precision);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (precision.trim().length > PRECISION_MAX) {
      setErreur(t("ev.form.errPrecision", { max: PRECISION_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await evacuationActions.decider(e.id, { modules, consignes, consigne_precision: precision.trim() });
      notify(t("ev.dec.okDecide"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const listeModules = options.data?.modules ?? e.modules;
  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t("ev.dec.title")}</strong>
      <ModulesACocher modules={listeModules} value={modules} onChange={setModules} />
      <ConsignesACocher value={consignes} onChange={setConsignes} />
      <Field label={t("ev.form.consignePrecision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "danger")} disabled={pending}>
          {pending ? t("ev.form.sending") : t("ev.dec.decide")}
        </button>
      </div>
    </form>
  );
}

/** Refus (proposition) ou levée (évacuation en cours) : motif prédéfini et précision dictée. */
function MotifForm({ evacuation: e, type }: { evacuation: Evacuation; type: "refus" | "levee" }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const codes = (type === "refus" ? MOTIFS_REFUS : MOTIFS_LEVEE) as readonly string[];
  const [motif, setMotif] = useState<string>("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!motif || !precisionValide(motif, precision)) {
      setErreur(t("ev.form.errPrecision", { max: PRECISION_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      if (type === "refus") await evacuationActions.refuser(e.id, motif as MotifRefus, precision.trim());
      else await evacuationActions.lever(e.id, motif as MotifLevee, precision.trim());
      notify(t(type === "refus" ? "ev.dec.okRefuse" : "ev.lift.ok"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t(type === "refus" ? "ev.dec.refuse" : "ev.lift.title")}</strong>
      <Field label={t(type === "refus" ? "ev.f.refusal" : "ev.f.lifting")} wide>
        <Chips<string> label={t(type === "refus" ? "ev.f.refusal" : "ev.f.lifting")} value={motif} onChange={setMotif}
          options={codes.map((c) => ({ value: c, label: t(`ev.${type}.${c}`) }))} />
      </Field>
      <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, type === "refus" ? "soft" : "primary")} disabled={pending || !motif}>
          {pending ? t("ev.form.sending") : t(type === "refus" ? "ev.dec.refuse" : "ev.lift.do")}
        </button>
      </div>
    </form>
  );
}

/* ---------------------------------------------------------------- décision de l'autorité */

type Mode = "referentiel" | "cercle";

/** L'autorité décide une évacuation pendant le plan (L3 : la Protection civile ne propose plus). */
export function EvacuationForm({ planId, options, onDone }: { planId: number; options: OptionsEvacuation; onDone?: () => void }) {
  const { t } = useI18n();
  return (
    <FormulaireEvacuation
      listes={options}
      niveau={options.plan.niveau}
      // Suite 10, tâche 70 : zone proposée (IA ou règles) ; coupée pendant un exercice (IA d'aide muette, lot 1).
      proposition={options.plan.exercice ? null : { plan: planId }}
      exercice={options.plan.exercice}
      titre={t("ev.newDecide")}
      libelleEnvoi={t("ev.form.submitDecide")}
      onEnvoyer={async (data) => {
        await evacuationActions.creer(planId, data);
        return t("ev.form.okDecide");
      }}
      onDone={onDone}
    />
  );
}

type FormulaireProps = {
  listes: ListesEvacuation;
  /** Niveau du plan (« wilaya » : choix de la commune évacuée). */
  niveau: string;
  titre: string;
  libelleEnvoi: string;
  /** Envoie la décision ; renvoie le message à afficher. Une erreur reste affichée dans le formulaire. */
  onEnvoyer: (data: EvacuationIn) => Promise<string>;
  onDone?: () => void;
  /** Texte au-dessus du formulaire (déclenchement). */
  intro?: ReactNode;
  enAttente?: string;
  /** Suite 10, tâche 70 : d'où demander la zone proposée (demande acceptée ou plan) ; null : pas de proposition. */
  proposition?: { demande: number } | { plan: number } | null;
  /** Exercice : la proposition est coupée (lot 1) ; l'écran le dit. */
  exercice?: boolean;
};

/** Zone sur la carte, motif, consignes, modules : décision pendant le plan ou au déclenchement (L3). */
export function FormulaireEvacuation({ listes: options, niveau, titre, libelleEnvoi, onEnvoyer, onDone, intro, enAttente, proposition = null, exercice = false }: FormulaireProps) {
  const { t } = useI18n();
  const propose = usePropositionZone(proposition);
  // Suite 10, tâche 70 : « appliquee » (zone pré-remplie depuis la proposition) ou « refusee » ; rien tant qu'elle
  // n'est pas arrivée.
  const [etatProposition, setEtatProposition] = useState<"attente" | "appliquee" | "refusee">("attente");
  const space = useSpace();
  const { notify } = useToast();
  const [mode, setMode] = useState<Mode>(options.zones.length > 0 ? "referentiel" : "cercle");
  const [zoneId, setZoneId] = useState<number | null>(null);
  const [centre, setCentre] = useState<Coords | null>(null);
  const [rayon, setRayon] = useState("500");
  const [communeId, setCommuneId] = useState<number | null>(null);
  const [motif, setMotif] = useState<MotifEvacuation | "">("");
  const [precision, setPrecision] = useState("");
  const [consignes, setConsignes] = useState<ConsigneEvacuation[]>([]);
  const [consignePrecision, setConsignePrecision] = useState("");
  const [modules, setModules] = useState<number[]>(modulesParDefaut(options));
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const planWilaya = niveau === "wilaya";
  const p = propose.data ?? null;

  function appliquer(z: PropositionZone) {
    if (z.mode === "zone" && z.zone_id !== null && options.zones.some((o) => o.id === z.zone_id)) {
      setMode("referentiel");
      setZoneId(z.zone_id);
    } else if (z.latitude !== null && z.longitude !== null) {
      setMode("cercle");
      setCentre([z.latitude, z.longitude]);
      if (z.rayon_m !== null) setRayon(String(z.rayon_m));
    }
    setEtatProposition("appliquee");
    setErreur(null);
  }
  // La proposition pré-remplit la zone une seule fois, à son arrivée (jamais le motif : décision 7 du 19/12).
  if (p && etatProposition === "attente") appliquer(p);

  function refuser() {
    setEtatProposition("refusee");
    setZoneId(null);
    setCentre(null);
    setRayon("500");
    setMode(options.zones.length > 0 ? "referentiel" : "cercle");
  }

  /** Origine de la zone envoyée : gardée telle quelle, modifiée, refusée, ou tracée sans proposition. */
  function origine(): OrigineZone {
    if (!p) return "manuelle";
    if (etatProposition === "refusee") return p.origine === "ia" ? "ia_refusee" : "regles_refusee";
    const memeZone =
      p.mode === "zone"
        ? mode === "referentiel" && zoneId === p.zone_id
        : mode === "cercle" && centre !== null && centre[0] === p.latitude && centre[1] === p.longitude && Number(rayon) === p.rayon_m;
    return `${p.origine}_${memeZone ? "gardee" : "modifiee"}` as OrigineZone;
  }
  // Plan de wilaya : une zone de commune fixe la commune évacuée ; une zone de wilaya limite le choix à ses communes.
  const zoneChoisie = mode === "referentiel" ? (options.zones.find((z) => z.id === zoneId) ?? null) : null;
  const communeDeLaZone = zoneChoisie?.territoire_type === "commune" ? zoneChoisie.territoire : null;
  const choixCommunes = communesChoisissables(options, zoneChoisie);
  const communeEnvoyee = planWilaya && communeId !== null && choixCommunes.some((c) => c.id === communeId) ? communeId : null;

  // Carte : zones du référentiel (cliquables en mode « zone »), zone choisie ou cercle tracé.
  const zone = options.zones.find((z) => z.id === zoneId) ?? null;
  const cercles: MapZone[] = [];
  const points: MapPoint[] = [];
  if (mode === "referentiel") {
    for (const z of options.zones) {
      const choisie = z.id === zoneId;
      const couleur = choisie ? MAP_COLORS.danger : MAP_COLORS.neutral;
      const onClick = () => setZoneId(z.id);
      if (z.latitude !== null && z.longitude !== null && z.rayon_m) {
        cercles.push({ id: `z-${z.id}`, pos: [z.latitude, z.longitude], radius: z.rayon_m, color: couleur, label: z.libelle, sub: z.territoire, solid: choisie, onClick, direct: true });
      } else if (z.territoire_latitude !== null && z.territoire_longitude !== null) {
        points.push({ id: `z-${z.id}`, pos: [z.territoire_latitude, z.territoire_longitude], color: couleur, label: z.libelle, sub: z.territoire, size: 8, onClick, direct: true });
      }
    }
  } else if (centre) {
    const r = Number(rayon);
    if (rayonValide(rayon)) cercles.push({ id: "cercle", pos: centre, radius: r, color: MAP_COLORS.danger, label: t("ev.zone.circle", { r }), solid: true });
    points.push({ id: "centre", pos: centre, color: MAP_COLORS.info, label: t("ev.legend.newCenter") });
  }
  const centreCarte: Coords | undefined =
    centre ??
    (zone && zone.latitude !== null && zone.longitude !== null
      ? [zone.latitude, zone.longitude]
      : options.centre_latitude !== null && options.centre_longitude !== null
        ? [options.centre_latitude, options.centre_longitude]
        : undefined);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (mode === "referentiel" && zoneId === null) return setErreur(t("ev.form.errZone"));
    if (mode === "cercle" && !centre) return setErreur(t("ev.form.errCenter"));
    if (mode === "cercle" && !rayonValide(rayon)) return setErreur(t("ev.form.errRadius", { min: RAYON_MIN, max: RAYON_MAX }));
    if (!motif || !precisionValide(motif, precision) || consignePrecision.trim().length > PRECISION_MAX)
      return setErreur(t("ev.form.errPrecision", { max: PRECISION_MAX }));
    setPending(true);
    setErreur(null);
    try {
      const message = await onEnvoyer({
        ...(mode === "referentiel"
          ? { zone_id: zoneId }
          : { latitude: centre?.[0] ?? null, longitude: centre?.[1] ?? null, rayon_m: Number(rayon) }),
        commune_id: communeEnvoyee,
        motif_code: motif,
        precision: precision.trim(),
        consignes,
        consigne_precision: consignePrecision.trim(),
        modules,
        zone_origine: origine(),
        zone_raison: p ? p.raison : "",
      });
      notify(message);
      onDone?.();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{titre}</strong>
      {intro}
      {exercice && <p className="pro-callout tone-neutral is-wide">{t("zp.exercice")}</p>}
      {proposition && propose.loading && !p && <p className="pro-sub is-wide" role="status">{t("zp.chargement")}</p>}
      {proposition && propose.error && <p className="pro-sub is-wide">{t("zp.indisponible")}</p>}
      {p && (
        <PropositionZoneBloc
          proposition={p}
          etat={etatProposition}
          modifiee={etatProposition === "appliquee" && origine().endsWith("_modifiee")}
          onRefuser={refuser}
          onReprendre={() => appliquer(p)}
        />
      )}
      <p className="pro-sub is-wide">{t("ev.choice")}</p>
      <Field label={t("ev.form.mode")} wide>
        <Chips<Mode>
          label={t("ev.form.mode")}
          value={mode}
          onChange={(m) => {
            setMode(m);
            setErreur(null);
          }}
          options={(["referentiel", "cercle"] as Mode[]).map((m) => ({ value: m, label: t(`ev.form.mode.${m}`) }))}
        />
      </Field>
      {mode === "referentiel" &&
        (options.zones.length === 0 ? (
          <p className="pro-sub is-wide">{t("ev.form.zonesNone")}</p>
        ) : (
          <Field label={t("ev.form.zone")} wide>
            <select className="pro-input" value={zoneId ?? ""} onChange={(ev) => setZoneId(ev.target.value ? Number(ev.target.value) : null)}>
              <option value="">{t("ev.form.zoneChoose")}</option>
              {options.zones.map((z) => (
                <option key={z.id} value={z.id}>
                  {z.libelle} · {z.territoire} · {t(`zr.type.${z.type_code}`)}
                </option>
              ))}
            </select>
          </Field>
        ))}
      <div className="is-wide">
        <p className="pro-sub">{t("ev.form.clickMap")}</p>
        <Legend
          items={[
            ...(mode === "referentiel" ? [{ color: MAP_COLORS.danger, label: t("ev.legend.zone") }] : []),
            ...(mode === "cercle" && centre ? [{ color: MAP_COLORS.info, label: t("ev.legend.newCenter") }] : []),
          ]}
        />
        <ProMap
          key={`${mode}-${zoneId ?? ""}`}
          points={points}
          zones={cercles}
          height={300}
          center={centreCarte}
          zoom={centre || zone ? 14 : planWilaya ? 9 : 12}
          onPick={mode === "cercle" ? setCentre : undefined}
        />
      </div>
      {mode === "cercle" && (
        <Field label={t("ev.form.radius")} hint={t("ev.form.radiusHint", { min: RAYON_MIN, max: RAYON_MAX })}>
          <input className="pro-input" type="number" min={RAYON_MIN} max={RAYON_MAX} step={50} value={rayon} onChange={(ev) => setRayon(ev.target.value)} />
          <span className="renfort-suggestions">
            {RAYONS_PROPOSES.map((r) => (
              <button key={r} type="button" className={rayon === String(r) ? "is-active" : ""} aria-pressed={rayon === String(r)} onClick={() => setRayon(String(r))}>
                {r} m
              </button>
            ))}
          </span>
        </Field>
      )}
      {planWilaya && communeDeLaZone && <p className="pro-sub is-wide">{t("ev.form.communeOfZone", { c: communeDeLaZone })}</p>}
      {planWilaya && !communeDeLaZone && (
        <Field label={t("ev.form.commune")}>
          <select className="pro-input" value={communeEnvoyee ?? ""} onChange={(ev) => setCommuneId(ev.target.value ? Number(ev.target.value) : null)}>
            <option value="">{t("ev.form.communeAuto")}</option>
            {choixCommunes.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nom}
              </option>
            ))}
          </select>
        </Field>
      )}
      <Field label={t("ev.form.motif")} wide>
        <Chips<MotifEvacuation | "">
          label={t("ev.form.motif")}
          value={motif}
          onChange={setMotif}
          options={MOTIFS_EVACUATION.map((m) => ({ value: m, label: t(`ev.motif.${m}`) }))}
        />
      </Field>
      <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <PhrasesRapides groupe="precisionEvacuation" value={precision} onChange={setPrecision} maxLength={PRECISION_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      <ConsignesACocher value={consignes} onChange={setConsignes} />
      <Field label={t("ev.form.consignePrecision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={consignePrecision} onChange={setConsignePrecision} />
      </Field>
      <ModulesACocher modules={options.modules} value={modules} onChange={setModules} />
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "danger")} disabled={pending || !motif}>
          {pending ? (enAttente ?? t("ev.form.sending")) : libelleEnvoi}
        </button>
      </div>
    </form>
  );
}

/** Suite 10, tâche 70 : la zone proposée, sa raison écrite, le niveau ThinkHazard (cité, licence CC-BY) et les données
 * manquantes ; l'autorité la garde (rien à faire), la modifie sur la carte, ou la refuse. */
function PropositionZoneBloc({ proposition: p, etat, modifiee, onRefuser, onReprendre }: { proposition: PropositionZone; etat: "attente" | "appliquee" | "refusee"; modifiee: boolean; onRefuser: () => void; onReprendre: () => void }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const raison = lang === "ar" && p.raison_ar ? p.raison_ar : p.raison;
  const raisonEnFrancais = lang === "ar" && !p.raison_ar;
  const aleas = p.thinkhazard ? Object.keys(p.thinkhazard.aleas).map((a) => t(`zp.alea.${a}`)).join(", ") : "";
  const manquantes = [...p.donnees_manquantes.map((m) => t(`zp.manque.${m}`)), ...p.donnees_manquantes_ia];
  return (
    <section className="pro-callout tone-info is-wide zone-proposee" aria-label={t(`zp.titre.${p.origine}`)}>
      <strong>{t(`zp.titre.${p.origine}`)}</strong>
      {p.origine === "regles" && <p className="pro-sub">{t("zp.regles.pourquoi")}</p>}
      {raisonEnFrancais && <p className="pro-sub">{t("zp.raisonFrSeulement")}</p>}
      <p dir={raisonEnFrancais ? "ltr" : undefined}>{raison}</p>
      {/* Suite 11, tâche 82 : le rayon reste une proposition de l'application, à confirmer par l'autorité. */}
      {p.mode === "cercle" && p.rayon_m != null && (
        <p className="pro-sub"><strong>{t("s11.zone.rayonAConfirmer", { rayon: p.rayon_m })}</strong></p>
      )}
      {p.thinkhazard?.niveau && (
        <>
          <p className="pro-sub">
            {t("zp.niveau", { niveau: t(`zp.niveau.${p.thinkhazard.niveau}`) })} ({aleas}) · {p.thinkhazard.citation}
          </p>
          {/* ThinkHazard ne donne qu'un niveau par wilaya (division 37883 pour Béjaïa). */}
          <p className="pro-sub"><small>{t("s11.zone.niveauWilaya", { division: p.thinkhazard.division })}</small></p>
        </>
      )}
      {manquantes.length > 0 && (
        <details className="pro-plus">
          <summary>{t("zp.manquantes")} ({manquantes.length})</summary>
          <ul className="pro-list">
            {manquantes.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </details>
      )}
      {etat === "appliquee" && <p className="pro-sub">{modifiee ? t("zp.modifiee") : t("zp.preRemplie")}</p>}
      {etat === "refusee" && <p className="pro-sub">{t("zp.refusee")}</p>}
      <div className="s3-actions">
        {etat === "refusee" ? (
          <button type="button" className={btn(space, "soft")} onClick={onReprendre}>
            {t("zp.reprendre")}
          </button>
        ) : (
          <button type="button" className={btn(space, "soft")} onClick={onRefuser}>
            {t("zp.refuser")}
          </button>
        )}
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------- onglet du suivi du plan */

export function EvacuationsPlanVue({ plan }: { plan: Plan }) {
  const { t } = useI18n();
  const { user } = useAuth();
  const space = useSpace();
  const liste = useEvacuationsDuPlan(plan.id);
  const saisie = peutSaisir(user, plan);
  const options = useOptionsEvacuation(plan.id, saisie);
  const [ouverte, setOuverte] = useState<number | null>(null);
  const [formulaire, setFormulaire] = useState(false);
  const evacuations = liste.data ?? [];

  return (
    <>
      <p className="pro-sub">{t("ev.choice")}</p>
      {/* Formulaire : seulement si le serveur l'ouvre à ce compte (options chargées sans refus). */}
      {options.data && !formulaire && (
        <div className="s3-actions">
          <button type="button" className={btn(space, "danger")} onClick={() => setFormulaire(true)}>
            {t("ev.newDecide")}
          </button>
        </div>
      )}
      {options.data && formulaire && <EvacuationForm planId={plan.id} options={options.data} onDone={() => setFormulaire(false)} />}
      {liste.error && <ErreurChargement message={liste.error} onReload={liste.reload} />}
      {!liste.data && !liste.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {liste.data && evacuations.length === 0 && <Empty>{t("ev.empty.plan")}</Empty>}
      <CarteEvacuations evacuations={evacuations} onOpen={setOuverte} height={280} />
      {evacuations.length > 0 && <ListeEvacuations evacuations={evacuations} onOpen={setOuverte} avecPlan={false} />}
      {ouverte && <EvacuationDrawer key={ouverte} id={ouverte} onClose={() => setOuverte(null)} />}
    </>
  );
}
