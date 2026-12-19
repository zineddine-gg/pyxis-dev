// Styles de la coque en premier, comme dans le front de l'équipe : les pages peuvent ensuite les préciser.
import "./presentation/styles/App.css";
import "./presentation/styles/cadm.css";
import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router";
import { useI18n } from "./application/i18n";
import {
  ACCESS_DENIED_PATH,
  ADMIN_LOGIN_PATH,
  ASSISTANT_PATH,
  COMPTE_EN_ATTENTE_PATH,
  CONDITIONS_PATH,
  CONFIDENTIALITE_PATH,
  COOKIES_PATH,
  DASHBOARD_PATH,
  FORGOT_PASSWORD_PATH,
  LOGIN_PATH,
  MENTIONS_LEGALES_PATH,
  MES_DONNEES_PATH,
  MY_REPORTS_PATH,
  REGISTER_PATH,
  RESP_LOGIN_PATH,
  SUBMIT_REPORT_PATH,
} from "./config";
import { RequireAuth, RequirePermission } from "./presentation/layouts/guards";
import CitizenLayout from "./presentation/layouts/CitizenLayout";
import { ConditionsPage, ConfidentialitePage, CookiesPage, MentionsLegalesPage } from "./presentation/legal/PagesLegales";
// La landing est écrite en JSX sans déclarations de types.
// @ts-expect-error No declaration file is available for this JSX module.
import Landing from "./presentation/landing/Landing";
import AccessDeniedPage from "./presentation/pages/auth/AccessDeniedPage";
import AdminLoginPage from "./presentation/pages/auth/AdminLoginPage";
import CompteEnAttentePage from "./presentation/pages/auth/CompteEnAttentePage";
import ForgotPasswordPage from "./presentation/pages/auth/ForgotPasswordPage";
import LoginPage from "./presentation/pages/auth/LoginPage";
import RegisterPage from "./presentation/pages/auth/RegisterPage";
import RespLoginPage from "./presentation/pages/auth/RespLoginPage";
import AlertsPage from "./presentation/pages/citizen/AlertsPage";
import ConsignesPage from "./presentation/pages/citizen/ConsignesPage";
import ContactsPage from "./presentation/pages/citizen/ContactsPage";
import EventsPage from "./presentation/pages/citizen/EventsPage";
import HomePage from "./presentation/pages/citizen/HomePage";
import MesDonneesPage from "./presentation/pages/citizen/MesDonneesPage";
import SheltersPage from "./presentation/pages/citizen/SheltersPage";
import MySignalementsPage from "./presentation/pages/signalements/MySignalementsPage";
import ReportFormPage from "./presentation/pages/signalements/ReportFormPage";
import { PRO_ROUTES } from "./presentation/pro/menu";
import AccountsPage, { NouveauComptePage } from "./presentation/pro/pages/AccountsPage";
import {
  CommuneAjoutPage,
  HistoriquePage,
  ModulesPage,
  OrganismeAjoutPage,
  ParametresPage,
  TerritoiresPage,
  TypesPage,
  VoisinagePage,
} from "./presentation/pro/pages/AdminPages";
import { AgentsModulePage, AppelsPage, TachesPage } from "./presentation/pro/pages/AgentPages";
import AlertesModulePage from "./presentation/pro/pages/AlertesModulePage";
import CommissionPage from "./presentation/pro/pages/CommissionPage";
import ComptesRendusPage from "./presentation/pro/pages/ComptesRendusPage";
import ConsultationPlanPage from "./presentation/pro/pages/ConsultationPlanPage";
import ScenariosExercicePage from "./presentation/pro/pages/ScenariosExercicePage";
import CoordinationSecuritePage from "./presentation/pro/pages/CoordinationSecuritePage";
import EchangesInformationPage from "./presentation/pro/pages/EchangesInformationPage";
import EvacuationsPage from "./presentation/pro/pages/EvacuationsPage";
import PointsSuperieursPage from "./presentation/pro/pages/PointsSuperieursPage";
import DemandesComptesPage from "./presentation/pro/pages/DemandesComptesPage";
import DesignationsPage from "./presentation/pro/pages/DesignationsPage";
import DemandesPage from "./presentation/pro/pages/DemandesPage";
import DonneesPersonnellesPage from "./presentation/pro/pages/DonneesPersonnellesPage";
import FicheModulePage from "./presentation/pro/pages/FicheModulePage";
import ProHomePage from "./presentation/pro/pages/HomePage";
import InterventionsPage from "./presentation/pro/pages/InterventionsPage";
import KpiPage from "./presentation/pro/pages/KpiPage";
import MonEquipePage from "./presentation/pro/pages/MonEquipePage";
import MoyensPage from "./presentation/pro/pages/MoyensPage";
import PlanConsolePage from "./presentation/pro/pages/PlanConsolePage";
// Suite 10, tâche 71 : onglets « Plans réels » et « Plans d'exercice » de la partie « Plan ORSEC ».
import PlansListePage from "./presentation/pro/pages/PlansListePage";
import ProfilPage from "./presentation/pro/pages/ProfilPage";
import RapportsPage from "./presentation/pro/pages/RapportsPage";
import RedactionPage from "./presentation/pro/pages/RedactionPage";
import SemestresPage, { HorlogePage, RetardsPage } from "./presentation/pro/pages/SemestresPages";
import SituationPage from "./presentation/pro/pages/SituationPage";
import TableauSituationPage from "./presentation/pro/pages/TableauSituationPage";
import ZonesRisquePage from "./presentation/pro/pages/ZonesRisquePage";
import ZonesSurveilleesPage from "./presentation/pro/pages/ZonesSurveilleesPage";
import ExercicesPage from "./presentation/pro/pages/ExercicesPage";
import NotesExercicePage from "./presentation/pro/pages/NotesExercicePage";
import VeillePage from "./presentation/pro/pages/VeillePage";
// L6, partie soumise à un ordre de changement (module 7) : une ligne ici et une dans PRO_PAGES à retirer si refusé.
import HebergementPage from "./presentation/pro/pages/HebergementPage";
import ZonesInterditesPage from "./presentation/pro/pages/ZonesInterditesPage";
import InondationPage from "./presentation/pro/pages/InondationPage";
import ProLayout from "./presentation/pro/ProLayout";
// Allègement du 17/12 : espace d'un plan actif (onglets du plan à la place du menu).
import EspacePlanPage from "./presentation/pro/pages/EspacePlanPage";

// Pages de l'espace pro (OC-04) ; la permission exigée est celle de l'entrée de menu correspondante.
const PRO_PAGES: Record<string, ReactNode> = {
  taches: <TachesPage />,
  appels: <AppelsPage />,
  alertes: <AlertesModulePage />,
  interventions: <InterventionsPage />,
  agents: <AgentsModulePage />,
  moyens: <MoyensPage />,
  situation: <SituationPage />,
  "tableau-situation": <TableauSituationPage />,
  demandes: <DemandesPage />,
  plans: <PlanConsolePage />,
  "plans-reels": <PlansListePage exercice={false} />,
  "plans-exercice": <PlansListePage exercice />,
  comptes: <AccountsPage />,
  "comptes/nouveau": <NouveauComptePage />,
  "comptes/demandes": <DemandesComptesPage />,
  territoires: <TerritoiresPage />,
  "territoires/ajouter": <CommuneAjoutPage />,
  "territoires/voisinage": <VoisinagePage />,
  modules: <ModulesPage />,
  "modules/organisme": <OrganismeAjoutPage />,
  "modules/types": <TypesPage />,
  parametres: <ParametresPage />,
  "donnees-personnelles": <DonneesPersonnellesPage />,
  historique: <HistoriquePage />,
  redaction: <RedactionPage />,
  consultation: <ConsultationPlanPage />,
  "scenarios-exercice": <ScenariosExercicePage />,
  // OC-12 C1 (D27) : commission du plan ORSEC (convocation, pointage, remarques des modules, procès-verbal).
  commission: <CommissionPage />,
  fiche: <FicheModulePage />,
  rapports: <RapportsPage />,
  "comptes-rendus": <ComptesRendusPage />,
  "zones-risque": <ZonesRisquePage />,
  // OC-12 C3 (D29) : état de surveillance des zones ; OC-12 C5 (D31) : coordination de l'intervention (Protection civile et modules engagés).
  "zones-surveillees": <ZonesSurveilleesPage />,
  exercices: <ExercicesPage />,
  "notes-exercice": <NotesExercicePage />,
  veille: <VeillePage />,
  hebergement: <HebergementPage />,
  // OC-12 C4 (D30) : zones interdites confiées au module 2 (prise en charge, mesures, agents).
  "zones-interdites": <ZonesInterditesPage />,
  "coordination-securite": <CoordinationSecuritePage />,
  // OC-12 C2 (D28) : évacuations proposées par la Protection civile, décidées par l'autorité, transmises aux modules.
  evacuations: <EvacuationsPage />,
  // OC-13 C5 (D41) : points de situation envoyés au wali (plan communal) ou au ministre (plan de wilaya).
  "points-superieurs": <PointsSuperieursPage />,
  communication: <EchangesInformationPage />,
  inondation: <InondationPage />,
  kpi: <KpiPage />,
  // OC-10 : désignations (secrétaire général), mon équipe (directeur), semestres (historique, retards, horloge).
  designations: <DesignationsPage />,
  equipe: <MonEquipePage />,
  semestres: <SemestresPage />,
  "semestres/retards": <RetardsPage />,
  "semestres/horloge": <HorlogePage />,
};

function App() {
  const { t } = useI18n();

  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path={LOGIN_PATH} element={<LoginPage />} />
      <Route path={REGISTER_PATH} element={<RegisterPage />} />
      <Route path={FORGOT_PASSWORD_PATH} element={<ForgotPasswordPage />} />
      <Route path={RESP_LOGIN_PATH} element={<RespLoginPage />} />
      <Route path={ADMIN_LOGIN_PATH} element={<AdminLoginPage />} />
      <Route path={ACCESS_DENIED_PATH} element={<AccessDeniedPage />} />
      {/* Sprint 6 (D9) : compte créé sans rôle, en attente de désignation ; les espaces de rôle le renvoient ici. */}
      <Route path={COMPTE_EN_ATTENTE_PATH} element={<CompteEnAttentePage />} />
      {/* Tâche 61 : pages légales, publiques (sans compte), liées en bas de chaque écran. */}
      <Route path={MENTIONS_LEGALES_PATH} element={<MentionsLegalesPage />} />
      <Route path={CONFIDENTIALITE_PATH} element={<ConfidentialitePage />} />
      <Route path={CONDITIONS_PATH} element={<ConditionsPage />} />
      <Route path={COOKIES_PATH} element={<CookiesPage />} />
      {/* Adresses du front de l'équipe : même compte, mêmes écrans. */}
      <Route path="/responsable/*" element={<Navigate to="/pro" replace />} />
      <Route path="/admin/*" element={<Navigate to="/pro" replace />} />

      {/* Espaces professionnel et administrateur : un menu par rôle, chaque page protégée par sa permission (et par l'API). */}
      <Route path="/pro" element={<ProLayout />}>
        <Route index element={<ProHomePage />} />
        {PRO_ROUTES.map((route) => (
          <Route
            key={route.path}
            path={route.path}
            element={<RequirePermission perms={route.perms}>{PRO_PAGES[route.path]}</RequirePermission>}
          />
        ))}
        {/* Espace d'un plan actif (autorité ou son représentant, PCF, PCO d'un module mobilisé) : onglet et vue dans le
            chemin. Le serveur reste juge de chaque lecture. */}
        <Route
          path="plan-actif/:planId/:onglet?/:vue?"
          element={
            <RequirePermission perms={["plan:lire"]}>
              <EspacePlanPage />
            </RequirePermission>
          }
        />
        {/* Mes numéros d'urgence : ouvert à tout l'espace professionnel. */}
        <Route path="profil" element={<ProfilPage />} />
        <Route path="mes-donnees" element={<MesDonneesPage />} />
        {/* Ancienne adresse de la table « type → modules », désormais sous « Modules ». */}
        <Route path="types" element={<Navigate to="/pro/modules/types" replace />} />
        <Route path="*" element={<Navigate to="/pro" replace />} />
      </Route>

      <Route element={<CitizenLayout />}>
        <Route path={DASHBOARD_PATH} element={<HomePage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/resources" element={<SheltersPage />} />
        <Route path="/consignes" element={<ConsignesPage />} />
        <Route path="/contacts" element={<ContactsPage />} />
        {/* L'assistant s'ouvre en fenêtre depuis la barre du haut, comme dans le front de l'équipe. */}
        <Route path={ASSISTANT_PATH} element={<Navigate to={DASHBOARD_PATH} replace />} />
        <Route path="/events" element={<EventsPage />} />
        {/* Suite 4, tâche 27 : chacun voit et télécharge ses données (loi 18-07, art. 34 et 35). */}
        <Route path={MES_DONNEES_PATH} element={<RequireAuth><MesDonneesPage /></RequireAuth>} />
        <Route
          path={SUBMIT_REPORT_PATH}
          element={
            <RequirePermission perms={["signalement:creer"]}>
              <ReportFormPage />
            </RequirePermission>
          }
        />
        <Route path="/submit-alert" element={<Navigate to={SUBMIT_REPORT_PATH} replace />} />
        <Route path="/my-reports" element={<Navigate to={MY_REPORTS_PATH} replace />} />
        <Route
          path={MY_REPORTS_PATH}
          element={
            <RequirePermission perms={["signalement:lire_propres"]}>
              <MySignalementsPage />
            </RequirePermission>
          }
        />
        <Route
          path={`${MY_REPORTS_PATH}/:id`}
          element={
            <RequirePermission perms={["signalement:lire_propres"]}>
              <MySignalementsPage />
            </RequirePermission>
          }
        />
        <Route path="*" element={<h1>{t("nav.notFound")}</h1>} />
      </Route>
    </Routes>
  );
}

export default App;
