// Suite 11, tâche 89a : carte chargée à la demande (Leaflet n'est plus dans le premier chargement). La carte elle-même
// est dans IncidentMapModalLeaflet.tsx ; les écrans continuent d'importer ce fichier.

import { aLaDemande } from "./chargerALaDemande";
export type { MapItem, MapTone } from "./IncidentMapModalLeaflet";
const IncidentMapModal = aLaDemande(() => import("./IncidentMapModalLeaflet"), 0);
export default IncidentMapModal;
