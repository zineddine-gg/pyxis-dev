// Suite 11, tâche 89a : pages de l'administrateur, chargées à la demande par App.tsx (un seul fichier).
// Les cartes (Leaflet) restent à part : elles ne se chargent que quand un écran les affiche.

export { default as AccountsPage, NouveauComptePage } from "../pro/pages/AccountsPage";
export { CommuneAjoutPage, HistoriquePage, ModulesPage, OrganismeAjoutPage, ParametresPage, TerritoiresPage, TypesPage, VoisinagePage } from "../pro/pages/AdminPages";
export { default as DemandesComptesPage } from "../pro/pages/DemandesComptesPage";
export { default as DonneesPersonnellesPage } from "../pro/pages/DonneesPersonnellesPage";
