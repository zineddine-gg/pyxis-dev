// Console de l'autorité : changer la phase, lever (seulement une fois remis les comptes rendus des modules pour les
// deux phases), effectifs par module ; demander le plan du niveau supérieur (président de l'APC, wali). OC-13 : suivi
// du plan en onglets (bilan, points de situation, main courante), modules mobilisés (D37, D40, D42).
// L1 (11/12) : plusieurs plans peuvent être actifs sur le territoire (un par type de catastrophe) ; gravité du plan et
// rythme des points de situation.
// L3 (11/12, EQ02-452) : mise en alerte du territoire par l'autorité, sans plan ; « évacuations non faites » signalées
// par la Protection civile (bandeau de la console).
// Allègement du 17/12 (demande de l'utilisateur) : un plan actif se conduit dans l'« espace du plan »
// (/pro/plan-actif/…) ; cette page n'en garde que l'entrée (« Entrer »), la mise en alerte, la demande du niveau
// supérieur et l'historique. L'ancienne adresse d'un plan actif (?id=…&onglet=…, liens des notifications) mène dans son
// espace. Un plan ne se déclenche plus que depuis une demande reçue (écran Demandes) ; un exercice se lance depuis
// Exercices. La console d'un plan (PlanConsole) est la vue « Conduite du plan » de l'espace.

import { useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router";
import { useAnomaliesOuvertes } from "../../../application/evacuations";
import { AlertesAutoriteConsole } from "../alertesAutorite";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { libellePlan, nomType } from "../../../application/libelles";
import { useNomModule } from "../../../application/nomModule";
import { planActions, useEffectifs, usePlan, usePlans, usePlansActifs } from "../../../application/orsec";
import { useRafraichissement } from "../../../application/live";
import { errorMessage } from "../../../application/useAsync";
import { can, roleDeCrise, type User } from "../../../domain/auth";
import { raisonLevee, type EtatCompteRenduAttendu, type Phase, type Plan } from "../../../domain/orsec";
import { suggestionsRelevement } from "../../../domain/recommandations";
import { formatDateTime } from "../../format";
import { nomEtTitre } from "../autorite";
import { ongletSuivi, type OngletSuivi } from "../../../domain/suiviPlan";
import { cheminEspace, plansDeLEspace } from "../espacePlan";
import { LignePlan } from "../espacePlanContexte";
import { menuFor } from "../menu";
import { ModulesMobilises, SuiviPlan } from "../suiviPlan";
import { PostesCommandement } from "../postesCommandement";
import { PrioritesSecours } from "../PrioritesSecours";
import { SuiviEnDirect } from "../suiviGps";
import { RegistreRequisitions } from "../requisitions";
import { SuiviReleveMesures } from "../releve";
import { ChangerGravite, RythmePlan } from "../gravite";
import { ReasonDialog } from "../dialogs";
import { EffectifsTable } from "../orsecBits";
import { useToast } from "../useToast";
import { Badge, Chips, Dl, Drawer, Empty, Field, PageHead, RaisonBouton, type Tone } from "../ui";
import { ConseilsIA } from "../ConseilsIA";
import { BoutonDeclencherPlan } from "../declencherPlan";
import TexteTraduisible from "../../components/TexteTraduisible";
import { useConfirmer } from "../useConfirmer";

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
  // D44 : la liste se rafraîchit toutes les 15 s tant qu'un plan est actif.
  useRafraichissement((actifs.data?.length ?? 0) > 0, actifs.reload);
  const onglet = ongletSuivi(params.get("onglet"));
  const { t } = useI18n();
  if (!user) return null;

  const niveau = NIVEAU_DU_ROLE[roleDeCrise(user)];
  // Plans actifs que l'autorité conduit ou suit (son territoire, les plans qui l'englobent, les plans rattachés).
  const enCours = plansDeLEspace(user, actifs.data);
  // L1 : plans actifs du territoire de l'autorité (un par type de catastrophe) : la demande du niveau supérieur porte
  // sur l'un d'eux.
  const mesPlans = enCours.filter((p) => p.territoire.id === user.territoire_id);
  const territoire = user.territoire_nom ?? t("pc.votreTerritoire");

  // 17/12 : un plan actif se conduit dans son espace ; l'onglet demandé par le lien y est repris.
  if (focus && enCours.some((p) => p.id === focus)) {
    return <Navigate to={`${cheminEspace(focus)}${onglet ? `?onglet=${onglet}` : ""}`} replace />;
  }

  return (
    <div className="rc-page">
      <PageHead
        eyebrow={territoire}
        title={t("dom.planOrsec", { niveau: t(`dom.niveau.${niveau}`) })}
        lead={t("pc.lead")}
        leadPlus={t("pc.leadPlus")}
      />
      {/* 20/12 : le P/APC ou le wali (ou son représentant) peut déclencher un plan seul, sans demande. */}
      <BoutonDeclencherPlan />

      {actifs.error && <p className="pro-banner tone-danger is-compact">{actifs.error}</p>}
      {actifs.data && enCours.length > 0 && (
        <section className="op-section">
          <h2 className="op-h2">{t("ep.console.enCours")}</h2>
          <div className="ep-lignes">
            {enCours.map((p) => (
              <LignePlan key={p.id} plan={p} />
            ))}
          </div>
        </section>
      )}
      {actifs.data && enCours.length === 0 && (
        <section className="op-section">
          <Empty>{t("ep.console.aucun")}</Empty>
          <p className="pro-sub">{t("ep.console.comment")}</p>
          <div className="rc-actions">
            {can(user, "demande:traiter") && (
              <Link className="rc-btn rc-btn--soft" to="/pro/demandes">
                {t("ep.console.demandes")}
              </Link>
            )}
            {menuFor(user).some((i) => i.path === "exercices") && (
              <Link className="rc-btn rc-btn--soft" to="/pro/exercices">
                {t("ep.console.exercices")}
              </Link>
            )}
          </div>
        </section>
      )}

      {/* L3 : mise en alerte sans plan (wali, président de l'APC) ; le ministre voit les alertes en cours. */}
      <AlertesAutoriteConsole peutMettre={["president_apc", "wali"].includes(roleDeCrise(user))} />

      {NIVEAU_SUPERIEUR[roleDeCrise(user)] && <RequestUpper user={user} plans={mesPlans} />}

      {!!leves.data?.length && (
        <section className="op-section">
          <details className="pro-plus">
            <summary>{t("pc.historique", { n: Math.min(leves.data.length, 10) })}</summary>
            <PlanList plans={leves.data.slice(0, 10)} onOpen={(p) => setParams({ id: String(p.id) })} />
          </details>
        </section>
      )}

      {actifs.data && focus && !enCours.some((p) => p.id === focus) && (
        <PlanDrawer id={focus} onglet={onglet} onClose={() => setParams({})} />
      )}
    </div>
  );
}

export function PlanList({ plans, onOpen }: { plans: Plan[]; onOpen: (plan: Plan) => void }) {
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

/* ---------------------------------------------------------------- plan actif */

/** Décisions de l'autorité sur un plan actif, sans retour en arrière : urgence → relèvement → levée. En tête de la
 *  console, et (17/12) dans l'en-tête de l'espace du plan. Rien pour un compte qui ne gère pas le plan. */
export function BoutonsDecision({ plan: p }: { plan: Plan }) {
  const confirmer = useConfirmer();
  const { lang, t } = useI18n();
  const { notify, fail } = useToast();
  const [lifting, setLifting] = useState(false);
  const [pending, setPending] = useState(false);
  const enIntervention = p.phase === "urgence";

  async function passerEnRehabilitation() {
    if (!(await confirmer(t("pc.confirmerReleve")))) return;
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

  if (!p.peut_gerer || p.etat !== "declenche") return null;
  return (
    <>
      {enIntervention ? (
        <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={() => void passerEnRehabilitation()}>
          {t("pc.passerReleve")}
        </button>
      ) : (
        (p.peut_lever ?? true) && (
          // Levée bloquée tant qu'un compte rendu attendu (intervention ou relèvement) n'est pas remis. Suite 3 : le
          // wali qui décide sur un plan communal rattaché ne le lève pas.
          <>
            <button
              type="button"
              className="rc-btn rc-btn--danger"
              disabled={!p.levee_possible}
              title={p.levee_possible ? undefined : (raisonLevee(p, lang) ?? undefined)}
              onClick={() => setLifting(true)}
            >
              {t("pc.lever")}
            </button>
            {/* Suite 10 (lot B, P2) : la raison du blocage est écrite, pas seulement dans l'info-bulle. */}
            <RaisonBouton texte={p.levee_possible ? null : raisonLevee(p, lang)} />
          </>
        )
      )}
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
    </>
  );
}

/** Console d'un plan actif. `dansLEspace` (17/12) : vue « Conduite du plan » de l'espace du plan, dont l'en-tête porte
 *  déjà le titre et les décisions, et dont d'autres vues portent le suivi (bilan, points…), la carte, les postes de
 *  commandement et le suivi en direct. */
export function PlanConsole({ plan: p, onglet, dansLEspace = false }: { plan: Plan; onglet?: OngletSuivi | null; dansLEspace?: boolean }) {
  const { lang, t } = useI18n();
  const effectifs = useEffectifs(p.id);
  // L3 : évacuations signalées « non faites » ou « pas commencées » par la Protection civile, encore ouvertes.
  const anomalies = useAnomaliesOuvertes(p.id);
  const [, setParams] = useSearchParams();
  // D44 : les effectifs du plan actif sont relus toutes les 15 s.
  useRafraichissement(p.etat === "declenche", effectifs.reload);

  // Deux phases, sans retour en arrière : urgence → relèvement → levée.
  const enIntervention = p.phase === "urgence";
  const releve = suggestionsRelevement(p, t, lang);

  return (
    <section className={`plan-console${p.exercice ? " is-exercice" : ""}${dansLEspace ? " is-espace" : ""}`}>
      <div className="plan-console__head">
        <div>
          {!dansLEspace && (
            <>
              <span className="plan-console__live">
                <i aria-hidden="true" /> {t(p.exercice ? "pc.exerciceEnCours" : "pc.planDeclenche")}
              </span>
              <h2>{libellePlan(t, lang, p)}</h2>
            </>
          )}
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
        {!dansLEspace && <BoutonsDecision plan={p} />}
      </div>

      {(anomalies.data?.length ?? 0) > 0 && (
        <p className="pro-banner tone-danger" role="alert">
          <strong>{t("l3.ano.console", { n: anomalies.data?.length ?? 0 })}</strong>{" "}
          {dansLEspace ? (
            <Link className="rc-btn rc-btn--ghost" to={cheminEspace(p.id, "remontees", "evacuations")}>
              {t("l3.ano.voir")}
            </Link>
          ) : (
            <button type="button" className="rc-btn rc-btn--ghost" onClick={() => setParams({ id: String(p.id), onglet: "evacuations" })}>
              {t("l3.ano.voir")}
            </button>
          )}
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
      {/* Suite 4, tâche 28 : ordre de priorité de la loi 24-04, art. 68 (aide, ne bloque rien). */}
      <PrioritesSecours />
      {/* Suite 6, tâche 44 : conseils de l'IA (aide à la décision, l'humain décide). */}
      <ConseilsIA planId={p.id} exercice={p.exercice} cas={["premiere_heure", "oublis", "point_situation", "et_si"]} />
      {/* L5, suite 7 (tâche 54) : en relèvement, les mesures de tous les modules en haut de la console, ouvertes. */}
      {!enIntervention && <SuiviReleveMesures key={p.id} planId={p.id} enHaut />}

      {/* OC-13 : bilan, points de situation et main courante, en onglets (dans l'espace du plan : ses propres vues). */}
      {!dansLEspace && <SuiviPlan key={`${p.id}-${onglet ?? ""}`} plan={p} initial={onglet} />}

      {/* L4 : tente du PCO et poste fixe du PCF, sur la carte, avec l'historique des déplacements (dans l'espace du
          plan : vue « Carte »). */}
      {!dansLEspace && <PostesCommandement plan={p} />}
      {!dansLEspace && <SuiviEnDirect plan={p} />}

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

export function PlanDrawer({ id, onglet, onClose }: { id: number; onglet: OngletSuivi | null; onClose: () => void }) {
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

/** `compact` (espace du plan, 17/12) : seulement le bouton de l'en-tête et sa fenêtre, pour le plan de l'espace. */
export function RequestUpper({ user, plans, compact = false }: { user: User; plans: Plan[]; compact?: boolean }) {
  const { notify } = useToast();
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  // L1 : avec plusieurs plans actifs, la demande porte sur le type choisi (le serveur refuse sinon). Un seul plan : son
  // type, toujours précisé (le territoire peut avoir d'autres plans actifs que celui de l'espace).
  const [typeCode, setTypeCode] = useState("");
  const typeChoisi = plans.length > 1 ? typeCode || plans[0].type.code : plans[0]?.type.code;
  const niveau = t(`dom.niveau.${NIVEAU_SUPERIEUR[roleDeCrise(user)]}`);
  const fenetre = open && (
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
  );
  if (compact) {
    return (
      <>
        <button type="button" className="rc-btn rc-btn--soft" title={t("pc.demanderLead", { niveau })} onClick={() => setOpen(true)}>
          {t("pc.demanderPlan", { niveau })}
        </button>
        {fenetre}
      </>
    );
  }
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
      {fenetre}
    </section>
  );
}

/** « Plan communal — El Kseur » → « plan communal — El Kseur » : seule l'initiale passe en minuscule. */
function minusculeInitiale(texte: string): string {
  return texte.charAt(0).toLowerCase() + texte.slice(1);
}
