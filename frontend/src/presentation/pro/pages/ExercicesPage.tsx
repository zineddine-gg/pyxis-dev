// L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47).
// - L'autorité du territoire (président de l'APC, wali) programme un exercice : date et type de risque en puces ;
//   le serveur rappelle l'exercice 7 jours avant (choix de l'application) à l'autorité et au secrétaire général.
// - Lot 1 (18/12) : à partir de la date prévue, le PILOTE (secrétaire général par défaut, réglage de l'administrateur)
//   lance l'exercice SANS plan, puis envoie le signalement de départ (type de l'exercice, commune du territoire,
//   dégâts en puces, description en phrases prêtes et dictée). Il suit le vrai circuit jusqu'au plan d'exercice
//   déclenché par l'autorité sur demande (marqueur « [EXERCICE] » partout). Le pilote termine l'exercice après la
//   levée du plan. L'autorité peut annuler avec un motif en puces et une précision dictée.
// - Le secrétaire général et le wali (communes de sa wilaya) lisent le programme.
// - Correction du 11/12 (art. 47 : programme établi « en concertation avec les services de la protection civile ») :
//   le PCF du module 1 du territoire donne son avis (favorable, ou avec réserves en puces + dictée) ; l'autorité
//   arrête ensuite l'exercice, et seul un exercice arrêté se lance (choix de l'application, contrôlé par le serveur).
// - Art. 48 : à la levée du plan d'exercice, le rapport de levée existant est relié à l'exercice (lien « Rapport »).
// Les scénarios et l'entraînement par l'IA sont du ressort de l'équipe IA (IA1, IA2, IA4) : rien ici.

import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { exerciceActions, useExercices, useSansExercice, useSignalementsExercice } from "../../../application/exercices";
import { useReferentiel } from "../../../application/orsec";
import { useAsync } from "../../../application/useAsync";
import { referentielApi } from "../../../data/orsecApi";
import { useI18n } from "../../../application/i18n";
import { useAuth } from "../../../application/auth/useAuth";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import {
  aujourdhuiChamp,
  AVIS_PC,
  MOTIFS_ANNULATION,
  MOTIFS_INTERRUPTION,
  PRECISION_AUTRE_MIN,
  PRECISION_MAX,
  RAPPEL_JOURS,
  type AvisPc,
  type Exercice,
  type MotifAnnulation,
  type MotifInterruption,
  type StatutExercice,
} from "../../../domain/exercices";
import { TYPES_RISQUE } from "../../../domain/risques";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import { formatDate, formatDateTime } from "../../format";
import { btn, useSpace } from "../space";
import { ErreurChargement } from "../suiviPlan";
import { BilanExercice, ConstatsExercice } from "../bilanExercice";
import { FinExercice, RapportExercicePopup } from "../rapportExercice";
import { ScenarioExercice } from "../scenarioExercice";
import { useToast } from "../useToast";
import { Badge, Chips, Empty, Field, PageHead, Panel, type Tone } from "../ui";
import { useConfirmer } from "../useConfirmer";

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
      {/* Suite 13, tâche 102 (art. 47) : le wali et le secrétaire général de la wilaya voient les communes sans exercice. */}
      {(user?.role_code === "wali" || (user?.role_code === "secretaire_general" && user.territoire_niveau === "wilaya")) && (
        <CommunesSansExercice annee={Number(vue)} />
      )}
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

function CommunesSansExercice({ annee }: { annee: number }) {
  const { t, tc, lang } = useI18n();
  const etat = useSansExercice(annee, true);
  if (etat.error) return <p className="pro-banner tone-danger is-compact">{etat.error}</p>;
  if (!etat.data) return null;
  const { communes } = etat.data;
  if (communes.length === 0) return <p className="pro-banner tone-success is-compact">{t("s13.ex.sansExerciceAucune", { annee })}</p>;
  return (
    <details className="pro-plus">
      <summary>{t("s13.ex.sansExercice", { annee, n: communes.length })}</summary>
      <p className="pro-sub">{t("s13.ex.sansExerciceAide")}</p>
      <p>{communes.map((c) => tc(c.nom)).join(lang === "ar" ? "، " : ", ")}</p>
    </details>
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
  const confirmer = useConfirmer();
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  const [annulation, setAnnulation] = useState(false);
  const [avis, setAvis] = useState(false);
  const [rapport, setRapport] = useState(false);
  const jourVenu = e.date_prevue <= aujourdhuiChamp();
  const prevu = e.statut === "prevu";
  const arrete = e.arrete_le !== null;

  async function arreter() {
    if (!(await confirmer(t("ex.arreterConfirm")))) return;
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
    if (!(await confirmer(t("ex.launchConfirm", { type: t(`zr.type.${e.type_code}`) })))) return;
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
        {e.termine_le && e.fin ? <FinExercice fin={e.fin} /> : <Badge tone={TON[e.statut]}>{t(`ex.statut.${e.statut}`)}</Badge>}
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
      {e.pilote && prevu && arrete && (
        <div className="pro-form__actions">
          <button type="button" className={btn(space, "primary", true)} disabled={pending || !jourVenu} onClick={lancer}
            title={jourVenu ? undefined : t("ex.notYet")}>
            {t("ex.launch")}
          </button>
          <p className="pro-sub">{t("lot1.ex.launchLead")}</p>
        </div>
      )}
      {e.statut === "lance" && e.lance_le && (
        <p className="pro-sub">
          {e.lance_par && t("lot1.ex.lancePar", { nom: e.lance_par, date: formatDateTime(e.lance_le, lang) })}{" "}
          {e.en_cours && <Badge tone="warning">{t("lot1.ex.enCours")}</Badge>}
          {e.termine_le && t(e.fin === "interrompue" ? "lot1.ex.interrompu" : "lot1.ex.termine",
            { date: formatDateTime(e.termine_le, lang), nom: e.termine_par ?? "—" })}
        </p>
      )}
      {/* Relecture des lots 0-1 : le bloc du pilote reste jusqu'à la fin de l'exercice (le bouton « Terminer » est
          utilisable une fois le plan d'exercice levé) ; l'autorité peut interrompre l'exercice (le réel d'abord). */}
      {/* Suite 9, tâche 68 : le pilote prépare, valide et démarre le scénario de l'exercice (les joueurs ne le voient
          pas). */}
      {e.pilote && ((prevu && arrete) || (e.statut === "lance" && e.en_cours)) && <ScenarioExercice e={e} />}
      {e.pilote && e.statut === "lance" && e.en_cours && <PiloteExercice e={e} />}
      {/* Suite 9, tâche 65 : pendant l'exercice, le pilote constate ce que la machine ne voit pas ; une fois l'exercice
          terminé, le bilan (note calculée par des règles) s'ouvre ici. */}
      {e.pilote && e.statut === "lance" && e.en_cours && <ConstatsExercice e={e} />}
      {e.fin === "interrompue" && e.motif_fin && (
        <p className="pro-sub">
          {t("s13.ex.raison", { raison: t(`s13.ex.motif.${e.motif_fin}`) })}{e.precision_fin ? ` — ${e.precision_fin}` : ""}
        </p>
      )}
      {/* Suite 13, tâche 102 : rapport de l'exercice (art. 48), même sans plan déclenché. */}
      {e.statut === "lance" && e.termine_le && (
        <p><button type="button" className="pro-link" onClick={() => setRapport(true)}>{t("s13.ex.rapport")}</button></p>
      )}
      {rapport && <RapportExercicePopup exerciceId={e.id} onClose={() => setRapport(false)} />}
      {e.statut === "lance" && e.termine_le && <BilanExercice e={e} />}
      {e.peut_interrompre && <InterrompreExercice e={e} />}
      {gerable && prevu && (
        <div className="pro-form__actions">
          {arrete ? null : (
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


/** Lot 1 (18/12) : le pilote envoie les signalements de l'exercice (ils suivent le vrai circuit) et le termine. */
function PiloteExercice({ e }: { e: Exercice }) {
  const confirmer = useConfirmer();
  const { t, tc } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const envoyes = useSignalementsExercice(e.id);
  const [ouvert, setOuvert] = useState(false);
  const [pending, setPending] = useState(false);

  async function terminer() {
    if (!(await confirmer(t("lot1.ex.terminerConfirm")))) return;
    setPending(true);
    try {
      await exerciceActions.terminer(e.id);
      notify(t("lot1.ex.termineOk"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="pro-form">
      <p className="pro-sub"><Badge tone="info">{t("lot1.ex.pilote")}</Badge> {t("lot1.ex.signalerLead")}</p>
      <h4 className="op-h3">{t("lot1.ex.envoyes")}</h4>
      {envoyes.data?.length ? (
        <ul className="pro-list">
          {envoyes.data.map((s) => (
            <li key={s.id}>
              {t("lot1.ex.ligne", { ref: s.reference, commune: tc(s.commune), statut: t(`statut.${s.statut}`) })}
            </li>
          ))}
        </ul>
      ) : (
        <p className="pro-sub">{t("lot1.ex.aucun")}</p>
      )}
      {e.jeu_fini && <p className="pro-banner tone-info is-compact">{t("lot1.ex.jeuFini")}</p>}
      <div className="pro-form__actions">
        {!e.jeu_fini && (
          <button type="button" className={btn(space, ouvert ? "soft" : "primary", true)} onClick={() => setOuvert((v) => !v)}>
            {t("lot1.ex.signaler")}
          </button>
        )}
        <button type="button" className={btn(space, "soft", true)} disabled={pending || e.plan_actif} onClick={terminer}
          title={e.plan_actif ? t("lot1.ex.terminerAttendre") : undefined}>
          {t("lot1.ex.terminer")}
        </button>
      </div>
      {e.plan_actif && <p className="pro-sub">{t("lot1.ex.terminerAttendre")}</p>}
      {ouvert && !e.jeu_fini && <SignalerExercice e={e} onDone={() => { setOuvert(false); envoyes.reload?.(); }} />}
    </div>
  );
}

/** Relecture des lots 0-1 (règle du 14/12, choix de l'application) : l'autorité, invitée à arrêter l'exercice parce
 *  que le réel passe d'abord, l'interrompt (son plan d'exercice, s'il est actif, se lève d'abord). */
function InterrompreExercice({ e }: { e: Exercice }) {
  const confirmer = useConfirmer();
  const { t } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  // Suite 13, tâche 102 : le motif choisi va au rapport de l'exercice.
  const [ouvert, setOuvert] = useState(false);
  const [motif, setMotif] = useState<MotifInterruption | "">("");
  const [precision, setPrecision] = useState("");

  async function interrompre(ev: FormEvent) {
    ev.preventDefault();
    if (!motif) return;
    if (motif === "autre" && precision.trim().length < PRECISION_AUTRE_MIN) {
      fail(t("ex.precisionRequired", { min: PRECISION_AUTRE_MIN }));
      return;
    }
    if (!(await confirmer(t("lot1.ex.interrompreConfirm")))) return;
    setPending(true);
    try {
      await exerciceActions.interrompre(e.id, motif, precision.trim());
      notify(t("lot1.ex.interrompuOk"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <div className="pro-form__actions">
        <button type="button" className={btn(space, "danger", true)} disabled={pending || e.plan_actif} aria-expanded={ouvert}
          onClick={() => setOuvert((v) => !v)} title={e.plan_actif ? t("lot1.ex.terminerAttendre") : undefined}>
          {t("lot1.ex.interrompre")}
        </button>
        <p className="pro-sub">{t(e.plan_actif ? "lot1.ex.terminerAttendre" : "lot1.ex.interrompreLead")}</p>
      </div>
      {ouvert && !e.plan_actif && (
        <form className="pro-form" onSubmit={(ev) => void interrompre(ev)} noValidate>
          <Field label={t("s13.ex.motifLabel")} wide>
            <Chips<MotifInterruption | ""> label={t("s13.ex.motifLabel")} value={motif} onChange={setMotif}
              options={MOTIFS_INTERRUPTION.map((m) => ({ value: m, label: t(`s13.ex.motif.${m}`) }))} />
          </Field>
          <Field label={t("s13.ex.precision")} wide>
            <PhrasesRapides groupe="annulationExercice" value={precision} onChange={setPrecision} maxLength={PRECISION_MAX} />
            <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
          </Field>
          <div className="pro-form__actions">
            <button type="submit" className={btn(space, "danger")} disabled={pending || !motif}>{t("s13.ex.interrompreFaire")}</button>
          </div>
        </form>
      )}
    </>
  );
}

const DEGATS_SIGNALEMENT = ["cultures", "betail", "batiments_agricoles", "materiel", "irrigation"] as const;
const DESCRIPTION_MIN = 10;
const DESCRIPTION_MAX = 2000;

/** Formulaire du signalement d'exercice : mêmes champs que celui du citoyen, en choix prédéfinis et dictée. */
function SignalerExercice({ e, onDone }: { e: Exercice; onDone: () => void }) {
  const { t, tc } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const referentiel = useReferentiel();
  const communes = useAsync(
    () => (e.territoire_niveau === "commune"
      ? Promise.resolve([{ id: e.territoire_id, nom: e.territoire_nom }])
      : referentielApi.territoires("commune", e.territoire_id)),
    [e.territoire_id, e.territoire_niveau],
  );
  const evenements = referentiel.data?.types.find((x) => x.code === e.type_code)?.evenements ?? [];
  const [categorie, setCategorie] = useState("");
  const [commune, setCommune] = useState<string>(e.territoire_niveau === "commune" ? String(e.territoire_id) : "");
  const [personnes, setPersonnes] = useState("0");
  const [degats, setDegats] = useState<string[]>([]);
  const [description, setDescription] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!categorie || !commune) return;
    if (description.trim().length < DESCRIPTION_MIN) {
      setErreur(t("lot1.ex.descriptionMin"));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      const s = await exerciceActions.signaler(e.id, {
        categorie, commune_id: Number(commune), nombre_personnes: Math.max(0, Number(personnes) || 0), degats,
        description: description.trim(),
      });
      notify(t("lot1.ex.envoye", { ref: s.reference }));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("lot1.ex.evenement")} wide>
        <Chips<string> label={t("lot1.ex.evenement")} value={categorie} onChange={setCategorie}
          options={evenements.map((x) => ({ value: x.code, label: tc(x.libelle) }))} />
      </Field>
      <Field label={t("lot1.ex.commune")}>
        <select className="pro-input" value={commune} onChange={(ev) => setCommune(ev.target.value)}>
          <option value="">—</option>
          {(communes.data ?? []).map((c) => (
            <option key={c.id} value={c.id}>{tc(c.nom)}</option>
          ))}
        </select>
      </Field>
      <p className="pro-sub is-wide">{t("lot1.ex.position")}</p>
      <Field label={t("lot1.ex.personnes")}>
        <input className="pro-input" type="number" min={0} max={100000} value={personnes}
          onChange={(ev) => setPersonnes(ev.target.value)} />
      </Field>
      <Field label={t("lot1.ex.degats")} wide>
        <div className="rc-chips">
          {DEGATS_SIGNALEMENT.map((d) => (
            <label key={d} className="pro-check">
              <input type="checkbox" checked={degats.includes(d)}
                onChange={(ev) => setDegats((v) => (ev.target.checked ? [...v, d] : v.filter((x) => x !== d)))} />
              {t(`degat.${d}`)}
            </label>
          ))}
        </div>
      </Field>
      <Field label={t("lot1.ex.description")} wide>
        <PhrasesRapides groupe="signalementExercice" value={description} onChange={setDescription} maxLength={DESCRIPTION_MAX} />
        <TexteDictable rows={3} maxLength={DESCRIPTION_MAX} value={description} onChange={setDescription} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !categorie || !commune}>
          {t("lot1.ex.envoyer")}
        </button>
      </div>
    </form>
  );
}
