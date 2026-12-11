// Déconnexion de l'espace pro : prévient s'il reste des actions faites sans réseau, puis revient à la page de connexion.

import { useNavigate } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { ADMIN_LOGIN_PATH, RESP_LOGIN_PATH } from "../../config";
import { fileEnvois } from "../../data/horsLigne";

export function useDeconnexion(): () => void {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const admin = user?.role_code === "admin";
  return () => {
    const attente = fileEnvois.lister().filter((e) => e.statut === "en_attente").length;
    if (
      attente > 0 &&
      !window.confirm(
        attente > 1
          ? `${attente} actions faites sans réseau n'ont pas encore été envoyées. En vous déconnectant, elles seront effacées du téléphone. Se déconnecter quand même ?`
          : "1 action faite sans réseau n'a pas encore été envoyée. En vous déconnectant, elle sera effacée du téléphone. Se déconnecter quand même ?",
      )
    )
      return;
    logout();
    navigate(admin ? ADMIN_LOGIN_PATH : RESP_LOGIN_PATH);
  };
}
