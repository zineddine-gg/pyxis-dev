"""Thème 3 : relèvement (El Kseur, plan C2 inondation).

Prépare : un plan C2 déclenché avec sa zone d'évacuation, un point de situation de la Protection civile, le passage en
phase de relèvement par le P/APC, puis les mesures de relèvement (décret 19-59, art. 18 ; loi 24-04, art. 80 ; la
répartition entre modules est un choix de l'application) : une partie « faite », une partie « en cours », le reste
« non commencée » pour l'écran. Les comptes rendus demandés aux PCF : tous remis sauf celui du PCF du module 7, laissé
à remettre à l'écran (la levée attend tous les comptes rendus). Le plan n'est pas levé.

Textes : données d'essai, sans donnée des autorités.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, Api, ErreurPreparation, lancer, pcf, pco  # noqa: E402

TITRE = "thème 3, relèvement (El Kseur, plan C2)"
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "montee_eaux", "precision": "",
              "consignes": ["point_regroupement"]}
POINT = {"deces": 0, "blesses": 1, "disparus": 0, "sinistres": 5, "heberges": 3,
         "precision_moyens": "Essai : deux motopompes sur place.", "besoins_modules": []}
LAISSE_A_L_ECRAN = 7  # compte rendu du PCF du module 7 (hébergement provisoire), remis à l'écran


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    api.etape("plan C2 déclenché avec sa zone d'évacuation ; point de situation de la Protection civile")
    plan_id = api.post("/api/plans", APC, {"type_code": "C2", "motif": "Essai : crue de l'oued, quartier bas inondé.",
                                           "evacuation": EVACUATION, "exercice": False})["id"]
    api.post(f"/api/plans/{plan_id}/points-situation", pco(1), POINT)

    api.etape("passage en phase de relèvement par le P/APC")
    api.post(f"/api/plans/{plan_id}/phase", APC, {"phase": "rehabilitation"})

    api.etape("mesures de relèvement : faites, en cours, non commencées")
    releve = api.get(f"/api/plans/{plan_id}/releve", APC)
    etats = {"fait": 0, "en_cours": 0, "non_commence": 0}
    modules = {m["numero"]: m for m in api.get(f"/api/plans/{plan_id}", APC)["modules"]}
    rang = 0
    for mesure in releve["mesures"]:
        for ligne in mesure["modules"]:
            if not ligne["mobilise"]:
                continue
            numero = ligne["numero"]
            if modules.get(numero, {}).get("etat") == "attente":
                api.post(f"/api/plans/{plan_id}/modules/{numero}/engager", pcf(numero), {"motif_code": "besoin_pc"})
                modules[numero]["etat"] = "engage"
            etat = ("fait", "en_cours", "non_commence")[rang % 3]
            rang += 1
            if etat != "non_commence":
                api.put(f"/api/plans/{plan_id}/releve/{mesure['code']}", pcf(numero),
                        {"etat": etat, "commentaire": f"Essai : mesure {'menée' if etat == 'fait' else 'commencée'} "
                                                      f"par le module {numero}."})
            etats[etat] += 1
    if not etats["fait"]:
        raise ErreurPreparation("aucune mesure de relèvement n'a pu être suivie.")

    api.etape("comptes rendus remis par les PCF, sauf un laissé pour l'écran")
    remis, a_remettre = 0, []
    for compte_rendu in api.get(f"/api/plans/{plan_id}", APC)["comptes_rendus"]:
        if compte_rendu["etat"] == "remis":
            continue
        numero = compte_rendu["module_numero"]
        if numero == LAISSE_A_L_ECRAN:
            a_remettre.append(compte_rendu["compte_rendu_id"])
            continue
        api.post(f"/api/comptes-rendus/{compte_rendu['compte_rendu_id']}/remettre", pcf(numero), {
            "actions": f"Essai : actions du module {numero} pendant la phase.",
            "bilan": "Essai : bilan sans victime supplémentaire.", "difficultes": "Accès difficile au quartier bas."})
        remis += 1
    return {"plan": f"n° {plan_id} (C2, El Kseur, phase de relèvement)",
            "mesures": f"{etats['fait']} faite(s), {etats['en_cours']} en cours, {etats['non_commence']} non commencée(s)",
            "comptes rendus remis": remis,
            "compte rendu à remettre à l'écran": f"PCF du module {LAISSE_A_L_ECRAN} ({len(a_remettre)})"}


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
