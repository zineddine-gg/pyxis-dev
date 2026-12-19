// Carte d'une alerte (citoyen) : autour du point, ce que prévoit la Protection civile de la wilaya de Béjaïa
// (plan d'intervention inondation 2024-2025, bilan feux de forêts 2024) : zones à risque situées, sites
// d'hébergement d'urgence et secours de la commune la plus proche. Le plan ne donne pas de coordonnées pour les
// sites et les unités : ils sont regroupés au centre de leur commune, avec un lien de recherche par leur nom.

import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";
import { Circle, MapContainer, Marker, Popup, Tooltip, useMap } from "react-leaflet";
import FondDeCarte from "./FondDeCarte";
import { divIcon, latLngBounds } from "leaflet";
import type { DivIcon, Marker as LeafletMarker } from "leaflet";
import "leaflet/dist/leaflet.css";
import "./IncidentMapModal.css";
import Modal from "./Modal";
import { autourDe, lienCarte, useDonneesBejaia, type Autour } from "../../application/citizen/content";
import type { Coords } from "../../domain/geo";
import { useI18n, type Lang } from "../../application/i18n";

export type MapTone = "verified" | "unverified" | "incident" | "crisis";

export type MapItem = {
  id: string;
  title: string;
  /** Short line shown next to the badges, e.g. « El Kseur · Gravité Élevée ». */
  meta: string;
  tone: MapTone;
  position: Coords;
  badges: { label: string; className: string }[];
  /** Optional details, surfaced only inside this modal. */
  description?: string;
  source?: string;
};

type LayerKey = "zones" | "shelters" | "posts";

const LAYER_LABEL_KEYS: Record<LayerKey, string> = {
  zones: "map.layer.zones",
  shelters: "map.layer.shelters",
  posts: "map.layer.posts",
};

/** Couleur d'une zone à risque : inondations en bleu, feux de forêts en rouge. */
const COULEUR_ZONE: Record<string, string> = { C2: "#0284c7", C4: "#dc2626" };

const LAYER_ICONS: Record<LayerKey, ReactNode> = {
  zones: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" />
      <circle cx="12" cy="12" r="2.5" fill="currentColor" stroke="none" />
    </svg>
  ),
  shelters: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m3 9.5 9-7 9 7" />
      <path d="M5.5 9.5V21h13V9.5" />
      <path d="M10 21v-6h4v6" />
    </svg>
  ),
  posts: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 8.5v7M8.5 12h7" />
    </svg>
  ),
};

const incidentIconCache = new Map<MapTone, DivIcon>();

function getIncidentIcon(tone: MapTone): DivIcon {
  const cached = incidentIconCache.get(tone);
  if (cached) return cached;
  const icon = divIcon({
    className: `map-pin ${tone} is-active`,
    html: '<span class="map-pin__ring"></span><span class="map-pin__dot"></span>',
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    popupAnchor: [0, -14],
  });
  incidentIconCache.set(tone, icon);
  return icon;
}

const facilityIconCache = new Map<"shelter" | "post", DivIcon>();

function getFacilityIcon(kind: "shelter" | "post"): DivIcon {
  const cached = facilityIconCache.get(kind);
  if (cached) return cached;
  const glyph =
    kind === "shelter"
      ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m3 9.5 9-7 9 7"/><path d="M5.5 9.5V21h13V9.5"/><path d="M10 21v-6h4v6"/></svg>'
      : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 8.5v7M8.5 12h7"/></svg>';
  const icon = divIcon({
    className: `map-facility map-facility--${kind}`,
    html: `<span class="map-facility__glyph">${glyph}</span>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    popupAnchor: [0, -15],
  });
  facilityIconCache.set(kind, icon);
  return icon;
}

/** « 1,2 km » — French decimal separator, « 1٫2 كم » in Arabic. */
function formatKm(km: number, lang: Lang): string {
  if (lang === "ar") return `${km.toFixed(1).replace(".", "٫")} كم`;
  return `${km.toFixed(1).replace(".", ",")} km`;
}

function ShelterGlyph() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m3 9.5 9-7 9 7" />
      <path d="M5.5 9.5V21h13V9.5" />
      <path d="M10 21v-6h4v6" />
    </svg>
  );
}

function NavigationIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 11 22 2l-9 19-2-8-8-2z" />
    </svg>
  );
}

type MapControllerProps = {
  framePoints: Coords[];
  incidentRef: RefObject<LeafletMarker | null>;
};

function MapController({ framePoints, incidentRef }: MapControllerProps) {
  const map = useMap();
  const pointsRef = useRef(framePoints);

  useEffect(() => {
    pointsRef.current = framePoints;
  }, [framePoints]);

  // Keep the map sized correctly while the modal animates / on resize.
  useEffect(() => {
    const observer = new ResizeObserver(() => {
      map.invalidateSize();
    });
    observer.observe(map.getContainer());
    return () => observer.disconnect();
  }, [map]);

  // Frame the incident and what surrounds it once the data is there, then reveal the popup.
  const count = framePoints.length;
  useEffect(() => {
    map.fitBounds(latLngBounds(pointsRef.current), { padding: [64, 64], maxZoom: 14 });
    const timer = setTimeout(() => {
      incidentRef.current?.openPopup();
    }, 600);
    return () => clearTimeout(timer);
  }, [map, incidentRef, count]);

  return null;
}

/** Un repère par commune : ses sites d'hébergement et/ou ses secours, au centre de la commune. */
type LieuCommune = { commune: string; centre: Coords; sites: string[]; secours: { nom: string; nature: string }[] };

function lieuxParCommune(autour: Autour | null): LieuCommune[] {
  if (!autour) return [];
  const parCommune = new Map<string, LieuCommune>();
  const lieu = (commune: string, centre: Coords) => {
    const existant = parCommune.get(commune) ?? { commune, centre, sites: [], secours: [] };
    parCommune.set(commune, existant);
    return existant;
  };
  if (autour.sites) lieu(autour.sites.commune, autour.sites.centre).sites.push(...autour.sites.sites);
  for (const s of autour.secours) lieu(s.commune, s.centre).secours.push({ nom: s.nom, nature: s.nature });
  return [...parCommune.values()];
}

type IncidentMapModalProps = {
  item: MapItem;
  onClose: () => void;
};

function IncidentMapModal({ item, onClose }: IncidentMapModalProps) {
  const { t, lang } = useI18n();
  const bejaia = useDonneesBejaia();
  const autour = useMemo(() => (bejaia.data ? autourDe(bejaia.data, item.position) : null), [bejaia.data, item.position]);
  const lieux = useMemo(() => lieuxParCommune(autour), [autour]);
  const sites = autour?.sites ?? null;

  const [visible, setVisible] = useState<Record<LayerKey, boolean>>({ zones: true, shelters: true, posts: true });
  const incidentRef = useRef<LeafletMarker | null>(null);

  const toggles: { key: LayerKey; count: number }[] = [
    { key: "zones", count: autour?.zones.length ?? 0 },
    { key: "shelters", count: sites?.sites.length ?? 0 },
    { key: "posts", count: autour?.secours.length ?? 0 },
  ];

  const framePoints = useMemo<Coords[]>(
    () => [item.position, ...(autour?.zones ?? []).map((z) => z.centre), ...lieux.map((l) => l.centre)],
    [item.position, autour, lieux],
  );

  return (
    <Modal title={item.title} onClose={onClose} className="modal--map">
      <div className="map-modal__info">
        <div className="map-modal__meta">
          {item.badges.map((badge) => (
            <span key={badge.label} className={`pill ${badge.className}`}>
              {badge.label}
            </span>
          ))}
          <span className="map-modal__sub">{item.meta}</span>
        </div>

        {item.description && (
          <p className="map-modal__desc">
            {item.description}
            {item.source && <span className="map-modal__source"> · {t("common.source")} : {item.source}</span>}
          </p>
        )}

        <div className="map-modal__help">
          {sites && (
            <div className="map-modal__shelter">
              <span className="map-modal__shelter-icon" aria-hidden="true">
                <ShelterGlyph />
              </span>
              <span className="map-modal__shelter-text">
                <small>{t("map.nearestShelter", { commune: sites.commune })}</small>
                <strong>{sites.sites.slice(0, 3).join(" · ")}{sites.sites.length > 3 ? " …" : ""}</strong>
              </span>
              <span className="map-modal__shelter-dist">
                {sites.commune === autour?.commune?.nom ? t("map.inCommune") : t("map.at", { distance: formatKm(sites.km, lang) })}
              </span>
            </div>
          )}

          {sites && (
            <a className="map-modal__itinerary" href={lienCarte(sites.sites[0], sites.commune)} target="_blank" rel="noreferrer">
              <NavigationIcon />
              {t("map.itinerary")}
            </a>
          )}

          <div className="map-modal__calls" role="group" aria-label={t("map.callsAria")}>
            <span className="map-modal__calls-label">{t("map.directCall")}</span>
            <a className="map-modal__call" href="tel:14">14 · {t("map.rescue")}</a>
            <a className="map-modal__call" href="tel:17">17 · {t("map.police")}</a>
          </div>
        </div>

        {autour && autour.voies.length > 0 && (
          <p className="map-modal__desc">
            <strong>{t("map.roads")}</strong> {autour.voies.map((v) => v.voie).join(" · ")}
          </p>
        )}
        {bejaia.error && <p className="map-modal__desc">{bejaia.error}</p>}

        <div className="map-modal__layers" role="group" aria-label={t("map.layersAria")}>
          {toggles.map(({ key, count }) => (
            <button
              key={key}
              type="button"
              className={`map-layer ${key}${visible[key] ? " is-on" : ""}`}
              aria-pressed={visible[key]}
              onClick={() => setVisible((current) => ({ ...current, [key]: !current[key] }))}
            >
              <span className="map-layer__icon" aria-hidden="true">
                {LAYER_ICONS[key]}
              </span>
              {t(LAYER_LABEL_KEYS[key])}
              <span className="map-layer__count">{count}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="map-modal__stage" role="region" aria-label={t("map.stageAria")}>
        <MapContainer key={item.id} center={item.position} zoom={12} scrollWheelZoom className="safety-map">
          <FondDeCarte />

          <MapController framePoints={framePoints} incidentRef={incidentRef} />

          <Marker
            position={item.position}
            icon={getIncidentIcon(item.tone)}
            zIndexOffset={600}
            ref={(instance) => {
              incidentRef.current = instance;
            }}
          >
            <Popup>
              <div className="map-pop">
                <strong>{item.title}</strong>
                <span>{item.meta}</span>
              </div>
            </Popup>
          </Marker>

          {visible.zones &&
            (autour?.zones ?? []).map((zone) => (
              <Circle
                key={`${zone.commune}-${zone.libelle}`}
                center={zone.centre}
                radius={zone.rayon}
                pathOptions={{
                  color: COULEUR_ZONE[zone.type_code] ?? "#64748b",
                  weight: 1.5,
                  opacity: 0.7,
                  fillColor: COULEUR_ZONE[zone.type_code] ?? "#64748b",
                  fillOpacity: 0.15,
                }}
              >
                <Tooltip sticky>
                  <div className="map-tip">
                    <strong>{zone.libelle}</strong>
                    <span>
                      {t(zone.type_code === "C4" ? "map.zoneFire" : "map.zoneFlood")} · {t(`map.level.${zone.niveau}`)} · {zone.commune}
                    </span>
                  </div>
                </Tooltip>
              </Circle>
            ))}

          {lieux
            .filter((l) => (l.sites.length > 0 && visible.shelters) || (l.secours.length > 0 && visible.posts))
            .map((l) => (
              <Marker key={l.commune} position={l.centre} icon={getFacilityIcon(l.sites.length > 0 ? "shelter" : "post")}>
                <Popup>
                  <div className="map-pop">
                    <strong>{l.commune}</strong>
                    {visible.shelters && l.sites.length > 0 && <span>{t("map.layer.shelters")} : {l.sites.join(", ")}</span>}
                    {visible.posts && l.secours.length > 0 && (
                      <span>{t("map.layer.posts")} : {l.secours.map((s) => s.nom).join(", ")}</span>
                    )}
                  </div>
                </Popup>
              </Marker>
            ))}
        </MapContainer>
      </div>

      <footer className="map-modal__legend">
        <span className="legend__item">
          <i aria-hidden="true" style={{ background: COULEUR_ZONE.C2 }} />
          {t("map.zoneFlood")}
        </span>
        <span className="legend__item">
          <i aria-hidden="true" style={{ background: COULEUR_ZONE.C4 }} />
          {t("map.zoneFire")}
        </span>
        <span className="legend__item shelters">
          <i aria-hidden="true" />
          {t("map.legendShelters")}
        </span>
        <span className="legend__item posts">
          <i aria-hidden="true" />
          {t("map.legendPosts")}
        </span>
        <span className="map-modal__note">{t("map.note")}</span>
      </footer>
    </Modal>
  );
}

export default IncidentMapModal;
