// Évacuations en cours, pour l'habitant (décret 19-59, art. 16 : « protection des personnes », « communication de
// crise » ; l'afficher ici est un choix de l'application) : le lieu à quitter,
// les consignes choisies par l'autorité et la date, avec la carte. Route publique : rien sur les personnes ni les
// modules. Rien d'affiché quand il n'y a pas d'évacuation. Les exercices n'y figurent jamais (serveur).

import { useEffect, useRef } from "react";
import { Link, useLocation } from "react-router";
import { useEvacuationsEnCours } from "../../application/interdictions";
import { useI18n } from "../../application/i18n";
import { EVACUATIONS_ANCRE, EVACUATIONS_PATH } from "../../config";
import type { EvacuationPublique } from "../../domain/interdiction";
import { formatDateTime } from "../format";
import CarteZonesInterdites from "./CarteZonesInterdites";
import "./SituationBanner.css";
import "./ZonesInterdites.css";

/** Le lieu à quitter, en une ligne : zone nommée, cercle autour d'un point, ou toute la commune (ou la wilaya). */
function useLieu() {
  const { t, tc, lang } = useI18n();
  return (e: EvacuationPublique) => {
    const commune = e.wilaya
      ? t("zi.evac.dansWilaya", { wilaya: tc(e.wilaya) })
      : t(e.communes.length > 1 ? "zi.evac.dansCommunes" : "zi.evac.dansCommune", {
          commune: e.communes.map((c) => tc(c)).join(lang === "ar" ? "، " : ", "),
        });
    if (e.zone) return t("zi.evac.zone", { zone: tc(e.zone), commune });
    const debut = commune.charAt(0).toUpperCase() + commune.slice(1);
    if (e.rayon_m) return t("zi.evac.cercle", { r: e.rayon_m.toLocaleString(), commune: debut });
    return debut;
  };
}

/** Accueil du citoyen : un bandeau rouge avec le lien vers le détail. */
export function BandeauEvacuations() {
  const { t } = useI18n();
  const lieu = useLieu();
  const { data } = useEvacuationsEnCours();
  if (!data?.length) return null;
  return (
    <section className="situation-banner is-plan" role="status">
      <span className="situation-banner__dot" aria-hidden="true" />
      <div className="situation-banner__text">
        <strong>{t(data.length === 1 ? "zi.evac.count" : "zi.evac.countPlural", { n: data.length })}</strong>
        <span>{data.map(lieu).join(" · ")}</span>
        <Link to={EVACUATIONS_PATH}>{t("zi.evac.see")}</Link>
      </div>
    </section>
  );
}

/** Page des alertes : chaque lieu à quitter, ses consignes, et la carte. */
export default function EvacuationsEnCours() {
  const { t, lang } = useI18n();
  const lieu = useLieu();
  const location = useLocation();
  const section = useRef<HTMLElement>(null);
  const { data } = useEvacuationsEnCours();
  const liste = data ?? [];

  useEffect(() => {
    if (location.hash === `#${EVACUATIONS_ANCRE}`) section.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [location.hash, data]);

  // Arrivé par une notification alors que l'évacuation est finie : l'écran le dit.
  if (liste.length === 0) {
    if (!data || location.hash !== `#${EVACUATIONS_ANCRE}`) return null;
    return <p className="alerts-empty" role="status">{t("zi.evac.none")}</p>;
  }
  return (
    <section id={EVACUATIONS_ANCRE} ref={section} className="zi-section is-evacuation" aria-labelledby="evac-titre">
      <h2 id="evac-titre">{t("zi.evac.title")}</h2>
      <p>{t("zi.evac.lead")}</p>
      <ul className="zi-liste" aria-label={t("zi.evac.title")}>
        {liste.map((e) => (
          <li key={e.id}>
            <strong>{lieu(e)}</strong>
            {e.consignes.length > 0 && (
              <ul>
                {e.consignes.map((c) => (
                  <li key={c.fr}>{lang === "ar" ? c.ar : c.fr}</li>
                ))}
              </ul>
            )}
            {e.depuis && <span>{t("zi.since", { date: formatDateTime(e.depuis, lang) })}</span>}
          </li>
        ))}
      </ul>
      {liste.some((e) => e.latitude !== null && e.longitude !== null) && (
        <CarteZonesInterdites zones={[]} position={null} evacuations={liste} />
      )}
    </section>
  );
}
