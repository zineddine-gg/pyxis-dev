// Espaces professionnel et administrateur : la coque du front de l'équipe (AppShell « responsable » ou
// « administrateur »), avec le menu propre au rôle (OC-04), la personne connectée et la cloche des alertes.
// Allègement du 17/12 : hors plan, le menu du rôle (boutons simples et boutons à onglets, voir menu.ts) ; dans l'espace
// d'un plan actif (/pro/plan-actif/…), le menu devient les onglets du plan et « Sortir du plan ». Le bandeau des plans
// actifs (« Entrer ») est en haut de chaque page de l'autorité, du PCF et du PCO d'un module mobilisé.

import { useEffect, useRef } from "react";
import { Link, Navigate, useLocation } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { intervalleSelonFlux, useFluxOuvert } from "../../application/live";
import { authApi } from "../../data/authApi";
import { useEtatCycle } from "../../application/designations";
import { useI18n } from "../../application/i18n";
import { ACCESS_DENIED_PATH, COMPTE_EN_ATTENTE_PATH } from "../../config";
import { isPopulation, isSansRole, prepare, type User } from "../../domain/auth";
import { libellePlan } from "../../application/libelles";
import NotificationBell from "../components/NotificationBell";
import AppShell from "../layouts/AppShell";
import { RequireAuth } from "../layouts/guards";
import { MenuBadge } from "./badges";
import { navigationFor, navLabelOf, sousSectionsDe } from "./menu";
import { cheminEspace, ongletsEspace, vuesEspace } from "./espacePlan";
import { ChiffreOnglet } from "./badgesEspace";
import { BandeauPlansActifs, EspacePlanProvider } from "./espacePlanContexte";
import { useEspacePlan } from "./espacePlanEtat";
import { OngletsGroupe } from "./ongletsGroupe";
import { BandeauDelegation } from "./delegation";
import { BandeauSuivi } from "./suiviGps";
import { SpaceContext } from "./space";
import { ToastProvider } from "./toast";
import { ConfirmerProvider } from "./confirmer";
import { useDeconnexion } from "./useDeconnexion";
import { prechargerEspaces } from "../espaces/charger";
import "../admin/admin.css";
import "./resp-crise.css";
import "./pro.css";
import "./pages/pro-pages.css";
import "./pages/operations.css";
import "./pages/orsec.css";
import "./pages/consultation.css";
import "./space.css";
import "./pages/designations.css";
import "./espacePlan.css";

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
      {/* Suite 11, tâche 89b : les « Êtes-vous sûr ? » dans une fenêtre traduite. */}
      <ConfirmerProvider>
        <EspacePlanProvider user={user}>
          <ProShell user={user} />
        </EspacePlanProvider>
      </ConfirmerProvider>
    </ToastProvider>
  );
}

function ProShell({ user }: { user: User }) {
  const { pathname } = useLocation();
  const { updateUser } = useAuth();
  const deconnecter = useDeconnexion();
  const { tc, t: tp, lang } = useI18n();
  const { espace, demandesEnAttente } = useEspacePlan();
  // Semestre et mode démonstration : sous-section « Horloge (démo) ».
  const cycle = useEtatCycle(user).data;
  const admin = user.role_code === "admin";
  // Suite 11, tâche 89a : hors ligne (BF22), les autres pages et les cartes de l'espace sont chargées en arrière-plan,
  // une fois l'écran affiché, pour que le service worker les garde.
  useEffect(() => prechargerEspaces(admin ? ["admin", "cartePro"] : ["cartePro", "carteOutils", "miniCarte"]), [admin]);

  // OC-10 : à la bascule du semestre, le serveur change les rôles. Une session déjà ouverte relit son profil (retour
  // sur la fenêtre, toutes les 30 s, nouveau semestre connu) ; les gardes redirigent alors d'elles-mêmes (page
  // d'attente pour un directeur remplacé, espace du rôle pour un directeur prévu entré en fonction).
  const semestre = cycle?.en_cours.id;
  const semestreVu = useRef(semestre);
  // Suite 11, tâche 87 : flux en temps réel ouvert, profil relu toutes les 60 secondes au lieu de 30.
  const intervalleProfil = intervalleSelonFlux(30_000, useFluxOuvert());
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
    const minuteur = window.setInterval(relire, intervalleProfil);
    window.addEventListener("focus", relire);
    return () => {
      vivant = false;
      window.clearInterval(minuteur);
      window.removeEventListener("focus", relire);
    };
  }, [user, updateUser, semestre, intervalleProfil]);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  // Espace d'un plan actif : le menu devient les onglets du plan, puis « Sortir du plan ».
  const dansLEspace = /^\/pro\/plan-actif\/(\d+)/.exec(pathname);
  const planCourant = dansLEspace ? espace.find((p) => p.id === Number(dansLEspace[1])) : undefined;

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
      navGroupLabel={admin ? undefined : planCourant ? libellePlan(tp, lang, { ...planCourant, territoire: { ...planCourant.territoire, nom: tc(planCourant.territoire.nom) } }) : rattachement || tc(user.role_groupe)}
      roleLabel={tc(user.role_libelle)}
      // L2 : le représentant en cours du wali ou du président de l'APC le voit sur tout l'espace.
      banner={
        <>
          <BandeauDelegation user={user} />
          <BandeauSuivi user={user} />
          <BandeauPlansActifs />
          <OngletsGroupe user={user} />
        </>
      }
      navItems={
        dansLEspace
          ? [
              ...(planCourant
                ? ongletsEspace(user, planCourant).map((o) => ({
                    to: cheminEspace(planCourant.id, o),
                    label: tp(`ep.onglet.${o}`),
                    // Suite 11, tâche 88 : somme des chiffres des vues de l'onglet.
                    badge: <ChiffreOnglet vues={vuesEspace(user, planCourant, o)} plan={planCourant} user={user} />,
                  }))
                : []),
              { to: "/pro", label: tp("ep.sortir"), end: true, separatorBefore: !!planCourant },
            ]
          : navigationFor(user, { demandesEnAttente: demandesEnAttente > 0 }).map((e) =>
              e.type === "item"
                ? {
                    to: e.item.path ? `/pro/${e.item.path}` : "/pro",
                    label: tc(navLabelOf(e.item, user)),
                    end: e.item.path === "",
                    badge: <MenuBadge path={e.item.path} user={user} />,
                    children: sousSectionsDe(e.item, user, !!cycle?.mode_demo)?.map((child) => ({ to: `/pro/${child.path}`, label: tc(child.label) })),
                  }
                : {
                    // Bouton à onglets : il ouvre la première page du groupe ; les autres sont des onglets au-dessus de
                    // la page (OngletsGroupe). Il reste allumé sur chacune d'elles.
                    to: `/pro/${e.items[0].path}`,
                    label: tp(e.groupe.libelle),
                    actif: e.items.some((i) => pathname === `/pro/${i.path}` || pathname.startsWith(`/pro/${i.path}/`)),
                    badge: (
                      <>
                        {e.items.map((i) => (
                          <MenuBadge key={i.path} path={i.path} user={user} />
                        ))}
                      </>
                    ),
                  },
            )
      }
      controls={
        <>
          <span className="app-user" title={user.email}>
            <strong>{user.nom_complet}</strong>
            <span>{rattachement || tc(user.role_groupe)}</span>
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
