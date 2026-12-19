// L5 : carte des zones à risque d'une commune pour le citoyen. Une zone tracée (centre et rayon) apparaît en cercle ;
// une zone sans tracé (toute la wilaya, ou zone voisine qui cite la commune) est marquée au centre de la commune.
// Couleur selon le niveau de risque (élevé, moyen, faible). Aucune position du citoyen n'est demandée.

import { useEffect } from "react";
import { Circle, CircleMarker, MapContainer, Tooltip, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { useI18n } from "../../application/i18n";
import type { Coords } from "../../domain/geo";
import type { RisquesCommune, ZoneRisqueCommune } from "../../domain/risquesCommune";
import { COULEUR_NIVEAU } from "../couleurs";
import FondDeCarte from "./FondDeCarte";
import "./ZonesInterdites.css";

const CENTRE_DEFAUT: Coords = [36.62, 4.93];

function couleur(z: ZoneRisqueCommune): string {
  return COULEUR_NIVEAU[z.niveau] ?? "#64748b";
}

function Cadrer({ points, cle }: { points: Coords[]; cle: string }) {
  const map = useMap();
  useEffect(() => {
    if (points.length > 1) map.fitBounds(points, { padding: [30, 30], maxZoom: 14 });
    else if (points.length === 1) map.setView(points[0], 12);
    // Seulement quand la commune ou ses zones changent.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, cle]);
  return null;
}

export default function CarteRisquesCommune({ risques }: { risques: RisquesCommune }) {
  const { t } = useI18n();
  const c = risques.commune;
  const centre: Coords | null = c.latitude !== null && c.longitude !== null ? [c.latitude, c.longitude] : null;
  const traces = risques.zones.filter((z) => z.latitude !== null && z.longitude !== null && z.rayon_m);
  const sansTrace = risques.zones.filter((z) => !traces.includes(z));
  const points: Coords[] = [...(centre ? [centre] : []), ...traces.map((z) => [z.latitude!, z.longitude!] as Coords)];
  const niveaux = [...new Set(risques.zones.map((z) => z.niveau))];

  return (
    <>
      <ul className="zi-legende" aria-label={t("l5.cit.map")}>
        {niveaux.map((n) => (
          <li key={n}>
            <i style={{ background: COULEUR_NIVEAU[n] ?? "#64748b" }} />
            {t(`l5.cit.niveau.${n}`)}
          </li>
        ))}
      </ul>
      <div className="zi-carte" role="region" aria-label={t("l5.cit.map")}>
        <MapContainer center={points[0] ?? CENTRE_DEFAUT} zoom={11} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
          <Cadrer points={points} cle={`${c.id}|${risques.zones.map((z) => z.id).join(",")}`} />
          <FondDeCarte />
          {traces.map((z) => (
            <Circle
              key={z.id}
              center={[z.latitude!, z.longitude!]}
              radius={z.rayon_m!}
              pathOptions={{ color: couleur(z), fillColor: couleur(z), fillOpacity: 0.25, weight: 3 }}
            >
              <Tooltip>
                <strong>{z.libelle}</strong>
                <br />
                {t(`zr.type.${z.type_code}`)} · {t(`l5.cit.niveau.${z.niveau}`)}
              </Tooltip>
            </Circle>
          ))}
          {centre && sansTrace.length > 0 && (
            <CircleMarker
              center={centre}
              radius={11}
              pathOptions={{ color: "#fff", weight: 2, fillColor: couleur(sansTrace[0]), fillOpacity: 0.9 }}
            >
              <Tooltip>
                {sansTrace.map((z) => (
                  <div key={z.id}>
                    <strong>{z.libelle}</strong> · {t(`l5.cit.portee.${z.portee}`, { t: z.territoire })}
                  </div>
                ))}
              </Tooltip>
            </CircleMarker>
          )}
        </MapContainer>
      </div>
    </>
  );
}
