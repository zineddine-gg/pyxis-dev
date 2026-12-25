"""Thème 10 : recherche dans la base et dialogue de l'assistant (El Kseur, sans plan, IA éteinte ou allumée).

La recherche dans la base ne passe jamais par le modèle : ce thème marche service IA éteint. Le script pose par l'API
les questions que le testeur reposera à l'écran (consignes_10.txt) et vérifie les réponses :
- « protection civil » (P/APC) : question à choix, puis « Les numéros », puis « le premier » : fiche avec Appeler ;
- « et celui de la police ? » : la suite du dialogue garde le sujet ;
- droits : le citoyen et le PCO d'un autre module reçoivent « Pas accessible avec ce compte. » ;
- arabe : « ما هو رقم هاتف مدير المقياس 3 في القصر؟ » donne une réponse en arabe ;
- historique : aucun numéro de téléphone enregistré, seulement « numéro masqué » ;
- questions proposées à l'ouverture, selon le rôle.
Le script ne crée aucun plan : l'étape « plan déclenché » se fait à l'écran (consignes_10.txt, partie C).
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, CITOYEN, Api, ErreurPreparation, lancer, pcf, pco  # noqa: E402

TITRE = "thème 10, recherche dans la base et dialogue (El Kseur, sans plan)"
TELEPHONE = re.compile(r"0[5-7]\d{8}")
REFUS = "Pas accessible avec ce compte."


def demander(api: Api, compte: str, question: str, conversation_id: int | None = None,
             choix: str | None = None) -> dict:
    corps = {"question": question, "conversation_id": conversation_id, "choix": choix}
    reponse = api.post("/api/assistant/ask", compte, {k: v for k, v in corps.items() if v is not None})
    if reponse.get("origine") != "base":
        raise ErreurPreparation(f"« {question} » ({compte}) n'a pas été traitée par la recherche dans la base.")
    return reponse


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)

    api.etape("dialogue du P/APC : protection civile, puis les numéros, puis le premier, puis la police")
    r1 = demander(api, APC, "protection civil")
    bloc = r1["blocs"][0]
    if bloc["type"] != "choix" or "info:numeros" not in [c["id"] for c in bloc["choix"]]:
        raise ErreurPreparation("« protection civil » devait proposer des choix (numéros, personnes…).")
    conv = r1["conversation_id"]
    r2 = demander(api, APC, "Les numéros", conv, choix="info:numeros")
    if r2["blocs"][0].get("question") != "De qui ?":
        raise ErreurPreparation("Après « Les numéros », la question « De qui ? » était attendue.")
    r3 = demander(api, APC, "le premier", conv)
    fiche = r3["blocs"][0]
    if fiche["type"] != "fiche" or not any(a["type"] == "appeler" for a in fiche.get("actions") or []):
        raise ErreurPreparation("« le premier » devait donner une fiche avec le bouton Appeler.")
    r4 = demander(api, APC, "et celui de la police ?", conv)
    if "module 2" not in r4["reponse"]:
        raise ErreurPreparation("« et celui de la police ? » devait garder le sujet (numéro, module 2).")

    api.etape("droits : citoyen et PCO d'un autre module")
    question = "numéro du PCF de la protection civile d'El Kseur"
    for compte in (CITOYEN, pco(2)):
        if demander(api, compte, question)["reponse"].splitlines()[0] != REFUS:  # un citoyen lit le 14 et le 10 21 en dessous
            raise ErreurPreparation(f"{compte} devait recevoir « {REFUS} ».")
    if not TELEPHONE.search(demander(api, pcf(1), question)["reponse"]):
        raise ErreurPreparation("Le PCF de la Protection civile devait lire son propre numéro.")

    api.etape("question en arabe")
    arabe = demander(api, APC, "ما هو رقم هاتف مدير المقياس 3 في القصر؟")
    if arabe.get("langue") != "ar" or not re.search(r"[؀-ۿ]", arabe["reponse"]):
        raise ErreurPreparation("La question en arabe devait recevoir une réponse en arabe.")

    api.etape("historique (loi 25-11) : aucun numéro enregistré")
    detail = api.get(f"/api/assistant/conversations/{conv}", APC)
    if TELEPHONE.search(json.dumps(detail, ensure_ascii=False)):
        raise ErreurPreparation("Un numéro de téléphone est enregistré dans l'historique.")

    api.etape("questions proposées à l'ouverture")
    suggestions = {compte: api.get("/api/assistant/base/suggestions", compte)["questions"]
                   for compte in (APC, CITOYEN)}
    if not all(suggestions.values()):
        raise ErreurPreparation("Pas de questions proposées à l'ouverture.")

    return {
        "conversation du P/APC (Historique)": f"n° {conv}, {len(detail.get('messages') or [])} messages",
        "questions proposées au P/APC": " / ".join(suggestions[APC][:3]),
        "questions proposées au citoyen": " / ".join(suggestions[CITOYEN][:3]),
    }


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
