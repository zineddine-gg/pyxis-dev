import { Link, useLocation } from "react-router";
import { useI18n } from "../../../application/i18n";
import { FORGOT_PASSWORD_PATH } from "../../../config";
import AuthLayout from "./AuthLayout";
import DemoAccounts from "./DemoAccounts";
import { useLoginForm } from "./useLoginForm";

function LoginPage() {
  const location = useLocation();
  const { t } = useI18n();
  const form = useLoginForm();

  return (
    <AuthLayout leaving={form.leaving}>
      <header className="auth-card-head">
        <h1>{t("login.title")}</h1>
        <p>{t("login.lead")}</p>
      </header>

      {/* Suite 10, tâche 74 : arrivée depuis « Signaler » sans compte. On dit pourquoi, et le 14 reste à un appui. */}
      {(location.state as { from?: string } | null)?.from === "/signaler" && (
        <p className="auth-signaler" role="note">
          {t("login10.signaler")}{" "}
          <a href="tel:14">{t("cit.appeler14")}</a>
        </p>
      )}

      <form className="auth-form" onSubmit={form.handleSubmit}>
        {form.error && (
          <p className="auth-alert" role="alert">
            {form.error}
          </p>
        )}

        <div className="auth-field">
          <label htmlFor="login-email">{t("login.email")}</label>
          <input
            id="login-email"
            type="email"
            required
            autoComplete="email"
            placeholder={t("login.emailPlaceholder")}
            value={form.email}
            onChange={(e) => form.setEmail(e.target.value)}
          />
        </div>

        <div className="auth-field">
          <label htmlFor="login-password">{t("login.password")}</label>
          <input
            id="login-password"
            type="password"
            required
            minLength={6}
            autoComplete="current-password"
            placeholder="••••••••"
            value={form.password}
            onChange={(e) => form.setPassword(e.target.value)}
          />
        </div>

        <div className="auth-row">
          <label className="auth-check">
            <input type="checkbox" checked={form.remember} onChange={(e) => form.setRemember(e.target.checked)} />
            <span>{t("login.remember")}</span>
          </label>
          <Link className="auth-link" to={FORGOT_PASSWORD_PATH}>
            {t("login.forgot")}
          </Link>
        </div>

        <button type="submit" className="auth-submit" disabled={form.pending}>
          {form.pending ? t("auth.wait") : t("login.submit")}
        </button>
      </form>

      <p className="auth-switch">
        {t("login.switch")}{" "}
        <Link to="/register" state={location.state}>
          {t("login.create")}
        </Link>
      </p>

      {/* Tous les comptes : un wali, un PCO ou l'administrateur se connectent aussi ici et arrivent dans leur espace. */}
      <DemoAccounts onPick={form.pick} />
    </AuthLayout>
  );
}

export default LoginPage;
