// Suite 11, tâche 89a : carte de l'espace pro (Leaflet), sortie de ui.tsx et chargée à la demande par `ProMap`
// (ui.tsx). Le contenu est celui d'avant, sans changement.

import { useEffect, useRef, useState } from "react";
import { Circle, CircleMarker, MapContainer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { DomEvent } from "leaflet";
import "leaflet/dist/leaflet.css";
import CouchesOns from "../components/CouchesOns";
import FondDeCarte from "../components/FondDeCarte";
import type { Coords } from "../../domain/geo";
import { useI18n } from "../../application/i18n";
import { btn, useSpace } from "./space";
import { Badge, type MapPoint, type MapZone } from "./ui";

/** Fiche de la carte : un titre en clair, l'état, deux faits, un seul bouton. Elle s'ouvre DANS la carte au premier
 *  appui (au doigt comme à la souris) ; on ne quitte la carte qu'avec son bouton. */
function FicheCarteVue({ objet, onClose }: { objet: MapPoint | MapZone; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const faits = objet.fiche?.faits ?? (objet.sub ? [objet.sub] : []);
  return (
    <div className="pro-map-fiche" role="dialog" aria-label={objet.label}>
      <button type="button" className="pro-map-fiche__fermer" onClick={onClose} aria-label={t("carte.fermer")}>
        ×
      </button>
      <strong className="pro-map-fiche__titre">{objet.label}</strong>
      {objet.fiche?.etat && <Badge tone={objet.fiche.etat.tone}>{objet.fiche.etat.texte}</Badge>}
      {faits.slice(0, 2).map((f) => (
        <p key={f} className="pro-map-fiche__fait">
          {f}
        </p>
      ))}
      {objet.onClick && (
        <button type="button" className={btn(space, "primary", true)} onClick={objet.onClick}>
          {objet.fiche?.action ?? t("carte.ouvrir")}
        </button>
      )}
    </div>
  );
}

/** Clic sur le fond de la carte : ferme la fiche ouverte. */
function FermerFiche({ onFermer }: { onFermer: () => void }) {
  useMapEvents({ click: onFermer });
  return null;
}

/** Clic sur la carte : renvoie la position (placement du centre d'une zone). */
function PickHandler({ onPick }: { onPick: (pos: Coords) => void }) {
  useMapEvents({ click: (e) => onPick([Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5))]) });
  return null;
}

/** Recadre la carte quand les données arrivent ou que leur nombre change.
 *  Un point qui se déplace (suivi en direct) ne recadre pas : le zoom choisi par l'utilisateur est gardé. */
function FitBounds({ bounds }: { bounds: Coords[] }) {
  const map = useMap();
  const dernierNombre = useRef(-1);
  const key = JSON.stringify(bounds);
  useEffect(() => {
    const coords = JSON.parse(key) as Coords[];
    if (coords.length === dernierNombre.current) return;
    dernierNombre.current = coords.length;
    if (coords.length > 1) map.fitBounds(coords, { padding: [28, 28], maxZoom: 13 });
    else if (coords.length === 1) map.setView(coords[0], 13);
  }, [map, key]);
  return null;
}

export default function ProMap({
  points,
  zones = [],
  height = 360,
  center = [36.62, 4.93],
  zoom = 10,
  fit = false,
  onPick,
}: {
  points: MapPoint[];
  zones?: MapZone[];
  height?: number;
  center?: Coords;
  zoom?: number;
  /** Cadrer sur l'ensemble des zones et des points. */
  fit?: boolean;
  onPick?: (pos: Coords) => void;
}) {
  // Objet dont la fiche est ouverte (un seul à la fois). Un clic sur la carte elle-même la ferme.
  const [choisi, setChoisi] = useState<string | null>(null);
  const objet = [...points, ...zones].find((o) => o.id === choisi) ?? null;
  const appui = (o: MapPoint | MapZone) => (o.direct && o.onClick ? o.onClick() : setChoisi(o.id));
  return (
    <div className="pro-map" style={{ height }}>
      {objet && <FicheCarteVue objet={objet} onClose={() => setChoisi(null)} />}
      <MapContainer center={center} zoom={zoom} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
        <FermerFiche onFermer={() => setChoisi(null)} />
        {fit && <FitBounds bounds={[...zones.map((z) => z.pos), ...points.map((p) => p.pos)]} />}
        {onPick && <PickHandler onPick={onPick} />}
        <FondDeCarte />
        <CouchesOns />
        {zones.map((zone) => (
          <Circle
            key={zone.id}
            center={zone.pos}
            radius={zone.radius}
            pathOptions={{
              color: zone.color,
              fillColor: zone.color,
              fillOpacity: zone.solid ? 0.22 : 0.15,
              weight: zone.solid ? 2 : 1.5,
              dashArray: zone.solid ? undefined : "4 4",
            }}
            // Suite 10 (revue IHM) : un appui ouvre la fiche dans la carte, au lieu de quitter la carte. Avec `onPick`
            // (placer un centre), le clic sert à la carte : pas de fiche.
            eventHandlers={onPick ? undefined : { click: (e) => { DomEvent.stopPropagation(e); appui(zone); } }}
          >
            {/* Survol (souris) : le nom seul. Le détail est dans la fiche. */}
            <Tooltip>{zone.label}</Tooltip>
          </Circle>
        ))}
        {points.map((point) => (
          <CircleMarker
            key={point.id}
            center={point.pos}
            radius={point.size ?? 8}
            pathOptions={{ color: "#fff", weight: 2, fillColor: point.color, fillOpacity: 0.95 }}
            eventHandlers={onPick ? undefined : { click: (e) => { DomEvent.stopPropagation(e); appui(point); } }}
          >
            <Tooltip direction="top" offset={[0, -6]}>
              {point.label}
            </Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}

