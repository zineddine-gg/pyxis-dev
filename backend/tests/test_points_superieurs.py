"""OC-13 C5 (D41, RG-O18, RG-O19) : information du wali et du ministre pendant un plan.

Décret 19-59 : le P/APC « en informe, immédiatement, le wali » (art. 27 et 35), le PCF communal rend compte
« régulièrement » au wali (art. 37), le wali rend compte au ministre (art. 30). Moments d'envoi (chaque changement de
phase, puis toutes les 6 h) et envoi par l'autorité : choix de l'application (OC-13, point à confirmer n° 5).

Plan de feux de forêt (C4) à El Kseur (wilaya de Béjaïa)."""

from datetime import UTC, timedelta

from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.plans.models import Plan, PointSuperieur
from app.modules.plans.points_superieurs import PointSuperieurService
from tests.conftest import auth, evac_decl

POINT_PC = {"deces": 2, "blesses": 5, "disparus": 1, "sinistres": 40, "heberges": 25,
            "besoins_modules": [{"module_numero": 3, "missions": ["M3-X-001"], "precision": "Deux ambulances."}]}


def _plan(client, token, exercice=False, type_code="C4"):
    res = client.post("/api/plans", headers=auth(token),
                      json={**evac_decl(type_code), "type_code": type_code, "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _phase(client, token, pid):
    res = client.post(f"/api/plans/{pid}/phase", headers=auth(token), json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _points(client, token, **params):
    res = client.get("/api/points-superieurs", headers=auth(token), params=params)
    assert res.status_code == 200, res.text
    return res.json()


# ---------------------------------------------------------------------- déclenchement : le wali est toujours prévenu


def test_wali_prevenu_d_un_plan_communal_sans_plan_de_wilaya(client, demo):
    pid = _plan(client, demo("apc.elkseur"))
    alertes = [n for n in _notifs(client, demo("wali"), "MISE_EN_ALERTE") if n["objet_id"] == pid]
    assert len(alertes) == 1 and "plan communal — El Kseur" in alertes[0]["message"]


def test_wali_prevenu_meme_sous_un_plan_de_wilaya_actif(client, demo):
    wilaya = _plan(client, demo("wali"))
    pid = _plan(client, demo("apc.elkseur"))
    notes = [n for n in _notifs(client, demo("wali"), "PLAN_DECLENCHE") if n["objet_id"] == pid]
    assert len(notes) == 1
    assert "art. 35" in notes[0]["message"] and "rattaché au plan de wilaya — Béjaïa" in notes[0]["message"]
    plan = client.get(f"/api/plans/{pid}", headers=auth(demo("apc.elkseur"))).json()
    assert plan["plan_englobant"]["id"] == wilaya
    englobes = client.get(f"/api/plans/{wilaya}", headers=auth(demo("wali"))).json()["plans_englobes"]
    assert [p["id"] for p in englobes] == [pid]


def test_exercice_et_plan_reel_ne_sont_pas_rattaches(client, demo):
    _plan(client, demo("wali"), exercice=True)
    pid = _plan(client, demo("apc.elkseur"))
    notes = [n for n in _notifs(client, demo("wali"), "PLAN_DECLENCHE") if n["objet_id"] == pid]
    assert len(notes) == 1 and "reste distinct" in notes[0]["message"]
    assert client.get(f"/api/plans/{pid}", headers=auth(demo("apc.elkseur"))).json()["plan_englobant"] is None


# ---------------------------------------------------------------------- point au changement de phase


def test_point_au_wali_a_chaque_changement_de_phase(client, demo):
    apc, wali = demo("apc.elkseur"), demo("wali")
    pid = _plan(client, apc)
    assert client.post(f"/api/plans/{pid}/points-situation", headers=auth(demo("resp.m1.elkseur")),
                       json=POINT_PC).status_code == 201
    _phase(client, apc, pid)

    notes = _notifs(client, wali, "POINT_SUPERIEUR")
    assert len(notes) == 1 and notes[0]["objet_type"] == "point_superieur"
    assert "passage en phase de relèvement" in notes[0]["message"]
    assert "2 décès, 5 blessé(s)" in notes[0]["message"] and "besoins envers les modules 3" in notes[0]["message"]

    recus = _points(client, wali, sens="recus")
    assert len(recus) == 1
    p = recus[0]
    assert (p["origine"], p["phase"], p["phase_precedente"]) == ("phase", "rehabilitation", "urgence")
    assert p["destinataire"] == "Wali — Béjaïa" and p["destinataires"] == 1 and not p["a_transmettre"]
    assert p["sens"] == "recu" and p["envoye_par"] is None
    c = p["contenu"]
    assert c["protection_civile"]["deces"] == 2 and c["protection_civile"]["territoire"] == "El Kseur"
    assert c["besoins"][0]["module_numero"] == 3 and c["besoins"][0]["demandeurs"] == [1]
    # Textes affichables en arabe : nom arabe du module visé, destinataire en codes (niveau + wilaya), pas figé en
    # français seulement ; codes des missions figés avec leur texte.
    assert c["besoins"][0]["module_nom_arabe"]
    assert c["protection_civile"]["besoins"][0]["module_nom_arabe"]
    assert c["protection_civile"]["besoins"][0]["missions_codes"] == ["M3-X-001"]
    assert p["destinataire_niveau"] == "wilaya" and p["destinataire_territoire"] == "Béjaïa"
    # Jamais la précision dictée par le module, jamais un nom de personne.
    assert "Deux ambulances" not in str(c)
    # Le P/APC voit ce qui est parti en son nom.
    envoyes = _points(client, apc, sens="envoyes")
    assert [x["id"] for x in envoyes] == [p["id"]] and envoyes[0]["sens"] == "envoye"
    assert _points(client, apc, sens="recus") == []
    # L'onglet du plan : dernier envoi, prochain envoi automatique 24 h plus tard (L1 : rythme du relèvement).
    etat = client.get(f"/api/plans/{pid}/points-superieurs", headers=auth(apc)).json()
    assert etat["destinataire"] == "Wali — Béjaïa" and etat["intervalle_minutes"] == 1440 and etat["peut_envoyer"]
    assert etat["destinataire_territoire"] == "Béjaïa"
    assert len(etat["points"]) == 1 and etat["comptes_destinataires"] >= 1
    assert client.get(f"/api/plans/{pid}/points-superieurs", headers=auth(wali)).json()["peut_envoyer"] is False


# ---------------------------------------------------------------------- intervalle


def test_intervalle_fixe_sans_doublon(client, demo, db):
    pid = _plan(client, demo("apc.elkseur"))
    service = PointSuperieurService(db)
    t0 = _aware(db.get(Plan, pid).declenche_le)

    assert service.envoyer_periodiques(now=t0 + timedelta(hours=5)) == []
    premier = service.envoyer_periodiques(now=t0 + timedelta(hours=6, minutes=1))
    assert len(premier) == 1
    # Une seule fois par période, même si la tâche repasse.
    assert service.envoyer_periodiques(now=t0 + timedelta(hours=7)) == []
    assert service.envoyer_periodiques(now=t0 + timedelta(hours=12)) == []
    assert len(service.envoyer_periodiques(now=t0 + timedelta(hours=12, minutes=2))) == 1
    assert [p["origine"] for p in _points(client, demo("wali"), sens="recus")] == ["intervalle", "intervalle"]

    # Deux planificateurs en même temps (deux sessions qui ont lu le même plan) : un seul envoi.
    with database.new_session() as autre:
        db.expire_all()
        PointSuperieurService(autre).repo.get(pid)
        PointSuperieurService(db).repo.get(pid)
        a = PointSuperieurService(db).envoyer_periodiques(now=t0 + timedelta(hours=18, minutes=3))
        b = PointSuperieurService(autre).envoyer_periodiques(now=t0 + timedelta(hours=18, minutes=3))
    assert len(a) + len(b) == 1
    assert len(_notifs(client, demo("wali"), "POINT_SUPERIEUR")) == 3
    journal = db.scalars(select(Journal).where(Journal.action == "POINT_SUPERIEUR", Journal.objet_id == pid)).all()
    assert len(journal) == 3 and journal[0].details["origine"] == "intervalle"


def test_le_changement_de_phase_relance_l_intervalle_et_plan_leve_arrete(client, demo, db):
    apc = demo("apc.elkseur")
    pid = _plan(client, apc)
    _phase(client, apc, pid)
    db.expire_all()
    envoi = _aware(db.get(Plan, pid).point_superieur_le)
    service = PointSuperieurService(db)
    # L1 : en relèvement, un point au niveau supérieur toutes les 24 h (réglage par défaut).
    assert service.envoyer_periodiques(now=envoi + timedelta(hours=23, minutes=59)) == []
    assert len(service.envoyer_periodiques(now=envoi + timedelta(hours=24))) == 1
    # Plan levé : plus rien.
    db.expire_all()
    db.get(Plan, pid).etat = "leve"
    db.commit()
    assert service.envoyer_periodiques(now=envoi + timedelta(hours=60)) == []


def test_intervalle_reglable_par_l_administrateur(client, demo, db, admin_token):
    assert client.get("/api/admin/parametres", headers=auth(admin_token)).json()["point_superieur_minutes"] == 360
    assert client.patch("/api/admin/parametres", headers=auth(admin_token),
                        json={"point_superieur_minutes": 4}).status_code == 422
    assert client.patch("/api/admin/parametres", headers=auth(admin_token),
                        json={"point_superieur_minutes": 60}).status_code == 200
    pid = _plan(client, demo("apc.elkseur"))
    t0 = _aware(db.get(Plan, pid).declenche_le)
    db.expire_all()
    assert len(PointSuperieurService(db).envoyer_periodiques(now=t0 + timedelta(minutes=61))) == 1
    assert "toutes les 1 h" in _notifs(client, demo("wali"), "POINT_SUPERIEUR")[0]["message"]


# ---------------------------------------------------------------------- ministre


def test_plan_de_wilaya_point_au_ministre(client, demo):
    wali, ministre = demo("wali"), demo("ministre")
    pid = _plan(client, wali)
    _phase(client, wali, pid)
    recus = _points(client, ministre, sens="recus")
    assert len(recus) == 1 and recus[0]["destinataire"] == "Ministre de l'Intérieur"
    assert recus[0]["destinataire_niveau"] == "national" and not recus[0]["a_transmettre"]
    assert len(_notifs(client, ministre, "POINT_SUPERIEUR")) == 1
    # Le wali voit ce qui est parti en son nom, pas comme reçu.
    assert [p["sens"] for p in _points(client, wali)] == ["envoye"]


def test_sans_compte_du_ministre_le_point_est_a_transmettre(client, demo, db):
    """Aucun compte n'est inventé : le point est enregistré, le wali est prévenu et le télécharge."""
    wali = demo("wali")
    for compte in db.scalars(select(User).where(User.role_code == "ministre")):
        compte.actif = False
    db.commit()
    pid = _plan(client, wali)
    _phase(client, wali, pid)
    point = _points(client, wali, sens="envoyes")[0]
    assert point["a_transmettre"] and point["destinataires"] == 0
    notes = _notifs(client, wali, "POINT_SUPERIEUR_A_TRANSMETTRE")
    assert len(notes) == 1 and "transmettez-le par vos canaux" in notes[0]["message"]
    assert notes[0]["objet_id"] == point["id"]
    assert client.get(f"/api/plans/{pid}/points-superieurs", headers=auth(wali)).json()["comptes_destinataires"] == 0
    pdf = client.get(f"/api/points-superieurs/{point['id']}/pdf", headers=auth(wali))
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF") and point["reference"] in pdf.headers["content-disposition"]


# ---------------------------------------------------------------------- envoi par l'autorité du plan


def test_envoi_par_l_autorite_du_plan(client, demo):
    apc, wali = demo("apc.elkseur"), demo("wali")
    pid = _plan(client, apc)
    url = f"/api/plans/{pid}/points-superieurs"
    # Le wali reçoit, il n'envoie pas à la place du P/APC ; un PCO non plus.
    assert client.post(url, headers=auth(wali), json={"motif_code": "evolution"}).status_code == 403
    assert client.post(url, headers=auth(demo("resp.m1.elkseur")), json={"motif_code": "evolution"}).status_code == 403
    # Motif inconnu, « autre » sans précision, précision trop longue : refusés par le serveur.
    assert client.post(url, headers=auth(apc), json={"motif_code": "inconnu"}).status_code == 422
    assert client.post(url, headers=auth(apc), json={"motif_code": "autre", "precision": "x"}).status_code == 400
    assert client.post(url, headers=auth(apc), json={"motif_code": "evolution", "precision": "x" * 501}).status_code == 422
    res = client.post(url, headers=auth(apc), json={"motif_code": "evolution", "precision": "Le feu gagne Taourirt."})
    assert res.status_code == 201, res.text
    p = res.json()
    assert p["origine"] == "manuel" and p["motif_libelle"] == "Évolution importante de la situation"
    assert p["envoye_par"] == "Président de l'APC — El Kseur" and p["precision"] == "Le feu gagne Taourirt."
    assert "Évolution importante" in _notifs(client, wali, "POINT_SUPERIEUR")[0]["message"]
    # Deux envois trop rapprochés : refus.
    again = client.post(url, headers=auth(apc), json={"motif_code": "avant_reunion"})
    assert again.status_code == 409 and "attendez" in again.json()["detail"]


# ---------------------------------------------------------------------- droits de lecture


def test_droits_de_lecture(client, demo):
    apc = demo("apc.elkseur")
    pid = _plan(client, apc)
    _phase(client, apc, pid)
    point = _points(client, demo("wali"), sens="recus")[0]["id"]

    def lire(token):
        return client.get(f"/api/points-superieurs/{point}", headers=auth(demo(token))).status_code

    assert lire("apc.elkseur") == 200 and lire("wali") == 200
    # Autre commune, autre wilaya, ministre (ni émetteur ni destinataire d'un plan communal) : introuvable.
    assert lire("apc.bejaia") == 404 and lire("wali.15") == 404 and lire("ministre") == 404
    # Modules, secrétaire général : réservé aux autorités.
    for compte in ("resp.m1.elkseur", "pcf.elkseur", "sg.elkseur"):
        assert lire(compte) == 403
        assert client.get("/api/points-superieurs", headers=auth(demo(compte))).status_code == 403
    assert client.get(f"/api/plans/{pid}/points-superieurs", headers=auth(demo("pcf.elkseur"))).status_code == 403
    assert client.get(f"/api/plans/{pid}/points-superieurs", headers=auth(demo("apc.bejaia"))).status_code == 404
    assert client.get(f"/api/points-superieurs/{point}/pdf", headers=auth(demo("apc.bejaia"))).status_code == 404
    # La liste d'une autre autorité ne contient pas ce point.
    assert _points(client, demo("wali.15")) == [] and _points(client, demo("apc.bejaia")) == []


def test_exercice_marque_les_points(client, demo, db):
    apc = demo("apc.elkseur")
    pid = _plan(client, apc, exercice=True)
    _phase(client, apc, pid)
    note = _notifs(client, demo("wali"), "POINT_SUPERIEUR")[0]
    assert note["message"].startswith("[EXERCICE] ")
    assert db.scalar(select(PointSuperieur).where(PointSuperieur.plan_id == pid)).contenu["plan"]["exercice"] is True
