// Logo de l'assistant « CADM IA » : carré aux couleurs de la plateforme, « CADM » au-dessus d'une pastille « IA ».
// La version compacte (avatars, petits boutons) ne garde que « IA » et une étincelle, lisibles à petite taille.

import "./CadmIaLogo.css";

export default function CadmIaLogo({
  size = 40,
  compact = false,
  className = "",
  decorative = true,
}: {
  size?: number;
  compact?: boolean;
  className?: string;
  /** Décoratif par défaut (le nom « CADM IA » est écrit à côté) ; sinon lu par les lecteurs d'écran. */
  decorative?: boolean;
}) {
  return (
    <svg
      className={`cadm-ia-logo${compact ? " cadm-ia-logo--compact" : ""} ${className}`.trim()}
      width={size}
      height={size}
      viewBox="0 0 64 64"
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": "CADM IA" })}
    >
      <rect className="cadm-ia-logo__bg" x="2" y="2" width="60" height="60" rx="17" />
      {compact ? (
        <>
          <text className="cadm-ia-logo__big" x="29" y="44" textAnchor="middle">IA</text>
          {/* Étincelle à quatre branches : l'intelligence artificielle de la plateforme */}
          <path className="cadm-ia-logo__spark" d="M50 9 L52.2 15.8 L59 18 L52.2 20.2 L50 27 L47.8 20.2 L41 18 L47.8 15.8 Z" />
        </>
      ) : (
        <>
          <text className="cadm-ia-logo__cadm" x="31" y="31" textAnchor="middle">CADM</text>
          <rect className="cadm-ia-logo__pill" x="15" y="36" width="34" height="18" rx="9" />
          <text className="cadm-ia-logo__ia" x="32" y="49.5" textAnchor="middle">IA</text>
          <path className="cadm-ia-logo__spark" d="M54 5 L55.1 8.9 L59 10 L55.1 11.1 L54 15 L52.9 11.1 L49 10 L52.9 8.9 Z" />
        </>
      )}
    </svg>
  );
}
