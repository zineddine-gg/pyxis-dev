// Fenêtre d'alerte affichée quand un plan ORSEC touche la personne (plan déclenché sur sa commune,
// appel d'un agent, demande de déclenchement…). Elle reste à l'écran jusqu'à ce qu'on la ferme.

import { useEffect, useRef } from "react";
import { useI18n } from "../../application/i18n";
import { texteNotification, type Notification } from "../../domain/orsec";

export default function UrgentAlert({
  notification,
  onSee,
  onAck,
}: {
  notification: Notification;
  onSee: () => void;
  onAck: () => void;
}) {
  const { t, lang } = useI18n();
  const main = useRef<HTMLButtonElement>(null);
  const exercice = notification.message.startsWith("[EXERCICE]");

  useEffect(() => {
    main.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onAck();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onAck]);

  return (
    <div className="urgent-alert" role="alertdialog" aria-modal="true" aria-labelledby="urgent-alert-title" aria-describedby="urgent-alert-text">
      <div className={`urgent-alert__card${exercice ? " is-exercice" : ""}`}>
        <span className="urgent-alert__icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M7 18v-6a5 5 0 0 1 10 0v6" />
            <path d="M5 21a1 1 0 0 1-1-1v-1a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v1a1 1 0 0 1-1 1z" />
            <path d="M12 2v2M4.2 5.2l1.4 1.4M19.8 5.2l-1.4 1.4" />
          </svg>
        </span>
        <h2 id="urgent-alert-title">{t(`alerte.titre.${notification.evenement}`)}</h2>
        <p id="urgent-alert-text">{texteNotification(notification, lang)}</p>
        <div className="urgent-alert__actions">
          {/* Suite 10 (lot A, P2) : en crise, l'action utile est de voir les consignes ; elle passe en premier. */}
          <button ref={main} type="button" className="urgent-alert__primary" onClick={onSee}>
            {t("alerte.voir")}
          </button>
          <button type="button" className="urgent-alert__secondary" onClick={onAck}>
            {t("alerte.compris")}
          </button>
        </div>
      </div>
    </div>
  );
}
