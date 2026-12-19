// Espace citoyen : la coque du front de l'équipe (AppShell), avec la personne connectée et la cloche des alertes.

import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { COMPTE_EN_ATTENTE_PATH, DASHBOARD_PATH, LOGIN_PATH, MES_DONNEES_PATH, MY_REPORTS_PATH, SUBMIT_REPORT_PATH } from "../../config";
import { can, homePathFor, isSansRole } from "../../domain/auth";
import AvertissementZoneInterdite from "../components/AvertissementZoneInterdite";
import NotificationBell from "../components/NotificationBell";
import AppShell, { type ShellNavItem } from "./AppShell";

// Suite 10, tâche 74 (revue IHM, P1) : « Alertes », la page la plus utile en crise, en 2e position ; « Mes
// signalements » seulement pour une personne connectée (pour un visiteur, il menait à la connexion). Événements et
// contacts s'ouvrent par « Voir plus », sur l'accueil.
const CITIZEN_NAV: ShellNavItem[] = [
  { to: DASHBOARD_PATH, labelKey: "nav.dashboard" },
  { to: "/alerts", labelKey: "nav.alerts" },
  { to: "/consignes", labelKey: "nav.consignes" },
  { to: "/resources", labelKey: "nav.resources" },
];
const MES_SIGNALEMENTS_NAV: ShellNavItem = { to: MY_REPORTS_PATH, labelKey: "nav.myReports" };
// Suite 4, tâche 27 : « Mes données », pour une personne connectée.
const MES_DONNEES_NAV: ShellNavItem = { to: MES_DONNEES_PATH, labelKey: "nav.mesDonnees" };

export default function CitizenLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuth();
  const { tc } = useI18n();

  // Compte sans rôle (D9) : connecté, il reste sur sa page d'attente jusqu'à sa désignation.
  if (isSansRole(user)) return <Navigate to={COMPTE_EN_ATTENTE_PATH} replace />;

  // Une personne de la chaîne ORSEC qui consulte l'espace public garde un lien vers son espace.
  const navItems =
    user && !can(user, "signalement:creer")
      ? [...CITIZEN_NAV.filter((item) => item.to !== MY_REPORTS_PATH), { to: homePathFor(user), labelKey: "nav.proSpace", separatorBefore: true }]
      : user
        ? [...CITIZEN_NAV, MES_SIGNALEMENTS_NAV, MES_DONNEES_NAV]
        : CITIZEN_NAV;
  // Barre d'urgence (téléphone) : jamais sur le formulaire de signalement lui-même, qui a son propre rappel du 14.
  const avecBarre = location.pathname !== SUBMIT_REPORT_PATH && (!user || can(user, "signalement:creer"));

  return (
    <AppShell
      homePath={DASHBOARD_PATH}
      storageKey="cadm-sidebar-collapsed"
      navItems={navItems}
      authenticated={user !== null}
      // OC-12 C4 (D30) : avertissement dans ou près d'une zone interdite, sur toutes les pages, seulement si le
      // citoyen a accepté de partager sa position (calcul dans le navigateur).
      banner={<AvertissementZoneInterdite />}
      controls={
        user && (
          <>
            <span className="app-user" title={user.email}>
              <strong>{user.nom_complet}</strong>
              <span>{tc(user.role_libelle)}</span>
            </span>
            <NotificationBell user={user} />
          </>
        )
      }
      onSignOut={() => {
        logout();
        navigate("/");
      }}
      onSignIn={() => navigate(LOGIN_PATH, { state: { from: location.pathname } })}
      barreBas={avecBarre && <BarreUrgence />}
    />
  );
}

/** Suite 10, tâche 74 (revue IHM, P1) : sur téléphone, « Signaler » et « Appeler le 14 » toujours à portée de pouce. */
function BarreUrgence() {
  const { t } = useI18n();
  return (
    <nav className="barre-urgence" aria-label={t("cit.barreUrgence")}>
      <Link to={SUBMIT_REPORT_PATH} className="barre-urgence__signaler">
        {t("cit.signaler")}
      </Link>
      <a href="tel:14" className="barre-urgence__appeler">
        {t("cit.appeler14")}
      </a>
    </nav>
  );
}
