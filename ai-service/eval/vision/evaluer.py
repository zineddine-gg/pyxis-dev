"""Mesure de l'analyse des photos (suite 5, tâche 35).

Lit un dossier d'images et un fichier CSV d'étiquettes (format : `mesures.py`), envoie chaque image à la route
`POST /vision/analyser` et écrit un rapport Markdown et JSON : précision et rappel par élément et par type de MEDIC,
fausses alertes, catastrophes manquées (le plus grave), temps par photo.

- Reprise : chaque réponse est ajoutée tout de suite à `resultats-<modèle>.jsonl` dans le dossier de sortie ; une
  image déjà faite n'est pas renvoyée. `--reessayer-erreurs` renvoie les images en erreur passagère.
- Comparaison de modèles : `--modele` peut être répété (un passage par modèle, l'un après l'autre ; le modèle est
  déchargé de la carte graphique entre deux passages).
- Par défaut, la route est appelée dans ce processus (même code que le service, Ollama local). `--url` appelle un
  service déjà lancé : le modèle est alors celui de son réglage VISION_MODEL.
- `--faux-modele` : sans carte graphique, pour essayer le script. Ses chiffres ne mesurent rien.

Exemple (PC de mesure, depuis `ai-service/`) :

    python eval/vision/evaluer.py --images ~/cadm-eval/medic/images --etiquettes ~/cadm-eval/medic/etiquettes.csv \
        --sortie ~/cadm-eval/resultats --modele qwen3-vl:4b-instruct --modele qwen2.5vl:7b
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE_SERVICE = ICI.parents[1]  # ai-service/
for chemin in (str(RACINE_SERVICE), str(ICI)):
    if chemin not in sys.path:
        sys.path.insert(0, chemin)

from mesures import Etiquette, Mesures, calculer, ecrire_rapports, lire_etiquettes  # noqa: E402

TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
# Erreurs qui ne changeront pas en réessayant (image refusée par la route).
DEFINITIVES = {"format", "vide", "trop_grande", "trop_de_pixels", "illisible", "image_absente"}

Appel = Callable[[str, bytes, str], tuple[int, dict]]


def slug(modele: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", modele).strip("_") or "modele"


def lire_resultats(chemin: Path) -> dict[str, dict]:
    """Résultats déjà enregistrés (le dernier compte pour une image). Une ligne coupée par un arrêt est ignorée."""
    resultats: dict[str, dict] = {}
    if not chemin.exists():
        return resultats
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        try:
            entree = json.loads(ligne)
        except json.JSONDecodeError:
            continue
        if isinstance(entree, dict) and "image" in entree:
            resultats[entree["image"]] = entree
    return resultats


def a_faire(etiquettes: Iterable[str], deja: dict[str, dict], reessayer: bool) -> list[str]:
    reste = []
    for image in etiquettes:
        entree = deja.get(image)
        if entree is None:
            reste.append(image)
        elif entree.get("statut") == "erreur" and reessayer and entree.get("erreur") not in DEFINITIVES:
            reste.append(image)
    return reste


def _ajouter(chemin: Path, entree: dict) -> None:
    # Après un arrêt brutal, la dernière ligne peut être coupée : on repart sur une ligne neuve.
    coupee = False
    if chemin.exists() and chemin.stat().st_size:
        with chemin.open("rb") as existant:
            existant.seek(-1, os.SEEK_END)
            coupee = existant.read(1) != b"\n"
    with chemin.open("a", encoding="utf-8") as fichier:
        fichier.write(("\n" if coupee else "") + json.dumps(entree, ensure_ascii=False) + "\n")
        fichier.flush()
        os.fsync(fichier.fileno())


def analyser_une(appel: Appel, dossier: Path, image: str) -> dict:
    chemin = dossier / image
    type_mime = TYPES.get(chemin.suffix.lower())
    if not chemin.is_file():
        return {"image": image, "statut": "erreur", "erreur": "image_absente"}
    if type_mime is None:
        return {"image": image, "statut": "erreur", "erreur": "format"}
    debut = time.monotonic()
    try:
        statut, corps = appel(image, chemin.read_bytes(), type_mime)
    except Exception as exc:  # réseau coupé, service arrêté : erreur passagère, à réessayer
        return {"image": image, "statut": "erreur", "erreur": f"appel_{type(exc).__name__}"}
    total = int((time.monotonic() - debut) * 1000)
    if statut == 200:
        return {
            "image": image,
            "statut": "ok",
            "analyse": corps["analyse"],
            "modele": corps.get("modele"),
            "duree_ms": corps.get("duree_ms"),
            "duree_totale_ms": total,
        }
    detail = corps.get("detail") if isinstance(corps, dict) else None
    return {"image": image, "statut": "erreur", "erreur": str(detail or f"http_{statut}"), "duree_totale_ms": total}


def passer(
    appel: Appel,
    modele: str,
    dossier: Path,
    etiquettes: dict[str, Etiquette],
    sortie: Path,
    reessayer: bool = False,
    limite: int | None = None,
    afficher: Callable[[str], None] = print,
) -> Mesures:
    sortie.mkdir(parents=True, exist_ok=True)
    fichier = sortie / f"resultats-{slug(modele)}.jsonl"
    deja = lire_resultats(fichier)
    reste = a_faire(etiquettes, deja, reessayer)
    if limite is not None:
        reste = reste[:limite]
    afficher(f"[{modele}] {len(deja)} déjà faites, {len(reste)} à faire.")
    for numero, image in enumerate(reste, start=1):
        entree = analyser_une(appel, dossier, image)
        _ajouter(fichier, entree)
        deja[image] = entree
        etat = entree["statut"] if entree["statut"] == "ok" else entree["erreur"]
        afficher(f"[{modele}] {numero}/{len(reste)} {image} : {etat}")
    return calculer(modele, etiquettes, deja)


# ------------------------------------------------------------------------------------------- façons d'appeler


def appel_http(url: str, timeout: float) -> Appel:
    import httpx

    def appel(nom: str, donnees: bytes, type_mime: str) -> tuple[int, dict]:
        reponse = httpx.post(url, files={"image": (nom, donnees, type_mime)}, timeout=timeout)
        try:
            return reponse.status_code, reponse.json()
        except ValueError:
            return reponse.status_code, {}

    return appel


def appel_local(modele: str | None, faux: bool = False) -> tuple[Appel, Callable[[], None]]:
    """La route du service, dans ce processus (même code que le service IA). Rend l'appel et une fonction de fin."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.vision import obtenir_service, router
    from app.vision.client import ClientOllama
    from app.vision.config import lire_reglages
    from app.vision.service import ServiceVision

    env = dict(os.environ)
    if modele:
        env["VISION_MODEL"] = modele
    reglages = lire_reglages(env)
    if faux:
        from faux_modele import FauxModeleVision

        client = FauxModeleVision()
    else:
        client = ClientOllama(reglages)
    service = ServiceVision(reglages, client)
    application = FastAPI()
    application.include_router(router)
    application.dependency_overrides[obtenir_service] = lambda: service
    test = TestClient(application)

    def appel(nom: str, donnees: bytes, type_mime: str) -> tuple[int, dict]:
        if faux:
            client.nom_courant = nom
        reponse = test.post("/vision/analyser", files={"image": (nom, donnees, type_mime)})
        return reponse.status_code, reponse.json()

    def finir() -> None:
        test.close()
        if not faux:
            decharger(reglages.ollama_host, reglages.modele)

    return appel, finir


def decharger(hote: str, modele: str) -> None:
    """Libère la carte graphique avant le modèle suivant (6 Go sur le PC de test)."""
    try:
        import ollama

        ollama.Client(host=hote).generate(model=modele, prompt="", keep_alive=0)
    except Exception:
        pass


# --------------------------------------------------------------------------------------------------- commande


def principal(arguments: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description="Mesure de l'analyse des photos (suite 5, tâche 35).")
    parseur.add_argument("--images", type=Path, required=True, help="dossier des images")
    parseur.add_argument("--etiquettes", type=Path, required=True, help="fichier CSV des étiquettes")
    parseur.add_argument("--sortie", type=Path, required=True, help="dossier des résultats et des rapports")
    parseur.add_argument("--modele", action="append", default=[], help="modèle Ollama (répétable pour comparer)")
    parseur.add_argument("--url", help="appeler un service déjà lancé (ex. http://localhost:8000/vision/analyser)")
    parseur.add_argument("--timeout", type=float, default=180.0, help="délai d'un appel avec --url (secondes)")
    parseur.add_argument("--faux-modele", action="store_true", help="sans carte graphique ; ne mesure rien")
    parseur.add_argument("--reessayer-erreurs", action="store_true", help="renvoyer les images en erreur passagère")
    parseur.add_argument("--limite", type=int, help="nombre maximal d'images à envoyer dans ce passage")
    args = parseur.parse_args(arguments)

    etiquettes = lire_etiquettes(args.etiquettes)
    if not etiquettes:
        parseur.error("aucune étiquette dans le fichier")
    if args.url and len(args.modele) > 1:
        parseur.error("avec --url, le modèle est celui du service : un seul --modele (pour nommer les résultats)")
    modeles = args.modele or (["faux-modele"] if args.faux_modele else [os.environ.get("VISION_MODEL", "")])
    toutes: list[Mesures] = []
    for modele in modeles:
        if args.url:
            nom = modele or "service"
            toutes.append(
                passer(
                    appel_http(args.url, args.timeout),
                    nom,
                    args.images,
                    etiquettes,
                    args.sortie,
                    args.reessayer_erreurs,
                    args.limite,
                )
            )
            continue
        appel, finir = appel_local(modele or None, faux=args.faux_modele)
        try:
            nom = "faux-modele" if args.faux_modele else (modele or "défaut")
            toutes.append(passer(appel, nom, args.images, etiquettes, args.sortie, args.reessayer_erreurs, args.limite))
        finally:
            finir()
    contexte = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "images": len(etiquettes),
        "etiquettes": args.etiquettes.name,
        "faux_modele": args.faux_modele,
        "url": args.url,
    }
    md, js = ecrire_rapports(toutes, contexte, args.sortie)
    print(f"Rapports : {md} et {js}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
