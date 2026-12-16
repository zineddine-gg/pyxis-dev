// Espaces professionnel et administrateur : la coque du front de l'équipe (AppShell « responsable » ou
// « administrateur »), avec le menu propre au rôle (OC-04), la personne connectée et la cloche des alertes.

import { useEffect, useRef } from "react";
import { Link, Navigate, useLocation } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { authApi } from "../../data/authApi";
import { useEtatCycle } from "../../application/designations";
import { useI18n } from "../../application/i18n";
import { ACCESS_DENIED_PATH, COMPTE_EN_ATTENTE_PATH } from "../../config";
import { isPopulation, isSansRole, prepare, type User } from "../../domain/auth";
import NotificationBell from "../components/NotificationBell";
import AppShell from "../layouts/AppShell";
import { RequireAuth } from "../layouts/guards";
import { MenuBadge } from "./badges";
import { navigationFor, navLabelOf, sousSectionsDe } from "./menu";
import { BandeauDelegation } from "./delegation";
import { BandeauSuivi } from "./suiviGps";
import { SpaceContext } from "./space";
import { ToastProvider } from "./toast";
import { useDeconnexion } from "./useDeconnexion";
import "../admin/admin.css";
import "./resp-crise.css";
import "./pro.css";
import "./pages/pro-pages.css";
import "./pages/operations.css";
import "./pages/orsec.css";
import "./pages/consultation.css";
import "./space.css";
import "./pages/designations.css";

export default function ProLayout() {
  return (
    <RequireAuth>
      <ProGate />
    </RequireAuth>
  );
}

function ProGate() {
  const { user } = useAuth();
  // Compte sans rôle (D9) : pas d'espace avant sa désignation (ni menu, ni cloche : le serveur refuserait tout), sauf
  // le directeur désigné pour le prochain semestre (OC-10) : il prépare son équipe et la fiche de son module.
  if (user && isSansRole(user) && !prepare(user)) return <Navigate to={COMPTE_EN_ATTENTE_PATH} replace />;
  // La population a son propre espace ; l'espace pro est réservé aux intervenants et aux autorités.
  if (!user || isPopulation(user)) return <Navigate to={ACCESS_DENIED_PATH} replace />;
  return (
    <ToastProvider>
      <ProShell user={user} />
    </ToastProvider>
  );
}

function ProShell({ user }: { user: User }) {
  const { pathname } = useLocation();
  const { updateUser } = useAuth();
  const deconnecter = useDeconnexion();
  const { tc, t: tp } = useI18n();
  // Semestre et mode démonstration : sous-section « Horloge (démo) ».
  const cycle = useEtatCycle(user).data;
  const admin = user.role_code === "admin";

  // OC-10 : à la bascule du semestre, le serveur change les rôles. Une session déjà ouverte relit son profil (retour
  // sur la fenêtre, toutes les 30 s, nouveau semestre connu) ; les gardes redirigent alors d'elles-mêmes (page
  // d'attente pour un directeur remplacé, espace du rôle pour un directeur prévu entré en fonction).
  const semestre = cycle?.en_cours.id;
  const semestreVu = useRef(semestre);
  useEffect(() => {
    let vivant = true;
    const relire = () => {
      if (document.visibilityState === "hidden") return;
      authApi.me().then(
        (moi) => {
          if (vivant && JSON.stringify(moi) !== JSON.stringify(user)) updateUser(moi);
        },
        () => undefined, // Sans réseau ou session expirée : rien à faire ici (l'API gère la déconnexion).
      );
    };
    if (semestre !== undefined && semestre !== semestreVu.current) {
      semestreVu.current = semestre;
      relire();
    }
    const minuteur = window.setInterval(relire, 30_000);
    window.addEventListener("focus", relire);
    return () => {
      vivant = false;
      window.clearInterval(minuteur);
      window.removeEventListener("focus", relire);
    };
  }, [user, updateUser, semestre]);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  const rattachement = [user.module_numero ? tp("s3.module", { n: user.module_numero }) : null, user.territoire_nom ? tc(user.territoire_nom) : null]
    .filter(Boolean)
    .join(" · ");

  return (
    <SpaceContext.Provider value={admin ? "ad" : "rc"}>
    <AppShell
      variant={admin ? "admin" : "crisis"}
      homePath="/pro"
      storageKey={admin ? "cadm-admin-sidebar-collapsed" : "cadm-resp-sidebar-collapsed"}
      navGroupKey={admin ? "admin.shellGroup" : undefined}
      navGroupLabel={admin ? undefined : rattachement || user.role_groupe}
      roleLabel={tc(user.role_libelle)}
      // L2 : le représentant en cours du wali ou du président de l'APC le voit sur tout l'espace.
      banner={
        <>
          <BandeauDelegation user={user} />
          <BandeauSuivi user={user} />
        </>
      }
      navItems={navigationFor(user).map((e) =>
        e.type === "item"
          ? {
              to: e.item.path ? `/pro/${e.item.path}` : "/pro",
              label: tc(navLabelOf(e.item, user)),
              end: e.item.path === "",
              badge: <MenuBadge path={e.item.path} user={user} />,
              children: sousSectionsDe(e.item, user, !!cycle?.mode_demo)?.map((child) => ({ to: `/pro/${child.path}`, label: tc(child.label) })),
            }
          : {
              to: `/pro/groupe-${e.groupe.cle}`,
              label: tc(e.groupe.label),
              // Groupe fermé : ses compteurs restent visibles sur la ligne du groupe.
              badge: (
                <>
                  {e.items.map((i) => (
                    <MenuBadge key={i.path} path={i.path} user={user} />
                  ))}
                </>
              ),
              children: e.items.map((i) => ({ to: `/pro/${i.path}`, label: tc(navLabelOf(i, user)), badge: <MenuBadge path={i.path} user={user} /> })),
            },
      )}
      controls={
        <>
          <span className="app-user" title={user.email}>
            <strong>{user.nom_complet}</strong>
            <span>{rattachement || user.role_groupe}</span>
          </span>
          <Link to="/pro/profil" className="app-avatar" aria-label={tp("des.prof.title")} title={tp("des.prof.title")}>
            {user.nom_complet.split(/\s+/).slice(0, 2).map((m) => m.charAt(0).toUpperCase()).join("")}
          </Link>
          {/* Le compte sans rôle (directeur désigné d'avance) ne lit pas encore les notifications (403). */}
          {!isSansRole(user) && <NotificationBell user={user} />}
        </>
      }
      authenticated
      onSignOut={deconnecter}
    />
    </SpaceContext.Provider>
  );
}
