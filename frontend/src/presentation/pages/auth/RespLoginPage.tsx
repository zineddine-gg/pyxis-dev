import { Link } from "react-router";
import { useI18n } from "../../../application/i18n";
import { FORGOT_PASSWORD_PATH, LOGIN_PATH } from "../../../config";
import { isPopulation } from "../../../domain/auth";
import AuthLayout from "./AuthLayout";
import DemoAccounts from "./DemoAccounts";
import { useLoginForm } from "./useLoginForm";

/** Connexion dédiée à l'espace professionnel : agents, PCO, PCF, président de l'APC, wali, ministre. */
function RespLoginPage() {
  const { t } = useI18n();
  const form = useLoginForm((user) => !isPopulation(user) && user.role_code !== "admin", t("auth.noAccessResp"));

  return (
    <AuthLayout variant="crisis" leaving={form.leaving}>
      <header className="auth-card-head auth-card-head--resp">
        <span className="auth-kicker">{t("resp.login.kicker")}</span>
        <h1>{t("resp.login.title")}</h1>
        <p>{t("resp.login.lead")}</p>
      </header>

      <form className="auth-form" onSubmit={form.handleSubmit}>
        {form.error && (
          <p className="auth-alert" role="alert">
            {form.error}
          </p>
        )}

        <div className="auth-field">
          <label htmlFor="resp-email">{t("resp.login.email")}</label>
          <input
            id="resp-email"
            type="email"
            required
            autoComplete="username"
            placeholder={t("resp.login.emailPlaceholder")}
            value={form.email}
            onChange={(event) => form.setEmail(event.target.value)}
          />
        </div>

        <div className="auth-field">
          <label htmlFor="resp-password">{t("resp.login.password")}</label>
          <input
            id="resp-password"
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
            <span>{t("resp.login.remember")}</span>
          </label>
          <Link className="auth-link" to={FORGOT_PASSWORD_PATH}>
            {t("resp.login.forgot")}
          </Link>
        </div>

        <button type="submit" className="auth-submit" disabled={form.pending}>
          {form.pending ? t("auth.wait") : t("resp.login.submit")}
        </button>

        <p className="auth-notice">{t("resp.login.notice")}</p>
      </form>

      <p className="auth-switch">
        {t("resp.login.switch")} <Link to={LOGIN_PATH}>{t("resp.login.citizenLink")}</Link>
      </p>

      <DemoAccounts space="crisis" onPick={form.pick} />
    </AuthLayout>
  );
}

export default RespLoginPage;
