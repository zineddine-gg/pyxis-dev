// Confirmations brèves affichées en bas de l'écran après une action.

import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";
import { ToastContext } from "./useToast";

type Toast = { id: number; text: string; tone: "ok" | "error" };

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(0);

  const push = useCallback((text: string, tone: Toast["tone"] = "ok") => {
    const id = ++next.current;
    setToasts((current) => [...current, { id, text, tone }]);
    window.setTimeout(() => setToasts((current) => current.filter((t) => t.id !== id)), 4000);
  }, []);

  const value = useMemo(() => ({ notify: (text: string) => push(text), fail: (text: string) => push(text, "error") }), [push]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pro-toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={t.tone === "error" ? "pro-toast is-error" : "pro-toast"}>
            <span aria-hidden="true">{t.tone === "error" ? "!" : "✓"}</span> {t.text}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
