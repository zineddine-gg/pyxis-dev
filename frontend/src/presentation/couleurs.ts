// Couleurs partagées par les cartes du citoyen et de l'espace professionnel.

/** Zone interdite d'accès (OC-12 C4, D30) : un violet foncé, distinct du rouge des plans et des alertes, de l'orange
 *  des territoires en alerte et du bleu des interventions, sur toutes les cartes. */
export const COULEUR_INTERDITE = "#a21caf";
/** Position partagée par le citoyen (dans son navigateur seulement). */
export const COULEUR_POSITION = "#2563eb";

/** L5 : niveau d'une zone à risque sur la carte du citoyen (choix de l'application : rouge, orange, jaune foncé). */
export const COULEUR_NIVEAU: Record<string, string> = { eleve: "#dc2626", moyen: "#ea580c", faible: "#ca8a04" };

/** Couleurs des points et des zones des cartes de l'espace professionnel (déplacées de pro/ui.tsx, suite, tâche 11). */
export const MAP_COLORS = {
  danger: "#d92d20",
  warning: "#d97706",
  info: "#2563eb",
  success: "#16a34a",
  medical: "#0e7490",
  police: "#1d4ed8",
  gendarmerie: "#4d7c0f",
  neutral: "#64748b",
  water: "#0284c7",
  /** Zone interdite d'accès (OC-12 C4, D30) : même couleur sur toutes les cartes, citoyen compris. */
  interdite: COULEUR_INTERDITE,
};
