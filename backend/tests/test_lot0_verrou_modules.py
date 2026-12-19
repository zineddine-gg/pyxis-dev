"""Lot 0 (18/12) : verrou « modules non modifiables ».

Décision du chef de projet (18/12) : les modules mobilisés d'un plan sont SEULEMENT ceux prévus pour son type de
catastrophe ; aucun chemin ne permet d'en ajouter ou d'en changer, sauf le passage urgence → relèvement prévu par la
table. Le déclenchement direct (POST /api/plans) reste possible. Un vrai plan passe toujours avant un exercice.

Plan de feux de forêt (C4) à El Kseur : modules prévus en urgence 1, 2, 3, 4, 7, 8, 10, 12, 13 ; le module 9 (eau)
n'y est pas.
"""

from sqlalchemy import delete, select

from app.core import database
from app.modules.conseil_ia import actions
from app.modules.organismes.models import Module, ModuleParType
from app.modules.plans.models import ModuleMobilise, Participation, Plan
from tests.conftest import auth, plan_sans_evacuation

APC, WALI = "apc.elkseur", "wali"
CERCLE = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400}
EVACUATION = {**CERCLE, "motif_code": "front_feu", "precision": "Le feu descend vers les habitations.",
              "consignes": ["point_regroupement"]}


def _actifs(pid: int) -> list[int]:
    with database.new_session() as s:
        return sorted(s.scalars(
            select(Module.numero).join(ModuleMobilise, ModuleMobilise.module_id == Module.id)
            .where(ModuleMobilise.plan_id == pid, ModuleMobilise.libere_le.is_(None))
        ))


def _agents_appeles(pid: int, numero: int) -> set[int]:
    with database.new_session() as s:
        return set(s.scalars(
            select(Participation.agent_id).join(Module, Participation.module_id == Module.id)
            .where(Participation.plan_id == pid, Module.numero == numero)
        ))


# ---------------------------------------------------------------------------------------------- 1. type de la demande

def test_1_acceptation_refuse_un_autre_type_que_celui_de_la_demande(client, demo):
    demande = client.post("/api/demandes", headers=auth(demo(APC)),
                          json={"motif": "Épidémie au-delà de la commune.", "type_code": "C3"}).json()
    url = f"/api/demandes/{demande['id']}/traiter"
    res = client.post(url, headers=auth(demo(WALI)), json={"accepter": True, "type_code": "C8"})
    assert res.status_code == 409, res.text
    corps = res.json()
    assert "ne peut pas être changé" in corps["detail"] and corps["detail_ar"]
    # Rien n'a changé : la demande attend toujours, et s'accepte avec son propre type (ou sans préciser le type).
    assert client.get(f"/api/demandes/{demande['id']}", headers=auth(demo(WALI))).json()["etat"] == "en_attente"
    res = client.post(url, headers=auth(demo(WALI)), json={"accepter": True, "type_code": "C3"})
    assert res.status_code == 200, res.text
    assert res.json()["plan"]["type"]["code"] == "C3"


# ---------------------------------------------------------------------------------------------- 2. évacuation

def test_2_evacuation_ne_previent_que_les_modules_mobilises(client, demo):
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.")
    mobilises = _actifs(pid)
    assert 9 not in mobilises
    options = client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(APC))).json()
    assert sorted(m["numero"] for m in options["modules"]) == mobilises
    # Suite 11, tâche 84 (règle du 19/12) : les modules ne se choisissent jamais ; tous les mobilisés sont prévenus.
    assert all(m["par_defaut"] for m in options["modules"])
    # Une liste de modules envoyée est refusée (même de modules mobilisés).
    for liste in ([2, 9], [2, 8]):
        res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json={**EVACUATION, "modules": liste})
        assert res.status_code == 422, res.text
        assert "ne se choisissent pas" in res.json()["detail"] and res.json()["detail_ar"]
    assert client.get("/api/evacuations", headers=auth(demo("resp.m9.elkseur"))).json() == []
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json=EVACUATION)
    assert res.status_code == 201, res.text
    assert [m["numero"] for m in res.json()["modules"]] == mobilises


def test_2_bis_c9_le_module_7_non_mobilise_n_est_pas_prevenu_par_defaut(client, demo):
    """C9 (pollutions) : évacuation au déclenchement, mais le module 7 n'est pas dans sa table : il n'est plus prévenu.
    Suite 11, tâche 84 : tous les modules mobilisés sont prévenus (et seulement eux)."""
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C9", "Pollution de l'oued.")
    mobilises = _actifs(pid)
    options = client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(APC))).json()
    defaut = [m["numero"] for m in options["modules"] if m["par_defaut"]]
    assert sorted(defaut) == sorted(mobilises) and 1 in defaut
    if 7 not in mobilises:
        assert 7 not in defaut and 7 not in [m["numero"] for m in options["modules"]]


# ---------------------------------------------------------------------------------------------- 3. conseiller IA

def test_3_le_conseiller_ne_propose_plus_de_mobiliser_un_module():
    assert "mobiliser_module" not in actions.PAR_CODE
    assert not any(a.mobilise is False for a in actions.ACTIONS)
    # Prévenir un module d'une évacuation : seulement un module mobilisé.
    assert actions.PAR_CODE["prevenir_module_evacuation"].mobilise is True
    assert all("mobiliser" not in a.code for a in actions.pour_le_cas("oublis", "autorite"))


# ---------------------------------------------------------------------------------------------- 4. réel avant exercice

def test_4_agent_appele_en_exercice_reste_appelable_pour_le_reel(client, demo):
    demo(APC)
    exercice = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Exercice feux de forêt.", exercice=True)
    agents_exercice = _agents_appeles(exercice, 1)
    assert agents_exercice, "le module 1 d'El Kseur doit avoir des agents"
    # Le vrai plan du même type passe malgré l'exercice, et appelle les mêmes agents.
    reel = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Vrai feu de forêt sur Djebel Arbalou.")
    assert agents_exercice <= _agents_appeles(reel, 1)
    # Dans l'autre sens : un agent pris par le réel n'est pas appelé pour un exercice (d'un autre type).
    exercice2 = plan_sans_evacuation(f"{APC}@cadm.dz", "C3", "Exercice épidémie.", exercice=True)
    assert not (_agents_appeles(exercice2, 1) & _agents_appeles(reel, 1))


# ---------------------------------------------------------------------------------------------- 5. autres chemins

def test_5_table_modifiee_apres_le_declenchement_ne_touche_pas_le_plan(client, demo):
    demo(APC)
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C4", "Feux de forêt sur Djebel Arbalou.")
    with database.new_session() as s:
        plan = s.get(Plan, pid)
        prevus = plan.modules_prevus
        assert prevus["urgence"] == _actifs(pid)
        # Révision de la table pendant le plan : le module 5 ajouté au relèvement de C4, le module 8 retiré.
        m5 = s.scalar(select(Module).where(Module.numero == 5))
        m8 = s.scalar(select(Module).where(Module.numero == 8))
        s.execute(delete(ModuleParType).where(ModuleParType.type_code == "C4", ModuleParType.module_id == m8.id))
        s.add(ModuleParType(type_code="C4", module_id=m5.id, etape="rehabilitation"))
        s.commit()
    # Aucune route ne permet d'ajouter un module.
    apc = auth(demo(APC))
    assert client.post(f"/api/plans/{pid}/modules", headers=apc, json={"module_numero": 5}).status_code in (404, 405)
    # Passage en relèvement : la liste figée au déclenchement sert, pas la table révisée.
    res = client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text
    actifs = _actifs(pid)
    assert 5 not in actifs and 8 in actifs
    assert set(actifs) <= set(prevus["rehabilitation"]) | set(prevus["urgence"])
    assert set(prevus["rehabilitation"]) <= set(actifs)
    # Un nouveau plan, lui, prend la table révisée.
    nouveau = plan_sans_evacuation("apc.bejaia@cadm.dz", "C4", "Feu à Béjaïa.")
    with database.new_session() as s:
        assert 5 in s.get(Plan, nouveau).modules_prevus["rehabilitation"]
