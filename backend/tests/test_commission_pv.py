"""OC-12 C1 (D27, EQ02-379) : réunions de la commission et PV qui bloque la soumission du plan ORSEC.

Le SG convoque (date, lieu, ordre du jour en points prédéfinis et précision dictée) ; chaque module du plan reçoit une
convocation et son directeur une notification ; le directeur accuse réception, pointe « Je suis présent » (de 30
minutes avant l'heure jusqu'à la clôture) et, présent, dépose ses remarques ; le SG rédige le texte du PV et le clôt.
Aucune position « d'accord / pas d'accord ». Le plan n'est pas soumis sans PV clos et frais. Base : décret 19-59,
art. 8 (commission présidée par le SG, secrétariat de la Protection civile) ; le reste est un choix de l'application."""

import runpy
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core import database
from app.core.database import Base
from app.core.exceptions import BusinessRuleError, ConflictError
from app.modules.auth.models import User
from app.modules.designations import horloge
from app.modules.designations.horloge import ALGERIE
from app.modules.journal.models import Journal
from app.modules.redaction.commission import CommissionService
from app.modules.redaction.models import ConvocationCommission, PlanOrsec, RemarqueCommission, ReunionCommission
from tests.conftest import auth
from tests.plan_orsec_l5 import rendre_pret
from tests.test_sprint3 import _remplir

LIEU = "Salle des délibérations de l'APC"
TEXTE_PV = "La commission a examiné le projet de plan ; les remarques des modules seront intégrées aux fiches."


def _events(client, token) -> list[dict]:
    return client.get("/api/notifications", headers=auth(token)).json()


def _plan(client, demo) -> dict:
    """Version 2 du plan d'El Kseur, en rédaction (jeu d'essai des tests)."""
    plans = client.get("/api/plans-orsec", headers=auth(demo("sg.elkseur"))).json()
    return next(p for p in plans if p["etat"] == "en_redaction")


def _base(plan_id: int) -> str:
    return f"/api/plans-orsec/{plan_id}/commission"


def _url(plan_id: int, rid: int, action: str = "") -> str:
    return f"{_base(plan_id)}/reunions/{rid}" + (f"/{action}" if action else "")


def _convoquer(client, demo, plan_id: int, **extra):
    corps = {"date_reunion": datetime.now(UTC).isoformat(), "lieu": LIEU, "points": ["examen_projet", "examen_fiches"]}
    corps.update(extra)
    return client.post(f"{_base(plan_id)}/reunions", headers=auth(demo("sg.elkseur")), json=corps)


def _post(client, demo, qui: str, url: str, json: dict | None = None):
    return client.post(url, headers=auth(demo(qui)), json=json or {})


def _tous_presents(rid: int, sauf: tuple[int, ...] = ()) -> None:
    """Retour du test du 06/12 : le PV ne se clôt que si tous les modules ont pointé. Les modules qui n'ont pas encore
    pointé sont marqués présents (sauf `sauf`, numéros de modules)."""
    with database.new_session() as db:
        for c in db.scalars(select(ConvocationCommission).where(ConvocationCommission.reunion_id == rid)):
            if c.present_le is None and c.module.numero not in sauf:
                c.present_le = datetime.now(UTC)
        db.commit()


def _cloturer(client, demo, plan_id: int, rid: int, texte: str | None = TEXTE_PV, tous: bool = True):
    if tous:
        _tous_presents(rid)
    return _post(client, demo, "sg.elkseur", _url(plan_id, rid, "cloturer"), {"texte_pv": texte})


def _fiche_id(plan: dict, numero: int) -> int:
    return next(f["id"] for f in plan["fiches"] if f["module_numero"] == numero)


def _compte(session, nom: str) -> User:
    return session.scalar(select(User).where(User.email == f"{nom}@cadm.dz"))


def _convocation(reunion: dict, numero: int) -> dict:
    return next(c for c in reunion["convocations"] if c["module_numero"] == numero)


def _fiches_validees(db, plan_id: int, remise: int | None = None) -> None:
    """Fiches complètes et validées (contrôles satisfaits) ; celle du module `remise` reste à valider par le SG."""
    for fiche in db.get(PlanOrsec, plan_id).fiches:
        if fiche.etat != "validee":
            _remplir(db, fiche, "remise" if fiche.module.numero == remise else "validee")
    db.commit()


def _tenir(client, demo, plan_id: int) -> int:
    """Convoque la commission (à l'instant présent) et clôt son PV par les routes ; renvoie l'identifiant de la réunion."""
    rid = _convoquer(client, demo, plan_id).json()["id"]
    clos = _cloturer(client, demo, plan_id, rid)
    assert clos.status_code == 200, clos.text
    return rid


def _soumettre(client, demo, plan_id: int):
    rendre_pret(plan_id)
    return client.post(f"/api/plans-orsec/{plan_id}/soumettre", headers=auth(demo("sg.elkseur")))


# ---------------------------------------------------------------------- 1. convocation


def test_only_the_sg_convenes_with_predefined_points_and_every_module_is_convened(client, demo, db):
    plan = _plan(client, demo)
    url = f"{_base(plan['id'])}/reunions"
    corps = {"date_reunion": datetime.now(UTC).isoformat(), "lieu": LIEU, "points": ["examen_projet"]}
    # Ni un directeur, ni l'autorité ; le SG d'un autre territoire ne voit même pas le plan.
    assert client.post(url, headers=auth(demo("pcf.m3.elkseur")), json=corps).status_code == 403
    assert client.post(url, headers=auth(demo("apc.elkseur")), json=corps).status_code == 403
    assert client.post(url, headers=auth(demo("sg.bejaia")), json=corps).status_code == 404
    # Entrées validées : lieu, points prédéfinis (au moins un, connus), précision exigée pour « autre », date.
    assert _convoquer(client, demo, plan["id"], lieu="").status_code == 422
    assert _convoquer(client, demo, plan["id"], points=[]).status_code == 422
    assert _convoquer(client, demo, plan["id"], points=["vote_du_plan"]).status_code == 422
    assert _convoquer(client, demo, plan["id"], points=["autre"]).status_code == 400
    assert _convoquer(client, demo, plan["id"], precision="x" * 1001).status_code == 422
    assert _convoquer(client, demo, plan["id"], date_reunion="pas une date").status_code == 422
    passee = _convoquer(client, demo, plan["id"], date_reunion=(datetime.now(UTC) - timedelta(days=2)).isoformat())
    assert passee.status_code == 422 and "passé" in passee.json()["detail"]
    assert _convoquer(client, demo, plan["id"], date_reunion=(datetime.now(UTC) + timedelta(days=400)).isoformat()).status_code == 422

    demain = datetime.now(UTC) + timedelta(days=1)
    res = _convoquer(client, demo, plan["id"], date_reunion=demain.isoformat(), points=["autre", "examen_projet", "autre"],
                     precision="Désignation des agents de liaison.")
    assert res.status_code == 201, res.text
    reunion = res.json()
    # Points rangés dans l'ordre de la liste, sans doublon ; texte complet de l'ordre du jour.
    assert reunion["points_odj"] == ["examen_projet", "autre"] and reunion["precision_odj"] == "Désignation des agents de liaison."
    assert reunion["ordre_du_jour"] == "Examen du projet de plan ORSEC ; Autre point. Désignation des agents de liaison."
    assert reunion["etat"] == "convoquee" and reunion["numero"] == 1
    # Une convocation par module du plan (13), chacune adressée à son directeur désigné ; personne n'a encore lu.
    assert [c["module_numero"] for c in reunion["convocations"]] == list(range(1, 14))
    assert all(c["convoque"] and c["directeur"] and c["lue_le"] is None and c["present_le"] is None for c in reunion["convocations"])
    assert reunion["presents"] == 0 and reunion["remarques"] == []
    assert db.query(ConvocationCommission).filter(ConvocationCommission.reunion_id == reunion["id"]).count() == 13
    # Réunion de demain : ni pointage ni clôture aujourd'hui.
    assert reunion["peut_cloturer"] is False and reunion["pointage_ouvert"] is False
    assert _datetime(reunion["pointage_des"]) == _datetime(reunion["date_reunion"]) - timedelta(minutes=30)
    refus = _cloturer(client, demo, plan["id"], reunion["id"])
    assert refus.status_code == 422 and "pas encore eu lieu" in refus.json()["detail"]
    # Chaque directeur désigné du territoire est prévenu : date, lieu, ordre du jour, heure d'ouverture du pointage.
    for qui in ("pcf.elkseur", "pcf.m7.elkseur", "pcf.m13.elkseur"):
        notifs = [n for n in _events(client, demo(qui)) if n["evenement"] == "COMMISSION_CONVOQUEE"]
        assert notifs, qui
        message = notifs[0]["message"]
        assert LIEU in message and "Examen du projet de plan ORSEC" in message and "Je suis présent" in message
        assert demain.astimezone(ALGERIE).strftime("%d/%m/%Y") in message
    for qui in ("pcf.m7.bejaia", "resp.m7.elkseur", "agent.m7.elkseur"):
        assert not any(n["evenement"] == "COMMISSION_CONVOQUEE" for n in _events(client, demo(qui))), qui
    # Une seule réunion ouverte à la fois ; l'action est au journal.
    assert _convoquer(client, demo, plan["id"]).status_code == 409
    assert db.scalar(select(Journal).where(Journal.action == "COMMISSION_CONVOQUEE", Journal.objet_id == reunion["id"])) is not None
    # Les choix prédéfinis sont donnés à l'écran : points de l'ordre du jour et fiches du plan.
    commission = client.get(_base(plan["id"]), headers=auth(demo("sg.elkseur"))).json()
    assert [p["code"] for p in commission["points_odj"]][0] == "examen_projet" and "autre" in [p["code"] for p in commission["points_odj"]]
    assert [f["module_numero"] for f in commission["fiches"]] == list(range(1, 14))


def _datetime(texte: str) -> datetime:
    """Horodatage rendu par l'API (UTC, parfois sans fuseau sous SQLite)."""
    moment = datetime.fromisoformat(texte)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def test_no_route_speaks_of_positions_any_more(client, demo):
    """Aucun texte ne prévoit de vote « d'accord / pas d'accord » : les routes de position et de décision n'existent plus."""
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    res = client.put(_url(plan["id"], rid, "position"), headers=auth(demo("pcf.m5.elkseur")), json={"avis": "accord"})
    assert res.status_code in (404, 405)
    lu = client.get(_url(plan["id"], rid), headers=auth(demo("sg.elkseur"))).json()
    assert not any(cle in lu for cle in ("positions", "desaccords_non_tranches", "peut_trancher", "ma_position"))
    assert not any(cle in lu["pv"] for cle in ("positions", "decisions", "sans_position"))


# ---------------------------------------------------------------------- 1 bis. accusé de lecture


def test_the_director_acknowledges_the_convocation_and_the_sg_sees_it(client, demo, db):
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"], date_reunion=(datetime.now(UTC) + timedelta(days=1)).isoformat()).json()["id"]
    url = _url(plan["id"], rid, "lecture")
    # Seul le directeur désigné d'un module du territoire ; le directeur d'une autre commune ne voit pas le plan.
    for qui in ("sg.elkseur", "resp.m7.elkseur", "agent.m7.elkseur", "apc.elkseur"):
        assert _post(client, demo, qui, url).status_code == 403, qui
    assert _post(client, demo, "pcf.m7.bejaia", url).status_code == 404
    avant = client.get(_url(plan["id"], rid), headers=auth(demo("pcf.m7.elkseur"))).json()
    assert avant["peut_accuser_lecture"] is True and avant["ma_convocation_lue"] is False
    res = _post(client, demo, "pcf.m7.elkseur", url)
    assert res.status_code == 200, res.text
    assert res.json()["ma_convocation_lue"] is True and res.json()["peut_accuser_lecture"] is False
    lue_le = _convocation(res.json(), 7)["lue_le"]
    # Une deuxième lecture ne change rien.
    assert _convocation(_post(client, demo, "pcf.m7.elkseur", url).json(), 7)["lue_le"] == lue_le
    sg = client.get(_url(plan["id"], rid), headers=auth(demo("sg.elkseur"))).json()
    assert _convocation(sg, 7)["lue_le"] is not None and _convocation(sg, 5)["lue_le"] is None
    assert db.query(Journal).filter(Journal.action == "COMMISSION_CONVOCATION_LUE", Journal.objet_id == rid).count() == 1


# ---------------------------------------------------------------------- 2. pointage


def test_check_in_opens_thirty_minutes_before_the_meeting(client, demo, db, monkeypatch):
    plan = _plan(client, demo)
    quinze_heures = datetime.combine(datetime.now(ALGERIE).date(), time(15, 0), tzinfo=ALGERIE).astimezone(UTC)
    instant = {"t": quinze_heures - timedelta(hours=2)}
    monkeypatch.setattr(CommissionService, "maintenant", lambda self: instant["t"])
    rid = _convoquer(client, demo, plan["id"], date_reunion=quinze_heures.isoformat()).json()["id"]
    url = _url(plan["id"], rid, "presence")
    # 13 h, puis 14 h 29 : trop tôt.
    for avant in (timedelta(hours=2), timedelta(minutes=31)):
        instant["t"] = quinze_heures - avant
        lu = client.get(_url(plan["id"], rid), headers=auth(demo("pcf.m7.elkseur"))).json()
        assert lu["peut_pointer"] is False and lu["pointage_ouvert"] is False
        refus = _post(client, demo, "pcf.m7.elkseur", url)
        assert refus.status_code == 422 and "30 minutes avant" in refus.json()["detail"] and "14:30" in refus.json()["detail"]
    # 14 h 30 : le pointage ouvre ; le SG, un PCO et l'autorité ne pointent pas.
    instant["t"] = quinze_heures - timedelta(minutes=30)
    for qui in ("sg.elkseur", "resp.m7.elkseur", "apc.elkseur"):
        assert _post(client, demo, qui, url).status_code == 403, qui
    res = _post(client, demo, "pcf.m7.elkseur", url)
    assert res.status_code == 200, res.text
    moi = res.json()
    assert moi["je_suis_present"] is True and moi["peut_pointer"] is False and moi["peut_remarquer"] is True
    # Le pointage vaut accusé de lecture ; une deuxième fois, rien ne change.
    assert _convocation(moi, 7)["present_le"] and _convocation(moi, 7)["lue_le"]
    assert _convocation(_post(client, demo, "pcf.m7.elkseur", url).json(), 7)["present_le"] == _convocation(moi, 7)["present_le"]
    # Toujours possible après l'heure de la réunion, jusqu'à la clôture.
    instant["t"] = quinze_heures + timedelta(hours=1)
    assert _post(client, demo, "pcf.elkseur", url).status_code == 200
    sg = client.get(_url(plan["id"], rid), headers=auth(demo("sg.elkseur"))).json()
    assert sg["presents"] == 2
    assert [c["module_numero"] for c in sg["convocations"] if c["present_le"]] == [1, 7]
    assert db.query(Journal).filter(Journal.action == "COMMISSION_PRESENCE", Journal.objet_id == rid).count() == 2


# ---------------------------------------------------------------------- 3. remarques


def test_only_a_present_module_files_remarks_possibly_on_a_sheet(client, demo, db):
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    url = _url(plan["id"], rid, "remarques")
    remarque = {"texte": "Les sites d'hébergement provisoire ne sont pas encore recensés.", "fiche_id": _fiche_id(plan, 7)}
    # Module absent (pas pointé) : refusé.
    absent = _post(client, demo, "pcf.m5.elkseur", url, remarque)
    assert absent.status_code == 422 and "Je suis présent" in absent.json()["detail"]
    assert _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "presence")).status_code == 200
    # Entrées validées : texte (5 à 2 000 caractères), fiche du plan seulement.
    assert _post(client, demo, "pcf.m5.elkseur", url, {"texte": " non "}).status_code == 422
    assert _post(client, demo, "pcf.m5.elkseur", url, {"texte": "x" * 2001}).status_code == 422
    assert _post(client, demo, "pcf.m5.elkseur", url, {**remarque, "fiche_id": 999999}).status_code == 422
    autre_plan = next(p for p in client.get("/api/plans-orsec", headers=auth(demo("sg.elkseur"))).json() if p["id"] != plan["id"])
    fiche_autre = client.get(f"/api/plans-orsec/{autre_plan['id']}", headers=auth(demo("sg.elkseur"))).json()["fiches"][0]["id"]
    assert _post(client, demo, "pcf.m5.elkseur", url, {**remarque, "fiche_id": fiche_autre}).status_code == 422
    # Le SG et les autres comptes ne déposent pas de remarque.
    for qui in ("sg.elkseur", "resp.m5.elkseur", "apc.elkseur"):
        assert _post(client, demo, qui, url, remarque).status_code == 403, qui
    res = _post(client, demo, "pcf.m5.elkseur", url, remarque)
    assert res.status_code == 201, res.text
    res = _post(client, demo, "pcf.m5.elkseur", url, {"texte": "Prévoir un numéro de garde joignable la nuit."})
    assert res.status_code == 201
    remarques = res.json()["remarques"]
    assert [(r["module_numero"], r["fiche_module_numero"]) for r in remarques] == [(5, 7), (5, None)]
    assert all(r["peut_retirer"] and r["auteur"] for r in remarques)
    # Le SG les voit, sans pouvoir les retirer.
    sg = client.get(_url(plan["id"], rid), headers=auth(demo("sg.elkseur"))).json()
    assert len(sg["remarques"]) == 2 and not any(r["peut_retirer"] for r in sg["remarques"])
    assert db.query(Journal).filter(Journal.action == "COMMISSION_REMARQUE", Journal.objet_id == rid).count() == 2


def test_a_remark_is_withdrawn_only_by_its_module(client, demo, db):
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    for qui in ("pcf.m5.elkseur", "pcf.m7.elkseur"):
        _post(client, demo, qui, _url(plan["id"], rid, "presence"))
    res = _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "remarques"), {"texte": "Remarque à retirer ensuite."})
    remarque_id = res.json()["remarques"][0]["id"]
    url = _url(plan["id"], rid, f"remarques/{remarque_id}")
    assert client.delete(url, headers=auth(demo("pcf.m7.elkseur"))).status_code == 403
    assert client.delete(url, headers=auth(demo("sg.elkseur"))).status_code == 403
    assert client.delete(_url(plan["id"], rid, "remarques/999999"), headers=auth(demo("pcf.m5.elkseur"))).status_code == 404
    res = client.delete(url, headers=auth(demo("pcf.m5.elkseur")))
    assert res.status_code == 200 and res.json()["remarques"] == []
    assert db.get(RemarqueCommission, remarque_id) is None
    assert db.scalar(select(Journal).where(Journal.action == "COMMISSION_REMARQUE_RETIREE", Journal.objet_id == rid)) is not None


# ---------------------------------------------------------------------- 4. texte du PV et clôture


def test_the_secretariat_drafts_the_minutes_and_the_sg_closes_them(client, demo, db):
    """Art. 8 (OC-15) : le secrétariat (directeur du module 1, Protection civile) rédige le brouillon ; le SG le relit
    et clôt ; les autres directeurs ne le voient pas avant la clôture."""
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    sg = auth(demo("sg.elkseur"))
    secretariat = auth(demo("pcf.elkseur"))  # directeur du module 1 d'El Kseur
    _post(client, demo, "pcf.m7.elkseur", _url(plan["id"], rid, "lecture"))
    for qui in ("pcf.elkseur", "pcf.m5.elkseur"):
        assert _post(client, demo, qui, _url(plan["id"], rid, "presence")).status_code == 200
    _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "remarques"),
          {"texte": "Les sites d'hébergement provisoire ne sont pas encore recensés.", "fiche_id": _fiche_id(plan, 7)})
    _post(client, demo, "pcf.elkseur", _url(plan["id"], rid, "remarques"), {"texte": "Numéro de garde à compléter."})
    # Le brouillon : le secrétariat seulement (ni un autre directeur, ni le SG), 10 000 caractères au plus.
    brouillon = _url(plan["id"], rid, "texte-pv")
    assert client.put(brouillon, headers=auth(demo("pcf.m5.elkseur")), json={"texte": TEXTE_PV}).status_code == 403
    assert client.put(brouillon, headers=sg, json={"texte": TEXTE_PV}).status_code == 403
    assert client.put(brouillon, headers=secretariat, json={"texte": "x" * 10001}).status_code == 422
    lu = client.get(_url(plan["id"], rid), headers=secretariat).json()
    assert lu["est_secretaire"] is True and lu["peut_rediger_pv"] is True and lu["secretariat"].startswith("Protection civile")
    assert client.get(_url(plan["id"], rid), headers=sg).json()["peut_rediger_pv"] is False
    # Retour du test du 06/12 : tant qu'un module est absent, la clôture est refusée et le SG voit qui manque.
    refus = _cloturer(client, demo, plan["id"], rid, tous=False)
    assert refus.status_code == 422 and "module 2" in refus.json()["detail"], refus.text
    lu = client.get(_url(plan["id"], rid), headers=sg).json()
    assert lu["absents"] == [2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13] and lu["peut_cloturer"] is False
    assert lu["peut_reconvoquer"] is True
    # Sans texte (ou trop court), la clôture est refusée.
    refus = _cloturer(client, demo, plan["id"], rid, None)
    assert refus.status_code == 422 and "Texte du procès-verbal" in refus.json()["detail"]
    assert _cloturer(client, demo, plan["id"], rid, "Trop court.").status_code == 422
    res = client.put(brouillon, headers=secretariat, json={"texte": TEXTE_PV})
    assert res.status_code == 200 and res.json()["texte_pv"] == TEXTE_PV
    for qui in ("pcf.m5.elkseur", "pcf.m7.elkseur"):
        lu = client.get(_url(plan["id"], rid), headers=auth(demo(qui))).json()
        # Ni dans le champ du brouillon, ni dans le PV provisoire.
        assert lu["texte_pv"] is None and lu["pv"]["texte"] is None
        assert TEXTE_PV not in client.get(_base(plan["id"]), headers=auth(demo(qui))).text
    # Le SG relit le brouillon (champ et PV provisoire).
    assert client.get(_url(plan["id"], rid), headers=sg).json()["pv"]["texte"] == TEXTE_PV
    assert client.get(_url(plan["id"], rid), headers=sg).json()["texte_pv"] == TEXTE_PV
    # Clôture avec le brouillon enregistré ; un directeur ne clôt pas.
    assert _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "cloturer")).status_code == 403
    clos = client.post(_url(plan["id"], rid, "cloturer"), headers=sg)
    assert clos.status_code == 200, clos.text
    pv = clos.json()["pv"]
    assert clos.json()["etat"] == "pv_clos" and pv["clos_par"] and pv["clos_le"] and pv["texte"] == TEXTE_PV
    assert pv["lieu"] == LIEU and pv["ordre_du_jour"].startswith("Examen du projet de plan ORSEC") and pv["date_reunion"]
    assert pv["points_odj"] == ["examen_projet", "examen_fiches"]
    assert "secrétaire général" in pv["president"] and pv["secretariat"].startswith("Protection civile")
    assert "Décret 19-59, art. 8" in pv["base_legale"]
    # Présents et absents (les absents gardent l'accusé de lecture) ; remarques par module, avec la fiche visée.
    # Tous présents (seule clôture possible) ; remarques par module, avec la fiche visée.
    assert [m["module_numero"] for m in pv["presents"]] == list(range(1, 14)) and all(m["present_le"] for m in pv["presents"])
    assert pv["absents"] == []
    assert [(r["module_numero"], r["fiche_module_numero"]) for r in pv["remarques"]] == [(1, None), (5, 7)]
    assert any(n["evenement"] == "COMMISSION_PV_CLOS" and "13 module(s) présent(s)" in n["message"]
               for n in _events(client, demo("pcf.m9.elkseur")))
    entree = db.scalar(select(Journal).where(Journal.action == "COMMISSION_PV_CLOS", Journal.objet_id == rid))
    assert entree.details["presents"] == list(range(1, 14)) and entree.details["remarques"] == 2


def test_closed_minutes_can_no_longer_be_changed(client, demo, db):
    plan = _plan(client, demo)
    sg = auth(demo("sg.elkseur"))
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "presence"))
    res = _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "remarques"), {"texte": "Remarque avant la clôture."})
    remarque_id = res.json()["remarques"][0]["id"]
    assert _cloturer(client, demo, plan["id"], rid).status_code == 200
    for qui, action, corps in (
        ("pcf.m7.elkseur", "lecture", {}), ("pcf.m7.elkseur", "presence", {}),
        ("pcf.m5.elkseur", "remarques", {"texte": "Remarque après la clôture."}),
        ("sg.elkseur", "cloturer", {"texte_pv": TEXTE_PV}), ("sg.elkseur", "annuler", {"motif": "Erreur de date."}),
    ):
        assert _post(client, demo, qui, _url(plan["id"], rid, action), corps).status_code == 409, action
    assert client.put(_url(plan["id"], rid, "texte-pv"), headers=auth(demo("pcf.elkseur")),
                      json={"texte": "Autre texte du PV, écrit après."}).status_code == 409
    assert client.delete(_url(plan["id"], rid, f"remarques/{remarque_id}"), headers=auth(demo("pcf.m5.elkseur"))).status_code == 409
    lu = client.get(_url(plan["id"], rid), headers=sg).json()
    assert lu["pv"]["texte"] == TEXTE_PV and [r["texte"] for r in lu["pv"]["remarques"]] == ["Remarque avant la clôture."]
    assert not any(lu[cle] for cle in ("peut_cloturer", "peut_annuler", "peut_rediger_pv", "peut_remarquer", "peut_pointer"))
    # Une nouvelle réunion peut être convoquée sur la même version (le PV clos reste).
    assert _convoquer(client, demo, plan["id"]).json()["numero"] == 2


def test_a_meeting_can_be_cancelled_with_a_reason(client, demo):
    plan = _plan(client, demo)
    sg = auth(demo("sg.elkseur"))
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    annuler = _url(plan["id"], rid, "annuler")
    assert client.post(annuler, headers=auth(demo("pcf.m5.elkseur")), json={"motif": "Erreur."}).status_code == 403
    assert client.post(annuler, headers=sg, json={}).status_code == 400
    res = client.post(annuler, headers=sg, json={"motif": "Date erronée, nouvelle convocation."})
    assert res.status_code == 200 and res.json()["etat"] == "annulee" and res.json()["pv"] is None
    assert any(n["evenement"] == "COMMISSION_ANNULEE" for n in _events(client, demo("pcf.m5.elkseur")))
    assert _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "presence")).status_code == 409
    assert _convoquer(client, demo, plan["id"]).status_code == 201


# ---------------------------------------------------------------------- blocage de la soumission


def test_submission_requires_closed_minutes(client, demo, db):
    plan = _plan(client, demo)
    sg = auth(demo("sg.elkseur"))
    _fiches_validees(db, plan["id"])
    # Contrôles CC-01 à CC-10 satisfaits, mais pas de PV : refusé.
    res = _soumettre(client, demo, plan["id"])
    assert res.status_code == 422 and "Aucun procès-verbal" in res.json()["detail"], res.text
    assert "Aucun procès-verbal" in client.get(f"/api/plans-orsec/{plan['id']}", headers=sg).json()["commission_blocage"]
    # La raison est aussi donnée en code, que l'écran traduit (français ou arabe).
    assert client.get(f"/api/plans-orsec/{plan['id']}", headers=sg).json()["commission_blocage_raison"]["code"] == "aucun_pv"
    assert client.get(_base(plan["id"]), headers=sg).json()["blocage_raison"]["code"] == "aucun_pv"
    # Réunion convoquée, PV non clos : refusé.
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    res = _soumettre(client, demo, plan["id"])
    assert res.status_code == 422 and "encore ouverte" in res.json()["detail"]
    assert client.get(_base(plan["id"]), headers=sg).json()["blocage_raison"] == {
        "code": "reunion_ouverte", "date": None, "module": None, "semestre": None, "annee": None, "semestre_numero": None}
    assert _cloturer(client, demo, plan["id"], rid).status_code == 200
    commission = client.get(_base(plan["id"]), headers=sg).json()
    assert commission["pv_clos"] is True and commission["blocage"] is None and commission["peut_convoquer"] is True
    assert commission["blocage_raison"] is None
    # Une réunion annulée ne bloque pas.
    autre = _convoquer(client, demo, plan["id"]).json()["id"]
    client.post(_url(plan["id"], autre, "annuler"), headers=sg, json={"motif": "Réunion inutile."})
    res = _soumettre(client, demo, plan["id"])
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "soumis" and res.json()["commission_blocage"] is None
    entree = db.scalar(select(Journal).where(Journal.action == "PLAN_ORSEC_SOUMIS", Journal.objet_id == plan["id"]))
    assert entree.details["pv_commission"] == [rid]
    # Plan soumis : plus de convocation.
    assert _convoquer(client, demo, plan["id"]).status_code == 409


def test_who_reads_the_meetings_and_the_minutes(client, demo):
    plan = _plan(client, demo)
    base = _base(plan["id"])
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    # SG, directeurs des modules du territoire, autorité du territoire (et le wali pour un plan communal de sa wilaya).
    for qui in ("sg.elkseur", "pcf.elkseur", "pcf.m7.elkseur", "apc.elkseur", "wali"):
        res = client.get(base, headers=auth(demo(qui)))
        assert res.status_code == 200 and [r["id"] for r in res.json()["reunions"]] == [rid], qui
        assert client.get(_url(plan["id"], rid), headers=auth(demo(qui))).status_code == 200, qui
    # PCO, agent, autre commune : 404 (le plan en rédaction ne leur est pas lisible) ; citoyen : 403.
    for qui in ("resp.m7.elkseur", "agent.m7.elkseur", "sg.bejaia", "pcf.m7.bejaia", "apc.bejaia"):
        assert client.get(base, headers=auth(demo(qui))).status_code == 404, qui
        assert client.get(_url(plan["id"], rid), headers=auth(demo(qui))).status_code == 404, qui
    assert client.get(base, headers=auth(demo("citoyen.elkseur"))).status_code == 403
    # Une réunion lue sous un autre plan : 404.
    autre = next(p for p in client.get("/api/plans-orsec", headers=auth(demo("sg.elkseur"))).json() if p["id"] != plan["id"])
    assert client.get(f"/api/plans-orsec/{autre['id']}/commission/reunions/{rid}", headers=auth(demo("sg.elkseur"))).status_code == 404
    # Ce que chacun peut faire.
    pcf = client.get(_url(plan["id"], rid), headers=auth(demo("pcf.m7.elkseur"))).json()
    assert pcf["peut_pointer"] is True and pcf["peut_cloturer"] is False and pcf["peut_rediger_pv"] is False
    assert pcf["pv"]["clos_le"] is None
    apc = client.get(base, headers=auth(demo("apc.elkseur"))).json()
    assert apc["peut_convoquer"] is False and apc["reunions"][0]["peut_pointer"] is False
    assert apc["reunions"][0]["peut_cloturer"] is False and apc["reunions"][0]["mon_module_id"] is None


def test_the_secretariat_keeps_the_attendance(client, demo, db):
    """Art. 8 (OC-15) : le secrétariat (module 1) pointe un module dont le directeur est dans la salle sans
    l'application ; personne d'autre ne pointe pour un autre module."""
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    m7 = _fiche_id(plan, 7)
    url = _url(plan["id"], rid, f"presence/{m7}")
    for qui in ("pcf.m5.elkseur", "sg.elkseur"):
        assert _post(client, demo, qui, url).status_code == 403, qui
    assert client.get(_url(plan["id"], rid), headers=auth(demo("pcf.m5.elkseur"))).json()["peut_pointer_pour"] is False
    assert client.get(_url(plan["id"], rid), headers=auth(demo("pcf.elkseur"))).json()["peut_pointer_pour"] is True
    assert _post(client, demo, "pcf.elkseur", _url(plan["id"], rid, "presence/999999")).status_code == 422
    res = _post(client, demo, "pcf.elkseur", url)
    assert res.status_code == 200, res.text
    ligne = next(c for c in res.json()["convocations"] if c["module_numero"] == 7)
    assert ligne["present_le"] and ligne["lue_le"]
    assert _post(client, demo, "pcf.elkseur", url).status_code == 200  # sans effet la deuxième fois
    entrees = db.scalars(select(Journal).where(Journal.action == "COMMISSION_PRESENCE", Journal.objet_id == rid)).all()
    assert [(e.details["module"], e.details.get("par_secretariat")) for e in entrees] == [(7, True)]
    # Le directeur du module 7 voit sa présence pointée.
    assert client.get(_url(plan["id"], rid), headers=auth(demo("pcf.m7.elkseur"))).json()["je_suis_present"] is True


# ---------------------------------------------------------------------- relecture adverse : courses et PV périmés


def test_closing_rereads_the_meeting_inside_its_transaction(client, demo, db):
    """Course entre la clôture et une remarque : la session du SG a lu la réunion avant qu'un module pointe et dépose
    sa remarque ; la clôture relit la réunion après son verrou, et le PV figé contient le pointage et la remarque."""
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    _tous_presents(rid, sauf=(5,))
    with database.new_session() as session:
        service = CommissionService(session)
        sg = _compte(session, "sg.elkseur")
        reunion = service.reunion(sg, plan["id"], rid)
        # Ce que la session a lu : le module 5 pas encore présent, aucune remarque.
        assert reunion.remarques == [] and [c.module.numero for c in reunion.convocations if not c.present_le] == [5]
        _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "presence"))
        res = _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "remarques"), {"texte": "Remarque arrivée pendant la clôture."})
        assert res.status_code == 201, res.text
        service.cloturer(sg, plan["id"], rid, TEXTE_PV)
    pv = client.get(_url(plan["id"], rid), headers=auth(demo("sg.elkseur"))).json()["pv"]
    assert [m["module_numero"] for m in pv["presents"]] == list(range(1, 14))
    assert [r["texte"] for r in pv["remarques"]] == ["Remarque arrivée pendant la clôture."]


def test_closing_rereads_the_draft_inside_its_transaction(client, demo):
    """Brouillon effacé par une autre requête après la lecture de la session du SG : la clôture sans texte le relit
    après son verrou et refuse (422) ; la réunion reste convoquée."""
    plan = _plan(client, demo)
    sg = auth(demo("sg.elkseur"))
    secretariat = auth(demo("pcf.elkseur"))
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    client.put(_url(plan["id"], rid, "texte-pv"), headers=secretariat, json={"texte": TEXTE_PV})
    _tous_presents(rid)
    with database.new_session() as session:
        service = CommissionService(session)
        compte = _compte(session, "sg.elkseur")
        assert service.reunion(compte, plan["id"], rid).texte_pv == TEXTE_PV  # ce que la session a lu
        assert client.put(_url(plan["id"], rid, "texte-pv"), headers=secretariat, json={"texte": ""}).status_code == 200
        with pytest.raises(BusinessRuleError) as refus:
            service.cloturer(compte, plan["id"], rid)
    assert refus.value.status_code == 422 and "Texte du procès-verbal" in refus.value.message
    lu = client.get(_url(plan["id"], rid), headers=sg).json()
    assert lu["etat"] == "convoquee" and lu["pv_clos_le"] is None


def test_nothing_is_written_in_a_meeting_closed_meanwhile(client, demo, db):
    """Lecture, pointage, remarque, brouillon et annulation prennent le même verrou que la clôture : lus avant la
    clôture, ils sont refusés après (409) et le PV figé reste celui de la clôture."""
    plan = _plan(client, demo)
    rid = _convoquer(client, demo, plan["id"]).json()["id"]
    _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "presence"))
    comptes = ["pcf.m7.elkseur", "pcf.m9.elkseur", "pcf.m5.elkseur", "pcf.elkseur", "sg.elkseur"]
    sessions = [database.new_session() for _ in comptes]
    try:
        services = [CommissionService(s) for s in sessions]
        users = [_compte(s, nom) for s, nom in zip(sessions, comptes, strict=True)]
        # Réunion lue avant la clôture et gardée par chaque session (comme dans une requête en cours).
        lues = [service.reunion(u, plan["id"], rid) for service, u in zip(services, users, strict=True)]
        assert [r.etat for r in lues] == ["convoquee"] * len(comptes)
        assert _cloturer(client, demo, plan["id"], rid).status_code == 200
        actions = [
            lambda: services[0].accuser_lecture(users[0], plan["id"], rid),
            lambda: services[1].pointer(users[1], plan["id"], rid),
            lambda: services[2].remarquer(users[2], plan["id"], rid, "Remarque arrivée après la clôture."),
            lambda: services[3].rediger_pv(users[3], plan["id"], rid, "Texte du PV réécrit après la clôture."),
            lambda: services[4].annuler(users[4], plan["id"], rid, "Annulation demandée après la clôture."),
        ]
        for action in actions:
            with pytest.raises(ConflictError) as refus:
                action()
            assert refus.value.status_code == 409 and "vient d'être clos" in refus.value.message
    finally:
        for session in sessions:
            session.close()
    lu = client.get(_url(plan["id"], rid), headers=auth(demo("sg.elkseur"))).json()
    assert lu["etat"] == "pv_clos" and lu["pv"]["texte"] == TEXTE_PV and lu["pv"]["remarques"] == []
    assert [m["module_numero"] for m in lu["pv"]["presents"]] == list(range(1, 14))
    assert db.query(RemarqueCommission).filter(RemarqueCommission.reunion_id == rid).count() == 0


def test_after_a_send_back_the_plan_needs_new_minutes(client, demo, db):
    """Renvoi du plan par l'autorité : le PV clos avant le renvoi ne vaut plus, la resoumission est refusée tant
    qu'un nouveau PV n'est pas clos."""
    plan = _plan(client, demo)
    sg = auth(demo("sg.elkseur"))
    _fiches_validees(db, plan["id"])
    premier = _tenir(client, demo, plan["id"])
    assert _soumettre(client, demo, plan["id"]).status_code == 200
    renvoi = client.post(f"/api/plans-orsec/{plan['id']}/decision", headers=auth(demo("apc.elkseur")),
                         json={"approuver": False, "motif": "Compléter les moyens du module 6."})
    assert renvoi.status_code == 200 and renvoi.json()["etat"] == "en_redaction", renvoi.text
    res = _soumettre(client, demo, plan["id"])
    assert res.status_code == 422 and "renvoyé par l'autorité" in res.json()["detail"], res.text
    assert "nouveau procès-verbal" in res.json()["detail"]
    assert "renvoyé par l'autorité" in client.get(f"/api/plans-orsec/{plan['id']}", headers=sg).json()["commission_blocage"]
    assert "renvoyé par l'autorité" in client.get(_base(plan["id"]), headers=sg).json()["blocage"]
    raison = client.get(f"/api/plans-orsec/{plan['id']}", headers=sg).json()["commission_blocage_raison"]
    assert raison["code"] == "renvoi" and raison["date"]
    second = _tenir(client, demo, plan["id"])
    res = _soumettre(client, demo, plan["id"])
    assert res.status_code == 200, res.text
    soumissions = list(db.scalars(select(Journal).where(Journal.action == "PLAN_ORSEC_SOUMIS", Journal.objet_id == plan["id"])
                                  .order_by(Journal.id)))
    assert [s.details["pv_commission"] for s in soumissions] == [[premier], [second]]


def test_a_sheet_validated_after_the_minutes_requires_new_minutes(client, demo, db):
    """Le PV doit porter sur le plan tel qu'il est soumis : une fiche validée après sa clôture le rend caduc."""
    plan = _plan(client, demo)
    sg = auth(demo("sg.elkseur"))
    _fiches_validees(db, plan["id"], remise=7)
    _tenir(client, demo, plan["id"])
    res = client.post(f"/api/fiches/{_fiche_id(plan, 7)}/revue", headers=sg, json={"valider": True})
    assert res.status_code == 200 and res.json()["etat"] == "validee", res.text
    res = _soumettre(client, demo, plan["id"])
    assert res.status_code == 422 and "fiche du module 7 a été validée" in res.json()["detail"], res.text
    assert "après le dernier procès-verbal" in res.json()["detail"]
    raison = client.get(_base(plan["id"]), headers=sg).json()["blocage_raison"]
    assert raison["code"] == "fiche_validee" and raison["module"] == 7 and raison["date"]
    _tenir(client, demo, plan["id"])
    assert _soumettre(client, demo, plan["id"]).status_code == 200


def test_minutes_closed_for_another_semester_do_not_count(client, demo, db):
    """Le PV vaut pour le semestre du plan : rattaché au semestre suivant (bascule d'un plan encore en rédaction), le
    plan a besoin d'un nouveau PV."""
    plan = _plan(client, demo)
    _fiches_validees(db, plan["id"])
    en_cours = horloge.periode_en_cours(db)
    ancien = horloge.periode(db, en_cours.annee - 1, en_cours.semestre)
    obj = db.get(PlanOrsec, plan["id"])
    obj.periode_id = ancien.id
    db.commit()
    premier = _tenir(client, demo, plan["id"])
    assert db.get(ReunionCommission, premier).periode_id == ancien.id  # semestre noté à la convocation
    obj.periode_id = en_cours.id  # ce que fait la bascule pour un plan non remis
    db.commit()
    res = _soumettre(client, demo, plan["id"])
    assert res.status_code == 422 and "autre semestre" in res.json()["detail"] and en_cours.libelle in res.json()["detail"], res.text
    raison = client.get(_base(plan["id"]), headers=auth(demo("sg.elkseur"))).json()["blocage_raison"]
    assert raison["code"] == "semestre" and raison["semestre"] == en_cours.libelle
    assert (raison["annee"], raison["semestre_numero"]) == (en_cours.annee, en_cours.semestre)
    second = _tenir(client, demo, plan["id"])
    assert db.get(ReunionCommission, second).periode_id == en_cours.id
    assert _soumettre(client, demo, plan["id"]).status_code == 200


# ---------------------------------------------------------------------- horloge de la commission


def test_minutes_close_from_the_hour_of_the_meeting(client, demo, monkeypatch):
    """La clôture compare des instants : le matin d'une réunion convoquée à 15 h, le PV ne se clôt pas encore."""
    plan = _plan(client, demo)
    sg = auth(demo("sg.elkseur"))
    jour = datetime.now(ALGERIE).date()
    matin = datetime.combine(jour, time(9, 0), tzinfo=ALGERIE)
    quinze_heures = datetime.combine(jour, time(15, 0), tzinfo=ALGERIE)
    monkeypatch.setattr(CommissionService, "maintenant", lambda self: matin.astimezone(UTC))
    rid = _convoquer(client, demo, plan["id"], date_reunion=quinze_heures.isoformat()).json()["id"]
    assert client.get(_url(plan["id"], rid), headers=sg).json()["peut_cloturer"] is False
    refus = _cloturer(client, demo, plan["id"], rid)
    assert refus.status_code == 422 and "pas encore eu lieu" in refus.json()["detail"] and "15:00" in refus.json()["detail"]
    monkeypatch.setattr(CommissionService, "maintenant", lambda self: quinze_heures.astimezone(UTC))
    assert client.get(_url(plan["id"], rid), headers=sg).json()["peut_cloturer"] is True
    assert _cloturer(client, demo, plan["id"], rid).status_code == 200


def test_now_takes_the_day_of_the_cycle_clock(client, db, jour):
    """L'instant présent de la commission suit le jour de l'horloge du cycle (fixé ici, simulé en démonstration)."""
    jour(date(2027, 1, 15))
    maintenant = CommissionService(db).maintenant()
    assert maintenant.tzinfo is not None and maintenant.astimezone(ALGERIE).date() == date(2027, 1, 15)


def test_the_demo_clock_a_year_ahead_still_convenes_checks_in_and_dates_the_minutes(client, demo, db, monkeypatch):
    """Horloge de démonstration avancée de 400 jours : la limite « à plus d'un an » se compte depuis le jour simulé ;
    le pointage et le PV portent l'heure de la commission (jamais avant la réunion pour le PV), et `pv_clos_le` reste
    l'heure réelle (comparée aux validations de fiches et au renvoi du plan)."""
    monkeypatch.setattr(horloge, "get_settings", lambda: SimpleNamespace(demo_horloge=True))
    simule = horloge.date_reelle() + timedelta(days=400)
    horloge.cycle(db).date_simulee = simule
    db.commit()
    plan = _plan(client, demo)
    maintenant = CommissionService(db).maintenant()
    assert maintenant.astimezone(ALGERIE).date() == simule
    loin = _convoquer(client, demo, plan["id"], date_reunion=(maintenant + timedelta(days=400)).isoformat())
    assert loin.status_code == 422 and "plus d'un an" in loin.json()["detail"]
    res = _convoquer(client, demo, plan["id"], date_reunion=maintenant.isoformat())
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    present = _post(client, demo, "pcf.m5.elkseur", _url(plan["id"], rid, "presence"))
    assert present.status_code == 200, present.text
    assert _datetime(_convocation(present.json(), 5)["present_le"]).astimezone(ALGERIE).date() == simule
    avant = datetime.now(UTC)
    clos = _cloturer(client, demo, plan["id"], rid)
    assert clos.status_code == 200, clos.text
    reunion = clos.json()
    clos_le_pv = _datetime(reunion["pv"]["clos_le"])
    assert clos_le_pv.astimezone(ALGERIE).date() == simule and clos_le_pv >= _datetime(reunion["date_reunion"])
    assert avant - timedelta(minutes=1) <= _datetime(reunion["pv_clos_le"]) <= datetime.now(UTC) + timedelta(minutes=1)


def test_minutes_are_never_dated_before_their_meeting(client, demo, monkeypatch):
    """L'instant de clôture écrit au PV n'est jamais avant l'heure de la réunion, même si l'horloge de la commission
    recule entre le contrôle de la date et la clôture (retour de la démonstration à la date réelle)."""
    plan = _plan(client, demo)
    quinze_heures = datetime.combine(datetime.now(ALGERIE).date(), time(15, 0), tzinfo=ALGERIE).astimezone(UTC)
    monkeypatch.setattr(CommissionService, "maintenant", lambda self: quinze_heures)
    rid = _convoquer(client, demo, plan["id"], date_reunion=quinze_heures.isoformat()).json()["id"]
    # Premier appel : contrôle de l'heure de la réunion ; suivants : cinq minutes plus tôt.
    instants = [quinze_heures, quinze_heures - timedelta(minutes=5)]
    monkeypatch.setattr(CommissionService, "maintenant", lambda self: instants.pop(0) if len(instants) > 1 else instants[0])
    clos = _cloturer(client, demo, plan["id"], rid)
    assert clos.status_code == 200, clos.text
    assert _datetime(clos.json()["pv"]["clos_le"]) == quinze_heures


def test_reset_script_empties_the_commission_tables_children_first():
    """scripts/vider_activite.py : remarques et convocations vidées avant les réunions, les fiches et les plans."""
    script = Path(__file__).resolve().parents[1] / "scripts" / "vider_activite.py"
    activite = runpy.run_path(str(script))["ACTIVITE"]
    for table in ("remarques_commission", "convocations_commission"):
        assert activite.index(table) < activite.index("reunions_commission") < activite.index("plans_orsec_redaction")
    assert activite.index("remarques_commission") < activite.index("fiches_plan")
    tables = Base.metadata.tables
    for nom in ("remarques_commission", "convocations_commission", "reunions_commission"):
        for fk in tables[nom].foreign_keys:
            cible = fk.column.table.name
            assert cible == nom or cible not in activite or activite.index(nom) < activite.index(cible), (nom, cible)
