import { Link, useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { LOGIN_PATH } from "../../../config";
import { homePathFor } from "../../../domain/auth";
import "./AccessDeniedPage.css";
import LiensLegaux from "../../legal/LiensLegaux";

export default function AccessDeniedPage() {
  const { t, tc } = useI18n();
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <main className="denied">
      <div className="denied__mark" aria-hidden="true">
        <svg viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
          <rect x="16" y="28" width="32" height="24" rx="6" />
          <path d="M23 28v-6a9 9 0 0 1 18 0v6" />
          <path d="M32 38v6" />
        </svg>
      </div>
      <h1>{t("denied.title")}</h1>
      <p>{t("denied.lead", { role: user ? tc(user.role_libelle) : t("denied.visitor") })}</p>
      <div className="denied__actions">
        <Link className="denied__btn is-primary" to={user ? homePathFor(user) : "/"}>
          {t("denied.home")}
        </Link>
        <button
          type="button"
          className="denied__btn"
          onClick={() => {
            logout();
            navigate(LOGIN_PATH);
          }}
        >
          {t("denied.switch")}
        </button>
      </div>
      {/* Tâche 61 : pages légales en bas de l'écran. */}
      <LiensLegaux />
    </main>
  );
}
