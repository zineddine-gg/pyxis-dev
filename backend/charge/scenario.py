"""Suite 3, tâche 23 : préparation des essais de charge (comptes, plans déclenchés, positions).

Tout passe par l'API, comme un vrai poste : le serveur essayé doit tourner avec le jeu de démonstration (variable
DEMO_PASSWORD au démarrage). Le script ne lit ni n'écrit la base directement.

Ce qui est créé (données d'essai, jamais des données des autorités) :
- des plans déclenchés sur les communes de démonstration, de plusieurs types ;
- des comptes citoyens d'essai (adresses du domaine `ESSAI_DOMAINE`), rattachés à ces communes ;
- l'accord de position des comptes en service, pour envoyer des positions GPS.

Le résultat (adresses des comptes, numéros des plans, centres des communes) est écrit dans un fichier JSON lu par
`locustfile.py`. Aucun mot de passe n'y est écrit : il est lu dans l'environnement (CADM_CHARGE_MOT_DE_PASSE).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

ESSAI_DOMAINE = "essai-charge.dz"
COMMUNES = {"elkseur": "El Kseur", "bejaia": "Béjaïa"}
# Plans déclenchés par commune : un type avec zone d'évacuation au déclenchement (C4), deux sans (C3, C7).
PLANS = {"elkseur": ["C4", "C3"], "bejaia": ["C3", "C7"]}
TYPES_AVEC_EVACUATION = {"C1", "C2", "C4", "C5", "C6", "C9"}
MODULES = range(1, 14)
# Catégories et texte des signalements d'essai : codes du référentiel des signalements (EVENEMENTS), proches des
# types des plans déclenchés (C4, C3, C7) plus un type sans plan (C2) ; texte neutre (choix de l'application).
CATEGORIES = ["incendie_foret", "tempete", "epidemie", "inondation"]
DESCRIPTION = "Essai de charge : signalement automatique."
# Rayon autour du centre de la commune dans lequel tombent les positions d'essai (choix de l'application).
RAYON_M = 400


class ErreurPreparation(RuntimeError):
    pass


def point_autour(centre: tuple[float, float], rayon_m: float, alea: random.Random) -> tuple[float, float]:
    """Point tiré au hasard à moins de `rayon_m` mètres du centre (latitude, longitude)."""
    distance = rayon_m * math.sqrt(alea.random())
    angle = alea.random() * 2 * math.pi
    dlat = distance * math.cos(angle) / 111_320
    dlon = distance * math.sin(angle) / (111_320 * math.cos(math.radians(centre[0])))
    return round(centre[0] + dlat, 6), round(centre[1] + dlon, 6)


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance à vol d'oiseau (haversine), en mètres."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def corps_position(centre: tuple[float, float], source: str, alea: random.Random) -> dict:
    lat, lon = point_autour(centre, RAYON_M, alea)
    position = {"latitude": lat, "longitude": lon, "source": source, "releve_le": datetime.now(UTC).isoformat()}
    if source == "gps":
        position["precision_m"] = 15
    return {"positions": [position]}


def corps_signalement(centre: tuple[float, float], alea: random.Random) -> dict:
    lat, lon = point_autour(centre, RAYON_M, alea)
    return {"categorie": alea.choice(CATEGORIES), "description": DESCRIPTION,
            "latitude": str(lat), "longitude": str(lon), "source_position": "manuelle"}


def comptes_de_service(slug: str) -> list[str]:
    """Comptes de démonstration qui peuvent être en service pendant un plan (app/seed.py) : le PCO de chaque module
    (resp.mN) et le PCF de la commune pour chaque module (pcf.<commune> pour le module 1, pcf.mN pour les autres)."""
    return ([f"resp.m{n}.{slug}" for n in MODULES] + [f"pcf.{slug}"]
            + [f"pcf.m{n}.{slug}" for n in MODULES if n != 1])


def email_demo(compte: str) -> str:
    return f"{compte}@cadm.dz"


def email_citoyen(numero: int) -> str:
    return f"citoyen{numero:04d}@{ESSAI_DOMAINE}"


def _verifier(res: httpx.Response, quoi: str, attendu: tuple[int, ...] = (200, 201)) -> dict | list:
    if res.status_code not in attendu:
        raise ErreurPreparation(f"{quoi} : {res.status_code} {res.text[:300]}")
    return res.json()


def connexion(client: httpx.Client, email: str, mot_de_passe: str) -> str:
    res = client.post("/api/auth/login", json={"email": email, "mot_de_passe": mot_de_passe})
    return _verifier(res, f"connexion de {email}")["access_token"]


def _entete(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def preparer(client: httpx.Client, mot_de_passe: str, citoyens: int, graine: int = 23) -> dict:
    """Prépare le serveur et renvoie la description de l'essai (sans mot de passe ni jeton)."""
    territoires = _verifier(client.get("/api/territoires", params={"type": "commune"}), "liste des communes")
    par_nom = {t["nom"]: t for t in territoires}
    essai: dict = {"cree_le": datetime.now(UTC).isoformat(), "communes": {}}
    for slug, nom in COMMUNES.items():
        commune = par_nom.get(nom)
        if commune is None or commune.get("latitude") is None:
            raise ErreurPreparation(f"commune {nom} absente ou sans coordonnées : jeu de démonstration chargé ?")
        centre = (commune["latitude"], commune["longitude"])
        autorite = connexion(client, email_demo(f"apc.{slug}"), mot_de_passe)
        actifs = _verifier(client.get("/api/plans/actifs", headers=_entete(autorite)), f"plans actifs de {nom}")
        deja = {p["type"]["code"]: p["id"] for p in actifs if p["territoire"]["id"] == commune["id"]}
        plans = []
        for type_code in PLANS[slug]:
            if type_code in deja:  # essai précédent sur la même base : un seul plan par type et par territoire
                plans.append(deja[type_code])
                continue
            corps = {"type_code": type_code, "motif": f"Essai de charge ({type_code}).", "exercice": False}
            if type_code in TYPES_AVEC_EVACUATION:
                corps["evacuation"] = {"latitude": centre[0], "longitude": centre[1], "rayon_m": RAYON_M,
                                       "motif_code": "autre", "precision": "Zone d'essai de charge."}
            plan = _verifier(client.post("/api/plans", headers=_entete(autorite), json=corps),
                             f"déclenchement {type_code} à {nom}")
            plans.append(plan["id"])
        en_service, lecteurs = [], []
        for compte in comptes_de_service(slug):
            jeton = connexion(client, email_demo(compte), mot_de_passe)
            etat = _verifier(client.get("/api/suivi/etat", headers=_entete(jeton)), f"état du suivi de {compte}")
            if not etat["en_service"]:
                continue
            accord = client.put("/api/postes-commandement/accord-position", headers=_entete(jeton),
                                json={"accord": True})
            source = "gps" if accord.status_code == 200 else "carte"
            en_service.append({"email": email_demo(compte), "source": source})
            if client.get(f"/api/plans/{plans[0]}/suivi", headers=_entete(jeton)).status_code == 200:
                lecteurs.append(email_demo(compte))
        if not en_service:
            raise ErreurPreparation(f"aucun compte en service à {nom} après le déclenchement")
        essai["communes"][slug] = {"nom": nom, "id": commune["id"], "centre": list(centre), "plans": plans,
                                   "en_service": en_service, "lecteurs": lecteurs or [email_demo(f"apc.{slug}")]}
    noms = list(COMMUNES)
    comptes = []
    for numero in range(citoyens):
        slug = noms[numero % len(noms)]
        email = email_citoyen(numero)
        res = client.post("/api/auth/register", json={
            "nom_complet": f"Citoyen essai {numero}", "email": email, "mot_de_passe": mot_de_passe,
            "commune_id": essai["communes"][slug]["id"], "notice_lue": True, "majeur_ou_accord": True,
            # Suite 11, tâche 83 : téléphone obligatoire à l'inscription (numéro d'essai au bon format).
            "telephone": "0555000000"})
        if res.status_code == 409:  # déjà créé par un essai précédent sur la même base
            connexion(client, email, mot_de_passe)
        else:
            _verifier(res, f"inscription de {email}", (201,))
        comptes.append({"email": email, "commune": slug})
    essai["citoyens"] = comptes
    essai["graine"] = graine
    return essai


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prépare un serveur CADM pour l'essai de charge.")
    parser.add_argument("--serveur", default="http://127.0.0.1:8000")
    parser.add_argument("--citoyens", type=int, default=60)
    parser.add_argument("--sortie", default="essai-charge.json")
    args = parser.parse_args(argv)
    mot_de_passe = os.environ.get("CADM_CHARGE_MOT_DE_PASSE")
    if not mot_de_passe:
        print("CADM_CHARGE_MOT_DE_PASSE manquant (mot de passe des comptes de démonstration).", file=sys.stderr)
        return 2
    with httpx.Client(base_url=args.serveur, timeout=60) as client:
        try:
            essai = preparer(client, mot_de_passe, args.citoyens)
        except ErreurPreparation as exc:
            print(f"Préparation impossible : {exc}", file=sys.stderr)
            return 2
    Path(args.sortie).write_text(json.dumps(essai, ensure_ascii=False, indent=2), encoding="utf-8")
    plans = sum(len(c["plans"]) for c in essai["communes"].values())
    print(f"Essai prêt : {plans} plans, {len(essai['citoyens'])} citoyens -> {args.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
