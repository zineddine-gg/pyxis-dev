"""Suite 4, tâche 25 : outils communs des scripts de préparation des tests à l'écran.

Chaque script n'utilise que l'API du serveur (adresse dans la variable TEST_API, par défaut http://127.0.0.1:8123) et
la bibliothèque standard de Python : rien à installer. Il part d'une copie propre de la base de démonstration et
s'arrête, sans rien modifier, si un plan est déjà déclenché sur la commune qu'il prépare.

Mots de passe (jamais écrits dans un fichier du dépôt ni affichés) :
- comptes de démonstration : TEST_MOT_DE_PASSE, sinon DEMO_PASSWORD, sinon la ligne DEMO_PASSWORD de backend/.env ;
- administrateur : TEST_MOT_DE_PASSE_ADMIN, sinon SEED_ADMIN_PASSWORD, sinon backend/.env ; son adresse :
  TEST_ADMIN_EMAIL, sinon SEED_ADMIN_EMAIL, sinon backend/.env, sinon admin@cadm.dz.
Ce sont les mots de passe que l'écran de connexion propose (DemoAccounts.tsx) ; aucun n'est changé.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
API_PAR_DEFAUT = "http://127.0.0.1:8123"

# Comptes de démonstration (backend/app/seed.py), communes El Kseur et Béjaïa.
APC = "apc.elkseur@cadm.dz"
APC_BEJAIA = "apc.bejaia@cadm.dz"
WALI = "wali@cadm.dz"
SG = "sg.elkseur@cadm.dz"
SG_WILAYA = "sg.wilaya@cadm.dz"
CITOYEN = "citoyen.elkseur@cadm.dz"
CITOYEN_BEJAIA = "citoyen.bejaia@cadm.dz"
DIRECTEUR_PC = "directeur.m1@cadm.dz"


def pco(numero: int, commune: str = "elkseur") -> str:
    return f"resp.m{numero}.{commune}@cadm.dz"


def pcf(numero: int, commune: str = "elkseur") -> str:
    return f"pcf.{commune}@cadm.dz" if numero == 1 else f"pcf.m{numero}.{commune}@cadm.dz"


def agent(numero: int, commune: str = "elkseur", rang: int = 1) -> str:
    return f"agent{'' if rang == 1 else rang}.m{numero}.{commune}@cadm.dz"


class ErreurPreparation(Exception):
    """Une étape de la préparation n'a pas donné le résultat attendu."""


# Transport : (méthode, chemin avec paramètres, en-têtes, corps) -> (statut, corps). Par défaut, urllib vers TEST_API ;
# les tests du dépôt passent le client de test du serveur.
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


def _lire_env_fichier() -> dict[str, str]:
    valeurs: dict[str, str] = {}
    fichier = RACINE / "backend" / ".env"
    if fichier.is_file():
        for ligne in fichier.read_text(encoding="utf-8", errors="replace").splitlines():
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                cle, valeur = ligne.split("=", 1)
                valeurs[cle.strip()] = valeur.strip().strip('"').strip("'")
    return valeurs


def reglage(*noms: str, defaut: str = "") -> str:
    fichier = _lire_env_fichier()
    for nom in noms:
        if os.environ.get(nom):
            return os.environ[nom]
    for nom in noms:
        if fichier.get(nom):
            return fichier[nom]
    return defaut


def _transport_http(base: str) -> Transport:
    def envoyer(methode: str, chemin: str, entetes: dict[str, str], corps: bytes | None) -> tuple[int, bytes]:
        requete = urllib.request.Request(base.rstrip("/") + chemin, data=corps, method=methode, headers=entetes)
        try:
            with urllib.request.urlopen(requete, timeout=60) as reponse:
                return reponse.status, reponse.read()
        except urllib.error.HTTPError as erreur:
            return erreur.code, erreur.read()
        except urllib.error.URLError as erreur:
            raise ErreurPreparation(f"Serveur injoignable à {base} ({erreur.reason}). Lancez l'API puis recommencez.")

    return envoyer


class Api:
    """Appels à l'API avec les comptes de démonstration ; garde un jeton par compte."""

    def __init__(self, transport: Transport | None = None, mot_de_passe: str | None = None,
                 mot_de_passe_admin: str | None = None, admin_email: str | None = None, bavard: bool = True):
        self.base = reglage("TEST_API", defaut=API_PAR_DEFAUT)
        self.transport = transport or _transport_http(self.base)
        self.mot_de_passe = mot_de_passe or reglage("TEST_MOT_DE_PASSE", "DEMO_PASSWORD")
        self.mot_de_passe_admin = mot_de_passe_admin or reglage("TEST_MOT_DE_PASSE_ADMIN", "SEED_ADMIN_PASSWORD")
        self.admin_email = admin_email or reglage("TEST_ADMIN_EMAIL", "SEED_ADMIN_EMAIL", defaut="admin@cadm.dz")
        self.bavard = bavard
        self._jetons: dict[str, str] = {}
        if not self.mot_de_passe:
            raise ErreurPreparation("Mot de passe des comptes de démonstration absent : renseignez TEST_MOT_DE_PASSE "
                                    "(la valeur de DEMO_PASSWORD de backend/.env).")

    # ------------------------------------------------------------------ bas niveau

    def appel(self, methode: str, chemin: str, compte: str | None = None, *, json_: object = None,
              form: dict[str, str] | None = None, fichier: tuple[str, bytes, str] | None = None,
              params: dict | None = None, attendu: tuple[int, ...] = (200, 201, 204), brut: bool = False):
        entetes: dict[str, str] = {"Accept": "application/json"}
        if compte:
            entetes["Authorization"] = f"Bearer {self.jeton(compte)}"
        corps: bytes | None = None
        if json_ is not None:
            corps = json.dumps(json_).encode("utf-8")
            entetes["Content-Type"] = "application/json"
        elif form is not None or fichier is not None:
            corps, type_ = _multipart(form or {}, fichier)
            entetes["Content-Type"] = type_
        if params:
            chemin = f"{chemin}?{urllib.parse.urlencode(params, doseq=True)}"
        statut, reponse = self.transport(methode, chemin, entetes, corps)
        if statut not in attendu:
            raise ErreurPreparation(f"{methode} {chemin.split('?')[0]} ({compte or 'sans compte'}) : réponse {statut} "
                                    f"au lieu de {'/'.join(map(str, attendu))} : {reponse[:400].decode('utf-8', 'replace')}")
        if brut:
            return reponse
        if not reponse:
            return None
        try:
            return json.loads(reponse)
        except ValueError:
            return reponse

    def get(self, chemin, compte=None, **kw):
        return self.appel("GET", chemin, compte, **kw)

    def post(self, chemin, compte=None, corps=None, **kw):
        return self.appel("POST", chemin, compte, json_=corps if corps is not None else ({} if "form" not in kw
                                                                                          and "fichier" not in kw
                                                                                          else None), **kw)

    def put(self, chemin, compte=None, corps=None, **kw):
        return self.appel("PUT", chemin, compte, json_=corps if corps is not None else {}, **kw)

    def patch(self, chemin, compte=None, corps=None, **kw):
        return self.appel("PATCH", chemin, compte, json_=corps if corps is not None else {}, **kw)

    # ------------------------------------------------------------------ comptes

    def jeton(self, compte: str) -> str:
        if compte not in self._jetons:
            mot_de_passe = self.mot_de_passe_admin if compte == self.admin_email else self.mot_de_passe
            if not mot_de_passe:
                raise ErreurPreparation("Mot de passe de l'administrateur absent : renseignez TEST_MOT_DE_PASSE_ADMIN.")
            corps = json.dumps({"email": compte, "mot_de_passe": mot_de_passe}).encode("utf-8")
            statut, reponse = self.transport("POST", "/api/auth/login",
                                             {"Content-Type": "application/json", "Accept": "application/json"}, corps)
            if statut != 200:
                raise ErreurPreparation(f"Connexion refusée pour {compte} (réponse {statut}) : vérifiez le mot de passe "
                                        "et que la base est bien la copie de la base de démonstration.")
            self._jetons[compte] = json.loads(reponse)["access_token"]
        return self._jetons[compte]

    def moi(self, compte: str) -> dict:
        return self.get("/api/auth/me", compte)

    def id_de(self, compte: str) -> int:
        return self.moi(compte)["id"]

    # ------------------------------------------------------------------ référentiels

    def territoire(self, nom: str, type_: str = "commune") -> dict:
        lignes = self.get("/api/territoires", params={"type": type_})
        for ligne in lignes:
            if ligne["nom"] == nom:
                return ligne
        raise ErreurPreparation(f"Territoire {nom} ({type_}) absent : la base n'est pas la base de démonstration.")

    def module_id(self, numero: int, compte: str = APC) -> int:
        for module in self.get("/api/referentiel", compte)["modules"]:
            if module["numero"] == numero:
                return module["id"]
        raise ErreurPreparation(f"Module {numero} introuvable.")

    # ------------------------------------------------------------------ état de la base

    def verifier_base_propre(self, compte: str = APC) -> None:
        """Arrête la préparation si un plan est déjà déclenché sur le territoire du compte : le script part d'une
        copie propre de la base de démonstration et ne mélange pas deux préparations."""
        actifs = self.get("/api/plans/actifs", compte)
        if actifs:
            raise ErreurPreparation(
                f"{len(actifs)} plan(s) déjà déclenché(s) sur le territoire de {compte} : la base n'est pas propre. "
                "Remettez la copie de la base de démonstration, relancez l'API, puis relancez ce script.")

    # ------------------------------------------------------------------ journal de la préparation

    def etape(self, texte: str) -> None:
        if self.bavard:
            print(f"  - {texte}", flush=True)


def _multipart(champs: dict[str, str], fichier: tuple[str, bytes, str] | None) -> tuple[bytes, str]:
    limite = uuid.uuid4().hex
    morceaux: list[bytes] = []
    for nom, valeur in champs.items():
        morceaux.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n'.encode())
    if fichier:
        nom, contenu, type_ = fichier
        morceaux.append(f'--{limite}\r\nContent-Disposition: form-data; name="photo"; filename="{nom}"\r\n'
                        f"Content-Type: {type_}\r\n\r\n".encode() + contenu + b"\r\n")
    morceaux.append(f"--{limite}--\r\n".encode())
    return b"".join(morceaux), f"multipart/form-data; boundary={limite}"


def lancer(titre: str, preparer: Callable[[Api], dict]) -> int:
    """Point d'entrée des scripts : prépare, affiche ce qui est prêt et renvoie le code de sortie (0 = prêt)."""
    # Console Windows : accents et arabe affichés sans erreur d'encodage.
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
    print(f"Préparation : {titre}", flush=True)
    try:
        api = Api()
        print(f"  API : {api.base}", flush=True)
        resultat = preparer(api)
    except ErreurPreparation as erreur:
        print(f"ÉCHEC : {erreur}", file=sys.stderr, flush=True)
        return 1
    print("Prêt. Ouvrez les consignes du thème pour la suite à l'écran.", flush=True)
    for cle, valeur in resultat.items():
        print(f"  {cle} : {valeur}", flush=True)
    return 0
