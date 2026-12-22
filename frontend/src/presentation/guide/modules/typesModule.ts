// EQ02-484 : fiches détaillées du guide, une par module et par rôle (agent, PCO, PCF). Une fiche suit l'ordre d'une
// crise : avant, à l'alerte, pendant le plan, après. Tout ce qui est écrit existe dans l'application ; les missions
// viennent de backend/app/modules/exercices/attendus.py (canevas ORSEC, décret 19-59, loi 24-04).
import { tx, type Capture, type Etape, type Texte } from "../guideContenu";

export type RoleModule = "agent" | "pco" | "pcf";
export const ROLES_DU_MODULE: RoleModule[] = ["agent", "pco", "pcf"];

export const NOMS_ROLES: Record<RoleModule, { nom: Texte; aide: Texte }> = {
  agent: { nom: { fr: "Agent", ar: "عون" }, aide: { fr: "Sur le terrain", ar: "في الميدان" } },
  pco: { nom: { fr: "PCO", ar: "PCO" }, aide: { fr: "Commande sur place", ar: "القيادة في عين المكان" } },
  pcf: { nom: { fr: "PCF", ar: "PCF" }, aide: { fr: "Dirige le module", ar: "يقود المقياس" } },
};

export type MomentGuide = "avant" | "alerte" | "plan" | "apres";
export const MOMENTS: MomentGuide[] = ["avant", "alerte", "plan", "apres"];

/** Captures d'un module : public/captures-guide/m<numéro>/<nom>.webp, prises avec les comptes de ce module. */
export const capturesDuModule =
  (numero: number) =>
  (nom: string, fr: string, ar: string): Capture => ({ fichier: `/captures-guide/m${numero}/${nom}.webp`, legende: tx(fr, ar) });

export type FicheRole = {
  court: Texte;
  mission: Texte;
  /** Compte de démonstration (affiché seulement en mode démo). */
  demo: string[];
  moments: Record<MomentGuide, Etape[]>;
  /** Ce que ce compte ne fait pas : la bonne personne est indiquée. */
  limites: Texte[];
};

export type ModuleGuide = {
  numero: number;
  /** Ce que fait le module dans le plan. */
  mission: Texte;
  fiches: Record<RoleModule, FicheRole>;
};
