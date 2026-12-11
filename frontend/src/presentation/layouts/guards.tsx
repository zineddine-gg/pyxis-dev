import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { ACCESS_DENIED_PATH, COMPTE_EN_ATTENTE_PATH, LOGIN_PATH } from "../../config";
import { can, isSansRole, prepare, type Permission } from "../../domain/auth";

function SessionLoading() {
  const { t } = useI18n();
  return (
    <p className="session-loading" role="status">
      {t("auth.loading")}
    </p>
  );
}

/** Page réservée aux personnes connectées : sinon, passage par la connexion puis retour ici. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <SessionLoading />;
  if (!user) return <Navigate to={LOGIN_PATH} replace state={{ from: location.pathname }} />;
  return <>{children}</>;
}

/** Page réservée à certains rôles. L'API refuse de toute façon les appels non autorisés (403). */
export function RequirePermission({ perms, children }: { perms: Permission[]; children: ReactNode }) {
  const { user, status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <SessionLoading />;
  if (!user) return <Navigate to={LOGIN_PATH} replace state={{ from: location.pathname }} />;
  // Compte sans rôle (D9) : aucun écran de rôle avant sa désignation, il revient à sa page d'attente ; sauf le
  // directeur désigné pour le prochain semestre (OC-10), qui ouvre les écrans de ses droits de préparation.
  if (isSansRole(user) && !prepare(user)) return <Navigate to={COMPTE_EN_ATTENTE_PATH} replace />;
  if (!can(user, ...perms)) return <Navigate to={ACCESS_DENIED_PATH} replace state={{ from: location.pathname }} />;
  return <>{children}</>;
}
