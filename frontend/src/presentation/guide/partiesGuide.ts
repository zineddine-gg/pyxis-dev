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

/** Agent, PCO et PCF : une fiche par module, le lien ouvre donc celle du module du compte. */
const ROLES_D_UN_MODULE = ["agent", "pco", "pcf"];

export function lienDuGuide(role?: RoleCode | null, module?: number | null): string {
  const partie = role ? PARTIE_DU_GUIDE[role] : undefined;
  if (!partie) return GUIDE_PATH;
  if (module && ROLES_D_UN_MODULE.includes(partie)) return `${GUIDE_PATH}?module=${module}&role=${partie}`;
  return `${GUIDE_PATH}?role=${partie}`;
}
