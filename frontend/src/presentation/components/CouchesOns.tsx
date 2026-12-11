// Couches tirées des plans de l'Office national des statistiques (recensement RGPH 2020) de la commune d'El Kseur :
// limites, voies, cours d'eau, bâti, lieux, équipements, numéros de constructions. Fichiers GeoJSON statiques
// (public/cartes/elkseur, produits par outils-claude/cartes/extraire.py), chargés seulement quand on coche la couche et
// gardés hors ligne par le service worker, comme le fond de carte. Rien n'est affiché tant qu'on ne coche rien (écrans légers).

import type { Feature, FeatureCollection, Geometry } from "geojson";
import { canvas, circleMarker, DomEvent, latLngBounds, svg, type Layer, type LatLng, type PathOptions } from "leaflet";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { GeoJSON, useMap, useMapEvents } from "react-leaflet";
import { useI18n } from "../../application/i18n";

const BASE = "/cartes/elkseur/";
const COUCHES = ["limites", "voies", "eau", "bati", "lieux", "equipements", "constructions"] as const;
type Couche = (typeof COUCHES)[number];
type Proprietes = { categorie: string; source?: string; nom?: string };
type Collection = FeatureCollection<Geometry, Proprietes> & { sources?: Record<string, string> };
type Etat = "chargement" | "erreur" | Collection;

/** Commune d'El Kseur (emprise des plans) : la carte s'y recentre si on coche une couche loin de là. */
const EL_KSEUR = latLngBounds([36.64, 4.76], [36.8, 4.93]);
/** Les numéros de constructions (plus de 4 000) ne s'affichent qu'à partir de ce zoom. */
const ZOOM_NUMEROS = 16;
/** Couches de points nommés : dans un calque au-dessus des zones de la carte (cercles en SVG), pour que leurs infobulles
 * s'ouvrent aussi à l'intérieur d'une zone en alerte. Les traits restent dessous, sur un canevas. */
const CALQUE_POINTS = "ons-points";
const POINTS: Couche[] = ["lieux", "equipements", "constructions"];

const COULEURS: Record<string, string> = {
  limite_commune: "#15803d",
  limite_district: "#16a34a",
  perimetre_agglomeration: "#a21caf",
  route_nationale: "#dc2626",
  chemin_wilaya: "#ca8a04",
  piste: "#92400e",
  voie_ferree: "#111827",
  pont: "#111827",
  cours_eau: "#0284c7",
  trait_plan: "#475569",
  ecole: "#7c3aed",
  secours: "#dc2626",
  securite: "#1d4ed8",
  sante: "#0e7490",
  education: "#7c3aed",
  administration: "#334155",
  sport_culture: "#ea580c",
  reseaux: "#0891b2",
  culte: "#65a30d",
  mosquee: "#65a30d",
  chateau_eau: "#0284c7",
  commerce: "#b45309",
  logement: "#64748b",
  transport: "#4b5563",
  lieu: "#1e3a8a",
  agglomeration: "#a21caf",
  rue: "#334155",
  numero_construction: "#334155",
  numero_ilot: "#0f766e",
};
const EPAISSEURS: Record<string, number> = { limite_commune: 2.5, perimetre_agglomeration: 2, route_nationale: 2.5, chemin_wilaya: 2, voie_ferree: 2 };
const TIRETS: Record<string, string> = { limite_commune: "10 6", limite_district: "2 4", perimetre_agglomeration: "8 4", piste: "5 4", voie_ferree: "6 3" };

export default function CouchesOns() {
  const map = useMap();
  const { t, lang } = useI18n();
  const [ouvert, setOuvert] = useState(false);
  const [actives, setActives] = useState<Couche[]>([]);
  const [donnees, setDonnees] = useState<Partial<Record<Couche, Etat>>>({});
  const [zoom, setZoom] = useState(map.getZoom());
  const panneau = useRef<HTMLDivElement>(null);
  const idListe = useId();
  // Traits : un seul canevas (des milliers de traits restent fluides). Points nommés : SVG dans leur propre calque, au-dessus
  // des zones (le SVG laisse passer les clics hors des points, un canevas les capterait tous).
  const [rendus] = useState(() => {
    const calque = map.getPane(CALQUE_POINTS) ?? map.createPane(CALQUE_POINTS);
    calque.style.zIndex = "450";
    return { traits: canvas({ padding: 0.3 }), points: svg({ pane: CALQUE_POINTS }) };
  });

  useMapEvents({ zoomend: () => setZoom(map.getZoom()) });

  // Les clics et la molette sur le panneau ne doivent pas déplacer la carte.
  useEffect(() => {
    if (panneau.current) {
      DomEvent.disableClickPropagation(panneau.current);
      DomEvent.disableScrollPropagation(panneau.current);
    }
  }, []);

  /** Charge le fichier de la couche la première fois qu'on la coche (et de nouveau après une erreur). */
  const charger = (nom: Couche) => {
    const etat = donnees[nom];
    if (etat && etat !== "erreur") return;
    setDonnees((d) => ({ ...d, [nom]: "chargement" }));
    fetch(`${BASE}${nom}.geojson`)
      .then((r) => (r.ok ? (r.json() as Promise<Collection>) : Promise.reject(new Error(String(r.status)))))
      .then((fc) => setDonnees((d) => ({ ...d, [nom]: fc })))
      .catch(() => setDonnees((d) => ({ ...d, [nom]: "erreur" })));
  };

  const basculer = (nom: Couche) => {
    const ajout = !actives.includes(nom);
    setActives((a) => (ajout ? [...a, nom] : a.filter((x) => x !== nom)));
    if (!ajout) return;
    charger(nom);
    // Première couche cochée, ou El Kseur hors de la vue : la carte se centre sur la commune.
    if (actives.length === 0 || !map.getBounds().intersects(EL_KSEUR)) map.fitBounds(EL_KSEUR);
  };

  const libelle = (p: Proprietes) => {
    const cle = `ons.cat.${p.categorie}`;
    const type = t(cle, { nom: p.nom ?? "" });
    if (!p.nom || type.includes(p.nom)) return type;
    return `${p.nom} (${type})`;
  };

  // Fonctions stables : react-leaflet ne restyle pas toutes les entités à chaque rendu (zoom, ouverture du panneau).
  // La fonction de style s'applique aussi aux points : elle leur garde leur contour blanc.
  const style = useCallback((f?: Feature<Geometry, Proprietes>): PathOptions => {
    const c = f?.properties.categorie ?? "";
    if (f?.geometry.type === "Point") {
      return { color: "#fff", weight: 1, opacity: 1, fillColor: COULEURS[c] ?? "#64748b", fillOpacity: 0.95 };
    }
    return { color: COULEURS[c] ?? "#64748b", weight: EPAISSEURS[c] ?? (c === "trait_plan" ? 0.8 : 1.2), dashArray: TIRETS[c], opacity: 0.9 };
  }, []);

  const point = useCallback(
    (f: Feature<Geometry, Proprietes>, pos: LatLng): Layer =>
      circleMarker(pos, {
        radius: f.properties.categorie.startsWith("numero_") ? 3 : f.properties.categorie === "lieu" ? 4 : 5,
        pane: CALQUE_POINTS,
        renderer: rendus.points,
      }),
    [rendus],
  );

  return (
    <>
      <div className="ons-couches" ref={panneau}>
        <button
          type="button"
          className="ons-couches__bouton"
          aria-expanded={ouvert}
          aria-controls={idListe}
          title={t("ons.ouvrir")}
          onClick={() => setOuvert((o) => !o)}
        >
          {t("ons.titre")}
          {actives.length > 0 && (
            <span className="ons-couches__nombre" title={t("ons.actives", { n: actives.length })}>
              {actives.length}
            </span>
          )}
        </button>
        {ouvert && (
          <fieldset className="ons-couches__liste" id={idListe}>
            <legend>{t("ons.aide")}</legend>
            {COUCHES.map((nom) => {
              const etat = donnees[nom];
              return (
                <label key={nom}>
                  <input type="checkbox" checked={actives.includes(nom)} onChange={() => basculer(nom)} />
                  <span>{t(`ons.couche.${nom}`)}</span>
                  <small role="status" className={etat === "erreur" ? "ons-couches__erreur" : undefined}>
                    {actives.includes(nom) && etat === "chargement" && t("ons.chargement")}
                    {actives.includes(nom) && etat === "erreur" && t("ons.erreur")}
                    {nom === "constructions" && actives.includes(nom) && zoom < ZOOM_NUMEROS && t("ons.zoom")}
                  </small>
                </label>
              );
            })}
          </fieldset>
        )}
      </div>
      {COUCHES.filter((nom) => actives.includes(nom)).map((nom) => {
        const fc = donnees[nom];
        if (!fc || typeof fc === "string") return null;
        if (nom === "constructions" && zoom < ZOOM_NUMEROS) return null;
        return (
          <GeoJSON
            key={`${nom}-${lang}`}
            data={fc}
            style={style}
            pointToLayer={point}
            {...(POINTS.includes(nom) ? { pane: CALQUE_POINTS } : { renderer: rendus.traits })}
            onEachFeature={(f: Feature<Geometry, Proprietes>, couche: Layer) => {
              const source = f.properties.source ? fc.sources?.[f.properties.source] : undefined;
              const div = document.createElement("div");
              const titre = document.createElement("strong");
              titre.textContent = libelle(f.properties);
              div.appendChild(titre);
              if (source) {
                div.appendChild(document.createElement("br"));
                const s = document.createElement("small");
                s.textContent = source;
                div.appendChild(s);
              }
              couche.bindTooltip(div, { sticky: f.geometry.type !== "Point" });
            }}
          />
        );
      })}
    </>
  );
}
