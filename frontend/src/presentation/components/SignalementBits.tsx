// Petits éléments d'affichage partagés par les écrans de signalements (citoyen et modules).

import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer } from "react-leaflet";
import FondDeCarte from "./FondDeCarte";
import type { Statut } from "../../domain/signalement";
import "./SignalementBits.css";

export function StatutPill({ statut, label }: { statut: Statut; label: string }) {
  return (
    <span className={`statut-pill is-${statut}`}>
      <i aria-hidden="true" />
      {label}
    </span>
  );
}

export function MiniMap({ lat, lng, height = 220 }: { lat: number; lng: number; height?: number }) {
  return (
    <div className="mini-map" style={{ height }}>
      <MapContainer center={[lat, lng]} zoom={13} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
        <FondDeCarte />
        <CircleMarker
          center={[lat, lng]}
          radius={10}
          pathOptions={{ color: "#fff", weight: 3, fillColor: "#d92d20", fillOpacity: 1 }}
        />
      </MapContainer>
    </div>
  );
}
