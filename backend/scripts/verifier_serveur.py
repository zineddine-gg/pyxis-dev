"""Suite 8, tâche 58 : vérification du serveur de la faculté, sans rien écrire.

    cd /opt/cadm/backend
    .venv/bin/python scripts/verifier_serveur.py            # lit backend/.env
    .venv/bin/python scripts/verifier_serveur.py --env /chemin/vers/.env

Contrôles, dans l'ordre :
1. réglages : clé secrète (refus d'une clé vide, d'exemple ou de moins de 32 caractères), pas de jeu de démonstration,
   pas d'horloge de démonstration, origines des navigateurs, SMS ;
2. base : connexion, comptes attendus (tâche 56), plans ORSEC en vigueur d'El Kseur et de la wilaya (tâche 57),
   champs des pages légales (tâche 61 : « ATTENTION » tant qu'ils sont vides) ;
3. fichiers déposés : dossier présent et accessible en écriture ;
4. services IA : chacun est dit « allumé » ou « éteint ». Un service éteint n'est pas une erreur : la fonction est
   simplement absente de l'application.

Code de sortie : 0 si rien ne bloque, 1 si un contrôle échoue, 2 si la clé secrète est refusée (rien d'autre n'est
contrôlé tant qu'elle n'est pas corrigée).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
BACKEND = DOSSIER.parent
if str(DOSSIER) not in sys.path:
    sys.path.insert(0, str(DOSSIER))
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

OK, ATTENTION, ECHEC, ETEINT = "OK", "ATTENTION", "ÉCHEC", "ÉTEINT"
DELAI_RESEAU = 3.0


@dataclass
class Bilan:
    lignes: list[tuple[str, str, str]] = field(default_factory=list)

    def note(self, etat: str, sujet: str, detail: str = "") -> None:
        self.lignes.append((etat, sujet, detail))

    @property
    def echecs(self) -> int:
        return sum(1 for e, _, _ in self.lignes if e == ECHEC)

    def afficher(self, sortie=sys.stdout) -> None:
        for etat, sujet, detail in self.lignes:
            print(f"[{etat:9}] {sujet}" + (f" : {detail}" if detail else ""), file=sortie)


def lire_reglages(fichier: Path):
    from app.core.config import Settings

    return Settings(_env_file=fichier)


def lire_brut(fichier: Path) -> dict[str, str]:
    """Variables du fichier .env (lues par les services à part, comme OLLAMA_HOST), sans les interpréter."""
    valeurs: dict[str, str] = {}
    if fichier.is_file():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                cle, valeur = ligne.split("=", 1)
                valeurs[cle.strip()] = valeur.strip().strip('"').strip("'")
    return valeurs


def secret_refuse(secret: str) -> str | None:
    from app.core.securite_http import SecretFaibleError, verifier_secret_jwt

    try:
        verifier_secret_jwt(secret or "", autoriser_faible=False)
    except SecretFaibleError as e:
        return str(e)
    return None


def joignable(url: str) -> tuple[bool, str]:
    """Une réponse HTTP, quelle qu'elle soit, montre que le service écoute ; pas de réponse : éteint."""
    try:
        with urllib.request.urlopen(url, timeout=DELAI_RESEAU) as r:  # noqa: S310 (adresses du serveur local)
            return True, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return True, f"HTTP {e.code}"
    except (urllib.error.URLError, OSError, ValueError) as e:
        return False, str(getattr(e, "reason", e))


def modeles_ollama(hote: str) -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{hote.rstrip('/')}/api/tags", timeout=DELAI_RESEAU) as r:  # noqa: S310
            return [m.get("name", "") for m in json.loads(r.read()).get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        return None


def dossier_modele(chemin: str) -> Path:
    p = Path(chemin)
    return p if p.is_absolute() else BACKEND / p


# ---------------------------------------------------------------------- contrôles


def controler_reglages(s, bilan: Bilan) -> None:
    bilan.note(OK, "Clé secrète", "64 caractères ou plus conseillés" if len(s.jwt_secret) < 64 else "")
    if s.jwt_secret_faible_autorise:
        bilan.note(ECHEC, "JWT_SECRET_FAIBLE_AUTORISE", "doit être false sur un serveur")
    bilan.note(ECHEC if s.seed_demo_data else OK, "SEED_DEMO_DATA", "doit être false" if s.seed_demo_data else "false")
    bilan.note(ECHEC if s.demo_horloge else OK, "DEMO_HORLOGE", "doit être false" if s.demo_horloge else "false")
    if not s.seed_admin_password:
        bilan.note(ATTENTION, "SEED_ADMIN_PASSWORD", "vide : aucun administrateur ne sera créé sur une base neuve")
    locales = [o for o in s.cors_origins if "localhost" in o or "127.0.0.1" in o or "A_REMPLIR" in o]
    bilan.note(ATTENTION if locales or not s.cors_origins else OK, "CORS_ORIGINS",
               f"à remplacer par l'adresse de nginx : {', '.join(locales)}" if locales else ", ".join(s.cors_origins))
    if s.sms_gate_actif:
        bilan.note(ATTENTION, "SMS", "allumés : le téléphone doit être sur le même réseau local que le serveur")
    else:
        bilan.note(ETEINT, "SMS", "SMS_GATE_ACTIF=false")
    if not s.database_url.startswith("postgresql"):
        bilan.note(ATTENTION, "DATABASE_URL", "PostgreSQL attendu sur le serveur (SQLite : un seul processus)")


def controler_base(s, bilan: Bilan) -> None:
    from sqlalchemy import create_engine, inspect, select, text
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import NullPool

    try:
        engine = create_engine(s.database_url, poolclass=NullPool)
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception as e:  # noqa: BLE001 (toute erreur de connexion est un échec à signaler)
        bilan.note(ECHEC, "Base de données", f"connexion impossible ({type(e).__name__})")
        return
    try:
        tables = set(inspect(engine).get_table_names())
        if "utilisateurs" not in tables:
            bilan.note(ECHEC, "Base de données", "tables absentes : démarrer l'API une fois, puis donnees_serveur.py")
            return
        bilan.note(OK, "Base de données", engine.url.render_as_string(hide_password=True))
        controler_comptes(engine, bilan)
        from app.modules.redaction.models import PlanOrsec

        with Session(engine) as db:
            plans = list(db.scalars(select(PlanOrsec).where(PlanOrsec.etat == "en_vigueur")))
            for niveau, nom in (("commune", "El Kseur"), ("wilaya", "Béjaïa")):
                trouve = next((p for p in plans if p.niveau == niveau and p.territoire.nom == nom), None)
                if trouve is None:
                    bilan.note(ECHEC, f"Plan ORSEC {niveau} {nom}", "aucun plan en vigueur (scripts/plan_serveur.py)")
                else:
                    periode = trouve.periode.libelle if trouve.periode else "sans semestre"
                    bilan.note(OK, f"Plan ORSEC {niveau} {nom}", f"en vigueur, {periode}")
            controler_pages_legales(db, bilan)
    finally:
        engine.dispose()


# Tâche 61 : champs des pages légales et de la notice « Confidentialité » (page Paramètres de l'administrateur).
CHAMPS_LEGAUX = {
    "responsable_traitement": "responsable du traitement",
    "contact_donnees": "contact pour les données",
    "editeur_application": "éditeur",
    "responsable_publication": "directeur de la publication",
    "hebergeur": "hébergeur",
    "numero_declaration_anpdp": "numéro de déclaration à l'autorité nationale",
}


def controler_pages_legales(db, bilan: Bilan) -> None:
    """Un champ vide n'est pas une erreur (les pages affichent « à renseigner par l'administrateur »), mais il doit
    être rempli avant que de vraies personnes utilisent l'application (loi 18-07, art. 12 à 14 et 32)."""
    from app.modules.plans.models import Parametres

    params = db.get(Parametres, 1)  # lecture seule : pas de ligne créée ici
    vides = [libelle for champ, libelle in CHAMPS_LEGAUX.items() if not getattr(params, champ, None)]
    if vides:
        bilan.note(ATTENTION, "Pages légales", "à renseigner (Paramètres) : " + ", ".join(vides))
    else:
        bilan.note(OK, "Pages légales", "éditeur, hébergeur, responsable, contact et déclaration renseignés")


def controler_comptes(engine, bilan: Bilan) -> None:
    import donnees_serveur as ds

    resultat = ds.compter(engine)
    ecarts = ds.ecarts(resultat)
    total = sum(resultat["roles"].values())
    en_service = any(resultat["activite"].values())
    if ecarts:
        # Le jour de l'installation, un écart est une erreur ; une fois l'application en service (citoyens inscrits,
        # signalements), le nombre de comptes change normalement.
        bilan.note(ATTENTION if en_service else ECHEC, "Comptes",
                   f"{total} comptes ; écarts avec le jeu de la tâche 56 : " + " ; ".join(ecarts[:5]))
    else:
        bilan.note(OK, "Comptes", f"{total} comptes, désignations du semestre complètes")
    activite = {t: n for t, n in resultat["activite"].items() if n}
    if activite:
        bilan.note(ATTENTION, "Activité", ", ".join(f"{t} : {n}" for t, n in activite.items()))


def controler_fichiers(s, bilan: Bilan) -> None:
    import os

    dossier = Path(s.upload_dir)
    if not dossier.is_dir():
        bilan.note(ECHEC, "UPLOAD_DIR", f"{dossier} absent")
    elif not os.access(dossier, os.W_OK):
        bilan.note(ECHEC, "UPLOAD_DIR", f"{dossier} : pas d'écriture pour cet utilisateur")
    else:
        bilan.note(OK, "UPLOAD_DIR", str(dossier))


def controler_ia(s, brut: dict[str, str], bilan: Bilan) -> None:
    # Dictée et traduction : dans l'API, à partir des dossiers de modèles.
    for nom, chemin, temoin in (
        ("Dictée (Whisper large-v3-turbo)", s.dictee_modele_turbo_dir, "model.bin"),
        ("Dictée (Whisper small)", s.dictee_modele_precis_dir, "model.bin"),
        ("Dictée (Whisper base)", s.dictee_modele_dir, "model.bin"),
        ("Dictée kabyle", s.dictee_modele_kab_dir, "tokens.txt"),
        ("Dictée darija algérienne", s.dictee_modele_darija_dir, "model.bin"),
        ("Traduction (NLLB-200)", s.traduction_modele_dir, "model.bin"),
    ):
        present = (dossier_modele(chemin) / temoin).is_file()
        bilan.note(OK if present else ETEINT, nom, str(dossier_modele(chemin)) + ("" if present else " : modèle absent"))
    bilan.note(OK if s.dictee_materiel == "auto" else ATTENTION, "Matériel de la dictée",
               "auto (carte NVIDIA si elle marche)" if s.dictee_materiel == "auto" else "cpu seulement")
    bilan.note(OK, "Matériel de la traduction",
               "carte NVIDIA (retour sur le processeur si elle échoue)" if s.traduction_materiel == "cuda"
               else "processeur")
    # Service IA de l'équipe.
    ecoute, detail = joignable(s.ai_service_url)
    bilan.note(OK if ecoute else ETEINT, "Service IA de l'équipe", f"{s.ai_service_url} ({detail})")
    for nom, actif in (("Analyse des photos", s.analyse_photo_active), ("Proposition de moyens", s.proposition_ia_active),
                       ("Conseiller", s.conseil_ia_active)):
        if actif and not ecoute:
            bilan.note(ATTENTION, nom, "activé mais le service IA ne répond pas : l'application se passe de lui")
        else:
            bilan.note(OK if actif else ETEINT, nom, "activé" if actif else "désactivé dans .env")
    hote = brut.get("OLLAMA_HOST", "")
    if hote:
        modeles = modeles_ollama(hote)
        if modeles is None:
            bilan.note(ETEINT, "Ollama", f"{hote} ne répond pas")
        else:
            bilan.note(OK, "Ollama", f"{hote} : {', '.join(modeles) or 'aucun modèle téléchargé'}")
    else:
        bilan.note(ETEINT, "Ollama", "OLLAMA_HOST absent de .env")


def verifier(fichier: Path, sortie=sys.stdout) -> int:
    s = lire_reglages(fichier)
    refus = secret_refuse(s.jwt_secret)
    if refus:
        print(f"[{ECHEC:9}] Clé secrète : {refus}", file=sortie)
        return 2
    bilan = Bilan()
    controler_reglages(s, bilan)
    controler_base(s, bilan)
    controler_fichiers(s, bilan)
    controler_ia(s, lire_brut(fichier), bilan)
    bilan.afficher(sortie)
    print("Conforme." if not bilan.echecs else f"{bilan.echecs} contrôle(s) en échec.", file=sortie)
    return 1 if bilan.echecs else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vérifie le serveur CADM (n'écrit rien).")
    parser.add_argument("--env", type=Path, default=BACKEND / ".env", help="Fichier de réglages (défaut backend/.env).")
    args = parser.parse_args(argv)
    if not args.env.is_file():
        print(f"[{ECHEC:9}] Fichier de réglages absent : {args.env}", file=sys.stderr)
        return 1
    return verifier(args.env)


if __name__ == "__main__":
    raise SystemExit(main())
