import type { CompteRenduAttendu, Intervention, Plan } from "./orsec";

/**
 * Suggestions déterministes pour une intervention hors de contrôle (EQ02-409).
 * Aucune IA, aucun appel réseau, aucune modification : uniquement l'état enregistré.
 */
export function suggestionsHorsControle(intervention: Intervention): string[] {
  if (intervention.etat !== "hors_controle") return [];

  if (intervention.demande?.etat === "en_attente") {
    return ["Suivre la décision du président de l’APC ; relancer la demande si elle reste sans réponse."];
  }
  if (intervention.demande?.etat === "acceptee") {
    return ["Demande acceptée : vérifier le déclenchement du plan ORSEC et suivre les comptes rendus des modules mobilisés."];
  }
  if (intervention.demande?.etat === "refusee") {
    return ["Demande refusée : examiner le motif du refus avant de reformuler une demande ou de poursuivre avec les moyens du module."];
  }
  if (intervention.pcf_saisi_le) {
    return ["Le PCF a été prévenu : suivre sa saisine du président de l’APC pour le déclenchement du plan ORSEC."];
  }
  // Ni demande ni PCF enregistré : ne pas affirmer qu'un plan couvre la commune, le faire vérifier.
  return ["Aucune demande n’est enregistrée : vérifier si un plan ORSEC couvre déjà la commune ; sinon, faire saisir le président de l’APC par le PCF."];
}

function moduleDe(compteRendu: CompteRenduAttendu): string {
  const autorite = compteRendu.autorite ? ` (${compteRendu.autorite})` : "";
  return `M${compteRendu.module_numero} · ${compteRendu.module_nom}${autorite}`;
}

/**
 * Suggestions déterministes pour un plan en phase de relèvement (EQ02-409).
 * Elles rappellent ce qui manque avant la levée, sans jamais lever le plan.
 */
export function suggestionsRelevement(plan: Plan): string[] {
  if (plan.phase !== "rehabilitation") return [];

  const manquants = plan.comptes_rendus.filter((compteRendu) => compteRendu.etat !== "remis");
  const sansPcf = [...new Set(manquants.filter((compteRendu) => !compteRendu.pcf).map(moduleDe))];
  const suggestions: string[] = [];

  if (sansPcf.length > 0) {
    suggestions.push(
      `Aucun PCF n’est désigné pour ${sansPcf.join(", ")} : sans rédacteur, la remise du compte rendu ne peut pas être assurée.`
    );
  }

  if (manquants.length > 0) {
    const liste = (phase: "urgence" | "rehabilitation") =>
      manquants
        .filter((compteRendu) => compteRendu.phase === phase)
        .map((compteRendu) => `M${compteRendu.module_numero}`)
        .join(", ");
    const details = [
      liste("urgence") ? `urgence : ${liste("urgence")}` : null,
      liste("rehabilitation") ? `relèvement : ${liste("rehabilitation")}` : null,
    ]
      .filter(Boolean)
      .join(" ; ");
    suggestions.push(`Comptes rendus manquants — ${details}. La levée du plan dépend de leur remise.`);
  } else if (plan.comptes_rendus.length === 0) {
    suggestions.push("Aucun compte rendu attendu n’est enregistré : vérifier la configuration du plan avant d’envisager la levée.");
  } else if (plan.levee_possible) {
    suggestions.push("Tous les comptes rendus requis sont remis : l’autorité peut examiner la levée du plan, sans qu’elle soit automatique.");
  } else if (plan.levee_raison) {
    suggestions.push(plan.levee_raison);
  }

  return suggestions;
}
