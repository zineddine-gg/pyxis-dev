// Tâche 61 : ce que l'écran charge depuis un autre site, pour que les pages légales disent vrai.
// Les polices de AssistantPage.css sont servies par l'application (@fontsource), plus par fonts.googleapis.com. Un test (backend/tests/test_pages_legales.py) vérifie que cette valeur suit le code :
// si l'import disparaît, passer à false, et la phrase « leg.google » disparaît des pages.
export const POLICES_GOOGLE = false;
