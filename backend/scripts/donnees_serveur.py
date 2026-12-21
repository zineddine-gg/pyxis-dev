"""Suite 8, tâche 56 : données de départ du serveur de la faculté (base propre, complète, sans activité).

Remplit une base vide (SQLite ou PostgreSQL, selon DATABASE_URL) en passant par l'API de l'application, dans le même
processus : chaque compte est créé par l'administrateur, chaque désignation est faite par l'autorité qui la fait dans
la vraie vie (wali, président de l'APC, puis chaque directeur), chaque moyen est saisi par le directeur de son module.
Les droits, l'historique des désignations, les notifications et le journal sont donc ceux de l'application.

    python scripts/donnees_serveur.py              # remplit (ou complète) la base
    python scripts/donnees_serveur.py --verifier   # compte sans rien écrire
    python scripts/donnees_serveur.py --csv /chemin/comptes_serveur.csv

Mots de passe : jamais dans le code. DONNEES_MOT_DE_PASSE (tous les comptes de démonstration) et SEED_ADMIN_PASSWORD
(administrateur) sont lus dans l'environnement ou dans .env ; le script refuse de tourner si l'un manque ou fait moins
de 10 caractères. Le fichier comptes_serveur.csv (adresse, rôle, module, territoire, nom, fonction) ne contient aucun
mot de passe ; il est écrit hors du dépôt (dossier personnel par défaut).

Peuplé : la wilaya de Béjaïa et la commune d'El Kseur (voir taches/SUITE8-56_RAPPORT.md pour la règle des adresses).
Personnes fictives : noms tirés de _PRENOMS / _NOMS (app/seed.py), mobiles fictifs 0555… / 0661…, fixe fictif 03400….
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DEPOT = BACKEND.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

LONGUEUR_MIN = 10
NB_MODULES = 13
NB_PCO = 2
NB_AGENTS = 5
# Préfixes fictifs (choix de l'application, même convention que telephones_fictifs de app/seed.py).
MOBILE1, MOBILE2, FIXE = "0555", "0661", "03400"

# Une base où l'une de ces tables a des lignes a déjà servi : le script ne la touche pas.
TABLES_ACTIVITE = (
    "signalements", "plans", "alertes", "mises_en_alerte", "demandes_declenchement", "interventions",
    "evacuations", "points_situation", "incidents",
)

# Tâche 57 : moyens fictifs des six modules que MOYENS_DEMO laisse vides (4, 5, 6, 11, 12, 13), pour que chaque fiche
# du plan recense des moyens (contrôle CC-11). Choix du jeu de données d'essai, à remplacer par l'inventaire réel.
MOYENS_COMPLEMENT: dict[int, list[tuple[str, str, str]]] = {
    4: [("Mégaphones portatifs (lot)", "materiel", "disponible"), ("Véhicule de liaison", "vehicule", "disponible")],
    5: [("Camion de ravitaillement", "vehicule", "disponible"), ("Lot de rations alimentaires", "materiel", "disponible")],
    6: [("Groupe électrogène mobile", "materiel", "disponible"),
        ("Véhicule d'intervention technique", "vehicule", "disponible")],
    11: [("Postes radio portatifs (lot)", "materiel", "disponible"),
         ("Véhicule de liaison radio", "vehicule", "disponible")],
    12: [("Autocar de transport", "vehicule", "disponible"), ("Camion plateau", "vehicule", "disponible")],
    13: [("Véhicule de reconnaissance", "vehicule", "disponible"),
         ("Lot d'appareils de mesure", "materiel", "disponible")],
}


def moyens_du_module(numero: int) -> list[tuple[str, str, str]]:
    from app.seed import MOYENS_DEMO

    return list(MOYENS_DEMO.get(numero, [])) + list(MOYENS_COMPLEMENT.get(numero, []))


# Comptes attendus par rôle (tâche 56) : rien d'autre.
ATTENDU = {
    "admin": 1,
    "wali": 1,
    "president_apc": 2,
    "secretaire_general": 2,
    "citoyen": 2,
    "directeur_module": 2 * NB_MODULES,
    "responsable_module": 2 * NB_MODULES * NB_PCO,
    "agent_module": 2 * NB_MODULES * NB_AGENTS,
}


class Refus(Exception):
    """Le script ne peut pas continuer (message en français pour le chef de projet)."""


# ---------------------------------------------------------------------- mots de passe et activité


def lire_env(nom: str, fichier: Path = BACKEND / ".env") -> str:
    """Variable d'environnement, sinon sa valeur dans backend/.env (le fichier lu par l'application)."""
    valeur = os.environ.get(nom)
    if valeur is not None:
        return valeur
    if fichier.is_file():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            cle, egal, reste = ligne.strip().partition("=")
            if egal and cle.strip() == nom and not cle.strip().startswith("#"):
                return reste.strip().strip('"').strip("'")
    return ""


def verifier_mots_de_passe(donnees: str | None, admin: str | None) -> list[str]:
    erreurs = []
    for nom, valeur in (("DONNEES_MOT_DE_PASSE", donnees), ("SEED_ADMIN_PASSWORD", admin)):
        if not valeur:
            erreurs.append(f"{nom} manque : donnez-le dans l'environnement ou dans .env (jamais dans le code).")
        elif len(valeur) < LONGUEUR_MIN:
            erreurs.append(f"{nom} fait moins de {LONGUEUR_MIN} caractères.")
    return erreurs


def moteur_lecture(url):
    """Moteur à part pour lire la structure de la base : l'inspection garde des informations en cache sur son moteur,
    ce qui tromperait la préparation de la base par l'application (index déjà créés)."""
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    return create_engine(url, poolclass=NullPool)


def activite(engine) -> dict[str, int]:
    """Lignes d'activité par table (tables absentes : base neuve, rien)."""
    from sqlalchemy import inspect, text

    lecture = moteur_lecture(engine.url)
    try:
        presentes = set(inspect(lecture).get_table_names())
        with lecture.connect() as c:
            return {t: c.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar_one()
                    for t in TABLES_ACTIVITE if t in presentes}
    finally:
        lecture.dispose()


def refuser_si_activite(engine) -> None:
    lignes = {t: n for t, n in activite(engine).items() if n}
    if lignes:
        detail = ", ".join(f"{t} : {n}" for t, n in lignes.items())
        raise Refus(f"La base a déjà de l'activité ({detail}). Ce script ne remplit qu'une base neuve ou déjà "
                    f"remplie par lui. Repartez d'une base vide.")


# ---------------------------------------------------------------------- personnes fictives


def nom_fictif(rang: int) -> str:
    from app.seed import _NOMS, _PRENOMS

    return f"{_PRENOMS[rang % len(_PRENOMS)]} {_NOMS[(rang * 7 + rang // len(_NOMS)) % len(_NOMS)]}"


class Numeros:
    """Deux mobiles fictifs par adresse (0555… et 0661…, comme telephones_fictifs), sans doublon : en cas de
    collision, le nombre suivant est pris (règle déterministe, écrite dans le rapport)."""

    def __init__(self, deja: set[str] | None = None) -> None:
        self.pris: set[str] = set(deja or ())

    def pour(self, email: str) -> tuple[str, str]:
        n = zlib.crc32(email.encode()) % 1_000_000
        while f"{MOBILE1}{n:06d}" in self.pris or f"{MOBILE2}{n:06d}" in self.pris:
            n = (n + 1) % 1_000_000
        m1, m2 = f"{MOBILE1}{n:06d}", f"{MOBILE2}{n:06d}"
        self.pris |= {m1, m2}
        return m1, m2


def fixe_fictif(rang: int) -> str:
    """Fixe fictif à 9 chiffres : indicatif 034 suivi de 00 (aucun abonné), puis le rang."""
    return f"{FIXE}{rang:04d}"


# ---------------------------------------------------------------------- plan des comptes


@dataclass
class Compte:
    email: str
    role: str  # rôle final (après désignation pour les comptes de module)
    unite: str  # "elkseur" ou "wilaya"
    module: int | None = None
    rang: int = 0  # suppléant 1-2, agent 1-5
    nom: str = ""
    fonction: str = ""
    territoire: str = ""  # territoire de rattachement du compte : "elkseur", "wilaya" ou "bejaia"


def adresse_pcf(n: int, unite: str) -> str:
    if unite == "wilaya":
        return f"directeur.m{n}@cadm.dz"
    return "pcf.elkseur@cadm.dz" if n == 1 else f"pcf.m{n}.elkseur@cadm.dz"


def adresse_pco(n: int, unite: str, rang: int) -> str:
    return f"resp{'' if rang == 1 else rang}.m{n}.{unite}@cadm.dz"


def adresse_agent(n: int, unite: str, rang: int) -> str:
    return f"agent{'' if rang == 1 else rang}.m{n}.{unite}@cadm.dz"


def plan_des_comptes(admin_email: str) -> list[Compte]:
    from app.modules.organismes.autorites import titre_autorite

    comptes = [
        Compte(admin_email, "admin", "wilaya", fonction="Administrateur — wilaya de Béjaïa", territoire="wilaya"),
        Compte("wali@cadm.dz", "wali", "wilaya", fonction="Wali de Béjaïa", territoire="wilaya"),
        Compte("apc.elkseur@cadm.dz", "president_apc", "elkseur", fonction="Président de l'APC d'El Kseur",
               territoire="elkseur"),
        Compte("apc.bejaia@cadm.dz", "president_apc", "bejaia", fonction="Président de l'APC de Béjaïa",
               territoire="bejaia"),
        Compte("sg.elkseur@cadm.dz", "secretaire_general", "elkseur", fonction="Secrétaire général — commune d'El Kseur",
               territoire="elkseur"),
        Compte("sg.wilaya@cadm.dz", "secretaire_general", "wilaya", fonction="Secrétaire général — wilaya de Béjaïa",
               territoire="wilaya"),
        Compte("citoyen.elkseur@cadm.dz", "citoyen", "elkseur", fonction="Citoyen — El Kseur", territoire="elkseur"),
        Compte("citoyen.bejaia@cadm.dz", "citoyen", "bejaia", fonction="Citoyen — Béjaïa", territoire="bejaia"),
    ]
    for unite, niveau in (("elkseur", "commune"), ("wilaya", "wilaya")):
        for n in range(1, NB_MODULES + 1):
            comptes.append(Compte(adresse_pcf(n, unite), "directeur_module", unite, n,
                                  fonction=f"{titre_autorite(n, niveau)} — PCF du module {n}", territoire=unite))
            for r in range(1, NB_PCO + 1):
                comptes.append(Compte(adresse_pco(n, unite, r), "responsable_module", unite, n, r,
                                      fonction=f"PCO n° {r} du module {n}", territoire=unite))
            for r in range(1, NB_AGENTS + 1):
                # Un agent est rattaché à une commune (règle de l'application) : ceux de la wilaya le sont au
                # chef-lieu, Béjaïa (point à faire valider, voir le rapport).
                comptes.append(Compte(adresse_agent(n, unite, r), "agent_module", unite, n, r,
                                      fonction=f"Agent {r} du module {n}",
                                      territoire="elkseur" if unite == "elkseur" else "bejaia"))
    for rang, c in enumerate(comptes):
        c.nom = nom_fictif(rang)
    return comptes


# ---------------------------------------------------------------------- remplissage par l'API


@dataclass
class Bilan:
    crees: int = 0
    designations: int = 0
    moyens: int = 0
    deja: int = 0
    messages: list[str] = field(default_factory=list)


class Api:
    def __init__(self, client) -> None:
        self.client = client
        self.jetons: dict[str, str] = {}

    def appel(self, methode: str, chemin: str, jeton: str | None = None, attendu: tuple[int, ...] = (200, 201),
              **kwargs):
        entetes = {"Authorization": f"Bearer {jeton}"} if jeton else {}
        r = self.client.request(methode, chemin, headers=entetes, **kwargs)
        if r.status_code not in attendu:
            raise Refus(f"{methode} {chemin} : {r.status_code} {r.text[:400]}")
        return r.json() if r.content else None

    def jeton(self, email: str, mot_de_passe: str) -> str:
        if email not in self.jetons:
            data = self.appel("POST", "/api/auth/login", json={"email": email, "mot_de_passe": mot_de_passe})
            self.jetons[email] = data["access_token"]
        return self.jetons[email]


def _referentiel(db):
    from sqlalchemy import select

    from app.modules.organismes.models import Module
    from app.modules.territoires.models import Territoire
    from app.seed import WILAYA

    t = {(x.type, x.nom): x.id for x in db.scalars(select(Territoire))}
    territoires = {"wilaya": t[("wilaya", WILAYA[1])], "elkseur": t[("commune", "El Kseur")],
                   "bejaia": t[("commune", "Béjaïa")]}
    modules = {m.numero: m.id for m in db.scalars(select(Module))}
    return territoires, modules


def _utilisateurs(db) -> dict:
    from sqlalchemy import select

    from app.modules.auth.models import User

    return {u.email: u for u in db.scalars(select(User))}


def remplir(client, mot_de_passe: str, admin_email: str, admin_mdp: str, dire=print) -> Bilan:
    """Crée ce qui manque (comptes, désignations du semestre en cours, moyens) ; ne crée jamais de doublon."""
    from sqlalchemy import select

    from app.core import database
    from app.modules.designations import horloge
    from app.modules.designations.service import DesignationService
    from app.modules.moyens.models import Moyen

    refuser_si_activite(database.get_engine())
    api, bilan = Api(client), Bilan()
    plan = plan_des_comptes(admin_email)

    with database.new_session() as db:
        territoires, modules = _referentiel(db)
        existants = _utilisateurs(db)
        if admin_email not in existants:
            raise Refus(f"Administrateur {admin_email} absent : vérifiez SEED_ADMIN_EMAIL et SEED_ADMIN_PASSWORD.")
        numeros = Numeros({n for u in existants.values() for n in (u.telephone, u.telephone2) if n})

    admin = api.jeton(admin_email, admin_mdp)
    fixes = 0
    # 1. Comptes (créés par l'administrateur ; citoyens inscrits par la page d'inscription).
    for c in plan:
        if c.email in existants or c.role == "admin":
            if c.email in existants and c.role != "admin":
                bilan.deja += 1
            continue
        m1, m2 = numeros.pour(c.email)
        territoire_id = territoires[c.territoire]
        if c.role == "citoyen":
            jeton = api.appel("POST", "/api/auth/register", json={
                "nom_complet": c.nom, "email": c.email, "telephone": m1, "mot_de_passe": mot_de_passe,
                "commune_id": territoire_id, "notice_lue": True, "majeur_ou_accord": True})["access_token"]
            api.appel("PATCH", "/api/auth/me/telephones", jeton, json={"telephone": m1, "telephone2": m2})
        elif c.role in ATTENDU and c.module is None:
            api.appel("POST", "/api/utilisateurs", admin, json={
                "nom_complet": c.nom, "email": c.email, "role_code": c.role, "telephone": m1, "telephone2": m2,
                "mot_de_passe": mot_de_passe, "territoire_id": territoire_id})
        else:
            # Compte de module : créé sans rôle (D9), avec son profil ; le rôle vient de la désignation.
            responsable = c.role in ("directeur_module", "responsable_module")
            fixes += 1
            api.appel("POST", "/api/utilisateurs", admin, json={
                "nom_complet": c.nom, "email": c.email, "role_code": "sans_role", "telephone": m1, "telephone2": m2,
                "telephone_fixe": fixe_fictif(fixes) if responsable else None,
                "profil": "responsable" if responsable else "agent", "mot_de_passe": mot_de_passe,
                "territoire_id": territoire_id})
        bilan.crees += 1
    # Administrateur : ses deux numéros fictifs (il les saisit lui-même, comme tout compte).
    with database.new_session() as db:
        moi = _utilisateurs(db)[admin_email]
        sans_numero = not moi.telephone
    if sans_numero:
        m1, m2 = numeros.pour(admin_email)
        api.appel("PATCH", "/api/auth/me/telephones", admin, json={"telephone": m1, "telephone2": m2})

    # 2. Désignations du semestre en cours, faites par l'autorité de la vraie vie.
    with database.new_session() as db:
        ids = {e: u.id for e, u in _utilisateurs(db).items()}
        periode = horloge.periode_en_cours(db)
        service = DesignationService(db)
        deja = {c.email for c in plan if c.email in ids and service.occupation(ids[c.email], periode.id) is not None}

    def designer(par: str, c: Compte) -> None:
        if c.email in deja:
            return
        api.appel("POST", "/api/designations", api.jeton(par, mot_de_passe), json={
            "periode": "en_cours", "role_code": c.role, "compte_id": ids[c.email], "module_id": modules[c.module],
            "territoire_id": territoires[c.unite]})
        bilan.designations += 1

    autorite = {"elkseur": "apc.elkseur@cadm.dz", "wilaya": "wali@cadm.dz"}
    directeurs = [c for c in plan if c.role == "directeur_module"]
    for c in directeurs:
        # Décret 19-59, art. 43 : le wali (wilaya) et le président de l'APC (commune) désignent les directeurs.
        designer(autorite[c.unite], c)
    for d in directeurs:
        for c in plan:
            if c.module == d.module and c.unite == d.unite and c.role in ("responsable_module", "agent_module"):
                designer(d.email, c)

    # 3. Moyens : MOYENS_DEMO (et MOYENS_COMPLEMENT) saisis par le directeur de chaque module, commune et wilaya.
    with database.new_session() as db:
        presents = {(m.territoire_id, m.organisme.module_id, m.designation) for m in db.scalars(select(Moyen))}
    for d in directeurs:
        for designation, type_, etat in moyens_du_module(d.module):
            if (territoires[d.unite], modules[d.module], designation) in presents:
                continue
            api.appel("POST", "/api/moyens", api.jeton(d.email, mot_de_passe),
                      json={"designation": designation, "type": type_, "etat": etat, "quantite": 1})
            bilan.moyens += 1
    return bilan


# ---------------------------------------------------------------------- vérification (lecture seule)

UNITES = ("commune El Kseur", "wilaya Béjaïa")


def libelle(territoire) -> str:
    return f"{territoire.type} {territoire.nom}" if territoire is not None else "—"



def compter(engine) -> dict:
    """Comptes par rôle, par module et par territoire, désignations du semestre et moyens ; n'écrit rien."""
    from sqlalchemy import inspect, select
    from sqlalchemy.orm import Session

    resultat: dict = {"tables": False}
    lecture = moteur_lecture(engine.url)
    try:
        presentes = set(inspect(lecture).get_table_names())
    finally:
        lecture.dispose()
    if "utilisateurs" not in presentes:
        return resultat
    from app.modules.auth.models import User
    from app.modules.designations.models import Designation
    from app.modules.moyens.models import Moyen

    with Session(engine) as db:
        actifs = [u for u in db.scalars(select(User)) if u.actif]
        resultat.update(tables=True, roles=Counter(u.role_code for u in actifs))
        noms = {u.territoire_id: libelle(u.territoire) for u in actifs}
        resultat["territoires"] = Counter(noms[u.territoire_id] for u in actifs)
        designations = [d for d in db.scalars(select(Designation)) if d.etat == "en_vigueur"]
        resultat["designations"] = Counter(
            (d.periode.libelle, libelle(d.territoire), d.module.numero, d.role_code) for d in designations)
        resultat["designations_total"] = len(designations)
        resultat["periodes"] = sorted({d.periode.libelle for d in designations})
        resultat["moyens"] = Counter((libelle(m.territoire), m.organisme.module_ref.numero
                                      if m.organisme.module_ref else 0) for m in db.scalars(select(Moyen)))
    resultat["activite"] = activite(engine)
    return resultat


def ecarts(resultat: dict) -> list[str]:
    if not resultat.get("tables"):
        return ["Base vide : aucune table (lancez le script sans --verifier)."]
    out = []
    roles = resultat["roles"]
    for role, n in ATTENDU.items():
        if roles.get(role, 0) != n:
            out.append(f"Rôle {role} : {roles.get(role, 0)} compte(s), {n} attendu(s).")
    for role, n in roles.items():
        if role not in ATTENDU:
            out.append(f"Rôle {role} : {n} compte(s) en dehors du jeu de données.")
    par_unite = Counter((t, r) for (_, t, _, r), n in resultat["designations"].items() for _ in range(n))
    for unite in UNITES:
        for role, n in (("directeur_module", NB_MODULES), ("responsable_module", NB_MODULES * NB_PCO),
                        ("agent_module", NB_MODULES * NB_AGENTS)):
            if par_unite.get((unite, role), 0) != n:
                out.append(f"{unite} : {par_unite.get((unite, role), 0)} désignation(s) {role}, {n} attendue(s).")
    for table, n in resultat["activite"].items():
        if n:
            out.append(f"Activité : {n} ligne(s) dans {table}.")
    return out


def afficher(resultat: dict, dire=print) -> None:
    if not resultat.get("tables"):
        dire("Base vide.")
        return
    dire("Comptes actifs par rôle :")
    for role, n in sorted(resultat["roles"].items()):
        dire(f"  {role:22} {n:>4}")
    dire("Comptes actifs par territoire de rattachement :")
    for t, n in sorted(resultat["territoires"].items()):
        dire(f"  {t:22} {n:>4}")
    dire(f"Désignations en vigueur : {resultat['designations_total']} ({', '.join(resultat['periodes']) or '—'})")
    par_module = Counter()
    for (_, unite, module, role), n in resultat["designations"].items():
        par_module[(unite, module, role)] += n
    for unite in sorted({u for u, _, _ in par_module}):
        dire(f"  {unite} :")
        for module in range(1, NB_MODULES + 1):
            dire(f"    module {module:>2} : PCF {par_module[(unite, module, 'directeur_module')]}, "
                 f"PCO {par_module[(unite, module, 'responsable_module')]}, "
                 f"agents {par_module[(unite, module, 'agent_module')]}")
    dire(f"Moyens : {sum(resultat['moyens'].values())} ligne(s)")
    dire("Activité : " + (", ".join(f"{t} {n}" for t, n in resultat["activite"].items()) or "aucune table"))


# ---------------------------------------------------------------------- CSV


def ecrire_csv(engine, chemin: Path, admin_email: str) -> int:
    """adresse, rôle, module, territoire, nom, fonction : aucun mot de passe."""
    from sqlalchemy.orm import Session

    from app.modules.designations import horloge
    from app.modules.designations.service import DesignationService

    plan = plan_des_comptes(admin_email)
    with Session(engine) as db:
        users = _utilisateurs(db)
        periode = horloge.periode_en_cours(db)
        service = DesignationService(db)
        lignes = []
        for c in plan:
            u = users.get(c.email)
            if u is None:
                continue
            d = service.occupation(u.id, periode.id)
            territoire = libelle(d.territoire if d is not None else u.territoire)
            lignes.append([u.email, u.role_code, c.module or "", territoire, u.nom_complet, c.fonction])
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["adresse", "role", "module", "territoire", "nom", "fonction"])
        w.writerows(lignes)
    return len(lignes)


def dans_le_depot(chemin: Path) -> bool:
    # Suite 12, tâche 94 : dans l'image Docker, le dossier au-dessus de backend/ est la racine « / », pas un dépôt git.
    if not (DEPOT / ".git").exists():
        return False
    try:
        chemin.resolve().relative_to(DEPOT.resolve())
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------- programme


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verifier", action="store_true", help="compter sans rien écrire")
    parser.add_argument("--csv", type=Path, default=Path.home() / "comptes_serveur.csv",
                        help="fichier des comptes (sans mot de passe), hors du dépôt (défaut : ~/comptes_serveur.csv)")
    args = parser.parse_args(argv)

    if not args.verifier:
        erreurs = verifier_mots_de_passe(lire_env("DONNEES_MOT_DE_PASSE"), lire_env("SEED_ADMIN_PASSWORD"))
        if erreurs:
            for e in erreurs:
                print(f"Refus : {e}", file=sys.stderr)
            return 2
    # Ce processus seulement : pas de comptes de démonstration du seed ni de tâches de fond pendant le remplissage.
    os.environ["SEED_DEMO_DATA"] = "false"
    os.environ["TACHES_PERIODIQUES"] = "false"
    from app.core import database
    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    engine = database.configure(settings.database_url)

    if args.verifier:
        resultat = compter(engine)
        afficher(resultat)
        problemes = ecarts(resultat)
        for p in problemes:
            print(f"Écart : {p}")
        print("Conforme." if not problemes else f"{len(problemes)} écart(s).")
        return 0 if not problemes else 1

    try:
        refuser_si_activite(engine)
        from fastapi.testclient import TestClient

        from app.main import create_app

        with TestClient(create_app()) as client:
            bilan = remplir(client, lire_env("DONNEES_MOT_DE_PASSE"), settings.seed_admin_email,
                            lire_env("SEED_ADMIN_PASSWORD"))
    except Refus as e:
        print(f"Refus : {e}", file=sys.stderr)
        return 1
    print(f"Comptes créés : {bilan.crees} (déjà présents : {bilan.deja}) ; désignations : {bilan.designations} ; "
          f"moyens : {bilan.moyens}")
    if dans_le_depot(args.csv):
        print(f"Attention : {args.csv} est dans le dépôt (il est ignoré par git, ne le poussez pas).")
    n = ecrire_csv(engine, args.csv, settings.seed_admin_email)
    print(f"{n} comptes écrits dans {args.csv} (sans mot de passe).")
    resultat = compter(engine)
    afficher(resultat)
    problemes = ecarts(resultat)
    for p in problemes:
        print(f"Écart : {p}")
    return 0 if not problemes else 1


if __name__ == "__main__":
    raise SystemExit(main())
