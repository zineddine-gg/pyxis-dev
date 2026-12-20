
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import './presentation/styles/index.css'
import App from './App.tsx'
import './presentation/styles/dark.css'
import './presentation/styles/rtl.css'
import './presentation/styles/mobile.css'
import { AuthProvider } from './application/auth/AuthProvider'
import { applyTheme, getInitialTheme } from './application/theme'
import { applyLanguage, getInitialLanguage } from './application/i18n'
import I18nProvider from './application/i18n/provider'
import { activerTableauxMobiles } from './presentation/tableauxMobiles'
// Suite 12, tâche 91 : écoute « Installer l'application » du navigateur dès le départ (avant l'écran React).
import './application/installation'

applyTheme(getInitialTheme())
applyLanguage(getInitialLanguage())
activerTableauxMobiles()

// Hors ligne (BF22) : le service worker garde l'application pour la rouvrir sans réseau. Il n'existe que sur
// localhost ou en HTTPS (règle des navigateurs) ; ailleurs, l'application marche sans lui.
// Seulement dans la version construite (npm run build) : en développement, il gênerait le rechargement à chaud de
// Vite. Un service worker resté d'un essai précédent est alors retiré.
if ('serviceWorker' in navigator && import.meta.env.DEV) {
  navigator.serviceWorker
    .getRegistrations()
    .then((regs) => Promise.all(regs.map((r) => r.unregister())))
    .then(() => caches.keys())
    .then((cles) => Promise.all(cles.filter((c) => c.startsWith('cadm-app')).map((c) => caches.delete(c))))
    .catch(() => undefined)
}
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    // Première visite : la page a été chargée avant le service worker ; on lui donne la liste de ce qu'elle a
    // chargé (scripts, styles, polices, icônes) pour qu'il le garde. Ensuite, il garde tout au passage.
    const premiereVisite = !navigator.serviceWorker.controller
    navigator.serviceWorker
      .register('/sw.js')
      .then(() => navigator.serviceWorker.ready)
      .then((reg) => {
        if (!premiereVisite) return
        const urls = performance
          .getEntriesByType('resource')
          .map((e) => e.name)
          .filter((u) => {
            const url = new URL(u)
            return url.origin === location.origin && !url.pathname.startsWith('/api/') && !url.pathname.endsWith('.pmtiles')
          })
        reg.active?.postMessage({ type: 'garder', urls: ['/', ...urls] })
      })
      .catch(() => undefined)
  })
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <I18nProvider>
      <AuthProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </AuthProvider>
    </I18nProvider>
  </StrictMode>,
)
