// Surveillance des zones à risque par la Protection civile (OC-12 C3, D29). Miroir de
// backend/app/modules/risques (router.py, surveillance.py). Seul le PCO de la Protection civile du territoire de la zone
// change son état (drapeau `peut_modifier`) ; il envoie l'état affiché, et le serveur refuse (409) si la zone a changé
// entre-temps.

export const ETATS_SURVEILLANCE = ["normale", "surveillee", "interdite"] as const;
export type EtatSurveillance = (typeof ETATS_SURVEILLANCE)[number];

/** Mêmes bornes que le serveur (EtatIn) : précision de 1 000 caractères au plus, 5 au moins pour « autre ». */
export const MOTIF_ETAT_MIN = 5;
export const MOTIF_ETAT_MAX = 1000;

/** Motifs prédéfinis d'un changement d'état (MOTIFS_ETAT_ZONE du serveur) et états vers lesquels chacun est permis.
 *  « autre » exige une précision ; les autres l'acceptent en option. */
export const MOTIFS_ETAT: Record<string, readonly EtatSurveillance[]> = {
  vigilance_meteo: ["surveillee", "interdite"],
  alertes_recues: ["surveillee", "interdite"],
  degats_constates: ["surveillee", "interdite"],
  risque_aggravation: ["surveillee", "interdite"],
  danger_immediat: ["interdite"],
  operations_secours: ["interdite"],
  danger_reduit: ["surveillee"],
  danger_ecarte: ["normale"],
  fin_vigilance: ["normale"],
  evaluation_favorable: ["normale"],
  autre: ["normale", "surveillee", "interdite"],
};
export const motifsPour = (etat: EtatSurveillance) => Object.keys(MOTIFS_ETAT).filter((code) => MOTIFS_ETAT[code].includes(etat));

/** Missions de surveillance (MISSIONS_ZONE du serveur) : « interdire l'accès » seulement sur une zone interdite. */
export const MISSIONS_ZONE: Record<string, readonly EtatSurveillance[]> = {
  surveiller: ["surveillee", "interdite"],
  interdire_acces: ["interdite"],
  evaluer_degats: ["surveillee", "interdite"],
  signaler_evolution: ["surveillee", "interdite"],
};
export const missionsPour = (etat: EtatSurveillance) => Object.keys(MISSIONS_ZONE).filter((code) => MISSIONS_ZONE[code].includes(etat));

/** Constats prédéfinis du compte rendu d'un agent (CONSTATS_MISSION_ZONE du serveur). */
export const CONSTATS_MISSION = ["ras", "stable", "aggravation", "amelioration", "acces_boucle", "personnes_presentes", "degats"] as const;
export type ConstatMission = (typeof CONSTATS_MISSION)[number];

export const ETATS_MISSION_ZONE = ["a_faire", "en_cours", "faite", "annulee"] as const;
export type EtatMissionZone = (typeof ETATS_MISSION_ZONE)[number];
export const missionOuverte = (etat: EtatMissionZone) => etat === "a_faire" || etat === "en_cours";

export const CONSIGNE_MISSION_MAX = 1000;
export const COMPTE_RENDU_MISSION_MAX = 2000;
export const AGENTS_PAR_ENVOI_MAX = 20;

export type ZoneSurveillance = {
  zone_id: number;
  libelle: string;
  territoire_id: number;
  territoire: string;
  territoire_type: string;
  type_code: string;
  type_libelle: string;
  niveau: string;
  niveau_libelle: string;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  /** Centre du territoire de la zone (carte d'une zone sans emprise). */
  territoire_latitude: number | null;
  territoire_longitude: number | null;
  etat: EtatSurveillance;
  etat_libelle: string;
  /** Texte complet du motif (libellé français et précision) ; `motif_code` et `precision` pour l'afficher traduit. */
  motif: string | null;
  motif_code: string | null;
  precision: string | null;
  modifie_le: string | null;
  modifie_par: string | null;
  peut_modifier: boolean;
  peut_voir_signalements: boolean;
  /** PCO des modules 1 et 2 du territoire, zone surveillée ou interdite. */
  peut_envoyer_agents: boolean;
  /** PCO et PCF des modules 1 et 2 dont le territoire concerne la zone. */
  peut_suivre_missions: boolean;
  /** PCO du module 2 du territoire de la zone : ferme l'accès (interdite, avec ses mesures) et le rouvre. */
  peut_interdire: boolean;
  /** Interdiction demandée par la Protection civile, pas encore fermée par le module 2. */
  interdiction_demandee: boolean;
  /** Levée demandée par la Protection civile au module 2. */
  levee_demandee: boolean;
  /** Relecture des lots 0-1 : exercice en cours sur le territoire (une fermeture doit être confirmée réelle). */
  exercice_en_cours?: boolean;
};

/** Motifs d'une demande de levée (zone rouverte). */
export const MOTIFS_LEVEE = ["danger_reduit", "danger_ecarte", "fin_vigilance", "evaluation_favorable", "autre"] as const;

export type ChangementEtat = {
  id: number;
  ancien_etat: EtatSurveillance;
  ancien_libelle: string;
  nouvel_etat: EtatSurveillance;
  nouvel_libelle: string;
  motif: string;
  motif_code: string | null;
  precision: string | null;
  auteur: string;
  cree_le: string;
};

export type ZoneSurveillanceDetail = ZoneSurveillance & {
  historique: ChangementEtat[];
  /** Pour la Protection civile seule ; null pour les autres comptes. */
  signalements: number | null;
  signalements_confirmes: number | null;
};

/** Un signalement reçu dans la zone, sans rien du citoyen (seulement la distance au centre). */
export type SignalementZone = {
  id: number;
  reference: string;
  categorie: string;
  type_libelle: string;
  type_code: string | null;
  statut: string;
  gravite: number | null;
  commune: string;
  cree_le: string;
  decide_le: string | null;
  distance_m: number | null;
};

export type SignalementsZone = { zone_id: number; total: number; items: SignalementZone[] };

/** Filtre de la liste : « actives » = surveillées et interdites (ce que le serveur renvoie sans filtre). */
export type FiltreSurveillance = "actives" | EtatSurveillance;

export const SIGNALEMENTS_ZONE_PAGE = 50;

export type Personne = { id: number; nom_complet: string; telephone: string | null };

/** Mission de surveillance confiée à un agent, avec la zone et son emprise (carte de l'agent). */
export type MissionZone = {
  id: number;
  code: string;
  libelle: string;
  consigne: string | null;
  etat: EtatMissionZone;
  cree_le: string;
  etat_le: string | null;
  constat: ConstatMission | null;
  compte_rendu: string | null;
  compte_rendu_le: string | null;
  agent: Personne;
  emetteur: Personne;
  zone_id: number;
  zone_libelle: string;
  zone_territoire: string;
  zone_territoire_type: string;
  zone_type_code: string;
  zone_etat: EtatSurveillance;
  zone_actif: boolean;
  latitude: number | null;
  longitude: number | null;
  rayon_m: number | null;
  territoire_latitude: number | null;
  territoire_longitude: number | null;
};

/** Agent que le PCO peut envoyer : son module et son territoire. */
export type AgentMission = { id: number; nom_complet: string; telephone: string | null; disponible: boolean; en_mission: boolean };

export type MissionMaj = { etat?: "en_cours" | "faite"; constat?: ConstatMission; precision?: string };
