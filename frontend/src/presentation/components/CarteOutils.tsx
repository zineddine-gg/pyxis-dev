// Suite 9, tâche 67a : carte des outils métier (axes tracés en couleur selon leur état, sites d'hébergement en points),
// partagée par l'espace du plan et par la page des alertes du citoyen. Un clic donne un point quand `onClic` est fourni.

import { CircleMarker, MapContainer, Polyline, Tooltip, useMapEvents } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import type { EtatAxe, Point } from "../../domain/outilsMetier";
import { MAP_COLORS } from "../couleurs";
import FondDeCarte from "./FondDeCarte";
import "./ZonesInterdites.css";

/** Centre par défaut quand rien n'est encore placé (Béjaïa, centre de la carte des autres écrans). */
const CENTRE: Point = [36.62, 4.93];
const COULEUR_AXE: Record<EtatAxe, string> = { ferme: MAP_COLORS.danger, devie: MAP_COLORS.warning, degage: MAP_COLORS.success };

export type Trace = { id: number | string; nom: string; points: Point[]; etat: EtatAxe };
export type Repere = { id: number | string; nom: string; position: Point; couleur: string };

function Clic({ onClic }: { onClic: (p: Point) => void }) {
  useMapEvents({ click: (e) => onClic([Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6))]) });
  return null;
}

export default function CarteOutils({ traces, reperes, onClic, label }: {
  traces: Trace[];
  reperes: Repere[];
  onClic?: (p: Point) => void;
  label: string;
}) {
  const centre = traces[0]?.points[0] ?? reperes[0]?.position ?? CENTRE;
  return (
    <div className="zi-carte" role="region" aria-label={label}>
      <MapContainer center={centre} zoom={12} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
        <FondDeCarte />
        {onClic && <Clic onClic={onClic} />}
        {traces.map((a) => (
          <Polyline key={a.id} positions={a.points} pathOptions={{ color: COULEUR_AXE[a.etat], weight: 5 }}>
            <Tooltip>{a.nom}</Tooltip>
          </Polyline>
        ))}
        {reperes.map((r) => (
          <CircleMarker key={r.id} center={r.position} radius={8}
            pathOptions={{ color: r.couleur, fillColor: r.couleur, fillOpacity: 0.8 }}>
            <Tooltip>{r.nom}</Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}
