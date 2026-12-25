"""Thème 6 : tableau de bord des indicateurs (KPI).

Prépare, aujourd'hui, de quoi remplir chaque bloc du tableau de bord :
- à El Kseur, cinq signalements de citoyens : trois confirmés par la Protection civile avec des gravités différentes
  (3, 2 et 4), dont deux avec leur intervention ; un rejeté (motif d'essai) ; un laissé non vérifié.
  Le tableau de bord compte « confirmé » un signalement confirmé QUI ATTEND encore son intervention (règle actuelle
  de l'application, point à faire valider dans le rapport) : il en affiche donc 1 ;
- à Béjaïa, un signalement confirmé (gravité 1), pour comparer la commune et la wilaya ;
- un plan C4 réel et un plan C2 en exercice à El Kseur : le bloc « crise » les compte à part.

Le script lit ensuite le tableau de bord du P/APC d'El Kseur et du wali pour aujourd'hui et affiche les chiffres
attendus à l'écran. Positions et textes : données d'essai, sans donnée des autorités.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, CITOYEN, CITOYEN_BEJAIA, WALI, Api, ErreurPreparation, agent, lancer, pco  # noqa: E402

TITRE = "thème 6, tableau de bord des indicateurs (KPI)"
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "autre",
              "precision": "Zone d'essai."}
# (catégorie, description d'essai, gravité donnée par la Protection civile ; None : rejeté ; 0 : non vérifié,
#  intervention lancée)
EL_KSEUR = [
    ("incendie_foret", "Essai : fumée au-dessus de la forêt.", 3, True),
    ("inondation", "Essai : l'eau monte dans la rue basse.", 2, False),
    ("accident_route", "Essai : collision de deux véhicules sur la route nationale.", 4, True),
    ("fuite_gaz", "Essai : odeur de gaz signalée deux fois.", None, False),
    ("tempete", "Essai : arbre tombé après le vent.", 0, False),
]


def _signaler(api: Api, citoyen: str, commune_id: int, categorie: str, texte: str, decalage: float) -> int:
    return api.post("/api/signalements", citoyen, form={
        "categorie": categorie, "description": texte, "commune_id": str(commune_id),
        "latitude": f"{36.68 + decalage:.4f}", "longitude": f"{4.85 + decalage:.4f}", "source_position": "manuelle",
    })["id"]


def kpi(api: Api, compte: str) -> dict:
    jour = date.today()
    return api.get("/api/kpi/tableau-de-bord", compte, params={
        "debut": (jour - timedelta(days=1)).isoformat(), "fin": (jour + timedelta(days=1)).isoformat()})


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    el_kseur, bejaia = api.territoire("El Kseur"), api.territoire("Béjaïa")

    api.etape("El Kseur : cinq signalements (confirmés avec gravités 3, 2 et 4, un rejeté, un non vérifié)")
    rang = 1
    for i, (categorie, texte, gravite, intervention) in enumerate(EL_KSEUR):
        sid = _signaler(api, CITOYEN, el_kseur["id"], categorie, texte, i * 0.001)
        if gravite is None:
            api.post(f"/api/signalements/{sid}/rejeter", pco(1),
                     {"nature": "bonne_foi", "motif": "Essai : doublon d'un signalement déjà traité."})
        elif gravite:
            api.post(f"/api/signalements/{sid}/confirmer", pco(1), {"gravite": gravite})
        if intervention:
            api.post("/api/interventions", pco(1), {"signalement_id": sid, "agents": [api.id_de(agent(1, rang=rang))]})
            rang += 1

    api.etape("Béjaïa : un signalement confirmé (gravité 1), avec son intervention")
    sid = _signaler(api, CITOYEN_BEJAIA, bejaia["id"], "accident_route", "Essai : accrochage au rond-point.", 0.01)
    api.post(f"/api/signalements/{sid}/confirmer", pco(1, "bejaia"), {"gravite": 1})
    api.post("/api/interventions", pco(1, "bejaia"),
             {"signalement_id": sid, "agents": [api.id_de(agent(1, "bejaia"))]})

    api.etape("El Kseur : un plan C4 réel et un plan C2 en exercice")
    api.post("/api/plans", APC, {"type_code": "C4", "motif": "Essai : feu de forêt.", "evacuation": EVACUATION,
                                 "exercice": False})
    api.post("/api/plans", APC, {"type_code": "C2", "motif": "Exercice : inondation simulée.",
                                 "evacuation": EVACUATION, "exercice": True})

    api.etape("lecture du tableau de bord du P/APC d'El Kseur et du wali")
    commune, wilaya = kpi(api, APC), kpi(api, WALI)
    r = commune["resume"]
    attendu = {"signalements_total": 5, "signalements_confirmes": 1, "signalements_rejetes": 1,
               "signalements_non_verifies": 1, "interventions_actives": 2, "taux_prise_charge": 40.0}
    ecarts = {k: r[k] for k, v in attendu.items() if r[k] != v}
    if ecarts:
        raise ErreurPreparation(f"Tableau de bord d'El Kseur inattendu : {ecarts} (attendu {attendu}).")
    if commune["crise"]["plans_actifs"] != 1 or commune["crise"]["exercices_actifs"] != 1:
        raise ErreurPreparation(f"Bloc crise d'El Kseur inattendu : {commune['crise']}.")
    return {
        "El Kseur (P/APC)": (f"{r['signalements_total']} signalements, {r['signalements_confirmes']} confirmé(s), "
                             f"{r['signalements_rejetes']} rejeté, {r['signalements_non_verifies']} non vérifié(s), "
                             f"{r['interventions_actives']} interventions actives, prise en charge "
                             f"{r['taux_prise_charge']} %, {r['modules_mobilises']} module(s) mobilisé(s)"),
        "crise (P/APC)": f"{commune['crise']['plans_actifs']} plan réel, {commune['crise']['exercices_actifs']} exercice",
        "wilaya (wali)": (f"{wilaya['resume']['signalements_total']} signalements, "
                          f"{wilaya['resume']['interventions_actives']} interventions actives"),
    }


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
