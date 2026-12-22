"""Données de référence de l'OC-04, jeu de démonstration et migration des comptes existants."""

from sqlalchemy import select

from app.core.security import hash_password
from app.migrations import migrer
from app.modules.auth.models import Role, User
from app.modules.auth.repository import UserRepository
from app.modules.organismes.models import Module, Organisme, TypeCatastrophe
from app.modules.organismes.repository import ModuleRepository
from app.modules.signalements.models import Signalement
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.moyens.models import Moyen
from app.seed import MOYENS_DEMO, TYPES, agents_du_module, seed, seed_demo
from tests.conftest import DEMO, auth
from tests.jeu_de_test import seed_communes_test


# Canevas ORSEC 2022, fiche 02 (modules par nature de catastrophe) : tableau 2.أ (urgence) et tableau 2.ج (relèvement),
# lus dans le PDF (outils-claude/analyse_1812/FICHE02_COMPARAISON.md). C4, relèvement : la case du module 8 n'a pas
# d'étoile, il n'y est pas.
FICHE_02 = {
    "C1": ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13], [4, 6, 7, 8, 9, 11, 12, 13]),
    "C2": ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13], [4, 6, 7, 8, 9, 11, 12, 13]),
    "C3": ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13], [4, 6, 7, 8, 9, 11, 12, 13]),
    "C4": ([1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13], [4, 6, 7, 9, 11, 12, 13]),
    "C5": ([1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13], [4, 6, 7, 8, 9, 12, 13]),
    "C6": ([1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13], [4, 6, 7, 9, 12, 13]),
    "C7": ([1, 2, 3, 4, 5, 6, 9, 12, 13], [4, 6, 9, 12, 13]),
    "C8": ([1, 2, 4, 6, 12, 13], [4, 6, 9, 12, 13]),
    "C9": ([1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13], [4, 6, 9, 11, 12, 13]),
    "C10": ([1, 2, 3, 4, 6, 7, 8, 10, 11, 12, 13], [4, 6, 7, 8, 9, 11, 12, 13]),
}


def test_la_table_type_modules_est_celle_de_la_fiche_02_du_canevas():
    assert {code: (urgence, releve) for code, (_, _, urgence, releve) in TYPES.items()} == FICHE_02


def test_reference_data(db):
    modules = ModuleRepository(db)
    assert [m.numero for m in modules.list()] == list(range(1, 14))
    assert len(list(db.scalars(select(TypeCatastrophe)))) == 10
    assert db.scalar(select(Organisme).where(Organisme.nom == "Conservation des forêts")).module_ref.numero == 10
    # Fiche 02 du canevas ORSEC 2022 (décision du 18/12), écrite en clair : la table en base est celle-là.
    for code, (urgence, releve) in FICHE_02.items():
        assert [m.numero for m in modules.modules_for(code, "urgence")] == urgence, code
        assert [m.numero for m in modules.modules_for(code, "rehabilitation")] == releve, code
    # Béjaïa, ses 52 communes (plan inondation : zones, sites d'hébergement) et ses cinq wilayas limitrophes.
    territoires = TerritoireRepository(db)
    assert len(territoires.list("commune")) >= 52 and territoires.find("Beni Ksila", "commune") is not None
    # Gouraya est un parc national, pas une commune : absente des nouvelles bases.
    assert territoires.find("Gouraya", "commune") is None
    bejaia = territoires.by_code("06", "wilaya")
    assert bejaia.parent.type == "national"
    assert {t.nom for t in territoires.neighbours(bejaia.id)} == {
        "Tizi Ouzou", "Bouira", "Bordj Bou Arréridj", "Sétif", "Jijel"
    }


def test_seed_is_idempotent(db):
    seed(db)
    seed(db)
    seed_demo(db, DEMO)
    seed_demo(db, DEMO)
    assert len(list(db.scalars(select(Module)))) == 13
    users = UserRepository(db)
    assert users.get_by_email("resp.m1.elkseur@cadm.dz").territoire.nom == "El Kseur"
    assert users.get_by_email("apc.bejaia@cadm.dz").territoire.nom == "Béjaïa"
    # Démonstration sur de vraies communes : à El Kseur et à Béjaïa, 6 agents de la Protection civile,
    # 3 des forêts, 2 pour chacun des autres modules (sprint 3 : les 13 modules au complet).
    agents_par_commune = sum(agents_du_module(n) for n in range(1, 14))
    assert len([u for u in users.list() if u.email.startswith("agent")]) == 2 * agents_par_commune == 62
    # Sprint 3 : un PCF et un PCO par module dans chaque commune, un PCF de wilaya par module, trois secrétaires
    # généraux, et deux numéros d'urgence pour chaque compte de démonstration.
    for slug in ("elkseur", "bejaia"):
        for n in range(1, 14):
            pcf = users.get_by_email(f"pcf.{slug}@cadm.dz" if n == 1 else f"pcf.m{n}.{slug}@cadm.dz")
            assert pcf.role_code == "directeur_module" and pcf.module.numero == n and pcf.territoire.type == "commune"
            assert users.get_by_email(f"resp.m{n}.{slug}@cadm.dz").module.numero == n
    assert all(users.get_by_email(f"directeur.m{n}@cadm.dz").territoire.type == "wilaya" for n in range(1, 14))
    assert {users.get_by_email(f"sg.{s}@cadm.dz").role_code for s in ("elkseur", "bejaia", "wilaya")} == {"secretaire_general"}
    demo_accounts = [u for u in users.list() if u.email.endswith("@cadm.dz") and u.role_code != "admin"]
    assert all(u.telephone and u.telephone2 and u.telephone != u.telephone2 for u in demo_accounts)
    # Moyens matériels de démonstration dans chaque commune, ajoutés une seule fois.
    assert len(list(db.scalars(select(Moyen)))) == 2 * sum(len(v) for v in MOYENS_DEMO.values()) + 1
    territoires = TerritoireRepository(db)
    kseur = territoires.find("El Kseur", "commune")
    assert {t.nom for t in territoires.neighbours(kseur.id)} == {"Oued Ghir", "Amizour"}


def test_old_test_communes_are_retired_without_losing_data(db):
    """Bases créées avant le 3 novembre 2026 : la commune fictive A et ses comptes sont désactivés, pas supprimés."""
    seed_communes_test(db, DEMO)
    seed_demo(db, DEMO)
    territoires = TerritoireRepository(db)
    assert "Commune A (test)" not in {c.nom for c in territoires.list("commune")}
    a = db.scalar(select(Territoire).where(Territoire.nom == "Commune A (test)"))
    assert a is not None and a.actif is False
    assert UserRepository(db).get_by_email("apc.a@cadm.dz").actif is False


def test_demo_accounts_land_on_their_role(client, demo):
    for name, role in [
        ("citoyen.elkseur", "citoyen"), ("agent.m1.elkseur", "agent_module"), ("resp.m1.bejaia", "responsable_module"),
        ("directeur.m1", "directeur_module"), ("apc.bejaia", "president_apc"), ("wali", "wali"), ("ministre", "ministre"),
    ]:
        me = client.get("/api/auth/me", headers=auth(demo(name))).json()
        assert me["role_code"] == role, name


def test_migration_of_sprint_1_and_2_accounts(db):
    """ORGANISME (gestionnaire) → responsable du module 1, agriculteur → citoyen, prévisionniste gelé."""
    for code in ("gestionnaire", "agriculteur", "previsionniste", "gendarmerie", "agent_organisme"):
        if db.get(Role, code) is None:
            db.add(Role(code=code, libelle=code, groupe="", description=""))
    territoires = TerritoireRepository(db)
    kseur = territoires.find("El Kseur", "commune")
    dtp = db.scalar(select(Organisme).where(Organisme.nom == "Direction des travaux publics"))
    pwd = hash_password("Ancien123!")
    db.add_all(
        [
            User(nom_complet="Gest", email="gest@old.dz", mot_de_passe_hash=pwd, role_code="gestionnaire", actif=True),
            User(nom_complet="Agri", email="agri@old.dz", mot_de_passe_hash=pwd, role_code="agriculteur", actif=True),
            User(nom_complet="Prev", email="prev@old.dz", mot_de_passe_hash=pwd, role_code="previsionniste", actif=True),
            User(nom_complet="Gend", email="gend@old.dz", mot_de_passe_hash=pwd, role_code="gendarmerie",
                 territoire_id=kseur.id, actif=True),
            User(nom_complet="TP", email="tp@old.dz", mot_de_passe_hash=pwd, role_code="agent_organisme",
                 organisme_id=dtp.id, actif=True),
        ]
    )
    db.add(Signalement(auteur_id=1, categorie="incendie", description="Ancien signalement d'incendie.",
                       wilaya="Béjaïa", commune="El Kseur", statut="confirme"))
    db.commit()

    rapport = {r["email"]: r for r in migrer(db)}
    users = UserRepository(db)
    gest = users.get_by_email("gest@old.dz")
    assert gest.role_code == "responsable_module" and gest.module.numero == 1
    assert gest.territoire.nom == "Béjaïa" and rapport["gest@old.dz"]["a_verifier"] is True  # chef-lieu, à vérifier
    assert users.get_by_email("agri@old.dz").role_code == "citoyen"
    prev = users.get_by_email("prev@old.dz")
    assert prev.role_code == "previsionniste" and prev.actif is False  # gelé, pas supprimé
    gend = users.get_by_email("gend@old.dz")
    assert gend.role_code == "agent_module" and gend.module.numero == 2 and gend.territoire.nom == "El Kseur"
    assert rapport["gend@old.dz"]["a_verifier"] is False
    assert users.get_by_email("tp@old.dz").module.numero == 8
    old = db.scalar(select(Signalement).where(Signalement.categorie == "incendie"))
    assert old.type_code == "C4" and old.commune_id == kseur.id
    assert migrer(db) == []  # idempotent
