"""Thème 1 : crise en direct à El Kseur (feu de forêt, plan C4).

Prépare : un signalement de citoyen confirmé par la Protection civile, le plan C4 déclenché par le P/APC avec sa zone
d'évacuation, la tente de la Protection civile (PCO du module 1), une intervention, le circuit PCO → PCF (renfort du
module 2 demandé par le PCO, validé par son PCF, envoyé par le PCF du module 2 ; demande interne servie), un deuxième
renfort validé qui ATTEND la décision du PCF du module 3, une demande interne qui ATTEND le PCF du module 1, des
messages entre PCF et une décision de PCF. Ce qui attend est à faire à l'écran (consignes_1.txt).

Positions et textes : données d'essai, sans donnée des autorités.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, CITOYEN, Api, ErreurPreparation, agent, lancer, pcf, pco  # noqa: E402

TITRE = "thème 1, crise en direct (El Kseur, plan C4)"
# Cercle d'essai (même point que les tests du serveur), sans donnée des autorités.
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "autre",
              "precision": "Zone d'essai évacuée au déclenchement."}
ICI = {"latitude": 36.684, "longitude": 4.851, "source": "carte"}


def _signaler(api: Api, commune_id: int) -> int:
    signalement = api.post("/api/signalements", CITOYEN, form={
        "categorie": "incendie_foret", "description": "Essai : le feu avance vers les maisons du haut du village.",
        "commune_id": str(commune_id), "latitude": "36.6835", "longitude": "4.8512", "source_position": "manuelle",
    })
    api.post(f"/api/signalements/{signalement['id']}/confirmer", pco(1), {"gravite": 3})
    return signalement["id"]


def _renfort(api: Api, intervention_id: int, numero: int, mission: str) -> int:
    reponse = api.post(f"/api/interventions/{intervention_id}/renforts", pco(1), {
        "renforts": [{"module_id": api.module_id(numero), "missions": [{"texte": mission}]}], "urgence": "immediat"})
    appui = next(a for a in reponse["appuis"] if a["module"]["numero"] == numero and a.get("etat") != "acceptee")
    # Circuit PCO → PCF : le PCF de la Protection civile valide la demande de son PCO.
    api.post(f"/api/demandes-renfort/{appui['id']}/valider", pcf(1))
    return appui["id"]


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    el_kseur = api.territoire("El Kseur")

    api.etape("signalement d'un citoyen, confirmé par la Protection civile")
    signalement_id = _signaler(api, el_kseur["id"])

    api.etape("plan C4 déclenché par le P/APC, avec sa zone d'évacuation")
    plan = api.post("/api/plans", APC, {"type_code": "C4", "motif": "Essai : feu de forêt au-dessus du village.",
                                        "evacuation": EVACUATION, "exercice": False})
    plan_id = plan["id"]
    modules = {m["numero"]: m for m in api.get(f"/api/plans/{plan_id}", APC)["modules"]}

    api.etape("tente de la Protection civile installée par son PCO")
    tente = api.post(f"/api/plans/{plan_id}/postes/tentes", pco(1),
                     {"position": ICI, "emplacement": "place_publique", "precision": ""})

    api.etape("intervention de la Protection civile sur le signalement")
    intervention = api.post("/api/interventions", pco(1),
                            {"signalement_id": signalement_id, "agents": [api.id_de(agent(1))]})

    api.etape("renfort du module 2 : demandé par le PCO, validé par son PCF, envoyé par le PCF du module 2")
    renfort_m2 = _renfort(api, intervention["id"], 2, "Fermez la route du col et déviez la circulation.")
    api.post(f"/api/demandes-renfort/{renfort_m2}/envoyer", pcf(2), {"agents": [api.id_de(agent(2))]})

    attente = 3 if 3 in modules else next(n for n in sorted(modules) if n not in (1, 2))
    api.etape(f"renfort du module {attente} validé, en attente de la décision de son PCF (à faire à l'écran)")
    renfort_attente = _renfort(api, intervention["id"], attente, "Dégagez l'accès des engins au chemin forestier.")

    api.etape("demande interne d'agents servie par le PCF du module 1, puis une autre laissée en attente")
    demande = api.post(f"/api/interventions/{intervention['id']}/demandes-internes", pco(1), {
        "nb_agents": 1, "moyens": [], "motif_code": "effectifs_insuffisants", "precision": "Le feu gagne la crête."})
    api.post(f"/api/demandes-internes/{demande['id']}/envoyer", pcf(1),
             {"agents": [api.id_de(agent(1, rang=2))], "moyens": []})
    demande_attente = api.post(f"/api/interventions/{intervention['id']}/demandes-internes", pco(1), {
        "nb_agents": 1, "moyens": [], "motif_code": "releve", "precision": "Relève de l'équipe du matin."})

    api.etape("messages entre PCF du plan")
    url = f"/api/plans/{plan_id}/messages-pcf"
    api.post(url, pcf(2), {"phrase_code": "agents_disponibles", "precision": "Une patrouille libre au col."})
    api.post(url, pcf(1), {"phrase_code": "coordination_terrain", "precision": "Point à la tente dans une heure."})
    api.post(url, pcf(2), {"phrase_code": "bien_recu", "precision": ""})

    api.etape("décision du PCF du module 2, avec les modules concernés")
    api.post(f"/api/plans/{plan_id}/decisions-pcf", pcf(2),
             {"motif_code": "coordonner_modules", "precision": "Barrage filtrant au carrefour nord.", "modules": [1, 2]})

    if not api.get(f"/api/plans/{plan_id}/postes", pco(1))["tentes"]:
        raise ErreurPreparation("la tente de la Protection civile n'apparaît pas dans les postes du plan.")
    return {"plan": f"n° {plan_id} (C4, El Kseur)", "signalement": signalement_id, "tente": tente["id"],
            "intervention": intervention["id"], "renfort en attente": f"n° {renfort_attente} (module {attente})",
            "demande interne en attente": demande_attente["id"]}


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
