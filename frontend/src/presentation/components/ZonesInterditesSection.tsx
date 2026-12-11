// Zones interdites d'accès dans la page des alertes du citoyen (OC-12 C4, D30) :
// 1. l'accord pour partager sa position : bouton explicite, révocable, rappel de la loi 18-07 ; sans accord, aucune
//    position n'est lue ; avec accord, elle reste dans le navigateur (jamais envoyée ni enregistrée) ;
// 2. la carte des zones interdites (cercles violets, légende), avec sa position s'il l'a partagée ;
// 3. la liste des zones : territoire, emprise, motif prédéfini, heure, consigne ; celles où il est (ou près
//    desquelles il est) en tête.

import { useEffect, useRef } from "react";
import { useLocation } from "react-router";
import { partagePosition, useAvertissementZones, useZonesInterdites } from "../../application/interdictions";
import { useI18n } from "../../application/i18n";
import { ZONES_INTERDITES_ANCRE } from "../../config";
import { SEUIL_PROXIMITE_M, type ZoneInterditePublique, type ZoneSituee } from "../../domain/interdiction";
import { formatDateTime } from "../format";
import CarteZonesInterdites from "./CarteZonesInterdites";
import "./ZonesInterdites.css";

export default function ZonesInterditesSection() {
  const { t, lang } = useI18n();
  const location = useLocation();
  const section = useRef<HTMLElement>(null);
  const zones = useZonesInterdites();
  const titre = (z: ZoneSituee) =>
    z.situation === "dedans" ? t("zi.warn.inside", { zone: z.zone.libelle }) : t("zi.warn.near", { zone: z.zone.libelle, n: z.distance_m });
  const { partage, situees } = useAvertissementZones(
    () => t("zi.warn.notifTitle"),
    (z) => `${titre(z)}. ${t("zi.warn.leave")}`,
  );
  const liste = zones.data ?? [];
  const ici = new Map(situees.map((s) => [s.zone.id, s]));
  const triees = [...liste].sort((a, b) => Number(ici.has(b.id)) - Number(ici.has(a.id)));

  // Lien « Voir la carte » (bandeau, accueil) : la section est amenée à l'écran.
  useEffect(() => {
    if (location.hash === `#${ZONES_INTERDITES_ANCRE}`) section.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [location.hash, zones.data]);

  const emprise = (z: ZoneInterditePublique) => {
    if (z.rayon_m) return t("zi.radius", { t: z.territoire, r: z.rayon_m.toLocaleString() });
    return t(z.territoire_type === "wilaya" ? "zi.wholeWilaya" : "zi.whole", { t: z.territoire });
  };

  return (
    <section id={ZONES_INTERDITES_ANCRE} ref={section} className="zi-section" aria-labelledby="zi-titre">
      <h2 id="zi-titre">{t("zi.title")}</h2>
      <p>{t("zi.lead")}</p>

      <div className={`zi-accord${partage.accord ? " is-on" : ""}`}>
        <strong>{t("zi.share.title")}</strong>
        <p>{t("zi.share.text")}</p>
        <small>{t("zi.share.threshold", { n: SEUIL_PROXIMITE_M })}</small>
        {partage.accord && (
          <>
            {partage.erreur ? (
              <p className="zi-accord__erreur" role="alert">{t(`zi.share.err.${partage.erreur}`)}</p>
            ) : partage.position ? (
              <p className="zi-accord__etat" role="status">
                {t("zi.share.active")} {t("zi.share.accuracy", { n: partage.position.precision_m })}{" "}
                {situees.length === 0 && t("zi.share.clear", { n: SEUIL_PROXIMITE_M })}
              </p>
            ) : (
              <p role="status">{t("zi.share.waiting")}</p>
            )}
          </>
        )}
        <div className="zi-accord__actions">
          {partage.accord ? (
            <button type="button" className="zi-btn" onClick={partagePosition.retirer}>
              {t("zi.share.off")}
            </button>
          ) : (
            <button type="button" className="zi-btn is-primary" onClick={() => void partagePosition.activer()}>
              {t("zi.share.on")}
            </button>
          )}
        </div>
      </div>

      {zones.error && <p className="alerts-empty">{zones.error}</p>}
      {zones.data && liste.length === 0 && <p className="alerts-empty">{t("zi.none")}</p>}
      {liste.length > 0 && (
        <>
          <p className="alerts-summary">{t(liste.length === 1 ? "zi.count" : "zi.countPlural", { n: liste.length })}</p>
          <CarteZonesInterdites zones={liste} position={partage.accord ? partage.position?.coords ?? null : null} />
          {liste.some((z) => !z.rayon_m) && <small>{t("zi.mapWhole")}</small>}
          <ul className="zi-liste" aria-label={t("zi.list")}>
            {triees.map((z) => {
              const situee = ici.get(z.id);
              return (
                <li key={z.id} className={situee ? "is-ici" : undefined}>
                  {situee && <strong role="status">{titre(situee)}</strong>}
                  <strong>{z.libelle}</strong>
                  <span>
                    {t(`zr.type.${z.type_code}`)} · {emprise(z)}
                  </span>
                  {z.communes.length > 1 && <span>{t("zi.communes", { list: z.communes.map((c) => c.nom).join(", ") })}</span>}
                  {z.motif_code && <span>{t("zi.reason", { motif: t(`zs.motif.${z.motif_code}`) })}</span>}
                  {z.depuis && <span>{t("zi.since", { date: formatDateTime(z.depuis, lang) })}</span>}
                  <span>{t("zi.consigne")}</span>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </section>
  );
}
