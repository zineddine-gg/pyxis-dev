// Interventions : le PCO (responsable) affecte des agents, voit les alertes du terrain, clôture ; celui de la
// Protection civile demande des renforts avec leurs missions et les suit (OC-11). Un PCO clôture ou déclare « hors de contrôle », ce qui prévient le PCF ; le PCF (directeur) demande
// alors au président de l'APC de déclencher le plan ORSEC ; les autorités consultent en lecture.

import { useState } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { interventionActions, useAgentsModule, useIntervention, useInterventions } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import { delegationEnCours, isAutorite, ROLES_MODULE, type User } from "../../../domain/auth";
import { ETATS_AFFECTATION, ETATS_DEMANDE, NIVEAUX_ALERTE, type Intervention } from "../../../domain/orsec";
import { suggestionsHorsControle } from "../../../domain/recommandations";
import { MiniMap } from "../../components/SignalementBits";
import TexteTraduisible from "../../components/TexteTraduisible";
import { formatDateTime } from "../../format";
import { AgentPicker, DemanderPlanButton, EtatInterventionBadge, HorsControleButton } from "../orsecBits";
import { CloturerAvecAvis, DemanderRenforts, RenfortCard, RenfortDemande, RenfortsAValider } from "../renforts";
import { useSuiviEnDirect } from "../suiviEnDirect";
import { DemandeInterneDialog, DemandesATraiterPcf, DemandesInternesListe } from "../demandesPcf";
import { useToast } from "../useToast";
import { Badge, Chips, Dl, Drawer, Empty, GraviteBadge, PageHead } from "../ui";

type Filtre = "actives" | "toutes";

/** Hors de contrôle sans demande de déclenchement en cours ni acceptée : le PCF doit saisir le président de l'APC. */
const aTraiterPourPcf = (i: Intervention) =>
  i.etat === "hors_controle" && i.demande?.etat !== "en_attente" && i.demande?.etat !== "acceptee";

export default function InterventionsPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [filtre, setFiltre] = useState<Filtre>("actives");
  const list = useInterventions(filtre === "actives");
  const selectedId = Number(params.get("id")) || null;
  if (!user) return null;

  const pcf = user.role_code === "directeur_module";
  // L2 : le représentant en cours de l'autorité lit comme elle (un PCO ou un PCF garde la vue de son module).
  const autorite = isAutorite(user) || (delegationEnCours(user) && !ROLES_MODULE.includes(user.role_code));
  // Le PCF voit d'abord ce qu'il doit traiter : les hors de contrôle sans demande au président de l'APC.
  const aTraiter = pcf ? (list.data ?? []).filter(aTraiterPourPcf) : [];
  const autres = (list.data ?? []).filter((i) => !aTraiter.includes(i));

  const ligne = (i: Intervention) => (
    <li key={i.id}>
      <button
        type="button"
        className={`op-row grav-${i.signalement.gravite ?? 1}${["maitrisee", "terminee"].includes(i.etat) ? " is-closed" : ""}`}
        onClick={() => setParams({ id: String(i.id) })}
      >
        <span className="op-row__main">
          <span className="op-row__ref">
            {i.reference} · module {i.module.numero}
          </span>
          <strong>
            {i.signalement.categorie_libelle} — {i.signalement.commune}
          </strong>
          {/* Le responsable et le détail des appuis sont dans le tiroir ; l'autorité n'a besoin que du titre. */}
          {!autorite && (
            <span className="op-row__desc">
              {i.affectations.length} agent(s)
              {i.appuis.length > 0 && ` · ${i.appuis.length} renfort(s) demandé(s)`}
              {i.renforts_recus.length > 0 && " · en renfort"}
            </span>
          )}
        </span>
        {/* Un seul badge : la gravité est donnée par la couleur de la bordure (et reste dans le tiroir). */}
        <span className="op-row__side">
          {i.etat === "en_cours" && i.affectations.some((a) => a.alerte) ? (
            <Badge tone="danger">Alerte du terrain</Badge>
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
        title={pcf ? "Situations remontées" : "Interventions"}
        lead={
          autorite
            ? "En lecture. Le PCF vous saisit s'il faut déclencher le plan."
            : pcf
              ? "Hors de contrôle déclarés par les PCO : demandez le plan au président de l'APC."
              : "Envoyez vos agents. Si la situation vous échappe : « Hors de contrôle »."
        }
      />
      <div className="rc-toolbar">
        <Chips<Filtre>
          label="Filtrer"
          value={filtre}
          onChange={setFiltre}
          options={[
            { value: "actives", label: "En cours" },
            { value: "toutes", label: "Toutes" },
          ]}
        />
      </div>

      {/* L1 : le PCF du module qui demande valide ou refuse les renforts de son PCO (rien si aucune demande). */}
      {pcf && <RenfortsAValider />}
      {/* L4 : renforts demandés à son module (il envoie ses agents) et demandes d'agents et de moyens de ses PCO. */}
      {pcf && <DemandesATraiterPcf />}

      {list.error && <p className="pro-banner tone-danger is-compact">{list.error}</p>}
      {list.data?.length === 0 && <Empty>Aucune intervention pour ce filtre.</Empty>}

      {aTraiter.length > 0 && (
        <section>
          <h2 className="op-h3">À traiter ({aTraiter.length})</h2>
          <ul className="op-list">{aTraiter.map(ligne)}</ul>
          {autres.length > 0 && <h2 className="op-h3">Autres situations</h2>}
        </section>
      )}
      <ul className="op-list">{autres.map(ligne)}</ul>

      {selectedId && <InterventionDrawer id={selectedId} user={user} onClose={() => setParams({})} />}
    </div>
  );
}

function InterventionDrawer({ id, user, onClose }: { id: number; user: User; onClose: () => void }) {
  const { lang, t } = useI18n();
  const { notify } = useToast();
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

  if (error) return <Drawer title="Intervention" onClose={onClose}><p className="pro-banner tone-danger is-compact">{error}</p></Drawer>;
  if (!i) return <Drawer title="Intervention" onClose={onClose}><p className="pro-sub">Chargement…</p></Drawer>;

  const active = enCours;
  const suggestions = suggestionsHorsControle(i);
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
  const peutDemanderPlan =
    active && user.role_code === "directeur_module" && i.demande?.etat !== "en_attente" && i.demande?.etat !== "acceptee";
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
      title={`${i.reference} — module ${i.module.numero}`}
      onClose={onClose}
      footer={
        active && (responsable || peutDemanderPlan || peutRenforts) ? (
          <div className="rc-actions">
            {responsable && mode === "agents" && (
              <button type="button" className="rc-btn rc-btn--primary" disabled={pending || !choisis.length}
                onClick={() => void run(() => interventionActions.affecter(i.id, choisis), `${choisis.length} agent(s) affecté(s)`)}>
                Affecter {choisis.length} agent(s)
              </button>
            )}
            {/* En un clic : demander des renforts, affecter des agents et « hors de contrôle ». La clôture est rangée dessous. */}
            {peutRenforts && !mode && (
              <button type="button" className="rc-btn rc-btn--primary" onClick={() => setFenetre("renforts")}>Demander des renforts</button>
            )}
            {responsable && !mode && (
              <button type="button" className="rc-btn rc-btn--soft" onClick={() => setMode("agents")}>Affecter des agents</button>
            )}
            {/* L4 : le PCO demande à son PCF des agents (un nombre) et des moyens en plus ; le PCF les choisit. */}
            {responsable && user.role_code === "responsable_module" && !mode && (
              <button type="button" className="rc-btn rc-btn--soft" onClick={() => setFenetre("interne")}>{t("dp.demander")}</button>
            )}
            {peutHorsControle && !mode && <HorsControleButton intervention={i} />}
            {peutDemanderPlan && <DemanderPlanButton intervention={i} />}
            {responsable && !mode && (
              <details className="pro-plus pro-plus--actions">
                <summary>Plus d'actions</summary>
                <button type="button" className="rc-btn rc-btn--soft" disabled={pending}
                  onClick={() => {
                    if (aNoter) {
                      setFenetre("cloture");
                    } else if (window.confirm("La situation est maîtrisée ? L'intervention sera clôturée.")) {
                      void run(() => interventionActions.cloturer(i.id), `${i.reference} clôturée`);
                    }
                  }}>
                  Clôturer (maîtrisée)
                </button>
              </details>
            )}
          </div>
        ) : undefined
      }
    >
      <div className="op-drawer">
        <div className="op-drawer__badges">
          <EtatInterventionBadge etat={i.etat} />
          {i.signalement.gravite && <GraviteBadge g={i.signalement.gravite} />}
        </div>
        {alertes.map((a) => (
          <p key={a.id} className="pro-banner tone-danger is-compact">
            <strong>
              Alerte du terrain — {a.agent.nom_complet} ({NIVEAUX_ALERTE[a.alerte!.niveau].toLowerCase()}) :
            </strong>{" "}
            « {a.alerte!.message} » · {formatDateTime(a.alerte!.le, lang)}
          </p>
        ))}
        {i.etat === "hors_controle" && (
          <p className="pro-banner tone-danger is-compact">
            <strong>Hors de contrôle :</strong> {i.motif_hors_controle}
            <br />
            {i.demande
              ? `Demande ${i.demande.reference} au président de l'APC de ${i.demande.territoire} : ${ETATS_DEMANDE[i.demande.etat].toLowerCase()}.`
              : i.pcf_saisi_le
                ? `PCF prévenu le ${formatDateTime(i.pcf_saisi_le, lang)} : il doit saisir le président de l'APC.`
                : "Aucune demande n’est enregistrée : vérifier si un plan ORSEC couvre la commune."}
          </p>
        )}
        {suggestions.length > 0 && (
          <section className="pro-callout tone-warning" aria-label="Suggestions fondées sur les règles métier">
            <strong>À suivre selon les règles métier</strong>
            <ul>{suggestions.map((suggestion) => <li key={suggestion}>{suggestion}</li>)}</ul>
          </section>
        )}
        {i.renforts_recus.map((r) => (
          <RenfortDemande key={r.id} renfort={r} signalement={i.signalement} />
        ))}
        <TexteTraduisible className="op-drawer__desc" texte={i.signalement.description} />
        <Dl
          items={[
            ["Lieu", [i.signalement.adresse, i.signalement.commune].filter(Boolean).join(", ")],
            ["Début", formatDateTime(i.debut, lang)],
          ]}
        />
        <details className="pro-plus">
          <summary>Plus de détails</summary>
          <Dl
            items={[
              ["Signalement", `${i.signalement.reference} · ${i.signalement.categorie_libelle}`],
              ["Module", `${i.module.numero}. ${i.module.nom}`],
              ["Responsable", i.responsable.nom_complet],
              ...(i.fin ? ([["Fin", formatDateTime(i.fin, lang)]] as [string, string][]) : []),
            ]}
          />
        </details>
        {i.signalement.latitude !== null && i.signalement.longitude !== null && (
          <details className="pro-plus" onToggle={(e) => setCarte(e.currentTarget.open)}>
            <summary>Voir sur la carte</summary>
            {carte && <MiniMap lat={i.signalement.latitude} lng={i.signalement.longitude} height={170} />}
          </details>
        )}

        {suitLesAgents ? (
          <section>
            <h3 className="op-h3">Agents affectés</h3>
            <AgentsAffectes intervention={i} />
          </section>
        ) : (
          <details className="pro-plus">
            <summary>Agents affectés ({i.affectations.length})</summary>
            <AgentsAffectes intervention={i} />
          </details>
        )}

        {i.appuis.length > 0 &&
          (suitLesAgents ? (
            <section>
              <h3 className="op-h3">Renforts demandés</h3>
              <RenfortsDemandes intervention={i} />
            </section>
          ) : (
            <details className="pro-plus">
              <summary>Renforts demandés ({i.appuis.length})</summary>
              <RenfortsDemandes intervention={i} />
            </details>
          ))}

        {(i.demandes_internes?.length ?? 0) > 0 && <DemandesInternesListe demandes={i.demandes_internes ?? []} />}

        {mode === "agents" && (
          <section>
            <h3 className="op-h3">Agents disponibles</h3>
            <AgentPicker agents={agents.data ?? []} selected={choisis} onChange={setChoisis} exclude={i.affectations.map((a) => a.agent.id)} />
          </section>
        )}
        {i.retour_commentaire && (
          <section>
            <h3 className="op-h3">Retour d'expérience</h3>
            <TexteTraduisible className="pro-sub" texte={i.retour_commentaire} />
          </section>
        )}
        {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      </div>
      {fenetre === "renforts" && <DemanderRenforts intervention={i} onClose={() => setFenetre(null)} />}
      {fenetre === "cloture" && <CloturerAvecAvis intervention={i} onClose={() => setFenetre(null)} />}
      {fenetre === "interne" && <DemandeInterneDialog intervention={i} onClose={() => setFenetre(null)} />}
    </Drawer>
  );
}

function AgentsAffectes({ intervention: i }: { intervention: Intervention }) {
  const { lang } = useI18n();
  if (i.affectations.length === 0) return <p className="pro-sub">Aucun agent affecté.</p>;
  return (
    <ul className="pro-list">
      {i.affectations.map((a) => (
        <li key={a.id}>
          <span className="op-inline">
            <strong>{a.agent.nom_complet}</strong>
            <Badge tone={a.etat === "termine" ? "success" : "info"}>{ETATS_AFFECTATION[a.etat]}</Badge>
            {/* Heure réelle de l'action, même faite hors ligne et envoyée plus tard (BF22). */}
            {a.etat_le && <span className="pro-sub">depuis le {formatDateTime(a.etat_le, lang)}</span>}
          </span>
          {/* Le compte rendu s'ouvre au clic : la liste des agents reste courte. */}
          {a.compte_rendu && (
            <details className="pro-plus">
              <summary>Compte rendu</summary>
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
