"""Suite 3, tâche 22 : sauvegarde et restauration (backend/scripts/sauvegarde.py), avec un essai de restauration.

- SQLite : base réelle de l'application (tables et données de référence), modifiée après la sauvegarde puis restaurée.
- PostgreSQL : même essai sur la base donnée par CADM_ESSAI_POSTGRES_URL (job « sauvegarde » de la CI, service
  PostgreSQL 16) ; sauté sans elle.
- Refus : sans --oui, sauvegarde abîmée, archive qui sortirait du dossier, type de base différent.
- Mot de passe PostgreSQL : par l'environnement, jamais sur la ligne de commande.
"""

from __future__ import annotations

import importlib.util
import io
import os
import shutil
import sqlite3
import tarfile
from datetime import datetime
from pathlib import Path

import pytest

from app.core import database
from app.seed import seed

BACKEND = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("sauvegarde_cadm", BACKEND / "scripts" / "sauvegarde.py")
sv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sv)

PHOTO = b"\x89PNG\r\n\x1a\n-photo-d-essai"


def _base_application(url: str) -> None:
    """Crée les tables de l'application et ses données de référence dans la base visée."""
    database.configure(url)
    database.init_db()
    with database.new_session() as session:
        seed(session)
        session.commit()
    database.get_engine().dispose()


@pytest.fixture
def installation(tmp_path):
    url = f"sqlite:///{tmp_path / 'cadm.db'}"
    _base_application(url)
    fichiers = tmp_path / "uploads"
    (fichiers / "plans_orsec").mkdir(parents=True)
    (fichiers / "photo.png").write_bytes(PHOTO)
    (fichiers / "plans_orsec" / "scan.pdf").write_bytes(b"%PDF-1.4 essai")
    yield sv.Base(url), fichiers, tmp_path
    database.configure("sqlite:///:memory:")


def _ajouter_role(base: sv.Base) -> None:
    with sqlite3.connect(base.fichier_sqlite) as conn:
        conn.execute("INSERT INTO roles (code, libelle, groupe, description) VALUES ('essai', 'Essai', '', '')")


def test_essai_de_restauration_sqlite(installation):
    base, fichiers, tmp = installation
    avant = base.lignes()
    assert avant["roles"] > 0 and avant["territoires"] > 0
    sauvegarde = sv.sauvegarder(base, tmp / "sauvegardes", fichiers, datetime(2026, 12, 14, 9, 30))
    assert sauvegarde.name == "cadm-20261214-093000"
    assert {p.name for p in sauvegarde.iterdir()} == {"base.sqlite", "fichiers.tar.gz", "manifeste.json"}

    # Après la sauvegarde : une ligne de plus, une photo perdue, un fichier en trop.
    _ajouter_role(base)
    (fichiers / "photo.png").unlink()
    (fichiers / "intrus.txt").write_text("x")
    assert base.lignes()["roles"] == avant["roles"] + 1

    ecarts = sv.restaurer(sauvegarde, base, fichiers, oui=True)
    assert ecarts == {}
    assert base.lignes() == avant
    assert (fichiers / "photo.png").read_bytes() == PHOTO
    assert (fichiers / "plans_orsec" / "scan.pdf").is_file() and not (fichiers / "intrus.txt").exists()


def test_ligne_de_commande(installation, capsys):
    base, fichiers, tmp = installation
    assert sv.main(["sauvegarder", "--base", base.url, "--fichiers", str(fichiers), "--dossier", str(tmp / "s")]) == 0
    assert "Sauvegarde créée" in capsys.readouterr().out
    (sauvegarde,) = (tmp / "s").iterdir()
    _ajouter_role(base)
    assert sv.main(["restaurer", str(sauvegarde), "--base", base.url, "--fichiers", str(fichiers)]) == 2
    assert "--oui" in capsys.readouterr().err
    assert sv.main(["restaurer", str(sauvegarde), "--oui", "--base", base.url, "--fichiers", str(fichiers)]) == 0
    assert "Restauration terminée" in capsys.readouterr().out


def test_sauvegarde_abimee_rien_n_est_restaure(installation):
    base, fichiers, tmp = installation
    sauvegarde = sv.sauvegarder(base, tmp / "s", fichiers)
    _ajouter_role(base)
    apres = base.lignes()
    with (sauvegarde / "base.sqlite").open("ab") as f:
        f.write(b"\x00")
    with pytest.raises(sv.ErreurSauvegarde, match="abîmée"):
        sv.restaurer(sauvegarde, base, fichiers, oui=True)
    assert base.lignes() == apres


def test_sans_confirmation_rien_n_est_restaure(installation):
    base, fichiers, tmp = installation
    sauvegarde = sv.sauvegarder(base, tmp / "s", fichiers)
    _ajouter_role(base)
    apres = base.lignes()
    with pytest.raises(sv.ErreurSauvegarde, match="--oui"):
        sv.restaurer(sauvegarde, base, fichiers, oui=False)
    assert base.lignes() == apres


def test_type_de_base_different_refuse(installation):
    base, fichiers, tmp = installation
    sauvegarde = sv.sauvegarder(base, tmp / "s", None)
    with pytest.raises(sv.ErreurSauvegarde, match="refusée"):
        sv.restaurer(sauvegarde, sv.Base("postgresql://u@h/cadm"), None, oui=True)


@pytest.mark.parametrize("nom", ["../dehors.txt", "/tmp/absolu.txt", "a/../../dehors.txt", "lien"])
def test_archive_qui_sortirait_du_dossier_refusee(tmp_path, nom):
    archive = tmp_path / "fichiers.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        if nom == "lien":
            info = tarfile.TarInfo("lien")
            info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
            tar.addfile(info)
        else:
            info = tarfile.TarInfo(nom)
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
    cible = tmp_path / "uploads"
    cible.mkdir()
    (cible / "garde.txt").write_text("x")
    with pytest.raises(sv.ErreurSauvegarde, match="refusée"):
        sv.extraire_fichiers(archive, cible)
    assert (cible / "garde.txt").exists() and not (tmp_path / "dehors.txt").exists()


def test_mot_de_passe_par_l_environnement_jamais_en_argument(monkeypatch):
    base = sv.Base("postgresql+psycopg://cadm:p%40ss%3Aw0rd@db:5433/cadm")
    env = base.env_pg()
    assert (env["PGHOST"], env["PGPORT"], env["PGUSER"], env["PGPASSWORD"], env["PGDATABASE"]) == (
        "db", "5433", "cadm", "p@ss:w0rd", "cadm")
    appels = []

    class Resultat:
        returncode, stdout, stderr = 0, "roles\t3\nterritoires\t5\n", ""

    monkeypatch.setattr(sv.shutil, "which", lambda _: "/usr/bin/x")
    monkeypatch.setattr(sv.subprocess, "run", lambda cmd, **kw: appels.append((cmd, kw["env"])) or Resultat())
    assert base.lignes() == {"roles": 3, "territoires": 5}
    commande, env = appels[0]
    assert all("p@ss" not in a and "p%40ss" not in a for a in commande) and env["PGPASSWORD"] == "p@ss:w0rd"


def test_base_par_defaut_depuis_docker(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PGPASSWORD", raising=False)
    monkeypatch.setenv("POSTGRES_DB", "cadm")
    monkeypatch.setenv("POSTGRES_USER", "cadm")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret-essai")
    url = sv.url_par_defaut()
    assert url == "postgresql://cadm@db:5432/cadm" and "secret-essai" not in url
    assert os.environ["PGPASSWORD"] == "secret-essai"


@pytest.mark.skipif(not os.environ.get("CADM_ESSAI_POSTGRES_URL") or shutil.which("pg_dump") is None,
                    reason="essai PostgreSQL : CADM_ESSAI_POSTGRES_URL et pg_dump (job « sauvegarde » de la CI)")
def test_essai_de_restauration_postgresql(tmp_path):
    url = os.environ["CADM_ESSAI_POSTGRES_URL"]
    try:
        _base_application(url)
        base = sv.Base(url)
        avant = base.lignes()
        assert avant["roles"] > 0 and "journal" in avant
        fichiers = tmp_path / "uploads"
        fichiers.mkdir()
        (fichiers / "photo.png").write_bytes(PHOTO)
        sauvegarde = sv.sauvegarder(base, tmp_path / "s", fichiers)
        base._pg("psql", "-X", "-v", "ON_ERROR_STOP=1", "-c",
                 "INSERT INTO roles (code, libelle, groupe, description) VALUES ('essai', 'Essai', '', '')")
        assert base.lignes()["roles"] == avant["roles"] + 1
        assert sv.restaurer(sauvegarde, base, fichiers, oui=True) == {}
        assert base.lignes() == avant
    finally:
        database.configure("sqlite:///:memory:")


# ---------------------------------------------------------------------- installation sur PostgreSQL


def test_donnees_de_reference_tiennent_dans_leurs_colonnes():
    """Trouvé par l'essai PostgreSQL : SQLite accepte un texte plus long qu'un VARCHAR, PostgreSQL le refuse."""
    from app.core.access.permissions import PERMISSIONS, ROLES
    from app.modules.auth.models import Permission, Role

    for code, libelle in PERMISSIONS.items():
        assert len(code) <= Permission.code.type.length and len(libelle) <= Permission.libelle.type.length, code
    for code, (libelle, groupe, _description) in ROLES.items():
        assert len(code) <= Role.code.type.length and len(libelle) <= Role.libelle.type.length, code
        assert len(groupe) <= Role.groupe.type.length, code


@pytest.mark.skipif(not os.environ.get("CADM_ESSAI_POSTGRES_URL"), reason="essai PostgreSQL (CADM_ESSAI_POSTGRES_URL)")
def test_colonne_elargie_sur_une_base_existante():
    from sqlalchemy import create_engine, text

    engine = create_engine(os.environ["CADM_ESSAI_POSTGRES_URL"])
    try:
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS essai_largeur"))
            conn.execute(text("CREATE TABLE essai_largeur (libelle VARCHAR(160))"))
        database._widen_columns(engine, {"essai_largeur": {"libelle": 255}})
        with engine.begin() as conn:
            longueur = conn.execute(text("SELECT character_maximum_length FROM information_schema.columns "
                                         "WHERE table_name = 'essai_largeur'")).scalar()
            conn.execute(text("DROP TABLE essai_largeur"))
        assert longueur == 255
    finally:
        engine.dispose()
