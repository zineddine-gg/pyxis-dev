// Suite 11, tâche 89a : carte chargée à la demande (Leaflet n'est plus dans le premier chargement). La carte elle-même
// est dans CarteRisquesCommuneLeaflet.tsx ; les écrans continuent d'importer ce fichier.

import { aLaDemande } from "./chargerALaDemande";

const CarteRisquesCommune = aLaDemande(() => import("./CarteRisquesCommuneLeaflet"), 380);
export default CarteRisquesCommune;
