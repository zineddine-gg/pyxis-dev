"""Suite 9, tâche 67b : outils métier des modules 6, 9 et 11 (état des réseaux par secteur, qualité de l'eau reliée à la
consigne au citoyen), 5 et 9 (points de distribution), 3 (places à l'hôpital et évacuations sanitaires, en chiffres
seulement, loi 18-07) et 13 (recensement des dégâts, coûts et rapport du module).

Rien n'est pré-rempli : chaque test saisit lui-même ses données d'essai."""

import pytest

from app.core.messages_ar import MESSAGES_AR
from app.modules.outils_metier.models_terrain import (
    CONSIGNES_EAU,
    EvacuationSanitaire,
    PlacesHopital,
)
from tests.conftest import EVAC_DECL, auth
from tests.levee import remettre_comptes_rendus


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _plan(client, demo, exercice: bool = False) -> int:
    # C1 (séisme) mobilise les 13 modules en urgence.
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={"evacuation": EVAC_DECL, "type_code": "C1", "motif": "Secousse ressentie à El Kseur.",
                            "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


# ---------------------------------------------------------------------- réseaux (modules 6, 9, 11)


def test_etat_des_reseaux_par_secteur_seul_le_module_du_reseau_ecrit(client, demo):
    pid = _plan(client, demo)
    base = f"/api/plans/{pid}/reseaux"
    pcf6, pcf9, pcf11 = demo("pcf.m6.elkseur"), demo("pcf.m9.elkseur"), demo("pcf.m11.elkseur")
    elec = {"reseau": "electricite", "secteur": "Secteur d'essai 1", "etat": "coupe", "foyers_touches": 120}
    # Le module 9 ne tient pas l'électricité ; l'autorité ne fait que lire.
    assert client.post(base, headers=auth(pcf9), json=elec).status_code == 403
    assert client.post(base, headers=auth(demo("apc.elkseur")), json=elec).status_code == 403
    res = client.post(base, headers=auth(pcf6), json=elec)
    assert res.status_code == 201, res.text
    r = res.json()
    assert r["module_numero"] == 6 and r["qualite"] is None and r["consigne_fr"] == ""
    # Même secteur deux fois : 409 ; la qualité ne concerne que l'eau.
    assert client.post(base, headers=auth(pcf6), json=elec).status_code == 409
    assert client.post(base, headers=auth(pcf6), json={**elec, "secteur": "Secteur 2", "qualite": "potable"}).status_code == 422
    # Télécommunications : module 11.
    tel = {"reseau": "telecom", "secteur": "Secteur d'essai 1", "etat": "perturbe"}
    assert client.post(base, headers=auth(pcf6), json=tel).status_code == 403
    assert client.post(base, headers=auth(pcf11), json=tel).status_code == 201
    # Changer l'état : seul le module du réseau.
    assert client.post(f"/api/reseaux/{r['id']}/etat", headers=auth(pcf11), json={"etat": "normal"}).status_code == 403
    res = client.post(f"/api/reseaux/{r['id']}/etat", headers=auth(pcf6), json={"etat": "normal", "foyers_touches": 0})
    assert res.status_code == 200 and res.json()["etat"] == "normal"
    # Lecture : autorité, Protection civile, modules des réseaux ; pas un autre module.
    assert client.get(base, headers=auth(demo("apc.elkseur"))).json()["reseaux_ecriture"] == []
    assert client.get(base, headers=auth(demo("resp.m1.elkseur"))).status_code == 200
    assert client.get(base, headers=auth(pcf6)).json()["reseaux_ecriture"] == ["electricite", "gaz"]
    assert client.get(base, headers=auth(demo("pcf.m4.elkseur"))).status_code == 403


def test_qualite_de_l_eau_reliee_a_la_consigne_au_citoyen(client, demo):
    pid = _plan(client, demo)
    base = f"/api/plans/{pid}/reseaux"
    pcf9, citoyen = demo("pcf.m9.elkseur"), demo("citoyen.elkseur")
    eau = {"reseau": "eau", "secteur": "Secteur d'essai 1", "etat": "perturbe"}
    assert client.post(base, headers=auth(pcf9), json=eau).status_code == 422  # qualité obligatoire pour l'eau
    res = client.post(base, headers=auth(pcf9), json={**eau, "qualite": "a_bouillir"})
    assert res.status_code == 201, res.text
    r = res.json()
    assert r["consigne_fr"] == CONSIGNES_EAU["a_bouillir"]["fr"] and r["consigne_ar"] == CONSIGNES_EAU["a_bouillir"]["ar"]
    vue = client.get("/api/situation/outils", headers=auth(citoyen)).json()
    assert [e["secteur"] for e in vue["eau"]] == ["Secteur d'essai 1"]
    assert vue["eau"][0]["consigne_fr"] == CONSIGNES_EAU["a_bouillir"]["fr"]
    # Eau redevenue potable : plus de consigne chez le citoyen.
    client.post(f"/api/reseaux/{r['id']}/etat", headers=auth(pcf9), json={"etat": "normal", "qualite": "potable"})
    assert client.get("/api/situation/outils", headers=auth(citoyen)).json()["eau"] == []
    # Les consignes sont fermées, sans chiffre ni numéro, en français et en arabe.
    for c in CONSIGNES_EAU.values():
        assert c["fr"] and any("؀" <= ch <= "ۿ" for ch in c["ar"]) and not any(ch.isdigit() for ch in c["fr"] + c["ar"])


# ---------------------------------------------------------------------- distribution (modules 5 et 9)


def test_points_de_distribution_sur_la_carte(client, demo):
    pid = _plan(client, demo)
    base = f"/api/plans/{pid}/distributions"
    pcf5, pcf9, citoyen = demo("pcf.m5.elkseur"), demo("pcf.m9.elkseur"), demo("citoyen.elkseur")
    point = {"nom": "Point d'essai A", "nature": "vivres", "latitude": 36.6, "longitude": 4.9}
    # Le module 9 ne distribue que de l'eau ; un autre module n'écrit pas ; la position est obligatoire.
    assert client.post(base, headers=auth(pcf9), json=point).status_code == 403
    assert client.post(base, headers=auth(demo("pcf.m6.elkseur")), json=point).status_code == 403
    assert client.post(base, headers=auth(pcf5), json={**point, "latitude": 120}).status_code == 422
    res = client.post(base, headers=auth(pcf5), json=point)
    assert res.status_code == 201, res.text
    p = res.json()
    assert p["ouvert"] and p["personnes_servies"] == 0 and p["module_numero"] == 5
    eau = client.post(base, headers=auth(pcf9), json={**point, "nom": "Citerne d'essai", "nature": "eau"})
    assert eau.status_code == 201
    assert client.get(base, headers=auth(pcf9)).json()["natures_ecriture"] == ["eau"]
    assert client.get(base, headers=auth(pcf5)).json()["natures_ecriture"] == ["eau", "vivres", "non_alimentaire"]
    # Le citoyen voit les points ouverts.
    vue = client.get("/api/situation/outils", headers=auth(citoyen)).json()
    assert {d["nom"] for d in vue["distributions"]} == {"Point d'essai A", "Citerne d'essai"}
    # Seul le module qui a ouvert le point le tient à jour ; fermé, il disparaît chez le citoyen.
    assert client.post(f"/api/distributions/{p['id']}/etat", headers=auth(pcf9),
                       json={"ouvert": False, "personnes_servies": 10}).status_code == 403
    res = client.post(f"/api/distributions/{p['id']}/etat", headers=auth(pcf5), json={"ouvert": False, "personnes_servies": 40})
    assert res.status_code == 200 and res.json()["personnes_servies"] == 40 and not res.json()["ouvert"]
    vue = client.get("/api/situation/outils", headers=auth(citoyen)).json()
    assert [d["nom"] for d in vue["distributions"]] == ["Citerne d'essai"]


# ---------------------------------------------------------------------- santé (module 3), en chiffres seulement


def test_places_a_l_hopital_et_evacuations_sanitaires_en_chiffres_sans_nom(client, demo, db):
    pid = _plan(client, demo)
    pcf3, apc = demo("pcf.m3.elkseur"), demo("apc.elkseur")
    hopital = {"etablissement": "Établissement d'essai", "lits_total": 50, "lits_libres": 12}
    assert client.post(f"/api/plans/{pid}/sante/hopitaux", headers=auth(apc), json=hopital).status_code == 403
    assert client.post(f"/api/plans/{pid}/sante/hopitaux", headers=auth(pcf3),
                       json={**hopital, "lits_libres": 60}).status_code == 422
    res = client.post(f"/api/plans/{pid}/sante/hopitaux", headers=auth(pcf3), json=hopital)
    assert res.status_code == 201, res.text
    h = res.json()
    assert client.post(f"/api/plans/{pid}/sante/hopitaux", headers=auth(pcf3), json=hopital).status_code == 409
    res = client.post(f"/api/plans/{pid}/sante/evacuations", headers=auth(pcf3),
                      json={"hopital_id": h["id"], "depart": "Lieu d'essai", "blesses": 3})
    assert res.status_code == 201, res.text
    e = res.json()
    assert e["etat"] == "en_route" and e["blesses"] == 3
    assert client.post(f"/api/plans/{pid}/sante/evacuations", headers=auth(pcf3),
                       json={"hopital_id": h["id"], "depart": "Lieu", "blesses": 0}).status_code == 422
    vue = client.get(f"/api/plans/{pid}/sante", headers=auth(apc)).json()
    assert (vue["lits_total"], vue["lits_libres"], vue["blesses_en_route"]) == (50, 12, 3) and not vue["peut_ecrire"]
    assert client.post(f"/api/sante/evacuations/{e['id']}/arriver", headers=auth(pcf3)).json()["etat"] == "arrivee"
    assert client.post(f"/api/sante/evacuations/{e['id']}/arriver", headers=auth(pcf3)).status_code == 409
    assert client.post(f"/api/sante/hopitaux/{h['id']}/places", headers=auth(pcf3),
                       json={"lits_total": 50, "lits_libres": 9}).json()["lits_libres"] == 9
    # Un autre module ne lit pas.
    assert client.get(f"/api/plans/{pid}/sante", headers=auth(demo("pcf.m5.elkseur"))).status_code == 403
    # Loi 18-07 : aucune colonne pour le nom, le prénom ou l'état de santé d'une personne.
    colonnes = {c.name for c in PlacesHopital.__table__.columns} | {c.name for c in EvacuationSanitaire.__table__.columns}
    assert not colonnes & {"nom", "prenom", "nom_patient", "patient", "diagnostic", "age", "telephone"}
    assert set(e) == {"id", "reference", "hopital_id", "etablissement", "depart", "blesses", "etat", "cree_le", "arrive_le"}


# ---------------------------------------------------------------------- dégâts (module 13)


def test_recensement_des_degats_couts_et_rapport_du_module(client, demo):
    pid = _plan(client, demo)
    pcf13, apc = demo("pcf.m13.elkseur"), demo("apc.elkseur")
    base = f"/api/plans/{pid}/degats"
    ligne = {"lieu": "Quartier d'essai", "categorie": "habitations", "gravite": "graves", "nombre": 4, "cout_estime": 2_000_000}
    assert client.post(base, headers=auth(apc), json=ligne).status_code == 403
    # Rapport sans recensement : refusé.
    assert client.post(f"{base}/rapport", headers=auth(pcf13), json={}).status_code == 409
    d = client.post(base, headers=auth(pcf13), json=ligne).json()
    client.post(base, headers=auth(pcf13), json={**ligne, "gravite": "legers", "nombre": 10, "cout_estime": None})
    client.post(base, headers=auth(pcf13), json={**ligne, "categorie": "routes_ouvrages", "nombre": 1, "cout_estime": 500_000})
    assert client.post(base, headers=auth(pcf13), json={**ligne, "categorie": "inconnue"}).status_code == 422
    vue = client.get(base, headers=auth(apc)).json()
    t = vue["totaux"]
    assert t["nombre_total"] == 15 and t["cout_total"] == 2_500_000 and t["lignes_sans_cout"] == 1
    assert t["par_categorie"]["habitations"]["par_gravite"] == {"graves": 4, "legers": 10}
    # Correction d'une ligne par le module 13.
    res = client.post(f"/api/degats/{d['id']}", headers=auth(pcf13), json={"gravite": "detruit", "nombre": 5, "cout_estime": 3_000_000})
    assert res.status_code == 200 and res.json()["gravite"] == "detruit"
    # Rapport remis : copie des totaux, autorité prévenue.
    res = client.post(f"{base}/rapport", headers=auth(pcf13), json={"observation": "Recensement d'essai."})
    assert res.status_code == 201, res.text
    assert res.json()["totaux"]["cout_total"] == 3_500_000
    notifs = [n for n in client.get("/api/notifications?limit=100", headers=auth(apc)).json()
              if n["evenement"] == "DEGATS_RAPPORT_REMIS"]
    assert notifs and notifs[0]["message_ar"]
    assert len(client.get(base, headers=auth(apc)).json()["rapports"]) == 1


# ---------------------------------------------------------------------- droits communs


def test_lecture_seule_apres_la_levee_et_rien_chez_le_citoyen_pendant_un_exercice(client, demo):
    pid = _plan(client, demo)
    pcf9 = demo("pcf.m9.elkseur")
    res = client.post(f"/api/plans/{pid}/reseaux", headers=auth(pcf9),
                      json={"reseau": "eau", "secteur": "Secteur d'essai", "etat": "coupe", "qualite": "non_potable"})
    rid = res.json()["id"]
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(demo("apc.elkseur")), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(demo("apc.elkseur")),
                       json={"motif": "Situation revenue à la normale."}).status_code == 200
    assert client.post(f"/api/reseaux/{rid}/etat", headers=auth(pcf9), json={"etat": "normal", "qualite": "potable"}).status_code == 409
    assert client.get(f"/api/plans/{pid}/reseaux", headers=auth(pcf9)).json()["reseaux_ecriture"] == []
    # Hors territoire : 403 ou 404.
    assert client.get(f"/api/plans/{pid}/reseaux", headers=auth(demo("pcf.m2.bejaia"))).status_code in (403, 404)

    # Exercice : les outils marchent, le citoyen ne voit rien.
    ex = _plan(client, demo, exercice=True)
    client.post(f"/api/plans/{ex}/distributions", headers=auth(demo("pcf.m5.elkseur")),
                json={"nom": "Point d'exercice", "nature": "vivres", "latitude": 36.6, "longitude": 4.9})
    assert client.get(f"/api/plans/{ex}/distributions", headers=auth(demo("apc.elkseur"))).json()["points"]
    assert client.get("/api/situation/outils", headers=auth(demo("citoyen.elkseur"))).json()["distributions"] == []


def test_droits_des_outils_de_la_tache_67b(client, demo):
    pid = _plan(client, demo)
    d = client.get(f"/api/plans/{pid}/outils/droits", headers=auth(demo("pcf.m3.elkseur"))).json()
    assert d["sante"] == {"lire": True, "ecrire": True} and d["degats"]["lire"] is False and d["reseaux"]["lire"] is False
    d = client.get(f"/api/plans/{pid}/outils/droits", headers=auth(demo("apc.elkseur"))).json()
    assert all(d[k] == {"lire": True, "ecrire": False} for k in ("reseaux", "distributions", "sante", "degats"))
    d = client.get(f"/api/plans/{pid}/outils/droits", headers=auth(demo("pcf.m13.elkseur"))).json()
    assert d["degats"] == {"lire": True, "ecrire": True} and d["sante"]["lire"] is False


def test_messages_de_la_tache_67b_en_arabe():
    for texte in (
        "Le module 9 ne distribue que de l'eau.",
        "Les lits libres ne peuvent pas dépasser le nombre de lits.",
        "Seuls le PCF et le PCO du module 3 tiennent les places à l'hôpital et les évacuations sanitaires.",
        "Rapport du module 13 sur les dégâts remis ({0}).",
    ):
        assert MESSAGES_AR.get(texte)
