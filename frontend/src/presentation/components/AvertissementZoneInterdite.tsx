// Avertissement du citoyen dans ou près d'une zone interdite (OC-12 C4, D30), en tête de chaque page de l'espace
// citoyen. Rien n'est affiché sans son accord pour partager sa position ; le calcul est fait dans son navigateur et la
// position n'est jamais envoyée. Un avertissement du navigateur part aussi quand la situation change (s'il l'a permis).

import { Link } from "react-router";
import { useAvertissementZones } from "../../application/interdictions";
import { useI18n } from "../../application/i18n";
import { ZONES_INTERDITES_PATH } from "../../config";
import type { ZoneSituee } from "../../domain/interdiction";
import "./SituationBanner.css";
import "./ZonesInterdites.css";

export default function AvertissementZoneInterdite() {
  const { t } = useI18n();
  const titre = (z: ZoneSituee) =>
    z.situation === "dedans" ? t("zi.warn.inside", { zone: z.zone.libelle }) : t("zi.warn.near", { zone: z.zone.libelle, n: z.distance_m });
  const { situees } = useAvertissementZones(
    () => t("zi.warn.notifTitle"),
    (z) => `${titre(z)}. ${t("zi.warn.leave")}`,
  );
  if (situees.length === 0) return null;
  const [premiere, ...autres] = situees;
  return (
    <div className="zi-global">
      <section className="situation-banner is-interdite" role="alert">
        <span className="situation-banner__dot" aria-hidden="true" />
        <div className="situation-banner__text">
          <strong>{titre(premiere)}</strong>
          <span>{t("zi.warn.leave")}</span>
          {premiere.zone.motif_code && <span>{t("zi.reason", { motif: t(`zs.motif.${premiere.zone.motif_code}`) })}</span>}
          {autres.length > 0 && <span>{t("zi.warn.more", { n: autres.length })}</span>}
          <Link to={ZONES_INTERDITES_PATH}>{t("zi.warn.see")}</Link>
        </div>
      </section>
    </div>
  );
}
