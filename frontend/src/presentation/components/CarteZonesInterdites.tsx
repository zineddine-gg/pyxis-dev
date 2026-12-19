// Suite 11, tâche 89a : carte chargée à la demande (Leaflet n'est plus dans le premier chargement). La carte elle-même
// est dans CarteZonesInterditesLeaflet.tsx ; les écrans continuent d'importer ce fichier.

import { aLaDemande } from "./chargerALaDemande";

const CarteZonesInterdites = aLaDemande(() => import("./CarteZonesInterditesLeaflet"), 380);
export default CarteZonesInterdites;
