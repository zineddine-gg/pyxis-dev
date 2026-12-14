"""Sauvegarde et restauration de la base CADM (PostgreSQL ou SQLite) et des fichiers déposés (suite 3, tâche 22).

Sans dépendance hors de la bibliothèque standard de Python : le script tourne sur le serveur, sur un poste Windows ou
dans le conteneur `sauvegarde` de Docker Compose. Pour PostgreSQL, il appelle pg_dump, pg_restore et psql (de la même
version majeure que le serveur, 16 dans Docker) ; le mot de passe passe par l'environnement (PGPASSWORD), jamais par
la ligne de commande.

Une sauvegarde est un dossier `cadm-AAAAMMJJ-HHMMSS` qui contient :
- `base.dump` (PostgreSQL, format personnalisé de pg_dump) ou `base.sqlite` (copie cohérente, API de sauvegarde) ;
- `fichiers.tar.gz` : photos des signalements et scans signés (dossier UPLOAD_DIR), s'il existe ;
- `manifeste.json` : date, type de base, empreinte SHA-256 de chaque fichier, nombre de lignes de chaque table.

La restauration vérifie d'abord les empreintes (sauvegarde abîmée : rien n'est touché), remplace la base et les
fichiers, puis recompte les lignes de chaque table et les compare au manifeste (essai de restauration).

    python scripts/sauvegarde.py sauvegarder [--base URL] [--fichiers DOSSIER] [--dossier sauvegardes]
    python scripts/sauvegarde.py restaurer CHEMIN_DE_LA_SAUVEGARDE --oui [--base URL] [--fichiers DOSSIER]

La base est lue dans --base, sinon DATABASE_URL, sinon les variables POSTGRES_* (Docker). Arrêtez le serveur avant de
restaurer une base SQLite.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

VERSION_MANIFESTE = 1
MANIFESTE = "manifeste.json"
ARCHIVE_FICHIERS = "fichiers.tar.gz"
REQUETE_LIGNES_PG = (
    "SELECT table_name, (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I.%I', "
    "table_schema, table_name), false, true, '')))[1]::text FROM information_schema.tables "
    "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY 1"
)


class ErreurSauvegarde(Exception):
    pass


# ---------------------------------------------------------------------- base visée


class Base:
    """Base désignée par une adresse SQLAlchemy (postgresql+psycopg://… ou sqlite:///…)."""

    def __init__(self, url: str):
        self.url = url
        self.type = "sqlite" if url.startswith("sqlite") else "postgresql" if url.startswith("postgres") else ""
        if not self.type:
            raise ErreurSauvegarde("Adresse de base non reconnue : seules PostgreSQL et SQLite sont prises en charge.")

    # SQLite ------------------------------------------------------------
    @property
    def fichier_sqlite(self) -> Path:
        chemin = self.url.split("///", 1)[1] if "///" in self.url else ""
        if not chemin or chemin == ":memory:":
            raise ErreurSauvegarde("Base SQLite en mémoire : rien à sauvegarder.")
        return Path(chemin)

    # PostgreSQL --------------------------------------------------------
    def env_pg(self) -> dict[str, str]:
        parties = urlsplit(self.url)
        env = dict(os.environ)
        valeurs = {
            "PGHOST": parties.hostname,
            "PGPORT": str(parties.port) if parties.port else None,
            "PGUSER": unquote(parties.username) if parties.username else None,
            "PGPASSWORD": unquote(parties.password) if parties.password else None,
            "PGDATABASE": parties.path.lstrip("/") or None,
        }
        env.update({k: v for k, v in valeurs.items() if v})
        return env

    def _pg(self, *commande: str, stdin=None) -> str:
        if shutil.which(commande[0]) is None:
            raise ErreurSauvegarde(f"{commande[0]} introuvable : installez les outils clients de PostgreSQL.")
        resultat = subprocess.run(commande, env=self.env_pg(), stdin=stdin, capture_output=True, text=True)
        if resultat.returncode != 0:
            raise ErreurSauvegarde(f"{commande[0]} a échoué : {resultat.stderr.strip()[:2000]}")
        return resultat.stdout

    # Commun ------------------------------------------------------------
    def lignes(self) -> dict[str, int]:
        """Nombre de lignes de chaque table."""
        if self.type == "sqlite":
            with sqlite3.connect(self.fichier_sqlite) as conn:
                tables = [r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
                return {t: conn.execute(f'SELECT count(*) FROM "{t.replace(chr(34), chr(34) * 2)}"').fetchone()[0]
                        for t in tables}
        sortie = self._pg("psql", "-X", "-A", "-t", "-F", "\t", "-v", "ON_ERROR_STOP=1", "-c", REQUETE_LIGNES_PG)
        return {t: int(n) for t, n in (ligne.split("\t") for ligne in sortie.splitlines() if ligne.strip())}

    def exporter(self, cible_dossier: Path) -> Path:
        if self.type == "sqlite":
            source = self.fichier_sqlite
            if not source.is_file():
                raise ErreurSauvegarde(f"Base SQLite introuvable : {source}")
            cible = cible_dossier / "base.sqlite"
            with sqlite3.connect(source) as src, sqlite3.connect(cible) as dst:
                src.backup(dst)  # copie cohérente même si le serveur écrit pendant la sauvegarde
            return cible
        cible = cible_dossier / "base.dump"
        self._pg("pg_dump", "--format=custom", "--no-owner", "--no-privileges", f"--file={cible}")
        return cible

    def importer(self, source: Path) -> None:
        if self.type == "sqlite":
            cible = self.fichier_sqlite
            cible.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(source) as src, sqlite3.connect(cible) as dst:
                src.backup(dst)
            return
        # Une seule transaction : en cas d'erreur, la base reste telle qu'avant.
        self._pg("pg_restore", "--clean", "--if-exists", "--no-owner", "--no-privileges", "--single-transaction",
                 "--exit-on-error", f"--dbname={self.env_pg().get('PGDATABASE', '')}", str(source))


def url_par_defaut() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    if os.environ.get("POSTGRES_DB"):
        hote = os.environ.get("POSTGRES_HOST", "db")
        port = os.environ.get("POSTGRES_PORT", "5432")
        utilisateur = os.environ.get("POSTGRES_USER", "postgres")
        # Le mot de passe est lu par Base.env_pg depuis PGPASSWORD : il n'entre pas dans l'adresse.
        os.environ.setdefault("PGPASSWORD", os.environ.get("POSTGRES_PASSWORD", ""))
        return f"postgresql://{utilisateur}@{hote}:{port}/{os.environ['POSTGRES_DB']}"
    raise ErreurSauvegarde("Aucune base indiquée : --base, DATABASE_URL ou POSTGRES_DB.")


# ---------------------------------------------------------------------- fichiers déposés


def empreinte(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def archiver_fichiers(dossier: Path, cible: Path) -> bool:
    if not dossier.is_dir():
        return False
    with tarfile.open(cible, "w:gz") as archive:
        for element in sorted(dossier.rglob("*")):
            if element.is_file() and not element.is_symlink():
                archive.add(element, arcname=element.relative_to(dossier).as_posix())
    return True


def controler_membre(membre: tarfile.TarInfo) -> None:
    """Seulement des fichiers et dossiers ordinaires, sous le dossier visé (ni chemin absolu, ni « .. », ni lien)."""
    nom = membre.name.replace("\\", "/")
    if not (membre.isfile() or membre.isdir()) or nom.startswith("/") or ".." in nom.split("/") or ":" in nom:
        raise ErreurSauvegarde(f"Archive refusée : élément interdit « {membre.name} ». Rien n'a été restauré.")


def extraire_fichiers(archive_chemin: Path, dossier: Path) -> None:
    """Contrôle chaque élément, vide le dossier, puis extrait l'archive."""
    with tarfile.open(archive_chemin, "r:gz") as archive:
        membres = archive.getmembers()
        for membre in membres:
            controler_membre(membre)  # avant toute écriture
        if dossier.exists():
            for element in dossier.iterdir():
                if element.is_dir() and not element.is_symlink():
                    shutil.rmtree(element)
                else:
                    element.unlink()
        dossier.mkdir(parents=True, exist_ok=True)
        # Filtre « data » de Python (3.11.4 et plus) en plus du contrôle ci-dessus.
        options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
        archive.extractall(dossier, members=membres, **options)


# ---------------------------------------------------------------------- commandes


def sauvegarder(base: Base, dossier: Path, fichiers: Path | None, maintenant: datetime | None = None) -> Path:
    horodatage = (maintenant or datetime.now()).strftime("%Y%m%d-%H%M%S")
    cible = dossier / f"cadm-{horodatage}"
    cible.mkdir(parents=True, exist_ok=False)
    try:
        produits = [base.exporter(cible)]
        if fichiers is not None and archiver_fichiers(fichiers, cible / ARCHIVE_FICHIERS):
            produits.append(cible / ARCHIVE_FICHIERS)
        manifeste = {
            "version": VERSION_MANIFESTE,
            "application": "CADM",
            "date": (maintenant or datetime.now()).isoformat(timespec="seconds"),
            "type": base.type,
            "fichiers": {p.name: empreinte(p) for p in produits},
            "lignes": base.lignes(),
        }
        (cible / MANIFESTE).write_text(json.dumps(manifeste, indent=2, ensure_ascii=False), encoding="utf-8")
    except BaseException:
        shutil.rmtree(cible, ignore_errors=True)
        raise
    return cible


def lire_manifeste(sauvegarde: Path) -> dict:
    chemin = sauvegarde / MANIFESTE
    if not chemin.is_file():
        raise ErreurSauvegarde(f"{MANIFESTE} absent : ce dossier n'est pas une sauvegarde CADM.")
    manifeste = json.loads(chemin.read_text(encoding="utf-8"))
    if manifeste.get("version") != VERSION_MANIFESTE or manifeste.get("application") != "CADM":
        raise ErreurSauvegarde("Manifeste inconnu.")
    for nom, attendu in manifeste["fichiers"].items():
        fichier = sauvegarde / nom
        if Path(nom).name != nom or not fichier.is_file() or empreinte(fichier) != attendu:
            raise ErreurSauvegarde(f"Sauvegarde abîmée ou modifiée : {nom}. Rien n'a été restauré.")
    return manifeste


def restaurer(sauvegarde: Path, base: Base, fichiers: Path | None, oui: bool) -> dict[str, tuple[int, int | None]]:
    """Restaure, puis renvoie les tables dont le nombre de lignes diffère du manifeste (vide si l'essai est réussi)."""
    manifeste = lire_manifeste(sauvegarde)
    if manifeste["type"] != base.type:
        raise ErreurSauvegarde(f"Sauvegarde {manifeste['type']}, base visée {base.type} : restauration refusée.")
    if not oui:
        raise ErreurSauvegarde("La restauration remplace la base et les fichiers : relancez avec --oui pour confirmer.")
    nom_base = "base.sqlite" if base.type == "sqlite" else "base.dump"
    base.importer(sauvegarde / nom_base)
    if fichiers is not None and ARCHIVE_FICHIERS in manifeste["fichiers"]:
        extraire_fichiers(sauvegarde / ARCHIVE_FICHIERS, fichiers)
    apres = base.lignes()
    attendu = manifeste["lignes"]
    return {t: (n, apres.get(t)) for t, n in attendu.items() if apres.get(t) != n}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sauvegarde et restauration de la base CADM et des fichiers.")
    sous = parser.add_subparsers(dest="commande", required=True)
    s = sous.add_parser("sauvegarder", help="Crée un dossier de sauvegarde.")
    s.add_argument("--dossier", default=os.environ.get("SAUVEGARDE_DIR", "sauvegardes"),
                   help="Dossier où ranger les sauvegardes (sinon SAUVEGARDE_DIR).")
    r = sous.add_parser("restaurer", help="Restaure une sauvegarde puis vérifie le nombre de lignes.")
    r.add_argument("sauvegarde", help="Dossier cadm-AAAAMMJJ-HHMMSS.")
    r.add_argument("--oui", action="store_true", help="Confirme le remplacement de la base et des fichiers.")
    for p in (s, r):
        p.add_argument("--base", help="Adresse de la base (sinon DATABASE_URL ou POSTGRES_*).")
        p.add_argument("--fichiers", help="Dossier des fichiers déposés (sinon UPLOAD_DIR) ; « aucun » pour l'ignorer.")
    args = parser.parse_args(argv)

    try:
        base = Base(args.base or url_par_defaut())
        valeur = args.fichiers or os.environ.get("UPLOAD_DIR")
        fichiers = None if not valeur or valeur == "aucun" else Path(valeur)
        if args.commande == "sauvegarder":
            cible = sauvegarder(base, Path(args.dossier), fichiers)
            lignes = json.loads((cible / MANIFESTE).read_text(encoding="utf-8"))["lignes"]
            print(f"Sauvegarde créée : {cible} ({len(lignes)} tables, {sum(lignes.values())} lignes).")
            return 0
        ecarts = restaurer(Path(args.sauvegarde), base, fichiers, args.oui)
    except ErreurSauvegarde as erreur:
        print(f"Erreur : {erreur}", file=sys.stderr)
        return 2
    if ecarts:
        for table, (attendu, obtenu) in sorted(ecarts.items()):
            print(f"Écart : {table} : {attendu} lignes attendues, {obtenu} obtenues.", file=sys.stderr)
        return 1
    print("Restauration terminée : chaque table a le nombre de lignes de la sauvegarde.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
