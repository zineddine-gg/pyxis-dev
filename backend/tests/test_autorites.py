"""Vrai titre du responsable de chaque module (document du cours) : référentiel, comptes de démonstration et API."""

import re
from pathlib import Path

import pytest

from app.modules.auth.repository import UserRepository
from app.modules.organismes.autorites import AUTORITES, autorite, libelle_pcf, titre_autorite
from app.seed import seed_demo
from tests.conftest import DEMO, auth

# Traductions arabes des titres, côté front (le serveur ne renvoie que le français).
CONTENT_AR = Path(__file__).resolve().parents[2] / "frontend" / "src" / "application" / "i18n" / "content.ts"


@pytest.mark.skipif(not CONTENT_AR.exists(), reason="front absent")
def test_chaque_titre_a_sa_traduction_arabe():
    cles = set(re.findall(r'^\s*"((?:[^"\\]|\\.)*)":', CONTENT_AR.read_text(encoding="utf-8"), re.M))
    manquants = {
        texte for n in AUTORITES for niveau in ("commune", "wilaya") for texte in autorite(n, niveau).values()
    } - cles
    assert not manquants


def test_les_13_modules_ont_leur_autorite():
    assert sorted(AUTORITES) == list(range(1, 14))
    for numero in range(1, 14):
        for niveau in ("commune", "wilaya"):
            qui = autorite(numero, niveau)
            assert qui["titre"] and qui["detail"].startswith(qui["titre"]), (numero, niveau)
    assert titre_autorite(1, "wilaya") == "Directeur de la Protection civile"
    assert titre_autorite(3, "wilaya") == "Directeur de la Santé et de la Population"
    assert titre_autorite(6, "wilaya") == "Directeur de l'Industrie et des Mines"
    assert titre_autorite(9, "wilaya") == "Directeur de l'Hydraulique"
    assert titre_autorite(10, "wilaya") == "Directeur de l'Administration locale"
    assert titre_autorite(12, "wilaya") == "Directeur des Transports"
    assert "Croissant-Rouge algérien" in autorite(5, "wilaya")["detail"]
    assert "DTN" in autorite(11, "wilaya")["detail"]
    # Module 13 : un seul module, dirigé par les deux directeurs du document.
    assert "Réglementation et des Affaires générales" in autorite(13, "wilaya")["detail"]
    assert "Programmation et du Suivi budgétaire" in autorite(13, "wilaya")["detail"]


def test_dans_la_commune_le_president_de_l_apc_remplace_le_wali():
    assert autorite(2, "wilaya")["detail"] == "Commission de sécurité de la wilaya, présidée par le Wali"
    assert autorite(2, "commune") == {
        "titre": "Commission de sécurité de la commune",
        "detail": "Commission de sécurité de la commune, présidée par le président de l'APC",
    }
    assert autorite(4, "wilaya") == {"titre": "Cabinet de wilaya", "detail": "Cabinet de wilaya"}
    assert autorite(4, "commune") == {"titre": "Cabinet du président de l'APC", "detail": "Cabinet du président de l'APC"}
    # Les autres titres de direction restent les mêmes.
    assert all(autorite(n, "commune") == autorite(n, "wilaya") for n in range(1, 14) if n not in (2, 4))


def test_libelle_pcf_et_cas_limites():
    assert libelle_pcf(3, "wilaya") == "Directeur de la Santé et de la Population — PCF du module 3"
    assert libelle_pcf(4, "commune") == "Cabinet du président de l'APC — PCF du module 4"
    assert titre_autorite(14, "wilaya") == "" and titre_autorite(None, "wilaya") == ""
    assert titre_autorite(3, None) == "" and libelle_pcf(3, "national") == ""


def test_les_pcf_de_demonstration_portent_le_vrai_titre_sans_doublon(db):
    seed_demo(db, DEMO)
    users = UserRepository(db)
    assert users.get_by_email("directeur.m3@cadm.dz").nom_complet == "Directeur de la Santé et de la Population — Béjaïa (démo)"
    assert users.get_by_email("directeur.m1@cadm.dz").nom_complet == "Directeur de la Protection civile — Béjaïa (démo)"
    assert users.get_by_email("pcf.elkseur@cadm.dz").nom_complet == "Directeur de la Protection civile — commune de El Kseur (démo)"
    assert users.get_by_email("pcf.m2.bejaia@cadm.dz").nom_complet == "Commission de sécurité de la commune — commune de Béjaïa (démo)"
    assert users.get_by_email("pcf.m4.elkseur@cadm.dz").nom_complet == "Cabinet du président de l'APC — commune de El Kseur (démo)"
    assert all(len(u.nom_complet) <= 120 for u in users.list())
    # Base existante : l'ancien nom est remplacé au redémarrage, sans nouveau compte ; un nom saisi par
    # l'administrateur (sans « (démo) ») est gardé.
    ancien = users.get_by_email("directeur.m3@cadm.dz")
    ancien.nom_complet = "Directeur du module 3 — Béjaïa (démo)"
    renomme = users.get_by_email("directeur.m5@cadm.dz")
    renomme.nom_complet = "Karim Haddad"
    db.commit()
    total = len(users.list())
    seed_demo(db, DEMO)
    assert len(users.list()) == total
    assert users.get_by_email("directeur.m3@cadm.dz").nom_complet == "Directeur de la Santé et de la Population — Béjaïa (démo)"
    assert users.get_by_email("directeur.m5@cadm.dz").nom_complet == "Karim Haddad"
    # Compte de démonstration passé par l'administrateur à un autre module : le titre du seed (module 4) ne lui
    # est pas remis au redémarrage.
    from sqlalchemy import select

    from app.modules.organismes.models import Module

    deplace = users.get_by_email("pcf.m4.elkseur@cadm.dz")
    deplace.module_id = db.scalar(select(Module.id).where(Module.numero == 3))
    deplace.nom_complet = "Agent déplacé (démo)"
    db.commit()
    seed_demo(db, DEMO)
    assert users.get_by_email("pcf.m4.elkseur@cadm.dz").nom_complet == "Agent déplacé (démo)"


# Référence officielle (document du cours, niveau wilaya), module par module : titre court et texte complet.
REFERENCE_WILAYA = {
    1: ("Directeur de la Protection civile", "Directeur de la Protection civile"),
    2: ("Commission de sécurité de la wilaya", "Commission de sécurité de la wilaya, présidée par le Wali"),
    3: ("Directeur de la Santé et de la Population", "Directeur de la Santé et de la Population"),
    4: ("Cabinet de wilaya", "Cabinet de wilaya"),
    5: ("Directeur du Commerce",
        "Directeur du Commerce, assisté du Directeur de l'Action sociale et du Croissant-Rouge algérien"),
    6: ("Directeur de l'Industrie et des Mines", "Directeur de l'Industrie et des Mines"),
    7: ("Directeur du Logement", "Directeur du Logement et Directeur de l'Urbanisme, de l'Architecture et de la "
                                 "Construction, assistés du ou des P/APC concernés"),
    8: ("Directeur des Travaux publics", "Directeur des Travaux publics"),
    9: ("Directeur de l'Hydraulique", "Directeur de l'Hydraulique"),
    10: ("Directeur de l'Administration locale", "Directeur de l'Administration locale"),
    11: ("Directeur de la Poste et des Technologies de l'information et de la communication",
         "Directeur de la Poste et des Technologies de l'information et de la communication, assisté par la DTN"),
    12: ("Directeur des Transports", "Directeur des Transports"),
    13: ("Directeur de la Réglementation et des Affaires générales",
         "Directeur de la Réglementation et des Affaires générales (expertises et conseils) et Directeur de la "
         "Programmation et du Suivi budgétaire (évaluation et bilans)"),
}


def test_les_13_titres_suivent_la_reference_un_par_un():
    for numero, (titre, detail) in REFERENCE_WILAYA.items():
        assert autorite(numero, "wilaya") == {"titre": titre, "detail": detail}, numero


def test_api_profil_referentiel_et_comptes(client, demo, admin_token):
    me = client.get("/api/auth/me", headers=auth(demo("directeur.m3"))).json()
    assert me["module_autorite"] == "Directeur de la Santé et de la Population"
    assert me["libelle_pcf"] == "Directeur de la Santé et de la Population — PCF du module 3"
    me = client.get("/api/auth/me", headers=auth(demo("pcf.m2.elkseur"))).json()
    assert me["libelle_pcf"] == "Commission de sécurité de la commune — PCF du module 2"
    # PCO et agents : le titre de l'autorité de leur module, mais pas la fonction de PCF.
    pco = client.get("/api/auth/me", headers=auth(demo("resp.m3.elkseur"))).json()
    assert pco["module_autorite"] == "Directeur de la Santé et de la Population" and pco["libelle_pcf"] == ""
    wali = client.get("/api/auth/me", headers=auth(demo("wali"))).json()
    assert wali["module_autorite"] == "" and wali["libelle_pcf"] == ""

    modules = {m["numero"]: m for m in client.get("/api/referentiel", headers=auth(demo("wali"))).json()["modules"]}
    assert modules[4]["autorite_wilaya"] == "Cabinet de wilaya"
    assert modules[4]["autorite_commune"] == "Cabinet du président de l'APC"

    comptes = client.get("/api/utilisateurs", headers=auth(admin_token), params={"q": "directeur.m12"}).json()
    assert [c["libelle_pcf"] for c in comptes if c["email"] == "directeur.m12@cadm.dz"] == [
        "Directeur des Transports — PCF du module 12"
    ]


def test_fiche_du_plan_orsec_donne_le_titre_du_responsable(client, demo):
    sg = demo("sg.bejaia")
    plan = client.post("/api/plans-orsec", headers=auth(sg), json={}).json()
    fiches = {f["module_numero"]: f for f in plan["fiches"]}
    assert fiches[3]["autorite"] == "Directeur de la Santé et de la Population"
    assert fiches[2]["autorite_detail"] == "Commission de sécurité de la commune, présidée par le président de l'APC"
    fiche = client.get(f"/api/fiches/{fiches[4]['id']}", headers=auth(sg)).json()
    assert fiche["autorite"] == "Cabinet du président de l'APC"
