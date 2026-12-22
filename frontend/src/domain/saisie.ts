// Saisie guidée (exigence de l'équipe : dictée vocale et choix prédéfinis partout) : groupes de phrases toutes prêtes
// proposées au-dessus d'un champ dictable. Un clic ajoute la phrase au texte, un second clic la retire ; le texte reste
// modifiable au clavier ou à la voix. Le serveur reçoit le texte final, comme avant (ses contrôles ne changent pas).

/** Nombre de phrases de chaque groupe (textes fr et ar : clés `ph.<groupe>.<n>`, n de 1 au nombre). */
export const GROUPES_PHRASES = {
  horsControle: 6,
  demandePlan: 5,
  alertePco: 6,
  renfortImpossible: 5,
  declenchement: 5,
  refusDemande: 4,
  levee: 4,
  niveauSuperieur: 4,
  retraitDesignation: 5,
  refusCompte: 4,
  compteRenduAgent: 7,
  motifAlerte: 5,
  relanceFiches: 4,
  messageRenfort: 4,
  avisRenfort: 5,
  echangeAutorite: 4,
  echangePcf: 3,
  // OC-13 C7 (D43) : relance d'un agent sans réponse par son PCO
  relanceAgent: 4,
  // OC-12 C2 (D28) : précision du motif d'une évacuation
  precisionEvacuation: 5,
  // OC-13 C5 (D41) : précision d'un point de situation envoyé au wali ou au ministre par l'autorité du plan
  pointSuperieur: 4,
  // L2 : précision du motif d'une délégation au représentant du wali ou du président de l'APC
  delegation: 4,
  // L4 : précision de l'emplacement ou du motif d'un poste de commandement (tente du PCO, poste fixe)
  posteCommandement: 4,
  // L4 (tâche A) : précision d'une demande d'agents et de moyens du PCO à son PCF, d'un refus du PCF, d'un message
  // entre PCF
  demandeInterne: 4,
  refusPcf: 4,
  messagePcf: 4,
  // Suite, tâche 8 : précision d'une décision d'un PCF
  decisionPcf: 4,
  // L4 (tâche C) : précision du motif d'une réquisition, de l'état d'un bien ou d'une personne à la restitution
  requisition: 4,
  restitution: 4,
  // L6 : précision de l'annulation d'un exercice et d'un bulletin de veille
  annulationExercice: 4,
  bulletinVeille: 4,
  // L6 (correction du 11/12, art. 47) : réserves de la Protection civile sur un exercice programmé
  avisExercice: 4,
  // L6 : précision de la levée d'un bulletin de veille
  leveeVeille: 3,
  // Lot 1 (18/12) : description du signalement d'exercice envoyé par le pilote
  signalementExercice: 4,
  // Suite 13, tâche 100 : intertitres de la synthèse de l'analyse des risques
  syntheseRisques: 5,
} as const;

export type GroupePhrases = keyof typeof GROUPES_PHRASES;

/** Clés i18n des phrases d'un groupe, dans l'ordre. */
export function clesPhrases(groupe: GroupePhrases): string[] {
  return Array.from({ length: GROUPES_PHRASES[groupe] }, (_, i) => `ph.${groupe}.${i + 1}`);
}

const FIN_DE_PHRASE = /[.!?;:،؛]$/;

/** Ajoute la phrase au texte, ou la retire si elle y est déjà. Sans effet si le texte dépasserait `max`. */
export function basculerPhrase(texte: string, phrase: string, max?: number): string {
  if (texte.includes(phrase)) {
    return texte
      .replace(phrase, "")
      .replace(/\.\s*\.+/g, ".")
      .replace(/^[\s.;،؛]+/, "")
      .replace(/[ \t]{2,}/g, " ")
      .trim();
  }
  const debut = texte.trimEnd();
  const suite = debut ? `${debut}${FIN_DE_PHRASE.test(debut) ? "" : "."} ${phrase}` : phrase;
  return max !== undefined && suite.length > max ? texte : suite;
}
