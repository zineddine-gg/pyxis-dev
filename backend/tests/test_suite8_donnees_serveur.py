"""Suite 8, tâche 56 : scripts/donnees_serveur.py remplit une base neuve du serveur de la faculté par l'API
(comptes, désignations par la bonne autorité, moyens), sans doublon, avec des numéros fictifs seulement."""

import csv
import importlib.util
import sys
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import database
from app.core.config import get_settings
from tests.conftest import PNG, auth, create_signalement

BACKEND = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("donnees_serveur", BACKEND / "scripts" / "donnees_serveur.py")
ds = importlib.util.module_from_spec(_spec)
sys.modules["donnees_serveur"] = ds  # dataclasses : le module doit être connu avant son exécution
_spec.loader.exec_module(ds)

MDP = "Donnees-Serveur-2026"
ADMIN_MDP = "Test-Admin-2026!"


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Base SQLite neuve dans un fichier, mots de passe dans l'environnement ; réglages remis après le test."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'serveur.db'}")
    monkeypatch.setenv("DONNEES_MOT_DE_PASSE", MDP)
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", ADMIN_MDP)
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


@pytest.fixture
def remplie(base):
    csv_ = base / "hors-depot" / "comptes_serveur.csv"
    assert ds.main(["--csv", str(csv_)]) == 0
    return base, csv_


def _session():
    return database.new_session()


def test_compte_exact_sur_une_base_neuve(remplie, capsys):
    from app.modules.auth.models import User

    with _session() as db:
        roles = Counter(u.role_code for u in db.scalars(select(User)) if u.actif)
    assert dict(roles) == ds.ATTENDU
    assert sum(roles.values()) == 216
    resultat = ds.compter(database.get_engine())
    assert ds.ecarts(resultat) == []
    for unite in ds.UNITES:
        for n in range(1, 14):
            for role, attendu in (("directeur_module", 1), ("responsable_module", 2), ("agent_module", 5)):
                trouve = sum(v for (_, u, m, r), v in resultat["designations"].items() if (u, m, r) == (unite, n, role))
                assert trouve == attendu, (unite, n, role)
    # Moyens : MOYENS_DEMO et MOYENS_COMPLEMENT de chaque module, dans la commune et dans la wilaya : les 13 en ont.
    for unite in ds.UNITES:
        for n in range(1, ds.NB_MODULES + 1):
            assert resultat["moyens"][(unite, n)] == len(ds.moyens_du_module(n)) > 0
    # Aucune activité.
    assert all(v == 0 for v in resultat["activite"].values())


def test_designations_faites_par_la_bonne_autorite(remplie):
    from app.modules.designations.models import Designation

    with _session() as db:
        for d in db.scalars(select(Designation)):
            par = d.designe_par.email
            if d.role_code == "directeur_module":
                attendu = "apc.elkseur@cadm.dz" if d.territoire.type == "commune" else "wali@cadm.dz"
                assert par == attendu, d.compte.email
            else:
                assert par == ds.adresse_pcf(d.module.numero, "elkseur" if d.territoire.type == "commune" else "wilaya")
            assert d.etat == "en_vigueur"
    # Le journal garde chaque désignation.
    from app.modules.journal.models import Journal

    with _session() as db:
        actions = Counter(j.action for j in db.scalars(select(Journal)))
    assert actions["DESIGNATION_FAITE"] == 208
    assert actions["COMPTE_CREE"] == 213  # tous sauf l'administrateur et les deux citoyens (inscrits)


def test_numeros_seulement_fictifs_et_uniques(remplie):
    from app.modules.auth.models import User

    with _session() as db:
        users = [u for u in db.scalars(select(User))]
    mobiles = []
    for u in users:
        assert u.telephone and u.telephone.startswith("0555"), u.email
        assert u.telephone2 and u.telephone2.startswith("0661"), u.email
        mobiles += [u.telephone, u.telephone2]
        if u.telephone_fixe:
            assert u.telephone_fixe.startswith("03400") and len(u.telephone_fixe) == 9
    assert len(mobiles) == len(set(mobiles))
    responsables = [u for u in users if u.role_code in ("directeur_module", "responsable_module")]
    assert len(responsables) == 78 and all(u.telephone_fixe for u in responsables)
    assert not any(u.telephone_fixe for u in users if u.role_code == "agent_module")


def test_adresses_connues_gardees_et_noms_fictifs(remplie):
    from app.modules.auth.models import User
    from app.seed import _NOMS, _PRENOMS

    with _session() as db:
        users = {u.email: u for u in db.scalars(select(User))}
    for email in ("resp.m1.elkseur@cadm.dz", "pcf.elkseur@cadm.dz", "pcf.m2.elkseur@cadm.dz", "agent.m1.elkseur@cadm.dz",
                  "directeur.m1@cadm.dz", "apc.elkseur@cadm.dz", "sg.elkseur@cadm.dz", "sg.wilaya@cadm.dz",
                  "wali@cadm.dz", "citoyen.elkseur@cadm.dz", "resp2.m1.elkseur@cadm.dz", "agent5.m1.elkseur@cadm.dz",
                  "resp.m1.wilaya@cadm.dz", "agent3.m4.wilaya@cadm.dz", "agent2.m1.elkseur@cadm.dz"):
        assert email in users, email
    assert users["pcf.elkseur@cadm.dz"].role_code == "directeur_module"
    assert users["agent3.m4.wilaya@cadm.dz"].territoire.nom == "Béjaïa"
    for u in users.values():
        if u.role_code == "admin":
            continue
        prenom, nom = u.nom_complet.split(" ", 1)
        assert prenom in _PRENOMS and nom in _NOMS, u.nom_complet


def test_csv_hors_depot_sans_mot_de_passe(remplie):
    _, chemin = remplie
    texte = chemin.read_text(encoding="utf-8")
    assert MDP not in texte and ADMIN_MDP not in texte
    lignes = list(csv.DictReader(texte.splitlines(), delimiter=";"))
    assert len(lignes) == 216
    assert set(lignes[0]) == {"adresse", "role", "module", "territoire", "nom", "fonction"}
    pcf3 = next(l for l in lignes if l["adresse"] == "pcf.m3.elkseur@cadm.dz")
    from app.modules.organismes.autorites import titre_autorite

    assert pcf3["fonction"].startswith(titre_autorite(3, "commune"))
    assert not ds.dans_le_depot(chemin)
    assert ds.dans_le_depot(ds.DEPOT / "comptes_serveur.csv")
    gitignore = (ds.DEPOT / ".gitignore").read_text(encoding="utf-8")
    assert "comptes_serveur.csv" in gitignore


def test_deuxieme_passage_sans_doublon(remplie, capsys):
    from app.modules.auth.models import User
    from app.modules.designations.models import Designation
    from app.modules.moyens.models import Moyen

    def compte():
        with _session() as db:
            return (len(list(db.scalars(select(User)))), len(list(db.scalars(select(Designation)))),
                    len(list(db.scalars(select(Moyen)))))

    avant = compte()
    base, chemin = remplie
    capsys.readouterr()
    assert ds.main(["--csv", str(chemin)]) == 0
    assert "Comptes créés : 0" in capsys.readouterr().out
    assert compte() == avant


def test_verifier_n_ecrit_rien(remplie, capsys):
    base, _ = remplie
    fichier = base / "serveur.db"
    avant = fichier.stat().st_mtime_ns, fichier.read_bytes()
    capsys.readouterr()
    assert ds.main(["--verifier"]) == 0
    sortie = capsys.readouterr().out
    assert "Conforme." in sortie and "agent_module" in sortie and "module 13" in sortie
    assert (fichier.stat().st_mtime_ns, fichier.read_bytes()) == avant


def test_verifier_sur_base_vide(base, capsys):
    assert ds.main(["--verifier"]) == 1
    assert "Base vide" in capsys.readouterr().out
    assert not (base / "serveur.db").exists() or (base / "serveur.db").stat().st_size == 0


@pytest.mark.parametrize("variable,valeur", [
    ("DONNEES_MOT_DE_PASSE", ""), ("SEED_ADMIN_PASSWORD", ""), ("DONNEES_MOT_DE_PASSE", "court-9ch"),
    ("SEED_ADMIN_PASSWORD", "123456789"),
])
def test_refus_sans_mot_de_passe(base, monkeypatch, capsys, variable, valeur):
    monkeypatch.setenv(variable, valeur)
    monkeypatch.setattr(ds, "BACKEND", base)  # aucun backend/.env de secours pendant le test
    assert ds.main(["--csv", str(base / "c.csv")]) == 2
    assert variable in capsys.readouterr().err
    assert not (base / "serveur.db").exists()


def test_mots_de_passe_jamais_dans_le_script():
    texte = (BACKEND / "scripts" / "donnees_serveur.py").read_text(encoding="utf-8")
    assert MDP not in texte and "mot_de_passe=\"" not in texte
    assert ds.verifier_mots_de_passe("x" * 10, "y" * 10) == []
    assert len(ds.verifier_mots_de_passe(None, "y" * 9)) == 2


def test_refus_d_une_base_avec_activite(remplie, capsys):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as client:
        jeton = client.post("/api/auth/login", json={"email": "citoyen.elkseur@cadm.dz", "mot_de_passe": MDP})
        r = create_signalement(client, jeton.json()["access_token"], latitude="36.6797", longitude="4.8522",
                               source_position="gps", files={"photo": ("p.png", PNG, "image/png")})
        assert r.status_code == 201, r.text
    _, chemin = remplie
    capsys.readouterr()
    assert ds.main(["--csv", str(chemin)]) == 1
    assert "signalements : 1" in capsys.readouterr().err
    with pytest.raises(ds.Refus):
        ds.refuser_si_activite(database.get_engine())
    assert auth("x")  # aide importée pour les autres tests du fichier
