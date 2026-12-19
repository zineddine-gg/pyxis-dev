import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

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
      },
    },
  },
})
