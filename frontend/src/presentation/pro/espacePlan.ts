// Espace du plan (demande de l'utilisateur du 17/12) : pendant un plan actif, le P/APC, le wali, le ministre (et le
// représentant en cours d'une autorité), le PCF et le PCO « entrent » dans le plan (/pro/plan-actif/:id/:onglet/:vue) ;
// le menu habituel y est remplacé par les onglets du plan, et « Sortir du plan » ramène à l'accueil. Les onglets
// reprennent les écrans existants (aucune règle métier ici : le serveur reste juge des droits ; ces règles ne servent
// qu'à ne pas montrer un onglet qu'il refuserait). L'agent n'a pas d'espace du plan : il garde ses tâches et ses appels.
// L'onglet et la vue sont dans le chemin (et non dans ?onglet=) : les écrans repris gardent leurs propres paramètres
// (?id=, ?zone=…), qu'ils remplacent en entier.

import { can, conduitCrise, delegationEnCours, isAutorite, type User } from "../../domain/auth";
import { TYPE_FEUX_FORETS, TYPE_INONDATION } from "../../domain/inondation";
import type { Plan } from "../../domain/orsec";
import { voitLesOutils } from "../../domain/outilsMetier";
import { voitNiveauSuperieur } from "../../domain/pointsSuperieurs";
import { litLesRetards, voitLesAgentsSansReponse } from "../../domain/rappels";
import { enAttente, litLeBilan, monModuleMobilise, type OngletSuivi } from "../../domain/suiviPlan";

/** Autorité du plan (ou son représentant), PCF ou PCO. */
export type ModeEspace = "autorite" | "pcf" | "pco";

export type OngletEspace =
  | "situation"
  | "remontees"
  | "communication"
  | "equipe"
  | "messages"
  | "terrain"
  | "coordination"
  | "point"
  | "inondation";

export type VueEspace =
  | "carte"
  | "tableau"
  | "bilan"
  | "conduite"
  | "modules"
  | "interventions"
  | "points"
  | "evacuations"
  | "main-courante"
  | "coordination"
  | "superieur"
  | "messages-pcf"
  | "decisions-pcf"
  | "preparation"
  | "demandes-pc"
  | "retards"
  | "agents-sans-reponse"
  | "comptes-rendus"
  | "agents"
  | "suppleants"
  | "moyens"
  | "envoyer"
  | "demander"
  | "hebergement"
  | "consignes"
  | "communication"
  | "alertes"
  | "zones-surveillees"
  | "zones-interdites"
  | "bilan-feux"
  | "inondation"
  | "outils";

/** Rôle du compte dans l'espace du plan ; `null` : pas d'espace (agent, secrétaire général, cellule de veille…).
 *  L2 : un PCF ou un PCO représentant en cours d'une autorité GARDE son espace de module (son équipe, ses demandes, son
 *  point de situation) ; les décisions de l'autorité s'y ajoutent (`decideCommeAutorite`). Seul un compte sans espace
 *  propre (le secrétaire général représentant) prend l'espace de l'autorité. */
export function modeEspace(user: User | null | undefined): ModeEspace | null {
  if (!user) return null;
  if (isAutorite(user)) return "autorite";
  if (user.role_code === "directeur_module") return "pcf";
  if (user.role_code === "responsable_module") return "pco";
  if (delegationEnCours(user)) return "autorite";
  return null;
}

/** L2 : le compte décide au nom de l'autorité (l'autorité elle-même, ou son représentant en cours, même PCF ou PCO) :
 *  boutons de l'en-tête (relèvement, levée, évacuation, plan du niveau supérieur) et vue « Conduite du plan ». */
export const decideCommeAutorite = (user: User | null | undefined): boolean => conduitCrise(user);

/** Plans actifs qui ouvrent un espace au compte : pour l'autorité (ou son représentant), ceux que le serveur lui
 *  renvoie (son territoire et les plans qui l'englobent) ; pour le PCF et le PCO, ceux où son module est mobilisé. */
export function plansDeLEspace(user: User | null | undefined, plans: Plan[] | null | undefined): Plan[] {
  const mode = modeEspace(user);
  if (!user || !mode || !plans) return [];
  return plans.filter((p) => p.etat === "declenche" && (mode === "autorite" || conduitCrise(user) || monModuleMobilise(user, p)));
}

/** Plans actifs du territoire du PCF ou du PCO où son module n'est pas mobilisé (rappel discret sur l'accueil ; rien
 *  pour un représentant, qui entre dans tous les plans de l'autorité). */
export function plansSansMonModule(user: User | null | undefined, plans: Plan[] | null | undefined): Plan[] {
  const mode = modeEspace(user);
  if (!user || (mode !== "pcf" && mode !== "pco") || conduitCrise(user) || !plans) return [];
  return plans.filter((p) => p.etat === "declenche" && !monModuleMobilise(user, p));
}

/** Une alerte, une intervention ou une demande (par son signalement) relève-t-elle de ce plan ? Même règle que le
 *  serveur (`plan_couvrant`) : même type de catastrophe (ou signalement sans type) et, pour un plan communal, même
 *  commune ; pour un plan de wilaya, le serveur ne renvoie déjà que les signalements du territoire du compte.
 *  Lot 1 (18/12) : même nature. Un plan d'exercice ne prend que les signalements de SON exercice programmé ; un plan
 *  réel ne prend jamais un signalement d'exercice. */
export function relevDuPlan(
  plan: Plan,
  s: { type_code: string | null; commune_id: number | null; exercice?: boolean; exercice_id?: number | null },
): boolean {
  if (plan.exercice) {
    if (!s.exercice || plan.exercice_id == null || s.exercice_id !== plan.exercice_id) return false;
  } else if (s.exercice) {
    return false;
  }
  if (s.type_code !== null && s.type_code !== plan.type.code) return false;
  return plan.niveau !== "commune" || s.commune_id === plan.territoire.id;
}

export const cheminEspace = (planId: number, onglet?: OngletEspace, vue?: VueEspace) =>
  `/pro/plan-actif/${planId}${onglet ? `/${onglet}` : ""}${onglet && vue ? `/${vue}` : ""}`;

const ONGLETS: Record<ModeEspace, OngletEspace[]> = {
  autorite: ["situation", "remontees", "communication"],
  pcf: ["situation", "remontees", "equipe", "messages"],
  pco: ["terrain", "equipe", "coordination", "point"],
};

/** Vues des signalements (alertes, interventions, demandes d'agents, coordination). Lot 1 (18/12) : elles s'ouvrent
 *  aussi dans un plan d'exercice issu d'un exercice programmé (ses signalements suivent le vrai circuit, marqués
 *  « EXERCICE ») ; un plan d'exercice déclenché sans signalement n'en a aucun : elles y restent fermées. */
const VUES_DU_REEL: VueEspace[] = ["interventions", "alertes", "demander", "envoyer", "coordination"];

const VUES: Record<ModeEspace, Partial<Record<OngletEspace, VueEspace[]>>> = {
  autorite: {
    situation: ["carte", "tableau", "bilan", "conduite", "bilan-feux"],
    remontees: [
      "interventions",
      "points",
      "evacuations",
      "main-courante",
      "coordination",
      "superieur",
      "messages-pcf",
      "decisions-pcf",
      "preparation",
      "demandes-pc",
      "retards",
      "outils",
    ],
    communication: ["communication"],
  },
  pcf: {
    // « conduite » et « superieur » : seulement pour le PCF représentant en cours de l'autorité (L2).
    situation: ["carte", "tableau", "bilan", "modules", "conduite", "zones-surveillees", "zones-interdites", "bilan-feux"],
    remontees: ["interventions", "points", "evacuations", "comptes-rendus", "retards", "agents-sans-reponse", "main-courante", "superieur", "outils"],
    equipe: ["agents", "suppleants", "moyens", "envoyer", "hebergement"],
    messages: ["messages-pcf", "decisions-pcf", "preparation", "demandes-pc", "consignes"],
  },
  pco: {
    // La carte porte la tente du PCO (installer, rejoindre, déplacer) et le suivi en direct de ses agents.
    // « conduite » et « superieur » : seulement pour le PCO représentant en cours de l'autorité (L2).
    terrain: [
      "interventions",
      "alertes",
      "carte",
      "zones-surveillees",
      "zones-interdites",
      "evacuations",
      "main-courante",
      "conduite",
      "superieur",
      "bilan-feux",
      "outils",
    ],
    equipe: ["agents", "demander", "agents-sans-reponse", "moyens", "hebergement"],
    coordination: ["coordination", "messages-pcf", "decisions-pcf", "preparation", "demandes-pc"],
    point: ["points"],
  },
};

/** La vue est-elle ouverte à ce compte sur ce plan ? (mêmes règles que les écrans repris et le serveur) */
function vueOuverte(user: User, plan: Plan, vue: VueEspace): boolean {
  if (plan.exercice && plan.exercice_id == null && VUES_DU_REEL.includes(vue)) return false;
  switch (vue) {
    case "conduite":
      return modeEspace(user) === "autorite" || decideCommeAutorite(user);
    // Bilan feux de forêts 2024-2025 de la DPC de Béjaïa : seulement dans un plan « Feux de forêts ».
    case "bilan-feux":
      return plan.type.code === TYPE_FEUX_FORETS;
    // D29 : état des zones (posé par le PCO de la Protection civile) ; D30 : zones interdites (modules 1 et 2), mêmes
    // conditions que le menu hors plan.
    case "zones-surveillees":
      return can(user, "zone_risque:lire");
    case "zones-interdites":
      return can(user, "zone_risque:lire") && (user.module_numero === 1 || user.module_numero === 2);
    case "bilan":
      return litLeBilan(user);
    case "superieur":
      return voitNiveauSuperieur(user, plan);
    case "messages-pcf":
      return !!plan.peut_lire_messages_pcf;
    case "decisions-pcf":
      return !!plan.peut_lire_decisions_pcf;
    case "preparation":
      return !!plan.peut_lire_preparation;
    case "demandes-pc":
      return !!plan.peut_lire_demandes_pc;
    case "retards":
      return litLesRetards(user);
    case "agents-sans-reponse":
      return voitLesAgentsSansReponse(user);
    case "communication":
      return can(user, "information:echanger");
    // D16 : le PCF du module 4 reçoit les consignes de l'autorité.
    case "consignes":
      return can(user, "information:echanger") && user.module_numero === 4;
    // L6 : sites d'hébergement provisoire du module 7.
    case "hebergement":
      return can(user, "hebergement:lire") && user.module_numero === 7;
    // Suite 9, tâche 67a : outils métier (le serveur dit ensuite quelles sections ce compte lit ou écrit).
    case "outils":
      return voitLesOutils(user);
    case "alertes":
      return can(user, "module:alertes_lire");
    case "suppleants":
      return can(user, "designation:equipe");
    case "moyens":
      return can(user, "moyen:gerer", "moyen:lire_tous");
    case "comptes-rendus":
      return can(user, "rapport:compte_rendu");
    default:
      return true;
  }
}

/** Onglets de l'espace du plan pour ce compte (le plan inondation en plus pour un plan « Inondations »). */
export function ongletsEspace(user: User, plan: Plan): OngletEspace[] {
  const mode = modeEspace(user);
  if (!mode) return [];
  const onglets = ONGLETS[mode].filter((o) => vuesEspace(user, plan, o).length > 0);
  return plan.type.code === TYPE_INONDATION ? [...onglets, "inondation"] : onglets;
}

/** Vues (sous-onglets) d'un onglet, dans l'ordre. */
export function vuesEspace(user: User, plan: Plan, onglet: OngletEspace): VueEspace[] {
  const mode = modeEspace(user);
  if (!mode) return [];
  if (onglet === "inondation") return plan.type.code === TYPE_INONDATION ? ["inondation"] : [];
  return (VUES[mode][onglet] ?? []).filter((v) => vueOuverte(user, plan, v));
}

/** Chemin de l'espace qui montre cette vue à ce compte (premier onglet qui la contient), ou `null`. */
export function cheminVueEspace(user: User, plan: Plan, vue: VueEspace): string | null {
  const onglet = ongletsEspace(user, plan).find((o) => vuesEspace(user, plan, o).includes(vue));
  return onglet ? cheminEspace(plan.id, onglet, vue) : null;
}

export const estOngletEspace = (valeur: string | undefined): valeur is OngletEspace =>
  !!valeur && ["situation", "remontees", "communication", "equipe", "messages", "terrain", "coordination", "point", "inondation"].includes(valeur);

/** Onglet du suivi demandé par une ancienne adresse (lien d'une notification : /pro/plans?id=…&onglet=…,
 *  /pro/situation?plan=…&onglet=…) : l'onglet et la vue de l'espace qui le montrent à ce compte, sinon le premier onglet. */
export function vueDuSuivi(user: User, plan: Plan, onglet: OngletSuivi | null): { onglet: OngletEspace; vue?: VueEspace } | null {
  const onglets = ongletsEspace(user, plan);
  if (!onglets.length) return null;
  const vue: VueEspace | null = onglet === "agents" ? "agents-sans-reponse" : onglet;
  const ou = vue ? onglets.find((o) => vuesEspace(user, plan, o).includes(vue)) : undefined;
  return ou && vue ? { onglet: ou, vue } : { onglet: onglets[0] };
}

/** Vue ouverte d'office dans un onglet : la première, sauf pour l'autorité en relèvement, qui arrive sur la conduite
 *  du plan (les mesures du relèvement de tous les modules y sont en haut, suite 7, tâche 54), et pour le PCF dont le
 *  module attend d'être engagé. */
export function vueParDefaut(user: User, plan: Plan, onglet: OngletEspace): VueEspace | undefined {
  const vues = vuesEspace(user, plan, onglet);
  if (onglet === "situation" && plan.phase === "rehabilitation" && vues.includes("conduite")) return "conduite";
  // L1 : le PCF dont le module attend d'être engagé arrive sur les modules mobilisés (c'est là qu'il l'engage).
  const monModule = plan.modules.find((m) => m.numero === user.module_numero);
  if (onglet === "situation" && vues.includes("modules") && monModule && enAttente(monModule)) return "modules";
  return vues[0];
}
