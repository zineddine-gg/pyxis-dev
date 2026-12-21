// Suite 12, tâche 96 : adresse du guide ouvert sur la partie d'un rôle.
import { GUIDE_PATH } from "../../config";
import type { RoleCode } from "../../domain/auth";

/** Partie du guide pour chaque rôle de l'application (identifiants de ROLES dans guideContenu.ts). */
export const PARTIE_DU_GUIDE: Partial<Record<RoleCode, string>> = {
  citoyen: "citoyen",
  agent_module: "agent",
  responsable_module: "pco",
  directeur_module: "pcf",
  president_apc: "apc",
  wali: "wali",
  ministre: "ministre",
  secretaire_general: "sg",
  veille: "veille",
  admin: "admin",
};

export function lienDuGuide(role?: RoleCode | null): string {
  const partie = role ? PARTIE_DU_GUIDE[role] : undefined;
  return partie ? `${GUIDE_PATH}?role=${partie}` : GUIDE_PATH;
}
