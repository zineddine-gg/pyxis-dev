// Fond de carte de la wilaya de Béjaïa, hébergé sur le serveur local (D3, anomalie AN-05) : les cartes s'affichent
// sans Internet. Fichier public/cartes/bejaia.pmtiles, extrait d'OpenStreetMap par scripts/telecharger_carte.py.
// La carte reste sur la zone extraite : on ne peut ni dézoomer ni se déplacer au-delà (sinon, bandes grises).

import { latLngBounds, Util, type Layer } from "leaflet";
import { leafletLayer } from "protomaps-leaflet";
import { useEffect } from "react";
import { useMap } from "react-leaflet";
import { useI18n } from "../../application/i18n";

const CARTE_LOCALE = "/cartes/bejaia.pmtiles";
/** Zone extraite par scripts/telecharger_carte.py (BBOX) : sud-ouest, nord-est. */
const LIMITES_CARTE = latLngBounds([36.25, 4.15], [36.98, 5.55]);

export default function FondDeCarte() {
  const map = useMap();
  const { lang } = useI18n();
  useEffect(() => {
    const couche = leafletLayer({
      url: CARTE_LOCALE,
      flavor: "light",
      lang: lang === "ar" ? "ar" : "fr",
      // Tuiles extraites jusqu'au niveau 14 : au-delà, elles sont agrandies.
      maxDataZoom: 14,
      attribution: "© OpenStreetMap · Protomaps",
    }) as unknown as Layer;
    couche.addTo(map);
    return () => {
      map.removeLayer(couche);
    };
  }, [map, lang]);

  useEffect(() => {
    map.setMaxBounds(LIMITES_CARTE);
    // Option de Leaflet réglée par son utilitaire, sans modifier directement l'objet rendu par le hook (suite, tâche 11).
    Util.setOptions(map, { maxBoundsViscosity: 1 });
    // Zoom minimal : celui où la vue tient entièrement dans la zone, recalculé quand la carte change de taille.
    const ajuster = () => {
      const z = map.getBoundsZoom(LIMITES_CARTE, true);
      if (Number.isFinite(z)) map.setMinZoom(z);
    };
    ajuster();
    map.on("resize", ajuster);
    return () => {
      map.off("resize", ajuster);
    };
  }, [map]);
  return null;
}
