"""Affichage des alertes de la cascade : le serveur renvoie l'alerte de la wilaya (niveau supérieur d'une commune
sinistrée) comme une alerte de la WILAYA, jamais comme une alerte de chacune de ses communes. Le front l'affiche en
bandeau (sans colorier la wilaya ni ses communes) et ne colorie que les communes réellement en alerte.

Communes de test : A voisine de B et E ; C et D ne sont pas voisines de A. Toutes dans la wilaya de Béjaïa."""

from tests.conftest import EVAC_DECL, auth, territoire_id


def _alertes(client, token):
    return {(a["territoire"]["nom"], a["territoire"]["niveau"]) for a in
            client.get("/api/alertes-territoires", headers=auth(token)).json()}


def test_l_alerte_de_la_wilaya_n_est_pas_propagee_aux_communes(client, demo):
    res = client.post("/api/plans", headers=auth(demo("apc.a")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt au-dessus du village."})
    assert res.status_code == 201, res.text
    plan_a = res.json()["id"]

    # Le wali voit la wilaya (niveau « wilaya ») et les seules communes voisines de A.
    assert _alertes(client, demo("wali")) == {
        ("Commune B (test)", "commune"), ("Commune E (test)", "commune"), ("Béjaïa", "wilaya"),
    }
    # Le maire de C (non voisine) ne reçoit que l'alerte de la wilaya, au niveau de la wilaya : aucune commune.
    assert _alertes(client, demo("apc.c")) == {("Béjaïa", "wilaya")}
    # Même chose pour la route publique : la wilaya une seule fois, au niveau « wilaya ».
    publique = client.get("/api/situation/publique").json()
    niveaux = {(a["territoire"]["nom"], a["territoire"]["niveau"]) for a in publique["alertes"]}
    assert ("Béjaïa", "wilaya") in niveaux
    assert not any(nom in ("Commune C (test)", "Commune D (test)") for nom, _ in niveaux)

    # Bandeau du citoyen : une commune non voisine n'est pas « en alerte » parce que sa wilaya l'est.
    citoyen = demo("citoyen.a")
    for lettre, en_alerte in (("C", False), ("D", False), ("B", True), ("E", True)):
        cid = territoire_id(client, citoyen, f"Commune {lettre} (test)")
        situation = client.get("/api/situation", headers=auth(citoyen), params={"commune_id": cid}).json()
        assert situation["plan"] is None
        assert situation["en_alerte"] is en_alerte, lettre
        if en_alerte:
            assert situation["alerte_source"]["id"] == plan_a
