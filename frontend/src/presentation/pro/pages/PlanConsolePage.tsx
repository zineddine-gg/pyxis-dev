// Console de l'autorité : déclencher le plan de son niveau (type et motif), changer la phase, lever (seulement une
// fois remis les comptes rendus des modules pour les deux phases), effectifs par module ; demander le plan du niveau
// supérieur (président de l'APC, wali). OC-13 : suivi du plan en onglets (bilan, points de situation, main courante),
// modules mobilisés et mobilisation d'un module supplémentaire (D37, D40, D42). Un lien de notification ouvre le plan
// (?id=) sur un onglet (?onglet=bilan|points|main-courante).
// L1 (11/12) : plusieurs plans peuvent être actifs sur le territoire (un par type de catastrophe) : l'autorité choisit le
// plan à suivre ; elle peut déclencher le plan d'un autre type ; gravité du plan et rythme des points de situation.
// L3 (11/12, EQ02-452) : mise en alerte du territoire par l'autorité, sans plan ; pour les types qui l'exigent, la zone
// d'évacuation est décidée dans le formulaire de déclenchement ; « évacuations non faites » signalées par la Protection
// civile (bandeau de la console).

import { useState, type FormEvent } from "react";
import { useAnomaliesOuvertes, useOptionsDeclenchement } from "../../../application/evacuations";
import { evacuationAuDeclenchement, type EvacuationIn } from "../../../domain/evacuation";
import { AlertesAutoriteConsole } from "../alertesAutorite";
import { FormulaireEvacuation } from "../evacuations";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { libellePlan, nomType } from "../../../application/libelles";
import { useNomModule } from "../../../application/nomModule";
import { planActions, useEffectifs, usePlan, usePlans, usePlansActifs, useReferentiel } from "../../../application/orsec";
import { useRafraichissement } from "../../../application/live";
import { errorMessage } from "../../../application/useAsync";
import { roleDeCrise, type User } from "../../../domain/auth";
import { raisonLevee, type EtatCompteRenduAttendu, type GravitePlan, type Phase, type Plan } from "../../../domain/orsec";
import { suggestionsRelevement } from "../../../domain/recommandations";
import { formatDateTime } from "../../format";
import { nomEtTitre } from "../autorite";
import { ongletSuivi, type OngletSuivi } from "../../../domain/suiviPlan";
import { ModulesMobilises, SuiviPlan } from "../suiviPlan";
import { PostesCommandement } from "../postesCommandement";
import { PrioritesSecours } from "../PrioritesSecours";
import { SuiviEnDirect } from "../suiviGps";
import { RegistreRequisitions } from "../requisitions";
import { SuiviReleveMesures } from "../releve";
import { ChangerGravite, ChoixGravite, RythmePlan } from "../gravite";
import { ReasonDialog } from "../dialogs";
import { EffectifsTable } from "../orsecBits";
import { useToast } from "../useToast";
import { Badge, Chips, Dl, Drawer, Field, PageHead, type Tone } from "../ui";
import PhrasesRapides from "../../components/PhrasesRapides";
import { ConseilsIA } from "../ConseilsIA";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";

const NIVEAU_DU_ROLE: Record<string, "commune" | "wilaya" | "national"> = {
  president_apc: "commune",
  wali: "wilaya",
  ministre: "national",
};
// Niveau du plan que l'autorité peut demander au-dessus du sien.
const NIVEAU_SUPERIEUR: Record<string, "wilaya" | "national"> = { president_apc: "wilaya", wali: "national" };

export default function PlanConsolePage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const actifs = usePlansActifs();
  const leves = usePlans("leve");
  const focus = Number(params.get("id")) || null;
  // D44 : la console se rafraîchit toutes les 15 s tant qu'un plan est actif.
  useRafraichissement((actifs.data?.length ?? 0) > 0, actifs.reload);
  const onglet = ongletSuivi(params.get("onglet"));
  const [choisi, setChoisi] = useState<number | null>(null);
  const { t, lang } = useI18n();
  if (!user) return null;

  const niveau = NIVEAU_DU_ROLE[roleDeCrise(user)];
  // L1 : tous les plans actifs du territoire de l'autorité (un par type de catastrophe), jamais mélangés.
  const mesPlans = actifs.data?.filter((p) => p.territoire.id === user.territoire_id) ?? [];
  const monPlan =
    mesPlans.find((p) => p.id === choisi) ?? mesPlans.find((p) => p.id === focus) ?? mesPlans[0];
  const autres = actifs.data?.filter((p) => !mesPlans.some((m) => m.id === p.id)) ?? [];
  const territoire = user.territoire_nom ?? t("pc.votreTerritoire");

  return (
    <div className="rc-page">
      <PageHead
        eyebrow={territoire}
        title={t("dom.planOrsec", { niveau: t(`dom.niveau.${niveau}`) })}
        lead={t("pc.lead")}
        leadPlus={t("pc.leadPlus")}
      />
      {/* Suite 4, tâche 28 : ordre de priorité de la loi 24-04, art. 68 (aide, ne bloque rien). */}
      <PrioritesSecours />

      {actifs.error && <p className="pro-banner tone-danger is-compact">{actifs.error}</p>}
      {actifs.data && mesPlans.length > 1 && (
        <section className="op-section">
          <h2 className="op-h2">{t("grav.plans.title", { t: territoire, n: mesPlans.length })}</h2>
          <p className="pro-sub">{t("grav.plans.lead")}</p>
          <Chips<string>
            label={t("grav.plans.choose")}
            value={String(monPlan?.id ?? "")}
            onChange={(v) => setChoisi(Number(v))}
            options={mesPlans.map((p) => ({
              value: String(p.id),
              label: `${p.exercice ? `[${t("ev.exercise")}] ` : ""}${nomType(t, lang, p.type.code, p.type.libelle)}${p.gravite === "critique" ? ` · ${t("grav.critique")}` : ""} · ${t(`dom.phase.${p.phase}`)}`,
            }))}
          />
        </section>
      )}
      {actifs.data && (monPlan ? <PlanConsole key={monPlan.id} plan={monPlan} onglet={focus === monPlan.id ? onglet : null} /> : <TriggerForm user={user} />)}
      {actifs.data && monPlan && (
        <details className="pro-plus">
          <summary>{t("grav.autreType")}</summary>
          <p className="pro-sub">{t("grav.autreTypeHint")}</p>
          <TriggerForm user={user} actifs={mesPlans} />
        </details>
      )}

      {/* L3 : mise en alerte sans plan (wali, président de l'APC) ; le ministre voit les alertes en cours. */}
      <AlertesAutoriteConsole peutMettre={["president_apc", "wali"].includes(roleDeCrise(user))} />

      {NIVEAU_SUPERIEUR[roleDeCrise(user)] && <RequestUpper user={user} plans={mesPlans} />}

      {autres.length > 0 && (
        <section className="op-section">
          <h2 className="op-h2">{t(roleDeCrise(user) === "president_apc" ? "pc.couvrentCommune" : "pc.autresPlans")}</h2>
          <PlanList plans={autres} onOpen={(p) => setParams({ id: String(p.id) })} />
        </section>
      )}

      {!!leves.data?.length && (
        <section className="op-section">
          <details className="pro-plus">
            <summary>{t("pc.historique", { n: Math.min(leves.data.length, 10) })}</summary>
            <PlanList plans={leves.data.slice(0, 10)} onOpen={(p) => setParams({ id: String(p.id) })} />
          </details>
        </section>
      )}

      {focus && !mesPlans.some((p) => p.id === focus) && <PlanDrawer id={focus} onglet={onglet} onClose={() => setParams({})} />}
    </div>
  );
}

function PlanList({ plans, onOpen }: { plans: Plan[]; onOpen: (plan: Plan) => void }) {
  const { t, lang } = useI18n();
  return (
    <ul className="op-list">
      {plans.map((p) => (
        <li key={p.id}>
          <button type="button" className={`op-row grav-${p.etat === "declenche" ? 4 : 1}${p.etat === "leve" ? " is-closed" : ""}`} onClick={() => onOpen(p)}>
            <span className="op-row__main">
              <span className="op-row__ref">
                {p.reference}
                {p.exercice && t("tsit.exercice")}
              </span>
              <strong>{libellePlan(t, lang, p)}</strong>
              <span className="op-row__desc">
                {nomType(t, lang, p.type.code, p.type.libelle)}
                {p.plan_englobant && t("pc.sousLe", { plan: minusculeInitiale(libellePlan(t, lang, p.plan_englobant)) })}
              </span>
            </span>
            <span className="op-row__side">
              <Badge tone={p.etat === "declenche" ? "danger" : "neutral"}>{p.etat === "declenche" ? t(`dom.phase.${p.phase}`) : t("pc.leve")}</Badge>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/* ---------------------------------------------------------------- déclencher */

function TriggerForm({ user, actifs = [] }: { user: User; actifs?: Plan[] }) {
  const { notify } = useToast();
  const { t, lang } = useI18n();
  const referentiel = useReferentiel();
  const [type, setType] = useState("");
  const [motif, setMotif] = useState("");
  const [exercice, setExercice] = useState(false);
  // L1 : gravité choisie par l'autorité (normale par défaut ; critique : points de situation plus fréquents).
  const [gravite, setGravite] = useState<GravitePlan | "">("normale");
  // L1 : un seul plan par type de catastrophe et par territoire : les types déjà actifs ne sont pas proposés.
  // Un exercice en cours ne bloque jamais le vrai plan du même type (même règle que le serveur).
  const dejaActifs = new Set(actifs.filter((p) => exercice || !p.exercice).map((p) => p.type.code));
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const niveauCode = NIVEAU_DU_ROLE[roleDeCrise(user)];
  const niveau = t(`dom.niveau.${niveauCode}`);
  // L3 : types C1, C2, C4, C5, C6, C9 : la zone d'évacuation est décidée avec le déclenchement (choix de
  // l'application). Au niveau national, la zone n'est pas demandée ici (point à valider : voir taches/L3_RAPPORT.md).
  const avecEvacuation = evacuationAuDeclenchement(type) && niveauCode !== "national";
  const optionsEvacuation = useOptionsDeclenchement(type, avecEvacuation);

  /** Contrôles communs, puis déclenchement (avec la zone d'évacuation si le type l'exige). */
  async function declencher(evacuation: EvacuationIn | null): Promise<string> {
    if (motif.trim().length < 5) throw new Error(t("pc.motifCourt"));
    const quoi = t(exercice ? "pc.confirmerExercice" : "pc.confirmer", { niveau, territoire: user.territoire_nom ?? "" });
    const suite = evacuation ? ` ${t("l3.trig.confirmEvacuation")}` : "";
    if (!window.confirm(`${quoi}${suite}`)) {
      throw new Error(t("l3.trig.annule"));
    }
    const plan = await planActions.declencher(type, motif.trim(), exercice, gravite || undefined, evacuation);
    const fait = t(exercice ? "pc.declencheExercice" : "pc.declenche", { plan: libellePlan(t, lang, plan) });
    return `${fait}${evacuation ? ` ${t("l3.trig.okEvacuation")}` : ""}`;
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      notify(await declencher(null));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <>
    <form className="trigger-form" onSubmit={submit}>
      <div>
        {actifs.length === 0 && <h2 className="op-h2">{t("pc.aucunPlanSur", { territoire: user.territoire_nom ?? "" })}</h2>}
        <details className="pro-plus">
          <summary>{t("pc.plusDetails")}</summary>
          <p className="pro-sub">{t("pc.detailsDemandes")}</p>
          <p className="pro-sub">{t("pc.detailsExercice")}</p>
        </details>
      </div>
      <div className="pro-form">
        <Field label={t("pc.typeCatastrophe")} wide>
          <select className="pro-input" required value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">{t("pc.choisirCategorie")}</option>
            {referentiel.data?.types.map((ty) => (
              <option key={ty.code} value={ty.code} disabled={dejaActifs.has(ty.code)}>
                {ty.code} — {nomType(t, lang, ty.code, ty.libelle)}
                {dejaActifs.has(ty.code) ? ` (${t("grav.typeDejaActif")})` : ""}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t("pc.motif")} wide>
          <PhrasesRapides groupe="declenchement" value={motif} onChange={setMotif} maxLength={1000} />
          <TexteDictable rows={3} maxLength={1000} required value={motif} onChange={setMotif} />
        </Field>
        <ChoixGravite value={gravite} onChange={setGravite} />
        <label className="pro-check is-wide" title={t("pc.exerciceTitre")}>
          <input type="checkbox" checked={exercice} onChange={(e) => setExercice(e.target.checked)} />
          <i aria-hidden="true" />
          <span>{t("pc.exercice")}</span>
        </label>
        {avecEvacuation && <p className="pro-callout tone-warning is-wide">{t("l3.trig.evacuationLead")}</p>}
        {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
      </div>
      {!avecEvacuation && (
        <div className="rc-actions">
          <button type="submit" className="rc-btn rc-btn--danger" disabled={pending || !type}>
            {pending ? t("pc.declenchement") : t("pc.declencher", { niveau })}
          </button>
        </div>
      )}
    </form>
    {/* L3 : hors du formulaire ci-dessus (pas de formulaire imbriqué) ; son bouton déclenche le plan avec la zone. */}
    {avecEvacuation && optionsEvacuation.error && <p className="pro-banner tone-danger is-compact">{optionsEvacuation.error}</p>}
    {avecEvacuation && optionsEvacuation.data && (
      <FormulaireEvacuation
        key={type}
        listes={optionsEvacuation.data}
        niveau={niveauCode}
        titre={t("l3.trig.evacuationTitle")}
        libelleEnvoi={t("l3.trig.submit", { n: niveau })}
        enAttente={t("l3.trig.pending")}
        onEnvoyer={declencher}
      />
    )}
    </>
  );
}

/* ---------------------------------------------------------------- plan actif */

function PlanConsole({ plan: p, onglet }: { plan: Plan; onglet?: OngletSuivi | null }) {
  const { lang, t } = useI18n();
  const { notify, fail } = useToast();
  const effectifs = useEffectifs(p.id);
  // L3 : évacuations signalées « non faites » ou « pas commencées » par la Protection civile, encore ouvertes.
  const anomalies = useAnomaliesOuvertes(p.id);
  const [, setParams] = useSearchParams();
  const [lifting, setLifting] = useState(false);
  const [pending, setPending] = useState(false);
  // D44 : les effectifs du plan actif sont relus toutes les 15 s.
  useRafraichissement(p.etat === "declenche", effectifs.reload);

  // Deux phases, sans retour en arrière : urgence → relèvement → levée.
  const enIntervention = p.phase === "urgence";
  const releve = suggestionsRelevement(p, t, lang);

  async function passerEnRehabilitation() {
    if (
      !window.confirm(t("pc.confirmerReleve"))
    )
      return;
    setPending(true);
    try {
      await planActions.changerPhase(p.id, "rehabilitation");
      notify(t("pc.releveOk"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className={`plan-console${p.exercice ? " is-exercice" : ""}`}>
      <div className="plan-console__head">
        <div>
          <span className="plan-console__live">
            <i aria-hidden="true" /> {t(p.exercice ? "pc.exerciceEnCours" : "pc.planDeclenche")}
          </span>
          <h2>{libellePlan(t, lang, p)}</h2>
          <p className="pro-sub">
            {t("pc.declencheLePar", {
              code: p.type.code,
              type: nomType(t, lang, p.type.code, p.type.libelle),
              date: formatDateTime(p.declenche_le, lang),
              par: p.declenche_par,
            })}
          </p>
          <RythmePlan plan={p} />
          <ChangerGravite plan={p} />
        </div>
        {p.peut_gerer &&
          (enIntervention ? (
            <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={() => void passerEnRehabilitation()}>
              {t("pc.passerReleve")}
            </button>
          ) : (p.peut_lever ?? true) && (
            // Levée bloquée tant qu'un compte rendu attendu (intervention ou relèvement) n'est pas remis. Suite 3 : le
            // wali qui décide sur un plan communal rattaché ne le lève pas.
            <button
              type="button"
              className="rc-btn rc-btn--danger"
              disabled={!p.levee_possible}
              title={p.levee_possible ? undefined : (raisonLevee(p, lang) ?? undefined)}
              onClick={() => setLifting(true)}
            >
              {t("pc.lever")}
            </button>
          ))}
      </div>

      {(anomalies.data?.length ?? 0) > 0 && (
        <p className="pro-banner tone-danger" role="alert">
          <strong>{t("l3.ano.console", { n: anomalies.data?.length ?? 0 })}</strong>{" "}
          <button type="button" className="rc-btn rc-btn--ghost" onClick={() => setParams({ id: String(p.id), onglet: "evacuations" })}>
            {t("l3.ano.voir")}
          </button>
        </p>
      )}

      {p.par_autorite_englobante && p.plan_englobant && (
        <p className="pro-banner tone-info is-compact" role="status">{t("plan.englobant.decide", { plan: minusculeInitiale(p.plan_englobant.libelle) })}</p>
      )}

      <p className="pro-callout">
        <strong>{t("pc.phase", { phase: t(`dom.phase.${p.phase}`) })}</strong>
        {p.peut_gerer && t(enIntervention ? "pc.prochaineReleve" : "pc.prochaineLevee")}
      </p>
      {p.peut_gerer && (p.peut_lever ?? true) && !enIntervention && !p.levee_possible && p.levee_raison && <LeveeBloquee plan={p} />}
      {/* Suite 6, tâche 44 : conseils de l'IA (aide à la décision, l'humain décide). */}
      <ConseilsIA planId={p.id} exercice={p.exercice} cas={["premiere_heure", "oublis", "point_situation", "et_si"]} />
      {/* L5, suite 7 (tâche 54) : en relèvement, les mesures de tous les modules en haut de la console, ouvertes. */}
      {!enIntervention && <SuiviReleveMesures key={p.id} planId={p.id} enHaut />}

      {/* OC-13 : bilan, points de situation et main courante, en onglets. */}
      <SuiviPlan key={`${p.id}-${onglet ?? ""}`} plan={p} initial={onglet} />

      {/* L4 : tente du PCO et poste fixe du PCF, sur la carte, avec l'historique des déplacements. */}
      <PostesCommandement plan={p} />
      <SuiviEnDirect plan={p} />

      {/* L4 (tâche C) : registre des réquisitions de l'autorité (décret 19-59, art. 42 ; loi 24-04, art. 70). */}
      <RegistreRequisitions plan={p} />

      {/* L1 : modules mobilisés, en attente ou engagés sur le terrain (le PCF de chaque module l'engage) ; le module
          supplémentaire ajouté par l'autorité (D42) est retiré. */}
      <details className="pro-plus">
        <summary>
          {t("sp.mod.list", { n: p.modules.filter((m) => !m.libere_le).length })} ·{" "}
          {t("sp.mod.engagedCount", { n: p.modules.filter((m) => !m.libere_le && m.etat !== "attente").length })}
        </summary>
        <ModulesMobilises plan={p} />
      </details>

      <ComptesRendusAttendus plan={p} />
      {releve.length > 0 && (
        <section className="pro-callout tone-warning" aria-label={t("pc.suggestions")}>
          <strong>{t("pc.aSuivre")}</strong>
          <ul>{releve.map((suggestion) => <li key={suggestion}>{suggestion}</li>)}</ul>
        </section>
      )}

      <details className="pro-plus">
        <summary>
          {t("pc.effectifs")}
          {effectifs.data && t("pc.effectifsSub", { a: effectifs.data.total_appeles, c: effectifs.data.total_confirmes })}
        </summary>
        {effectifs.data ? <EffectifsTable effectifs={effectifs.data} /> : <p className="pro-sub">{t("pc.chargement")}</p>}
      </details>

      {p.consignes && (
        <details className="pro-plus">
          <summary>{t("pc.consignes")}</summary>
          <p className="pro-callout tone-warning">{p.consignes}</p>
        </details>
      )}

      <details className="pro-plus">
        <summary>{t("pc.plusDetails")}</summary>
        {p.peut_gerer && (
          <p className="pro-sub">
            {t(enIntervention ? "pc.detailUrgence" : "pc.detailReleve")}
          </p>
        )}
        <Dl
          items={[
            [t("pc.motif"), <TexteTraduisible key="motif" as="div" texte={p.motif} />],
            ...(p.plan_englobant ? ([[t("pc.englobePar"), libellePlan(t, lang, p.plan_englobant)]] as [string, string][]) : []),
            ...(p.plans_englobes.length
              ? ([[t("pc.plansEnglobes"), p.plans_englobes.map((e) => libellePlan(t, lang, e)).join(", ")]] as [string, string][])
              : []),
          ]}
        />
      </details>

      {lifting && (
        <ReasonDialog
          title={t("pc.leverLe", { plan: minusculeInitiale(libellePlan(t, lang, p)) })}
          label={t("pc.motifLevee")}
          phrases="levee"
          hint={t("pc.leveeHint")}
          confirmLabel={t("pc.lever")}
          danger
          onConfirm={async (motif) => {
            await planActions.lever(p.id, motif);
            notify(t("pc.leveOk", { plan: libellePlan(t, lang, p) }));
          }}
          onClose={() => setLifting(false)}
        />
      )}
      {!p.peut_gerer && <p className="pro-sub">{t("pc.lectureSeule")}</p>}
    </section>
  );
}

/* ---------------------------------------------------------------- comptes rendus (contrôle de la levée) */

// Ton du badge d'un compte rendu attendu ; son libellé est la clé « pc.cr.<état> ».
const ETAT_CR: Record<EtatCompteRenduAttendu, Tone> = {
  a_venir: "neutral",
  a_rediger: "warning",
  non_demande: "danger",
  remis: "success",
};

/** Pourquoi « Lever le plan » est désactivé : court ici, le détail module par module est dans la liste (et l'infobulle). */
function LeveeBloquee({ plan: p }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const nomModule = useNomModule();
  const manquants = p.comptes_rendus.filter((c) => c.etat !== "remis");
  const sansPcf = [...new Set(manquants.filter((c) => !c.pcf).map((c) => `M${c.module_numero} · ${nomModule(c.module_numero, c.module_nom)}`))];
  return (
    <p className="pro-callout tone-warning">
      <strong>{t("pc.leveeImpossible")}</strong>{" "}
      {manquants.length > 0 ? t("pc.crManquants", { n: manquants.length }) : raisonLevee(p, lang)}
      {sansPcf.length > 0 && t("pc.sansPcf", { modules: sansPcf.join(", ") })}
    </p>
  );
}

/** Comptes rendus attendus, phase par phase : le plan ne se lève qu'une fois tous remis. */
function ComptesRendusAttendus({ plan: p }: { plan: Plan }) {
  const i18n = useI18n();
  const { t, lang } = i18n;
  const nomModule = useNomModule();
  const crs = p.comptes_rendus ?? [];
  if (crs.length === 0) return null;
  const remis = crs.filter((c) => c.etat === "remis").length;
  const phases = (["urgence", "rehabilitation"] as Phase[]).filter((ph) => crs.some((c) => c.phase === ph));
  return (
    // Ouvert d'office en relèvement tant qu'il en manque : c'est ce qui bloque la levée.
    <details className="pro-plus" open={p.phase === "rehabilitation" && remis < crs.length}>
      <summary>
        {t("pc.crTitre", { r: remis, n: crs.length })}
      </summary>
      {phases.map((ph) => {
        const liste = crs.filter((c) => c.phase === ph);
        return (
          <section key={ph}>
            <h3 className="op-h3">
              {t("pc.crPhase", { phase: t(`dom.phase.${ph}`), r: liste.filter((c) => c.etat === "remis").length, n: liste.length })}
            </h3>
            <div className="rc-table-wrap">
              <table className="rc-table">
                <thead>
                  <tr>
                    <th>{t("pc.module")}</th>
                    <th>{t("pc.etat")}</th>
                    <th>{t("pc.pcf")}</th>
                  </tr>
                </thead>
                <tbody>
                  {liste.map((c) => (
                    <tr key={`${c.phase}-${c.module_numero}`}>
                      <td>
                        M{c.module_numero} · {nomModule(c.module_numero, c.module_nom)}
                      </td>
                      <td>
                        <Badge tone={ETAT_CR[c.etat]}>{t(`pc.cr.${c.etat}`)}</Badge>
                        {c.remis_le && <span className="pro-sub"> {formatDateTime(c.remis_le, lang)}</span>}
                      </td>
                      <td>
                        {c.pcf ? (
                          // Le nom du PCF et son vrai titre (« Directeur de la Santé et de la Population »).
                          nomEtTitre(i18n, c.redacteur, c.autorite) || "—"
                        ) : (
                          <Badge tone="danger">{t("pc.aucunPcf")}</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}
    </details>
  );
}

function PlanDrawer({ id, onglet, onClose }: { id: number; onglet: OngletSuivi | null; onClose: () => void }) {
  const { t, lang } = useI18n();
  const plan = usePlan(id);
  useRafraichissement(plan.data?.etat === "declenche", plan.reload);
  return (
    <Drawer title={plan.data ? libellePlan(t, lang, plan.data) : t("pc.plan")} onClose={onClose}>
      {plan.error && <p className="pro-banner tone-danger is-compact">{plan.error}</p>}
      {plan.data && (plan.data.etat === "declenche" ? <PlanConsole plan={plan.data} onglet={onglet} /> : <PlanLeve plan={plan.data} onglet={onglet} />)}
    </Drawer>
  );
}

function PlanLeve({ plan: p, onglet }: { plan: Plan; onglet: OngletSuivi | null }) {
  const { t, lang } = useI18n();
  return (
    <div className="op-drawer">
      <Dl
        items={[
          [t("pc.type"), nomType(t, lang, p.type.code, p.type.libelle)],
          [t("pc.declencheCol"), t("pc.datePar", { date: formatDateTime(p.declenche_le, lang), par: p.declenche_par })],
          [t("pc.motif"), <TexteTraduisible key="motif" as="div" texte={p.motif} />],
          [t("pc.leveCol"), p.leve_le ? t("pc.datePar", { date: formatDateTime(p.leve_le, lang), par: p.leve_par ?? "—" }) : "—"],
          [t("pc.motifLevee"), p.motif_levee ? <TexteTraduisible key="levee" as="div" texte={p.motif_levee} /> : "—"],
        ]}
      />
      {/* La main courante et les points de situation restent lisibles après la levée. */}
      <SuiviPlan key={`${p.id}-${onglet ?? ""}`} plan={p} initial={onglet} />
      <SuiviEnDirect plan={p} />
      {/* Suite 6, tâche 44 : retour d'expérience après la levée (et après l'exercice). */}
      <ConseilsIA planId={p.id} exercice={p.exercice} cas={["apres_levee", ...(p.exercice ? (["apres_exercice"] as const) : [])]} />
    </div>
  );
}

/* ---------------------------------------------------------------- niveau supérieur */

function RequestUpper({ user, plans }: { user: User; plans: Plan[] }) {
  const { notify } = useToast();
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  // L1 : avec plusieurs plans actifs, la demande porte sur le type choisi (le serveur refuse sinon).
  const [typeCode, setTypeCode] = useState("");
  const typeChoisi = plans.length > 1 ? typeCode || plans[0].type.code : undefined;
  const niveau = t(`dom.niveau.${NIVEAU_SUPERIEUR[roleDeCrise(user)]}`);
  return (
    <section className="op-section">
      {plans.length > 1 && (
        <Field label={t("grav.demande.type")} hint={t("grav.demande.typeHint")} wide>
          <Chips<string>
            label={t("grav.demande.type")}
            value={typeChoisi ?? ""}
            onChange={setTypeCode}
            options={plans.map((p) => ({ value: p.type.code, label: nomType(t, lang, p.type.code, p.type.libelle) }))}
          />
        </Field>
      )}
      <div className="rc-actions">
        <button type="button" className="rc-btn rc-btn--soft" onClick={() => setOpen(true)}>
          {t("pc.demanderPlan", { niveau })}
        </button>
      </div>
      <details className="pro-plus">
        <summary>{t("pc.plusDetails")}</summary>
        <p className="pro-sub">{t("pc.demanderLead", { niveau })}</p>
      </details>
      {open && (
        <ReasonDialog
          title={t("pc.demanderPlan", { niveau })}
          label={t("pc.motifDemande")}
          phrases="niveauSuperieur"
          hint={t("pc.typeHint")}
          confirmLabel={t("pc.envoyerDemande")}
          onConfirm={async (motif) => {
            const demande = await planActions.demanderNiveauSuperieur(motif, typeChoisi);
            notify(t("pc.demandeOk", { ref: demande.reference, territoire: demande.territoire.nom }));
          }}
          onClose={() => setOpen(false)}
        />
      )}
    </section>
  );
}

/** « Plan communal — El Kseur » → « plan communal — El Kseur » : seule l'initiale passe en minuscule. */
function minusculeInitiale(texte: string): string {
  return texte.charAt(0).toLowerCase() + texte.slice(1);
}
