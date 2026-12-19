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
import { libellePlan, nomType } from "../../../application/libelles";
import {
  ORDRE_AFFECTATION,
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
import { Badge, Empty, GraviteBadge, PageHead, RaisonBouton } from "../ui";
import { BadgeExercice, BandeauExercice } from "../marqueExercice";
import { BandeauHorsLigne, EnvoisEnAttente, NumerosUtiles } from "../HorsLigne";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";

const GARDE = "ag.garde";

/** Étape suivante d'une tâche et la clé i18n de son bouton. */
const PROCHAINE_ACTION: Partial<Record<EtatAffectation, [EtatAffectation, string]>> = {
  affecte: ["en_route", "ag.jePars"],
  en_route: ["sur_place", "ag.surPlace"],
  sur_place: ["termine", "ag.terminer"],
};

/* ---------------------------------------------------------------- tâches */

/** Le message radio : l'agent prévient son PCO que la situation est hors de contrôle ou très grave. */
function AlerterPco({ tache }: { tache: Tache }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const joignable = useJoignable();
  const [niveau, setNiveau] = useState<NiveauAlerte | null>(null);
  const tel = tache.responsable.telephone;
  return (
    <div className="orsec-card__radio">
      <span className="pro-field__label">{t("ag.alerterPco")}</span>
      <div className="orsec-card__actions">
        <button type="button" className="rc-btn rc-btn--danger" onClick={() => setNiveau("hors_controle")}>
          {t("dom.niveauAlerte.hors_controle")}
        </button>
        <button type="button" className="rc-btn rc-btn--danger" onClick={() => setNiveau("tres_grave")}>
          {t("dom.niveauAlerte.tres_grave")}
        </button>
      </div>
      {niveau && (
        <ReasonDialog
          title={t("ag.alerterTitre", { niveau: t(`dom.niveauAlerte.${niveau}`) })}
          label={t("ag.quoiSurPlace")}
          phrases="alertePco"
          hint={
            joignable
              ? t("ag.pcoSirene", { nom: tache.responsable.nom_complet })
              : t("ag.pcoSansReseau", { nom: tache.responsable.nom_complet, tel: tel ? `, ${tel}` : "" })
          }
          confirmLabel={t("ag.envoyerAlerte")}
          danger
          onConfirm={async (message) => {
            const { differe } = await agentActions.alerterPco(
              tache.id, niveau, message, t("ag.libAlerte", { ref: tache.intervention_reference, niveau: t(`dom.niveauAlerte.${niveau}`) }),
            );
            notify(t(differe ? GARDE : "ag.alerteEnvoyee"));
          }}
          onClose={() => setNiveau(null)}
        />
      )}
      {!joignable && tel && (
        <a className="rc-btn rc-btn--soft" href={`tel:${tel}`}>
          {t("ag.appelerPco", { tel })}
        </a>
      )}
    </div>
  );
}

export function TachesPage() {
  const { t: tr } = useI18n();
  const taches = useTaches();
  const { envois } = useFileEnvois();
  const [showDone, setShowDone] = useState(false);
  const vues = tachesVues(taches.data ?? [], envois);
  const enCours = vues.filter((t) => t.etat !== "termine");
  const terminees = vues.filter((t) => t.etat === "termine");

  return (
    <div className="rc-page">
      <PageHead title={tr("ag.mesTaches")} lead={tr("ag.mesTachesLead")} />
      <BandeauHorsLigne majLe={taches.majLe} horsLigne={taches.horsLigne} />
      <EnvoisEnAttente />
      {taches.error && <p className="pro-banner tone-danger is-compact">{taches.error}</p>}
      {taches.data && enCours.length === 0 && <Empty>{tr("ag.aucuneTache")}</Empty>}
      <ul className="orsec-cards">
        {enCours.map((t) => (
          <TacheCard key={t.id} tache={t} />
        ))}
      </ul>
      {terminees.length > 0 && (
        <section className="op-section">
          <button type="button" className="rc-link" onClick={() => setShowDone((v) => !v)} aria-expanded={showDone}>
            {tr(showDone ? "ag.masquerTerminees" : "ag.voirTerminees", { n: terminees.length })}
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
  const { t: tr } = useI18n();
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
      const { differe } = await agentActions.majTache(t.id, { etat }, `${t.intervention_reference} — ${tr(`dom.etatAffectation.${etat}`)}`);
      notify(differe ? tr(GARDE) : tr("ag.tacheEtat", { etat: tr(`dom.etatAffectation.${etat}`) }));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="orsec-card is-urgent agent-moment" aria-label={tr("ag.tacheEnCours")}>
      <div className="orsec-card__head">
        <span className="op-row__ref">{t.intervention_reference}</span>
        <Badge tone="info">{tr(`dom.etatAffectation.${t.etat}`)}</Badge>
        <BadgeExercice actif={s.exercice} />
      </div>
      <h2 className="orsec-card__title">
        {s.categorie_libelle} — {s.commune}
      </h2>
      {s.adresse && <p className="orsec-card__meta">{s.adresse}</p>}
      {next && next[0] !== "termine" ? (
        <button type="button" className="rc-btn rc-btn--primary agent-moment__btn" disabled={pending} onClick={() => void avancer(next[0])}>
          {tr(next[1])}
        </button>
      ) : (
        <Link className="rc-btn rc-btn--primary agent-moment__btn" to="/pro/taches">
          {tr("ag.missionsCr")}
        </Link>
      )}
      <Link className="rc-link" to="/pro/taches">
        {enCours.length > 1 ? tr("ag.voirTaches", { n: enCours.length }) : tr("ag.voirDetail")}
      </Link>
    </section>
  );
}

function TacheCard({ tache: t }: { tache: TacheVue }) {
  const { t: tr, lang } = useI18n();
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
      const libelle = `${t.intervention_reference} — ${etat ? tr(`dom.etatAffectation.${etat}`) : tr("ag.libCr")}`;
      const { differe } = await agentActions.majTache(t.id, { etat, compte_rendu: compteRendu.trim() || undefined }, libelle);
      notify(differe ? tr(GARDE) : etat ? tr("ag.tacheEtat", { etat: tr(`dom.etatAffectation.${etat}`) }) : tr("ag.crEnvoye"));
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
          {t.intervention_reference} · {tr("ag.moduleN", { n: t.module.numero })}
        </span>
        <span className="op-inline">
          <Badge tone={done ? "success" : "info"}>{tr(`dom.etatAffectation.${t.etat}`)}</Badge>
          {t.enAttente.length > 0 && <Badge tone="warning">{tr("ag.attenteEnvoi")}</Badge>}
          <EtatInterventionBadge etat={t.intervention_etat} />
          <BadgeExercice actif={s.exercice} />
        </span>
      </div>
      <BandeauExercice actif={s.exercice} />
      <h3 className="orsec-card__title">
        {s.categorie_libelle} — {s.commune}
      </h3>
      {/* Suite 10 (lot B, P1) : l'alerte au PCO en haut de la carte, toujours visible pendant la tâche. */}
      {!done && t.intervention_etat !== "maitrisee" && t.intervention_etat !== "terminee" && <AlerterPco tache={t} />}
      <ol className="orsec-steps" aria-label={tr("ag.etape", { etat: tr(`dom.etatAffectation.${t.etat}`) })}>
        {ORDRE_AFFECTATION.map((e) => (
          <li key={e} className={ORDRE_AFFECTATION.indexOf(e) <= ORDRE_AFFECTATION.indexOf(t.etat) ? "is-done" : ""} />
        ))}
      </ol>
      <TexteTraduisible className="orsec-card__desc" texte={s.description} />
      <p className="orsec-card__meta">
        {[s.adresse, s.commune].filter(Boolean).join(", ")}
        {s.nombre_personnes > 0 && tr("ag.personnes", { n: s.nombre_personnes })}
        {tr("ag.affecteLe", { date: formatDateTime(t.affecte_le, lang) })}
        {" · "}
        {tr("ag.responsable", { nom: t.responsable.nom_complet })}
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
            const etatTxt = tr(`dom.etatMission.${etat}`);
            const { differe } = await agentActions.majMission(mission.id, etat, tr("ag.libMission", { ref: t.intervention_reference, etat: etatTxt }));
            notify(differe ? tr(GARDE) : tr("ag.mission", { etat: etatTxt }));
          } catch (err) {
            fail(errorMessage(err));
          }
        }}
      />
      {s.latitude !== null && s.longitude !== null && (
        <a className="pro-link" href={`https://www.openstreetmap.org/?mlat=${s.latitude}&mlon=${s.longitude}#map=16/${s.latitude}/${s.longitude}`} target="_blank" rel="noreferrer">
          {tr("ag.ouvrirCarte")}
        </a>
      )}
      {!done && (
        <>
          <label className="pro-field is-wide">
            <span className="pro-field__label">{tr("ag.compteRendu")}</span>
            <PhrasesRapides groupe="compteRenduAgent" value={compteRendu} onChange={setCompteRendu} maxLength={2000} />
            <TexteDictable rows={3} maxLength={2000} value={compteRendu} onChange={setCompteRendu} placeholder={tr("ag.crPlaceholder")} />
          </label>
          <div className="orsec-card__actions">
            {next && (
              <button type="button" className="rc-btn rc-btn--primary" disabled={pending || sansCompteRendu}
                title={sansCompteRendu ? tr("ag.crDabord") : undefined} onClick={() => void save(next[0])}>
                {tr(next[1])}
              </button>
            )}
            <button type="button" className="rc-btn rc-btn--soft" disabled={pending || !compteRendu.trim()} onClick={() => void save()}>
              {tr("ag.envoyerCr")}
            </button>
          </div>
          <RaisonBouton texte={next && sansCompteRendu ? tr("ag.crDabord") : null} />
        </>
      )}
      {t.alerte && (
        <p className="pro-banner tone-danger is-compact">
          {tr("ag.alerteEnvoyeeLe", { niveau: tr(`dom.niveauAlerte.${t.alerte.niveau}`), date: formatDateTime(t.alerte.le, lang) })}
          « {t.alerte.message} »
        </p>
      )}
      {done && t.compte_rendu && <p className="pro-sub">{tr("ag.crTexte", { texte: t.compte_rendu })}</p>}
    </li>
  );
}

/* ---------------------------------------------------------------- appels */

export function AppelsPage() {
  const { t } = useI18n();
  const appels = useAppels();
  const { envois } = useFileEnvois();
  const vus = appelsVus(appels.data ?? [], envois);
  const enAttente = vus.filter((a) => a.etat === "appele");
  const autres = vus.filter((a) => a.etat !== "appele");
  return (
    <div className="rc-page">
      <PageHead
        title={t("ag.appels")}
        lead={t("ag.appelsLead")}
      />
      <BandeauHorsLigne majLe={appels.majLe} horsLigne={appels.horsLigne} />
      <EnvoisEnAttente />
      {appels.error && <p className="pro-banner tone-danger is-compact">{appels.error}</p>}
      {appels.data && enAttente.length === 0 && <Empty>{t("ag.aucunAppel")}</Empty>}
      <ul className="orsec-cards">
        {enAttente.map((a) => (
          <AppelCard key={a.id} appel={a} />
        ))}
      </ul>
      {autres.length > 0 && (
        <section className="op-section">
          <h2 className="op-h2">{t("ag.historique")}</h2>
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
  const { t, lang } = useI18n();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);

  async function answer(confirm: boolean) {
    setPending(true);
    try {
      const libelle = `${a.plan.reference} — ${t(confirm ? "ag.libConfirme" : "ag.libIndispo")}`;
      const { differe } = await (confirm ? agentActions.confirmerAppel(a.id, libelle) : agentActions.declinerAppel(a.id, libelle));
      notify(t(differe ? GARDE : confirm ? "ag.confirmee" : "ag.indispoEnregistree"));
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
          {a.plan.exercice && t("ag.exercice")}
        </span>
        <span className="op-inline">
          <Badge tone={a.etat === "appele" ? "danger" : a.etat === "confirme" ? "success" : "neutral"}>{t(`dom.etatParticipation.${a.etat}`)}</Badge>
          {a.enAttente.length > 0 && <Badge tone="warning">{t("ag.attenteEnvoi")}</Badge>}
        </span>
      </div>
      <h3 className="orsec-card__title">{libellePlan(t, lang, a.plan)}</h3>
      <p className="orsec-card__meta">
        {nomType(t, lang, a.plan.type_code, a.type)} · {t(`dom.phaseNom.${a.phase}`)} · {a.module} ·{" "}
        {t("ag.appeleLe", { date: formatDateTime(a.appele_le, lang) })}
      </p>
      {a.etat === "appele" && (
        <div className="orsec-card__actions">
          <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={() => void answer(true)}>
            {t("ag.jeConfirme")}
          </button>
          <button type="button" className="rc-btn rc-btn--soft" disabled={pending} onClick={() => void answer(false)}>
            {t("ag.jeSuisIndispo")}
          </button>
        </div>
      )}
    </li>
  );
}

/* ---------------------------------------------------------------- agents du module */

export function AgentsModulePage() {
  const { t } = useI18n();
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
        title={t(user?.role_code === "directeur_module" ? "ag.effectifs" : "ag.agentsModule")}
        lead={agents.data ? t("ag.dispoSur", { d: disponibles.length, n: liste.length }) : undefined}
      />
      {agents.error && <p className="pro-banner tone-danger is-compact">{agents.error}</p>}
      {agents.data?.length === 0 && <Empty>{t("ag.aucunRattache")}</Empty>}
      {/* Disponibles d'abord : on voit d'un coup d'œil qui envoyer. Les indisponibles sont repliés dessous. */}
      {disponibles.length > 0 && <TableAgents agents={disponibles} commune={plusieursCommunes} />}
      {liste.length > 0 && disponibles.length === 0 && <p className="pro-sub">{t("ag.aucunDispo")}</p>}
      {indisponibles.length > 0 && (
        <details className="pro-plus">
          <summary>{t("ag.indisponibles", { n: indisponibles.length })}</summary>
          <TableAgents agents={indisponibles} commune={plusieursCommunes} />
        </details>
      )}
    </div>
  );
}

function TableAgents({ agents, commune }: { agents: AgentModule[]; commune: boolean }) {
  const { t } = useI18n();
  return (
    <div className="rc-table-wrap">
      <table className="rc-table">
        <thead>
          <tr>
            <th>{t("ag.agent")}</th>
            {commune && <th>{t("ag.commune")}</th>}
            <th>{t("ag.etat")}</th>
            <th>{t("ag.telephone")}</th>
          </tr>
        </thead>
        <tbody>
          {agents.map((a) => (
            <tr key={a.id} className={a.disponible ? "" : "is-disabled"}>
              <td>{a.nom_complet}</td>
              {commune && <td>{a.commune ?? "—"}</td>}
              <td>
                <Badge tone={!a.disponible ? "neutral" : a.taches_en_cours > 0 ? "warning" : "success"}>
                  {t(!a.disponible ? "ob.indisponible" : a.taches_en_cours > 0 ? "ag.occupe" : "ob.disponible")}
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
