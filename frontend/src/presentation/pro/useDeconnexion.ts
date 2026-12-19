// Déconnexion de l'espace pro : prévient s'il reste des actions faites sans réseau, puis revient à la page de connexion.
// Suite 11, tâche 89b : la question passe par la fenêtre traduite (français ou arabe).

import { useNavigate } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { ADMIN_LOGIN_PATH, RESP_LOGIN_PATH } from "../../config";
import { fileEnvois } from "../../data/horsLigne";
import { useConfirmer } from "./useConfirmer";

export function useDeconnexion(): () => void {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const { t } = useI18n();
  const confirmer = useConfirmer();
  const admin = user?.role_code === "admin";
  return () => {
    void (async () => {
      const attente = fileEnvois.lister().filter((e) => e.statut === "en_attente").length;
      if (
        attente > 0 &&
        !(await confirmer(attente > 1 ? t("s11.deco.attenteN", { n: attente }) : t("s11.deco.attente1"), {
          danger: true,
          confirmer: t("s11.deco.quandMeme"),
        }))
      )
        return;
      logout();
      navigate(admin ? ADMIN_LOGIN_PATH : RESP_LOGIN_PATH);
    })();
  };
}
