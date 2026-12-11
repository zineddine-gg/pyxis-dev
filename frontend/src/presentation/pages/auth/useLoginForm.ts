// Logique commune aux trois pages de connexion (citoyen, professionnel, administrateur) : un seul compte, une seule
// API ; chaque page n'accepte que les rôles de son espace et redirige vers l'écran du rôle.

import { useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { errorMessage } from "../../../application/useAsync";
import { homePathFor, type User } from "../../../domain/auth";

export function useLoginForm(accept: (user: User) => boolean = () => true, refusal = "") {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, logout } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [leaving, setLeaving] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (leaving) return;
    setError(null);
    setPending(true);
    try {
      const user = await login(email, password, remember);
      if (!accept(user)) {
        logout();
        setError(refusal);
        return;
      }
      // Retour à la page demandée (ex. /signaler) si elle avait été bloquée, sinon l'écran du rôle.
      const from = (location.state as { from?: string } | null)?.from;
      setLeaving(true);
      window.setTimeout(() => navigate(from ?? homePathFor(user), { replace: true }), 220);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  function pick(mail: string, pwd: string) {
    setEmail(mail);
    setPassword(pwd);
    setError(null);
  }

  return { email, setEmail, password, setPassword, remember, setRemember, error, pending, leaving, handleSubmit, pick };
}
