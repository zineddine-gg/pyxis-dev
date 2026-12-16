import { raisonLevee, type CompteRenduAttendu, type Intervention, type Plan } from "./orsec";

/** Traduction des textes (clés rec.* de application/i18n/traductions.ts, Suite 5). */
type Traduire = (cle: string, vars?: Record<string, string | number>) => string;

/**
 * Suggestions déterministes pour une intervention hors de contrôle (EQ02-409).
 * Aucune IA, aucun appel réseau, aucune modification : uniquement l'état enregistré.
 */
export function suggestionsHorsControle(intervention: Intervention, t: Traduire): string[] {
  if (intervention.etat !== "hors_controle") return [];

  // Plan déjà déclenché : plus rien à demander au président de l'APC, sauf l'escalade à la wilaya.
  if (intervention.plan_couvrant) {
    if (intervention.plan_couvrant.niveau !== "commune") return [];
    return [t(intervention.escalade_le ? "rec.escaladeDemandee" : "rec.planActif")];
  }
  if (intervention.demande?.etat === "en_attente") {
    return [t("rec.attente")];
  }
  if (intervention.demande?.etat === "acceptee") {
    return [t("rec.acceptee")];
  }
  if (intervention.demande?.etat === "refusee") {
    return [t("rec.refusee")];
  }
  if (intervention.pcf_saisi_le) {
    return [t("rec.pcfPrevenu")];
  }
  // Ni demande ni PCF enregistré : ne pas affirmer qu'un plan couvre la commune, le faire vérifier.
  return [t("rec.aucuneDemande")];
}

function moduleDe(compteRendu: CompteRenduAttendu): string {
  const autorite = compteRendu.autorite ? ` (${compteRendu.autorite})` : "";
  return `M${compteRendu.module_numero} · ${compteRendu.module_nom}${autorite}`;
}

/**
 * Suggestions déterministes pour un plan en phase de relèvement (EQ02-409).
 * Elles rappellent ce qui manque avant la levée, sans jamais lever le plan.
 */
export function suggestionsRelevement(plan: Plan, t: Traduire, lang = "fr"): string[] {
  if (plan.phase !== "rehabilitation") return [];

  const manquants = plan.comptes_rendus.filter((compteRendu) => compteRendu.etat !== "remis");
  const sansPcf = [...new Set(manquants.filter((compteRendu) => !compteRendu.pcf).map(moduleDe))];
  const suggestions: string[] = [];

  if (sansPcf.length > 0) {
    suggestions.push(
      t("rec.sansPcf", { modules: sansPcf.join(", ") }),
    );
  }

  if (manquants.length > 0) {
    const liste = (phase: "urgence" | "rehabilitation") =>
      manquants
        .filter((compteRendu) => compteRendu.phase === phase)
        .map((compteRendu) => `M${compteRendu.module_numero}`)
        .join(", ");
    const details = [
      liste("urgence") ? t("rec.urgence", { liste: liste("urgence") }) : null,
      liste("rehabilitation") ? t("rec.relevement", { liste: liste("rehabilitation") }) : null,
    ]
      .filter(Boolean)
      .join(" ; ");
    suggestions.push(t("rec.manquants", { details }));
  } else if (plan.comptes_rendus.length === 0) {
    suggestions.push(t("rec.aucunAttendu"));
  } else if (plan.levee_possible) {
    suggestions.push(t("rec.leveePossible"));
  } else if (plan.levee_raison) {
    suggestions.push(raisonLevee(plan, lang) ?? plan.levee_raison);
  }

  return suggestions;
}
