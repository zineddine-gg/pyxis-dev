// Agent de module (mobile d'abord) : ses tâches avec les boutons d'état, le compte rendu et l'alerte à son PCO
// (le message radio : hors de contrôle ou très grave), ses appels.
// Sans réseau (BF22), l'agent consulte les dernières données reçues et ses actions partent au retour du réseau.
// Responsable et directeur : les agents de leur module et leur disponibilité.
// OC-12 C3 (D29) : sous les tâches, les missions de surveillance d'une zone confiées par le PCO (carte de la zone,
// avancement, compte rendu avec constat prédéfini et précision dictée).

import { useState } from "react";
import { Link } from "react-router";
import { appelsVus, tachesVues, useFileEnvois, useJoignable, type AppelVue, type TacheVue } from "../../../application/horsLigne";
import { useAuth } from "../../../application/auth/useAuth";
import { agentActions, useAgentsModule, useAppels, useTaches } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import { useI18n } from "../../../application/i18n";
import {
  ETATS_AFFECTATION,
  ETATS_MISSION,
  ETATS_PARTICIPATION,
  NIVEAUX_ALERTE,
  ORDRE_AFFECTATION,
  PHASE_NOM,
  type AgentModule,
  type EtatAffectation,
  type NiveauAlerte,
  type Tache,
} from "../../../domain/orsec";
import { ReasonDialog } from "../dialogs";
import { formatDateTime } from "../../format";
import { EtatInterventionBadge } from "../orsecBits";
import { MesMissionsZone } from "../missionsZone";
import { MissionsAgent } from "../renforts";
import { useToast } from "../useToast";
import { Badge, Empty, GraviteBadge, PageHead } from "../ui";
import { BandeauHorsLigne, EnvoisEnAttente, NumerosUtiles } from "../HorsLigne";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";

const GARDE = "Pas de réseau : action gardée sur le téléphone, elle partira seule au retour du réseau.";

const PROCHAINE_ACTION: Partial<Record<EtatAffectation, [EtatAffectation, string]>> = {
  affecte: ["en_route", "Je pars"],
  en_route: ["sur_place", "Je suis sur place"],
  sur_place: ["termine", "Terminer la tâche"],
};

/* ---------------------------------------------------------------- tâches */

/** Le message radio : l'agent prévient son PCO que la situation est hors de contrôle ou très grave. */
function AlerterPco({ tache }: { tache: Tache }) {
  const { notify } = useToast();
  const joignable = useJoignable();
  const [niveau, setNiveau] = useState<NiveauAlerte | null>(null);
  const tel = tache.responsable.telephone;
  return (
    <div className="orsec-card__radio">
      <span className="pro-field__label">Alerter mon PCO</span>
      <div className="orsec-card__actions">
        <button type="button" className="rc-btn rc-btn--danger" onClick={() => setNiveau("hors_controle")}>
          Hors de contrôle
        </button>
        <button type="button" className="rc-btn rc-btn--danger" onClick={() => setNiveau("tres_grave")}>
          Très grave
        </button>
      </div>
      {niveau && (
        <ReasonDialog
          title={`Alerter le PCO — ${NIVEAUX_ALERTE[niveau].toLowerCase()}`}
          label="Que se passe-t-il sur place ?"
          phrases="alertePco"
          hint={
            joignable
              ? `Votre PCO (${tache.responsable.nom_complet}) reçoit l'alerte avec une sirène ; c'est lui qui prévient le PCF.`
              : `Pas de réseau : l'alerte ne partira qu'au retour du réseau. Appelez votre PCO (${tache.responsable.nom_complet}${tel ? `, ${tel}` : ""}).`
          }
          confirmLabel="Envoyer l'alerte au PCO"
          danger
          onConfirm={async (message) => {
            const { differe } = await agentActions.alerterPco(
              tache.id, niveau, message, `${tache.intervention_reference} — alerte au PCO (${NIVEAUX_ALERTE[niveau].toLowerCase()})`,
            );
            notify(differe ? GARDE : "Alerte envoyée à votre PCO.");
          }}
          onClose={() => setNiveau(null)}
        />
      )}
      {!joignable && tel && (
        <a className="rc-btn rc-btn--soft" href={`tel:${tel}`}>
          Appeler mon PCO ({tel})
        </a>
      )}
    </div>
  );
}

export function TachesPage() {
  const taches = useTaches();
  const { envois } = useFileEnvois();
  const [showDone, setShowDone] = useState(false);
  const vues = tachesVues(taches.data ?? [], envois);
  const enCours = vues.filter((t) => t.etat !== "termine");
  const terminees = vues.filter((t) => t.etat === "termine");

  return (
    <div className="rc-page">
      <PageHead title="Mes tâches" lead="Indiquez où vous en êtes à chaque étape et envoyez un compte rendu en fin de tâche." />
      <BandeauHorsLigne majLe={taches.majLe} horsLigne={taches.horsLigne} />
      <EnvoisEnAttente />
      {taches.error && <p className="pro-banner tone-danger is-compact">{taches.error}</p>}
      {taches.data && enCours.length === 0 && <Empty>Aucune tâche en cours.</Empty>}
      <ul className="orsec-cards">
        {enCours.map((t) => (
          <TacheCard key={t.id} tache={t} />
        ))}
      </ul>
      {terminees.length > 0 && (
        <section className="op-section">
          <button type="button" className="rc-link" onClick={() => setShowDone((v) => !v)} aria-expanded={showDone}>
            {showDone ? "Masquer" : "Voir"} les tâches terminées ({terminees.length})
          </button>
          {showDone && (
            <ul className="orsec-cards">
              {terminees.map((t) => (
                <TacheCard key={t.id} tache={t} />
              ))}
            </ul>
          )}
        </section>
      )}
      <MesMissionsZone />
      {taches.data && <NumerosUtiles taches={taches.data} />}
    </div>
  );
}

/** Accueil de l'agent : sa tâche en cours et un seul bouton, l'étape suivante. Pour terminer, il faut un compte rendu :
 *  le bouton ouvre alors la tâche complète. */
export function TacheDuMoment() {
  const taches = useTaches();
  const { envois } = useFileEnvois();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  const enCours = tachesVues(taches.data ?? [], envois).filter((x) => x.etat !== "termine");
  const t = enCours[0];
  if (!t) return null;
  const next = PROCHAINE_ACTION[t.etat];
  const s = t.signalement;

  async function avancer(etat: EtatAffectation) {
    setPending(true);
    try {
      const { differe } = await agentActions.majTache(t.id, { etat }, `${t.intervention_reference} — ${ETATS_AFFECTATION[etat].toLowerCase()}`);
      notify(differe ? GARDE : `Tâche : ${ETATS_AFFECTATION[etat].toLowerCase()}`);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="orsec-card is-urgent agent-moment" aria-label="Tâche en cours">
      <div className="orsec-card__head">
        <span className="op-row__ref">{t.intervention_reference}</span>
        <Badge tone="info">{ETATS_AFFECTATION[t.etat]}</Badge>
      </div>
      <h2 className="orsec-card__title">
        {s.categorie_libelle} — {s.commune}
      </h2>
      {s.adresse && <p className="orsec-card__meta">{s.adresse}</p>}
      {next && next[0] !== "termine" ? (
        <button type="button" className="rc-btn rc-btn--primary agent-moment__btn" disabled={pending} onClick={() => void avancer(next[0])}>
          {next[1]}
        </button>
      ) : (
        <Link className="rc-btn rc-btn--primary agent-moment__btn" to="/pro/taches">
          Missions et compte rendu
        </Link>
      )}
      <Link className="rc-link" to="/pro/taches">
        {enCours.length > 1 ? `Voir mes ${enCours.length} tâches` : "Voir le détail"}
      </Link>
    </section>
  );
}

function TacheCard({ tache: t }: { tache: TacheVue }) {
  const { lang } = useI18n();
  const { notify, fail } = useToast();
  const [compteRendu, setCompteRendu] = useState(t.compte_rendu ?? "");
  const [pending, setPending] = useState(false);
  const next = PROCHAINE_ACTION[t.etat];
  const s = t.signalement;
  const done = t.etat === "termine";
  // Le serveur refuse de terminer sans compte rendu : hors ligne, l'action serait gardée puis refusée au retour.
  const sansCompteRendu = next?.[0] === "termine" && !compteRendu.trim() && !(t.compte_rendu ?? "").trim();

  async function save(etat?: EtatAffectation) {
    setPending(true);
    try {
      const libelle = `${t.intervention_reference} — ${etat ? ETATS_AFFECTATION[etat].toLowerCase() : "compte rendu"}`;
      const { differe } = await agentActions.majTache(t.id, { etat, compte_rendu: compteRendu.trim() || undefined }, libelle);
      notify(differe ? GARDE : etat ? `Tâche : ${ETATS_AFFECTATION[etat].toLowerCase()}` : "Compte rendu envoyé");
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <li className={`orsec-card${done ? " is-done" : s.gravite && s.gravite >= 3 ? " is-urgent" : ""}`}>
      <div className="orsec-card__head">
        <span className="op-row__ref">
          {t.intervention_reference} · module {t.module.numero}
        </span>
        <span className="op-inline">
          <Badge tone={done ? "success" : "info"}>{ETATS_AFFECTATION[t.etat]}</Badge>
          {t.enAttente.length > 0 && <Badge tone="warning">En attente d'envoi</Badge>}
          <EtatInterventionBadge etat={t.intervention_etat} />
        </span>
      </div>
      <h3 className="orsec-card__title">
        {s.categorie_libelle} — {s.commune}
      </h3>
      <ol className="orsec-steps" aria-label={`Étape : ${ETATS_AFFECTATION[t.etat]}`}>
        {ORDRE_AFFECTATION.map((e) => (
          <li key={e} className={ORDRE_AFFECTATION.indexOf(e) <= ORDRE_AFFECTATION.indexOf(t.etat) ? "is-done" : ""} />
        ))}
      </ol>
      <TexteTraduisible className="orsec-card__desc" texte={s.description} />
      <p className="orsec-card__meta">
        {[s.adresse, s.commune].filter(Boolean).join(", ")}
        {s.nombre_personnes > 0 && ` · ${s.nombre_personnes} personne(s)`} · affecté le {formatDateTime(t.affecte_le, lang)}
        {" · "}responsable : {t.responsable.nom_complet}
        {t.responsable.telephone && (
          <>
            {" "}
            (<a href={`tel:${t.responsable.telephone}`}>{t.responsable.telephone}</a>)
          </>
        )}
      </p>
      {s.gravite && <GraviteBadge g={s.gravite} />}
      <MissionsAgent
        renforts={t.renforts ?? []}
        signalement={s}
        fige={done || t.intervention_etat === "maitrisee" || t.intervention_etat === "terminee"}
        onMaj={async (mission, etat) => {
          try {
            const { differe } = await agentActions.majMission(mission.id, etat, `${t.intervention_reference} — mission ${ETATS_MISSION[etat].toLowerCase()}`);
            notify(differe ? GARDE : `Mission : ${ETATS_MISSION[etat].toLowerCase()}`);
          } catch (err) {
            fail(errorMessage(err));
          }
        }}
      />
      {s.latitude !== null && s.longitude !== null && (
        <a className="pro-link" href={`https://www.openstreetmap.org/?mlat=${s.latitude}&mlon=${s.longitude}#map=16/${s.latitude}/${s.longitude}`} target="_blank" rel="noreferrer">
          Ouvrir la position sur la carte
        </a>
      )}
      {!done && (
        <>
          <label className="pro-field is-wide">
            <span className="pro-field__label">Compte rendu</span>
            <PhrasesRapides groupe="compteRenduAgent" value={compteRendu} onChange={setCompteRendu} maxLength={2000} />
            <TexteDictable rows={3} maxLength={2000} value={compteRendu} onChange={setCompteRendu} placeholder="Ce que vous avez constaté et fait sur place" />
          </label>
          <div className="orsec-card__actions">
            {next && (
              <button type="button" className="rc-btn rc-btn--primary" disabled={pending || sansCompteRendu}
                title={sansCompteRendu ? "Écrivez d'abord le compte rendu." : undefined} onClick={() => void save(next[0])}>
                {next[1]}
              </button>
            )}
            <button type="button" className="rc-btn rc-btn--soft" disabled={pending || !compteRendu.trim()} onClick={() => void save()}>
              Envoyer le compte rendu
            </button>
          </div>
        </>
      )}
      {t.alerte && (
        <p className="pro-banner tone-danger is-compact">
          Alerte envoyée à votre PCO ({NIVEAUX_ALERTE[t.alerte.niveau].toLowerCase()}) le {formatDateTime(t.alerte.le, lang)} :
          « {t.alerte.message} »
        </p>
      )}
      {!done && t.intervention_etat !== "maitrisee" && t.intervention_etat !== "terminee" && <AlerterPco tache={t} />}
      {done && t.compte_rendu && <p className="pro-sub">Compte rendu : {t.compte_rendu}</p>}
    </li>
  );
}

/* ---------------------------------------------------------------- appels */

export function AppelsPage() {
  const appels = useAppels();
  const { envois } = useFileEnvois();
  const vus = appelsVus(appels.data ?? [], envois);
  const enAttente = vus.filter((a) => a.etat === "appele");
  const autres = vus.filter((a) => a.etat !== "appele");
  return (
    <div className="rc-page">
      <PageHead
        title="Appels"
        lead="Quand un plan ORSEC mobilise votre module, vous êtes appelé : confirmez votre participation ou déclarez-vous indisponible."
      />
      <BandeauHorsLigne majLe={appels.majLe} horsLigne={appels.horsLigne} />
      <EnvoisEnAttente />
      {appels.error && <p className="pro-banner tone-danger is-compact">{appels.error}</p>}
      {appels.data && enAttente.length === 0 && <Empty>Aucun appel en attente de réponse.</Empty>}
      <ul className="orsec-cards">
        {enAttente.map((a) => (
          <AppelCard key={a.id} appel={a} />
        ))}
      </ul>
      {autres.length > 0 && (
        <section className="op-section">
          <h2 className="op-h2">Historique</h2>
          <ul className="orsec-cards">
            {autres.map((a) => (
              <AppelCard key={a.id} appel={a} />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function AppelCard({ appel: a }: { appel: AppelVue }) {
  const { lang } = useI18n();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);

  async function answer(confirm: boolean) {
    setPending(true);
    try {
      const libelle = `${a.plan.reference} — ${confirm ? "je confirme ma participation" : "je suis indisponible"}`;
      const { differe } = await (confirm ? agentActions.confirmerAppel(a.id, libelle) : agentActions.declinerAppel(a.id, libelle));
      notify(differe ? GARDE : confirm ? "Participation confirmée : vous êtes recensé." : "Indisponibilité enregistrée.");
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <li className={`orsec-card${a.etat === "appele" ? " is-urgent" : " is-done"}`}>
      <div className="orsec-card__head">
        <span className="op-row__ref">
          {a.plan.reference}
          {a.plan.exercice && " · exercice"}
        </span>
        <span className="op-inline">
          <Badge tone={a.etat === "appele" ? "danger" : a.etat === "confirme" ? "success" : "neutral"}>{ETATS_PARTICIPATION[a.etat]}</Badge>
          {a.enAttente.length > 0 && <Badge tone="warning">En attente d'envoi</Badge>}
        </span>
      </div>
      <h3 className="orsec-card__title">{a.plan.libelle}</h3>
      <p className="orsec-card__meta">
        {a.type} · {PHASE_NOM[a.phase]} · {a.module} · appelé le {formatDateTime(a.appele_le, lang)}
      </p>
      {a.etat === "appele" && (
        <div className="orsec-card__actions">
          <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={() => void answer(true)}>
            Je confirme ma participation
          </button>
          <button type="button" className="rc-btn rc-btn--soft" disabled={pending} onClick={() => void answer(false)}>
            Je suis indisponible
          </button>
        </div>
      )}
    </li>
  );
}

/* ---------------------------------------------------------------- agents du module */

export function AgentsModulePage() {
  const { user } = useAuth();
  const agents = useAgentsModule();
  const liste = agents.data ?? [];
  const disponibles = liste.filter((a) => a.disponible);
  const indisponibles = liste.filter((a) => !a.disponible);
  // La commune ne sert que si les agents viennent de plusieurs communes (PCF de wilaya) : sinon c'est partout la même.
  const plusieursCommunes = new Set(liste.map((a) => a.commune ?? "")).size > 1;
  return (
    <div className="rc-page">
      <PageHead
        title={user?.role_code === "directeur_module" ? "Effectifs" : "Agents du module"}
        lead={agents.data ? `${disponibles.length} disponible(s) sur ${liste.length}.` : undefined}
      />
      {agents.error && <p className="pro-banner tone-danger is-compact">{agents.error}</p>}
      {agents.data?.length === 0 && <Empty>Aucun agent rattaché à votre module sur ce territoire.</Empty>}
      {/* Disponibles d'abord : on voit d'un coup d'œil qui envoyer. Les indisponibles sont repliés dessous. */}
      {disponibles.length > 0 && <TableAgents agents={disponibles} commune={plusieursCommunes} />}
      {liste.length > 0 && disponibles.length === 0 && <p className="pro-sub">Aucun agent disponible.</p>}
      {indisponibles.length > 0 && (
        <details className="pro-plus">
          <summary>Indisponibles ({indisponibles.length})</summary>
          <TableAgents agents={indisponibles} commune={plusieursCommunes} />
        </details>
      )}
    </div>
  );
}

function TableAgents({ agents, commune }: { agents: AgentModule[]; commune: boolean }) {
  return (
    <div className="rc-table-wrap">
      <table className="rc-table">
        <thead>
          <tr>
            <th>Agent</th>
            {commune && <th>Commune</th>}
            <th>État</th>
            <th>Téléphone</th>
          </tr>
        </thead>
        <tbody>
          {agents.map((a) => (
            <tr key={a.id} className={a.disponible ? "" : "is-disabled"}>
              <td>{a.nom_complet}</td>
              {commune && <td>{a.commune ?? "—"}</td>}
              <td>
                <Badge tone={!a.disponible ? "neutral" : a.taches_en_cours > 0 ? "warning" : "success"}>
                  {!a.disponible ? "Indisponible" : a.taches_en_cours > 0 ? "Occupé (en mission)" : "Disponible"}
                </Badge>
              </td>
              <td>{a.telephone ? <a href={`tel:${a.telephone}`}>{a.telephone}</a> : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
