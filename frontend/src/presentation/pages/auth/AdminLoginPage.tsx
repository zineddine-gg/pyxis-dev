import { Link } from "react-router";
import { useI18n } from "../../../application/i18n";
import { FORGOT_PASSWORD_PATH, LOGIN_PATH } from "../../../config";
import AuthLayout from "./AuthLayout";
import DemoAccounts from "./DemoAccounts";
import { useLoginForm } from "./useLoginForm";

/** Connexion dédiée à l'espace administrateur : refusée à tout autre rôle. */
function AdminLoginPage() {
  const { t } = useI18n();
  const form = useLoginForm((user) => user.role_code === "admin", t("auth.noAccessAdmin"));

  return (
    <AuthLayout variant="admin" leaving={form.leaving}>
      <header className="auth-card-head auth-card-head--resp">
        <span className="auth-kicker">{t("admin.login.kicker")}</span>
        <h1>{t("admin.login.title")}</h1>
        <p>{t("admin.login.lead")}</p>
      </header>

      <form className="auth-form" onSubmit={form.handleSubmit}>
        {form.error && (
          <p className="auth-alert" role="alert">
            {form.error}
          </p>
        )}

        <div className="auth-field">
          <label htmlFor="admin-email">{t("admin.login.email")}</label>
          <input
            id="admin-email"
            type="email"
            required
            autoComplete="username"
            placeholder="prenom.nom@cadm.dz"
            value={form.email}
            onChange={(event) => form.setEmail(event.target.value)}
          />
        </div>

        <div className="auth-field">
          <label htmlFor="admin-password">{t("admin.login.password")}</label>
          <input
            id="admin-password"
            type="password"
            required
            minLength={6}
            autoComplete="current-password"
            placeholder="••••••••"
            value={form.password}
            onChange={(event) => form.setPassword(event.target.value)}
          />
        </div>

        <div className="auth-row">
          <label className="auth-check">
            <input type="checkbox" checked={form.remember} onChange={(e) => form.setRemember(e.target.checked)} />
            <span>{t("admin.login.remember")}</span>
          </label>
          <Link className="auth-link" to={FORGOT_PASSWORD_PATH}>
            {t("admin.login.forgot")}
          </Link>
        </div>

        <button type="submit" className="auth-submit" disabled={form.pending}>
          {form.pending ? t("auth.wait") : t("admin.login.submit")}
        </button>

        <p className="auth-notice">{t("admin.login.notice")}</p>
      </form>

      <p className="auth-switch">
        {t("admin.login.switch")} <Link to={LOGIN_PATH}>{t("admin.login.citizenLink")}</Link>
      </p>

      <DemoAccounts space="admin" onPick={form.pick} />
    </AuthLayout>
  );
}

export default AdminLoginPage;
