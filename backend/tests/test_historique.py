"""OC-10 (sprint 6, D15 EQ02-351) : historique complet. Les anciens plans et bilans sont conservés ; une personne
apparaît avec le rôle qu'elle avait à l'époque (nom et libellé recopiés dans chaque désignation, jamais supprimée)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.designations import horloge
from app.modules.redaction.models import PlanOrsec
from tests.conftest import EVAC_DECL, auth
from tests.oc10 import Scene, amizour, appliquer

SANTE = "Directeur de la Santé et de la Population — PCF du module 3"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _semestres(client, s: Scene, cle: str) -> dict[str, dict]:
    return {p["periode"]["libelle"]: p for p in client.get("/api/periodes", headers=s.h(cle)).json()}


def _bascule_karim_nadia(client, admin_token, jour) -> Scene:
    """Karim dirige le module 3 d'Amizour en S2 2026 ; Nadia lui succède en S1 2027."""
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "lila", "responsable_module")
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    jour(date(2027, 1, 1))
    appliquer()
    return s


def test_historique_montre_le_role_de_l_epoque(client, admin_token, jour):
    s = _bascule_karim_nadia(client, admin_token, jour)
    # Karim est renommé après coup (compte libre) : l'historique garde le nom et le rôle de l'époque.
    assert client.patch(f"/api/utilisateurs/{s.id('karim')}", headers=auth(admin_token),
                        json={"nom_complet": "Karim Haddad-Ait"}).status_code == 200
    semestres = _semestres(client, s, "sg")
    assert list(semestres) == ["ORSEC S2 2027", "ORSEC S1 2027", "ORSEC S2 2026"]
    s2, s1 = semestres["ORSEC S2 2026"]["periode"]["id"], semestres["ORSEC S1 2027"]["periode"]["id"]
    m3 = s.module(3)
    ancien = client.get("/api/designations/historique", headers=s.h("sg"), params={"periode_id": s2, "module_id": m3}).json()
    assert [(d["nom_complet"], d["libelle"], d["etat"], d["fin_le"]) for d in ancien] == [
        ("Karim Haddad", SANTE, "terminee", "2026-12-31"),
        ("Lila Mansouri", "Suppléant (PCO) du module 3 — Amizour", "terminee", "2026-12-31"),
    ]
    actuel = client.get("/api/designations/historique", headers=s.h("sg"), params={"periode_id": s1, "module_id": m3}).json()
    # Lila n'avait pas été reprise par Nadia mais aucun suppléant n'était prévu : elle est reconduite.
    assert [(d["nom_complet"], d["etat"]) for d in actuel] == [("Nadia Ouali", "en_vigueur"), ("Lila Mansouri", "reconduite")]
    trouve = client.get("/api/designations/historique", headers=s.h("sg"), params={"q": "karim"}).json()
    assert [d["periode"]["libelle"] for d in trouve] == ["ORSEC S2 2026"]
    # Par compte (écran des comptes de l'administrateur) : trouvé malgré le changement de nom.
    assert client.get("/api/designations/historique", headers=auth(admin_token), params={"q": "Haddad-Ait"}).json() == []
    par_compte = client.get("/api/designations/historique", headers=auth(admin_token),
                            params={"compte_id": s.id("karim")}).json()
    assert [(d["compte_id"], d["periode"]["libelle"], d["etat"]) for d in par_compte] == [
        (s.id("karim"), "ORSEC S2 2026", "terminee")]


def test_chacun_lit_ses_designations_meme_sans_role(client, admin_token, jour):
    s = amizour(client, admin_token)
    # Décret 19-59, art. 43 : le directeur est désigné par l'autorité (P/APC), plus par le SG.
    assert s.designer("sg", "karim", "directeur_module", module=3).status_code == 403
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    prevue = s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    # Avant la bascule : Nadia (sans rôle) lit sa désignation prévue.
    mes = client.get("/api/designations/moi", headers=s.h("nadia"))
    assert mes.status_code == 200 and [(d["id"], d["etat"], d["periode"]["libelle"]) for d in mes.json()] == [
        (prevue["id"], "prevue", "ORSEC S1 2027")]
    assert client.get("/api/designations/moi", headers=s.h("mourad")).json() == []
    jour(date(2027, 1, 1))
    appliquer()
    # Après : Karim est sans rôle, il lit toujours son passé.
    assert s.moi("karim")["role_code"] == "sans_role"
    [d] = client.get("/api/designations/moi", headers=s.h("karim")).json()
    assert (d["libelle"], d["etat"], d["etat_libelle"], d["periode"]["libelle"], d["fin_le"]) == (
        SANTE, "terminee", "Terminée", "ORSEC S2 2026", "2026-12-31")
    assert d["designe_par"] == "P/APC d'Amizour"
    # Un compte désactivé ne lit plus rien (comme son profil).
    client.patch(f"/api/utilisateurs/{s.id('karim')}", headers=auth(admin_token), json={"actif": False})
    assert client.get("/api/designations/moi", headers=s.h("karim")).status_code == 401


def test_perimetre_de_lecture_de_l_historique(client, admin_token, jour):
    s = _bascule_karim_nadia(client, admin_token, jour)
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("sg.kseur", "SG d'El Kseur", "secretaire_general", "El Kseur")
    s.creer("sgw", "SG de la wilaya", "secretaire_general", "Béjaïa", "wilaya")
    amizour_id = s.territoire("Amizour")
    # Wali d'une autre wilaya (créé directement : l'administrateur ne gère que sa wilaya).
    with database.new_session() as session:
        from app.core.security import hash_password

        session.add(User(nom_complet="Wali de Tizi Ouzou", email="wali.tizi@oc10.dz", mot_de_passe_hash=hash_password("Motdepasse1"),
                         role_code="wali", territoire_id=s.territoire("Tizi Ouzou", "wilaya"), actif=True))
        session.commit()

    def noms(cle: str, **params) -> set[str]:
        res = client.get("/api/designations/historique", headers=s.h(cle), params=params)
        assert res.status_code == 200, (cle, res.text)
        return {d["nom_complet"] for d in res.json()}

    tous = {"Karim Haddad", "Lila Mansouri", "Nadia Ouali"}
    for cle in ("sg", "apc", "wali", "admin"):
        assert noms(cle) == tous, cle
    # SG d'une autre commune, SG de la wilaya (son territoire seulement), wali d'une autre wilaya : rien, sans refus.
    assert noms("sg.kseur") == set() and noms("sg.kseur", territoire_id=amizour_id) == set()
    assert noms("sgw") == set() and noms("wali.tizi") == set()
    # Le wali et l'administrateur choisissent une commune de leur périmètre.
    assert noms("wali", territoire_id=amizour_id) == tous and noms("admin", territoire_id=amizour_id) == tous
    # PCO, directeur, agent : pas d'accès à l'historique.
    for cle in ("lila", "nadia"):
        assert client.get("/api/designations/historique", headers=s.h(cle)).status_code == 403
        assert client.get("/api/periodes", headers=s.h(cle)).status_code == 403
    # Semestres et plans : le territoire du lecteur, ou une commune de son périmètre ; hors périmètre, rien.
    assert _semestres(client, s, "apc")["ORSEC S2 2026"]["territoire_nom"] == "Amizour"
    hors = client.get("/api/periodes", headers=s.h("sg.kseur"), params={"territoire_id": amizour_id}).json()
    assert all(p["territoire_id"] is None and p["plan_orsec"] is None for p in hors)
    assert client.get("/api/periodes/avis", headers=s.h("wali.tizi")).json() == []


def test_anciens_plans_et_comptes_rendus_restent_lisibles_avec_leur_periode(client, admin_token, jour):
    from app.modules.plans.models import Plan
    from app.modules.rapports.models import CompteRenduModule
    from app.modules.rapports.router import CompteRenduOut

    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    # Plan déclenché pendant S2 2026, levé ; compte rendu du module 3 rédigé par Karim.
    plan = client.post("/api/plans", headers=s.h("apc"), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de l'oued."}).json()
    with database.new_session() as session:
        p = session.get(Plan, plan["id"])
        assert p.periode.libelle == "ORSEC S2 2026"
        p.etat, p.leve_le = "leve", datetime(2026, 12, 2, tzinfo=UTC)
        session.add(CompteRenduModule(plan_id=p.id, phase="urgence", module_id=s.module(3), redacteur_id=s.id("karim"),
                                      etat="remis", actions="Évacuation de 40 familles."))
        session.commit()
    # Plan ORSEC rédigé pendant S2 2026 (le SG l'ouvre ; la fiche du module 3 va à Karim).
    redige = client.post("/api/plans-orsec", headers=s.h("sg"), json={}).json()
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    jour(date(2027, 1, 1))
    appliquer()
    assert s.moi("karim")["role_code"] == "sans_role"
    # Le semestre S2 2026 garde son plan déclenché ; le plan rédigé, reporté, suit le semestre S1 2027.
    s2 = _semestres(client, s, "sg")["ORSEC S2 2026"]
    assert [(d["id"], d["reference"]) for d in s2["plans_declenches"]] == [(plan["id"], plan["reference"])]
    assert s2["plans_declenches"][0]["leve_le"] is not None
    s1 = _semestres(client, s, "sg")["ORSEC S1 2027"]
    assert s1["plan_orsec"]["id"] == redige["id"] and s1["plan_orsec"]["etat"] == "en_redaction"
    lu = client.get(f"/api/plans-orsec/{redige['id']}", headers=s.h("sg")).json()
    assert lu["periode"]["libelle"] == "ORSEC S1 2027"
    fiche3 = next(f for f in lu["fiches"] if f["module_numero"] == 3)
    # La fiche à remplir passe à la directrice en fonction pour S1 2027, avec son rôle de ce semestre.
    assert (fiche3["redacteur"], fiche3["redacteur_libelle_epoque"]) == ("Nadia Ouali", SANTE)
    assert next(f for f in lu["fiches"] if f["module_numero"] == 5)["redacteur"] is None
    # Le compte rendu montre le rôle de l'époque, même si Karim n'a plus de rôle aujourd'hui.
    with database.new_session() as session:
        cr = session.scalar(select(CompteRenduModule).where(CompteRenduModule.plan_id == plan["id"]))
        sortie = CompteRenduOut.of(cr)
    assert (sortie.redacteur, sortie.redacteur_libelle_epoque) == ("Karim Haddad", SANTE)
    # L'administrateur voit la liste et les états, pas le contenu des plans (moindre privilège).
    assert _semestres(client, s, "admin")["ORSEC S1 2027"]["plan_orsec"] is None  # son territoire : la wilaya
    commune = client.get("/api/periodes", headers=auth(admin_token), params={"territoire_id": s.territoire("Amizour")}).json()
    assert next(p for p in commune if p["periode"]["libelle"] == "ORSEC S1 2027")["plan_orsec"]["etat"] == "en_redaction"
    assert client.get(f"/api/plans-orsec/{redige['id']}", headers=auth(admin_token)).status_code == 403
    with database.new_session() as session:
        assert session.get(PlanOrsec, redige["id"]).periode_id == horloge.periode(session, 2027, 1).id
