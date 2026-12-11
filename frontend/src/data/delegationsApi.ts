// Accès à l'API des délégations (L2) : le wali ou le président de l'APC désigne son représentant pour la conduite de
// la crise (décret 19-59, art. 29 et 36).

import type { CompteDelegable, DelegationAutorite, DelegationInput } from "../domain/delegations";
import { request } from "./http";

export const delegationsApi = {
  /** Autorité : les délégations de son territoire ; autre compte : celles dont il est le représentant. */
  liste: () => request<DelegationAutorite[]>("/api/delegations"),
  candidats: () => request<CompteDelegable[]>("/api/delegations/candidats"),
  creer: (input: DelegationInput) => request<DelegationAutorite>("/api/delegations", { method: "POST", json: input }),
  revoquer: (id: number) => request<DelegationAutorite>(`/api/delegations/${id}/revoquer`, { method: "POST", json: {} }),
};
