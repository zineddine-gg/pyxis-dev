// Accueil du citoyen (OC-12 C4, D30) : un bandeau léger quand des zones sont interdites d'accès, avec un lien vers leur
// carte (page des alertes). Rien quand il n'y en a pas : l'accueil reste épuré.

import { Link } from "react-router";
import { useZonesInterdites } from "../../application/interdictions";
import { useI18n } from "../../application/i18n";
import { ZONES_INTERDITES_PATH } from "../../config";
import "./SituationBanner.css";
import "./ZonesInterdites.css";

export default function BandeauZonesInterdites() {
  const { t } = useI18n();
  const { data } = useZonesInterdites();
  const n = data?.length ?? 0;
  if (n === 0) return null;
  return (
    <section className="situation-banner is-interdite" role="status">
      <span className="situation-banner__dot" aria-hidden="true" />
      <div className="situation-banner__text">
        <strong>{t(n === 1 ? "zi.count" : "zi.countPlural", { n })}</strong>
        <span>{t("zi.lead")}</span>
        <Link to={ZONES_INTERDITES_PATH}>{t("zi.homeSee")}</Link>
      </div>
    </section>
  );
}
