import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { authApi } from "../../data/authApi";
import { ApiError, reseau, tokenStore } from "../../data/http";
import { definirProprietaire, effacerDonneesHorsLigne, memoire, proprietaire } from "../../data/horsLigne";
import type { RegisterInput, User } from "../../domain/auth";
import { demarrerSynchronisation, prechargerCitoyen } from "../horsLigne";
import { fileSignalements } from "../../data/fileSignalements";
import { demarrerEnvoiSignalements } from "../fileSignalements";
import { partagePosition } from "../interdictions";
import { AuthContext, type AuthState } from "./useAuth";

/**
 * Hors ligne (BF22, D8) : le compte connecté garde ses données sur le téléphone, et seulement les siennes ; un autre
 * compte efface celles du précédent. Suite 12, tâche 95 : d'abord l'agent de module seul, maintenant tous les comptes.
 */
function rattacher(user: User): void {
  // Rôle changé (désignation, retrait) : les copies de l'ancien rôle ne restent pas sur le téléphone.
  const avant = memoire.get<User>("profil");
  if (avant && avant.data.id === user.id && avant.data.role_code !== user.role_code) effacerDonneesHorsLigne();
  definirProprietaire(user.id);
  memoire.set("profil", user);
}

// Session de l'utilisateur : le jeton est conservé, le profil est rechargé depuis l'API au démarrage.
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthState["status"]>(() => (tokenStore.get() ? "loading" : "ready"));

  useEffect(() => {
    // Jeton expiré ou compte désactivé pendant la navigation : on repasse en visiteur.
    tokenStore.onUnauthorized(() => setUser(null));
    return () => tokenStore.onUnauthorized(null);
  }, []);

  useEffect(() => {
    if (!tokenStore.get()) return;
    let alive = true;
    authApi
      .me()
      .then((me) => {
        if (!alive) return;
        rattacher(me);
        setUser(me);
      })
      .catch((err: unknown) => {
        // Sans réseau : le compte retrouve son profil gardé et consulte ses données (BF22 ; tous les comptes, tâche 95).
        const gardee = memoire.get<User>("profil");
        if (err instanceof ApiError && err.status === 0 && gardee && gardee.data.id === proprietaire()) {
          if (alive) setUser(gardee.data);
          return;
        }
        // Profil impossible à recharger : la session est abandonnée.
        tokenStore.clear();
      })
      .finally(() => alive && setStatus("ready"));
    return () => {
      alive = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string, remember = true) => {
    const res = await authApi.login(email, password);
    tokenStore.set(res.access_token, remember);
    // OC-10 : le profil complet (semestre en cours, désignation, droits de préparation) vient de GET /api/auth/me ;
    // sans réponse, celui de la connexion suffit.
    const moi = await authApi.me().catch(() => res.utilisateur);
    rattacher(moi);
    setUser(moi);
    return moi;
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    const res = await authApi.register(input);
    tokenStore.set(res.access_token);
    rattacher(res.utilisateur);
    setUser(res.utilisateur);
    return res.utilisateur;
  }, []);

  // Déconnexion : le jeton, les données gardées et les envois en attente sont effacés du téléphone (D8).
  const logout = useCallback(() => {
    effacerDonneesHorsLigne();
    // Suite 11, tâche 86 : les signalements en attente du compte sont effacés du téléphone (téléphone partagé).
    void fileSignalements.effacer();
    // D30 : l'accord de partage de la position appartient au compte qui se déconnecte ; il est effacé.
    partagePosition.oublier();
    tokenStore.clear();
    setUser(null);
  }, []);

  // D30 : l'accord de partage de la position est celui du compte connecté (ou du visiteur, pour l'onglet).
  const compteId = user?.id ?? null;
  useEffect(() => partagePosition.changerDeCompte(compteId), [compteId]);

  // Envois en attente (tous les comptes depuis la suite 12, tâche 95) : ils partent seuls au retour du réseau.
  const compteConnecte = user?.id ?? null;
  useEffect(() => (compteConnecte === null ? undefined : demarrerSynchronisation()), [compteConnecte]);
  // Suite 11, tâche 86 : signalements du citoyen faits sans réseau, envoyés seuls au retour du réseau.
  const citoyenId = user?.role_code === "citoyen" ? user.id : null;
  useEffect(() => (citoyenId === null ? undefined : demarrerEnvoiSignalements(citoyenId)), [citoyenId]);
  // Suite 12, tâche 95 : consignes, abris et zones du citoyen gardés sur l'appareil dès la connexion.
  const communeCitoyen = user?.role_code === "citoyen" ? (user.territoire_id ?? null) : null;
  useEffect(() => {
    if (citoyenId !== null && reseau.joignable()) prechargerCitoyen(communeCitoyen);
  }, [citoyenId, communeCitoyen]);

  // Profil relu pendant la session (bascule de semestre, désignation, numéros modifiés).
  // - Rôle ou compte changé : les données hors ligne suivent (un agent qui perd son rôle les efface, un compte qui
  //   devient agent commence à garder les siennes).
  // - Profil partiel (réponse d'une modification, sans les champs OC-10) : complété avec le profil déjà connu.
  const userRef = useRef<User | null>(null);
  useEffect(() => {
    userRef.current = user;
  }, [user]);
  const updateUser = useCallback((next: User) => {
    const avant = userRef.current;
    const fusion = avant && avant.id === next.id ? { ...avant, ...next } : next;
    if (!avant || avant.id !== fusion.id || avant.role_code !== fusion.role_code) rattacher(fusion);
    userRef.current = fusion;
    setUser(fusion);
  }, []);

  const value = useMemo<AuthState>(
    () => ({ user, status, login, register, logout, updateUser }),
    [user, status, login, register, logout, updateUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
