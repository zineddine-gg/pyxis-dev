// Espace du plan (demande de l'utilisateur du 17/12) : /pro/plan-actif/:planId/:onglet/:vue. On y « entre » depuis le
// bandeau des plans actifs ou l'accueil ; le menu de gauche devient les onglets du plan (ProLayout) et « Sortir du
// plan » ramène à l'accueil. En-tête : le plan, son territoire, sa phase, la marque EXERCICE ; pour l'autorité, les
// décisions (passer en relèvement, lever, évacuer : l'autorité décide seule). Chaque vue reprend un écran existant,
// sans rien changer à ses règles (le serveur reste juge des droits). Un plan levé ferme l'espace proprement.
// Une ancienne adresse (?onglet=bilan|points|…, liens des notifications) ouvre la vue qui montre cet onglet du suivi.
// L2 : un PCF ou un PCO représentant d'une autorité garde son espace de module ; les décisions de l'autorité (boutons
// de l'en-tête, vue « Conduite du plan ») s'y ajoutent. Les vues des alertes, interventions et demandes ne montrent que
// ce qui relève du plan (relevDuPlan) ; dans un exercice, elles sont fermées (un exercice ne prend aucun signalement
// réel). Les liens des écrans repris (intervention, zone, moyens) restent dans l'espace (useLienPro).

import { useCallback, useState } from "react";
import { Link, Navigate, NavLink, useParams, useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { evacuationActions, useEvacuationsDuPlan, useOptionsEvacuation } from "../../../application/evacuations";
import { errorMessage } from "../../../application/useAsync";
import { useToast } from "../useToast";
import { useI18n } from "../../../application/i18n";
import { libellePlan, nomType } from "../../../application/libelles";
import { useRafraichissement } from "../../../application/live";
import { useInterventions, usePlan } from "../../../application/orsec";
import { roleDeCrise, type User } from "../../../domain/auth";
import { peutSaisir } from "../../../domain/evacuation";
import type { Intervention, Plan } from "../../../domain/orsec";
import { ongletSuivi, type OngletSuivi } from "../../../domain/suiviPlan";
import { ConseilsIA } from "../ConseilsIA";
import { DemandeInterneDialog, DemandesATraiterPcf } from "../demandesPcf";
import { BilanFeux } from "../bilanFeux";
import {
  cheminEspace,
  cheminVueEspace,
  decideCommeAutorite,
  estOngletEspace,
  modeEspace,
  ongletsEspace,
  plansDeLEspace,
  relevDuPlan,
  vueDuSuivi,
  vueParDefaut,
  vuesEspace,
  type VueEspace,
} from "../espacePlan";
import { LienProContexte, type LienPro, type SignalementDuPlan } from "../espacePlanEtat";
import { EvacuationDrawer, EvacuationForm } from "../evacuations";
import { ChiffreVue } from "../badgesEspace";
import { menuFor } from "../menu";
import { zoneTexte } from "../evacuationsCarte";
import { SuiviReleveMesures } from "../releve";
import { SuiviPlan } from "../suiviPlan";
import { Badge, Empty } from "../ui";
import { AgentsModulePage } from "./AgentPages";
import AlertesModulePage from "./AlertesModulePage";
import ComptesRendusPage from "./ComptesRendusPage";
import CoordinationSecuritePage from "./CoordinationSecuritePage";
import EchangesInformationPage from "./EchangesInformationPage";
import HebergementPage from "./HebergementPage";
import InondationPage from "./InondationPage";
import InterventionsPage from "./InterventionsPage";
import MonEquipePage from "./MonEquipePage";
import MoyensPage from "./MoyensPage";
import { BoutonsDecision, PlanConsole, RequestUpper } from "./PlanConsolePage";
import SituationPage, { LecturePlan } from "./SituationPage";
import TableauSituationPage from "./TableauSituationPage";
import ZonesInterditesPage from "./ZonesInterditesPage";
import ZonesSurveilleesPage from "./ZonesSurveilleesPage";
import "../espacePlan.css";

/** Vues qui reprennent un onglet du suivi du plan (SuiviPlan, OC-13). */
const VUES_DU_SUIVI: Partial<Record<VueEspace, OngletSuivi>> = {
  bilan: "bilan",
  points: "points",
  evacuations: "evacuations",
  "main-courante": "main-courante",
  "messages-pcf": "messages-pcf",
  "decisions-pcf": "decisions-pcf",
  preparation: "preparation",
  "demandes-pc": "demandes-pc",
  retards: "retards",
  superieur: "superieur",
  "agents-sans-reponse": "agents",
  outils: "outils",
};

/** Libellé d'une vue : celui de l'onglet du suivi quand la vue en reprend un. */
function libelleVue(t: (cle: string) => string, vue: VueEspace): string {
  const suivi = VUES_DU_SUIVI[vue];
  return t(suivi ? `sp.tab.${suivi}` : `ep.vue.${vue}`);
}

/** Pages repries dont un lien peut rester dans l'espace : la vue de l'espace qui les montre. */
const VUE_DE_LA_PAGE: Record<string, VueEspace> = {
  interventions: "interventions",
  "zones-surveillees": "zones-surveillees",
  "zones-interdites": "zones-interdites",
  moyens: "moyens",
  "coordination-securite": "coordination",
  "comptes-rendus": "comptes-rendus",
};

/** Un changement de plan (« Entrer » dans un autre plan depuis le bandeau) remonte toute la page : rien de l'ancien
 *  plan (donnée chargée, tiroirs, puces) ne survit sous l'adresse du nouveau. */
export default function EspacePlanPage() {
  const { planId } = useParams();
  return <EspaceDuPlan key={planId ?? ""} />;
}

function EspaceDuPlan() {
  const { user } = useAuth();
  const { planId, onglet, vue } = useParams();
  const [params] = useSearchParams();
  const id = Number(planId) || null;
  const plan = usePlan(id);
  // Le plan (phase, gravité, modules, levée) est relu toutes les 10 s tant qu'il est actif.
  useRafraichissement(plan.data?.etat === "declenche", plan.reload, 10_000);
  const { t } = useI18n();
  if (!user) return null;

  const mode = modeEspace(user);
  if (!mode) return <EspaceFerme message={t("ep.sansEspace")} />;
  // Tant que la réponse n'est pas celle du plan demandé, rien n'est décidé (ni redirection, ni contrôle d'accès).
  const p = plan.data && plan.data.id === id ? plan.data : undefined;
  if (!p) {
    // Suite 10 (lot B, P1) : un échec réseau passager ne doit pas ressembler à un refus : « Réessayer » d'abord.
    if (plan.error) return <EspaceFerme message={plan.error} onRetry={plan.reload} />;
    return (
      <div className="rc-page">
        <p className="pro-sub">{t("s3.loading")}</p>
      </div>
    );
  }
  if (p.etat !== "declenche") return <PlanLeveFerme plan={p} />;
  if (plansDeLEspace(user, [p]).length === 0) return <EspaceFerme message={t("ep.introuvable")} />;

  // Ancienne adresse ou entrée simple : premier onglet, ou celui qui montre l'onglet du suivi demandé.
  if (!onglet) {
    const cible = vueDuSuivi(user, p, ongletSuivi(params.get("onglet")));
    if (!cible) return <EspaceFerme message={t("ep.introuvable")} />;
    return <Navigate to={cheminEspace(p.id, cible.onglet, cible.vue ?? vueParDefaut(user, p, cible.onglet))} replace />;
  }
  if (!estOngletEspace(onglet) || !ongletsEspace(user, p).includes(onglet)) return <Navigate to={cheminEspace(p.id)} replace />;
  const vues = vuesEspace(user, p, onglet);
  const vueChoisie = vues.find((v) => v === vue);
  if (!vueChoisie) {
    const defaut = vueParDefaut(user, p, onglet);
    return defaut ? <Navigate to={cheminEspace(p.id, onglet, defaut)} replace /> : <Navigate to={cheminEspace(p.id)} replace />;
  }

  return (
    <div className="rc-page ep-page">
      <TeteDuPlan plan={p} user={user} />
      {plan.error && <p className="pro-banner tone-danger is-compact">{plan.error}</p>}
      {mode !== "autorite" && <EvacuationsAAccuser plan={p} />}
      {/* Mesures du relèvement du module (PCF et PCO) ; la vue des comptes rendus du PCF et la conduite du plan (PCF ou
          PCO représentant de l'autorité) les montrent déjà. */}
      {mode !== "autorite" && p.phase === "rehabilitation" && user.module_numero !== null && vueChoisie !== "conduite"
        && !(vueChoisie === "comptes-rendus" && user.role_code === "directeur_module") && (
        <SuiviReleveMesures planId={p.id} module={user.module_numero} enHaut />
      )}
      {vues.length > 1 && (
        <nav className="rc-tabs ep-vues" aria-label={t("ep.vues.aria", { onglet: t(`ep.onglet.${onglet}`) })}>
          {vues.map((v) => (
            <NavLink key={v} to={cheminEspace(p.id, onglet, v)} className={({ isActive }) => `rc-tab${isActive ? " is-active" : ""}`}>
              {libelleVue(t, v)}
              {/* Suite 11, tâche 88 : chiffre de ce qui attend dans la vue (texte lu par les lecteurs d'écran). */}
              <ChiffreVue vue={v} plan={p} user={user} />
            </NavLink>
          ))}
        </nav>
      )}
      <div className="ep-vue">
        <VueDuPlan key={`${p.id}-${onglet}-${vueChoisie}`} plan={p} vue={vueChoisie} user={user} />
      </div>
    </div>
  );
}

/** En-tête de l'espace : plan, territoire, type, phase, marque EXERCICE ; décisions de l'autorité (ou de son
 *  représentant) ; sortie. */
function TeteDuPlan({ plan: p, user }: { plan: Plan; user: User }) {
  const { t, tc, lang } = useI18n();
  const decide = decideCommeAutorite(user);
  // Demande du plan du niveau supérieur (président de l'APC, wali, ou leur représentant), sur un plan réel de son
  // territoire : dans l'en-tête, pour qu'une notification d'escalade (PROPOSITION_ESCALADE) y mène directement.
  const niveauSuperieur =
    decide && !p.exercice && p.peut_gerer && p.territoire.id === user.territoire_id && ["president_apc", "wali"].includes(roleDeCrise(user));
  return (
    <section className={`rc-hero rc-hero--compact ep-tete${p.exercice ? " is-exercice" : ""}`}>
      <div className="rc-hero__text">
        <p className="rc-eyebrow">{tc(p.territoire.nom)}</p>
        {/* Nom du territoire traduit comme dans le bandeau (« القصر »). */}
        <h1>{libellePlan(t, lang, { ...p, territoire: { ...p.territoire, nom: tc(p.territoire.nom) } })}</h1>
        <p className="ep-tete__meta">
          <span>{nomType(t, lang, p.type.code, p.type.libelle)}</span>
          <span>{t("ep.phase", { phase: t(`dom.phase.${p.phase}`) })}</span>
          {p.exercice && <Badge tone="neutral">{t("ep.bandeau.exercice")}</Badge>}
          {p.gravite === "critique" && <Badge tone="danger">{t("grav.critique")}</Badge>}
        </p>
      </div>
      <div className="rc-hero__aside ep-tete__actions">
        {decide && <BoutonsDecision plan={p} />}
        {decide && <BoutonEvacuer plan={p} />}
        {niveauSuperieur && <RequestUpper user={user} plans={[p]} compact />}
        <Link className="rc-btn rc-btn--soft" to="/pro">
          {t("ep.sortir")}
        </Link>
      </div>
    </section>
  );
}

/** « Évacuer » : l'autorité du plan décide seule (L3 ; décision de l'utilisateur du 16/12). Le formulaire n'est montré
 *  que si le serveur l'ouvre à ce compte (options chargées sans refus). */
function BoutonEvacuer({ plan }: { plan: Plan }) {
  const { t } = useI18n();
  const { user } = useAuth();
  const saisie = peutSaisir(user, plan);
  const options = useOptionsEvacuation(plan.id, saisie);
  const [ouvert, setOuvert] = useState(false);
  if (!saisie || !options.data) return null;
  return (
    <>
      <button type="button" className="rc-btn rc-btn--danger" title={t("ep.evacuer.aide")} onClick={() => setOuvert(true)}>
        {t("ep.evacuer")}
      </button>
      {ouvert && (
        // Suite 11, tâche 84 : fenêtre en étapes (② Zone, ③ Prévenus), un seul bouton à la fin.
        <EvacuationForm
          planId={plan.id}
          options={options.data}
          onDone={() => setOuvert(false)}
          avant={
            <>
              <p className="pro-sub">{t("ep.evacuer.aide")}</p>
              {/* Suite 6 : conseils de l'IA sur l'évacuation (aide à la décision, l'autorité décide). */}
              <ConseilsIA planId={plan.id} exercice={plan.exercice} cas={["evacuation"]} />
            </>
          }
        />
      )}
    </>
  );
}

/** PCF et PCO : évacuations décidées dont leur module doit accuser réception, en bandeau. */
function EvacuationsAAccuser({ plan }: { plan: Plan }) {
  const { t } = useI18n();
  const liste = useEvacuationsDuPlan(plan.id);
  const [ouverte, setOuverte] = useState<number | null>(null);
  const { notify, fail } = useToast();
  const [envoi, setEnvoi] = useState<number | null>(null);
  const aAccuser = (liste.data ?? []).filter((e) => e.etat === "decidee" && e.peut_accuser && !e.accuse);
  // Suite 10 (lot B, P1) : « Accuser réception » directement dans le bandeau ; le détail reste à un appui.
  async function accuser(id: number) {
    setEnvoi(id);
    try {
      await evacuationActions.accuser(id);
      notify(t("ev.ack.ok"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setEnvoi(null);
    }
  }
  return (
    <>
      {aAccuser.map((e) => (
        <p key={e.id} className="pro-banner tone-danger ep-evac" role="alert">
          <strong>{t("ep.evac.bandeau", { zone: zoneTexte(t, e) })}</strong>{" "}
          <button type="button" className="rc-btn rc-btn--primary rc-btn--small" disabled={envoi === e.id} onClick={() => void accuser(e.id)}>
            {t("s10p.accuser")}
          </button>{" "}
          <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => setOuverte(e.id)}>
            {t("ep.evac.voir")}
          </button>
        </p>
      ))}
      {ouverte && <EvacuationDrawer key={ouverte} id={ouverte} onClose={() => setOuverte(null)} />}
    </>
  );
}

/** Contenu d'une vue : un écran existant, limité au plan ; ses liens restent dans l'espace. */
function VueDuPlan({ plan: p, vue, user }: { plan: Plan; vue: VueEspace; user: User }) {
  const lien = useCallback<LienPro>(
    (page, recherche = "") => {
      const cible = VUE_DE_LA_PAGE[page];
      const chemin = cible ? cheminVueEspace(user, p, cible) : null;
      return chemin ? `${chemin}${recherche}` : null;
    },
    [user, p],
  );
  return (
    <LienProContexte.Provider value={lien}>
      <ContenuVue plan={p} vue={vue} user={user} />
    </LienProContexte.Provider>
  );
}

function ContenuVue({ plan: p, vue, user }: { plan: Plan; vue: VueEspace; user: User }) {
  const suivi = VUES_DU_SUIVI[vue];
  const duPlan = (s: SignalementDuPlan) => relevDuPlan(p, s);
  if (suivi) return <SuiviPlan plan={p} seulement={[suivi]} />;
  switch (vue) {
    case "carte":
      return <SituationPage plan={p} />;
    case "tableau":
      return <TableauSituationPage planId={p.id} />;
    // La demande du plan du niveau supérieur est dans l'en-tête de l'espace.
    case "conduite":
      return <PlanConsole plan={p} dansLEspace />;
    case "modules":
      return <LecturePlan plan={p} avecSuivi={false} avecCarte={false} />;
    case "interventions":
      return <InterventionsPage duPlan={duPlan} />;
    case "coordination":
      return <CoordinationSecuritePage duPlan={duPlan} />;
    case "communication":
    case "consignes":
      return <EchangesInformationPage />;
    case "alertes":
      return <AlertesModulePage duPlan={duPlan} />;
    case "comptes-rendus":
      return <ComptesRendusPage planId={p.id} />;
    case "zones-surveillees":
      return <ZonesSurveilleesPage />;
    case "zones-interdites":
      return <ZonesInterditesPage />;
    case "bilan-feux":
      return <BilanFeux ouvert />;
    case "agents":
      return <AgentsModulePage />;
    case "suppleants":
      return <MonEquipePage />;
    case "moyens":
      return <MoyensPage />;
    case "hebergement":
      return <HebergementPage />;
    case "inondation":
      return <InondationPage planId={p.id} />;
    case "envoyer":
      return <EnvoyerAgents duPlan={duPlan} />;
    case "demander":
      return <DemanderAgents user={user} duPlan={duPlan} />;
    default:
      return null;
  }
}

/** PCF : renforts demandés à son module et demandes d'agents de ses PCO ; il choisit les agents et les envoie (L4). */
function EnvoyerAgents({ duPlan }: { duPlan: (s: SignalementDuPlan) => boolean }) {
  const { t } = useI18n();
  return (
    <section className="op-section">
      <p className="pro-sub">{t("ep.envoyer.lead")}</p>
      <DemandesATraiterPcf duPlan={duPlan} />
    </section>
  );
}

/** PCO : ses interventions en cours ; pour chacune, demander à son PCF des agents (un nombre) et des moyens (L4). */
function DemanderAgents({ user, duPlan }: { user: User; duPlan: (s: SignalementDuPlan) => boolean }) {
  const { t, tc } = useI18n();
  const interventions = useInterventions(true);
  const [choisie, setChoisie] = useState<Intervention | null>(null);
  const miennes = (interventions.data ?? []).filter(
    (i) =>
      duPlan(i.signalement) &&
      (i.etat === "en_cours" || i.etat === "hors_controle") &&
      (i.responsable.id === user.id || (user.module_id === i.module.id && user.territoire_id === i.signalement.commune_id)),
  );
  return (
    <section className="op-section">
      <p className="pro-sub">{t("ep.demander.lead")}</p>
      {interventions.error && <p className="pro-banner tone-danger is-compact">{interventions.error}</p>}
      {interventions.data && miennes.length === 0 && <Empty>{t("ep.demander.aucune")}</Empty>}
      <ul className="op-list">
        {miennes.map((i) => (
          <li key={i.id}>
            <button type="button" className="op-row grav-3" onClick={() => setChoisie(i)}>
              <span className="op-row__main">
                <span className="op-row__ref">{i.reference}</span>
                <strong>{tc(i.signalement.categorie_libelle)}</strong>
                <span className="op-row__desc">{i.signalement.commune}</span>
              </span>
              <span className="op-row__side">
                <span className="rc-btn rc-btn--soft rc-btn--small">{t("dp.demander")}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {choisie && <DemandeInterneDialog intervention={choisie} onClose={() => setChoisie(null)} />}
    </section>
  );
}

/** Espace fermé : rôle sans espace, plan inconnu ou refusé par le serveur. */
function EspaceFerme({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useI18n();
  return (
    <div className="rc-page ep-page">
      <section className="op-section ep-ferme">
        <p className="pro-banner tone-warning">{message}</p>
        <div className="rc-actions">
          {onRetry && (
            <button type="button" className="rc-btn rc-btn--primary" onClick={onRetry}>
              {t("s10p.reessayer")}
            </button>
          )}
          <Link className={`rc-btn ${onRetry ? "rc-btn--soft" : "rc-btn--primary"}`} to="/pro">
            {t("ep.sortir")}
          </Link>
        </div>
      </section>
    </div>
  );
}

/** Plan levé pendant qu'on était dedans (ou ancien lien) : message clair, rapports et sortie. */
function PlanLeveFerme({ plan: p }: { plan: Plan }) {
  const { t, tc, lang } = useI18n();
  const { user } = useAuth();
  const litRapports = !!user && menuFor(user).some((i) => i.path === "rapports");
  return (
    <div className="rc-page ep-page">
      <section className="op-section ep-ferme" role="status">
        <h1 className="op-h2">{t("ep.leve.titre")}</h1>
        <p>
          <strong>{libellePlan(t, lang, { ...p, territoire: { ...p.territoire, nom: tc(p.territoire.nom) } })}</strong> —{" "}
          {nomType(t, lang, p.type.code, p.type.libelle)}
          {p.exercice && <> <Badge tone="neutral">{t("ep.bandeau.exercice")}</Badge></>}
        </p>
        <p className="pro-sub">{t("ep.leve.texte")}</p>
        <div className="rc-actions">
          {litRapports && (
            <Link className="rc-btn rc-btn--soft" to="/pro/rapports">
              {t("ep.leve.rapports")}
            </Link>
          )}
          <Link className="rc-btn rc-btn--primary" to="/pro">
            {t("ep.sortir")}
          </Link>
        </div>
      </section>
    </div>
  );
}
