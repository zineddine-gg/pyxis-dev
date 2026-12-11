// Couleurs partagées par les cartes du citoyen et de l'espace professionnel.

/** Zone interdite d'accès (OC-12 C4, D30) : un violet foncé, distinct du rouge des plans et des alertes, de l'orange
 *  des territoires en alerte et du bleu des interventions, sur toutes les cartes. */
export const COULEUR_INTERDITE = "#a21caf";
/** Position partagée par le citoyen (dans son navigateur seulement). */
export const COULEUR_POSITION = "#2563eb";

/** L5 : niveau d'une zone à risque sur la carte du citoyen (choix de l'application : rouge, orange, jaune foncé). */
export const COULEUR_NIVEAU: Record<string, string> = { eleve: "#dc2626", moyen: "#ea580c", faible: "#ca8a04" };
