import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { Circle, CircleMarker, MapContainer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import CouchesOns from "../components/CouchesOns";
import FondDeCarte from "../components/FondDeCarte";
import { DomEvent } from "leaflet";
import "leaflet/dist/leaflet.css";
import { type Coords } from "../../domain/geo";
import { type Gravite } from "../../domain/signalement";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { btn, useSpace } from "./space";

/* ------------------------------------------------------------------ */
/* Icônes                                                              */
/* ------------------------------------------------------------------ */

const ICON_PATHS: Record<string, ReactNode> = {
  dashboard: (
    <>
      <rect x="3" y="3" width="7" height="9" rx="1" />
      <rect x="14" y="3" width="7" height="5" rx="1" />
      <rect x="14" y="12" width="7" height="9" rx="1" />
      <rect x="3" y="16" width="7" height="5" rx="1" />
    </>
  ),
  siren: (
    <>
      <path d="M7 18v-6a5 5 0 0 1 10 0v6" />
      <path d="M5 21a1 1 0 0 1-1-1v-1a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v1a1 1 0 0 1-1 1z" />
      <path d="M12 2v2M4.2 5.2l1.4 1.4M19.8 5.2l-1.4 1.4" />
    </>
  ),
  truck: (
    <>
      <path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2" />
      <path d="M15 18H9" />
      <path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.62L18.3 9.38a1 1 0 0 0-.78-.38H14" />
      <circle cx="17" cy="18" r="2" />
      <circle cx="7" cy="18" r="2" />
    </>
  ),
  users: (
    <>
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
    </>
  ),
  map: (
    <>
      <path d="M14.1 4.6 9.9 2.4a2 2 0 0 0-1.8 0L3.6 4.7A1 1 0 0 0 3 5.6v14.2a1 1 0 0 0 1.4.9l3.7-1.9a2 2 0 0 1 1.8 0l4.2 2.2a2 2 0 0 0 1.8 0l4.5-2.3a1 1 0 0 0 .6-.9V3.6a1 1 0 0 0-1.4-.9l-3.7 1.9a2 2 0 0 1-1.8 0z" />
      <path d="M15 5.8v15M9 3.2v15" />
    </>
  ),
  journal: (
    <>
      <path d="M12 7v14" />
      <path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z" />
    </>
  ),
  plus: (
    <>
      <circle cx="12" cy="12" r="10" />
      <path d="M8 12h8M12 8v8" />
    </>
  ),
  medical: (
    <>
      <path d="M11 2a2 2 0 0 0-2 2v5H4a2 2 0 0 0-2 2v2a2 2 0 0 0 2 2h5v5a2 2 0 0 0 2 2h2a2 2 0 0 0 2-2v-5h5a2 2 0 0 0 2-2v-2a2 2 0 0 0-2-2h-5V4a2 2 0 0 0-2-2z" />
    </>
  ),
  hospital: (
    <>
      <path d="M12 6v4M14 14h-4M14 18h-4M14 8h-4" />
      <path d="M18 12h2a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2h2" />
      <path d="M18 22V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v18" />
    </>
  ),
  ambulance: (
    <>
      <path d="M10 10H6M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2M8 8v4" />
      <path d="M19 18h2a1 1 0 0 0 1-1v-3.28a1 1 0 0 0-.68-.95l-1.9-.64a1 1 0 0 1-.66-.71l-.6-2.36A2 2 0 0 0 16.2 7H14" />
      <path d="M15 18H9" />
      <circle cx="17" cy="18" r="2" />
      <circle cx="7" cy="18" r="2" />
    </>
  ),
  road: (
    <>
      <path d="M4 22 8 2M20 22 16 2M12 4v3M12 11v3M12 18v3" />
    </>
  ),
  barrier: (
    <>
      <rect width="20" height="8" x="2" y="7" rx="1" />
      <path d="M6 7v-3M18 7V4M6 15v6M18 15v6M7 7l5 8M12 7l5 8" />
    </>
  ),
  evacuation: (
    <>
      <path d="M13 4h3a2 2 0 0 1 2 2v14" />
      <path d="M2 20h3M13 20h9M10 12v.01" />
      <path d="M13 4.56v16.01a.5.5 0 0 1-.61.49l-6.39-1.6A2 2 0 0 1 5 17.5V5.56a2 2 0 0 1 1.52-1.94l4-1A2 2 0 0 1 13 4.56z" />
    </>
  ),
  shield: (
    <>
      <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="8" />
      <path d="m21 21-4.3-4.3" />
    </>
  ),
  inbox: (
    <>
      <path d="M22 12h-6l-2 3h-4l-2-3H2" />
      <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
    </>
  ),
  layers: (
    <>
      <path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z" />
      <path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65M22 12.65l-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65" />
    </>
  ),
  target: (
    <>
      <circle cx="12" cy="12" r="10" />
      <circle cx="12" cy="12" r="6" />
      <circle cx="12" cy="12" r="2" />
    </>
  ),
  megaphone: (
    <>
      <path d="m3 11 18-5v12L3 14v-3z" />
      <path d="M11.6 16.8a3 3 0 1 1-5.8-1.6" />
    </>
  ),
  bot: (
    <>
      <rect width="16" height="12" x="4" y="8" rx="2" />
      <path d="M12 8V5M8 4h8M9 13h.01M15 13h.01M9 16h6" />
    </>
  ),
  home: (
    <>
      <path d="m3 9.5 9-7 9 7" />
      <path d="M5.5 9.5V21h13V9.5" />
      <path d="M10 21v-6h4v6" />
    </>
  ),
  water: (
    <>
      <path d="M2 6c.6.5 1.2 1 2.5 1C7 7 7 5 9.5 5c2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1" />
      <path d="M2 12c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1" />
      <path d="M2 18c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1" />
    </>
  ),
  sprout: (
    <>
      <path d="M7 20h10M10 20c5.5-2.5.8-6.4 3-10" />
      <path d="M9.5 9.4c1.1.8 1.8 2.2 2.3 3.7-2 .4-3.5.4-4.8-.3-1.2-.6-2.3-1.9-3-4.2 2.8-.5 4.4 0 5.5.8z" />
      <path d="M14.1 6a7 7 0 0 0-1.1 4c1.9-.1 3.3-.6 4.3-1.4 1-1 1.6-2.3 1.7-4.6-2.7.1-4 1-4.9 2z" />
    </>
  ),
  list: (
    <>
      <path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" />
    </>
  ),
  key: (
    <>
      <path d="m15.5 7.5 2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4M21 2l-9.6 9.6" />
      <circle cx="7.5" cy="15.5" r="5.5" />
    </>
  ),
  building: (
    <>
      <rect width="16" height="20" x="4" y="2" rx="2" />
      <path d="M9 22v-4h6v4M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01" />
    </>
  ),
  person: (
    <>
      <circle cx="12" cy="8" r="5" />
      <path d="M20 21a8 8 0 0 0-16 0" />
    </>
  ),
  camera: (
    <>
      <path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" />
      <circle cx="12" cy="13.5" r="3.5" />
    </>
  ),
  pin: (
    <>
      <path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z" />
      <circle cx="12" cy="9.5" r="2.5" />
    </>
  ),
  bell: (
    <>
      <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
      <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
    </>
  ),
  check: (
    <>
      <path d="M20 6 9 17l-5-5" />
    </>
  ),
  phone: (
    <>
      <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z" />
    </>
  ),
  table: (
    <>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <path d="M3 9h18M3 15h18M9 3v18" />
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </>
  ),
  flame: (
    <>
      <path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.07-2.14-.22-4.05 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.15.43-2.29 1-3a2.5 2.5 0 0 0 2.5 2.5z" />
    </>
  ),
};

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICON_PATHS[name] ?? ICON_PATHS.dashboard}
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Mise en page                                                        */
/* ------------------------------------------------------------------ */

export function PageHead({
  eyebrow,
  title,
  lead,
  leadPlus,
  actions,
}: {
  eyebrow?: string;
  title: string;
  /** Une phrase courte (12 mots au plus) : ce qu'on fait sur l'écran. */
  lead?: string;
  /** Explication plus longue, repliée sous « À quoi sert cet écran ? ». */
  leadPlus?: ReactNode;
  actions?: ReactNode;
}) {
  const space = useSpace();
  const { user } = useAuth();
  const { tc } = useI18n();
  // Bandeau photo du front de l'équipe. Le rôle est déjà dans le menu et sur l'accueil : dans l'espace
  // responsable, on ne le répète plus sur chaque page (seul un surtitre donné par la page s'affiche).
  const surtitre = eyebrow ?? (space === "ad" && user ? tc(user.role_libelle) : undefined);
  return (
    <section className={space === "ad" ? "ad-hero" : "rc-hero rc-hero--compact"}>
      <div className={`${space}-hero__text`}>
        {surtitre && <p className={`${space}-eyebrow`}>{surtitre}</p>}
        <h1>{title}</h1>
        {lead && <p className={`${space}-hero__lead`}>{lead}</p>}
        {leadPlus && (
          <details className={`pro-plus pro-plus--hero ${space}-hero__lead`}>
            <summary>{tc("À quoi sert cet écran ?")}</summary>
            {leadPlus}
          </details>
        )}
      </div>
      {actions && <div className={`${space}-hero__aside`}>{actions}</div>}
    </section>
  );
}

export function Panel({
  title,
  action,
  children,
  className = "",
  flush = false,
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  flush?: boolean;
}) {
  const space = useSpace();
  return (
    <section className={`${space}-card${flush ? " is-flush" : ""} ${className}`.trim()}>
      {(title || action) && (
        <header className={`${space}-card__head`}>
          {title && <h2 className={`${space}-card__title`}>{title}</h2>}
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export type Tone = "danger" | "warning" | "success" | "info" | "neutral" | "dark" | "role";

export function Kpi({
  label,
  value,
  sub,
  tone = "neutral",
  onClick,
}: {
  label: string;
  value: ReactNode;
  sub?: string;
  tone?: Tone;
  onClick?: () => void;
}) {
  const content = (
    <>
      <span>{label}</span>
      <strong>{value}</strong>
      {sub && <small>{sub}</small>}
    </>
  );
  if (onClick) {
    return (
      <button type="button" className={`rc-situation-stat tone-${tone}`} onClick={onClick}>
        {content}
      </button>
    );
  }
  return <div className={`rc-situation-stat tone-${tone}`}>{content}</div>;
}

export function KpiRow({ children }: { children: ReactNode }) {
  return <div className="rc-situation-stats">{children}</div>;
}

// Couleurs des pastilles du front de l'équipe.
const RC_TONE: Record<Tone, string> = {
  danger: "critical",
  warning: "high",
  info: "medium",
  success: "resolved",
  neutral: "standby",
  dark: "standby",
  role: "active",
};
const AD_TONE: Record<Tone, string> = {
  danger: "red",
  warning: "amber",
  info: "blue",
  success: "green",
  neutral: "slate",
  dark: "slate",
  role: "violet",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  const space = useSpace();
  const variant = space === "ad" ? AD_TONE[tone] : RC_TONE[tone];
  return <span className={`${space}-badge ${space}-badge--${variant}`}>{children}</span>;
}

function graviteTone(g: Gravite): Tone {
  return g === 4 ? "danger" : g === 3 ? "warning" : g === 2 ? "info" : "neutral";
}

export function GraviteBadge({ g }: { g: Gravite }) {
  const { t } = useI18n();
  return <Badge tone={graviteTone(g)}>{t(`dom.gravite.${g}`)}</Badge>;
}

/** Choisit une couleur de badge à partir d'un libellé de statut. */
function statusTone(statut: string): Tone {
  const s = statut.toLowerCase();
  if (/(non vérifié|en attente|proposée|à valider|alertée|tendu|alternée)/.test(s)) return "warning";
  if (/(coupée|saturé|critique|urgente|échec|à évacuer|recherche|décédé|indisponible)/.test(s)) return "danger";
  if (/(engagé|en cours|sur place|en route|en mission|validée|actif|en transport|planifiée)/.test(s)) return "info";
  if (/(disponible|terminée|maîtris|rouverte|confirmé|évacuée|admis|diffusée|retrouvé|normal|clôturé)/.test(s)) return "success";
  if (/(rejeté|refusée|levé|désactivé|repos)/.test(s)) return "neutral";
  return "neutral";
}

export function StatusBadge({ statut }: { statut: string }) {
  return <Badge tone={statusTone(statut)}>{statut}</Badge>;
}

/** Filtres en onglets (rc-tabs / ad-tabs du front de l'équipe). */
export function Chips<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: T; label: string; count?: number }[];
  value: T;
  onChange: (value: T) => void;
  label: string;
}) {
  const space = useSpace();
  return (
    <div className={`${space}-tabs`} role="group" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className={`${space}-tab${option.value === value ? " is-active" : ""}`}
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
          {option.count !== undefined && <span className="pro-chip__count">{option.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Meter({ value, max, tone, label }: { value: number; max: number; tone?: Tone; label?: string }) {
  const pct = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  const auto: Tone = pct >= 90 ? "danger" : pct >= 70 ? "warning" : "success";
  return (
    <div className={`pro-meter tone-${tone ?? auto}`} role="img" aria-label={label ?? `${pct} %`}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  const space = useSpace();
  return <p className={`${space}-empty`}>{children}</p>;
}

/** Suite 10, tâche 73 (revue IHM, P1) : un champ qui ne contient que des boutons de choix (Chips : gravité, motif…) ne
 *  doit pas choisir la première option quand on touche son libellé ou son aide (comportement d'un <label> en HTML). Le
 *  clic sur le texte du libellé est alors sans effet ; les boutons gardent leur nom (aria-label du groupe). */
function clicLibelleSansEffet(e: MouseEvent<HTMLLabelElement>) {
  const cible = e.target as HTMLElement;
  if (cible.closest("button, a, input, select, textarea")) return;
  if (!e.currentTarget.querySelector("input, select, textarea")) e.preventDefault();
}

export function Field({ label, children, hint, wide = false }: { label: string; children: ReactNode; hint?: string; wide?: boolean }) {
  const space = useSpace();
  return (
    <label className={`${space}-field${wide ? " is-wide" : ""}`} onClick={clicLibelleSansEffet}>
      <span className={`${space}-field__label`}>{label}</span>
      {children}
      {hint && <span className={`${space}-field__hint`}>{hint}</span>}
    </label>
  );
}

/** Suite 10, tâche 73 (revue IHM, P1) : pourquoi un bouton est indisponible, écrit SOUS le bouton (une infobulle ne
 *  se voit pas au doigt). Rien si `texte` est vide. */
export function RaisonBouton({ texte }: { texte?: string | null }) {
  if (!texte) return null;
  return (
    <p className="pro-raison-bouton" role="note">
      {texte}
    </p>
  );
}

export function Dl({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="rc-facts">
      {items.map(([term, desc]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{desc}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Panneau latéral de détail (tiroir rc-drawer du front de l'équipe ; plein écran sur téléphone). */
export function Drawer({ title, onClose, children, footer, large = false }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; large?: boolean }) {
  const { t } = useI18n();
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <div className="rc-drawer-layer">
      <div className="rc-drawer__backdrop" onClick={onClose} aria-hidden="true" />
      {/* Suite 11, tâche 84 : `large` pour la fenêtre en étapes (carte et résumé côte à côte). */}
      <aside className={`rc-drawer${large ? " rc-drawer--large" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="rc-drawer__head">
          <div className="rc-drawer__heading">
            <h2>{title}</h2>
          </div>
          <button type="button" className="rc-drawer__close" aria-label={t("s3.close")} onClick={onClose}>
            ×
          </button>
        </header>
        <div className="rc-drawer__body">{children}</div>
        {footer && <footer className="rc-drawer__foot">{footer}</footer>}
      </aside>
    </div>
  );
}

export function Stepper({ steps, current }: { steps: string[]; current: string }) {
  const index = steps.indexOf(current);
  return (
    <ol className="pro-stepper">
      {steps.map((step, i) => (
        <li key={step} className={i < index ? "is-done" : i === index ? "is-current" : ""}>
          <span className="pro-stepper__dot">{i < index ? "✓" : i + 1}</span>
          <span className="pro-stepper__label">{step}</span>
        </li>
      ))}
    </ol>
  );
}

export function Sparkline({ values, vigilance, alerte }: { values: number[]; vigilance: number; alerte: number }) {
  const w = 160;
  const h = 48;
  const max = Math.max(...values, alerte) * 1.08;
  const min = Math.min(...values, 0);
  const y = (v: number) => h - ((v - min) / (max - min)) * h;
  const step = w / (values.length - 1);
  const d = values.map((v, i) => `${i === 0 ? "M" : "L"}${(i * step).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
    <svg className="pro-spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label="Évolution du niveau sur les 8 dernières mesures">
      <line x1="0" x2={w} y1={y(alerte)} y2={y(alerte)} className="pro-spark__alert" />
      <line x1="0" x2={w} y1={y(vigilance)} y2={y(vigilance)} className="pro-spark__vig" />
      <path d={d} className="pro-spark__line" />
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Carte                                                               */
/* ------------------------------------------------------------------ */

/** Suite 10, tâche 71 (revue IHM : fenêtres de la carte « petites, pas claires, trop chargées ») : ce que montre la
 *  fiche ouverte par un appui sur un point ou une zone. Sans fiche, elle reprend `label` et `sub`. */
export type FicheCarte = {
  /** État en clair (« Hors de contrôle », « Phase d'urgence »), avec son ton : texte ET couleur. */
  etat?: { texte: string; tone: Tone };
  /** Deux faits au plus, en phrases courtes. */
  faits?: string[];
  /** Libellé du bouton qui ouvre l'objet (`onClick`) ; défaut : « Ouvrir ». */
  action?: string;
};

export type MapPoint = {
  id: string;
  pos: Coords;
  color: string;
  label: string;
  sub?: string;
  size?: number;
  onClick?: () => void;
  fiche?: FicheCarte;
  /** Clic qui choisit l'objet (formulaire) : `onClick` tout de suite, sans fiche. */
  direct?: boolean;
};

export type MapZone = {
  id: string;
  pos: Coords;
  radius: number;
  color: string;
  label: string;
  sub?: string;
  /** Trait plein (zones à risque) au lieu du pointillé (territoires en alerte). */
  solid?: boolean;
  onClick?: () => void;
  fiche?: FicheCarte;
  direct?: boolean;
};

/** Fiche de la carte : un titre en clair, l'état, deux faits, un seul bouton. Elle s'ouvre DANS la carte au premier
 *  appui (au doigt comme à la souris) ; on ne quitte la carte qu'avec son bouton. */
function FicheCarteVue({ objet, onClose }: { objet: MapPoint | MapZone; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const faits = objet.fiche?.faits ?? (objet.sub ? [objet.sub] : []);
  return (
    <div className="pro-map-fiche" role="dialog" aria-label={objet.label}>
      <button type="button" className="pro-map-fiche__fermer" onClick={onClose} aria-label={t("carte.fermer")}>
        ×
      </button>
      <strong className="pro-map-fiche__titre">{objet.label}</strong>
      {objet.fiche?.etat && <Badge tone={objet.fiche.etat.tone}>{objet.fiche.etat.texte}</Badge>}
      {faits.slice(0, 2).map((f) => (
        <p key={f} className="pro-map-fiche__fait">
          {f}
        </p>
      ))}
      {objet.onClick && (
        <button type="button" className={btn(space, "primary", true)} onClick={objet.onClick}>
          {objet.fiche?.action ?? t("carte.ouvrir")}
        </button>
      )}
    </div>
  );
}

/** Clic sur le fond de la carte : ferme la fiche ouverte. */
function FermerFiche({ onFermer }: { onFermer: () => void }) {
  useMapEvents({ click: onFermer });
  return null;
}

/** Clic sur la carte : renvoie la position (placement du centre d'une zone). */
function PickHandler({ onPick }: { onPick: (pos: Coords) => void }) {
  useMapEvents({ click: (e) => onPick([Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5))]) });
  return null;
}

/** Recadre la carte quand les données arrivent ou que leur nombre change.
 *  Un point qui se déplace (suivi en direct) ne recadre pas : le zoom choisi par l'utilisateur est gardé. */
function FitBounds({ bounds }: { bounds: Coords[] }) {
  const map = useMap();
  const dernierNombre = useRef(-1);
  const key = JSON.stringify(bounds);
  useEffect(() => {
    const coords = JSON.parse(key) as Coords[];
    if (coords.length === dernierNombre.current) return;
    dernierNombre.current = coords.length;
    if (coords.length > 1) map.fitBounds(coords, { padding: [28, 28], maxZoom: 13 });
    else if (coords.length === 1) map.setView(coords[0], 13);
  }, [map, key]);
  return null;
}

export function ProMap({
  points,
  zones = [],
  height = 360,
  center = [36.62, 4.93],
  zoom = 10,
  fit = false,
  onPick,
}: {
  points: MapPoint[];
  zones?: MapZone[];
  height?: number;
  center?: Coords;
  zoom?: number;
  /** Cadrer sur l'ensemble des zones et des points. */
  fit?: boolean;
  onPick?: (pos: Coords) => void;
}) {
  // Objet dont la fiche est ouverte (un seul à la fois). Un clic sur la carte elle-même la ferme.
  const [choisi, setChoisi] = useState<string | null>(null);
  const objet = [...points, ...zones].find((o) => o.id === choisi) ?? null;
  const appui = (o: MapPoint | MapZone) => (o.direct && o.onClick ? o.onClick() : setChoisi(o.id));
  return (
    <div className="pro-map" style={{ height }}>
      {objet && <FicheCarteVue objet={objet} onClose={() => setChoisi(null)} />}
      <MapContainer center={center} zoom={zoom} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
        <FermerFiche onFermer={() => setChoisi(null)} />
        {fit && <FitBounds bounds={[...zones.map((z) => z.pos), ...points.map((p) => p.pos)]} />}
        {onPick && <PickHandler onPick={onPick} />}
        <FondDeCarte />
        <CouchesOns />
        {zones.map((zone) => (
          <Circle
            key={zone.id}
            center={zone.pos}
            radius={zone.radius}
            pathOptions={{
              color: zone.color,
              fillColor: zone.color,
              fillOpacity: zone.solid ? 0.22 : 0.15,
              weight: zone.solid ? 2 : 1.5,
              dashArray: zone.solid ? undefined : "4 4",
            }}
            // Suite 10 (revue IHM) : un appui ouvre la fiche dans la carte, au lieu de quitter la carte. Avec `onPick`
            // (placer un centre), le clic sert à la carte : pas de fiche.
            eventHandlers={onPick ? undefined : { click: (e) => { DomEvent.stopPropagation(e); appui(zone); } }}
          >
            {/* Survol (souris) : le nom seul. Le détail est dans la fiche. */}
            <Tooltip>{zone.label}</Tooltip>
          </Circle>
        ))}
        {points.map((point) => (
          <CircleMarker
            key={point.id}
            center={point.pos}
            radius={point.size ?? 8}
            pathOptions={{ color: "#fff", weight: 2, fillColor: point.color, fillOpacity: 0.95 }}
            eventHandlers={onPick ? undefined : { click: (e) => { DomEvent.stopPropagation(e); appui(point); } }}
          >
            <Tooltip direction="top" offset={[0, -6]}>
              {point.label}
            </Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}

export function Legend({ items }: { items: { color: string; label: string }[] }) {
  return (
    <ul className="pro-legend">
      {items.map((item) => (
        <li key={item.label}>
          <i style={{ background: item.color }} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}
