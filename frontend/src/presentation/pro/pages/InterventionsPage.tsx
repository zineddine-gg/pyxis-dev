// Interventions : le PCO (responsable) affecte des agents, voit les alertes du terrain, clôture ; celui de la
// Protection civile demande des renforts avec leurs missions et les suit (OC-11). Un PCO clôture ou déclare « hors de contrôle », ce qui prévient le PCF ; le PCF (directeur) demande
// alors au président de l'APC de déclencher le plan ORSEC ; les autorités consultent en lecture.

import { useState } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { interventionActions, useAgentsModule, useIntervention, useInterventions } from "../../../application/orsec";
import { libellePlan } from "../../../application/libelles";
import { errorMessage } from "../../../application/useAsync";
import { delegationEnCours, isAutorite, ROLES_MODULE, type User } from "../../../domain/auth";
import { type Intervention } from "../../../domain/orsec";
import type { SignalementDuPlan } from "../espacePlanEtat";
import { useNomModule } from "../../../application/nomModule";
import { suggestionsHorsControle } from "../../../domain/recommandations";
import { MiniMap } from "../../components/SignalementBits";
import TexteTraduisible from "../../components/TexteTraduisible";
import { formatDateTime } from "../../format";
import { AgentPicker, DemanderEscaladeButton, DemanderPlanButton, EtatInterventionBadge, HorsControleButton } from "../orsecBits";
import { CloturerAvecAvis, DemanderRenforts, RenfortCard, RenfortDemande, RenfortsAValider } from "../renforts";
import { useSuiviEnDirect } from "../suiviEnDirect";
import { DemandeInterneDialog, DemandesATraiterPcf, DemandesInternesListe } from "../demandesPcf";
import { useToast } from "../useToast";
import { avecErreurPied } from "../piedErreur";
import { BadgeExercice, BandeauExercice } from "../marqueExercice";
import { Badge, Chips, Dl, Drawer, Empty, GraviteBadge, PageHead } from "../ui";
import { useConfirmer } from "../useConfirmer";

type Filtre = "actives" | "toutes";

/** Hors de contrôle sans demande de déclenchement en cours ni acceptée : le PCF doit saisir le président de l'APC. */
const aTraiterPourPcf = (i: Intervention) =>
  i.etat === "hors_controle" && i.demande?.etat !== "en_attente" && i.demande?.etat !== "acceptee" && !i.escalade_le;

/** Rang d'urgence : plus petit = plus haut dans la liste. Les interventions closes passent en dernier. */
function urgence(i: Intervention): number {
  if (["maitrisee", "terminee"].includes(i.etat)) return 100;
  if (i.etat === "hors_controle") return 0;
  if (i.affectations.some((a) => a.alerte)) return 1;
  return 10 - (i.signalement.gravite ?? 0);
}

/** `duPlan` (espace du plan, 17/12) : seulement les interventions qui relèvent du plan. */
export default function InterventionsPage({ duPlan }: { duPlan?: (s: SignalementDuPlan) => boolean } = {}) {
  const { t, tc } = useI18n();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [filtre, setFiltre] = useState<Filtre>("actives");
  const toutes = useInterventions(filtre === "actives");
  const list = duPlan ? { ...toutes, data: toutes.data?.filter((i) => duPlan(i.signalement)) } : toutes;
  const selectedId = Number(params.get("id")) || null;
  if (!user) return null;

  const pcf = user.role_code === "directeur_module";
  // L2 : le représentant en cours de l'autorité lit comme elle (un PCO ou un PCF garde la vue de son module).
  const autorite = isAutorite(user) || (delegationEnCours(user) && !ROLES_MODULE.includes(user.role_code));
  // Le PCF voit d'abord ce qu'il doit traiter : les hors de contrôle sans demande au président de l'APC.
  const aTraiter = pcf ? (list.data ?? []).filter(aTraiterPourPcf) : [];
  // Suite 10 (lot B, P1) : pour tous, l'urgent d'abord (hors de contrôle, alerte terrain, puis gravité).
  const autres = (list.data ?? []).filter((i) => !aTraiter.includes(i)).sort((a, b) => urgence(a) - urgence(b));

  const ligne = (i: Intervention) => (
    <li key={i.id}>
      <button
        type="button"
        className={`op-row grav-${i.signalement.gravite ?? 1}${["maitrisee", "terminee"].includes(i.etat) ? " is-closed" : ""}`}
        onClick={() => setParams({ id: String(i.id) })}
      >
        <span className="op-row__main">
          <span className="op-row__ref">
            {i.reference} · {t("ag.moduleN", { n: i.module.numero })}
            {/* La gravité aussi en texte, pas seulement par la couleur de la bordure. */}
            {i.signalement.gravite ? ` · ${t(`dom.gravite.${i.signalement.gravite}`)}` : ""} <BadgeExercice actif={i.signalement.exercice} />
          </span>
          <strong>
            {tc(i.signalement.categorie_libelle)} — {i.signalement.commune}
          </strong>
          {/* Le responsable et le détail des appuis sont dans le tiroir ; l'autorité n'a besoin que du titre. */}
          {!autorite && (
            <span className="op-row__desc">
              {t("itv.agents", { n: i.affectations.length })}
              {i.appuis.length > 0 && t("itv.renfortsDemandes", { n: i.appuis.length })}
              {i.renforts_recus.length > 0 && t("itv.enRenfort")}
            </span>
          )}
        </span>
        {/* Un seul badge : la gravité est donnée par la couleur de la bordure (et reste dans le tiroir). */}
        <span className="op-row__side">
          {i.etat === "en_cours" && i.affectations.some((a) => a.alerte) ? (
            <Badge tone="danger">{t("itv.alerteTerrain")}</Badge>
          ) : (
            <EtatInterventionBadge etat={i.etat} />
          )}
        </span>
      </button>
    </li>
  );

  return (
    <div className="rc-page">
      <PageHead
        title={t(pcf ? "itv.situationsRemontees" : "itv.interventions")}
        lead={t(autorite ? "itv.leadAutorite" : pcf ? "itv.leadPcf" : "itv.leadPco")}
      />
      <div className="rc-toolbar">
        <Chips<Filtre>
          label={t("itv.filtrer")}
          value={filtre}
          onChange={setFiltre}
          options={[
            { value: "actives", label: t("itv.enCours") },
            { value: "toutes", label: t("itv.toutes") },
          ]}
        />
      </div>

      {/* L1 : le PCF du module qui demande valide ou refuse les renforts de son PCO (rien si aucune demande). */}
      {pcf && <RenfortsAValider />}
      {/* L4 : renforts demandés à son module (il envoie ses agents) et demandes d'agents et de moyens de ses PCO. */}
      {pcf && <DemandesATraiterPcf duPlan={duPlan} />}

      {list.error && <p className="pro-banner tone-danger is-compact">{list.error}</p>}
      {list.data?.length === 0 && <Empty>{t("itv.aucune")}</Empty>}

      {aTraiter.length > 0 && (
        <section>
          <h2 className="op-h3">{t("itv.aTraiter", { n: aTraiter.length })}</h2>
          <ul className="op-list">{aTraiter.map(ligne)}</ul>
          {autres.length > 0 && <h2 className="op-h3">{t("itv.autres")}</h2>}
        </section>
      )}
      <ul className="op-list">{autres.map(ligne)}</ul>

      {selectedId && <InterventionDrawer id={selectedId} user={user} onClose={() => setParams({})} />}
    </div>
  );
}

function InterventionDrawer({ id, user, onClose }: { id: number; user: User; onClose: () => void }) {
  const confirmer = useConfirmer();
  const { lang, t } = useI18n();
  const { notify } = useToast();
  const nomModule = useNomModule();
  const { data: i, error, reload } = useIntervention(id);
  const agents = useAgentsModule();
  const [mode, setMode] = useState<"agents" | null>(null);
  const [fenetre, setFenetre] = useState<"renforts" | "cloture" | "interne" | null>(null);
  const [choisis, setChoisis] = useState<number[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  // La mini-carte n'est dessinée qu'à l'ouverture de « Voir sur la carte » (une carte cachée s'affiche mal).
  const [carte, setCarte] = useState(false);
  const enCours = i?.etat === "en_cours" || i?.etat === "hors_controle";
  useSuiviEnDirect(enCours && !!i?.appuis.some((r) => ["a_valider", "envoyee", "acceptee"].includes(r.etat)), reload);

  if (error) return <Drawer title={t("itv.intervention")} onClose={onClose}><p className="pro-banner tone-danger is-compact">{error}</p></Drawer>;
  if (!i) return <Drawer title={t("itv.intervention")} onClose={onClose}><p className="pro-sub">{t("itv.chargement")}</p></Drawer>;

  const active = enCours;
  const suggestions = suggestionsHorsControle(i, t);
  // Le PCO qui dirige l'intervention, ou celui du module dans la commune de l'incident.
  const responsable =
    i.responsable.id === user.id ||
    (user.role_code === "responsable_module" && user.module_id === i.module.id && user.territoire_id === i.signalement.commune_id);
  const peutHorsControle = i.etat === "en_cours" && responsable;
  // Seule la Protection civile demande des renforts (RG-O06, OC-11). L1 : son PCO les demande (son PCF valide) ; son
  // PCF peut aussi les demander lui-même, sans validation (le serveur vérifie qu'il est le PCF du territoire).
  const pcfPc = user.role_code === "directeur_module" && user.module_numero === 1;
  const peutRenforts = active && (responsable || pcfPc) && user.module_numero === 1 && i.module.numero === 1;
  const aNoter = peutRenforts && i.appuis.some((r) => r.etat === "acceptee" && r.missions.length > 0);
  // Un plan ORSEC de ce type déjà déclenché ne se redemande pas : le PCF peut seulement demander l'escalade du plan
  // communal au plan de wilaya (au président de l'APC, qui saisit le wali).
  const plan = i.plan_couvrant ?? null;
  const pcfActif = active && user.role_code === "directeur_module";
  const peutDemanderPlan = pcfActif && !plan && i.demande?.etat !== "en_attente" && i.demande?.etat !== "acceptee";
  const peutEscalader = pcfActif && plan?.niveau === "commune";
  const alertes = i.affectations.filter((a) => a.alerte);
  // Le PCO suit ses agents de près ; le PCF et les autorités décident sur le motif et la description : pour eux,
  // la liste des agents et des appuis est repliée.
  const suitLesAgents = user.role_code === "responsable_module";

  async function run(action: () => Promise<unknown>, message: string) {
    setErr(null);
    setPending(true);
    try {
      await action();
      notify(message);
      setMode(null);
      setChoisis([]);
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("itv.titreDrawer", { ref: i.reference, n: i.module.numero })}
      onClose={onClose}
      footer={avecErreurPied(
        err,
        active && (responsable || peutDemanderPlan || peutEscalader || peutRenforts) ? (
          <div className="rc-actions">
            {responsable && mode === "agents" && (
              <button type="button" className="rc-btn rc-btn--primary" disabled={pending || !choisis.length}
                onClick={() => void run(() => interventionActions.affecter(i.id, choisis), t("itv.affectes", { n: choisis.length }))}>
                {t("itv.affecter", { n: choisis.length })}
              </button>
            )}
            {/* En un clic : demander des renforts, affecter des agents et « hors de contrôle ». La clôture est rangée dessous. */}
            {peutRenforts && !mode && (
              <button type="button" className="rc-btn rc-btn--primary" onClick={() => setFenetre("renforts")}>{t("itv.demanderRenforts")}</button>
            )}
            {responsable && !mode && (
              <button type="button" className="rc-btn rc-btn--soft" onClick={() => setMode("agents")}>{t("itv.affecterAgents")}</button>
            )}
            {/* L4 : le PCO demande à son PCF des agents (un nombre) et des moyens en plus ; le PCF les choisit. */}
            {responsable && user.role_code === "responsable_module" && !mode && (
              <button type="button" className="rc-btn rc-btn--soft" onClick={() => setFenetre("interne")}>{t("dp.demander")}</button>
            )}
            {peutHorsControle && !mode && <HorsControleButton intervention={i} />}
            {peutDemanderPlan && <DemanderPlanButton intervention={i} />}
            {peutEscalader && <DemanderEscaladeButton intervention={i} />}
            {responsable && !mode && (
              <details className="pro-plus pro-plus--actions">
                <summary>{t("itv.plusActions")}</summary>
                <button type="button" className="rc-btn rc-btn--soft" disabled={pending}
                  onClick={async () => {
                    if (aNoter) {
                      setFenetre("cloture");
                    } else if (await confirmer(t("itv.confirmerCloture"))) {
                      void run(() => interventionActions.cloturer(i.id), t("itv.cloturee", { ref: i.reference }));
                    }
                  }}>
                  {t("itv.cloturer")}
                </button>
              </details>
            )}
          </div>
        ) : undefined,
      )}
    >
      <div className="op-drawer">
        <div className="op-drawer__badges">
          <EtatInterventionBadge etat={i.etat} />
          {i.signalement.gravite && <GraviteBadge g={i.signalement.gravite} />}
          <BadgeExercice actif={i.signalement.exercice} />
        </div>
        <BandeauExercice actif={i.signalement.exercice} />
        {plan && (
          <p className="pro-banner tone-info is-compact">
            {t("esc.planActif", { plan: libellePlan(t, lang, plan) })}
            {i.escalade_le && ` ${t("esc.demandeeLe", { date: formatDateTime(i.escalade_le, lang) })}`}
          </p>
        )}
        {alertes.map((a) => (
          <p key={a.id} className="pro-banner tone-danger is-compact">
            <strong>
              {t("itv.alerteTerrainDe", { nom: a.agent.nom_complet, niveau: t(`dom.niveauAlerte.${a.alerte!.niveau}`) })}
            </strong>{" "}
            « {a.alerte!.message} » · {formatDateTime(a.alerte!.le, lang)}
          </p>
        ))}
        {i.etat === "hors_controle" && (
          <p className="pro-banner tone-danger is-compact">
            <strong>{t("itv.horsControle")}</strong> {i.motif_hors_controle}
            <br />
            {i.demande
              ? t("itv.demandeEtat", { ref: i.demande.reference, territoire: i.demande.territoire, etat: t(`dom.etatDemande.${i.demande.etat}`) })
              : i.pcf_saisi_le
                ? t("itv.pcfPrevenuLe", { date: formatDateTime(i.pcf_saisi_le, lang) })
                : t("itv.aucuneDemande")}
          </p>
        )}
        {suggestions.length > 0 && (
          <section className="pro-callout tone-warning" aria-label={t("itv.suggestions")}>
            <strong>{t("itv.aSuivre")}</strong>
            <ul>{suggestions.map((suggestion) => <li key={suggestion}>{suggestion}</li>)}</ul>
          </section>
        )}
        {i.renforts_recus.map((r) => (
          <RenfortDemande key={r.id} renfort={r} signalement={i.signalement} />
        ))}
        <TexteTraduisible className="op-drawer__desc" texte={i.signalement.description} />
        <Dl
          items={[
            [t("itv.lieu"), [i.signalement.adresse, i.signalement.commune].filter(Boolean).join(", ")],
            [t("itv.debut"), formatDateTime(i.debut, lang)],
          ]}
        />
        <details className="pro-plus">
          <summary>{t("itv.plusDetails")}</summary>
          <Dl
            items={[
              [t("itv.signalement"), `${i.signalement.reference} · ${i.signalement.categorie_libelle}`],
              [t("itv.module"), `${i.module.numero}. ${nomModule(i.module.numero, i.module.nom)}`],
              [t("itv.responsable"), i.responsable.nom_complet],
              ...(i.fin ? ([[t("itv.fin"), formatDateTime(i.fin, lang)]] as [string, string][]) : []),
            ]}
          />
        </details>
        {i.signalement.latitude !== null && i.signalement.longitude !== null && (
          <details className="pro-plus" onToggle={(e) => setCarte(e.currentTarget.open)}>
            <summary>{t("itv.voirCarte")}</summary>
            {carte && <MiniMap lat={i.signalement.latitude} lng={i.signalement.longitude} height={170} />}
          </details>
        )}

        {suitLesAgents ? (
          <section>
            <h3 className="op-h3">{t("itv.agentsAffectes")}</h3>
            <AgentsAffectes intervention={i} />
          </section>
        ) : (
          <details className="pro-plus">
            <summary>{t("itv.agentsAffectesN", { n: i.affectations.length })}</summary>
            <AgentsAffectes intervention={i} />
          </details>
        )}

        {i.appuis.length > 0 &&
          (suitLesAgents ? (
            <section>
              <h3 className="op-h3">{t("itv.renfortsDemandesTitre")}</h3>
              <RenfortsDemandes intervention={i} />
            </section>
          ) : (
            <details className="pro-plus">
              <summary>{t("itv.renfortsDemandesN", { n: i.appuis.length })}</summary>
              <RenfortsDemandes intervention={i} />
            </details>
          ))}

        {(i.demandes_internes?.length ?? 0) > 0 && <DemandesInternesListe
            demandes={i.demandes_internes ?? []}
            lecteur={user.role_code === "responsable_module" ? "pco" : user.role_code === "directeur_module" ? "pcf" : "autre"}
          />}

        {mode === "agents" && (
          <section>
            <h3 className="op-h3">{t("itv.agentsDispo")}</h3>
            <AgentPicker agents={agents.data ?? []} selected={choisis} onChange={setChoisis} exclude={i.affectations.map((a) => a.agent.id)} exercice={!!i.signalement.exercice} />
          </section>
        )}
        {i.retour_commentaire && (
          <section>
            <h3 className="op-h3">{t("itv.retex")}</h3>
            <TexteTraduisible className="pro-sub" texte={i.retour_commentaire} />
          </section>
        )}
      </div>
      {fenetre === "renforts" && <DemanderRenforts intervention={i} onClose={() => setFenetre(null)} />}
      {fenetre === "cloture" && <CloturerAvecAvis intervention={i} onClose={() => setFenetre(null)} />}
      {fenetre === "interne" && <DemandeInterneDialog intervention={i} onClose={() => setFenetre(null)} />}
    </Drawer>
  );
}

function AgentsAffectes({ intervention: i }: { intervention: Intervention }) {
  const { t, lang } = useI18n();
  if (i.affectations.length === 0) return <p className="pro-sub">{t("itv.aucunAffecte")}</p>;
  return (
    <ul className="pro-list">
      {i.affectations.map((a) => (
        <li key={a.id}>
          <span className="op-inline">
            <strong>{a.agent.nom_complet}</strong>
            <Badge tone={a.etat === "termine" ? "success" : "info"}>{t(`dom.etatAffectation.${a.etat}`)}</Badge>
            {/* Heure réelle de l'action, même faite hors ligne et envoyée plus tard (BF22). */}
            {a.etat_le && <span className="pro-sub">{t("itv.depuis", { date: formatDateTime(a.etat_le, lang) })}</span>}
          </span>
          {/* Le compte rendu s'ouvre au clic : la liste des agents reste courte. */}
          {a.compte_rendu && (
            <details className="pro-plus">
              <summary>{t("itv.compteRendu")}</summary>
              <TexteTraduisible className="pro-sub" texte={a.compte_rendu} />
            </details>
          )}
        </li>
      ))}
    </ul>
  );
}

function RenfortsDemandes({ intervention: i }: { intervention: Intervention }) {
  return (
    <>
      {[...i.appuis].reverse().map((r) => (
        <RenfortCard key={r.id} renfort={r} />
      ))}
    </>
  );
}
