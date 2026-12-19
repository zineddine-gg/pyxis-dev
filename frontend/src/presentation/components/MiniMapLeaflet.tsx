// Suite 11, tâche 89a : petite carte d'un signalement, chargée à la demande (Leaflet n'est plus dans le premier
// chargement). L'écran l'importe par « SignalementBits ».

import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer } from "react-leaflet";
import FondDeCarte from "./FondDeCarte";
import "./SignalementBits.css";

export default function MiniMap({ lat, lng, height = 220 }: { lat: number; lng: number; height?: number }) {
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
