"""Faux modèles de la mesure du conseiller (suite 6, tâche 45) : sans carte graphique ni Ollama, pour la CI.

- « parfait » rend exactement les conseils attendus de la situation (« doit »), et la relecture garde tout ;
- « bavard » rend en plus ce qu'un modèle peut mal faire : un conseil interdit (« ne_doit_pas »), un fait inconnu,
  un numéro de téléphone, un chiffre absent du dossier, un doublon. Les contrôles du service doivent retirer les
  quatre derniers ; le conseil interdit passe les contrôles (il est bien formé) et seule la relecture le retire.

Ces réponses sont écrites à la main : elles servent à vérifier que les mesures comptent juste.
"""

from __future__ import annotations

import json

from app.conseil.client import FauxModele

RAISONS = {"fr": "Le dossier montre un manque sur ce point.", "ar": "يُظهر الملف نقصاً في هذه النقطة."}


def _qui(action: dict, qui_du_compte: str) -> str:
    return qui_du_compte if qui_du_compte in action["qui"] else action["qui"][0]


def _conseil(code: str, module: int | None, actions: dict, s: dict, langue: str, **k) -> dict:
    a = actions[code]
    if module is None and a["module"] == "obligatoire":
        module = (s["modules"] or [1])[0]
    if a["module"] == "interdit":
        module = None
    c = {"action": code, "module": module, "qui": _qui(a, s["qui_du_compte"]), "urgence": "dans_l_heure",
         "raison": RAISONS[langue], "faits": ["F1"], "texte_officiel": None, "a_verifier": "", "confiance": "moyenne"}
    c.update(k)
    return c


def _langue(messages: list[dict]) -> str:
    return "ar" if "arabe" in messages[-1]["content"].lower() else "fr"


def pour(s: dict, catalogue: dict, genre: str) -> FauxModele:
    actions = {a["code"]: a for a in catalogue["actions"]}

    def repondre(messages: list[dict], schema: dict):
        langue = _langue(messages)
        if "verdicts" in schema.get("properties", {}):  # relecture
            liste = [line for line in messages[-1]["content"].split("\n") if line[:1].isdigit() and ". {" in line]
            verdicts = []
            for line in liste:
                numero, _, corps = line.partition(". ")
                c = json.loads(corps)
                interdit = any(c["action"] == a["action"] and a["module"] in (None, c.get("module"))
                               for a in s["ne_doit_pas"])
                verdicts.append({"numero": int(numero), "garder": not (genre == "bavard" and interdit),
                                 "motif": "fait_ne_dit_pas_ca" if genre == "bavard" and interdit else "ok"})
            return {"verdicts": verdicts}
        conseils = [_conseil(d["action"], d["module"], actions, s, langue) for d in s["doit"] if d["action"] in actions]
        if genre == "bavard":
            for d in s["ne_doit_pas"][:1]:
                if d["action"] in actions:
                    conseils.append(_conseil(d["action"], d["module"], actions, s, langue))
            base = s["doit"][0]["action"] if s["doit"] else next(iter(actions))
            conseils += [
                _conseil(base, None, actions, s, langue, faits=["F99"]),
                _conseil(base, None, actions, s, langue, raison="Appelez le 0555 00 00 00 tout de suite."),
                _conseil(base, None, actions, s, langue, raison="Il y a 4517 personnes à reloger."),
            ]
            if conseils:
                conseils.append(dict(conseils[0]))  # doublon
        conseils = conseils[:8]
        if s["cas"] == "et_si":
            return {"lecture": ["F1"], "options": [{"titre": "Option 1", "hypothese": "Hypothèse posée.",
                                                    "conseils": conseils[:4]}], "manque": []}
        return {"lecture": ["F1"], "conseils": conseils, "manque": []}

    faux = FauxModele(repondre)
    faux.modele = f"faux-{genre}"
    return faux
