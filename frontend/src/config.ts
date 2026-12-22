// Path of the citizen dashboard in the React app.
// Used after login ("Se connecter") and registration.
export const DASHBOARD_PATH = "/dashboard";

// Authentication pages.
// "Se connecter" → /login, "Créer un compte" → /register.
export const LOGIN_PATH = "/login";
export const REGISTER_PATH = "/register";
export const ACCESS_DENIED_PATH = "/acces-refuse";
// Sprint 6 (D9) : page d'attente d'un compte créé sans rôle (ses accès viennent avec sa désignation).
export const COMPTE_EN_ATTENTE_PATH = "/compte-en-attente";
export const FORGOT_PASSWORD_PATH = "/forgot-password";

// Espace citoyen : signaler et suivre ses signalements (branchés sur l'API).
export const SUBMIT_REPORT_PATH = "/signaler";
export const MY_REPORTS_PATH = "/mes-signalements";
// Suite 4, tâche 27 : « Mes données » (loi 25-11).
export const MES_DONNEES_PATH = "/mes-donnees";
// Tâche 61 : pages légales, publiques, liées en bas de chaque écran.
export const MENTIONS_LEGALES_PATH = "/mentions-legales";
export const CONFIDENTIALITE_PATH = "/confidentialite";
export const CONDITIONS_PATH = "/conditions-utilisation";
export const COOKIES_PATH = "/cookies";
// Suite 12, tâche 96 : guide d'utilisation, public, lié depuis l'accueil et le bas de chaque écran.
export const GUIDE_PATH = "/guide";
/** Section des zones interdites d'accès dans la page des alertes (OC-12 C4, D30). */
export const ZONES_INTERDITES_ANCRE = "zones-interdites";
export const ZONES_INTERDITES_PATH = `/alerts#${ZONES_INTERDITES_ANCRE}`;
/** Section des évacuations en cours, en tête de la page des alertes (décret 19-59, art. 16). */
export const EVACUATIONS_ANCRE = "evacuations";
export const EVACUATIONS_PATH = `/alerts#${EVACUATIONS_ANCRE}`;
export const ASSISTANT_PATH = "/assistant";

// Espaces professionnel (rôles de la chaîne ORSEC) et administrateur : connexion dédiée, même compte.
export const RESP_LOGIN_PATH = "/responsable/login";
export const RESP_DASHBOARD_PATH = "/pro";
export const ADMIN_LOGIN_PATH = "/admin/login";
export const ADMIN_DASHBOARD_PATH = "/pro";

// API FastAPI (dossier backend/). Vide par défaut : en développement, Vite redirige /api
// vers http://127.0.0.1:8000 (voir vite.config.ts). VITE_API_URL permet de pointer ailleurs.
export const API_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
