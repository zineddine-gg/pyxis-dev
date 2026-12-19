// Suite 10, tâche 74 (revue IHM, lot A, P1) : en tête de la page d'accueil, les alertes en cours lues sur la route
// publique (mêmes données que /alerts, hors exercices). L'exemple pédagogique de la section « Alertes » reste plus bas.
import { Link } from "react-router";
import { useWarnings } from "../../../application/citizen/content";
import { useI18n } from "../../../application/i18n";

const LIEUX_MAX = 3;

export default function BandeauAlertes() {
  const { t, lang } = useI18n();
  const { data, error } = useWarnings(lang);
  if (error) return null; // réseau absent : pas de fausse information, le reste de la page reste lisible
  if (!data) {
    return (
      <p className="bandeau-alertes is-chargement" role="status">
        {t("cit.chargement")}
      </p>
    );
  }
  if (data.length === 0) {
    return (
      <p className="bandeau-alertes is-calme" role="status">
        {t("land10.aucune")}
      </p>
    );
  }
  const lieux = [...new Set(data.map((w) => w.location))];
  const cites = lieux.slice(0, LIEUX_MAX).join(", ");
  const reste = lieux.length - LIEUX_MAX;
  return (
    <p className="bandeau-alertes is-actif" role="status">
      <strong>{t(data.length > 1 ? "land10.enCoursPluriel" : "land10.enCours", { n: data.length })}</strong>{" "}
      <span>
        {cites}
        {reste > 0 ? ` ${t("land10.etAutres", { n: reste })}` : ""}
      </span>{" "}
      <Link to="/alerts">{t("land10.voir")}</Link>
    </p>
  );
}
