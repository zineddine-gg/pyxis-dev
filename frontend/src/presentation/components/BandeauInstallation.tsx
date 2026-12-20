// Suite 12, tâche 91 : petit bandeau « Installer l'appli » en bas de l'écran, en français ou en arabe.
// Montré seulement quand l'installation est possible et pas encore faite ; « Plus tard » le ferme pour de bon sur ce
// téléphone (le navigateur garde aussi « Installer l'application » dans son menu).

import { useEffect, useState } from "react";
import { useI18n } from "../../application/i18n";
import {
  abonner,
  bandeauFerme,
  fermerBandeau,
  installer,
  modeInstallation,
  type ModeInstallation,
} from "../../application/installation";
import "./BandeauInstallation.css";

const lire = (): ModeInstallation => (bandeauFerme() ? null : modeInstallation());

export function BandeauInstallation() {
  const { t } = useI18n();
  const [mode, setMode] = useState<ModeInstallation>(lire);

  useEffect(() => abonner(() => setMode(lire())), []);

  if (!mode) return null;
  return (
    <aside className="bandeau-installation" role="region" aria-label={t("s12.pwa.region")}>
      <img src="/icons/cadm-192.png" alt="" width={36} height={36} />
      <p>
        <strong>{t("s12.pwa.titre")}</strong>
        <span>{t(mode === "android" ? "s12.pwa.android" : "s12.pwa.iphone")}</span>
      </p>
      <div className="bandeau-installation__actions">
        {mode === "android" && (
          <button type="button" className="bandeau-installation__installer" onClick={() => void installer()}>
            {t("s12.pwa.installer")}
          </button>
        )}
        <button type="button" className="bandeau-installation__plus-tard" onClick={fermerBandeau}>
          {t(mode === "android" ? "s12.pwa.plusTard" : "s12.pwa.compris")}
        </button>
      </div>
    </aside>
  );
}
