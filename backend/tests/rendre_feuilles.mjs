// Suite 13, tâche 99 : rend les feuilles A4 du plan (CanevasFeuilles.tsx) en HTML, sans navigateur, pour les tests.
// Entrée (stdin) : { "niveau": "commune" | "wilaya", "preparation": synthèse des risques (tâche 100), facultative }. Sortie : [{ type, section, numero, html }] pour tout le document.
import { readFileSync, mkdtempSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const front = process.argv[2];
const requis = createRequire(join(front, "package.json"));
const { build } = await import(pathToFileURL(requis.resolve("vite")).href);
const dossier = mkdtempSync(join(tmpdir(), "cadm-feuilles-"));
const entree = `
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { FeuilleCanevas } from "/src/presentation/pro/pages/CanevasFeuilles.tsx";
import { paginer } from "/src/domain/canevasPagination.ts";
export { createElement, renderToStaticMarkup, FeuilleCanevas, paginer };
`;
const entreeFeuilles = {
  name: "entree-feuilles",
  resolveId: (id) => (id === "entree-feuilles" ? "\0entree-feuilles.jsx" : null),
  load: (id) => (id === "\0entree-feuilles.jsx" ? entree : null),
};
try {
  await build({
    root: front, configFile: false, logLevel: "silent", plugins: [entreeFeuilles],
    build: { ssr: true, outDir: dossier, emptyOutDir: false, minify: false,
      rollupOptions: { input: "entree-feuilles", output: { entryFileNames: "feuilles.mjs" } } },
    // Cartes : Leaflet a besoin d'un navigateur ; il est chargé à la demande, donc jamais ici.
    ssr: { noExternal: [/^(?!leaflet|react-leaflet|protomaps-leaflet)/], external: ["leaflet", "react-leaflet", "protomaps-leaflet"] },
  });
  const m = await import(pathToFileURL(join(dossier, "feuilles.mjs")).href);
  const { niveau, preparation = null } = JSON.parse(readFileSync(0, "utf8"));
  const modules = Array.from({ length: 13 }, (_, i) => ({ id: i + 1, numero: i + 1, nom: `Module ${i + 1}`, nom_arabe: `المقياس ${i + 1}`, organismes: [] }));
  const plan = { id: 1, niveau, territoire: "بجاية", territoire_nom: "بجاية", version: 1, etat: "en_redaction", reference: "ORSEC", fiches: [] };
  const { pages, sommaire } = m.paginer({ niveau, modules: modules.map((x) => ({ numero: x.numero, nom: x.nom_arabe })), typesZones: [],
    historique: 0, missions: {}, membresAutres: {}, moyens: {}, signales: {}, reserves: 0, typesConsignes: [], interventionInondation: false,
    synthese: { texte: preparation?.synthese ?? "", piece: Boolean(preparation?.piece) } });
  const ctx = { plan, niveau, doc: null, modules, modulesVus: new Set(modules.map((x) => x.numero)), fiches: [], types: [], table: new Map(),
    zones: [], typesZones: [], historique: null, historiqueChargement: false, rechargerHistorique: () => {}, typesConsignes: [],
    inondation: null, impression: true, pages, sommaire, onAller: () => {}, tr: (ar) => ar,
    preparation, syntheseImage: null };
  const sortie = pages.map((page) => {
    const base = { type: page.type, partie: page.partie ?? null, section: page.section, numero: page.numero };
    try {
      return { ...base, html: m.renderToStaticMarkup(m.createElement(m.FeuilleCanevas, { page, ctx })) };
    } catch (e) {
      return { ...base, html: null, erreur: String(e) };
    }
  });
  process.stdout.write(JSON.stringify(sortie));
} finally {
  rmSync(dossier, { recursive: true, force: true });
}
