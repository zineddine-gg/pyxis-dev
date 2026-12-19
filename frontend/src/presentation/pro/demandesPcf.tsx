// L4 (EQ02-453, tâche A) : les PCF parlent aux PCF et déploient les agents ; les PCO demandent (décision de
// l'utilisateur du 11/12 ; décret 19-59, art. 32 et 39 pour la demande du PCO à son PCF, le reste est un choix de
// l'application).
// - « Demandes à traiter » du PCF : renforts demandés à son module par la Protection civile (validés par le PCF de
//   celle-ci) et demandes d'agents et de moyens de ses PCO ; il choisit les agents par leur nom (un agent déjà en
//   mission ne part pas), joint des moyens de son inventaire avec les quantités, et envoie ; ou refuse avec un motif.
// - Formulaire du PCO : un nombre d'agents, des moyens de l'inventaire de son module avec les quantités, un motif
//   prédéfini et une précision dictée.
// - Fil des messages entre PCF d'un plan (onglet du suivi du plan) : phrase prédéfinie et précision dictée.
// Le serveur reste juge des droits : un refus s'affiche tel qu'il le renvoie.

import { useState } from "react";
import {
  demandesPcfActions,
  useDecisionsPcf,
  useDemandesInternesATraiter,
  useFilPcf,
  useOptionsDemandeInterne,
  useRenfortsADecider,
  useRessourcesPcf,
} from "../../application/demandesPcf";
import { useI18n } from "../../application/i18n";
import { errorMessage, useAsync } from "../../application/useAsync";
import { suiviGpsApi } from "../../data/suiviGpsApi";
import { ordonnerParProximite } from "../../domain/suiviGps";
import { ilYa } from "./suiviGpsCarte";
import {
  MOTIFS_DECISION_PCF,
  MOTIFS_DEMANDE_INTERNE,
  MOTIFS_REFUS_PCF,
  NB_AGENTS_MAX,
  PHRASES_MESSAGE_PCF,
  PRECISION_PCF_MAX,
  agentEnvoyable,
  agentOccupe,
  demandeComplete,
  moyenChoisissable,
  quantiteOk,
  resumeMoyens,
  type DemandeInterne,
  type DemandeInterneRecue,
  type EtatDemandeInterne,
  type MotifDecisionPcf,
  type MotifDemandeInterne,
  type MotifRefusPcf,
  type MoyenChoisi,
  type MoyenInventaire,
  type PhraseMessagePcf,
} from "../../domain/demandesPcf";
import type { Intervention, Plan, RenfortRecu } from "../../domain/orsec";
import type { SignalementDuPlan } from "./espacePlanEtat";
import { erreurMotif, PRECISION_AUTRE_MIN } from "../../domain/suiviPlan";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { LieuRenfort, MissionsListe } from "./renforts";
import { btn, useSpace } from "./space";
import { BadgeExercice, BandeauExercice } from "./marqueExercice";
import { Badge, Chips, Drawer, Empty, Field, type Tone } from "./ui";
import { useToast } from "./useToast";
import "./renforts.css";

type Urgence = "immediat" | "des_que_possible";

/** Ce que le PCF traite : un renfort d'un autre module, ou une demande d'un de ses PCO. */
type Cible = { nature: "renfort"; renfort: RenfortRecu } | { nature: "interne"; demande: DemandeInterneRecue };

const refDe = (c: Cible) => (c.nature === "renfort" ? c.renfort.demande_reference : c.demande.reference);

const TON_DEMANDE: Record<EtatDemandeInterne, Tone> = {
  a_traiter: "warning",
  servie: "success",
  refusee: "danger",
  annulee: "neutral",
};

/** Moyens choisis : identifiant → quantité saisie (texte du champ). */
type Choix = Map<number, string>;

function versMoyens(choix: Choix, moyens: MoyenInventaire[]): MoyenChoisi[] | "invalide" {
  const out: MoyenChoisi[] = [];
  for (const [id, valeur] of choix) {
    const m = moyens.find((x) => x.id === id);
    const q = Number(valeur);
    if (!m || !quantiteOk(q, m)) return "invalide";
    out.push({ moyen_id: id, quantite: q });
  }
  return out;
}

/** Moyens de l'inventaire en puces ; les choisis reçoivent une quantité (1 à la quantité recensée). */
function MoyensQuantites({ moyens, choix, onChange, titre, vide }: {
  moyens: MoyenInventaire[];
  choix: Choix;
  onChange: (c: Choix) => void;
  titre: string;
  vide: string;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const basculer = (m: MoyenInventaire) => {
    const suite = new Map(choix);
    if (suite.has(m.id)) suite.delete(m.id);
    else suite.set(m.id, "1");
    onChange(suite);
  };
  return (
    <div className={`${space}-field is-wide`} role="group" aria-label={titre}>
      <span className={`${space}-field__label`}>{titre}</span>
      {moyens.length === 0 ? (
        <p className="pro-sub">{vide}</p>
      ) : (
        <>
          <div className="renfort-suggestions">
            {moyens.map((m) => {
              const actif = choix.has(m.id);
              const possible = moyenChoisissable(m);
              return (
                <button key={m.id} type="button" className={actif ? "is-active" : ""} aria-pressed={actif}
                  disabled={!possible && !actif} onClick={() => basculer(m)}>
                  <span>{m.designation}</span>
                  <em>{possible ? `× ${m.quantite}` : t("dp.envoi.indispo")}</em>
                </button>
              );
            })}
          </div>
          {choix.size > 0 && (
            <ul className="renfort-envoi suivi-quantites">
              {moyens.filter((m) => choix.has(m.id)).map((m) => {
                const valeur = choix.get(m.id) ?? "1";
                return (
                  <li key={m.id}>
                    <span className="suivi-quantites__nom">{m.designation}</span>
                    <input className="pro-input" type="number" inputMode="numeric" min={1} max={m.quantite} step={1}
                      aria-label={t("dp.quantite", { max: m.quantite })} aria-invalid={!quantiteOk(Number(valeur), m)}
                      value={valeur} onChange={(e) => onChange(new Map(choix).set(m.id, e.target.value))} />
                    <small className="pro-sub">{t("dp.quantite", { max: m.quantite })}</small>
                    <button type="button" className={btn(space, "soft", true)} aria-label={t("p2.retirerMoyen", { moyen: m.designation })} onClick={() => basculer(m)}>×</button>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

/** Motif prédéfini en puces et précision dictable (obligatoire pour « autre »). */
function MotifEtPrecision<T extends string>({ label, codes, prefixe, motif, onMotif, precision, onPrecision, groupe }: {
  label: string;
  codes: readonly T[];
  prefixe: string;
  motif: T | "";
  onMotif: (m: T | "") => void;
  precision: string;
  onPrecision: (p: string) => void;
  groupe: "demandeInterne" | "refusPcf" | "messagePcf" | "decisionPcf";
}) {
  const { t } = useI18n();
  return (
    <>
      <Field label={label} wide>
        <Chips<T | ""> label={label} value={motif} onChange={onMotif}
          options={codes.map((code) => ({ value: code, label: t(`${prefixe}.${code}`) }))} />
      </Field>
      <Field label={t(motif === "autre" ? "sp.mod.precisionAutre" : "sp.mod.precision")}
        hint={t("sp.mod.precisionHint", { max: PRECISION_PCF_MAX })} wide>
        <PhrasesRapides groupe={groupe} value={precision} onChange={onPrecision} maxLength={PRECISION_PCF_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_PCF_MAX} value={precision} onChange={onPrecision} />
      </Field>
    </>
  );
}

function messageMotif(t: (k: string, v?: Record<string, string | number>) => string, code: string, precision: string) {
  const invalide = erreurMotif(code, precision);
  if (invalide === "choisir") return t("sp.mod.reasonError");
  if (invalide === "preciser") return t("sp.mod.precisionError", { min: PRECISION_AUTRE_MIN, max: PRECISION_PCF_MAX });
  return null;
}

/* ---------------------------------------------------------------- le PCF : demandes à traiter */

/** `duPlan` (espace du plan, 17/12) : seulement les demandes dont le signalement relève du plan. */
export function DemandesATraiterPcf({ duPlan }: { duPlan?: (s: SignalementDuPlan) => boolean } = {}) {
  const { t } = useI18n();
  const space = useSpace();
  const renforts = useRenfortsADecider();
  const internes = useDemandesInternesATraiter();
  const [envoi, setEnvoi] = useState<Cible | null>(null);
  const [refus, setRefus] = useState<Cible | null>(null);
  const garde = (s: SignalementDuPlan) => !duPlan || duPlan(s);
  const liste: Cible[] = [
    ...(renforts.data ?? []).filter((r) => garde(r.signalement)).map((renfort) => ({ nature: "renfort", renfort }) as Cible),
    ...(internes.data ?? []).filter((d) => garde(d.signalement)).map((demande) => ({ nature: "interne", demande }) as Cible),
  ];
  const erreur = renforts.error ?? internes.error;
  if (liste.length === 0 && !erreur) return null;

  return (
    <section className="op-section" aria-label={t("dp.title", { n: liste.length })}>
      <h2 className="op-h3">{t("dp.title", { n: liste.length })}</h2>
      <p className="pro-sub">{t("dp.lead")}</p>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {liste.map((c) => {
        const immediat = (c.nature === "renfort" ? c.renfort.urgence : c.demande.urgence) === "immediat";
        const relances = c.nature === "renfort" ? c.renfort.relances : c.demande.relances;
        return (
          <article key={`${c.nature}-${refDe(c)}`} className={`renfort-carte is-recue${immediat ? " is-immediat" : ""}`}>
            <header>
              <strong>
                {c.nature === "renfort"
                  ? t("dp.renfort.title", { ref: c.renfort.demande_reference })
                  : t("dp.interne.title", { nom: c.demande.demandeur.nom_complet, n: c.demande.nb_agents })}
              </strong>
              <span className="op-inline">
                <Badge tone={immediat ? "danger" : "info"}>{t(`dp.urgence.${immediat ? "immediat" : "des_que_possible"}`)}</Badge>
                {!!relances && <Badge tone="warning">{t("dp.relances", { n: relances })}</Badge>}
              </span>
            </header>
            {c.nature === "renfort" ? (
              <>
                <p className="pro-sub">
                  {c.renfort.signalement.categorie_libelle} — {c.renfort.signalement.commune} ·{" "}
                  {t("dp.renfort.par", { nom: c.renfort.demandeur.nom_complet })}
                  {c.renfort.valide_par && ` · ${t("dp.renfort.valide", { nom: c.renfort.valide_par.nom_complet })}`}
                </p>
                <MissionsListe missions={c.renfort.missions} sansEtat />
                {c.renfort.message && <p className="renfort-message">« {c.renfort.message} »</p>}
                <LieuRenfort renfort={c.renfort} signalement={c.renfort.signalement} />
                <BandeauExercice actif={c.renfort.signalement.exercice} />
              </>
            ) : (
              <>
                <p className="pro-sub">
                  {c.demande.intervention_reference} · {c.demande.signalement.categorie_libelle} — {c.demande.signalement.commune}{" "}
                  <BadgeExercice actif={c.demande.signalement.exercice} />
                </p>
                <p>{t("dp.motif", { motif: t(`dp.motifDemande.${c.demande.motif_code}`) })}</p>
                {c.demande.lignes.length > 0 && (
                  <p className="pro-sub">{t("dp.interne.moyens", { liste: resumeMoyens(c.demande.lignes, false) })}</p>
                )}
              </>
            )}
            <div className="rc-actions">
              <button type="button" className={btn(space, "soft", true)} onClick={() => setRefus(c)}>{t("dp.refuser")}</button>
              <button type="button" className={btn(space, "primary", true)} onClick={() => setEnvoi(c)}>{t("dp.envoyer")}</button>
            </div>
          </article>
        );
      })}
      {envoi && <EnvoiPcfDialog cible={envoi} onClose={() => setEnvoi(null)} />}
      {refus && <RefusPcfDialog cible={refus} onClose={() => setRefus(null)} />}
    </section>
  );
}

function EnvoiPcfDialog({ cible, onClose }: { cible: Cible; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const ressources = useRessourcesPcf();
  const demandes = cible.nature === "interne" ? cible.demande.lignes : [];
  const [agents, setAgents] = useState<number[]>([]);
  // Demande interne : les moyens demandés sont proposés avec leur quantité ; le PCF l'ajuste.
  const [choix, setChoix] = useState<Choix>(
    () => new Map(demandes.filter((l) => l.moyen_id && l.quantite_demandee).map((l) => [l.moyen_id!, String(l.quantite_demandee)])),
  );
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const moyens = ressources.data?.moyens ?? [];
  // Suite, tâche 13 : les agents du plus proche au plus loin du lieu, d'après leur dernière position sur un plan réel
  // (choix de l'application ; le serveur ne renvoie que les agents du module du PCF).
  const lieu = cible.nature === "renfort" ? cible.renfort.signalement : cible.demande.signalement;
  const proches = useAsync(
    () =>
      lieu.latitude !== null && lieu.longitude !== null
        ? suiviGpsApi.agentsProches(lieu.latitude, lieu.longitude)
        : Promise.resolve(undefined),
    [lieu.latitude, lieu.longitude],
  );
  const parId = new Map((proches.data?.agents ?? []).map((p) => [p.id, p]));
  const [maintenant] = useState(() => Date.now());

  async function envoyer() {
    const choisis = versMoyens(choix, moyens);
    if (choisis === "invalide") {
      setErr(t("dp.quantiteErreur"));
      return;
    }
    if (cible.nature === "renfort" ? agents.length === 0 : agents.length === 0 && choisis.length === 0) {
      setErr(t(cible.nature === "renfort" ? "dp.envoi.videRenfort" : "dp.envoi.vide"));
      return;
    }
    setErr(null);
    setPending(true);
    try {
      if (cible.nature === "renfort") {
        await demandesPcfActions.envoyerRenfort(cible.renfort.id, agents, choisis);
        notify(t("dp.envoi.doneRenfort"));
      } else {
        await demandesPcfActions.envoyerInterne(cible.demande.id, agents, choisis);
        notify(t("dp.envoi.done"));
      }
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("dp.envoi.title", { ref: refDe(cible) })}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className={btn(space, "soft")} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="button" className={btn(space, "primary")} disabled={pending || !ressources.data} onClick={() => void envoyer()}>
            {t("dp.envoi.submit")}
          </button>
        </div>
      }
    >
      <div className="pro-form">
        <p className="pro-sub is-wide">{t("dp.envoi.lead")}</p>
        {cible.nature === "renfort" && <p className="pro-sub is-wide">{t("dp.envoi.leadRenfort")}</p>}
        {cible.nature === "interne" && (
          <p className="pro-banner tone-info is-compact is-wide">{t("dp.envoi.demandes", { n: cible.demande.nb_agents })}</p>
        )}
        {ressources.error && <p className="pro-banner tone-danger is-compact is-wide">{ressources.error}</p>}
        <div className={`${space}-field is-wide`} role="group" aria-label={t("dp.envoi.agents", { n: agents.length })}>
          <span className={`${space}-field__label`}>{t("dp.envoi.agents", { n: agents.length })}</span>
          {ressources.data && ressources.data.agents.length === 0 && <p className="pro-sub">{t("dp.envoi.aucunAgent")}</p>}
          {proches.data && <p className="pro-sub">{t("gps.proches.aide")}</p>}
          <ul className="agent-picker">
            {ordonnerParProximite(ressources.data?.agents ?? [], proches.data?.agents).map((a) => {
              const possible = agentEnvoyable(a, !!lieu.exercice);
              const pris = agents.includes(a.id);
              const proche = parId.get(a.id);
              return (
                <li key={a.id}>
                  <label className={possible ? "" : "is-off"}>
                    <input type="checkbox" disabled={!possible && !pris} checked={pris}
                      onChange={(e) => setAgents(e.target.checked ? [...agents, a.id] : agents.filter((id) => id !== a.id))} />
                    <span className="agent-picker__who">
                      <strong>{a.nom_complet}</strong>
                      <span>
                        {[
                          a.commune,
                          proche && proche.distance_km !== null && proche.position_le
                            ? t("gps.proches.distance", {
                                km: proche.distance_km.toLocaleString(undefined, { maximumFractionDigits: 1 }),
                                quand: ilYa(proche.position_le, maintenant, t),
                              })
                            : proche && proche.position_le
                              ? t("gps.proches.ancienne", { quand: ilYa(proche.position_le, maintenant, t) })
                              : null,
                          !a.disponible ? t("dp.envoi.indispo") : agentOccupe(a, !!lieu.exercice) ? t("dp.envoi.occupe") : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </div>
        <MoyensQuantites moyens={moyens} choix={choix} onChange={setChoix} titre={t("dp.envoi.moyens")} vide={t("dp.envoi.aucunMoyen")} />
        {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
      </div>
    </Drawer>
  );
}

function RefusPcfDialog({ cible, onClose }: { cible: Cible; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifRefusPcf | "">("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function refuser() {
    const invalide = messageMotif(t, motif, precision);
    if (invalide || !motif) {
      setErr(invalide ?? t("sp.mod.reasonError"));
      return;
    }
    setErr(null);
    setPending(true);
    try {
      if (cible.nature === "renfort") await demandesPcfActions.refuserRenfort(cible.renfort.id, motif, precision.trim());
      else await demandesPcfActions.refuserInterne(cible.demande.id, motif, precision.trim());
      notify(t("dp.refus.done"));
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("dp.refus.title", { ref: refDe(cible) })}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className={btn(space, "soft")} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="button" className={btn(space, "danger")} disabled={pending} onClick={() => void refuser()}>{t("dp.refuser")}</button>
        </div>
      }
    >
      <div className="pro-form">
        <p className="pro-sub is-wide">{t("dp.refus.lead")}</p>
        <MotifEtPrecision<MotifRefusPcf> label={t("sp.mod.reason")} codes={MOTIFS_REFUS_PCF} prefixe="dp.motifRefus"
          motif={motif} onMotif={setMotif} precision={precision} onPrecision={setPrecision} groupe="refusPcf" />
        {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
      </div>
    </Drawer>
  );
}

/* ---------------------------------------------------------------- le PCO : demander à son PCF */

export function DemandeInterneDialog({ intervention: i, onClose }: { intervention: Intervention; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const options = useOptionsDemandeInterne(i.id);
  const [nb, setNb] = useState(1);
  const [choix, setChoix] = useState<Choix>(new Map());
  const [urgence, setUrgence] = useState<Urgence>("des_que_possible");
  const [motif, setMotif] = useState<MotifDemandeInterne | "">("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const moyens = options.data?.moyens ?? [];
  const sansPcf = !!options.data && options.data.pcf.length === 0;
  const enAttente = options.data?.en_attente ?? null;

  async function envoyer() {
    const choisis = versMoyens(choix, moyens);
    if (choisis === "invalide") {
      setErr(t("dp.quantiteErreur"));
      return;
    }
    if (!demandeComplete(nb, choisis)) {
      setErr(t("dp.form.vide"));
      return;
    }
    const invalide = messageMotif(t, motif, precision);
    if (invalide || !motif) {
      setErr(invalide ?? t("sp.mod.reasonError"));
      return;
    }
    setErr(null);
    setPending(true);
    try {
      await demandesPcfActions.demander(i.id, { nb_agents: nb, moyens: choisis, motif_code: motif, precision: precision.trim(), urgence });
      notify(t("dp.form.done"));
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("dp.form.title", { ref: i.reference })}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className={btn(space, "soft")} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="button" className={btn(space, "primary")} disabled={pending || !options.data || sansPcf || !!enAttente}
            onClick={() => void envoyer()}>
            {t("dp.form.submit")}
          </button>
        </div>
      }
    >
      <div className="pro-form">
        <p className="pro-sub is-wide">{t("dp.form.lead")}</p>
        {options.error && <p className="pro-banner tone-danger is-compact is-wide">{options.error}</p>}
        {options.data && !sansPcf && (
          <p className="pro-sub is-wide">{t("dp.form.pcf", { noms: options.data.pcf.map((p) => p.nom_complet).join(", ") })}</p>
        )}
        {sansPcf && <p className="pro-banner tone-warning is-compact is-wide">{t("dp.form.sansPcf")}</p>}
        {enAttente && <p className="pro-banner tone-info is-compact is-wide">{t("dp.form.enAttente", { ref: enAttente.reference })}</p>}
        <Field label={t("dp.form.nb")}>
          <span className="op-inline">
            <button type="button" className={btn(space, "soft", true)} aria-label={t("dp.form.moins")} disabled={nb <= 0}
              onClick={() => setNb(Math.max(0, nb - 1))}>−</button>
            <input className="pro-input" type="number" inputMode="numeric" min={0} max={NB_AGENTS_MAX} step={1} value={nb}
              aria-label={t("dp.form.nb")}
              onChange={(e) => setNb(Math.max(0, Math.min(NB_AGENTS_MAX, Math.trunc(Number(e.target.value) || 0))))} />
            <button type="button" className={btn(space, "soft", true)} aria-label={t("dp.form.plus")} disabled={nb >= NB_AGENTS_MAX}
              onClick={() => setNb(Math.min(NB_AGENTS_MAX, nb + 1))}>+</button>
          </span>
        </Field>
        <Field label={t("dp.form.urgence")}>
          <Chips<Urgence> label={t("dp.form.urgence")} value={urgence} onChange={setUrgence}
            options={(["immediat", "des_que_possible"] as const).map((u) => ({ value: u, label: t(`dp.urgence.${u}`) }))} />
        </Field>
        <MoyensQuantites moyens={moyens} choix={choix} onChange={setChoix} titre={t("dp.form.moyens")} vide={t("dp.envoi.aucunMoyen")} />
        <MotifEtPrecision<MotifDemandeInterne> label={t("dp.form.motif")} codes={MOTIFS_DEMANDE_INTERNE} prefixe="dp.motifDemande"
          motif={motif} onMotif={setMotif} precision={precision} onPrecision={setPrecision} groupe="demandeInterne" />
        {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
      </div>
    </Drawer>
  );
}

/** Demandes du PCO à son PCF, dans le tiroir de l'intervention. */
export function DemandesInternesListe({ demandes, lecteur }: { demandes: DemandeInterne[]; lecteur: "pco" | "pcf" | "autre" }) {
  const { t, lang } = useI18n();
  if (demandes.length === 0) return null;
  return (
    <details className="pro-plus" open={demandes.some((d) => d.etat === "a_traiter")}>
      <summary>{t(`dp.liste.title.${lecteur}`, { n: demandes.length })}</summary>
      <ul className="pro-list">
        {[...demandes].reverse().map((d) => (
          <li key={d.id}>
            <span className="op-inline">
              <strong>{d.reference}</strong>
              <Badge tone={TON_DEMANDE[d.etat]}>{t(`dp.etat.${d.etat}`)}</Badge>
              <span className="pro-sub">{formatDateTime(d.cree_le, lang)}</span>
            </span>
            <p className="pro-sub">
              {t("dp.liste.demande", { n: d.nb_agents })} · {t(`dp.motifDemande.${d.motif_code}`)}
              {d.lignes.some((l) => l.quantite_demandee) && ` · ${resumeMoyens(d.lignes, false)}`}
            </p>
            {d.agents_envoyes.length > 0 && (
              <p className="pro-sub">{t("dp.liste.envoyes", { noms: d.agents_envoyes.map((a) => a.nom_complet).join(", ") })}</p>
            )}
            {d.lignes.some((l) => l.quantite_envoyee) && (
              <p className="pro-sub">{t("dp.liste.moyensEnvoyes", { liste: resumeMoyens(d.lignes, true) })}</p>
            )}
            {d.etat === "refusee" && d.refus_code && (
              <p className="pro-banner tone-danger is-compact">
                {t("dp.liste.refus", { motif: t(`dp.motifRefus.${d.refus_code}`) })}
              </p>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}

/* ---------------------------------------------------------------- messages entre PCF d'un plan */

export function FilMessagesPcf({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const fil = useFilPcf(plan.id);
  const [phrase, setPhrase] = useState<PhraseMessagePcf | "">("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function envoyer() {
    const invalide = messageMotif(t, phrase, precision);
    if (invalide || !phrase) {
      setErr(invalide ?? t("sp.mod.reasonError"));
      return;
    }
    setErr(null);
    setPending(true);
    try {
      await demandesPcfActions.ecrire(plan.id, phrase, precision.trim());
      notify(t("mp.envoye"));
      setPhrase("");
      setPrecision("");
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  if (fil.error) return <p className="pro-banner tone-danger is-compact">{fil.error}</p>;
  if (!fil.data) return <p className="pro-sub">…</p>;
  const f = fil.data;
  return (
    <div>
      <p className="pro-sub">{t("mp.lead")}</p>
      {f.messages.length === 0 ? (
        <Empty>{t("mp.vide")}</Empty>
      ) : (
        <ul className="pro-list" aria-live="polite">
          {f.messages.map((m) => (
            <li key={m.id}>
              <span className="op-inline">
                <strong>{m.de_moi ? t("mp.moi") : t("mp.auteur", { n: m.module.numero, nom: m.auteur })}</strong>
                {m.territoire && <span className="pro-sub">{m.territoire}</span>}
                <span className="pro-sub">{formatDateTime(m.cree_le, lang)}</span>
                {m.exercice && <Badge tone="info">{t("mp.exercice")}</Badge>}
              </span>
              <p>
                {t(`mp.phrase.${m.phrase_code}`)}
                {m.precision && ` : ${m.precision}`}
              </p>
            </li>
          ))}
        </ul>
      )}
      {!f.actif ? (
        <p className="pro-banner tone-info is-compact">{t("mp.ferme")}</p>
      ) : !f.peut_ecrire ? (
        <p className="pro-sub">{t("mp.lecture")}</p>
      ) : (
        <div className="pro-form">
          <MotifEtPrecision<PhraseMessagePcf> label={t("mp.phrase")} codes={PHRASES_MESSAGE_PCF} prefixe="mp.phrase"
            motif={phrase} onMotif={setPhrase} precision={precision} onPrecision={setPrecision} groupe="messagePcf" />
          {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void envoyer()}>
              {t("mp.envoyer")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- suite, tâche 8 : décisions des PCF */

/** Registre des décisions des PCF du plan : l'autorité et les PCF lisent tout, un PCO ce qui concerne son module (le
 *  serveur filtre) ; le PCF d'un module mobilisé décide (motif prédéfini, précision dictée, modules concernés). */
export function RegistreDecisionsPcf({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const registre = useDecisionsPcf(plan.id);
  const [motif, setMotif] = useState<MotifDecisionPcf | "">("");
  const [precision, setPrecision] = useState("");
  const [modules, setModules] = useState<number[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const nomModule = (n: number, nom?: string) => (lang === "ar" || !nom ? t("dpcf.module", { n }) : `${t("dpcf.module", { n })} — ${nom}`);

  async function decider() {
    const invalide = messageMotif(t, motif, precision);
    if (invalide || !motif) {
      setErr(invalide ?? t("sp.mod.reasonError"));
      return;
    }
    if (modules.length === 0) {
      setErr(t("dpcf.modulesError"));
      return;
    }
    setErr(null);
    setPending(true);
    try {
      await demandesPcfActions.decider(plan.id, motif, precision.trim(), modules);
      notify(t("dpcf.enregistree"));
      setMotif("");
      setPrecision("");
      setModules([]);
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  if (registre.error) return <p className="pro-banner tone-danger is-compact">{registre.error}</p>;
  if (!registre.data) return <p className="pro-sub">…</p>;
  const r = registre.data;
  return (
    <div>
      <p className="pro-sub">{t("dpcf.lead")}</p>
      {r.decisions.length === 0 ? (
        <Empty>{t("dpcf.vide")}</Empty>
      ) : (
        <ul className="pro-list" aria-live="polite">
          {r.decisions.map((d) => (
            <li key={d.id}>
              <span className="op-inline">
                <strong>{d.de_moi ? t("mp.moi") : t("mp.auteur", { n: d.module.numero, nom: d.auteur })}</strong>
                {d.territoire && <span className="pro-sub">{d.territoire}</span>}
                <span className="pro-sub">{formatDateTime(d.cree_le, lang)}</span>
                {d.exercice && <Badge tone="info">{t("mp.exercice")}</Badge>}
              </span>
              <p>
                {t(`dpcf.motif.${d.motif_code}`)}
                {d.precision && ` : ${d.precision}`}
              </p>
              <small className="pro-sub">
                {t("dpcf.concernes", { liste: d.modules.map((n) => t("dpcf.module", { n })).join(", ") })}
              </small>
            </li>
          ))}
        </ul>
      )}
      {!r.actif ? (
        <p className="pro-banner tone-info is-compact">{t("dpcf.ferme")}</p>
      ) : !r.peut_decider ? (
        <p className="pro-sub">{t("dpcf.lecture")}</p>
      ) : (
        <div className="pro-form">
          <MotifEtPrecision<MotifDecisionPcf> label={t("dpcf.motif")} codes={MOTIFS_DECISION_PCF} prefixe="dpcf.motif"
            motif={motif} onMotif={setMotif} precision={precision} onPrecision={setPrecision} groupe="decisionPcf" />
          <div className={`${space}-field is-wide`} role="group" aria-label={t("dpcf.modules")}>
            <span className={`${space}-field__label`}>{t("dpcf.modules")}</span>
            <ul className="agent-picker">
              {r.modules_possibles.map((m) => {
                const pris = modules.includes(m.numero);
                return (
                  <li key={m.numero}>
                    <label>
                      <input type="checkbox" checked={pris}
                        onChange={(e) =>
                          setModules(e.target.checked ? [...modules, m.numero] : modules.filter((n) => n !== m.numero))
                        } />
                      <span className="agent-picker__who">
                        <strong>{nomModule(m.numero, m.nom)}</strong>
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          </div>
          {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void decider()}>
              {t("dpcf.enregistrer")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
