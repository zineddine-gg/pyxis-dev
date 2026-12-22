"""Suite 14, tâche 106 : une seule adresse HTTPS pour les trois équipes, CADM à la racine.

Le service worker de CADM voit passer toutes les pages de l'adresse, celles des autres équipes comprises. Il est exécuté
ici dans Node, avec un faux navigateur : les pages des autres équipes ne doivent jamais remplacer CADM hors ligne.
Le Caddyfile et la page des équipes sont lus comme des fichiers (Caddy lui-même n'est pas lancé).
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
SW = RACINE / "frontend" / "public" / "sw.js"
EQUIPES = RACINE / "deploiement" / "equipes"

# Faux navigateur : réseau (les pages répondent leur propre chemin), copie gardée, puis coupure du réseau.
SCENARIO = """
const fs = require("fs"), vm = require("vm");
const magasins = new Map(), ecouteurs = {};
let enLigne = true;
const cle = (r) => new URL(typeof r === "string" ? r : r.url, "https://site").pathname;
const reponse = (texte) => ({ status: 200, type: "basic", texte, clone() { return reponse(texte); } });
const reseau = async (r) => { if (!enLigne) throw new TypeError("hors ligne"); return reponse("page " + cle(r)); };
const ouvrir = (nom) => {
  if (!magasins.has(nom)) magasins.set(nom, new Map());
  const m = magasins.get(nom);
  return { put: async (r, v) => void m.set(cle(r), v), add: async (r) => void m.set(cle(r), await reseau(r)),
           addAll: async (l) => { for (const r of l) m.set(cle(r), await reseau(r)); } };
};
const caches = {
  open: async (nom) => ouvrir(nom), keys: async () => [...magasins.keys()], delete: async (nom) => magasins.delete(nom),
  match: async (r) => { for (const m of magasins.values()) if (m.has(cle(r))) return m.get(cle(r)); },
};
class Response { constructor(texte, o) { this.texte = texte; this.status = o.status; } static error() { return { status: 0 }; } }
const self = { location: { origin: "https://site" }, addEventListener: (n, f) => (ecouteurs[n] = f), skipWaiting() {},
               clients: { claim: async () => {} } };
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), { self, caches, fetch: reseau, URL, Response, Promise });

const evenement = async (nom, plus) => {
  let attente, rendu;
  ecouteurs[nom]({ waitUntil: (p) => (attente = p), respondWith: (p) => (rendu = p), ...plus });
  await attente;
  const r = rendu && (await rendu);
  await new Promise((f) => setTimeout(f, 5));
  return rendu ? r.texte ?? null : "NON INTERCEPTÉ";
};
const aller = (chemin, mode = "navigate") =>
  evenement("fetch", { request: { method: "GET", url: "https://site" + chemin, mode } });

(async () => {
  ouvrir("cadm-app-v3").put("/", reponse("page d'une autre équipe gardée avant la correction"));
  await evenement("install"); await evenement("activate");
  const magasinsApres = [...magasins.keys()];
  await aller("/pro");
  const enLigneAutres = {};
  for (const c of JSON.parse(process.argv[3])) enLigneAutres[c] = [await aller(c), await aller(c, "cors")];
  await evenement("message", { data: { type: "garder", urls: ["https://site/equipe1/app.js", "https://site/assets/cadm.js"] } });
  enLigne = false;
  const horsLigne = { racine: await aller("/"), carte: await aller("/carte"), equipe: await aller("/equipe1/") };
  const gardees = [...magasins.values()].flatMap((m) => [...m.keys()]);
  console.log(JSON.stringify({ magasinsApres, enLigneAutres, horsLigne, gardees }));
})();
"""


def _jouer(tmp_path: Path, chemins: list[str]) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node absent")
    script = tmp_path / "scenario.cjs"
    script.write_text(SCENARIO, encoding="utf-8")
    sortie = subprocess.run([node, str(script), str(SW), json.dumps(chemins)], capture_output=True, text=True,
                            encoding="utf-8", timeout=30)
    assert sortie.returncode == 0, sortie.stderr
    return json.loads(sortie.stdout)


def test_les_autres_equipes_ne_remplacent_jamais_cadm_hors_ligne(tmp_path):
    chemins = ["/equipe1", "/equipe1/", "/equipe1/une/page", "/equipe3/", "/Equipe3/", "/equipes", "/equipes/"]
    vu = _jouer(tmp_path, chemins)
    assert vu["enLigneAutres"] == {c: ["NON INTERCEPTÉ", "NON INTERCEPTÉ"] for c in chemins}
    assert vu["horsLigne"] == {"racine": "page /pro", "carte": "page /pro", "equipe": "NON INTERCEPTÉ"}
    assert not [c for c in vu["gardees"] if c.lower().startswith("/equipe")]
    assert "/assets/cadm.js" in vu["gardees"]  # le reste de CADM est toujours gardé
    assert vu["magasinsApres"] == ["cadm-app-v4"]  # l'ancienne copie, peut-être fausse, est effacée


def test_les_ecrans_de_cadm_restent_hors_ligne(tmp_path):
    # Un écran de CADM dont le nom commence pareil n'est pas pris pour une autre équipe.
    vu = _jouer(tmp_path, ["/pro/equipe", "/equipement"])
    assert vu["enLigneAutres"] == {c: [f"page {c}", f"page {c}"] for c in ["/pro/equipe", "/equipement"]}


def test_aucun_ecran_de_cadm_a_la_racine_ne_prend_le_chemin_d_une_equipe():
    app = (RACINE / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
    assert not re.search(r'path="/equipe', app, re.I)


def test_caddyfile_un_port_https_par_equipe():
    texte = re.sub(r"^\s*#.*$", "", (EQUIPES / "Caddyfile").read_text(encoding="utf-8"), flags=re.M)
    assert texte.count("{") == texte.count("}")
    for chemin, public, port in (("equipe1", 8444, 5173), ("equipe3", 8445, 8020)):
        # Le chemin renvoie vers le port de l'équipe : rien de son site ne passe par l'adresse de CADM.
        assert re.search(rf"@{chemin} path /{chemin} /{chemin}/\*\n\s*redir @{chemin} https://41\.111\.207\.117:{public}/ 302",
                         texte)
        assert re.search(rf"41\.111\.207\.117:{public} \{{.*?reverse_proxy localhost:{port}\s*\}}", texte, re.S)
    # Projets ajoutés sur la station les 22 et 23/12 (tâche 107) : une copie de ce fichier ne doit pas les effacer.
    for public, port in ((8446, 8001), (8447, 8081), (8448, 5174)):
        assert re.search(rf"41\.111\.207\.117:{public} \{{[^#]*?reverse_proxy localhost:{port}\s*\}}", texte)
    # Plus aucun chemin d'équipe servi sur l'adresse de CADM (même espace dans le navigateur).
    assert not re.search(r"handle(_path)? /equipe[13]", texte)
    assert texte.count("profile shortlived") == 6
    # Adresses à ne pas annoncer : dans un dossier de la station, le dépôt est public.
    assert texte.rstrip().endswith("import /home/iot/caddy-prive/*.caddy")
    assert re.search(r"redir /equipes /equipes/\n", texte)
    assert re.search(r"handle_path /equipes/\* \{\s*root \* /home/iot/page-equipes\s*file_server\s*\}", texte)
    assert re.search(r"handle \{\s*reverse_proxy localhost:8090\s*\}", texte)
    assert "default_sni 41.111.207.117" in texte and "profile shortlived" in texte


def test_page_des_equipes_mene_a_chaque_adresse_du_caddyfile():
    page = (EQUIPES / "page" / "index.html").read_text(encoding="utf-8")
    caddyfile = (EQUIPES / "Caddyfile").read_text(encoding="utf-8")
    adresses = re.findall(r"^(41\.111\.207\.117(?::\d+)?) \{", caddyfile, re.M)
    liens = re.findall(r'href="https://([^"/]+)/"', page)
    assert len(liens) == 6 and sorted(liens) == sorted(adresses)
    for nom in ("Rassadix", "CADM", "Resilia", "Crizia", "AMAN", "ORSEC Platform"):
        assert nom in page
    assert "<script" not in page
    assert page.count('lang="ar" dir="rtl"') == 5 and re.search(r"[\u0600-\u06FF]", page)
