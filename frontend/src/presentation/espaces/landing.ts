// Suite 11, tâche 89a : espace « accueil » (landing, connexion, pages légales), chargé à la demande par App.tsx.
// Les cartes (Leaflet) restent à part : elles ne se chargent que quand un écran les affiche.

export { ConditionsPage, ConfidentialitePage, CookiesPage, MentionsLegalesPage } from "../legal/PagesLegales";
// @ts-expect-error No declaration file is available for this JSX module.
export { default as Landing } from "../landing/Landing";
export { default as GuidePage } from "../guide/GuidePage";
export { default as AccessDeniedPage } from "../pages/auth/AccessDeniedPage";
export { default as AdminLoginPage } from "../pages/auth/AdminLoginPage";
export { default as CompteEnAttentePage } from "../pages/auth/CompteEnAttentePage";
export { default as ForgotPasswordPage } from "../pages/auth/ForgotPasswordPage";
export { default as LoginPage } from "../pages/auth/LoginPage";
export { default as RegisterPage } from "../pages/auth/RegisterPage";
export { default as RespLoginPage } from "../pages/auth/RespLoginPage";
