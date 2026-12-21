// Styles de la coque en premier, comme dans le front de l'équipe : les pages peuvent ensuite les préciser.
import "./presentation/styles/App.css";
import "./presentation/styles/cadm.css";
import { lazy, Suspense, type ComponentType, type ReactNode } from "react";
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
  GUIDE_PATH,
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
import { PageEnChargement, SansReseau } from "./presentation/components/aLaDemande";
import { BandeauInstallation } from "./presentation/components/BandeauInstallation";
import { CHARGER } from "./presentation/espaces/charger";
import { PRO_ROUTES } from "./presentation/pro/menu";

// Suite 11, tâche 89a : chargement plus léger. Chaque espace (accueil, citoyen, pro, administrateur) est un fichier
// chargé la première fois qu'on y entre ; les cartes, à part, quand un écran les affiche.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const page = <K extends string>(charger: () => Promise<Record<K, ComponentType<any>>>, nom: K) =>
  lazy(() => charger().then((m) => ({ default: m[nom] })));
const CitizenLayout = page(CHARGER.citoyen, "CitizenLayout");
const ConditionsPage = page(CHARGER.landing, "ConditionsPage");
const ConfidentialitePage = page(CHARGER.landing, "ConfidentialitePage");
const CookiesPage = page(CHARGER.landing, "CookiesPage");
const GuidePage = page(CHARGER.landing, "GuidePage");
const MentionsLegalesPage = page(CHARGER.landing, "MentionsLegalesPage");
const Landing = page(CHARGER.landing, "Landing");
const AccessDeniedPage = page(CHARGER.landing, "AccessDeniedPage");
const AdminLoginPage = page(CHARGER.landing, "AdminLoginPage");
const CompteEnAttentePage = page(CHARGER.landing, "CompteEnAttentePage");
const ForgotPasswordPage = page(CHARGER.landing, "ForgotPasswordPage");
const LoginPage = page(CHARGER.landing, "LoginPage");
const RegisterPage = page(CHARGER.landing, "RegisterPage");
const RespLoginPage = page(CHARGER.landing, "RespLoginPage");
const AlertsPage = page(CHARGER.citoyen, "AlertsPage");
const ConsignesPage = page(CHARGER.citoyen, "ConsignesPage");
const ContactsPage = page(CHARGER.citoyen, "ContactsPage");
const EventsPage = page(CHARGER.citoyen, "EventsPage");
const HomePage = page(CHARGER.citoyen, "HomePage");
const MesDonneesPage = page(CHARGER.citoyen, "MesDonneesPage");
const SheltersPage = page(CHARGER.citoyen, "SheltersPage");
const MySignalementsPage = page(CHARGER.citoyen, "MySignalementsPage");
const ReportFormPage = page(CHARGER.citoyen, "ReportFormPage");
const AccountsPage = page(CHARGER.admin, "AccountsPage");
const NouveauComptePage = page(CHARGER.admin, "NouveauComptePage");
const CommuneAjoutPage = page(CHARGER.admin, "CommuneAjoutPage");
const HistoriquePage = page(CHARGER.admin, "HistoriquePage");
const ModulesPage = page(CHARGER.admin, "ModulesPage");
const OrganismeAjoutPage = page(CHARGER.admin, "OrganismeAjoutPage");
const ParametresPage = page(CHARGER.admin, "ParametresPage");
const TerritoiresPage = page(CHARGER.admin, "TerritoiresPage");
const TypesPage = page(CHARGER.admin, "TypesPage");
const VoisinagePage = page(CHARGER.admin, "VoisinagePage");
const AgentsModulePage = page(CHARGER.pro, "AgentsModulePage");
const AppelsPage = page(CHARGER.pro, "AppelsPage");
const TachesPage = page(CHARGER.pro, "TachesPage");
const AlertesModulePage = page(CHARGER.pro, "AlertesModulePage");
const CommissionPage = page(CHARGER.pro, "CommissionPage");
const ComptesRendusPage = page(CHARGER.pro, "ComptesRendusPage");
const ConsultationPlanPage = page(CHARGER.pro, "ConsultationPlanPage");
const ScenariosExercicePage = page(CHARGER.pro, "ScenariosExercicePage");
const CoordinationSecuritePage = page(CHARGER.pro, "CoordinationSecuritePage");
const EchangesInformationPage = page(CHARGER.pro, "EchangesInformationPage");
const EvacuationsPage = page(CHARGER.pro, "EvacuationsPage");
const PointsSuperieursPage = page(CHARGER.pro, "PointsSuperieursPage");
const DemandesComptesPage = page(CHARGER.admin, "DemandesComptesPage");
const DesignationsPage = page(CHARGER.pro, "DesignationsPage");
const DemandesPage = page(CHARGER.pro, "DemandesPage");
const DonneesPersonnellesPage = page(CHARGER.admin, "DonneesPersonnellesPage");
const FicheModulePage = page(CHARGER.pro, "FicheModulePage");
const ProHomePage = page(CHARGER.pro, "ProHomePage");
const InterventionsPage = page(CHARGER.pro, "InterventionsPage");
const KpiPage = page(CHARGER.pro, "KpiPage");
const MonEquipePage = page(CHARGER.pro, "MonEquipePage");
const MoyensPage = page(CHARGER.pro, "MoyensPage");
const PlanConsolePage = page(CHARGER.pro, "PlanConsolePage");
const PlansListePage = page(CHARGER.pro, "PlansListePage");
const ProfilPage = page(CHARGER.pro, "ProfilPage");
const RapportsPage = page(CHARGER.pro, "RapportsPage");
const RedactionPage = page(CHARGER.pro, "RedactionPage");
const SemestresPage = page(CHARGER.pro, "SemestresPage");
const HorlogePage = page(CHARGER.pro, "HorlogePage");
const RetardsPage = page(CHARGER.pro, "RetardsPage");
const SituationPage = page(CHARGER.pro, "SituationPage");
const TableauSituationPage = page(CHARGER.pro, "TableauSituationPage");
const ZonesRisquePage = page(CHARGER.pro, "ZonesRisquePage");
const ZonesSurveilleesPage = page(CHARGER.pro, "ZonesSurveilleesPage");
const ExercicesPage = page(CHARGER.pro, "ExercicesPage");
const NotesExercicePage = page(CHARGER.pro, "NotesExercicePage");
const VeillePage = page(CHARGER.pro, "VeillePage");
const HebergementPage = page(CHARGER.pro, "HebergementPage");
const ZonesInterditesPage = page(CHARGER.pro, "ZonesInterditesPage");
const InondationPage = page(CHARGER.pro, "InondationPage");
const ProLayout = page(CHARGER.pro, "ProLayout");
const EspacePlanPage = page(CHARGER.pro, "EspacePlanPage");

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
    <SansReseau>
    <Suspense fallback={<PageEnChargement />}>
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
      {/* Suite 12, tâche 96 : guide d'utilisation, rôle par rôle (?role=pco ouvre la partie d'un rôle). */}
      <Route path={GUIDE_PATH} element={<GuidePage />} />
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
        {/* Suite 4, tâche 27 : chacun voit et télécharge ses données (loi 25-11). */}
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
    </Suspense>
    {/* Suite 12, tâche 91 : proposer d'installer l'appli sur le téléphone (PWA). */}
    <BandeauInstallation />
    </SansReseau>
  );
}

export default App;
