// Notifications : le flux en temps réel (suite tâche 7) prévient dès qu'une notification arrive ; quand il est
// coupé, le compteur est interrogé toutes les 10 secondes comme avant. Quand une notification arrive,
// les écrans ouverts sont prévenus et se rechargent (alertes, demandes, appels…), et les nouvelles
// notifications sont remontées une seule fois pour l'alerte sonore.

import { useCallback, useEffect, useRef, useState } from "react";
import { EVACUATIONS_PATH } from "../config";
import { ouvrirFluxNotifications } from "../data/fluxNotifications";
import { notificationsApi } from "../data/orsecApi";
import { storage } from "../data/storage";
import { can, roleDeCrise, type User } from "../domain/auth";
import type { Notification } from "../domain/orsec";
import { announce, annoncerAnalysePhoto, annoncerSuivi, signalerFlux } from "./live";

const INTERVAL_MS = 10_000;
/** À l'ouverture de l'application, on alerte encore pour les notifications non lues de moins d'une heure. */
const RATTRAPAGE_MS = 60 * 60 * 1000;

const lastAlertedKey = (userId: number) => `cadm-alerte-vue-${userId}`;

export function useNotifications(user: User | null, onNew?: (notifications: Notification[]) => void) {
  const [count, setCount] = useState(0);
  const [items, setItems] = useState<Notification[]>([]);
  const previous = useRef<number | null>(null);
  const fluxOuvert = useRef(false);
  const onNewRef = useRef(onNew);
  const userId = user?.id ?? null;

  useEffect(() => {
    onNewRef.current = onNew;
  }, [onNew]);

  /** Remonte les notifications non lues jamais signalées sur cet appareil. */
  const detectNew = useCallback(async (firstLoad: boolean) => {
    if (userId === null) return;
    const unread = await notificationsApi.list(true);
    const lastAlerted = Number(storage.get(lastAlertedKey(userId)) ?? 0);
    const fresh = unread.filter(
      (n) => n.id > lastAlerted && (!firstLoad || Date.now() - new Date(n.cree_le).getTime() < RATTRAPAGE_MS),
    );
    const maxId = Math.max(lastAlerted, ...unread.map((n) => n.id));
    storage.set(lastAlertedKey(userId), String(maxId));
    if (fresh.length) onNewRef.current?.(fresh);
  }, [userId]);

  const refresh = useCallback(async () => {
    try {
      const { non_lues } = await notificationsApi.count();
      const firstLoad = previous.current === null;
      if (firstLoad ? non_lues > 0 : non_lues > (previous.current ?? 0)) {
        if (!firstLoad) announce(null);
        await detectNew(firstLoad);
      }
      previous.current = non_lues;
      setCount(non_lues);
    } catch {
      // Hors ligne ou session expirée : on réessaie au prochain passage.
    }
  }, [detectNew]);

  useEffect(() => {
    if (userId === null) return;
    previous.current = null;
    const first = window.setTimeout(() => void refresh(), 0);
    // Flux ouvert : l'interrogation est suspendue ; elle reprend seule dès que le flux est coupé.
    const timer = window.setInterval(() => {
      if (!fluxOuvert.current) void refresh();
    }, INTERVAL_MS);
    const fermer = ouvrirFluxNotifications({
      onConnexion: (ouvert) => {
        fluxOuvert.current = ouvert;
        signalerFlux(ouvert);
      },
      onSuivi: () => annoncerSuivi(),
      onAnalysePhoto: () => annoncerAnalysePhoto(),
      onNotifications: ({ non_lues }) => {
        if (non_lues !== previous.current) void refresh();
      },
    });
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
      fermer();
      fluxOuvert.current = false;
      signalerFlux(false);
    };
  }, [userId, refresh]);

  const load = useCallback(async () => {
    setItems(await notificationsApi.list());
  }, []);

  const markRead = useCallback(
    async (notification: Notification) => {
      if (notification.lu_le) return;
      await notificationsApi.markRead(notification.id);
      setItems((list) => list.map((n) => (n.id === notification.id ? { ...n, lu_le: new Date().toISOString() } : n)));
      void refresh();
    },
    [refresh],
  );

  const markAllRead = useCallback(async () => {
    await notificationsApi.markAllRead();
    setItems((list) => list.map((n) => ({ ...n, lu_le: n.lu_le ?? new Date().toISOString() })));
    previous.current = 0;
    setCount(0);
  }, []);

  return { count, items, load, markRead, markAllRead };
}

/** Onglet du suivi du plan ouvert par chaque notification de point de situation (OC-13 C1, D37). */
const ONGLET_POINT: Record<string, string> = {
  POINT_SITUATION: "bilan",
  RAPPEL_POINT_SITUATION: "points",
  RETARD_POINT_SITUATION: "bilan",
  // OC-13 C7 (D43) : récapitulatif des comptes rendus en retard (autorité), agents sans réponse (PCO).
  COMPTES_RENDUS_EN_RETARD: "retards",
  APPELS_SANS_REPONSE: "agents",
  // L4 : message d'un PCF du plan, sur l'onglet du fil des PCF.
  MESSAGE_PCF: "messages-pcf",
  // Suite, tâche 8 : décision d'un PCF, sur l'onglet du registre des décisions.
  DECISION_PCF: "decisions-pcf",
  // Suite 9, tâche 66 : demandes de la Protection civile, préparation des modules.
  DEMANDE_ACTION_PC: "demandes-pc",
  DEMANDE_ACTION_PC_REPONSE: "demandes-pc",
  MODULE_PAS_PRET: "preparation",
  // Suite 9, tâche 67a : communiqué à valider (autorité), décision sur un communiqué (module 4).
  COMMUNIQUE_A_VALIDER: "outils",
  COMMUNIQUE_DECIDE: "outils",
  // Suite 9, tâche 67b : rapport des dégâts remis par le module 13 (autorité).
  DEGATS_RAPPORT_REMIS: "outils",
};

/** Notifications des écrans de suivi de crise (OC-12, OC-13) : écran propre à l'événement. `undefined` : la règle
 *  générale par type d'objet s'applique. */
function cibleSuivi(notification: Notification, user: User, autorite: boolean): string | null | undefined {
  const { evenement, objet_id: id } = notification;
  switch (evenement) {
    // Points de situation (D37) et module supplémentaire (D42) : le suivi du plan, sur le bon onglet. L'agent appelé
    // par un module supplémentaire répond à son appel.
    case "POINT_SITUATION":
    case "RAPPEL_POINT_SITUATION":
    case "RETARD_POINT_SITUATION":
    case "COMPTES_RENDUS_EN_RETARD":
    case "APPELS_SANS_REPONSE":
    case "MESSAGE_PCF":
    case "DECISION_PCF":
    case "DEMANDE_ACTION_PC":
    case "DEMANDE_ACTION_PC_REPONSE":
    case "MODULE_PAS_PRET":
    case "COMMUNIQUE_A_VALIDER":
    case "COMMUNIQUE_DECIDE":
    case "DEGATS_RAPPORT_REMIS":
    case "MODULE_SUPPLEMENTAIRE": {
      if (!id) return null;
      if (user.role_code === "agent_module") return "/pro/appels";
      const onglet = ONGLET_POINT[evenement] ? `&onglet=${ONGLET_POINT[evenement]}` : "";
      return autorite ? `/pro/plans?id=${id}${onglet}` : `/pro/situation?plan=${id}${onglet}`;
    }
    // Zones surveillées (D29) : la zone changée ; une alerte confirmée dans une zone surveillée ou interdite ouvre la
    // liste des zones (la notification nomme les zones concernées).
    // Autorité (ou son représentant) : accès fermé ou rouvert, avec le lien vers son plan quand il y en a un.
    case "ZONE_ETAT_CHANGE":
      if (notification.objet_type === "plan") return undefined;
      return id ? `/pro/zones-surveillees?zone=${id}` : null;
    case "ALERTE_DANS_ZONE":
      return "/pro/zones-surveillees";
    // Missions de surveillance (D29) : l'agent ouvre « Mes tâches » ; le compte rendu ouvre la zone chez le PCO.
    case "MISSION_ZONE":
    case "MISSION_ZONE_ANNULEE":
      return "/pro/taches";
    case "MISSION_ZONE_COMPTE_RENDU":
      return id ? `/pro/zones-surveillees?zone=${id}` : "/pro/zones-surveillees";
    // Zones interdites (D30) : la zone interdite confiée au module 2 (sa prise en charge, sa relance, sa levée).
    case "INTERDICTION_A_FAIRE_RESPECTER":
    case "INTERDICTION_PRISE_EN_CHARGE":
    case "RELANCE_INTERDICTION":
    case "INTERDICTION_SANS_REPONSE":
    case "INTERDICTION_LEVEE":
      return id ? `/pro/zones-interdites?charge=${id}` : "/pro/zones-interdites";
    // Coordination de l'intervention (D31) : l'alerte coordonnée.
    case "MODULE_SECURITE_ASSOCIE":
    case "MESSAGE_SECURITE":
    case "PERIMETRE_SECURITE":
      return id ? `/pro/coordination-securite?alerte=${id}` : "/pro/coordination-securite";
    // Renforts (D39) : la relance mène aux alertes du module demandé (règle générale) ; le PCF du module demandé, qui
    // ne voit pas l'intervention, reçoit une notification sans objet : la liste des interventions.
    // Évacuations (OC-12 C2, D28) : l'évacuation proposée, décidée, refusée, levée ou retirée.
    case "EVACUATION_PROPOSEE":
    case "EVACUATION_DECIDEE":
    case "EVACUATION_REFUSEE":
    case "EVACUATION_LEVEE":
    case "EVACUATION_RETIREE":
    // L3 : évacuation non faite signalée par la Protection civile (autorité), traitée par l'autorité (Protection civile).
    case "EVACUATION_NON_FAITE":
    case "ANOMALIE_EVACUATION_TRAITEE":
      return id ? `/pro/evacuations?evacuation=${id}` : "/pro/evacuations";
    // IA3 : signalement de l'IA au PCF (l'objet est le plan) : le panneau du contrôle, en tête de l'écran.
    case "ANOMALIE_EVACUATION_IA":
      return "/pro/evacuations";
    // L3 : mise en alerte par l'autorité, sans plan : sa console pour l'autorité et le ministre, la situation sinon.
    case "ALERTE_AUTORITE":
    case "ALERTE_AUTORITE_LEVEE":
    case "ALERTE_A_TRANSMETTRE":
      return autorite ? "/pro/plans" : "/pro/situation";
    // L3 : le ministre est prévenu de la mise en alerte (et de sa levée) d'une wilaya par le wali.
    case "MISE_EN_ALERTE":
    case "ALERTE_LEVEE":
      return notification.objet_type === "alerte" ? "/pro/plans" : undefined;
    case "RENFORT_SANS_REPONSE":
    case "RENFORT_REFUSE":
    case "RENFORT_REJETE":
    case "RENFORT_TRANSMIS":
      return id ? `/pro/interventions?id=${id}` : "/pro/interventions";
    // L1 : le PCF du module qui demande valide ou refuse en tête de la liste des interventions.
    case "RENFORT_A_VALIDER":
    case "RELANCE_VALIDATION_RENFORT":
      return "/pro/interventions";
    // L4 : le PCF traite en tête de la liste des interventions les renforts demandés à son module et les demandes de
    // ses PCO ; le PCO ouvre l'intervention (réponse de son PCF, agents à diriger, demande restée sans réponse).
    case "RENFORT_A_DECIDER":
    case "DEMANDE_INTERNE":
      return "/pro/interventions";
    case "RELANCE_DEMANDE_INTERNE":
    case "DEMANDE_INTERNE_REPONSE":
    case "RENFORT_A_DIRIGER":
      return id && user.role_code === "responsable_module" ? `/pro/interventions?id=${id}` : "/pro/interventions";
    // Points de situation au niveau supérieur (OC-13 C5, D41) : le point reçu (wali, ministre) ou à transmettre
    // (autorité du plan, aucun compte du destinataire).
    case "POINT_SUPERIEUR":
    case "POINT_SUPERIEUR_A_TRANSMETTRE":
      return id ? `/pro/points-superieurs?point=${id}` : "/pro/points-superieurs";
    // L4 (tâche C) : moyens à contrôler, rappel au directeur du module.
    case "RAPPEL_CONTROLE_MOYENS":
      return "/pro/moyens";
    // L2 : action du représentant au nom de l'autorité : l'écran de l'objet (évacuation, point au niveau supérieur) ;
    // plan et demande suivent la règle générale.
    case "ACTE_REPRESENTANT":
    // Suite 3 : décision du wali sur le plan communal rattaché ; même écran que l'objet.
    case "DECISION_AUTORITE_ENGLOBANTE":
      if (notification.objet_type === "evacuation") return id ? `/pro/evacuations?evacuation=${id}` : "/pro/evacuations";
      if (notification.objet_type === "alerte") return "/pro/plans";
      if (notification.objet_type === "point_superieur") {
        return id ? `/pro/points-superieurs?point=${id}` : "/pro/points-superieurs";
      }
      return undefined;
    default:
      return undefined;
  }
}

/** Écran à ouvrir quand on clique sur une notification (une notification de plan ouvre l'écran de décision). */
export function targetOf(notification: Notification, user: User): string | null {
  const { objet_type: type, objet_id: id } = notification;
  const role = user.role_code;
  // L2 : le représentant en cours du wali ou du président de l'APC ouvre les écrans de crise de l'autorité.
  const crise = roleDeCrise(user);
  const autorite = crise === "president_apc" || crise === "wali" || crise === "ministre";
  if (role === "citoyen" && notification.evenement.startsWith("EVACUATION_CITOYENS")) return EVACUATIONS_PATH;
  if (role === "citoyen") return type === "signalement" && id ? `/mes-signalements/${id}` : "/dashboard";
  // Une commune voisine apprend l'évacuation d'un plan qu'elle ne lit pas : la carte publique des évacuations.
  if (notification.evenement.startsWith("EVACUATION_COMMUNE")) return EVACUATIONS_PATH;
  const suivi = cibleSuivi(notification, user, autorite);
  if (suivi !== undefined) return suivi;
  switch (type) {
    case "demande":
      return autorite ? `/pro/demandes?id=${id}` : "/pro/interventions";
    case "plan":
      if (autorite) return `/pro/plans?id=${id}`;
      if (role === "secretaire_general") return "/pro/rapports";
      return role === "agent_module" ? "/pro/appels" : `/pro/situation?plan=${id}`;
    // Mesure du relèvement confiée au module par l'autorité : en tête de l'espace du plan.
    case "releve":
      return `/pro/plan-actif/${id}`;
    case "participation":
      return "/pro/appels";
    case "affectation":
      return "/pro/taches";
    case "signalement":
      return `/pro/alertes?id=${id}`;
    case "faux_signalements":
      return "/pro/historique";
    case "intervention":
      return `/pro/interventions?id=${id}`;
    case "rapport":
      return `/pro/rapports?id=${id}`;
    case "compte_rendu":
      return `/pro/comptes-rendus?id=${id}`;
    case "fiche":
      return role === "secretaire_general" ? `/pro/redaction?fiche=${id}` : "/pro/fiche";
    case "plan_orsec":
      return `/pro/redaction?id=${id}`;
    // OC-12 C1 (D27) : réunion de la commission (convocation, procès-verbal clos, annulation).
    case "reunion_commission":
      return id ? `/pro/commission?reunion=${id}` : "/pro/commission";
    // Message du président de l'APC ou du wali au PCF du module 4, ou réponse du PCF (D16). Ancienne notification
    // d'un SG (avant le D16) : il n'a plus accès à l'échange, la notification n'ouvre rien.
    case "echange_information":
      return can(user, "information:echanger") ? "/pro/communication" : null;
    case "demande_comptes":
      return role === "admin" ? `/pro/comptes/demandes?id=${id}` : "/pro/fiche";
    // OC-10 : désignation reçue (le directeur ouvre son équipe ; les autres, leurs désignations dans « Mes numéros »).
    case "designation":
      return can(user, "designation:equipe") ? "/pro/equipe" : "/pro/profil";
    // L2 : délégation donnée ou révoquée (le représentant et le secrétaire général) : « Mes numéros », où elle figure.
    case "delegation":
      return "/pro/profil";
    // L6 : exercice programmé, rappelé ou annulé ; bulletin de la cellule de veille.
    case "exercice":
      return "/pro/exercices";
    // Suite 13, tâche 102 : rapport d'un exercice fini, adressé au wali ou au ministre (ou à transmettre par l'autorité).
    case "rapport_exercice":
      return `/pro/rapports?exercice=${id}`;
    case "bulletin_veille":
      return "/pro/veille";
    // Semestre : rappel de préparation et équipes reconduites (secrétaire général → désignations), plan en retard
    // (secrétaire général → rédaction), signalements des autorités et de l'administrateur (semestres).
    case "periode":
      if (role === "secretaire_general") {
        if (notification.evenement === "PLAN_EN_RETARD" || notification.evenement === "PLAN_RETARD_REGULARISE") return "/pro/redaction";
        // Directement le bon semestre : rappel → prochain semestre ; équipes reconduites ou bascule reportée → en cours.
        if (notification.evenement === "RAPPEL_PREPARATION") return "/pro/designations?periode=prochaine";
        if (notification.evenement === "RECONDUCTION" || notification.evenement === "BASCULE_REPORTEE") {
          return "/pro/designations?periode=en_cours";
        }
        return "/pro/designations";
      }
      if (role === "admin") return "/pro/semestres/retards";
      if (can(user, "historique:lire")) return "/pro/semestres";
      return can(user, "designation:equipe") ? "/pro/equipe" : "/pro/profil";
    default:
      return null;
  }
}
