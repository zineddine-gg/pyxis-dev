// Accueil de l'espace pro, comme celui du front de l'équipe : un bandeau et un bouton par écran du rôle.
// L'agent y trouve aussi son interrupteur de disponibilité. Les listes et le détail restent dans chaque page.

import { useState } from "react";
import { Link } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { libellePlan } from "../../../application/libelles";
import { usePlansActifs } from "../../../application/orsec";
import { profilActions } from "../../../application/profil";
import { errorMessage } from "../../../application/useAsync";
import { useEtatCycle } from "../../../application/designations";
import { can, isSansRole, prepare, type User } from "../../../domain/auth";
import { jjmmaaaa, type EtatCycle } from "../../../domain/designations";
import { fonctionDe } from "../autorite";
import { libelleDesignation, libellePeriode } from "../designationsLibelles";
import { MenuBadge } from "../badges";
import { ESSENTIEL, labelOf, menuFor, navigationFor, navLabelOf, type ProEntree } from "../menu";
import { Icon } from "../ui";
import { useSpace } from "../space";
import { useToast } from "../useToast";
import { TacheDuMoment } from "./AgentPages";

/** Rappel discret quand un plan ORSEC concerne le territoire de la personne : le nombre de plans et le plus
 *  récent seulement (la liste complète est sur l'écran Situation). */
function ActivePlansStrip() {
  const { t, lang } = useI18n();
  const { data } = usePlansActifs();
  if (!data?.length) return null;
  const recent = data.reduce((a, b) => (b.declenche_le > a.declenche_le ? b : a));
  const detail = `${libellePlan(t, lang, recent)} (${t(`dom.phase.${recent.phase}`)}${recent.exercice ? t("home.exercice") : ""})`;
  return (
    <Link to="/pro/situation" className="pro-home-plans is-declenche" role="status">
      <span className="pro-home-plans__dot" aria-hidden="true" />
      <span className="pro-home-plans__text">
        <strong>{data.length === 1 ? t("home.planActif") : t("home.plansActifs", { n: data.length })}</strong>
        <span>{data.length === 1 ? detail : t("home.plusRecent", { detail })}</span>
      </span>
      <span className="pro-home-plans__go">{t("home.voirSituation")}</span>
    </Link>
  );
}

/** OC-10 (D14) : pendant la préparation du prochain semestre (un mois et demi avant l'échéance), rappel au secrétaire
 *  général, sans chiffre : désigner les directeurs et rédiger le plan avant la bascule automatique. */
function PreparationStrip({ prep, designe }: { prep: NonNullable<EtatCycle["preparation"]>; designe: boolean }) {
  const i18n = useI18n();
  const { t } = i18n;
  const date = jjmmaaaa(prep.echeance);
  const etatPlan = prep.plan_etat && ["en_redaction", "soumis", "approuve"].includes(prep.plan_etat) ? prep.plan_etat : "aucun";
  return (
    <Link to={designe ? "/pro/designations?periode=prochaine" : "/pro/redaction"} className="pro-home-plans" role="status">
      <span className="pro-home-plans__dot" aria-hidden="true" />
      <span className="pro-home-plans__text">
        <strong>{t("des.home.prep.title", { periode: libellePeriode(i18n, prep.periode), date })}</strong>
        <span>{t(designe ? "des.home.prep.text" : "des.home.prep.textSg")}</span>
        <span>{t(`des.home.prep.plan.${etatPlan}`, { date })}</span>
      </span>
      <span className="pro-home-plans__go">{t(designe ? "des.home.prep.go" : "des.home.prep.goSg")}</span>
    </Link>
  );
}

/** OC-10 (D11) : directeur désigné pour le prochain semestre : il prépare déjà son équipe. */
function DirecteurPrevuStrip({ user }: { user: User }) {
  const i18n = useI18n();
  const { t } = i18n;
  const d = user.designation_prochaine;
  if (!d || d.role_code !== "directeur_module" || !prepare(user)) return null;
  return (
    <Link to="/pro/equipe" className="pro-home-plans" role="status">
      <span className="pro-home-plans__dot" aria-hidden="true" />
      <span className="pro-home-plans__text">
        <strong>{t("des.home.dir.title", { periode: libellePeriode(i18n, d.periode) })}</strong>
        <span>{t("des.home.dir.text", { libelle: libelleDesignation(i18n, d), date: jjmmaaaa(d.periode.debut) })}</span>
      </span>
      <span className="pro-home-plans__go">{t("des.home.dir.go")}</span>
    </Link>
  );
}

/** Interrupteur de disponibilité de l'agent (mobile d'abord). */
function AvailabilitySwitch({ user }: { user: User }) {
  const { t } = useI18n();
  const { updateUser } = useAuth();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);

  async function toggle() {
    setPending(true);
    try {
      const updated = await profilActions.changerDisponibilite(!user.disponible);
      updateUser(updated);
      notify(t(updated.disponible ? "home.dispoOn" : "home.dispoOff"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <button
      type="button"
      role="switch"
      aria-checked={user.disponible}
      className={`agent-switch${user.disponible ? " is-on" : ""}`}
      onClick={() => void toggle()}
      disabled={pending}
    >
      <span className="agent-switch__track" aria-hidden="true">
        <span className="agent-switch__thumb" />
      </span>
      <span className="agent-switch__text">
        <strong>{t(user.disponible ? "ob.disponible" : "ob.indisponible")}</strong>
        <span>{t(user.disponible ? "home.dispoOnLead" : "home.dispoOffLead")}</span>
      </span>
    </button>
  );
}

// Couleur de chaque carte d'accès rapide (variantes rc-quick-card du front de l'équipe).
const CARD_TONE: Record<string, string> = {
  taches: "incidents",
  appels: "broadcast",
  alertes: "reports",
  interventions: "incidents",
  agents: "resources",
  moyens: "resources",
  situation: "chain",
  demandes: "broadcast",
  plans: "chain",
};

/** Une carte de l'accueil : un écran, ou un groupe avec ses liens. */
/** `tc` : libellés et descriptions du menu dans la langue de l'écran (suite 2, tâche 15). */
function carte(e: ProEntree, user: User, tc: (texte: string) => string) {
  if (e.type === "groupe") {
    return (
      <div key={e.groupe.cle} className="rc-quick-card rc-quick-card--journal rc-quick-card--groupe">
        <span className="rc-quick-card__icon" aria-hidden="true">
          <Icon name={e.groupe.icon} size={20} />
        </span>
        <span className="rc-quick-card__label">{tc(e.groupe.label)}</span>
        <span className="rc-quick-card__links">
          {e.items.map((i) => (
            <Link key={i.path} to={`/pro/${i.path}`}>
              {tc(navLabelOf(i, user))}
              <MenuBadge path={i.path} user={user} />
            </Link>
          ))}
        </span>
      </div>
    );
  }
  const item = e.item;
  if (!item.path) return null;
  const { label, description } = labelOf(item, user);
  return (
    // Libellé et badge seulement ; la description passe en infobulle pour alléger l'accueil.
    <Link
      key={item.path}
      to={`/pro/${item.path}`}
      title={tc(description)}
      className={`rc-quick-card rc-quick-card--${CARD_TONE[item.path] ?? "journal"}`}
    >
      <span className="rc-quick-card__icon" aria-hidden="true">
        <Icon name={item.icon} size={20} />
      </span>
      <span className="rc-quick-card__label">
        {tc(label)}
        <MenuBadge path={item.path} user={user} />
      </span>
      <span className="rc-quick-card__arrow" aria-hidden="true">
        →
      </span>
    </Link>
  );
}

export default function HomePage() {
  const { user } = useAuth();
  const space = useSpace();
  const i18n = useI18n();
  // Semestre en cours et préparation (OC-10), relus à chaque bascule.
  const cycle = useEtatCycle(user).data;
  if (!user) return null;
  const enCours = cycle?.en_cours ?? user.periode_en_cours;
  // Un compte nommé d'après le titre de l'autorité (« Commission de sécurité de la commune — … ») : pas de
  // « Bonjour Commission » ; le titre est déjà au-dessus du bonjour.
  const nommeParTitre = !!user.module_autorite && user.nom_complet.startsWith(user.module_autorite);
  const first = nommeParTitre ? "" : user.nom_complet.split(" ")[0];
  const rattachement = [user.module_nom, user.territoire_nom].filter(Boolean).join(" — ");
  const items = menuFor(user).filter((item) => item.path && item.path !== "profil");

  // Administrateur : accueil de l'espace administrateur du front de l'équipe (AdminDashboard).
  if (space === "ad") {
    return (
      <main className="ad-page ad-page--home">
        <section className="ad-hero">
          <div className="ad-hero__text">
            <p className="ad-eyebrow">{i18n.tc(user.role_libelle)}</p>
            <h1>{first ? i18n.t("home.bonjourNom", { nom: first }) : i18n.t("home.bonjour")}</h1>
            <p className="ad-hero__lead">
              {i18n.t("home.adminLead", { wilaya: user.territoire_nom ? i18n.t("home.adminWilaya", { nom: i18n.tc(user.territoire_nom) }) : "" })}
            </p>
            {enCours && (
              <p className="ad-hero__lead">{i18n.t("des.home.periode", { periode: libellePeriode(i18n, enCours) })}</p>
            )}
          </div>
          <div className="ad-hero__aside">
            <Link className="ad-btn ad-btn--green" to="/pro/comptes">
              {i18n.t("home.nouveauCompte")}
            </Link>
            <Link className="ad-btn ad-btn--ghost" to="/pro/parametres">
              {i18n.t("home.parametres")}
            </Link>
          </div>
        </section>

        <section className="ad-card">
          <div className="ad-card__head">
            <div>
              <h2 className="ad-card__title">{i18n.t("home.accesRapide")}</h2>
              <p className="ad-card__lead">{i18n.t("home.adminQuickLead")}</p>
            </div>
          </div>
          <div className="ad-quick-grid ad-quick-grid--home">
            {items.map((item) => {
              const { label, description } = labelOf(item, user);
              return (
                <Link key={item.path} className="ad-quick" to={`/pro/${item.path}`}>
                  <span className="ad-quick__top">
                    <span className="ad-quick__icon">
                      <Icon name={item.icon} size={20} />
                    </span>
                    <span aria-hidden="true">→</span>
                  </span>
                  <strong>{i18n.tc(label)}</strong>
                  <p>{i18n.tc(description)}</p>
                </Link>
              );
            })}
          </div>
        </section>
      </main>
    );
  }

  // L'essentiel du rôle en cartes ; le reste replié. Sans liste d'essentiel (secrétaire général) : tout est affiché.
  const essentiel = ESSENTIEL[user.role_code];
  const entrees = navigationFor(user).filter((e) => e.type === "groupe" || e.item.path);
  const estEssentielle = (e: ProEntree) => !essentiel || (e.type === "item" && essentiel.includes(e.item.path));
  const principales = entrees.filter(estEssentielle);
  const autres = entrees.filter((e) => !estEssentielle(e));

  // Rôles de la chaîne ORSEC : accueil de l'espace responsable du front de l'équipe (CommandDashboard).
  return (
    <main className="rc-page">
      <section className="rc-hero rc-hero--compact">
        <div className="rc-hero__text">
          {/* Le PCF par son vrai titre : « Directeur de la Santé et de la Population · PCF module 3 ». */}
          {/* Directeur désigné d'avance, encore sans rôle : sa future fonction plutôt que « Compte sans rôle ». */}
          <p className="rc-eyebrow">
            {isSansRole(user) && user.designation_prochaine ? libelleDesignation(i18n, user.designation_prochaine) : fonctionDe(i18n, user)}
          </p>
          <h1>{first ? i18n.t("home.bonjourNom", { nom: first }) : i18n.t("home.bonjour")}</h1>
          {rattachement && <p className="rc-hero__lead">{rattachement}</p>}
          {/* OC-10 : semestre en cours (« ORSEC S2 2026 »), utile au moment des bascules. */}
          {enCours && (
            <p className="rc-hero__lead">{i18n.t("des.home.periode", { periode: libellePeriode(i18n, enCours) })}</p>
          )}
        </div>
        {can(user, "plan:declencher") && !essentiel && (
          <div className="rc-hero__aside">
            <Link className="rc-btn rc-btn--primary" to="/pro/plans">
              {i18n.t("home.planOrsec")}
            </Link>
          </div>
        )}
      </section>

      {user.role_code === "agent_module" && <TacheDuMoment />}
      {user.role_code === "agent_module" && <AvailabilitySwitch user={user} />}
      {can(user, "plan:lire") && <ActivePlansStrip />}
      {can(user, "designation:directeur", "plan_orsec:coordonner") && cycle?.preparation && (
        <PreparationStrip prep={cycle.preparation} designe={can(user, "designation:directeur")} />
      )}
      <DirecteurPrevuStrip user={user} />

      <section className="rc-quick" aria-labelledby="pro-quick-title">
        <div className="rc-quick__head">
          <h2 id="pro-quick-title" className="rc-quick__title">
            {i18n.t("home.accesRapide")}
          </h2>
        </div>
        <div className="rc-quick__grid">
          {principales.map((e) => carte(e, user, i18n.tc))}
        </div>
        {autres.length > 0 && (
          <details className="pro-plus">
            <summary>{i18n.t("home.autresEcrans")}</summary>
            <div className="rc-quick__grid">{autres.map((e) => carte(e, user, i18n.tc))}</div>
          </details>
        )}
      </section>
    </main>
  );
}
