// Cloche de l'en-tête : compteur des notifications non lues, liste, « marquer comme lu ».
// Une nouvelle notification de plan (plan déclenché sur sa commune, appel, demande…) déclenche une sirène,
// une fenêtre d'alerte et, si la personne l'a autorisé, une notification de l'appareil.
// Un clic sur une notification de plan ouvre directement l'écran de décision.

import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useI18n } from "../../application/i18n";
import { targetOf, useNotifications } from "../../application/notifications";
import { alertePreferences, notificationsAppareil } from "../../application/profil";
import type { User } from "../../domain/auth";
import { EVENEMENTS_BIP, EVENEMENTS_SIRENE, texteNotification, type Notification } from "../../domain/orsec";
import { playChime, playSiren, unlockAudio, unlockAudioOnFirstGesture } from "../alertSound";
import UrgentAlert from "./UrgentAlert";
import "./NotificationBell.css";

type Translate = (key: string, vars?: Record<string, string | number>) => string;

function ago(iso: string, t: Translate): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (minutes < 1) return t("notif.now");
  if (minutes < 60) return t("notif.minutes", { n: minutes });
  const hours = Math.round(minutes / 60);
  return hours < 24 ? t("notif.hours", { n: hours }) : t("notif.days", { n: Math.round(hours / 24) });
}

export default function NotificationBell({ user }: { user: User }) {
  const navigate = useNavigate();
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const [alerte, setAlerte] = useState<Notification | null>(null);
  const [son, setSon] = useState(alertePreferences.sonActive);
  const [appareil, setAppareil] = useState(notificationsAppareil.autorisees);
  const ref = useRef<HTMLDivElement>(null);

  const ouvrir = useCallback(
    (notification: Notification) => {
      const target = targetOf(notification, user);
      if (target) navigate(target);
    },
    [navigate, user],
  );

  const onNew = useCallback(
    (fresh: Notification[]) => {
      const urgentes = fresh.filter((n) => EVENEMENTS_SIRENE.includes(n.evenement));
      const bips = fresh.filter((n) => EVENEMENTS_BIP.includes(n.evenement));
      if (alertePreferences.sonActive()) {
        if (urgentes.length) playSiren();
        else if (bips.length) playChime();
      }
      // Plan déclenché avec une évacuation : les deux avis arrivent ensemble, l'ordre d'évacuer s'affiche.
      if (urgentes.length) setAlerte(urgentes.find((n) => n.evenement === "EVACUATION_CITOYENS") ?? urgentes[0]);
      if (notificationsAppareil.autorisees()) {
        for (const n of [...urgentes, ...bips].slice(0, 3)) {
          const urgent = EVENEMENTS_SIRENE.includes(n.evenement);
          try {
            const system = new window.Notification(urgent ? t(`alerte.titre.${n.evenement}`) : "CADM", {
              body: texteNotification(n, lang),
              tag: `cadm-${n.id}`,
              requireInteraction: urgent,
            });
            system.onclick = () => {
              window.focus();
              ouvrir(n);
              system.close();
            };
          } catch {
            // Certains navigateurs mobiles exigent un service worker : la fenêtre d'alerte suffit.
          }
        }
      }
    },
    [ouvrir, t, lang],
  );

  const { count, items, load, markRead, markAllRead } = useNotifications(user, onNew);

  useEffect(() => unlockAudioOnFirstGesture(), []);

  useEffect(() => {
    if (!open) return;
    void load();
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !ref.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open, load]);

  async function openNotification(notification: Notification) {
    await markRead(notification);
    setOpen(false);
    ouvrir(notification);
  }

  function toggleSon() {
    const next = !son;
    alertePreferences.setSonActive(next);
    setSon(next);
    if (next) {
      unlockAudio();
      playChime();
    }
  }

  async function activerAppareil() {
    unlockAudio();
    setAppareil(await notificationsAppareil.demander());
  }

  return (
    <div className="notif" ref={ref}>
      <button
        type="button"
        className={`notif__btn${count ? " has-unread" : ""}`}
        aria-label={count ? `${count} · ${t("notif.title")}` : t("notif.title")}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
          <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        {count > 0 && <span className="notif__count">{count > 99 ? "99+" : count}</span>}
      </button>

      {open && (
        <div className="notif__panel" role="dialog" aria-label={t("notif.title")}>
          <header className="notif__head">
            <strong>{t("notif.title")}</strong>
            {count > 0 && (
              <button type="button" className="notif__all" onClick={() => void markAllRead()}>
                {t("notif.allRead")}
              </button>
            )}
          </header>
          {items.length === 0 ? (
            <p className="notif__empty">{t("notif.empty")}</p>
          ) : (
            <ul className="notif__list">
              {items.map((n) => (
                <li key={n.id}>
                  <button type="button" className={`notif__item${n.lu_le ? "" : " is-unread"}`} onClick={() => void openNotification(n)}>
                    <span className={`notif__dot ev-${n.evenement.toLowerCase()}`} aria-hidden="true" />
                    <span className="notif__text">
                      <span className="notif__msg">{texteNotification(n, lang)}</span>
                      <span className="notif__when">{ago(n.cree_le, t)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <footer className="notif__settings">
            <button type="button" className={`notif__setting${son ? " is-on" : ""}`} role="switch" aria-checked={son} onClick={toggleSon}>
              <span>{t("alerte.son")}</span>
              <strong>{son ? t("alerte.sonOn") : t("alerte.sonOff")}</strong>
            </button>
            {notificationsAppareil.disponibles() && (
              <button
                type="button"
                className={`notif__setting${appareil ? " is-on" : ""}`}
                onClick={() => void activerAppareil()}
                disabled={appareil || notificationsAppareil.refusees()}
              >
                <span>{t("alerte.appareil")}</span>
                <strong>
                  {appareil ? t("alerte.appareilOk") : notificationsAppareil.refusees() ? t("alerte.appareilRefuse") : t("alerte.appareilActiver")}
                </strong>
              </button>
            )}
            {son && (
              <button type="button" className="notif__test" onClick={() => playSiren(1.5)}>
                {t("alerte.tester")}
              </button>
            )}
          </footer>
        </div>
      )}

      {alerte && (
        <UrgentAlert
          notification={alerte}
          onSee={() => {
            void markRead(alerte);
            setAlerte(null);
            ouvrir(alerte);
          }}
          onAck={() => {
            void markRead(alerte);
            setAlerte(null);
          }}
        />
      )}
    </div>
  );
}
