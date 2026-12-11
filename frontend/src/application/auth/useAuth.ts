import { createContext, useContext } from "react";
import type { RegisterInput, User } from "../../domain/auth";

export type AuthState = {
  user: User | null;
  /** « loading » tant que le profil n'a pas été rechargé depuis l'API. */
  status: "loading" | "ready";
  /** `remember` : garder la session après la fermeture du navigateur (« Se souvenir de moi »). */
  login: (email: string, password: string, remember?: boolean) => Promise<User>;
  register: (input: RegisterInput) => Promise<User>;
  logout: () => void;
  /** Remplace le profil après une modification (disponibilité, commune…). */
  updateUser: (user: User) => void;
};

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth must be used inside AuthProvider");
  return auth;
}
