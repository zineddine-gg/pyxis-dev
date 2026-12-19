"""Suite 9, tâche 67a : outils métier des modules 4 (communiqués validés par l'autorité), 7 (sites placés sur la carte,
reliés à l'évacuation), 12 (rotations de transport) et 2 et 8 (état des axes avec la consigne au citoyen).

Rien n'est pré-rempli : chaque test saisit lui-même ses données d'essai."""

import pytest

from app.core.messages_ar import MESSAGES_AR
from app.modules.outils_metier.models import CONSIGNES_PAR_ETAT, MODELES_COMMUNIQUE
from tests.conftest import EVAC_DECL, auth

SITES = "/api/hebergement/sites"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _plan(client, demo, exercice: bool = False) -> int:
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feu de forêt près d'El Kseur.",
                            "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notifs(client, token: str, evenement: str) -> list[dict]:
    return [n for n in client.get("/api/notifications?limit=100", headers=auth(token)).json()
            if n["evenement"] == evenement]


# ---------------------------------------------------------------------- modèles : champs vides, rien d'inventé


def test_modeles_n_ont_que_des_champs_vides_en_fr_et_en_ar():
    for code, modele in MODELES_COMMUNIQUE.items():
        assert modele["champs"], code
        for champ in modele["champs"]:
            assert "{" + champ + "}" in modele["fr"] and "{" + champ + "}" in modele["ar"], (code, champ)
        assert any("؀" <= ch <= "ۿ" for ch in modele["ar"])
        # Aucun chiffre écrit d'avance (numéro, capacité, lieu) dans un modèle.
        assert not any(ch.isdigit() for ch in modele["fr"] + modele["ar"])
    assert set(CONSIGNES_PAR_ETAT) == {"ferme", "devie", "degage"}


# ---------------------------------------------------------------------- communiqués (module 4)


def test_communique_redige_par_le_module_4_valide_par_l_autorite_puis_envoye_aux_citoyens(client, demo):
    pid = _plan(client, demo)
    pcf4, apc, citoyen = demo("pcf.m4.elkseur"), demo("apc.elkseur"), demo("citoyen.elkseur")
    corps = {"modele_code": "route_fermee", "champs": {"axe": "Route d'essai A", "deviation": "Route d'essai B"}}
    base = f"/api/plans/{pid}/communiques"
    # Un autre module ou l'autorité ne rédigent pas ; champ manquant ou inconnu refusé.
    assert client.post(base, headers=auth(demo("pcf.m2.elkseur")), json=corps).status_code == 403
    assert client.post(base, headers=auth(apc), json=corps).status_code == 403
    assert client.post(base, headers=auth(pcf4), json={**corps, "champs": {"axe": "Route A"}}).status_code == 422
    assert client.post(base, headers=auth(pcf4), json={**corps, "champs": {**corps["champs"], "x": "y"}}).status_code == 422
    res = client.post(base, headers=auth(pcf4), json=corps)
    assert res.status_code == 201, res.text
    c = res.json()
    assert c["etat"] == "a_valider" and "Route d'essai A" in c["texte_fr"] and "Route d'essai A" in c["texte_ar"]
    assert _notifs(client, apc, "COMMUNIQUE_A_VALIDER")
    # Rien n'est envoyé avant la validation.
    assert client.get("/api/situation/outils", headers=auth(citoyen)).json()["communiques"] == []

    # Le module 4 ne valide pas ; un module non concerné ne lit pas.
    assert client.post(f"/api/communiques/{c['id']}/valider", headers=auth(pcf4)).status_code == 403
    assert client.get(base, headers=auth(demo("pcf.m2.elkseur"))).status_code == 403
    liste = client.get(base, headers=auth(apc)).json()
    assert liste["peut_valider"] and not liste["peut_rediger"] and len(liste["communiques"]) == 1
    assert client.get(base, headers=auth(demo("resp.m1.elkseur"))).status_code == 200

    res = client.post(f"/api/communiques/{c['id']}/valider", headers=auth(apc))
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "envoye" and res.json()["nb_citoyens"] >= 1
    assert client.post(f"/api/communiques/{c['id']}/valider", headers=auth(apc)).status_code == 409
    officiels = _notifs(client, citoyen, "COMMUNIQUE_OFFICIEL")
    assert officiels and "Route d'essai A" in officiels[0]["message"] and officiels[0]["message_ar"]
    assert _notifs(client, pcf4, "COMMUNIQUE_DECIDE")
    vue = client.get("/api/situation/outils", headers=auth(citoyen)).json()
    assert [x["id"] for x in vue["communiques"]] == [c["id"]] and vue["communiques"][0]["texte_ar"]


def test_communique_avec_sms_utilise_l_evenement_des_consignes_et_dementi_refuse(client, demo):
    pid = _plan(client, demo)
    pcf4, apc, citoyen = demo("pcf.m4.elkseur"), demo("apc.elkseur"), demo("citoyen.elkseur")
    base = f"/api/plans/{pid}/communiques"
    sms = client.post(base, headers=auth(pcf4), json={"modele_code": "site_ouvert", "champs": {"site": "Site d'essai"},
                                                      "sms": True}).json()
    client.post(f"/api/communiques/{sms['id']}/valider", headers=auth(apc))
    assert any("Site d'essai" in n["message"] for n in _notifs(client, citoyen, "CONSIGNES"))

    dementi = client.post(base, headers=auth(pcf4), json={
        "modele_code": "dementi", "champs": {"rumeur": "Rumeur d'essai", "information": "Information d'essai."},
    }).json()
    assert dementi["texte_fr"].startswith("Information officielle")
    refus = f"/api/communiques/{dementi['id']}/refuser"
    assert client.post(refus, headers=auth(apc), json={"motif_code": "inconnu"}).status_code == 422
    assert client.post(refus, headers=auth(apc), json={"motif_code": "autre"}).status_code == 400
    res = client.post(refus, headers=auth(apc), json={"motif_code": "a_reformuler"})
    assert res.status_code == 200 and res.json()["etat"] == "refuse"
    assert all("Rumeur d'essai" not in n["message"] for n in _notifs(client, citoyen, "COMMUNIQUE_OFFICIEL"))
    assert any("refusé" in n["message"] for n in _notifs(client, pcf4, "COMMUNIQUE_DECIDE"))


def test_communique_d_exercice_jamais_envoye_aux_citoyens(client, demo):
    pid = _plan(client, demo, exercice=True)
    pcf4, apc, citoyen = demo("pcf.m4.elkseur"), demo("apc.elkseur"), demo("citoyen.elkseur")
    c = client.post(f"/api/plans/{pid}/communiques", headers=auth(pcf4),
                    json={"modele_code": "numero_utile", "champs": {"service": "Service d'essai", "numero": "0000"}}).json()
    assert c["exercice"]
    res = client.post(f"/api/communiques/{c['id']}/valider", headers=auth(apc))
    assert res.status_code == 200 and res.json()["nb_citoyens"] == 0
    assert _notifs(client, citoyen, "COMMUNIQUE_OFFICIEL") == []
    assert client.get("/api/situation/outils", headers=auth(citoyen)).json()["communiques"] == []
    assert all(n["message"].startswith("[EXERCICE]") for n in _notifs(client, apc, "COMMUNIQUE_A_VALIDER"))


# ---------------------------------------------------------------------- module 7 : position et lien à l'évacuation


def _site(client, demo, nom: str = "Salle d'essai", capacite: int = 100) -> int:
    res = client.post(SITES, headers=auth(demo("pcf.m7.elkseur")),
                      json={"nom": nom, "capacite": capacite, "source_document": "Document d'essai, réf. test"})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_site_place_sur_la_carte_et_relie_a_l_evacuation(client, demo):
    pcf7, pco7, apc = demo("pcf.m7.elkseur"), demo("resp.m7.elkseur"), demo("apc.elkseur")
    site_id = _site(client, demo)
    pos = f"{SITES}/{site_id}/position"
    assert client.put(pos, headers=auth(pco7), json={"latitude": 36.68, "longitude": 4.85}).status_code == 403
    assert client.put(pos, headers=auth(pcf7), json={"latitude": 120, "longitude": 4.85}).status_code == 422
    res = client.put(pos, headers=auth(pcf7), json={"latitude": 36.68, "longitude": 4.85})
    assert res.status_code == 200 and res.json()["latitude"] == 36.68

    pid = _plan(client, demo)
    evac = client.get(f"/api/plans/{pid}/evacuations", headers=auth(apc)).json()[0]
    lien = f"/api/plans/{pid}/hebergement/{site_id}/evacuations"
    corps = {"evacuation_id": evac["id"], "personnes_prevues": 30}
    assert client.post(lien, headers=auth(pco7), json=corps).status_code == 409  # site pas encore ouvert
    assert client.post(f"/api/plans/{pid}/hebergement/{site_id}/ouvrir", headers=auth(pco7)).status_code == 200
    assert client.post(lien, headers=auth(demo("resp.m1.elkseur")), json=corps).status_code == 403
    assert client.post(lien, headers=auth(pco7), json={**corps, "personnes_prevues": 500}).status_code == 422
    assert client.post(lien, headers=auth(pco7), json={**corps, "evacuation_id": 999999}).status_code == 404
    res = client.post(lien, headers=auth(pco7), json=corps)
    assert res.status_code == 201, res.text
    assert client.post(lien, headers=auth(pco7), json=corps).status_code == 409
    liens = client.get(f"/api/plans/{pid}/evacuations-sites", headers=auth(apc)).json()
    assert [(x["evacuation_id"], x["site_id"], x["personnes_prevues"]) for x in liens] == [(evac["id"], site_id, 30)]
    assert client.get(f"/api/plans/{pid}/evacuations-sites", headers=auth(demo("pcf.m2.elkseur"))).status_code == 403

    # Le citoyen voit le site ouvert placé sur la carte, avec les places libres (chiffres seulement).
    vue = client.get("/api/situation/outils", headers=auth(demo("citoyen.elkseur"))).json()
    assert [(s["id"], s["latitude"], s["places_libres"]) for s in vue["sites"]] == [(site_id, 36.68, 100)]

    assert client.post(f"/api/evacuations-sites/{res.json()['id']}/retirer", headers=auth(pco7)).status_code == 204
    assert client.get(f"/api/plans/{pid}/evacuations-sites", headers=auth(apc)).json() == []


# ---------------------------------------------------------------------- rotations (module 12)


def test_rotations_de_transport_vers_un_site_ouvert(client, demo):
    pco7, pcf12, apc = demo("resp.m7.elkseur"), demo("pcf.m12.elkseur"), demo("apc.elkseur")
    site_id = _site(client, demo)
    pid = _plan(client, demo)
    base = f"/api/plans/{pid}/rotations"
    corps = {"site_id": site_id, "depart": "Point de départ d'essai", "personnes": 40, "vehicules": 2}
    assert client.post(base, headers=auth(pcf12), json=corps).status_code == 409  # site fermé
    client.post(f"/api/plans/{pid}/hebergement/{site_id}/ouvrir", headers=auth(pco7))
    assert client.post(base, headers=auth(pco7), json=corps).status_code == 403
    assert client.post(base, headers=auth(pcf12), json={**corps, "personnes": 0}).status_code == 422
    evac = client.get(f"/api/plans/{pid}/evacuations", headers=auth(apc)).json()[0]
    res = client.post(base, headers=auth(pcf12), json={**corps, "evacuation_id": evac["id"]})
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    assert client.post(f"/api/rotations/{rid}/arriver", headers=auth(pcf12)).status_code == 409
    assert client.post(f"/api/rotations/{rid}/partir", headers=auth(pco7)).status_code == 403
    assert client.post(f"/api/rotations/{rid}/partir", headers=auth(pcf12)).json()["etat"] == "en_route"
    assert client.post(f"/api/rotations/{rid}/arriver", headers=auth(pcf12)).json()["etat"] == "arrivee"
    assert client.post(f"/api/rotations/{rid}/annuler", headers=auth(pcf12),
                       json={"motif_code": "plus_necessaire"}).status_code == 409

    autre = client.post(base, headers=auth(pcf12), json=corps).json()
    res = client.post(f"/api/rotations/{autre['id']}/annuler", headers=auth(pcf12), json={"motif_code": "site_plein"})
    assert res.status_code == 200 and res.json()["etat"] == "annulee"
    # Le module 7 lit les rotations vers ses sites ; un module non concerné non.
    assert len(client.get(base, headers=auth(pco7)).json()["rotations"]) == 2
    assert client.get(base, headers=auth(demo("pcf.m2.elkseur"))).status_code == 403


# ---------------------------------------------------------------------- axes (modules 2 et 8)


def test_etat_des_axes_avec_consigne_au_citoyen(client, demo):
    pcf2, pcf8, apc, citoyen = (demo("pcf.m2.elkseur"), demo("pcf.m8.elkseur"), demo("apc.elkseur"),
                                demo("citoyen.elkseur"))
    pid = _plan(client, demo)
    base = f"/api/plans/{pid}/axes"
    trace = [[36.68, 4.85], [36.69, 4.86]]
    corps = {"nom": "Axe d'essai", "points": trace, "etat": "ferme", "consigne_code": "eviter_axe"}
    assert client.post(base, headers=auth(demo("pcf.m4.elkseur")), json=corps).status_code == 403
    assert client.post(base, headers=auth(pcf2), json={**corps, "points": [[36.68, 4.85]]}).status_code == 422
    assert client.post(base, headers=auth(pcf2), json={**corps, "consigne_code": "circulation_retablie"}).status_code == 422
    res = client.post(base, headers=auth(pcf2), json=corps)
    assert res.status_code == 201, res.text
    axe = res.json()
    assert axe["module_numero"] == 2 and axe["consigne_ar"]

    vue = client.get("/api/situation/outils", headers=auth(citoyen)).json()
    assert [(a["id"], a["etat"]) for a in vue["axes"]] == [(axe["id"], "ferme")]

    etat = f"/api/axes/{axe['id']}/etat"
    # Seul le module qui a saisi l'axe en change l'état ; une déviation exige son itinéraire.
    assert client.post(etat, headers=auth(pcf8), json={"etat": "degage", "consigne_code": "circulation_retablie"}).status_code == 403
    assert client.post(etat, headers=auth(pcf2), json={"etat": "devie", "consigne_code": "suivre_deviation"}).status_code == 422
    res = client.post(etat, headers=auth(pcf2), json={"etat": "devie", "deviation": "Déviation d'essai",
                                                     "consigne_code": "suivre_deviation"})
    assert res.status_code == 200 and res.json()["deviation"] == "Déviation d'essai"
    res = client.post(etat, headers=auth(pcf2), json={"etat": "degage", "deviation": "x",
                                                     "consigne_code": "circulation_retablie"})
    assert res.status_code == 200 and res.json()["deviation"] == ""
    assert client.get("/api/situation/outils", headers=auth(citoyen)).json()["axes"] == []

    lecture = client.get(base, headers=auth(pcf8)).json()
    assert lecture["peut_ecrire"] and lecture["module_numero"] == 8 and len(lecture["axes"]) == 1
    assert not client.get(base, headers=auth(apc)).json()["peut_ecrire"]
    assert client.get(base, headers=auth(demo("pcf.m4.elkseur"))).status_code == 403


def test_outils_en_lecture_seule_apres_la_levee_et_hors_territoire(client, demo):
    from tests.levee import remettre_comptes_rendus

    pid = _plan(client, demo)
    pcf2, apc = demo("pcf.m2.elkseur"), demo("apc.elkseur")
    corps = {"nom": "Axe d'essai", "points": [[36.68, 4.85], [36.69, 4.86]], "etat": "ferme", "consigne_code": "eviter_axe"}
    # Hors territoire : le plan n'est pas visible.
    assert client.post(f"/api/plans/{pid}/axes", headers=auth(demo("pcf.m2.bejaia")), json=corps).status_code in (403, 404)
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Situation revenue à la normale."}).status_code == 200
    assert client.post(f"/api/plans/{pid}/axes", headers=auth(pcf2), json=corps).status_code == 409
    assert client.get(f"/api/plans/{pid}/axes", headers=auth(apc)).status_code == 200


def test_droits_des_onglets_par_compte(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/outils/droits"
    apc = client.get(url, headers=auth(demo("apc.elkseur"))).json()
    assert apc["valider_communiques"] and apc["communiques"] == {"lire": True, "ecrire": False}
    pc = client.get(url, headers=auth(demo("resp.m1.elkseur"))).json()
    assert all(pc[k]["lire"] and not pc[k]["ecrire"] for k in ("communiques", "axes", "rotations", "evacuations_sites"))
    m4 = client.get(url, headers=auth(demo("pcf.m4.elkseur"))).json()
    assert m4["communiques"] == {"lire": True, "ecrire": True} and not m4["axes"]["lire"]
    m12 = client.get(url, headers=auth(demo("pcf.m12.elkseur"))).json()
    assert m12["rotations"]["ecrire"] and m12["evacuations_sites"] == {"lire": True, "ecrire": False}
    assert client.get(url, headers=auth(demo("pcf.m2.bejaia"))).status_code == 404


def test_messages_des_outils_en_arabe():
    for texte in ("Modèle de communiqué inconnu.", "Seul le module qui a saisi cet axe en change l'état.",
                  "Communiqué officiel : {0}", "Position invalide."):
        assert texte in MESSAGES_AR
