"""Thème 7 : l'interface en arabe, parcours complet (El Kseur, inondation, plan C2).

La langue se choisit à l'écran (menu de la langue, gardé par le navigateur) : le script prépare des données qui font
passer par tous les écrans du parcours, que le testeur ouvre en arabe (consignes_7.txt) :
- un signalement de citoyen écrit en arabe, NON confirmé (le PCO le confirme à l'écran) ;
- un plan C2 déclenché par le P/APC avec sa zone d'évacuation, le module 2 engagé par son PCF, un appel d'agent
  confirmé, un point de situation du PCO, un message entre PCF, une demande interne qui attend le PCF du module 1 ;
- le plan ORSEC de la commune rempli (fiches validées), toujours en arabe à l'écran et à l'impression.

Le script vérifie que chaque notification reçue par les comptes du parcours a sa version arabe : une notification
sans version arabe s'afficherait en français dans l'interface arabe.
Positions et textes : données d'essai, sans donnée des autorités.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, CITOYEN, SG, Api, ErreurPreparation, agent, lancer, pcf, pco  # noqa: E402
from theme5_plan_orsec import plan_rempli, redacteur_commune  # noqa: E402

TITRE = "thème 7, interface en arabe (El Kseur, plan C2)"
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "montee_eaux",
              "consignes": ["point_regroupement"], "precision": ""}
# Comptes du parcours dont on lit les notifications.
COMPTES = (CITOYEN, APC, SG, pco(1), pcf(1), pcf(2), agent(1))


def sans_arabe(api: Api) -> list[str]:
    """Notifications des comptes du parcours qui n'ont pas de version arabe."""
    manquantes = []
    for compte in COMPTES:
        for note in api.get("/api/notifications", compte, params={"limit": 200}):
            if not (note.get("message_ar") or "").strip():
                manquantes.append(f"{compte} · {note['evenement']} · {note['message'][:80]}")
    return manquantes


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    el_kseur = api.territoire("El Kseur")

    api.etape("signalement d'un citoyen écrit en arabe, laissé à confirmer par le PCO")
    signalement = api.post("/api/signalements", CITOYEN, form={
        "categorie": "inondation", "description": "تجربة: المياه ترتفع في الشارع السفلي قرب المدرسة.",
        "commune_id": str(el_kseur["id"]), "latitude": "36.6829", "longitude": "4.8531", "source_position": "manuelle",
    })

    api.etape("plan C2 déclenché par le P/APC, module 2 engagé, appel d'un agent confirmé")
    plan = api.post("/api/plans", APC, {"type_code": "C2", "motif": "تجربة: فيضان في الحي السفلي.",
                                        "evacuation": EVACUATION, "exercice": False})
    plan_id = plan["id"]
    modules = {m["numero"]: m for m in api.get(f"/api/plans/{plan_id}", APC)["modules"]}
    if modules.get(2, {}).get("etat") == "en_attente":
        api.post(f"/api/plans/{plan_id}/modules/2/engager", pcf(2), {"motif_code": "besoin_pc"})
    appels = [a for a in api.get("/api/agents/moi/appels", agent(1)) if a.get("etat") == "appele"]
    if appels:
        api.post(f"/api/participations/{appels[0]['id']}/confirmer", agent(1))

    api.etape("point de situation du PCO, message entre PCF, demande interne qui attend le PCF du module 1")
    api.post(f"/api/plans/{plan_id}/points-situation", pco(1), {
        "deces": 0, "blesses": 1, "disparus": 0, "sinistres": 4, "heberges": 0, "precision_moyens": "",
        "besoins_modules": []})
    api.post(f"/api/plans/{plan_id}/messages-pcf", pcf(2), {"phrase_code": "besoin_appui", "precision": ""})
    intervention = api.post("/api/interventions", pco(1), {"signalement_id": _confirme(api, el_kseur["id"]),
                                                           "agents": [api.id_de(agent(1, rang=2))]})
    api.post(f"/api/interventions/{intervention['id']}/demandes-internes", pco(1), {
        "nb_agents": 1, "moyens": [], "motif_code": "extension_sinistre", "precision": ""})

    api.etape("plan ORSEC de la commune rempli, fiches validées (document toujours en arabe)")
    orsec = plan_rempli(api, SG, redacteur_commune)

    api.etape("vérification : chaque notification du parcours a sa version arabe")
    manquantes = sans_arabe(api)
    if manquantes:
        raise ErreurPreparation("Notifications sans version arabe :\n  " + "\n  ".join(manquantes))
    return {"plan": f"n° {plan_id}", "signalement à confirmer": signalement["id"], "plan ORSEC": orsec["id"]}


def _confirme(api: Api, commune_id: int) -> int:
    """Second signalement en arabe, confirmé par le PCO, pour l'intervention et la demande interne (3 km
    plus loin : au même endroit, il rejoindrait la première alerte)."""
    sid = api.post("/api/signalements", CITOYEN, form={
        "categorie": "inondation", "description": "تجربة: سيارة عالقة في المياه عند الجسر.",
        "commune_id": str(commune_id), "latitude": "36.7100", "longitude": "4.8502", "source_position": "manuelle",
    })["id"]
    api.post(f"/api/signalements/{sid}/confirmer", pco(1), {"gravite": 2})
    return sid


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
