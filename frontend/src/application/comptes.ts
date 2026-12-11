// Cas d'usage de l'administrateur : comptes et attribution des rôles.

import { usersApi } from "../data/authApi";
import type { AccountInput, AccountUpdate, RoleCode } from "../domain/auth";
import { useAsync } from "./useAsync";

export function useComptes(filtres: { q?: string; role?: RoleCode | ""; actif?: boolean }) {
  const { q, role, actif } = filtres;
  return useAsync(() => usersApi.list({ q, role: role || undefined, actif }), [q, role, actif]);
}

export function useRoles() {
  return useAsync(() => usersApi.roles(), []);
}

export const compteActions = {
  creer: (input: AccountInput) => usersApi.create(input),
  modifier: (id: number, changes: AccountUpdate) => usersApi.update(id, changes),
  desactiver: (id: number) => usersApi.update(id, { actif: false }),
  reactiver: (id: number) => usersApi.update(id, { actif: true }),
};
