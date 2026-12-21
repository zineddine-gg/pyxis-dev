import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Suite 12, tâche 97 (audit de sécurité) : en-têtes posés sur chaque page du site servi par « vite preview » (serveur
// de la faculté, port 8090). La politique de contenu (CSP) n'autorise que les fichiers du site lui-même : un script
// glissé dans une donnée (XSS) ne s'exécute pas et ne peut rien envoyer ailleurs. Mêmes en-têtes dans
// frontend/nginx.production.conf et deploiement/nginx-cadm*.conf. Pas en développement (« vite » seul) : le
// rechargement à chaud de Vite a besoin de scripts en ligne.
export const CSP_SITE = [
  "default-src 'self'",
  "script-src 'self'",
  // Leaflet et React posent des styles en ligne (positions de la carte) : seuls les styles sont permis en ligne.
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "media-src 'self' blob:",
  "connect-src 'self'",
  "worker-src 'self'",
  "manifest-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join('; ')

export const ENTETES_SITE: Record<string, string> = {
  'Content-Security-Policy': CSP_SITE,
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Cross-Origin-Opener-Policy': 'same-origin',
  // Caméra (photo du signalement), micro (dictée) et position (signalement, suivi) : pour le site lui-même seulement.
  'Permissions-Policy': 'camera=(self), microphone=(self), geolocation=(self), payment=(), usb=()',
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Même port en local et dans le conteneur (docker-compose publie 80:5185). FRONT_PORT le change (suite 10 :
    // serveur partagé de la faculté, voir DEPLOIEMENT.md).
    port: Number(process.env.FRONT_PORT ?? 5185),
    // Les appels /api partent vers le serveur Python (uvicorn) : pas de souci de CORS en développement.
    // 127.0.0.1 plutôt que localhost : Node résout localhost en IPv6 (::1), uvicorn écoute en IPv4.
    // Dans Docker, API_PROXY_TARGET vaut http://backend:8000 (nom du service Compose).
    proxy: {
      '/api': {
        target: process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000',
        changeOrigin: true,
        // Tâche 97 : l'adresse du visiteur est transmise (X-Forwarded-For). Sans elle, l'API voyait 127.0.0.1 pour
        // tout le monde : 20 mots de passe faux, d'où que ce soit, bloquaient la connexion de TOUS pendant 15 min.
        xfwd: true,
      },
    },
  },
  preview: {
    headers: ENTETES_SITE,
  },
})
