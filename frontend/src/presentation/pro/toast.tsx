// Confirmations brèves affichées en bas de l'écran après une action.
// Suite 10, tâche 73 (revue IHM, P1) : une erreur RESTE affichée jusqu'à ce qu'on la ferme (en crise, un envoi raté ne
// doit pas passer inaperçu) et elle est annoncée tout de suite (role="alert") ; une confirmation reste 6 secondes.
// Suite 11, tâche 87 (décision du chef de projet, point 11) : au plus 3 erreurs affichées ; les plus anciennes se
// replient en « + N », qu'on peut déplier ou toutes fermer.

import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";
import { useI18n } from "../../application/i18n";
import { ToastContext } from "./useToast";

type Toast = { id: number; text: string; tone: "ok" | "error" };

const DUREE_CONFIRMATION_MS = 6000;
const ERREURS_AFFICHEES = 3;

export function ToastProvider({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [deplie, setDeplie] = useState(false);
  const next = useRef(0);

  const fermer = useCallback((id: number) => setToasts((current) => current.filter((x) => x.id !== id)), []);

  const push = useCallback(
    (text: string, tone: Toast["tone"] = "ok") => {
      const id = ++next.current;
      setToasts((current) => [...current, { id, text, tone }]);
      if (tone === "ok") window.setTimeout(() => fermer(id), DUREE_CONFIRMATION_MS);
    },
    [fermer],
  );

  const value = useMemo(() => ({ notify: (text: string) => push(text), fail: (text: string) => push(text, "error") }), [push]);
  const erreurs = toasts.filter((x) => x.tone === "error");
  const repliees = deplie ? 0 : Math.max(0, erreurs.length - ERREURS_AFFICHEES);
  const visibles = erreurs.slice(repliees);
  const toutFermer = () => {
    setToasts((current) => current.filter((x) => x.tone !== "error"));
    setDeplie(false);
  };
  const confirmations = toasts.filter((x) => x.tone === "ok");

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pro-toasts">
        <div role="alert">
          {erreurs.length > ERREURS_AFFICHEES && (
            <div className="pro-toast is-error pro-toast--plus">
              {repliees > 0 ? t(repliees > 1 ? "s11.toast.plus.plus" : "s11.toast.plus.un", { n: repliees }) : t("s11.toast.toutes", { n: erreurs.length })}
              <button type="button" className="pro-toast__lien" onClick={() => setDeplie(!deplie)}>
                {t(deplie ? "s11.toast.replier" : "s11.toast.voir")}
              </button>
              <button type="button" className="pro-toast__lien" onClick={toutFermer}>
                {t("s11.toast.toutFermer")}
              </button>
            </div>
          )}
          {visibles.map((x) => (
            <div key={x.id} className="pro-toast is-error">
              <span aria-hidden="true">!</span> {x.text}
              <button type="button" className="pro-toast__fermer" onClick={() => fermer(x.id)} aria-label={t("toast.fermer")}>
                ×
              </button>
            </div>
          ))}
        </div>
        <div role="status" aria-live="polite">
          {confirmations.map((x) => (
            <div key={x.id} className="pro-toast">
              <span aria-hidden="true">✓</span> {x.text}
            </div>
          ))}
        </div>
      </div>
    </ToastContext.Provider>
  );
}
