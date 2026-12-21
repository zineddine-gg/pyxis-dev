// Suite 12, tâche 95 : actions que chaque compte peut faire sans réseau (mises en file, envoyées au retour du réseau)
// et décisions qui ne le sont jamais. Le serveur applique la même règle (`backend/app/modules/hors_ligne/differe.py`).
//
// Choix de l'application : ce qui SUIT ou REND COMPTE (lu, message, point de situation, état d'un moyen, compte rendu,
// demande de renfort, vérification d'un signalement, accusé de réception…) part plus tard ; ce qui DÉCIDE pour la
// population ou pour le plan (déclencher, lever, gravité, phase, évacuation, alerte de l'autorité, communiqué, zone
// interdite, réquisition, engagement d'un module) attend le réseau : arrivé des heures plus tard, il pourrait ne plus
// correspondre à la situation. La rédaction du plan ORSEC (fiches, documents) et l'administration restent en ligne.
// Les actions de l'agent (tâches, alertes au PCO, appels) et le signalement du citoyen ont déjà leur propre file.

type Regle = { methode: "POST" | "PUT" | "PATCH" | "DELETE"; motif: RegExp; libelle: string };

const r = (methode: Regle["methode"], motif: string, libelle: string): Regle => ({ methode, motif: new RegExp(`^${motif}$`), libelle });

export const ACTIONS_DIFFERABLES: Regle[] = [
  // Tous les comptes.
  r("POST", "/api/notifications/\\d+/lu", "hlt.lu"),
  r("POST", "/api/notifications/lues", "hlt.lu"),
  r("POST", "/api/echanges-information/messages", "hlt.message"),
  r("POST", "/api/echanges-information/lu", "hlt.lu"),
  r("PATCH", "/api/agents/moi/disponibilite", "hlt.disponibilite"),
  // PCO (responsable de module) : signalements, interventions, renforts, moyens, comptes rendus.
  r("POST", "/api/signalements/\\d+/(confirmer|rejeter|corriger-type)", "hlt.signalement"),
  r("POST", "/api/interventions", "hlt.intervention"),
  r("POST", "/api/interventions/\\d+/(agents|renforts|escalade|hors-controle|demande-plan|cloturer)", "hlt.intervention"),
  r("POST", "/api/demandes-renfort/\\d+/(accepter|refuser|valider|rejeter|envoyer|refus-pcf)", "hlt.renfort"),
  r("POST", "/api/interventions/\\d+/demandes-internes", "hlt.renfort"),
  r("POST", "/api/demandes-internes/\\d+/(envoyer|refuser)", "hlt.renfort"),
  r("POST", "/api/moyens", "hlt.moyen"),
  r("PATCH", "/api/moyens/\\d+", "hlt.moyen"),
  r("POST", "/api/moyens/\\d+/controle", "hlt.moyen"),
  r("PATCH", "/api/comptes-rendus/\\d+", "hlt.compteRendu"),
  r("POST", "/api/comptes-rendus/\\d+/remettre", "hlt.compteRendu"),
  r("POST", "/api/interventions/coordination/\\d+/messages", "hlt.message"),
  r("POST", "/api/zones-risque/interdictions/\\d+/prise", "hlt.interdiction"),
  // PCF (directeur de module) et autorités pendant un plan : suivi, messages, demandes, relèvement.
  r("POST", "/api/plans/\\d+/points-situation", "hlt.pointSituation"),
  r("POST", "/api/plans/\\d+/points-superieurs", "hlt.pointSituation"),
  r("POST", "/api/plans/\\d+/messages-pcf", "hlt.message"),
  r("POST", "/api/plans/\\d+/decisions-pcf", "hlt.decisionPcf"),
  r("POST", "/api/plans/\\d+/preparation", "hlt.preparation"),
  r("POST", "/api/plans/\\d+/demandes-pc", "hlt.demandePc"),
  r("POST", "/api/demandes-pc/\\d+/(transmettre|refuser|engager|compte-rendu|annuler)", "hlt.demandePc"),
  r("POST", "/api/plans/\\d+/agents-sans-reponse/relance", "hlt.relance"),
  r("PUT", "/api/plans/\\d+/releve/[^/]+", "hlt.releve"),
  r("POST", "/api/inondation/plans/\\d+/actions", "hlt.releve"),
  r("PUT", "/api/plans/\\d+/hebergement/\\d+", "hlt.hebergement"),
  r("POST", "/api/evacuations/\\d+/(accuser-reception|anomalies)", "hlt.evacuationSuivi"),
  r("POST", "/api/axes/\\d+/etat", "hlt.axe"),
  r("POST", "/api/rotations/\\d+/(partir|arriver)", "hlt.rotation"),
  r("POST", "/api/demandes", "hlt.demandePlan"),
];

// Décisions jamais mises en file : sans réseau, elles se prennent par téléphone puis en ligne au retour du réseau.
export const JAMAIS_DIFFEREES: RegExp[] = [
  "/api/plans",
  "/api/plans/\\d+/(lever|gravite|phase)",
  "/api/demandes/\\d+/traiter",
  "/api/alertes-autorite(/\\d+/lever)?",
  "/api/veille/bulletins(/\\d+/lever)?",
  "/api/plans/\\d+/evacuations",
  "/api/evacuations/\\d+/(decider|refuser|lever|retirer)",
  "/api/plans/\\d+/communiques",
  "/api/communiques/\\d+/(valider|refuser)",
  "/api/zones-risque(/\\d+(/retirer)?)?",
  "/api/plans/\\d+/requisitions",
  "/api/requisitions/\\d+/restituer",
  "/api/plans/\\d+/modules/\\d+/(engager|attente)",
].map((m) => new RegExp(`^${m}$`));

/** Règle de mise en file d'une action, ou null si elle doit partir tout de suite (ou pas du tout). */
export function regleDifferable(methode: string, chemin: string): Regle | null {
  if (JAMAIS_DIFFEREES.some((m) => m.test(chemin))) return null;
  return ACTIONS_DIFFERABLES.find((a) => a.methode === methode && a.motif.test(chemin)) ?? null;
}

export function jamaisDifferee(chemin: string): boolean {
  return JAMAIS_DIFFEREES.some((m) => m.test(chemin));
}

// Lectures jamais gardées : fichiers, IA et pages d'administration ne servent pas sur le terrain.
const LECTURES_NON_GARDEES = [/^\/api\/assistant\//, /^\/api\/dictee/, /^\/api\/traduction/, /^\/api\/admin\//, /^\/api\/journal/];

export function lectureGardable(chemin: string): boolean {
  return chemin.startsWith("/api/") && !LECTURES_NON_GARDEES.some((m) => m.test(chemin));
}
