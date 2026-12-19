import { useState, type ChangeEvent, type ClipboardEvent, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { communeLaPlusProche, useDonneesBejaia } from "../../../application/citizen/content";
import { useTerritoires } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import { homePathFor } from "../../../domain/auth";
import NoticeConfidentialite from "../../components/NoticeConfidentialite";
import AuthLayout from "./AuthLayout";
import "./AuthExtras.css";

// Un numéro algérien fait 10 chiffres : 0 + 5/6/7 + 8 chiffres.
const MAX_PHONE_DIGITS = 10;
const ALGERIAN_PHONE = /^0[567]\d{8}$/;

// Convertit un numéro international collé (+213, 00213, 213 05…) en format local.
function toLocalDigits(raw: string) {
  const digits = raw.replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("213")) return "0" + digits.slice(3);
  if (digits.length === 13 && digits.startsWith("2130")) return "0" + digits.slice(4);
  if (digits.length === 14 && digits.startsWith("00213")) return "0" + digits.slice(5);
  return digits;
}

// Affichage par groupes : 0555 12 34 56 (10 chiffres au maximum).
function formatPhone(digits: string) {
  const d = digits.slice(0, MAX_PHONE_DIGITS);
  return [d.slice(0, 4), d.slice(4, 6), d.slice(6, 8), d.slice(8, 10)].filter(Boolean).join(" ");
}

// Position du curseur après regroupement : on saute les espaces insérés.
function countDigitsBefore(formatted: string, digits: number) {
  let seen = 0;
  for (let i = 0; i < formatted.length; i++) {
    if (/\d/.test(formatted[i])) {
      seen++;
      if (seen === digits) return i + 1;
    }
  }
  return formatted.length;
}

function RegisterPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { t } = useI18n();
  const { register } = useAuth();
  const [form, setForm] = useState({
    name: "",
    email: "",
    phone: "",
    password: "",
    confirm: "",
  });
  const [phoneError, setPhoneError] = useState<string | null>(null);
  // Suite 10, tâche 74 (décision 2) : la commune est obligatoire, choisie dans la liste ou trouvée par la position.
  // Les consignes et l'alerte arrivent quand un plan ORSEC y est déclenché.
  const [communeId, setCommuneId] = useState("");
  const communes = useTerritoires("commune");
  const bejaia = useDonneesBejaia();
  const [gps, setGps] = useState<"attente" | "echec" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [noticeLue, setNoticeLue] = useState(false);
  const [majeur, setMajeur] = useState(false);

  function update(key: keyof typeof form, value: string) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handlePhoneChange(e: ChangeEvent<HTMLInputElement>) {
    // Seuls les chiffres sont retenus, et le numéro est regroupé automatiquement.
    const input = e.target;
    const digitsBefore = input.value.slice(0, input.selectionStart ?? 0).replace(/\D/g, "").length;
    const formatted = formatPhone(input.value.replace(/\D/g, ""));
    setPhoneError(null);
    update("phone", formatted);

    // Le curseur est replacé sur le même chiffre, malgré les espaces ajoutés.
    const caret = countDigitsBefore(formatted, digitsBefore);
    requestAnimationFrame(() => {
      input.setSelectionRange(caret, caret);
    });
  }

  // Un numéro international collé est converti au format local avant l'affichage.
  function handlePhonePaste(e: ClipboardEvent<HTMLInputElement>) {
    const pasted = e.clipboardData.getData("text");
    if (!pasted) return;
    e.preventDefault();
    setPhoneError(null);
    update("phone", formatPhone(toLocalDigits(pasted)));
  }

  // La position ne sert qu'à choisir la commune la plus proche ; elle n'est ni envoyée ni gardée.
  function communeParPosition() {
    if (!navigator.geolocation || !bejaia.data) {
      setGps("echec");
      return;
    }
    setGps("attente");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const proche = bejaia.data ? communeLaPlusProche(bejaia.data, [pos.coords.latitude, pos.coords.longitude]) : null;
        if (proche && communes.data?.some((c) => c.id === proche.id)) {
          setCommuneId(String(proche.id));
          setGps(null);
        } else {
          setGps("echec");
        }
      },
      () => setGps("echec"),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);

    const digits = form.phone.replace(/\D/g, "");
    if (!ALGERIAN_PHONE.test(digits)) {
      setPhoneError(t("register.phoneInvalid"));
      return;
    }
    if (!communeId) {
      setError(t("reg10.communeManque"));
      return;
    }
    if (form.password !== form.confirm) {
      setError(t("register.mismatch"));
      return;
    }
    if (!noticeLue || !majeur) {
      setError(t("s4.reg.cases"));
      return;
    }

    setPending(true);
    try {
      // L'inscription publique crée toujours un compte citoyen (les autres comptes sont créés par l'administrateur).
      const user = await register({
        nom_complet: form.name,
        email: form.email,
        telephone: digits,
        mot_de_passe: form.password,
        role: "citoyen",
        commune_id: communeId ? Number(communeId) : null,
        notice_lue: noticeLue,
        majeur_ou_accord: majeur,
      });
      // Retour à la page demandée (ex. /signaler) si elle avait été bloquée.
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from ?? homePathFor(user), { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <AuthLayout raised>
      <header className="auth-card-head">
        <h1>{t("register.title")}</h1>
        <p>{t("register.lead")}</p>
        <p className="auth-field-hint">{t("reg10.suite")}</p>
      </header>

      <form className="auth-form" onSubmit={handleSubmit}>
        {error && (
          <p className="auth-alert" role="alert">
            {error}
          </p>
        )}

        <div className="auth-field-row">
          <div className="auth-field">
            <label htmlFor="register-name">{t("register.name")}</label>
            <input
              id="register-name"
              type="text"
              required
              autoComplete="name"
              placeholder={t("register.namePlaceholder")}
              value={form.name}
              onChange={(e) => update("name", e.target.value)}
            />
          </div>

          <div className="auth-field">
            <label htmlFor="register-phone">{t("register.phone")}</label>
            <input
              id="register-phone"
              type="tel"
              inputMode="tel"
              required
              autoComplete="tel"
              maxLength={13}
              placeholder={t("register.phonePlaceholder")}
              value={form.phone}
              onChange={handlePhoneChange}
              onPaste={handlePhonePaste}
              aria-describedby={phoneError ? "register-phone-hint" : undefined}
              aria-invalid={phoneError ? true : undefined}
            />
            {phoneError && (
              <p className="auth-field-error" id="register-phone-hint" role="alert">
                {phoneError}
              </p>
            )}
          </div>
        </div>

        <div className="auth-field">
          <label htmlFor="register-email">{t("register.email")}</label>
          <input
            id="register-email"
            type="email"
            required
            autoComplete="email"
            placeholder={t("register.emailPlaceholder")}
            value={form.email}
            onChange={(e) => update("email", e.target.value)}
            aria-describedby="register-email-aide"
          />
          <p className="auth-field-hint" id="register-email-aide">{t("reg10.emailAide")}</p>
        </div>

        <div className="auth-field">
          <label htmlFor="register-commune">{t("reg10.commune")}</label>
          <div className="auth-commune">
            <select id="register-commune" required value={communeId} onChange={(e) => setCommuneId(e.target.value)}>
              <option value="">{communes.data ? t("reg10.communeChoisir") : t("cit.chargement")}</option>
              {communes.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nom}
                  {c.parent_nom ? ` — ${c.parent_nom}` : ""}
                </option>
              ))}
            </select>
            <button type="button" className="auth-gps" onClick={communeParPosition} disabled={gps === "attente"}>
              {gps === "attente" ? t("reg10.gpsAttente") : t("reg10.gps")}
            </button>
          </div>
          {gps === "echec" && (
            <p className="auth-field-hint" role="status">{t("reg10.gpsEchec")}</p>
          )}
        </div>

        <div className="auth-field-row">
          <div className="auth-field">
            <label htmlFor="register-password">{t("register.password")}</label>
            <input
              id="register-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              placeholder="••••••••"
              value={form.password}
              onChange={(e) => update("password", e.target.value)}
            />
          </div>

          <div className="auth-field">
            <label htmlFor="register-confirm">{t("register.confirm")}</label>
            <input
              id="register-confirm"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              placeholder="••••••••"
              value={form.confirm}
              onChange={(e) => update("confirm", e.target.value)}
            />
          </div>
        </div>

        {/* Suite 4, tâche 27 : notice « Confidentialité » et deux cases obligatoires (loi 18-07, art. 7 et 8). Le
            serveur refuse l'inscription sans elles et garde la date de l'accord. */}
        <details className="auth-notice">
          <summary>{t("s4.reg.lire")}</summary>
          <NoticeConfidentialite />
        </details>
        <label className="auth-check">
          <input type="checkbox" required checked={noticeLue} onChange={(e) => setNoticeLue(e.target.checked)} />
          <span>{t("s4.reg.notice")}</span>
        </label>
        <label className="auth-check">
          <input type="checkbox" required checked={majeur} onChange={(e) => setMajeur(e.target.checked)} />
          <span>{t("s4.reg.majeur")}</span>
        </label>

        <button type="submit" className="auth-submit" disabled={pending}>
          {pending ? t("auth.wait") : t("register.submit")}
        </button>
      </form>

      <p className="auth-switch">
        {t("register.switch")}{" "}
        <Link to="/login" state={location.state}>
          {t("register.login")}
        </Link>
      </p>
    </AuthLayout>
  );
}

export default RegisterPage;
