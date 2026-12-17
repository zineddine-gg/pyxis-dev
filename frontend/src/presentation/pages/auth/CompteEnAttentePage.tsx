// Sprint 6 (D9) : page d'un compte créé sans rôle par l'administrateur. La personne se connecte, voit son compte
// et ses numéros (son seul accès au serveur : GET /api/auth/me), et attend sa désignation (directeur, suppléant ou
// agent d'un module). Toutes les adresses des espaces de rôle la ramènent ici. Écran léger, comme « accès refusé ».
// OC-10 : une désignation prévue pour le prochain semestre s'affiche ici ; le directeur désigné d'avance prépare déjà
// son équipe et la fiche de son module (droits de préparation). Ses derniers messages non lus s'affichent aussi : celui
// qui perd son rôle à la bascule de semestre y lit pourquoi.

import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { authApi } from "../../../data/authApi";
import { notificationsApi } from "../../../data/orsecApi";
import { texteNotification, type Notification } from "../../../domain/orsec";
import { RESP_LOGIN_PATH } from "../../../config";
import { homePathFor, isSansRole, prepare } from "../../../domain/auth";
import { jjmmaaaa } from "../../../domain/designations";
import { formatNumero } from "../../../domain/numeros";
import { libelleDesignation, libellePeriode } from "../../pro/designationsLibelles";
import "./AccessDeniedPage.css";
import LiensLegaux from "../../legal/LiensLegaux";

export default function CompteEnAttentePage() {
  const i18n = useI18n();
  const { t, tc } = i18n;
  const { user, status, logout, updateUser } = useAuth();
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  // Profil reçu à la connexion (sans la désignation) : on le complète une fois par GET /api/auth/me.
  const incomplet = !!user && user.designation_prochaine === undefined;
  useEffect(() => {
    if (incomplet) void authApi.me().then(updateUser, () => undefined);
  }, [incomplet, updateUser]);
  const [messages, setMessages] = useState<Notification[]>([]);
  const userId = user?.id ?? null;
  useEffect(() => {
    if (userId === null) return;
    void notificationsApi.list(true).then((liste) => setMessages(liste.slice(0, 3)), () => undefined);
  }, [userId]);

  async function lu(id: number) {
    setMessages((liste) => liste.filter((n) => n.id !== id));
    await notificationsApi.markRead(id).catch(() => undefined);
  }

  if (status === "loading") return null;
  if (!user) return <Navigate to={RESP_LOGIN_PATH} replace />;
  // Désigné entre-temps : direction l'écran de son rôle.
  if (!isSansRole(user)) return <Navigate to={homePathFor(user)} replace />;

  const numeros = [user.telephone_fixe, user.telephone, user.telephone2].filter(Boolean).map(formatNumero);
  const lieu = user.territoire_nom ? tc(user.territoire_nom) : "";
  const prevue = user.designation_prochaine ?? null;

  async function verifier() {
    setPending(true);
    setMessage(null);
    try {
      const moi = await authApi.me();
      updateUser(moi);
      if (isSansRole(moi) && !moi.designation_prochaine) setMessage(t("pending.still"));
    } catch (err) {
      setMessage(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="denied denied--attente">
      <div className="denied__mark" aria-hidden="true">
        <svg viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="32" cy="22" r="10" />
          <path d="M14 54c2-10 9-16 18-16s16 6 18 16" />
          <path d="M46 14l4 4 8-8" />
        </svg>
      </div>
      <h1>{t("pending.title")}</h1>
      <p>{t("pending.lead")}</p>
      <p>
        <strong>{lieu ? t("pending.who", { nom: user.nom_complet, lieu }) : user.nom_complet}</strong>
        {numeros.length > 0 && (
          <>
            <br />
            {t("pending.numbers")} <bdi dir="ltr">{numeros.join(" · ")}</bdi>
            <br />
            {t("pending.fix")}
          </>
        )}
      </p>
      {prevue && (
        <p role="status">
          <strong>
            {t("pending.designe", {
              libelle: libelleDesignation(i18n, prevue),
              periode: libellePeriode(i18n, prevue.periode),
              date: jjmmaaaa(prevue.periode.debut),
            })}
          </strong>
          {prepare(user) && (
            <>
              <br />
              {t("pending.designe.dir")}
            </>
          )}
        </p>
      )}
      {prevue && prepare(user) && (
        <div className="denied__actions">
          <Link className="denied__btn is-primary" to="/pro/equipe">
            {t("pending.preparer")}
          </Link>
          <Link className="denied__btn" to="/pro/fiche">
            {t("pending.fiche")}
          </Link>
        </div>
      )}
      {messages.length > 0 && (
        <section className="denied__messages" aria-label={t("pending.messages")}>
          <h2>{t("pending.messages")}</h2>
          {messages.map((n) => (
            <p key={n.id}>
              {texteNotification(n, i18n.lang)}{" "}
              <button type="button" className="denied__btn" onClick={() => void lu(n.id)}>
                {t("pending.lu")}
              </button>
            </p>
          ))}
        </section>
      )}
      {message && <p role="status">{message}</p>}
      <div className="denied__actions">
        <button type="button" className="denied__btn is-primary" onClick={() => void verifier()} disabled={pending}>
          {pending ? t("pending.checking") : t("pending.check")}
        </button>
        <button
          type="button"
          className="denied__btn"
          onClick={() => {
            logout();
            navigate(RESP_LOGIN_PATH);
          }}
        >
          {t("pending.logout")}
        </button>
      </div>
      {/* Tâche 61 : pages légales en bas de l'écran. */}
      <LiensLegaux />
    </main>
  );
}
