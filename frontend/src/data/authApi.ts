import type { AccountInput, AccountUpdate, RegisterInput, RoleInfo, User } from "../domain/auth";
import { request } from "./http";

type TokenResponse = { access_token: string; token_type: string; utilisateur: User };

export const authApi = {
  login: (email: string, mot_de_passe: string) =>
    request<TokenResponse>("/api/auth/login", { method: "POST", json: { email, mot_de_passe } }),
  register: (input: RegisterInput) =>
    request<TokenResponse>("/api/auth/register", { method: "POST", json: input }),
  me: () => request<User>("/api/auth/me"),
  /** Le citoyen indique sa commune pour recevoir les consignes. */
  setCommune: (commune_id: number | null) =>
    request<User>("/api/auth/me/commune", { method: "PATCH", json: { commune_id } }),
  /** L'agent de module indique s'il est disponible. */
  setDisponibilite: (disponible: boolean) =>
    request<User>("/api/agents/moi/disponibilite", { method: "PATCH", json: { disponible } }),
};

export const usersApi = {
  list: (filters: { q?: string; role?: string; actif?: boolean } = {}) =>
    request<User[]>("/api/utilisateurs", { query: filters }),
  create: (input: AccountInput) => request<User>("/api/utilisateurs", { method: "POST", json: input }),
  update: (id: number, changes: AccountUpdate) =>
    request<User>(`/api/utilisateurs/${id}`, { method: "PATCH", json: changes }),
  roles: () => request<RoleInfo[]>("/api/roles"),
};
