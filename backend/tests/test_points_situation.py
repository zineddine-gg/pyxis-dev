"""OC-13 C1 (D37) : point de situation du PCO au PCF pendant un plan déclenché (décret 19-59, art. 32 et 39),
rappel au PCO de la Protection civile et retard signalé à son PCF en phase d'urgence.

Plan de feux de forêt (C4) à El Kseur : modules mobilisés en urgence 1 à 4 et 6 à 13 (le module 5 ne
l'est pas)."""

import runpy
from datetime import UTC, timedelta
from pathlib import Path

from sqlalchemy import select

from app.core.access.permissions import RoleCode
from app.core.database import Base
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan, PointSituation
from app.modules.plans.points_situation import PointSituationService
from app.modules.territoires.models import Territoire
from app.seed import WILAYA
from tests.conftest import DEMO, auth, evac_decl

# Besoin envers le module 3 : une mission prédéfinie (phrase des renforts valable pour toutes les catastrophes) et une
# précision dictée. Les moyens engagés dépendent du module de l'auteur : voir _moyen.
BESOIN_M3 = {"module_numero": 3, "missions": ["M3-X-001"], "precision": "Deux ambulances."}
POINT = {"deces": 1, "blesses": 3, "disparus": 0, "sinistres": 12, "heberges": 8,
         "precision_moyens": "Engagés depuis 14 h.", "besoins_modules": [BESOIN_M3]}


def _plan(client, demo, exercice=False, apc="apc.elkseur", type_code="C4"):
    res = client.post("/api/plans", headers=auth(demo(apc)),
                      json={**evac_decl(type_code), "type_code": type_code, "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _envoyer(client, token, pid, **valeurs):
    return client.post(f"/api/plans/{pid}/points-situation", headers=auth(token), json={**POINT, **valeurs})


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _journal(db, pid):
    """Rappels et retards journalisés pour ce plan."""
    return list(db.scalars(select(Journal.action).where(
        Journal.objet_type == "plan", Journal.objet_id == pid,
        Journal.action.in_(("POINT_SITUATION_RAPPEL", "POINT_SITUATION_RETARD")),
    ).order_by(Journal.id)))


def _pco_secours_wilaya(db):
    """PCO de la Protection civile de la wilaya de Béjaïa (le jeu de démonstration n'en a pas)."""
    wilaya = db.scalar(select(Territoire).where(Territoire.type == "wilaya", Territoire.nom == WILAYA[1]))
    secours = db.scalar(select(Module).where(Module.numero == 1))
    db.add(User(nom_complet="PCO module 1 — wilaya de Béjaïa (test)", email="resp.m1.wilaya@cadm.dz",
                mot_de_passe_hash=hash_password(DEMO), role_code=RoleCode.RESPONSABLE_MODULE, module_id=secours.id,
                territoire_id=wilaya.id, actif=True))
    db.commit()


def test_le_pco_rend_compte_et_son_pcf_est_prevenu(client, demo):
    pid = _plan(client, demo)
    res = _envoyer(client, demo("resp.m2.elkseur"), pid)
    assert res.status_code == 201, res.text
    point = res.json()
    assert point["module_numero"] == 2 and point["territoire"]["nom"] == "El Kseur"
    assert (point["deces"], point["blesses"], point["sinistres"], point["heberges"]) == (1, 3, 12, 8)
    assert point["besoins"] == "" and point["moyens_engages"] == "Engagés depuis 14 h."
    assert point["besoins_modules"] == [{
        "module_numero": 3, "module_nom": point["besoins_modules"][0]["module_nom"], "precision": "Deux ambulances.",
        "missions": [{"code": "M3-X-001", "texte": "Envoyez une ambulance médicalisée au point de rendez-vous."}],
    }]
    notes = _notifs(client, demo("pcf.m2.elkseur"), "POINT_SITUATION")
    assert len(notes) == 1 and "1 décès" in notes[0]["message"]
    assert "Besoins : module 3 (Envoyez une ambulance médicalisée au point de rendez-vous)" in notes[0]["message"]
    assert notes[0]["objet_type"] == "plan" and notes[0]["objet_id"] == pid
    # Le PCF d'un autre module n'est pas prévenu.
    assert _notifs(client, demo("pcf.m4.elkseur"), "POINT_SITUATION") == []


def test_seul_le_pco_d_un_module_mobilise_du_territoire_envoie(client, demo):
    pid = _plan(client, demo)
    # Module 5 non mobilisé pour des feux de forêt ; PCF, autorité : pas de point de situation.
    assert _envoyer(client, demo("resp.m5.elkseur"), pid).status_code == 403
    assert _envoyer(client, demo("pcf.m2.elkseur"), pid).status_code == 403
    assert _envoyer(client, demo("apc.elkseur"), pid).status_code == 403
    # PCO d'une autre commune : le plan n'est pas le sien.
    assert _envoyer(client, demo("resp.m1.bejaia"), pid).status_code == 404
    # Chiffres négatifs, textes trop longs : refusés par le serveur.
    pco = demo("resp.m1.elkseur")
    assert _envoyer(client, pco, pid, deces=-1).status_code == 422
    assert _envoyer(client, pco, pid, precision_moyens="x" * 501).status_code == 422
    # Les anciens champs de texte libre ne sont plus acceptés : moyens et besoins se choisissent dans des listes.
    assert _envoyer(client, pco, pid, besoins="Deux ambulances.").status_code == 422
    assert _envoyer(client, pco, pid, moyens_engages="Deux camions.").status_code == 422
    assert _envoyer(client, pco, pid).status_code == 201


def test_lecture_selon_le_role(client, demo):
    pid = _plan(client, demo)
    assert _envoyer(client, demo("resp.m1.elkseur"), pid, deces=2).status_code == 201
    assert _envoyer(client, demo("resp.m2.elkseur"), pid).status_code == 201

    def modules(token):
        res = client.get(f"/api/plans/{pid}/points-situation", headers=auth(demo(token)))
        return res.status_code, sorted(p["module_numero"] for p in res.json()) if res.status_code == 200 else None

    # Autorité du plan, wali (niveau supérieur), PCF d'un module mobilisé : tout.
    assert modules("apc.elkseur") == (200, [1, 2])
    assert modules("wali") == (200, [1, 2])
    assert modules("pcf.m4.elkseur") == (200, [1, 2])
    # Le PCO ne lit que son module.
    assert modules("resp.m2.elkseur") == (200, [2])
    assert modules("resp.m4.elkseur") == (200, [])
    # Module non mobilisé, autre commune, secrétaire général : refus.
    assert modules("resp.m5.elkseur")[0] == 403
    assert modules("pcf.m5.elkseur")[0] == 403
    assert modules("apc.bejaia")[0] == 404
    assert modules("sg.elkseur")[0] in (403, 404)

    # Bilan : dernier point de chaque module, point de la Protection civile, pas de retard juste après le déclenchement.
    bilan = client.get(f"/api/plans/{pid}/bilan", headers=auth(demo("apc.elkseur"))).json()
    assert [p["module_numero"] for p in bilan["derniers_points"]] == [1, 2]
    assert bilan["protection_civile"]["deces"] == 2
    assert bilan["phase"] == "urgence" and bilan["intervalle_minutes"] == 30 and bilan["retard_minutes"] == 0
    assert _envoyer(client, demo("resp.m1.elkseur"), pid, deces=3).status_code == 201
    bilan = client.get(f"/api/plans/{pid}/bilan", headers=auth(demo("pcf.m4.elkseur"))).json()
    assert bilan["protection_civile"]["deces"] == 3 and len(bilan["derniers_points"]) == 2
    # Le bilan complet n'est pas ouvert aux PCO.
    assert client.get(f"/api/plans/{pid}/bilan", headers=auth(demo("resp.m2.elkseur"))).status_code == 403


def test_rappel_au_pco_puis_retard_au_pcf(client, demo, db):
    pid = _plan(client, demo)
    service = PointSituationService(db)
    t0 = _aware(db.get(Plan, pid).declenche_le)
    pco, pcf = demo("resp.m1.elkseur"), demo("pcf.elkseur")

    assert service.rappeler(now=t0 + timedelta(minutes=20)) == []
    # Un intervalle (30 min) sans point depuis le déclenchement : rappel au PCO de la Protection civile.
    assert service.rappeler(now=t0 + timedelta(minutes=31)) == [(pid, "rappel")]
    rappels = _notifs(client, pco, "RAPPEL_POINT_SITUATION")
    assert len(rappels) == 1 and "depuis le déclenchement" in rappels[0]["message"]
    # Pas un second rappel dans le même intervalle.
    assert service.rappeler(now=t0 + timedelta(minutes=45)) == []
    # Deux intervalles : nouveau rappel et retard signalé au PCF de la Protection civile.
    assert sorted(service.rappeler(now=t0 + timedelta(minutes=61))) == [(pid, "rappel"), (pid, "retard")]
    retards = _notifs(client, pcf, "RETARD_POINT_SITUATION")
    assert len(retards) == 1 and "30 min" in retards[0]["message"]
    # Le retard n'est signalé qu'une fois tant qu'aucun point n'arrive ; le rappel continue à chaque intervalle.
    assert service.rappeler(now=t0 + timedelta(minutes=95)) == [(pid, "rappel")]

    # Le PCO rend compte (point daté de t0 + 100 min) : plus rien pendant un intervalle.
    point_id = _envoyer(client, pco, pid).json()["id"]
    db.expire_all()
    point = db.get(PointSituation, point_id)
    point.cree_le = t0 + timedelta(minutes=100)
    db.commit()
    assert service.rappeler(now=t0 + timedelta(minutes=110)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=131)) == [(pid, "rappel")]
    assert "depuis son dernier point" in _notifs(client, pco, "RAPPEL_POINT_SITUATION")[0]["message"]
    # Nouveau retard après deux intervalles sans point : le PCF est de nouveau prévenu.
    assert service.rappeler(now=t0 + timedelta(minutes=161)) == [(pid, "rappel"), (pid, "retard")]
    assert len(_notifs(client, pcf, "RETARD_POINT_SITUATION")) == 2
    # Retard visible dans le bilan : 61 min écoulées depuis le dernier point, intervalle de 30 min.
    bilan = service.bilan(pid, db.get(Plan, pid).declenche_par, now=t0 + timedelta(minutes=161))
    assert bilan["retard_minutes"] == 31


def test_en_releve_chaque_module_rend_compte_au_delai_du_releve(client, demo, db):
    """L1 (11/12) : en relèvement, la Protection civile est libérée (feux de forêt) ; chaque module mobilisé rend
    compte lui-même au délai du relèvement (120 min par défaut). Rien après la levée."""
    pid = _plan(client, demo)
    service = PointSituationService(db)
    t0 = _aware(db.get(Plan, pid).declenche_le)
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(demo("apc.elkseur")),
                       json={"phase": "rehabilitation"}).status_code == 200
    bilan = client.get(f"/api/plans/{pid}/bilan", headers=auth(demo("apc.elkseur"))).json()
    assert bilan["retard_minutes"] is None and bilan["regime"] == "releve" and bilan["intervalle_minutes"] == 120
    # Module 1 libéré au relèvement (feux de forêt) : son PCO n'envoie plus de point, mais relit les siens.
    assert _envoyer(client, demo("resp.m1.elkseur"), pid).status_code == 403
    assert client.get(f"/api/plans/{pid}/points-situation", headers=auth(demo("resp.m1.elkseur"))).status_code == 200
    # Un module mobilisé pour le relèvement rend compte.
    assert _envoyer(client, demo("resp.m4.elkseur"), pid).status_code == 201
    # Moins de 120 min : aucun rappel (le délai de l'urgence, 30 min, ne compte plus).
    assert service.rappeler(now=t0 + timedelta(minutes=100)) == []
    # Au-delà de 120 min : rappel au PCO de chaque module mobilisé (jamais à la Protection civile, libérée).
    rappels = service.rappeler(now=t0 + timedelta(minutes=125))
    assert rappels and all(quoi == "rappel" for _, quoi in rappels)
    assert _notifs(client, demo("resp.m1.elkseur"), "RAPPEL_POINT_SITUATION") == []
    assert "depuis son dernier point" in _notifs(client, demo("resp.m4.elkseur"), "RAPPEL_POINT_SITUATION")[0]["message"]
    message = _notifs(client, demo("resp.m7.elkseur"), "RAPPEL_POINT_SITUATION")[0]["message"]
    assert "depuis sa mobilisation" in message and "120 min en relèvement" in message
    # Deux délais sans point : le PCF du module est prévenu du retard.
    assert any(quoi == "retard" for _, quoi in service.rappeler(now=t0 + timedelta(minutes=245)))
    assert _notifs(client, demo("pcf.m7.elkseur"), "RETARD_POINT_SITUATION")
    # Plan levé : plus de rappel ni de point de situation.
    db.expire_all()
    db.get(Plan, pid).etat = "leve"
    db.commit()
    assert service.rappeler(now=t0 + timedelta(minutes=900)) == []
    assert _envoyer(client, demo("resp.m4.elkseur"), pid).status_code == 409


def test_intervalle_reglable_par_l_administrateur(client, demo, db, admin_token):
    assert client.get("/api/admin/parametres", headers=auth(admin_token)).json()["point_situation_minutes"] == 30
    assert client.patch("/api/admin/parametres", headers=auth(admin_token),
                        json={"point_situation_minutes": 2}).status_code == 422
    res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"point_situation_minutes": 10})
    assert res.status_code == 200 and res.json()["point_situation_minutes"] == 10
    # Le délai de relance des demandes n'a pas bougé.
    assert res.json()["delai_relance_minutes"] == 15
    pid = _plan(client, demo)
    t0 = _aware(db.get(Plan, pid).declenche_le)
    db.expire_all()
    assert PointSituationService(db).rappeler(now=t0 + timedelta(minutes=11)) == [(pid, "rappel")]
    assert "toutes les 10 min" in _notifs(client, demo("resp.m1.elkseur"), "RAPPEL_POINT_SITUATION")[0]["message"]


def test_exercice_marque_les_notifications(client, demo, db):
    pid = _plan(client, demo, exercice=True)
    assert _envoyer(client, demo("resp.m2.elkseur"), pid).status_code == 201
    assert _notifs(client, demo("pcf.m2.elkseur"), "POINT_SITUATION")[0]["message"].startswith("[EXERCICE] ")
    t0 = _aware(db.get(Plan, pid).declenche_le)
    assert PointSituationService(db).rappeler(now=t0 + timedelta(minutes=31)) == [(pid, "rappel")]
    assert _notifs(client, demo("resp.m1.elkseur"), "RAPPEL_POINT_SITUATION")[0]["message"].startswith("[EXERCICE] ")


def test_le_pco_de_la_wilaya_lit_un_plan_communal_sans_y_rendre_compte(client, demo, db):
    """Commune C (test) : aucun PCO de la Protection civile. Celui de la wilaya lit le plan communal mais n'y envoie
    pas de point : il ne reçoit pas le rappel, et un rappel qui n'atteint personne n'est pas compté."""
    _pco_secours_wilaya(db)
    pid = _plan(client, demo, apc="apc.c")
    pco_wilaya = demo("resp.m1.wilaya")
    service = PointSituationService(db)
    t0 = _aware(db.get(Plan, pid).declenche_le)

    assert service.pco_secours(db.get(Plan, pid)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=31)) == []
    assert _notifs(client, pco_wilaya, "RAPPEL_POINT_SITUATION") == []
    assert db.get(Plan, pid).point_rappel_le is None and _journal(db, pid) == []
    # Il peut lire le plan : refus explicite (403), pas « plan introuvable ».
    res = _envoyer(client, pco_wilaya, pid)
    assert res.status_code == 403 and "PCO du territoire du plan" in res.json()["detail"]
    assert client.get(f"/api/plans/{pid}/points-situation", headers=auth(pco_wilaya)).json() == []
    # Un PCO hors de portée (autre commune) garde le 404.
    assert _envoyer(client, demo("resp.m1.a"), pid).status_code == 404


def test_plan_de_wilaya_sans_pco_de_la_protection_civile(client, demo, db):
    """Plan de wilaya, aucun suppléant de la Protection civile au niveau de la wilaya : le directeur dirige le PCO
    (décret 19-59, art. 31), il reçoit donc le rappel. Sans lui non plus, le rappel n'est ni compté ni journalisé ; le
    retard, lui, arrive à l'autorité du plan."""
    pid = _plan(client, demo, apc="wali")
    service = PointSituationService(db)
    t0 = _aware(db.get(Plan, pid).declenche_le)

    pcf = db.scalar(select(User).where(User.email == "directeur.m1@cadm.dz"))
    pcf.actif = False
    db.commit()
    assert service.rappeler(now=t0 + timedelta(minutes=31)) == []
    assert db.get(Plan, pid).point_rappel_le is None and _journal(db, pid) == []
    pcf.actif = True
    db.commit()
    assert service.rappeler(now=t0 + timedelta(minutes=32)) == [(pid, "rappel")]
    assert len(_notifs(client, demo("directeur.m1"), "RAPPEL_POINT_SITUATION")) == 1
    # Deux intervalles, le directeur désactivé : plus personne ne reçoit de rappel, mais le wali apprend le retard.
    pcf.actif = False
    db.commit()
    assert service.rappeler(now=t0 + timedelta(minutes=63)) == [(pid, "retard")]
    assert _journal(db, pid) == ["POINT_SITUATION_RAPPEL", "POINT_SITUATION_RETARD"]
    assert len(_notifs(client, demo("wali"), "RETARD_POINT_SITUATION")) == 1


def test_plan_de_wilaya_les_points_communaux_ne_remplacent_pas_celui_de_la_wilaya(client, demo, db):
    """Plan de wilaya : le rappel, le retard et le point de la Protection civile du bilan suivent le PCO de la
    Protection civile de la wilaya, qui dirige le PCO du plan et rend compte au PCF (décret 19-59, art. 31 et 32).
    Les points des PCO communaux de la Protection civile restent dans les derniers points du bilan."""
    _pco_secours_wilaya(db)
    pid = _plan(client, demo, apc="wali")
    service = PointSituationService(db)
    t0 = _aware(db.get(Plan, pid).declenche_le)
    wali = db.get(Plan, pid).declenche_par

    # Le PCO de la Protection civile d'El Kseur rend compte à t0 + 20 min.
    res = _envoyer(client, demo("resp.m1.elkseur"), pid)
    assert res.status_code == 201, res.text
    db.expire_all()
    db.get(PointSituation, res.json()["id"]).cree_le = t0 + timedelta(minutes=20)
    db.commit()

    # t0 + 31 : la wilaya n'a rien envoyé depuis le déclenchement, son PCO reçoit le rappel malgré le point communal.
    assert service.rappeler(now=t0 + timedelta(minutes=31)) == [(pid, "rappel")]
    rappels = _notifs(client, demo("resp.m1.wilaya"), "RAPPEL_POINT_SITUATION")
    assert len(rappels) == 1 and "depuis le déclenchement" in rappels[0]["message"]
    assert _notifs(client, demo("resp.m1.elkseur"), "RAPPEL_POINT_SITUATION") == []
    bilan = service.bilan(pid, wali, now=t0 + timedelta(minutes=31))
    assert bilan["protection_civile"] is None and bilan["retard_minutes"] == 1
    assert [(p.module.numero, p.territoire.nom) for p in bilan["derniers_points"]] == [(1, "El Kseur")]
    # Deux intervalles sans point de la wilaya : retard signalé au PCF de la Protection civile de la wilaya.
    assert sorted(service.rappeler(now=t0 + timedelta(minutes=61))) == [(pid, "rappel"), (pid, "retard")]
    assert len(_notifs(client, demo("directeur.m1"), "RETARD_POINT_SITUATION")) == 1

    # Le PCO de la wilaya rend compte : le bilan retient son point, et plus de rappel pendant un intervalle.
    res = _envoyer(client, demo("resp.m1.wilaya"), pid, deces=4)
    assert res.status_code == 201, res.text
    db.expire_all()
    db.get(PointSituation, res.json()["id"]).cree_le = t0 + timedelta(minutes=70)
    db.commit()
    assert service.rappeler(now=t0 + timedelta(minutes=95)) == []
    bilan = service.bilan(pid, db.get(Plan, pid).declenche_par, now=t0 + timedelta(minutes=95))
    assert bilan["protection_civile"].deces == 4 and bilan["retard_minutes"] == 0
    assert {p.territoire.nom for p in bilan["derniers_points"]} == {"El Kseur", WILAYA[1]}


def test_point_enregistre_pendant_le_signalement_du_retard(client, demo, db):
    """Course entre la tâche et un envoi : le point est daté d'une seconde avant le signalement du retard, mais
    enregistré après. Deux intervalles sans point après lui : le retard est de nouveau signalé."""
    pid = _plan(client, demo)
    service = PointSituationService(db)
    t0 = _aware(db.get(Plan, pid).declenche_le)
    signalement = t0 + timedelta(minutes=61)
    assert sorted(service.rappeler(now=signalement)) == [(pid, "rappel"), (pid, "retard")]
    # Le plan garde le début de la période sans point (ici le déclenchement), pas l'heure du signalement.
    assert _aware(db.get(Plan, pid).point_retard_le) == t0

    point_id = _envoyer(client, demo("resp.m1.elkseur"), pid).json()["id"]
    db.expire_all()
    db.get(PointSituation, point_id).cree_le = signalement - timedelta(seconds=1)
    db.commit()
    assert service.rappeler(now=signalement + timedelta(minutes=30)) == [(pid, "rappel")]
    assert sorted(service.rappeler(now=signalement + timedelta(minutes=61))) == [(pid, "rappel"), (pid, "retard")]
    assert len(_notifs(client, demo("pcf.elkseur"), "RETARD_POINT_SITUATION")) == 2
    assert _aware(db.get(Plan, pid).point_retard_le) == signalement - timedelta(seconds=1)


def test_la_remise_a_zero_de_la_demo_vide_les_points_de_situation():
    """scripts/vider_activite.py : les points de situation sont vidés, avant les plans qu'ils référencent."""
    script = Path(__file__).resolve().parents[1] / "scripts" / "vider_activite.py"
    activite = runpy.run_path(str(script))["ACTIVITE"]
    assert activite.index("points_situation") < activite.index("plans")
    # Aucune table de la liste n'est vidée après une table de la liste qu'elle référence (enfant, puis parent).
    tables = Base.metadata.tables
    for rang, nom in enumerate(activite):
        for fk in tables[nom].foreign_keys if nom in tables else ():
            cible = fk.column.table.name
            assert cible == nom or cible not in activite or rang < activite.index(cible), (nom, cible)


# ---------------------------------------------------------------------- moyens engagés et besoins structurés


def _options(client, token, pid):
    res = client.get(f"/api/plans/{pid}/points-situation/options", headers=auth(token))
    assert res.status_code == 200, res.text
    return res.json()


def _moyen(options, debut):
    return next(m for m in options["moyens"] if m["designation"].startswith(debut))


def test_options_du_formulaire(client, demo):
    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    options = _options(client, pco, pid)
    assert options["type_code"] == "C4"
    # Moyens recensés du module 1 à El Kseur seulement (pas ceux d'une autre commune ni d'un autre module), avec leur
    # état : le VSAV n° 2 est indisponible.
    designations = [m["designation"] for m in options["moyens"]]
    assert "Motopompe" in designations and "Ambulance médicalisée" not in designations
    assert all(m["commune"] == "El Kseur" for m in options["moyens"])
    assert _moyen(options, "Ambulance de secours (VSAV) n° 2")["etat"] == "indisponible"
    # Autres modules : le sien n'y est pas ; les mobilisés d'abord ; missions prédéfinies du type (C4) puis générales.
    numeros = [m["numero"] for m in options["modules"]]
    assert 1 not in numeros and sorted(numeros) == list(range(2, 14))
    mobilises = [m["numero"] for m in options["modules"] if m["mobilise"]]
    assert numeros[:len(mobilises)] == mobilises and 5 not in mobilises
    m3 = next(m for m in options["modules"] if m["numero"] == 3)
    assert [s["code"] for s in m3["missions"]][:2] == ["M3-C4-041", "M3-X-001"]
    # Module sans moyen recensé (module 4) : liste vide, l'écran propose seulement la précision dictée.
    assert _options(client, demo("resp.m4.elkseur"), pid)["moyens"] == []
    # Même droits que l'envoi : PCF, module non mobilisé, autre commune.
    url = f"/api/plans/{pid}/points-situation/options"
    assert client.get(url, headers=auth(demo("pcf.m2.elkseur"))).status_code == 403
    assert client.get(url, headers=auth(demo("resp.m5.elkseur"))).status_code == 403
    assert client.get(url, headers=auth(demo("resp.m1.bejaia"))).status_code == 404


def test_point_structure_moyens_et_besoins(client, demo, db):
    from app.modules.moyens.models import Moyen

    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    options = _options(client, pco, pid)
    motopompe, ccf = _moyen(options, "Motopompe"), _moyen(options, "Camion-citerne feux de forêts (CCF) n° 1")
    db.get(Moyen, motopompe["id"]).quantite = 4
    db.commit()
    point = {**POINT, "moyens": [{"moyen_id": ccf["id"], "quantite": 1}, {"moyen_id": motopompe["id"], "quantite": 3}],
             "besoins_modules": [
                 {"module_numero": 8, "missions": ["M8-C4-041", "M8-X-001"], "precision": ""},
                 {"module_numero": 13, "missions": [], "precision": "Évaluer les maisons touchées."},
             ]}
    res = client.post(f"/api/plans/{pid}/points-situation", headers=auth(pco), json=point)
    assert res.status_code == 201, res.text
    out = res.json()
    assert [(m["libelle"], m["quantite"], m["moyen_id"]) for m in out["moyens"]] == [
        ("Camion-citerne feux de forêts (CCF) n° 1", 1, ccf["id"]), ("Motopompe", 3, motopompe["id"])]
    assert [(b["module_numero"], [m["code"] for m in b["missions"]], b["precision"]) for b in out["besoins_modules"]] == [
        (8, ["M8-C4-041", "M8-X-001"], ""), (13, [], "Évaluer les maisons touchées.")]
    # L'inventaire n'est pas modifié par le point.
    db.expire_all()
    assert db.get(Moyen, motopompe["id"]).etat == "disponible"
    # Le PCF reçoit les moyens et les besoins (missions choisies), sans les précisions dictées.
    note = _notifs(client, demo("pcf.elkseur"), "POINT_SITUATION")[0]["message"]
    assert "Moyens engagés : 1 × Camion-citerne feux de forêts (CCF) n° 1, 3 × Motopompe." in note
    assert "module 8 (Ouvrez une piste ou une tranchée coupe-feu ; Envoyez un engin pour dégager la route)" in note
    assert "module 13 (voir la précision)" in note and "Évaluer les maisons" not in note
    # Bilan, liste des points : version structurée.
    bilan = client.get(f"/api/plans/{pid}/bilan", headers=auth(demo("apc.elkseur"))).json()
    assert [b["module_numero"] for b in bilan["protection_civile"]["besoins_modules"]] == [8, 13]
    liste = client.get(f"/api/plans/{pid}/points-situation", headers=auth(demo("pcf.m2.elkseur"))).json()
    assert len(liste[0]["moyens"]) == 2
    # Main courante : moyens et missions choisies, jamais la précision dictée.
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo("apc.elkseur")),
                    params={"categorie": "point_situation"}).json()
    libelle = mc["entrees"][0]["libelle"]
    assert "3 × Motopompe" in libelle and "Ouvrez une piste ou une tranchée coupe-feu" in libelle
    assert "Évaluer les maisons" not in str(mc) and "Engagés depuis 14 h." not in str(mc)


def test_validation_des_moyens_et_des_besoins(client, demo, db):
    from app.modules.moyens.models import Moyen

    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    moyens = _options(client, pco, pid)
    motopompe = _moyen(moyens, "Motopompe")
    vsav2 = _moyen(moyens, "Ambulance de secours (VSAV) n° 2")
    autre_module = db.scalar(select(Moyen).where(Moyen.designation == "Ambulance médicalisée",
                                                 Moyen.commune == "El Kseur"))
    autre_commune = db.scalar(select(Moyen).where(Moyen.designation == "Motopompe", Moyen.commune != "El Kseur"))
    assert autre_module is not None and autre_commune is not None

    def envoyer(**valeurs):
        return _envoyer(client, pco, pid, **valeurs)

    def moyen(moyen_id, quantite=1):
        return {"moyens": [{"moyen_id": moyen_id, "quantite": quantite}]}

    # Moyens : d'un autre module, d'une autre commune, inconnu, indisponible, en double, quantité hors bornes.
    assert envoyer(**moyen(autre_module.id)).status_code == 422
    assert envoyer(**moyen(autre_commune.id)).status_code == 422
    assert envoyer(**moyen(999999)).status_code == 422
    assert envoyer(**moyen(vsav2["id"])).status_code == 422
    assert envoyer(moyens=[{"moyen_id": motopompe["id"], "quantite": 1}] * 2).status_code == 422
    assert envoyer(**moyen(motopompe["id"], 0)).status_code == 422
    assert envoyer(**moyen(motopompe["id"], 2)).status_code == 422  # 1 seule recensée
    assert envoyer(**moyen(motopompe["id"], 1)).status_code == 201

    def besoin(**b):
        return {"besoins_modules": [{"module_numero": 3, "missions": [], "precision": "", **b}]}

    # Besoins : son propre module, module inexistant, mission d'un autre module ou d'un autre type de catastrophe,
    # mission inventée, mission en double, module visé deux fois, ni mission ni précision.
    assert envoyer(**besoin(module_numero=1, precision="Renfort.")).status_code == 422
    assert envoyer(**besoin(module_numero=99, precision="Renfort.")).status_code == 422
    assert envoyer(**besoin(missions=["M8-X-001"])).status_code == 422
    assert envoyer(**besoin(missions=["M3-C1-011"])).status_code == 422
    assert envoyer(**besoin(missions=["M3-X-999"])).status_code == 422
    assert envoyer(**besoin(missions=["M3-X-001", "M3-X-001"])).status_code == 422
    assert envoyer(besoins_modules=[BESOIN_M3, BESOIN_M3]).status_code == 422
    assert envoyer(**besoin()).status_code == 422
    assert envoyer(**besoin(precision="x" * 501)).status_code == 422
    # Module visé sans phrase prédéfinie (module 1, demandé par le module 2) : la précision dictée suffit.
    res = _envoyer(client, demo("resp.m2.elkseur"), pid,
                   besoins_modules=[{"module_numero": 1, "missions": [], "precision": "Un camion-citerne."}])
    assert res.status_code == 201, res.text
    assert res.json()["besoins_modules"][0]["module_numero"] == 1


def test_un_point_ancien_reste_lisible(client, demo, db):
    """Point enregistré avant la version structurée : textes libres en lecture, listes vides."""
    pid = _plan(client, demo)
    point_id = _envoyer(client, demo("resp.m2.elkseur"), pid, besoins_modules=[], precision_moyens="").json()["id"]
    db.expire_all()
    point = db.get(PointSituation, point_id)
    point.moyens_engages, point.besoins = "Deux véhicules de patrouille.", "Deux ambulances."
    db.commit()
    lu = client.get(f"/api/plans/{pid}/points-situation", headers=auth(demo("apc.elkseur"))).json()[0]
    assert (lu["moyens_engages"], lu["besoins"], lu["moyens"], lu["besoins_modules"]) == (
        "Deux véhicules de patrouille.", "Deux ambulances.", [], [])
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo("apc.elkseur")),
                    params={"categorie": "point_situation"}).json()
    assert mc["entrees"][0]["libelle"].endswith("Besoins signalés.") and "Deux ambulances" not in str(mc)


def test_la_remise_a_zero_vide_les_moyens_et_besoins_des_points():
    script = Path(__file__).resolve().parents[1] / "scripts" / "vider_activite.py"
    activite = runpy.run_path(str(script))["ACTIVITE"]
    for table in ("point_situation_moyens", "point_situation_besoins"):
        assert activite.index(table) < activite.index("points_situation")
    # L'inventaire des moyens est gardé.
    assert "moyens" not in activite
