"""Consultation du plan ORSEC (écran /pro/consultation) : données en lecture seule ajoutées aux réponses de l'API.

- Couverture et fiche 01 : numéro et nom de la wilaya, position du territoire du plan.
- Fiche 09, colonne « bureau » : numéro fixe du compte, relu à la lecture sans être écrit dans la fiche.
"""

from app.modules.auth.repository import UserRepository
from app.modules.redaction.service import RedactionService
from tests.conftest import auth


def _plan_bejaia(db):
    sg = UserRepository(db).get_by_email("sg.bejaia@cadm.dz")
    plan = RedactionService(db).ouvrir(sg)
    db.commit()
    return plan


def test_plan_gives_the_wilaya_number_and_the_territory_position(client, demo, db):
    plan = _plan_bejaia(db)
    corps = client.get(f"/api/plans-orsec/{plan.id}", headers=auth(demo("sg.bejaia"))).json()
    assert corps["wilaya_numero"] == "06" and corps["wilaya_nom"] == "Béjaïa"
    assert corps["latitude"] is not None and corps["longitude"] is not None
    # La liste des plans porte les mêmes champs.
    ligne = next(p for p in client.get("/api/plans-orsec", headers=auth(demo("sg.bejaia"))).json() if p["id"] == plan.id)
    assert ligne["wilaya_numero"] == "06"


def test_sheet_shows_the_office_number_of_each_account_without_storing_it(client, demo, db):
    plan = _plan_bejaia(db)
    service = RedactionService(db)
    fiche = next(f for f in plan.fiches if f.module.numero == 2)
    comptes = list(service._comptes(fiche).values())
    pcf = next(u for u in comptes if u.role_code == "directeur_module")
    pcf.telephone_fixe = "034123456"
    fiche.responsable = service.personne_du_compte(pcf, fiche)
    db.commit()
    corps = client.get(f"/api/fiches/{fiche.id}", headers=auth(demo("sg.bejaia"))).json()
    assert corps["responsable"]["telephone_fixe"] == "034123456"
    assert corps["suppleants"] == [] and corps["membres"] == []
    db.refresh(fiche)
    assert "telephone_fixe" not in fiche.responsable  # rien n'est écrit dans la fiche


def test_document_gives_the_whole_plan_in_one_call_with_rights(client, demo, db):
    """D48 : le plan entier (fiches 01 à 11, directeurs désignés, commission, SG) en un appel, droits du serveur."""
    plan = _plan_bejaia(db)
    url = f"/api/plans-orsec/{plan.id}/document"
    corps = client.get(url, headers=auth(demo("sg.bejaia"))).json()
    assert corps["plan"]["id"] == plan.id and corps["plan"]["wilaya_numero"] == "06"
    assert [f["module_numero"] for f in corps["fiches"]] == list(range(1, 14))
    assert corps["secretaires_generaux"] and corps["commission"] is None
    assert all(d["module_numero"] in range(1, 14) for d in corps["designations"])
    # Le wali lit le plan communal de sa wilaya ; le P/APC d'une autre commune et un citoyen, non.
    assert client.get(url, headers=auth(demo("wali"))).status_code == 200
    assert client.get(url, headers=auth(demo("apc.elkseur"))).status_code == 404
    assert client.get(url, headers=auth(demo("citoyen.bejaia"))).status_code == 403
