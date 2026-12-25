// Lit le guide de l'application (TypeScript) et l'écrit en JSON pour scripts/textes_assistant.py.
// Usage : node backend/scripts/guide_en_json.mjs <sortie.json>   (frontend/node_modules doit être installé)
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const front = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../frontend");
const { createServer } = await import(pathToFileURL(createRequire(path.join(front, "package.json")).resolve("vite")).href);
const vite = await createServer({
  root: front, configFile: false, appType: "custom", logLevel: "error", cacheDir: path.join(path.dirname(path.resolve(process.argv[2])), "vite"),
  server: { middlewareMode: true, hmr: false, ws: false, watch: null }, optimizeDeps: { noDiscovery: true, include: [] },
});
try {
  const lire = (chemin) => vite.ssrLoadModule(`/src/${chemin}`);
  const guide = "presentation/guide/";
  const { ROLES } = await lire(`${guide}comptesContenu.ts`);
  const { PRINCIPES, CHAINE, COMMUN, GLOSSAIRE } = await lire(`${guide}guideContenu.ts`);
  const { NOMS_MODULES, chargerModule } = await lire(`${guide}modules/index.ts`);
  const { TITRES_MOMENTS } = await lire(`${guide}titresMoments.ts`);
  const { NOMS_ROLES } = await lire(`${guide}modules/typesModule.ts`);
  const { mockConsignes } = await lire("data/mock/consigne.ts");
  const { CONTENT_AR } = await lire("application/i18n/content.ts");
  const modules = [];
  for (let n = 1; n <= NOMS_MODULES.length; n += 1) modules.push(await chargerModule(n));
  // Les numéros utiles sont écrits dans la page elle-même : une simple liste, lue telle quelle.
  const page = readFileSync(path.join(front, "src/presentation/pages/citizen/ContactsPage.tsx"), "utf8");
  const numeros = new Function(`return ${page.match(/const GROUPS[^=]*= (\[[\s\S]*?\r?\n\]);/)[1]}`)();
  writeFileSync(process.argv[2], JSON.stringify({
    ROLES, PRINCIPES, CHAINE, COMMUN, GLOSSAIRE, NOMS_MODULES, TITRES_MOMENTS, NOMS_ROLES, CONTENT_AR,
    consignes: mockConsignes, modules, numeros,
  }));
} finally {
  await vite.close();
}
