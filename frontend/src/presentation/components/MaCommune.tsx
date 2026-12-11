// Accueil du citoyen : sa commune de résidence. Quand un plan ORSEC y est déclenché, il reçoit la sirène,
// la fenêtre d'alerte et les consignes (notification CONSIGNES envoyée par l'API).

import { useState } from "react";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { useTerritoires } from "../../application/orsec";
import { profilActions } from "../../application/profil";
import { errorMessage } from "../../application/useAsync";
import "./SituationBanner.css";

export default function MaCommune() {
  const { t } = useI18n();
  const { user, updateUser } = useAuth();
  const communes = useTerritoires("commune");
  const [editing, setEditing] = useState(false);
  const [choice, setChoice] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  if (!user || user.role_code !== "citoyen") return null;

  const current = user.territoire_niveau === "commune" ? user.territoire_nom : null;

  async function save() {
    if (!choice) return;
    setPending(true);
    setMessage(null);
    try {
      const updated = await profilActions.choisirCommune(Number(choice));
      updateUser(updated);
      setEditing(false);
      setMessage(t("commune.saved", { commune: updated.territoire_nom ?? "" }));
    } catch (err) {
      setMessage(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className={`commune-strip${current ? " is-on" : ""}`} aria-label={t("commune.title")}>
      <span className="commune-strip__icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
          <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
      </span>
      <div className="commune-strip__text">
        <strong>{t("commune.title")}</strong>
        <span>{current && !editing ? t("commune.on", { commune: current }) : t("commune.off")}</span>
        {message && <span className="commune-strip__msg" role="status">{message}</span>}
      </div>
      {current && !editing ? (
        <button
          type="button"
          className="commune-strip__btn"
          onClick={() => {
            setChoice(user.territoire_id ? String(user.territoire_id) : "");
            setEditing(true);
          }}
        >
          {t("commune.change")}
        </button>
      ) : (
        <div className="commune-strip__form">
          <select value={choice} onChange={(e) => setChoice(e.target.value)} aria-label={t("commune.placeholder")}>
            <option value="">{t("commune.placeholder")}</option>
            {communes.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nom}
                {c.parent_nom ? ` — ${c.parent_nom}` : ""}
              </option>
            ))}
          </select>
          <button type="button" className="commune-strip__btn is-primary" disabled={!choice || pending} onClick={() => void save()}>
            {t("commune.save")}
          </button>
          {current && (
            <button type="button" className="commune-strip__btn" onClick={() => setEditing(false)}>
              {t("commune.cancel")}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
