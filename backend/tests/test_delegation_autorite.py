"""L2 (11/12) : représentant du wali ou du président de l'APC (décret 19-59, art. 29 et 36 : le PCF est dirigé par
l'autorité « ou son représentant »).

Choix de l'application : délégation datée (30 jours au plus) à un compte du même territoire (SG, directeur (PCF) ou responsable
de module (PCO)), une seule à la fois, révocable, journalisée. Pendant la délégation, le représentant conduit la crise au nom
de l'autorité (plans d'intervention, demandes, évacuations, points au niveau supérieur) et reçoit ses notifications de
crise ; jamais les désignations, l'approbation ou le visa du plan ORSEC, ni la commission.
"""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core import database
from app.modules.delegations.models import DelegationAutorite
from app.modules.journal.models import Journal
from tests.conftest import EVAC_DECL, evac_decl
from tests.oc10 import Scene, amizour

URL = "/api/delegations"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _iso(delta: timedelta) -> str:
    return (datetime.now(UTC) + delta).isoformat()


def _scene(client, admin_token) -> Scene:
    """Amizour (SG, P/APC, comptes sans rôle), un second SG d'Amizour, un citoyen d'Amizour, le P/APC et le SG d'El Kseur,
    le wali et le SG de la wilaya de Béjaïa."""
    s = amizour(client, admin_token)
    s.creer("sg2", "Second SG d'Amizour", "secretaire_general")
    s.creer("cit", "Citoyen d'Amizour", "citoyen")
    s.creer("apck", "P/APC d'El Kseur", "president_apc", "El Kseur")
    s.creer("sgk", "SG d'El Kseur", "secretaire_general", "El Kseur")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("sgw", "SG de la wilaya", "secretaire_general", "Béjaïa", "wilaya")
    return s


def _deleguer(client, s: Scene, par: str, a: str, jours: float = 2, debut: timedelta | None = None, **extra):
    corps = {"delegue_id": s.id(a), "fin": _iso(timedelta(days=jours)), "motif": "deplacement", **extra}
    if debut is not None:
        corps["debut"] = _iso(debut)
    return client.post(URL, headers=s.h(par), json=corps)


def _deleguer_ok(client, s: Scene, par: str, a: str, **extra) -> dict:
    res = _deleguer(client, s, par, a, **extra)
    assert res.status_code == 201, res.text
    return res.json()


def _declencher(client, s: Scene, cle: str, type_code: str = "C2"):
    return client.post("/api/plans", headers=s.h(cle), json={**evac_decl(type_code), "type_code": type_code, "motif": "Crue de l'oued Soummam."})


def _journal(action: str) -> list[Journal]:
    with database.new_session() as session:
        return list(session.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


# ---------------------------------------------------------------------- création


def test_seule_l_autorite_cree_et_le_delegue_est_un_compte_pro_de_son_territoire(client, admin_token):
    s = _scene(client, admin_token)
    # Ni le SG, ni un citoyen, ni l'administrateur ne délèguent.
    for cle in ("sg", "cit", "admin"):
        res = _deleguer(client, s, cle, "sg2")
        assert res.status_code == 403, (cle, res.text)
    # Liste des candidats : comptes pro du territoire, sans l'autorité, le citoyen ni les comptes sans rôle.
    candidats = client.get(f"{URL}/candidats", headers=s.h("apc")).json()
    ids = {c["id"] for c in candidats}
    assert {s.id("sg"), s.id("sg2")} <= ids
    assert not ids & {s.id("apc"), s.id("cit"), s.id("karim"), s.id("sgk")}
    assert client.get(f"{URL}/candidats", headers=s.h("sg")).status_code == 403
    # Délégué d'un autre territoire, citoyen, compte sans rôle, lui-même, autre autorité : refusés.
    for cle in ("sgk", "cit", "karim", "apc", "apck", "wali"):
        res = _deleguer(client, s, "apc", cle)
        assert res.status_code == 422, (cle, res.text)
    # Compte inconnu : 404.
    res = client.post(URL, headers=s.h("apc"), json={"delegue_id": 999999, "fin": _iso(timedelta(days=1)), "motif": "absence"})
    assert res.status_code == 404


def test_duree_dates_et_motif(client, admin_token):
    s = _scene(client, admin_token)
    # Plus de 30 jours, fin avant le début, début dans le passé : refusés.
    assert _deleguer(client, s, "apc", "sg", jours=31).status_code == 422
    assert _deleguer(client, s, "apc", "sg", jours=1, debut=timedelta(days=2)).status_code == 422
    assert _deleguer(client, s, "apc", "sg", jours=1, debut=timedelta(days=-1)).status_code == 422
    # Motif inconnu (schéma) ; « autre » sans précision ; précision trop longue.
    assert _deleguer(client, s, "apc", "sg", motif="vacances").status_code == 422
    assert _deleguer(client, s, "apc", "sg", motif="autre").status_code == 422
    assert _deleguer(client, s, "apc", "sg", motif="absence", precision="x" * 301).status_code == 422
    # 30 jours pile : accepté.
    d = _deleguer_ok(client, s, "apc", "sg", jours=30, motif="autre", precision="Congé annuel du président")
    assert d["etat"] == "en_cours" and d["role_autorite"] == "president_apc" and d["motif"] == "autre"
    assert d["delegue_nom"] == "SG d'Amizour" and d["autorite_nom"] == "P/APC d'Amizour"


def test_une_seule_delegation_a_la_fois(client, admin_token):
    s = _scene(client, admin_token)
    premiere = _deleguer_ok(client, s, "apc", "sg", jours=2)
    # Chevauchement (même avec un autre délégué) : 409.
    res = _deleguer(client, s, "apc", "sg2", jours=3, debut=timedelta(days=1))
    assert res.status_code == 409, res.text
    # À la suite (après la fin de la première) : accepté, à venir.
    suivante = _deleguer_ok(client, s, "apc", "sg2", jours=5, debut=timedelta(days=3))
    assert suivante["etat"] == "a_venir"
    # Un autre territoire n'est pas gêné.
    _deleguer_ok(client, s, "apck", "sgk")
    # Après révocation de la première, la période est libre.
    assert client.post(f"{URL}/{premiere['id']}/revoquer", headers=s.h("apc")).status_code == 200
    _deleguer_ok(client, s, "apc", "sg2", jours=1)
    # Listes : l'autorité voit celles de son territoire, le délégué les siennes, un autre compte rien.
    assert len(client.get(URL, headers=s.h("apc")).json()) == 3
    assert [d["id"] for d in client.get(URL, headers=s.h("sg")).json()] == [premiere["id"]]
    assert client.get(URL, headers=s.h("sgk")).json()[0]["territoire_nom"] == "El Kseur"
    assert client.get(URL, headers=s.h("cit")).json() == []


def test_revocation_par_l_autorite_seulement(client, admin_token):
    s = _scene(client, admin_token)
    d = _deleguer_ok(client, s, "apc", "sg")
    # Le délégué, un autre SG, l'autorité d'un autre territoire : refusés.
    assert client.post(f"{URL}/{d['id']}/revoquer", headers=s.h("sg")).status_code == 403
    assert client.post(f"{URL}/{d['id']}/revoquer", headers=s.h("apck")).status_code == 404
    res = client.post(f"{URL}/{d['id']}/revoquer", headers=s.h("apc"))
    assert res.status_code == 200 and res.json()["etat"] == "revoquee" and res.json()["revoquee_par"] == "P/APC d'Amizour"
    assert client.post(f"{URL}/{d['id']}/revoquer", headers=s.h("apc")).status_code == 409


# ---------------------------------------------------------------------- effet


def test_le_representant_conduit_la_crise_de_son_territoire_seulement(client, admin_token):
    s = _scene(client, admin_token)
    # Sans délégation, le SG ne déclenche rien et ne lit pas les plans.
    assert _declencher(client, s, "sg").status_code == 403
    assert client.get("/api/plans/actifs", headers=s.h("sg")).status_code == 403
    assert s.moi("sg")["delegation"] is None

    _deleguer_ok(client, s, "apc", "sg")
    moi = s.moi("sg")
    assert moi["delegation"]["territoire_nom"] == "Amizour" and moi["delegation"]["role_autorite"] == "president_apc"
    assert "plan:declencher" in moi["permissions_delegation"] and "plan_orsec:approuver" not in moi["permissions_delegation"]
    assert s.moi("sg2")["delegation"] is None

    # Il déclenche le plan communal d'Amizour, le gère et le lit (console de crise).
    res = _declencher(client, s, "sg")
    assert res.status_code == 201, res.text
    plan = res.json()
    assert plan["peut_gerer"] is True
    assert any(p["id"] == plan["id"] for p in client.get("/api/plans/actifs", headers=s.h("sg")).json())
    assert client.get(f"/api/plans/{plan['id']}/effectifs", headers=s.h("sg")).status_code == 200
    assert client.get(f"/api/plans/{plan['id']}/tableau-situation", headers=s.h("sg")).status_code == 200
    assert client.get(f"/api/plans/{plan['id']}/main-courante", headers=s.h("sg")).status_code == 200
    assert client.get(f"/api/plans/{plan['id']}/points-superieurs", headers=s.h("sg")).status_code == 200
    assert client.get("/api/interventions", headers=s.h("sg")).status_code == 200
    # L'autorité garde ses droits.
    assert client.get(f"/api/plans/{plan['id']}", headers=s.h("apc")).json()["peut_gerer"] is True
    res = client.post(f"/api/plans/{plan['id']}/phase", headers=s.h("sg"), json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text
    # Journal : l'action est faite « au nom de » l'autorité ; la main courante le dit.
    ligne = _journal("PLAN_DECLENCHE")[-1]
    assert ligne.acteur_id == s.id("sg") and ligne.details["au_nom_de"] == "P/APC d'Amizour"
    assert "au nom du Président de l'APC" in ligne.details["fonction"]
    assert _journal("PLAN_PHASE")[-1].details["au_nom_de_id"] == s.id("apc")

    # Plan d'un autre territoire (El Kseur) : rien.
    autre = _declencher(client, s, "apck").json()
    assert client.get(f"/api/plans/{autre['id']}", headers=s.h("sg")).status_code == 404
    res = client.post(f"/api/plans/{autre['id']}/phase", headers=s.h("sg"), json={"phase": "rehabilitation"})
    assert res.status_code == 403
    # Ni désignations, ni décision ou visa du plan ORSEC, ni nouvelle délégation.
    res = s.designer("sg", "karim", "directeur_module", module=3)
    assert res.status_code == 403, res.text
    assert client.post("/api/plans-orsec/1/decision", headers=s.h("sg"), json={"approuver": True}).status_code == 403
    assert client.post("/api/plans-orsec/1/visa", headers=s.h("sg"), json={}).status_code == 403
    assert _deleguer(client, s, "sg", "sg2").status_code == 403


def test_plus_rien_apres_revocation_ou_expiration(client, admin_token):
    s = _scene(client, admin_token)
    d = _deleguer_ok(client, s, "apc", "sg")
    plan = _declencher(client, s, "sg").json()
    client.post(f"{URL}/{d['id']}/revoquer", headers=s.h("apc"))
    assert s.moi("sg")["delegation"] is None
    assert client.get(f"/api/plans/{plan['id']}", headers=s.h("sg")).status_code == 403
    res = client.post(f"/api/plans/{plan['id']}/phase", headers=s.h("sg"), json={"phase": "rehabilitation"})
    assert res.status_code == 403

    # Nouvelle délégation, puis expirée (fin passée) : plus rien non plus.
    d2 = _deleguer_ok(client, s, "apc", "sg2")
    assert client.get(f"/api/plans/{plan['id']}", headers=s.h("sg2")).json()["peut_gerer"] is True
    with database.new_session() as session:
        session.execute(update(DelegationAutorite).where(DelegationAutorite.id == d2["id"]).values(
            debut=datetime.now(UTC) - timedelta(days=2), fin=datetime.now(UTC) - timedelta(minutes=1)))
        session.commit()
    assert client.get(f"/api/plans/{plan['id']}", headers=s.h("sg2")).status_code == 403
    assert client.get(URL, headers=s.h("apc")).json()[0]["etat"] in ("expiree", "revoquee")
    # Délégation à venir : pas encore de droits.
    _deleguer_ok(client, s, "apc", "sg", jours=3, debut=timedelta(days=1))
    assert client.get(f"/api/plans/{plan['id']}", headers=s.h("sg")).status_code == 403


def test_demandes_au_niveau_superieur_et_traitement_par_les_representants(client, admin_token):
    s = _scene(client, admin_token)
    _deleguer_ok(client, s, "apc", "sg")
    _deleguer_ok(client, s, "wali", "sgw")
    _declencher(client, s, "sg")
    # Le représentant du P/APC demande le plan de wilaya, au nom du P/APC.
    res = client.post("/api/demandes", headers=s.h("sg"), json={"motif": "La crue dépasse la commune."})
    assert res.status_code == 201, res.text
    demande = res.json()
    assert _journal("DEMANDE_CREEE")[-1].details["au_nom_de"] == "P/APC d'Amizour"
    # Le représentant du wali la reçoit, la voit et l'accepte : le plan de wilaya est déclenché.
    assert any(n["objet_id"] == demande["id"] for n in s.notifs("sgw", "DEMANDE_DECLENCHEMENT"))
    assert any(n["objet_id"] == demande["id"] for n in s.notifs("wali", "DEMANDE_DECLENCHEMENT"))
    liste = client.get("/api/demandes", headers=s.h("sgw")).json()
    assert any(d["id"] == demande["id"] and d["peut_traiter"] for d in liste)
    # Le représentant d'une commune ne traite pas une demande adressée à la wilaya.
    assert client.post(f"/api/demandes/{demande['id']}/traiter", headers=s.h("sg"), json={"accepter": True}).status_code in (403, 404)
    res = client.post(f"/api/demandes/{demande['id']}/traiter", headers=s.h("sgw"), json={"accepter": True, "evacuation": EVAC_DECL})
    assert res.status_code == 200, res.text
    assert res.json()["plan"]["niveau"] == "wilaya"
    assert _journal("DEMANDE_ACCEPTEE")[-1].details["au_nom_de"] == "Wali de Béjaïa"


def test_evacuation_et_point_superieur_par_le_representant(client, admin_token):
    s = _scene(client, admin_token)
    _deleguer_ok(client, s, "apc", "sg")
    plan = _declencher(client, s, "sg").json()
    autre = _declencher(client, s, "apck").json()
    evacuation = {"latitude": 36.66, "longitude": 4.9, "rayon_m": 300, "motif_code": "autre",
                  "precision": "Montée rapide des eaux près des habitations.", "consignes": ["point_regroupement"]}
    # Évacuation décidée directement par le représentant, au nom du P/APC.
    res = client.post(f"/api/plans/{plan['id']}/evacuations", headers=s.h("sg"), json=evacuation)
    assert res.status_code == 201, res.text
    assert res.json()["etat"] == "decidee"
    assert _journal("EVACUATION_DECIDEE")[-1].details["au_nom_de"] == "P/APC d'Amizour"
    # Rien sur le plan d'El Kseur.
    assert client.post(f"/api/plans/{autre['id']}/evacuations", headers=s.h("sg"), json=evacuation).status_code in (403, 404)
    # Point de situation de plus envoyé au wali, au nom du P/APC.
    res = client.post(f"/api/plans/{plan['id']}/points-superieurs", headers=s.h("sg"),
                      json={"motif_code": "evolution", "precision": ""})
    assert res.status_code == 201, res.text
    assert _journal("POINT_SUPERIEUR")[-1].details.get("au_nom_de") == "P/APC d'Amizour"


def test_notifications_pendant_la_delegation(client, admin_token):
    s = _scene(client, admin_token)
    d = _deleguer_ok(client, s, "wali", "sgw", motif="absence")
    # Délégation : le représentant et le SG du territoire sont prévenus ; journal.
    assert s.notifs("sgw", "DELEGATION_DONNEE")
    assert _journal("DELEGATION_DONNEE")[-1].details["delegue_id"] == s.id("sgw")
    # Un plan communal met la wilaya en alerte : le wali et son représentant sont prévenus.
    plan = _declencher(client, s, "apc").json()
    assert any(n["objet_id"] == plan["id"] for n in s.notifs("wali", "MISE_EN_ALERTE"))
    assert any(n["objet_id"] == plan["id"] for n in s.notifs("sgw", "MISE_EN_ALERTE"))
    # Après la révocation : plus de notification de crise au représentant.
    client.post(f"{URL}/{d['id']}/revoquer", headers=s.h("wali"))
    assert s.notifs("sgw", "DELEGATION_REVOQUEE")
    assert _journal("DELEGATION_REVOQUEE")[-1].objet_id == d["id"]
    plan2 = _declencher(client, s, "apck").json()
    assert any(n["objet_id"] == plan2["id"] for n in s.notifs("wali", "MISE_EN_ALERTE") + s.notifs("wali", "PLAN_DECLENCHE"))
    assert not any(n["objet_id"] == plan2["id"] for n in s.notifs("sgw"))


# ---------------------------------------------------------------------- relecture des points 3 et 4 (11/12)


def _demander_wilaya(client, s: Scene, cle: str) -> dict:
    res = client.post("/api/demandes", headers=s.h(cle), json={"motif": "La crue dépasse la commune."})
    assert res.status_code == 201, res.text
    return res.json()


def _refuser(client, s: Scene, cle: str, demande_id: int):
    res = client.post(f"/api/demandes/{demande_id}/traiter", headers=s.h(cle),
                      json={"accepter": False, "motif": "Les moyens de la commune suffisent."})
    assert res.status_code == 200, res.text


def test_l_autorite_voit_la_demande_faite_en_son_nom_et_apprend_la_decision(client, admin_token):
    """Demande du plan de wilaya faite par le représentant : le P/APC la voit, la lit et apprend le refus du wali."""
    s = _scene(client, admin_token)
    _deleguer_ok(client, s, "apc", "sg")
    _declencher(client, s, "sg")
    demande = _demander_wilaya(client, s, "sg")
    assert demande["au_nom_de"] == "P/APC d'Amizour"
    assert any(d["id"] == demande["id"] for d in client.get("/api/demandes", headers=s.h("apc")).json())
    res = client.get(f"/api/demandes/{demande['id']}", headers=s.h("apc"))
    assert res.status_code == 200 and res.json()["au_nom_de"] == "P/APC d'Amizour"
    # Le P/APC est prévenu de la demande faite en son nom.
    assert any(n["objet_id"] == demande["id"] for n in s.notifs("apc", "ACTE_REPRESENTANT"))
    # Un compte d'un autre territoire ne la voit pas.
    assert client.get(f"/api/demandes/{demande['id']}", headers=s.h("sgk")).status_code in (403, 404)
    _refuser(client, s, "wali", demande["id"])
    for cle in ("sg", "apc"):
        assert any(n["objet_id"] == demande["id"] for n in s.notifs(cle, "DEMANDE_TRAITEE")), cle


def test_le_representant_suit_la_demande_faite_par_l_autorite_avant_la_delegation(client, admin_token):
    s = _scene(client, admin_token)
    _declencher(client, s, "apc")
    demande = _demander_wilaya(client, s, "apc")
    assert demande["au_nom_de"] is None
    # Avant la délégation, le SG ne la voit pas.
    assert client.get(f"/api/demandes/{demande['id']}", headers=s.h("sg")).status_code in (403, 404)
    _deleguer_ok(client, s, "apc", "sg")
    assert client.get(f"/api/demandes/{demande['id']}", headers=s.h("sg")).status_code == 200
    assert any(d["id"] == demande["id"] for d in client.get("/api/demandes", headers=s.h("sg")).json())
    # Un autre SG d'Amizour, sans délégation, ne la voit toujours pas.
    assert client.get(f"/api/demandes/{demande['id']}", headers=s.h("sg2")).status_code in (403, 404)
    _refuser(client, s, "wali", demande["id"])
    for cle in ("apc", "sg"):
        assert any(n["objet_id"] == demande["id"] for n in s.notifs(cle, "DEMANDE_TRAITEE")), cle


def test_l_autorite_est_prevenue_des_actes_de_son_representant(client, admin_token):
    s = _scene(client, admin_token)
    _deleguer_ok(client, s, "apc", "sg")
    plan = _declencher(client, s, "sg").json()
    actes = s.notifs("apc", "ACTE_REPRESENTANT")
    assert any(n["objet_id"] == plan["id"] and "déclenché" in n["message"] and "SG d'Amizour" in n["message"]
               for n in actes)
    evacuation = {"latitude": 36.66, "longitude": 4.9, "rayon_m": 300, "motif_code": "autre",
                  "precision": "Montée rapide des eaux près des habitations.", "consignes": ["point_regroupement"]}
    res = client.post(f"/api/plans/{plan['id']}/evacuations", headers=s.h("sg"), json=evacuation)
    assert res.status_code == 201, res.text
    assert any(n["objet_id"] == res.json()["id"] and n["message"].startswith("Évacuation décidée")
               for n in s.notifs("apc", "ACTE_REPRESENTANT"))
    res = client.post(f"/api/plans/{plan['id']}/phase", headers=s.h("sg"), json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text
    assert any("relèvement" in n["message"] for n in s.notifs("apc", "ACTE_REPRESENTANT"))
    # Quand l'autorité agit elle-même, rien de tel (El Kseur, sans délégation) ; le représentant n'en reçoit jamais.
    _declencher(client, s, "apck")
    assert s.notifs("apck", "ACTE_REPRESENTANT") == []
    assert s.notifs("sg", "ACTE_REPRESENTANT") == []


def test_dates_de_la_delegation_ramenees_en_utc(client, admin_token):
    """Une date envoyée avec un décalage (+01:00, heure d'Algérie) garde le même instant."""
    s = _scene(client, admin_token)
    alger = timezone(timedelta(hours=1))
    debut = (datetime.now(UTC) + timedelta(hours=1)).astimezone(alger).replace(microsecond=0)
    fin = (datetime.now(UTC) + timedelta(days=2)).astimezone(alger).replace(microsecond=0)
    res = client.post(URL, headers=s.h("apc"), json={"delegue_id": s.id("sg"), "debut": debut.isoformat(),
                                                     "fin": fin.isoformat(), "motif": "deplacement"})
    assert res.status_code == 201, res.text

    def instant(texte: str) -> datetime:
        d = datetime.fromisoformat(texte)
        return d if d.tzinfo is not None else d.replace(tzinfo=UTC)

    for d in (res.json(), client.get(URL, headers=s.h("apc")).json()[0]):
        assert instant(d["debut"]) == debut and instant(d["fin"]) == fin
        assert d["etat"] == "a_venir"
