"""Thème 4 : exercice et cellule de veille (El Kseur).

Prépare :
- un exercice programmé dans 30 jours (décret 19-59, art. 47), avec l'avis favorable de la Protection civile et arrêté
  par le P/APC : il est visible dans le programme des exercices ;
- un plan C4 déclenché EN EXERCICE par le P/APC : ses notifications commencent par « [EXERCICE] » ;
- pendant cet exercice, un VRAI signalement d'un citoyen : il arrive chez le PCO de la Protection civile SANS
  « [EXERCICE] » ; il n'est pas confirmé, le testeur le confirme à l'écran ;
- un compte de la cellule de veille de la wilaya de Béjaïa (créé par l'administrateur s'il n'existe pas, avec le mot de
  passe des comptes de démonstration) et un bulletin de veille « danger » sur El Kseur.

Le script vérifie lui-même que la notification du signalement n'a pas le marqueur et que celles du plan l'ont.
Positions, textes et adresse du compte de veille : données d'essai, sans donnée des autorités.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, CITOYEN, Api, ErreurPreparation, lancer, pcf, pco  # noqa: E402

TITRE = "thème 4, exercice et cellule de veille (El Kseur)"
MARQUEUR = "[EXERCICE]"
# Compte d'essai de la cellule de veille (aucun compte de ce rôle dans la base de démonstration).
VEILLE = "veille.bejaia@cadm.dz"
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "autre",
              "precision": "Zone d'essai de l'exercice."}


def _notifications(api: Api, compte: str) -> list[dict]:
    return api.get("/api/notifications", compte, params={"limit": 200})


def compte_veille(api: Api) -> str:
    """Crée le compte de la cellule de veille de la wilaya s'il n'existe pas encore (l'administrateur le fait)."""
    existants = api.get("/api/utilisateurs", api.admin_email, params={"q": VEILLE})
    if not any(u.get("email") == VEILLE for u in existants):
        api.post("/api/utilisateurs", api.admin_email, {
            "nom_complet": "Cellule de veille de Béjaïa (essai)", "email": VEILLE, "mot_de_passe": api.mot_de_passe,
            "role_code": "veille", "territoire_id": api.territoire("Béjaïa", "wilaya")["id"]}, attendu=(201,))
    return VEILLE


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    el_kseur = api.territoire("El Kseur")

    api.etape("exercice C2 programmé dans 30 jours : avis favorable de la Protection civile, arrêté par le P/APC")
    prevu = (date.today() + timedelta(days=30)).isoformat()
    exercice = api.post("/api/exercices", APC, {"date_prevue": prevu, "type_code": "C2"}, attendu=(201,))
    api.post(f"/api/exercices/{exercice['id']}/avis", pcf(1), {"avis": "favorable"})
    api.post(f"/api/exercices/{exercice['id']}/arreter", APC)

    api.etape("plan C4 déclenché en exercice par le P/APC")
    plan = api.post("/api/plans", APC, {"type_code": "C4", "motif": "Exercice : feu de forêt simulé.",
                                        "evacuation": EVACUATION, "exercice": True})
    if not plan.get("exercice"):
        raise ErreurPreparation("Le plan déclaré en exercice n'est pas marqué exercice.")

    api.etape("pendant l'exercice, un vrai signalement d'un citoyen (non confirmé, à confirmer à l'écran)")
    signalement = api.post("/api/signalements", CITOYEN, form={
        "categorie": "incendie_foret", "description": "Essai : fumée réelle près du stade, ce n'est pas l'exercice.",
        "commune_id": str(el_kseur["id"]), "latitude": "36.6802", "longitude": "4.8547", "source_position": "manuelle",
    })
    sid = signalement["id"]

    api.etape("vérification : le signalement arrive chez le PCO sans « [EXERCICE] », le plan avec")
    notes = _notifications(api, pco(1))
    du_signalement = [n for n in notes if n["objet_type"] in ("signalement", "intervention") and n["objet_id"] == sid]
    if not du_signalement or any(MARQUEUR in n["message"] for n in du_signalement):
        raise ErreurPreparation("La notification du vrai signalement manque ou porte « [EXERCICE] ».")
    du_plan = [n for n in notes if n["objet_type"] == "plan" and n["objet_id"] == plan["id"]]
    if not du_plan or not all(n["message"].startswith(MARQUEUR) for n in du_plan):
        raise ErreurPreparation("Les notifications du plan d'exercice n'ont pas « [EXERCICE] ».")
    alerte = next((a for a in api.get("/api/module/alertes", pco(1)) if a["id"] == sid), None)
    if alerte is None or MARQUEUR in str(alerte):
        raise ErreurPreparation("L'alerte du vrai signalement manque ou porte « [EXERCICE] ».")

    api.etape("cellule de veille : compte de la wilaya et bulletin « danger » sur El Kseur")
    veille = compte_veille(api)
    choix = api.get("/api/veille/choix", veille)
    zones = [z["id"] for z in choix["zones"] if z["territoire_id"] == el_kseur["id"]][:1]
    bulletin = api.post("/api/veille/bulletins", veille, {
        "type_code": "C2", "niveau": "danger", "source": "meteo", "commune_ids": [el_kseur["id"]],
        "duree_heures": 24, "zone_ids": zones}, attendu=(201,))

    return {"exercice programmé": f"n° {exercice['id']} le {prevu}", "plan d'exercice": plan["id"],
            "vrai signalement": sid, "bulletin de veille": bulletin["reference"], "compte de veille": veille}


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
