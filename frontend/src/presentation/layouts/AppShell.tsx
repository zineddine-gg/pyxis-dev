import { Fragment, Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import logo from "../assets/Logo CADM.png";
import AssistantPage from "../pages/citizen/AssistantPage";
import LiensLegaux from "../legal/LiensLegaux";
import CadmIaLogo from "../components/CadmIaLogo";
import ConnectionStatus from "../components/ConnectionStatus";
import LanguageToggle from "../components/LanguageToggle";
import ThemeToggle from "../components/ThemeToggle";
import { PageEnChargement, SansReseau } from "../components/aLaDemande";
import { HorsLigneGlobal } from "../pro/HorsLigne";
import { useI18n } from "../../application/i18n";

export type ShellNavItem = {
  to: string;
  /** Clé de traduction, ou libellé déjà traduit (`label`, menus des rôles de la chaîne ORSEC). */
  labelKey?: string;
  label?: string;
  end?: boolean;
  /** Compteur affiché à droite du lien (tâches, demandes en attente…). */
  badge?: ReactNode;
  /** Trait de séparation avant le lien. */
  separatorBefore?: boolean;
  /** Sous-sections : le lien devient un menu déroulant, ouvert quand on est sur l'une de ses pages. */
  children?: ShellNavItem[];
  /** Lien marqué actif sur d'autres pages que la sienne (bouton à onglets, onglet de l'espace du plan). */
  actif?: boolean;
};

/** Menu déroulant de la barre latérale : un bouton qui ouvre ou ferme ses sous-sections. */
function NavGroup({ item, label, onNavigate }: { item: ShellNavItem; label: string; onNavigate: () => void }) {
  const { t } = useI18n();
  const { pathname } = useLocation();
  const children = item.children ?? [];
  const actif = children.some((c) => pathname === c.to || pathname.startsWith(`${c.to}/`));
  const [ouvert, setOuvert] = useState(actif);
  // On ouvre le groupe quand on arrive sur l'une de ses pages (lien direct, accueil…) : ajusté pendant le rendu, au
  // changement de page, plutôt que dans un effet (suite, tâche 11).
  const [actifVu, setActifVu] = useState(actif);
  if (actif !== actifVu) {
    setActifVu(actif);
    if (actif) setOuvert(true);
  }
  const id = `nav-group-${item.to.replace(/\W+/g, "-")}`;
  return (
    <div className={`app-nav__group${ouvert ? " is-open" : ""}${actif ? " is-active" : ""}`}>
      <button type="button" className="app-nav__group-toggle" aria-expanded={ouvert} aria-controls={id} onClick={() => setOuvert((o) => !o)}>
        <span>{label}</span>
        {!ouvert && item.badge}
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
      {ouvert && (
        <div id={id} className="app-nav__sub">
          {children.map((c) => (
            <NavLink key={c.to} to={c.to} end onClick={onNavigate}>
              {c.label ?? t(c.labelKey ?? "")}
              {c.badge}
            </NavLink>
          ))}
        </div>
      )}
    </div>
  );
}

type AppShellProps = {
  /** Route cible du logo. */
  homePath: string;
  /** Clé de persistance de la réduction de la barre latérale. */
  storageKey: string;
  navItems: ShellNavItem[];
  /** Titre affiché au-dessus des liens (espace responsable). */
  navGroupKey?: string;
  /** Titre déjà traduit (rattachement de la personne : module, commune…). */
  navGroupLabel?: string;
  /** Libellé du rôle dans la barre du haut (sinon « Responsable » / « Administrateur »). */
  roleLabel?: string;
  /** Commandes ajoutées dans la barre du haut : personne connectée, cloche des alertes. */
  controls?: ReactNode;
  /** Bandeau au-dessus de chaque page (espace citoyen : avertissement d'une zone interdite, OC-12 C4). */
  banner?: ReactNode;
  variant?: "citizen" | "crisis" | "admin";
  authenticated: boolean;
  onSignOut: () => void;
  /** Ouvre la connexion pour un visiteur non authentifié. */
  onSignIn?: () => void;
  /** Suite 10, tâche 74 : barre fixe en bas de l'écran (espace citoyen, téléphone : « Signaler » et « Appeler le 14 »). */
  barreBas?: ReactNode;
};

/**
 * Coque commune aux deux espaces (citoyen et responsable de crise) :
 * barre flottante, barre latérale escamotable et tiroir mobile.
 */
function AppShell({
  homePath,
  storageKey,
  navItems,
  navGroupKey,
  navGroupLabel,
  roleLabel,
  controls,
  banner,
  variant = "citizen",
  authenticated,
  onSignOut,
  onSignIn,
  barreBas,
}: AppShellProps) {
  const navRef = useRef<HTMLElement>(null);
  const assistantTriggerRef = useRef<HTMLButtonElement>(null);
  const assistantDialogRef = useRef<HTMLDivElement>(null);
  const { pathname } = useLocation();
  const { t } = useI18n();
  const [menuOpen, setMenuOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const assistantLabel = assistantOpen
    ? t("nav.closeAssistant")
    : t("nav.assistant");
  const [scrolled, setScrolled] = useState(false);
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(storageKey) === "1";
    } catch {
      return false;
    }
  });

  const setSidebarCollapsed = (value: boolean) => {
    setCollapsed(value);
    try {
      localStorage.setItem(storageKey, value ? "1" : "0");
    } catch {
      // Ignore storage failures (private mode, etc.).
    }
  };

  /** Ouvre ou ferme la fenêtre de l'assistant. */
  const toggleAssistant = () => {
    setMenuOpen(false);
    setAssistantOpen((open) => !open);
  };

  const closeAssistant = () => setAssistantOpen(false);

  // Verrouille le défilement de la page et piège le focus dans la modale.
  useEffect(() => {
    if (!assistantOpen) return;

    const dialog = assistantDialogRef.current;
    const trigger = assistantTriggerRef.current;
    dialog?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setAssistantOpen(false);
        return;
      }

      if (event.key !== "Tab" || !dialog) return;

      const focusables = Array.from(
        dialog.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
        )
      ).filter((element) => element.getClientRects().length > 0);
      if (focusables.length === 0) return;

      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement;

      if (!active || !dialog.contains(active)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      } else if (event.shiftKey && (active === first || active === dialog)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    };

    const { body } = document;
    const previousOverflow = body.style.overflow;
    const previousPaddingRight = body.style.paddingRight;
    const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;

    body.style.overflow = "hidden";
    if (scrollbarWidth > 0) body.style.paddingRight = `${scrollbarWidth}px`;

    document.addEventListener("keydown", onKeyDown);

    return () => {
      document.removeEventListener("keydown", onKeyDown);
      body.style.overflow = previousOverflow;
      body.style.paddingRight = previousPaddingRight;
      trigger?.focus();
    };
  }, [assistantOpen]);

  useEffect(() => {
    const closeOnHistory = () => {
      setMenuOpen(false);
      setAssistantOpen(false);
    };
    window.addEventListener("popstate", closeOnHistory);
    return () => window.removeEventListener("popstate", closeOnHistory);
  }, []);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const active = navRef.current?.querySelector<HTMLElement>("a.active");
    active?.scrollIntoView({ block: "nearest" });
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };

    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  return (
    <div
      className={`app-layout${collapsed ? " is-collapsed" : ""}${
        variant === "crisis"
          ? " app-layout--resp"
          : variant === "admin"
            ? " app-layout--admin"
            : ""
      }`}
    >
      <header className={`app-topbar${scrolled ? " is-scrolled" : ""}`}>
        <div className="app-topbar__start">
          <NavLink to={homePath} className="app-brand" onClick={() => setMenuOpen(false)}>
            <img src={logo} alt="" />
            <span>CADM</span>
          </NavLink>

          <button
            type="button"
            className="app-menu-toggle"
            aria-label={menuOpen ? t("nav.closeMenu") : t("nav.openMenu")}
            aria-expanded={menuOpen}
            aria-controls="app-sidebar"
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            )}
          </button>

          {variant !== "citizen" && (
            <span className="app-topbar__role">
              {roleLabel ?? t(variant === "admin" ? "admin.topbarRole" : "resp.topbarRole")}
            </span>
          )}

          <button
            type="button"
            className="app-sidebar-toggle"
            aria-label={collapsed ? t("nav.showSidebar") : t("nav.hideSidebar")}
            aria-expanded={!collapsed}
            aria-controls="app-sidebar"
            onClick={() => setSidebarCollapsed(!collapsed)}
          >
            {collapsed ? (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="3" y="4" width="18" height="16" rx="2" />
                <path d="M9 4v16" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="3" y="4" width="18" height="16" rx="2" />
                <path d="m14 9-3 3 3 3" />
              </svg>
            )}
          </button>
        </div>

        <div className="app-topbar__end">
          {controls}
          <ConnectionStatus />

          <button
            type="button"
            ref={assistantTriggerRef}
            className={`app-assistant-link${assistantOpen ? " is-active" : ""}`}
            aria-label={assistantLabel}
            title={assistantLabel}
            aria-haspopup="dialog"
            aria-expanded={assistantOpen}
            aria-controls="assistant-dialog"
            onClick={toggleAssistant}
          >
            <CadmIaLogo compact size={22} />
            <span className="app-control-label">{t("nav.assistantShort")}</span>
          </button>

          <LanguageToggle />
          <ThemeToggle />
        </div>
      </header>

      <aside
        id="app-sidebar"
        className={`app-sidebar${menuOpen ? " is-open" : ""}`}
      >
        <nav className="app-nav" ref={navRef} aria-label={t("nav.main")}>
          {(navGroupLabel || navGroupKey) && (
            <p className="app-nav__title app-nav__title--first">
              {navGroupLabel ?? t(navGroupKey ?? "")}
            </p>
          )}

          {navItems.map((item) => (
            <Fragment key={item.to}>
              {item.separatorBefore && <span className="app-nav__sep" aria-hidden="true" />}
              {item.children?.length ? (
                <NavGroup item={item} label={item.label ?? t(item.labelKey ?? "")} onNavigate={() => setMenuOpen(false)} />
              ) : item.actif ? (
                // Bouton à onglets sur une autre page de son groupe : allumé ET annoncé comme la page en cours.
                <Link to={item.to} className="active" aria-current="page" onClick={() => setMenuOpen(false)}>
                  {item.label ?? t(item.labelKey ?? "")}
                  {item.badge}
                </Link>
              ) : (
                <NavLink to={item.to} end={item.end} onClick={() => setMenuOpen(false)}>
                  {item.label ?? t(item.labelKey ?? "")}
                  {item.badge}
                </NavLink>
              )}
            </Fragment>
          ))}
        </nav>

        {(authenticated || onSignIn) && (
          <div className="app-sidebar__foot">
            {authenticated ? (
              <button
                type="button"
                className="app-sidebar__logout"
                onClick={onSignOut}
              >
                {t("nav.logout")}
              </button>
            ) : (
              <button
                type="button"
                className="app-sidebar__login"
                onClick={onSignIn}
              >
                {t("nav.login")}
              </button>
            )}
          </div>
        )}
      </aside>

      {menuOpen && (
        <button
          type="button"
          className="app-sidebar__backdrop"
          aria-label={t("nav.closeMenu")}
          onClick={() => setMenuOpen(false)}
        />
      )}

      <div className="app-main">
        {banner}
        {/* Suite 12, tâche 95 : hors ligne de tous les comptes (données gardées, envois en attente). */}
        <HorsLigneGlobal />
        {/* Suite 11, tâche 89a : une page d'un autre espace se charge ici sans effacer le menu. */}
        <SansReseau>
          <Suspense fallback={<PageEnChargement />}>
            <Outlet />
          </Suspense>
        </SansReseau>
        {/* Tâche 61 : pages légales en bas de chaque écran des espaces citoyen, professionnel et administrateur. */}
        <LiensLegaux />
      </div>
      {barreBas}

      {/* Assistant IA : fenêtre modale commune aux trois espaces. */}
      <div
        className="assistant-popup"
        hidden={!assistantOpen}
        onMouseDown={(event) => {
          if (event.target === event.currentTarget) closeAssistant();
        }}
      >
        <div
          id="assistant-dialog"
          className="assistant-popup__dialog"
          role="dialog"
          aria-modal="true"
          aria-label={t("nav.assistant")}
          ref={assistantDialogRef}
          tabIndex={-1}
        >
          <AssistantPage onClose={closeAssistant} />
        </div>
      </div>
    </div>
  );
}

export default AppShell;
