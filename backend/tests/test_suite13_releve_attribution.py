"""Suite 13, tâche 104 (décret 19-59, art. 18 ; loi 24-04, art. 80) : toutes les mesures du relèvement sont montrées ; une
mesure sans module est « non attribuée » et l'autorité en charge un module déjà mobilisé, sans jamais en ajouter."""

import re
from pathlib import Path

import pytest
from sqlalchemy import select

from app.modules.journal.models import Journal
from app.modules.plans.models import ModuleMobilise
from app.modules.rapports.pdf import rapport_pdf
from app.modules.releve.referentiel import MESURES
from tests.conftest import auth
from tests.levee import remettre_comptes_rendus
from tests.test_l5_relecture import _engager, _feu, _releve

APC, SANTE = "apc.elkseur", "soutien_psy_sante"
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _mesures(client, token, pid) -> dict[str, dict]:
    return {m["code"]: m for m in client.get(f"/api/plans/{pid}/releve", headers=auth(token)).json()["mesures"]}


@pytest.fixture
def pid(client, demo) -> int:
    """Feu de forêt en relèvement : personne ne peut suivre le soutien psychologique (module 3 libéré, jamais engagé)."""
    plan = _feu(client, demo)
    _releve(client, demo, plan)
    return plan


def _designer(client, token, pid, module, mesure=SANTE):
    return client.put(f"/api/plans/{pid}/releve/{mesure}/module", headers=auth(token), json={"module": module})


def test_toutes_les_mesures_des_textes_sont_montrees(client, demo, pid):
    mesures = _mesures(client, demo(APC), pid)
    assert list(mesures) == list(MESURES)
    sante = mesures[SANTE]
    assert sante["attribuee"] is False and sante["modules"] == [] and sante["peut_designer"] is True
    # Seuls des modules déjà mobilisés sont proposés (relèvement d'un feu, fiche 02 : 4, 6, 7, 9, 11, 12, 13).
    assert [c["numero"] for c in sante["candidats"]] == [4, 6, 7, 9, 11, 12, 13] and sante["candidats"][0]["nom_arabe"]
    # Une mesure qui a son module ne se désigne pas ; un PCF ne désigne pas.
    assert mesures["vie_normale"]["peut_designer"] is False and mesures["vie_normale"]["candidats"] == []
    assert _mesures(client, demo("pcf.m7.elkseur"), pid)[SANTE]["peut_designer"] is False


def test_l_autorite_designe_un_module_mobilise_qui_suit_la_mesure(client, demo, db, pid):
    avant = set(db.scalars(select(ModuleMobilise.module_id).where(ModuleMobilise.plan_id == pid)))
    res = _designer(client, demo(APC), pid, 7)
    assert res.status_code == 200, res.text
    sante = next(m for m in res.json()["mesures"] if m["code"] == SANTE)
    assert sante["attribuee"] and [(s["numero"], s["designe"], s["etat"]) for s in sante["modules"]] == [(7, True, "non_commence")]
    # Aucun module ajouté au plan.
    assert set(db.scalars(select(ModuleMobilise.module_id).where(ModuleMobilise.plan_id == pid))) == avant
    # Le module désigné est prévenu, puis suit la mesure comme les autres : engagé d'abord.
    pcf7 = demo("pcf.m7.elkseur")
    messages = [n["message"] for n in client.get("/api/notifications", headers=auth(pcf7)).json()]
    assert any("charge votre module de la mesure" in m for m in messages)
    recues = [n for n in client.get("/api/notifications", headers=auth(pcf7)).json() if n["objet_type"] == "releve"]
    assert len(recues) == 1 and recues[0]["objet_id"] == pid  # ouvre l'espace du plan, sur les mesures
    # Le même module désigné une seconde fois (double clic) : rien de nouveau.
    assert _designer(client, demo(APC), pid, 7).status_code == 200
    assert len([n for n in client.get("/api/notifications", headers=auth(pcf7)).json() if n["objet_type"] == "releve"]) == 1
    assert len(list(db.scalars(select(Journal).where(Journal.action == "RELEVE_MODULE_DESIGNE")))) == 1
    url = f"/api/plans/{pid}/releve/{SANTE}"
    assert client.put(url, headers=auth(pcf7), json={"etat": "en_cours"}).status_code == 409
    assert _engager(client, pcf7, pid, 7).status_code == 200
    assert client.put(url, headers=auth(pcf7), json={"etat": "en_cours", "commentaire": "Cellule d'écoute ouverte."}).status_code == 200
    # Le PCO du module lit et remplit la même ligne (en tête de l'espace du plan, relecture du 22/12).
    ligne_pco = _mesures(client, demo("resp.m7.elkseur"), pid)[SANTE]["modules"][0]
    assert ligne_pco["numero"] == 7 and ligne_pco["peut_modifier"] is True
    assert client.put(url, headers=auth(demo("pcf.m8.elkseur")), json={"etat": "fait"}).status_code == 403
    ligne = db.scalar(select(Journal).where(Journal.action == "RELEVE_MODULE_DESIGNE"))
    assert ligne.objet_id == pid and ligne.details["module"] == 7 and ligne.details["mesure"] == SANTE
    # La désignation se lit dans la main courante du plan.
    entrees = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(APC))).json()["entrees"]
    assert any("chargé par l'autorité de la mesure de relèvement « Soutien psychologique" in e["libelle"] for e in entrees)


def test_refus(client, demo, pid):
    apc = demo(APC)
    # Modules libérés au passage (3) : on n'ajoute jamais de module.
    for module in (8, 3):
        res = _designer(client, apc, pid, module)
        assert res.status_code == 422 and "déjà mobilisé" in res.json()["detail"]
        assert "مقياسا مجندا" in res.json()["detail_ar"]
    assert _designer(client, apc, pid, 7, "vie_normale").status_code == 409
    assert _designer(client, apc, pid, 7, "inconnue").status_code == 404
    assert _designer(client, demo("pcf.m7.elkseur"), pid, 7).status_code == 403
    assert _designer(client, demo("apc.bejaia"), pid, 7).status_code == 404


def test_pas_de_designation_pendant_l_urgence(client, demo):
    plan = _feu(client, demo)
    assert _designer(client, demo(APC), plan, 7).status_code == 409


def test_changer_de_module_garde_le_travail_commence(client, demo, pid):
    apc, pcf7 = demo(APC), demo("pcf.m7.elkseur")
    assert _designer(client, apc, pid, 9).status_code == 200
    assert _designer(client, apc, pid, 7).status_code == 200
    # Le module 9 n'avait rien commencé : il disparaît.
    assert [s["numero"] for s in _mesures(client, apc, pid)[SANTE]["modules"]] == [7]
    _engager(client, pcf7, pid, 7)
    client.put(f"/api/plans/{pid}/releve/{SANTE}", headers=auth(pcf7), json={"etat": "en_cours"})
    assert _designer(client, apc, pid, 12).status_code == 200
    lignes = {s["numero"]: s["designe"] for s in _mesures(client, apc, pid)[SANTE]["modules"]}
    assert lignes == {12: True, 7: False}
    assert client.put(f"/api/plans/{pid}/releve/{SANTE}", headers=auth(pcf7), json={"etat": "fait"}).status_code == 403


def test_le_rapport_de_levee_reprend_chaque_mesure(client, demo, pid):
    """Sans désignation, la mesure reste au rapport, « non attribuée »."""
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(demo(APC)), json={"motif": "Feu éteint."}).status_code == 200
    rapport = next(r for r in client.get("/api/rapports", headers=auth(demo("wali"))).json() if r["plan_id"] == pid)
    contenu = client.get(f"/api/rapports/{rapport['id']}", headers=auth(demo("wali"))).json()["contenu"]
    releve = {m["code"]: m["modules"] for m in contenu["releve"]}
    assert list(releve) == list(MESURES) and releve[SANTE] == [] and releve["vie_normale"][0]["etat"] == "non_commence"
    assert rapport_pdf(contenu).startswith(b"%PDF")
    assert _designer(client, demo(APC), pid, 7).status_code == 409


def test_textes_de_l_ecran_dans_les_deux_langues():
    fr, ar = (FRONT / "application/i18n/suite13Releve.ts").read_text(encoding="utf-8").split("export const S13M_AR")
    cles = [set(re.findall(r'^  "([^"]+)":', bloc, re.M)) for bloc in (fr, ar)]
    assert cles[0] == cles[1] and len(cles[0]) == 9
