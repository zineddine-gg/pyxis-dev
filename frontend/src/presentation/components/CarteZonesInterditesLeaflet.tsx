// Carte des zones interdites pour le citoyen (OC-12 C4, D30) : cercles violets des zones interdites ; cercles rouges des
// lieux à évacuer quand l'écran les donne ; une zone qui
// couvre tout un territoire (pas de tracé) est marquée au centre de chacune de ses communes. La position du citoyen
// n'apparaît que s'il l'a partagée, et ne quitte pas son navigateur.

import { useEffect } from "react";
import { Circle, CircleMarker, MapContainer, Tooltip, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { useI18n } from "../../application/i18n";
import type { Coords } from "../../domain/geo";
import { lieuxDe, type EvacuationPublique, type ZoneInterditePublique } from "../../domain/interdiction";
import { COULEUR_INTERDITE, COULEUR_POSITION, MAP_COLORS } from "../couleurs";
import FondDeCarte from "./FondDeCarte";
import "./ZonesInterdites.css";

const CENTRE_DEFAUT: Coords = [36.62, 4.93];

/** Recadre sur les zones (et la position) quand la liste des zones change, ou quand la position arrive (ou part) ;
 *  jamais à chaque nouvelle position reçue : le citoyen garde la vue qu'il a choisie (déplacement, zoom). */
function Cadrer({ points, cle }: { points: Coords[]; cle: string }) {
  const map = useMap();
  useEffect(() => {
    if (points.length > 1) map.fitBounds(points, { padding: [30, 30], maxZoom: 15 });
    else if (points.length === 1) map.setView(points[0], 14);
    // Seulement quand `cle` change (zones, arrivée de la position) : pas à chaque position reçue.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, cle]);
  return null;
}

export default function CarteZonesInterdites({
  zones,
  position,
  onZone,
  evacuations = [],
}: {
  zones: ZoneInterditePublique[];
  position: Coords | null;
  onZone?: (id: number) => void;
  evacuations?: EvacuationPublique[];
}) {
  const { t } = useI18n();
  const aEvacuer = evacuations.filter((e) => e.latitude !== null && e.longitude !== null);
  const lieux = [...aEvacuer.map((e): Coords => [e.latitude as number, e.longitude as number]), ...zones.flatMap(lieuxDe)];
  const carte = t(aEvacuer.length > 0 && zones.length === 0 ? "zi.evac.map" : "zi.map");
  const cadre = [...lieux, ...(position ? [position] : [])];
  // Clé du recadrage : les zones, et seulement la présence de la position (pas ses coordonnées).
  const cleCadre = `${JSON.stringify(lieux)}|${position ? "position" : ""}`;
  return (
    <>
      <ul className="zi-legende" aria-label={carte}>
        {aEvacuer.length > 0 && (
          <li>
            <i style={{ background: MAP_COLORS.danger }} />
            {t("zi.evac.legend")}
          </li>
        )}
        {(zones.length > 0 || aEvacuer.length === 0) && (
          <li>
            <i style={{ background: COULEUR_INTERDITE }} />
            {t("zi.legend")}
          </li>
        )}
        {position && (
          <li>
            <i style={{ background: COULEUR_POSITION }} />
            {t("zi.legendYou")}
          </li>
        )}
      </ul>
      <div className="zi-carte" role="region" aria-label={carte}>
        <MapContainer center={cadre[0] ?? CENTRE_DEFAUT} zoom={11} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
          <Cadrer points={cadre} cle={cleCadre} />
          <FondDeCarte />
          {aEvacuer.map((e) => {
            const centre: Coords = [e.latitude as number, e.longitude as number];
            const style = { color: MAP_COLORS.danger, fillColor: MAP_COLORS.danger, fillOpacity: 0.28, weight: 3 };
            const bulle = (
              <Tooltip>
                <strong>{t("zi.evac.legend")}</strong>
                <br />
                {e.zone ?? e.wilaya ?? e.communes.join(", ")}
              </Tooltip>
            );
            return e.rayon_m ? (
              <Circle key={`evac-${e.id}`} center={centre} radius={e.rayon_m} pathOptions={style}>
                {bulle}
              </Circle>
            ) : (
              <CircleMarker key={`evac-${e.id}`} center={centre} radius={11} pathOptions={style}>
                {bulle}
              </CircleMarker>
            );
          })}
          {zones.map((z) => {
            const sub = z.motif_code ? t(`zs.motif.${z.motif_code}`) : t("zi.legend");
            const clic = onZone ? { click: () => onZone(z.id) } : undefined;
            if (z.latitude !== null && z.longitude !== null && z.rayon_m) {
              return (
                <Circle
                  key={z.id}
                  center={[z.latitude, z.longitude]}
                  radius={z.rayon_m}
                  pathOptions={{ color: COULEUR_INTERDITE, fillColor: COULEUR_INTERDITE, fillOpacity: 0.28, weight: 3 }}
                  eventHandlers={clic}
                >
                  <Tooltip>
                    <strong>{z.libelle}</strong>
                    <br />
                    {sub}
                  </Tooltip>
                </Circle>
              );
            }
            return lieuxDe(z).map((lieu, i) => (
              <CircleMarker
                key={`${z.id}-${i}`}
                center={lieu}
                radius={11}
                pathOptions={{ color: "#fff", weight: 2, fillColor: COULEUR_INTERDITE, fillOpacity: 0.9 }}
                eventHandlers={clic}
              >
                <Tooltip>
                  <strong>{z.libelle}</strong>
                  <br />
                  {t(z.territoire_type === "wilaya" ? "zi.wholeWilaya" : "zi.whole", { t: z.territoire })}
                </Tooltip>
              </CircleMarker>
            ));
          })}
          {position && (
            <CircleMarker center={position} radius={8} pathOptions={{ color: "#fff", weight: 3, fillColor: COULEUR_POSITION, fillOpacity: 1 }}>
              <Tooltip>{t("zi.legendYou")}</Tooltip>
            </CircleMarker>
          )}
        </MapContainer>
      </div>
    </>
  );
}
