import type { ReactNode } from "react";

/** Suite 10 (lot B, P1) : l'erreur d'une action s'affiche dans le pied, au-dessus des boutons, et non hors écran. */
export function avecErreurPied(err: string | null, actions: ReactNode) {
  if (!err && !actions) return undefined;
  return (
    <>
      {err && (
        <p className="pro-banner tone-danger is-compact" role="alert">
          {err}
        </p>
      )}
      {actions}
    </>
  );
}
