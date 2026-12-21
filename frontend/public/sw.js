// Service worker de CADM (hors ligne, BF22) : garde l'application (pages, scripts, styles, images) pour la rouvrir
// sans réseau. Toujours le réseau d'abord : en ligne, l'agent a la dernière version ; hors ligne, la copie gardée.
// Les données de l'API ne passent jamais par ici : elles sont gardées par l'application, pour le compte connecté
// (tous les comptes depuis la suite 12, tâche 95), et effacées à la déconnexion ou au changement de compte (D8).

// Suite 12, tâche 91 : v2 pour reprendre les nouvelles icônes (Android « maskable », iPhone). L'ancienne copie est
// effacée à l'activation. Rien ne change pour l'API : jamais gardée ici, donc jamais une alerte périmée affichée.
const CACHE = "cadm-app-v2";
const ENVELOPPE = [
  "/",
  "/manifest.webmanifest",
  "/favicon.svg",
  "/icons/cadm-192.png",
  "/icons/cadm-512.png",
  "/icons/cadm-maskable-192.png",
  "/icons/cadm-maskable-512.png",
  "/icons/apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ENVELOPPE)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((cles) => Promise.all(cles.filter((cle) => cle !== CACHE).map((cle) => caches.delete(cle))))
      .then(() => self.clients.claim()),
  );
});

// Première visite : la page envoie la liste de ce qu'elle a chargé avant que le service worker ne la contrôle.
self.addEventListener("message", (event) => {
  if (!event.data || event.data.type !== "garder" || !Array.isArray(event.data.urls)) return;
  const urls = event.data.urls.filter((u) => {
    try {
      const url = new URL(u, self.location.origin);
      return url.origin === self.location.origin && !url.pathname.startsWith("/api/");
    } catch {
      return false;
    }
  });
  event.waitUntil(
    caches.open(CACHE).then((cache) => Promise.all(urls.map((u) => cache.add(u).catch(() => undefined)))),
  );
});

self.addEventListener("fetch", (event) => {
  const requete = event.request;
  const url = new URL(requete.url);
  // Autres sites (fonds de carte…), API et envois : jamais gardés ici.
  if (requete.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;

  const navigation = requete.mode === "navigate";
  event.respondWith(
    fetch(requete)
      .then((reponse) => {
        // 200 seulement : les lectures partielles (206) du fichier de carte ne se gardent pas.
        if (reponse.status === 200 && reponse.type === "basic") {
          const copie = reponse.clone();
          caches.open(CACHE).then((cache) => cache.put(navigation ? "/" : requete, copie));
        }
        return reponse;
      })
      .catch(async () => {
        const gardee = await caches.match(navigation ? "/" : requete);
        if (gardee) return gardee;
        if (!navigation) return Response.error();
        // Page jamais gardée et serveur injoignable : un message clair plutôt qu'une page d'erreur du navigateur.
        return new Response(
          "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>CADM — hors ligne</title>" +
            "<body style='font-family:sans-serif;padding:24px'><h1>Serveur injoignable</h1>" +
            "<p>Ouvrez l'application une fois avec le réseau pour pouvoir la consulter ensuite sans connexion.</p>" +
            "<p><a href='/'>Réessayer</a></p></body>",
          { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } },
        );
      }),
  );
});
