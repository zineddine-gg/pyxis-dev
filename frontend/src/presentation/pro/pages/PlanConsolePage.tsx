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
import { planActions, useEffectifs, usePlan, usePlans, usePlansActifs, useReferentiel } from "../../../application/orsec";
import { useRafraichissement } from "../../../application/live";
import { errorMessage } from "../../../application/useAsync";
import { roleDeCrise, type User } from "../../../domain/auth";
import { NIVEAUX, PHASE_NOM, PHASES, type EtatCompteRenduAttendu, type GravitePlan, type Phase, type Plan } from "../../../domain/orsec";
import { suggestionsRelevement } from "../../../domain/recommandations";
import { formatDateTime } from "../../format";
import { nomEtTitre } from "../autorite";
import { ongletSuivi, type OngletSuivi } from "../../../domain/suiviPlan";
import { ModulesMobilises, SuiviPlan } from "../suiviPlan";
import { PostesCommandement } from "../postesCommandement";
import { RegistreRequisitions } from "../requisitions";
import { SuiviReleveMesures } from "../releve";
import { ChangerGravite, ChoixGravite, RythmePlan } from "../gravite";
import { ReasonDialog } from "../dialogs";
import { EffectifsTable } from "../orsecBits";
import { useToast } from "../useToast";
import { Badge, Chips, Dl, Drawer, Field, PageHead, type Tone } from "../ui";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";

const NIVEAU_DU_ROLE: Record<string, "commune" | "wilaya" | "national"> = {
  president_apc: "commune",
  wali: "wilaya",
  ministre: "national",
};
const NIVEAU_SUPERIEUR: Record<string, string> = { president_apc: "de wilaya", wali: "national" };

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
  const { t } = useI18n();
  if (!user) return null;

  const niveau = NIVEAU_DU_ROLE[roleDeCrise(user)];
  // L1 : tous les plans actifs du territoire de l'autorité (un par type de catastrophe), jamais mélangés.
  const mesPlans = actifs.data?.filter((p) => p.territoire.id === user.territoire_id) ?? [];
  const monPlan =
    mesPlans.find((p) => p.id === choisi) ?? mesPlans.find((p) => p.id === focus) ?? mesPlans[0];
  const autres = actifs.data?.filter((p) => !mesPlans.some((m) => m.id === p.id)) ?? [];
  const territoire = user.territoire_nom ?? "votre territoire";

  return (
    <div className="rc-page">
      <PageHead
        eyebrow={territoire}
        title={`Plan ORSEC ${NIVEAUX[niveau]}`}
        lead="Déclencher, faire évoluer, lever le plan de votre niveau."
        leadPlus="À chaque déclenchement, les territoires voisins et le niveau supérieur passent automatiquement en alerte."
      />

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
              label: `${p.type.libelle}${p.gravite === "critique" ? ` · ${t("grav.critique")}` : ""} · ${PHASES[p.phase]}`,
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
          <h2 className="op-h2">{roleDeCrise(user) === "president_apc" ? "Plans qui couvrent votre commune" : "Autres plans actifs sur votre territoire"}</h2>
          <PlanList plans={autres} onOpen={(p) => setParams({ id: String(p.id) })} />
        </section>
      )}

      {!!leves.data?.length && (
        <section className="op-section">
          <details className="pro-plus">
            <summary>Historique : plans levés ({Math.min(leves.data.length, 10)})</summary>
            <PlanList plans={leves.data.slice(0, 10)} onOpen={(p) => setParams({ id: String(p.id) })} />
          </details>
        </section>
      )}

      {focus && !mesPlans.some((p) => p.id === focus) && <PlanDrawer id={focus} onglet={onglet} onClose={() => setParams({})} />}
    </div>
  );
}

function PlanList({ plans, onOpen }: { plans: Plan[]; onOpen: (plan: Plan) => void }) {
  return (
    <ul className="op-list">
      {plans.map((p) => (
        <li key={p.id}>
          <button type="button" className={`op-row grav-${p.etat === "declenche" ? 4 : 1}${p.etat === "leve" ? " is-closed" : ""}`} onClick={() => onOpen(p)}>
            <span className="op-row__main">
              <span className="op-row__ref">
                {p.reference}
                {p.exercice && " · exercice"}
              </span>
              <strong>{p.libelle}</strong>
              <span className="op-row__desc">
                {p.type.libelle}
                {p.plan_englobant && ` · sous le ${minusculeInitiale(p.plan_englobant.libelle)}`}
              </span>
            </span>
            <span className="op-row__side">
              <Badge tone={p.etat === "declenche" ? "danger" : "neutral"}>{p.etat === "declenche" ? PHASES[p.phase] : "Levé"}</Badge>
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
  const { t } = useI18n();
  const referentiel = useReferentiel();
  const [type, setType] = useState("");
  const [motif, setMotif] = useState("");
  const [exercice, setExercice] = useState(false);
  // L1 : gravité choisie par l'autorité (normale par défaut ; critique : points de situation plus fréquents).
  const [gravite, setGravite] = useState<GravitePlan | "">("normale");
  // L1 : un seul plan par type de catastrophe et par territoire : les types déjà actifs ne sont pas proposés.
  const dejaActifs = new Set(actifs.map((p) => p.type.code));
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const niveauCode = NIVEAU_DU_ROLE[roleDeCrise(user)];
  const niveau = NIVEAUX[niveauCode];
  // L3 : types C1, C2, C4, C5, C6, C9 : la zone d'évacuation est décidée avec le déclenchement (choix de
  // l'application). Au niveau national, la zone n'est pas demandée ici (point à valider : voir taches/L3_RAPPORT.md).
  const avecEvacuation = evacuationAuDeclenchement(type) && niveauCode !== "national";
  const optionsEvacuation = useOptionsDeclenchement(type, avecEvacuation);

  /** Contrôles communs, puis déclenchement (avec la zone d'évacuation si le type l'exige). */
  async function declencher(evacuation: EvacuationIn | null): Promise<string> {
    if (motif.trim().length < 5) throw new Error("Indiquez le motif du déclenchement (5 caractères au moins).");
    const quoi = `${exercice ? "l'EXERCICE du " : "le "}plan ${niveau} sur ${user.territoire_nom}`;
    const suite = evacuation ? ` ${t("l3.trig.confirmEvacuation")}` : "";
    if (!window.confirm(`Déclencher ${quoi} ? Les modules seront mobilisés et les voisins mis en alerte.${suite}`)) {
      throw new Error(t("l3.trig.annule"));
    }
    const plan = await planActions.declencher(type, motif.trim(), exercice, gravite || undefined, evacuation);
    return `${plan.libelle} déclenché${exercice ? " (exercice)" : ""}.${evacuation ? ` ${t("l3.trig.okEvacuation")}` : ""}`;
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
        {actifs.length === 0 && <h2 className="op-h2">Aucun plan actif sur {user.territoire_nom}</h2>}
        <details className="pro-plus">
          <summary>Plus de détails</summary>
          <p className="pro-sub">Les demandes des modules arrivent dans « Demandes ». Vous pouvez aussi déclencher directement.</p>
          <p className="pro-sub">Exercice : les notifications sont préfixées « [EXERCICE] » et le plan est exclu des indicateurs.</p>
        </details>
      </div>
      <div className="pro-form">
        <Field label="Type de catastrophe" wide>
          <select className="pro-input" required value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">Choisir la catégorie</option>
            {referentiel.data?.types.map((ty) => (
              <option key={ty.code} value={ty.code} disabled={dejaActifs.has(ty.code)}>
                {ty.code} — {ty.libelle}
                {dejaActifs.has(ty.code) ? ` (${t("grav.typeDejaActif")})` : ""}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Motif" wide>
          <PhrasesRapides groupe="declenchement" value={motif} onChange={setMotif} maxLength={1000} />
          <TexteDictable rows={3} maxLength={1000} required value={motif} onChange={setMotif} />
        </Field>
        <ChoixGravite value={gravite} onChange={setGravite} />
        <label className="pro-check is-wide" title="Notifications préfixées « [EXERCICE] », exclu des indicateurs">
          <input type="checkbox" checked={exercice} onChange={(e) => setExercice(e.target.checked)} />
          <i aria-hidden="true" />
          <span>Exercice</span>
        </label>
        {avecEvacuation && <p className="pro-callout tone-warning is-wide">{t("l3.trig.evacuationLead")}</p>}
        {error && <p className="pro-banner tone-danger is-compact is-wide">{error}</p>}
      </div>
      {!avecEvacuation && (
        <div className="rc-actions">
          <button type="submit" className="rc-btn rc-btn--danger" disabled={pending || !type}>
            {pending ? "Déclenchement…" : `Déclencher le plan ${niveau}`}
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
  const releve = suggestionsRelevement(p);

  async function passerEnRehabilitation() {
    if (
      !window.confirm(
        "Passer le plan en phase de relèvement ?\n\nLa phase d'urgence se termine : le PCF de chaque module engagé " +
          "rédige le compte rendu de cette phase. Le PCF de chaque module mobilisé pour le relèvement rédige aussi, " +
          "au fil de la phase, celui du relèvement. Le plan ne pourra être levé qu'une fois tous ces comptes rendus " +
          "remis. Les modules absents du relèvement sont libérés. On ne revient pas en phase d'urgence.",
      )
    )
      return;
    setPending(true);
    try {
      await planActions.changerPhase(p.id, "rehabilitation");
      notify("Phase de relèvement : comptes rendus d'urgence et de relèvement demandés aux modules.");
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
            <i aria-hidden="true" /> {p.exercice ? "Exercice en cours" : "Plan déclenché"}
          </span>
          <h2>{p.libelle}</h2>
          <p className="pro-sub">
            {p.type.code} — {p.type.libelle} · déclenché le {formatDateTime(p.declenche_le, lang)} par {p.declenche_par}
          </p>
          <RythmePlan plan={p} />
          <ChangerGravite plan={p} />
        </div>
        {p.peut_gerer &&
          (enIntervention ? (
            <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={() => void passerEnRehabilitation()}>
              Passer en relèvement
            </button>
          ) : (p.peut_lever ?? true) && (
            // Levée bloquée tant qu'un compte rendu attendu (intervention ou relèvement) n'est pas remis. Suite 3 : le
            // wali qui décide sur un plan communal rattaché ne le lève pas.
            <button
              type="button"
              className="rc-btn rc-btn--danger"
              disabled={!p.levee_possible}
              title={p.levee_possible ? undefined : (p.levee_raison ?? undefined)}
              onClick={() => setLifting(true)}
            >
              Lever le plan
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
        <strong>Phase : {PHASES[p.phase]}</strong>
        {p.peut_gerer && (enIntervention ? " · prochaine étape : relèvement" : " · prochaine étape : levée du plan")}
      </p>
      {p.peut_gerer && (p.peut_lever ?? true) && !enIntervention && !p.levee_possible && p.levee_raison && <LeveeBloquee plan={p} />}

      {/* OC-13 : bilan, points de situation et main courante, en onglets. */}
      <SuiviPlan key={`${p.id}-${onglet ?? ""}`} plan={p} initial={onglet} />

      {/* L4 : tente du PCO et poste fixe du PCF, sur la carte, avec l'historique des déplacements. */}
      <PostesCommandement plan={p} />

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
      {/* L5 : où en sont les mesures de relèvement, module par module. */}
      {!enIntervention && <SuiviReleveMesures key={p.id} planId={p.id} />}
      {releve.length > 0 && (
        <section className="pro-callout tone-warning" aria-label="Suggestions fondées sur les règles métier">
          <strong>À suivre pendant le relèvement</strong>
          <ul>{releve.map((suggestion) => <li key={suggestion}>{suggestion}</li>)}</ul>
        </section>
      )}

      <details className="pro-plus">
        <summary>
          Effectifs par module
          {effectifs.data && ` · ${effectifs.data.total_appeles} appelés, ${effectifs.data.total_confirmes} confirmés`}
        </summary>
        {effectifs.data ? <EffectifsTable effectifs={effectifs.data} /> : <p className="pro-sub">Chargement…</p>}
      </details>

      {p.consignes && (
        <details className="pro-plus">
          <summary>Consignes envoyées aux citoyens</summary>
          <p className="pro-callout tone-warning">{p.consignes}</p>
        </details>
      )}

      <details className="pro-plus">
        <summary>Plus de détails</summary>
        {p.peut_gerer && (
          <p className="pro-sub">
            {enIntervention
              ? "À la fin de l'urgence, passez en relèvement : chaque module engagé rédige son compte rendu d'urgence, et chaque module mobilisé pour le relèvement celui de cette phase. Le plan se lève à la fin du relèvement, une fois tous ces comptes rendus remis."
              : "Le plan ne se lève qu'une fois remis le compte rendu d'urgence de chaque module engagé dans la phase d'urgence et le compte rendu de relèvement de chaque module mobilisé pour le relèvement (un module venu en renfort reçoit aussi le sien). Avec le rapport de levée, ils forment le rapport général, complet dès la levée."}
          </p>
        )}
        <Dl
          items={[
            ["Motif", <TexteTraduisible key="motif" as="div" texte={p.motif} />],
            ...(p.plan_englobant ? ([["Englobé par", p.plan_englobant.libelle]] as [string, string][]) : []),
            ...(p.plans_englobes.length ? ([["Plans englobés", p.plans_englobes.map((e) => e.libelle).join(", ")]] as [string, string][]) : []),
          ]}
        />
      </details>

      {lifting && (
        <ReasonDialog
          title={`Lever le ${minusculeInitiale(p.libelle)}`}
          label="Motif de la levée"
          phrases="levee"
          hint={`Fin de la ${PHASE_NOM.rehabilitation} : les comptes rendus des modules pour les deux phases sont tous remis, le rapport général part complet à l'autorité supérieure. Les modules et les agents sont libérés, les alertes causées par ce plan sont levées. Les plans englobés restent actifs : leurs autorités reçoivent une proposition de levée (après leur propre passage en relèvement).`}
          confirmLabel="Lever le plan"
          danger
          onConfirm={async (motif) => {
            await planActions.lever(p.id, motif);
            notify(`${p.libelle} levé.`);
          }}
          onClose={() => setLifting(false)}
        />
      )}
      {!p.peut_gerer && <p className="pro-sub">Ce plan relève d'une autre autorité : lecture seule.</p>}
    </section>
  );
}

/* ---------------------------------------------------------------- comptes rendus (contrôle de la levée) */

const ETAT_CR: Record<EtatCompteRenduAttendu, { label: string; tone: Tone }> = {
  a_venir: { label: "Demandé au passage en relèvement", tone: "neutral" },
  a_rediger: { label: "À rédiger par le PCF", tone: "warning" },
  non_demande: { label: "Pas encore demandé", tone: "danger" },
  remis: { label: "Remis", tone: "success" },
};

/** Pourquoi « Lever le plan » est désactivé : court ici, le détail module par module est dans la liste (et l'infobulle). */
function LeveeBloquee({ plan: p }: { plan: Plan }) {
  const manquants = p.comptes_rendus.filter((c) => c.etat !== "remis");
  const sansPcf = [...new Set(manquants.filter((c) => !c.pcf).map((c) => `M${c.module_numero} · ${c.module_nom}`))];
  return (
    <p className="pro-callout tone-warning">
      <strong>Levée pas encore possible.</strong>{" "}
      {manquants.length > 0
        ? `${manquants.length} compte(s) rendu(s) des modules ne sont pas remis : la levée exige ceux des deux phases (liste ci-dessous).`
        : p.levee_raison}
      {sansPcf.length > 0 &&
        ` Aucun compte de PCF pour ${sansPcf.join(", ")} : créez-le dans l'administration des comptes pour qu'il rédige son compte rendu.`}
    </p>
  );
}

/** Comptes rendus attendus, phase par phase : le plan ne se lève qu'une fois tous remis. */
function ComptesRendusAttendus({ plan: p }: { plan: Plan }) {
  const i18n = useI18n();
  const { lang } = i18n;
  const crs = p.comptes_rendus ?? [];
  if (crs.length === 0) return null;
  const remis = crs.filter((c) => c.etat === "remis").length;
  const phases = (["urgence", "rehabilitation"] as Phase[]).filter((ph) => crs.some((c) => c.phase === ph));
  return (
    // Ouvert d'office en relèvement tant qu'il en manque : c'est ce qui bloque la levée.
    <details className="pro-plus" open={p.phase === "rehabilitation" && remis < crs.length}>
      <summary>
        Comptes rendus des modules · {remis}/{crs.length} remis
      </summary>
      {phases.map((ph) => {
        const liste = crs.filter((c) => c.phase === ph);
        return (
          <section key={ph}>
            <h3 className="op-h3">
              Phase {PHASES[ph].toLowerCase()} ({liste.filter((c) => c.etat === "remis").length}/{liste.length})
            </h3>
            <div className="rc-table-wrap">
              <table className="rc-table">
                <thead>
                  <tr>
                    <th>Module</th>
                    <th>État</th>
                    <th>PCF</th>
                  </tr>
                </thead>
                <tbody>
                  {liste.map((c) => (
                    <tr key={`${c.phase}-${c.module_numero}`}>
                      <td>
                        M{c.module_numero} · {c.module_nom}
                      </td>
                      <td>
                        <Badge tone={ETAT_CR[c.etat].tone}>{ETAT_CR[c.etat].label}</Badge>
                        {c.remis_le && <span className="pro-sub"> {formatDateTime(c.remis_le, lang)}</span>}
                      </td>
                      <td>
                        {c.pcf ? (
                          // Le nom du PCF et son vrai titre (« Directeur de la Santé et de la Population »).
                          nomEtTitre(i18n, c.redacteur, c.autorite) || "—"
                        ) : (
                          <Badge tone="danger">Aucun compte de PCF : à créer</Badge>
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
  const plan = usePlan(id);
  useRafraichissement(plan.data?.etat === "declenche", plan.reload);
  return (
    <Drawer title={plan.data?.libelle ?? "Plan"} onClose={onClose}>
      {plan.error && <p className="pro-banner tone-danger is-compact">{plan.error}</p>}
      {plan.data && (plan.data.etat === "declenche" ? <PlanConsole plan={plan.data} onglet={onglet} /> : <PlanLeve plan={plan.data} onglet={onglet} />)}
    </Drawer>
  );
}

function PlanLeve({ plan: p, onglet }: { plan: Plan; onglet: OngletSuivi | null }) {
  const { lang } = useI18n();
  return (
    <div className="op-drawer">
      <Dl
        items={[
          ["Type", p.type.libelle],
          ["Déclenché", `${formatDateTime(p.declenche_le, lang)} par ${p.declenche_par}`],
          ["Motif", <TexteTraduisible key="motif" as="div" texte={p.motif} />],
          ["Levé", p.leve_le ? `${formatDateTime(p.leve_le, lang)} par ${p.leve_par ?? "—"}` : "—"],
          ["Motif de la levée", p.motif_levee ? <TexteTraduisible key="levee" as="div" texte={p.motif_levee} /> : "—"],
        ]}
      />
      {/* La main courante et les points de situation restent lisibles après la levée. */}
      <SuiviPlan key={`${p.id}-${onglet ?? ""}`} plan={p} initial={onglet} />
    </div>
  );
}

/* ---------------------------------------------------------------- niveau supérieur */

function RequestUpper({ user, plans }: { user: User; plans: Plan[] }) {
  const { notify } = useToast();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  // L1 : avec plusieurs plans actifs, la demande porte sur le type choisi (le serveur refuse sinon).
  const [typeCode, setTypeCode] = useState("");
  const typeChoisi = plans.length > 1 ? typeCode || plans[0].type.code : undefined;
  const niveau = NIVEAU_SUPERIEUR[roleDeCrise(user)];
  return (
    <section className="op-section">
      {plans.length > 1 && (
        <Field label={t("grav.demande.type")} hint={t("grav.demande.typeHint")} wide>
          <Chips<string>
            label={t("grav.demande.type")}
            value={typeChoisi ?? ""}
            onChange={setTypeCode}
            options={plans.map((p) => ({ value: p.type.code, label: p.type.libelle }))}
          />
        </Field>
      )}
      <div className="rc-actions">
        <button type="button" className="rc-btn rc-btn--soft" onClick={() => setOpen(true)}>
          Demander le plan {niveau}
        </button>
      </div>
      <details className="pro-plus">
        <summary>Plus de détails</summary>
        <p className="pro-sub">
          Vos moyens ne suffisent plus ? Demandez le <strong>plan {niveau}</strong> : l'autorité du niveau supérieur
          décide (décret n° 19-59). Rien n'est proposé automatiquement.
        </p>
      </details>
      {open && (
        <ReasonDialog
          title={`Demander le plan ${niveau}`}
          label="Motif de la demande"
          phrases="niveauSuperieur"
          hint="Le type de catastrophe est celui de votre plan actif."
          confirmLabel="Envoyer la demande"
          onConfirm={async (motif) => {
            const demande = await planActions.demanderNiveauSuperieur(motif, typeChoisi);
            notify(`Demande ${demande.reference} envoyée (${demande.territoire.nom}).`);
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
