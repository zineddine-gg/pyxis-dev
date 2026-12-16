// Espace citoyen : la coque du front de l'équipe (AppShell), avec la personne connectée et la cloche des alertes.

import { Navigate, useLocation, useNavigate } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { COMPTE_EN_ATTENTE_PATH, DASHBOARD_PATH, LOGIN_PATH, MES_DONNEES_PATH, MY_REPORTS_PATH } from "../../config";
import { can, homePathFor, isSansRole } from "../../domain/auth";
import AvertissementZoneInterdite from "../components/AvertissementZoneInterdite";
import NotificationBell from "../components/NotificationBell";
import AppShell, { type ShellNavItem } from "./AppShell";

// Quatre lignes : alertes, événements et contacts s'ouvrent par « Voir plus », sur l'accueil.
const CITIZEN_NAV: ShellNavItem[] = [
  { to: DASHBOARD_PATH, labelKey: "nav.dashboard" },
  { to: MY_REPORTS_PATH, labelKey: "nav.myReports" },
  { to: "/consignes", labelKey: "nav.consignes" },
  { to: "/resources", labelKey: "nav.resources" },
];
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
        ? [...CITIZEN_NAV, MES_DONNEES_NAV]
        : CITIZEN_NAV;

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
    />
  );
}
