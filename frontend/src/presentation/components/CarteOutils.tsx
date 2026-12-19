// Suite 11, tâche 89a : carte chargée à la demande (Leaflet n'est plus dans le premier chargement). La carte elle-même
// est dans CarteOutilsLeaflet.tsx ; les écrans continuent d'importer ce fichier.

import { aLaDemande } from "./chargerALaDemande";
export type { Repere, Trace } from "./CarteOutilsLeaflet";
const CarteOutils = aLaDemande(() => import("./CarteOutilsLeaflet"), 340);
export default CarteOutils;
