"""Thème 5 : le plan ORSEC comme le canevas, un plan de commune (El Kseur) ET un plan de wilaya (Béjaïa).

Prépare, pour chacun des deux territoires :
- le secrétaire général ouvre la rédaction (les 13 fiches vont au PCF désigné de chaque module) ;
- chaque PCF remplit sa fiche UNIQUEMENT avec ce que la base contient déjà : responsable (lui-même), deux suppléants
  et les agents choisis parmi les comptes du module (identité, numéros et e-mail viennent des comptes), les moyens
  matériels repris de l'inventaire du module s'il en a ; les missions restent celles du canevas (pré-remplies à
  l'ouverture) ; aucune mission n'est rangée en relèvement par le script (le PCF les range à l'écran) ;
- chaque PCF remet sa fiche, le secrétaire général la valide ;
- le secrétaire général écrit une synthèse des risques marquée « SPÉCIMEN » et, si l'historique est vide, déclare
  « aucune catastrophe connue » (suite 13, tâche 100 : exigés avant de soumettre).

Les deux plans restent « en rédaction », fiches validées : ils se consultent et s'impriment depuis l'écran du plan
(consignes_5.txt). Le script vérifie qu'aucun contrôle bloquant ne reste et que l'export PDF sort.
Rien n'est inventé : pas de nom, de numéro, de zone ni de moyen saisi par le script ; la synthèse dit qu'elle est fictive.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, SG, SG_WILAYA, Api, ErreurPreparation, lancer, pcf  # noqa: E402

SYNTHESE = "SPÉCIMEN : synthèse d'essai (document fictif), à remplacer par la vraie synthèse de l'analyse des risques."
TITRE = "thème 5, plans ORSEC de la commune d'El Kseur et de la wilaya de Béjaïa"


def redacteur_commune(numero: int) -> str:
    return pcf(numero)


def redacteur_wilaya(numero: int) -> str:
    return f"directeur.m{numero}@cadm.dz"


def _remplir_fiche(api: Api, fiche: dict, redacteur: str) -> None:
    url = f"/api/fiches/{fiche['id']}"
    comptes = api.get(f"{url}/comptes", redacteur)
    moi = next((c for c in comptes if c["compte_id"] == fiche["redacteur_id"]), None)
    autres = [c for c in comptes if c is not moi]
    if moi is None or len(autres) < 3:
        raise ErreurPreparation(f"Module {fiche['module_numero']} : comptes du module insuffisants pour la fiche.")
    moyens = api.get(f"{url}/moyens", redacteur)
    api.patch(url, redacteur, {"responsable": moi, "suppleants": autres[:2], "membres": autres[2:],
                               **({"moyens": moyens} if moyens else {})})
    api.post(f"{url}/remettre", redacteur)


def _preparer_dossier(api: Api, plan_id: int, sg: str) -> None:
    """Suite 13, tâche 100 : synthèse des risques et historique. Les zones à risque viennent déjà de la base."""
    url = f"/api/plans-orsec/{plan_id}/preparation"
    etat = api.get(url, sg)
    if not etat["synthese"] and not etat["piece"]:
        api.put(f"{url}/synthese", sg, {"texte": SYNTHESE})
    if not etat["evenements"] and not etat["aucune_catastrophe_le"]:
        api.put(f"{url}/aucune-catastrophe", sg, {"declare": True})


def plan_rempli(api: Api, sg: str, redacteur) -> dict:
    """Ouvre la rédaction du plan du territoire du SG, fait remplir et remettre chaque fiche, les valide."""
    plan = api.post("/api/plans-orsec", sg, {}, attendu=(201,))
    for fiche in plan["fiches"]:
        compte = redacteur(fiche["module_numero"])
        if api.id_de(compte) != fiche["redacteur_id"]:
            raise ErreurPreparation(f"Module {fiche['module_numero']} : la fiche n'est pas confiée à {compte}.")
        _remplir_fiche(api, fiche, compte)
        api.post(f"/api/fiches/{fiche['id']}/revue", sg, {"valider": True})
    _preparer_dossier(api, plan["id"], sg)
    controles = api.get(f"/api/plans-orsec/{plan['id']}/controles", sg)
    bloquants = [c["code"] for c in controles if c["bloquant"] and not c["ok"]]
    if bloquants:
        raise ErreurPreparation(f"Plan {plan['id']} : contrôles bloquants non satisfaits : {', '.join(bloquants)}.")
    pdf = api.get(f"/api/plans-orsec/{plan['id']}/export.pdf", sg, brut=True)
    if not pdf.startswith(b"%PDF"):
        raise ErreurPreparation(f"Plan {plan['id']} : l'export PDF ne sort pas.")
    avertissements = [c["code"] for c in controles if not c["ok"]]
    return {"id": plan["id"], "avertissements": avertissements}


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    for sg in (SG, SG_WILAYA):
        if api.get("/api/plans-orsec", sg):
            raise ErreurPreparation("Un plan ORSEC existe déjà : la base n'est pas propre. Remettez la copie de la base "
                                    "de démonstration, relancez l'API, puis relancez ce script.")

    api.etape("plan de la commune d'El Kseur : 13 fiches remplies par les PCF, validées par le secrétaire général")
    commune = plan_rempli(api, SG, redacteur_commune)

    api.etape("plan de la wilaya de Béjaïa : 13 fiches remplies par les directeurs, validées par le SG de la wilaya")
    wilaya = plan_rempli(api, SG_WILAYA, redacteur_wilaya)

    def texte(plan: dict) -> str:
        reste = ", ".join(plan["avertissements"]) or "aucun"
        return f"n° {plan['id']} (avertissements : {reste})"

    return {"plan ORSEC de la commune": texte(commune), "plan ORSEC de la wilaya": texte(wilaya)}


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
