"""Proposition de moyens au PCO (suite 7, tâche 50 ; contrat : backend/app/modules/proposition_ia/modele.py).

POST /proposer-moyens : le serveur CADM envoie des FAITS (type, gravité, personnes, éléments vus sur la photo, mon
module, agents libres, tâches possibles, modules possibles en renfort, moyens disponibles). Le modèle PROPOSE un nombre
d'agents, des tâches (codes reçus) et des renforts (modules reçus) ; le PCO valide ou non. Rien n'est envoyé sans lui.

Garde-fous écrits ici (le serveur CADM relit tout de nouveau) : seulement des codes de tâches et des numéros de
modules reçus ; agents entre 0 et les agents libres ; moyens seulement parmi les types disponibles, en quantité
disponible ; aucun texte libre rendu.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.llm.client import LLMError, generate

log = logging.getLogger("cadm.moyens")
router = APIRouter(tags=["proposition-moyens"])

TYPES = {"C1": "séisme ou risque géologique", "C2": "inondation", "C3": "risque climatique", "C4": "feu de forêt",
         "C5": "risque industriel ou énergétique", "C6": "risque radiologique ou nucléaire",
         "C7": "risque pour la santé humaine", "C8": "risque pour la santé animale et végétale", "C9": "pollution",
         "C10": "grand rassemblement"}
GRAVITES = {1: "faible", 2: "modérée", 3: "grave", 4: "très grave"}
RENFORTS_MAX, AGENTS_RENFORT_MAX = 12, 50


class Faits(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: str | None = None
    evenement: str | None = None
    gravite: int | None = None
    personnes_concernees: int | None = None
    photo: dict[str, Any] | None = None
    mon_module: int | None = None
    agents_libres: int = 0
    taches_possibles: list[dict[str, Any]] = Field(default_factory=list)
    renfort_possible: bool = False
    modules_possibles: list[int] = Field(default_factory=list)
    moyens_disponibles: list[dict[str, Any]] = Field(default_factory=list)
    exercice: bool = False


class Tache(BaseModel):
    code: str
    priorite: int


class Moyen(BaseModel):
    type: str
    quantite: int


class Renfort(BaseModel):
    module: int
    agents: int
    moyens: list[Moyen]


class Reponse(BaseModel):
    agents: int
    taches: list[Tache]
    renforts: list[Renfort]


_SYSTEME = (
    "Tu aides le PCO (chef d'équipe sur le terrain) d'un module ORSEC en Algérie à préparer son intervention. "
    "Tu PROPOSES seulement : il valide ou non. Réponds uniquement en JSON au format demandé.\n"
    "Règles :\n"
    "1. agents : combien d'agents de son module envoyer (0 à agents libres), selon la gravité et les personnes concernées.\n"
    "2. taches : seulement des codes de la liste reçue, utiles pour CE type de catastrophe ; priorite 1 = tout de "
    "suite, 2 = ensuite, 3 = quand c'est possible. N'ajoute pas une tâche sans rapport (ex. pas d'incendie pour une "
    "inondation).\n"
    "3. renforts : seulement des modules de la liste reçue, et seulement s'ils sont utiles ; peu de renforts si la "
    "gravité est faible. Pour chaque renfort : un nombre d'agents (1 à 6) et des moyens pris dans les types disponibles "
    "de ce module (sinon liste vide).\n"
    "4. N'écris aucun texte libre."
)


def _prompt(f: Faits) -> str:
    lignes = [
        f"Catastrophe : {TYPES.get(f.type or '', f.type or 'inconnue')} ({f.evenement or '?'}), gravité "
        f"{GRAVITES.get(f.gravite or 0, 'inconnue')}, personnes concernées : {f.personnes_concernees or 0}.",
        f"Mon module : {f.mon_module}. Agents libres : {f.agents_libres}.",
    ]
    if f.photo:
        lignes.append("Photo (vu par l'IA) : " + json.dumps(f.photo, ensure_ascii=False)[:600])
    lignes.append("Tâches possibles (code : texte) : " + "; ".join(
        f"{t.get('code')} : {t.get('texte')}" for t in f.taches_possibles))
    if f.renfort_possible and f.modules_possibles:
        dispo = {m.get("module"): m.get("types") for m in f.moyens_disponibles}
        lignes.append("Modules possibles en renfort et moyens disponibles : " + "; ".join(
            f"module {n} {json.dumps(dispo.get(n) or {}, ensure_ascii=False)}" for n in f.modules_possibles))
    else:
        lignes.append("Aucun renfort possible : renforts = [].")
    if f.exercice:
        lignes.append("C'est un exercice.")
    return "\n".join(lignes) + "\nRéponds en JSON."


@router.post("/proposer-moyens")
def proposer_moyens(faits: Faits) -> dict:
    try:
        brut = generate(_prompt(faits), system=_SYSTEME, schema=Reponse.model_json_schema(), temperature=0.1,
                        num_ctx=3072, num_predict=500)
        lue = Reponse.model_validate(json.loads(brut))
    except LLMError as exc:
        raise HTTPException(status_code=503, detail="modele_injoignable") from exc
    except (ValueError, TypeError) as exc:
        log.warning("Moyens : réponse hors format (%s)", exc)
        raise HTTPException(status_code=502, detail="reponse_hors_format") from exc

    codes = [t.get("code") for t in faits.taches_possibles]
    taches, vus = [], set()
    for t in lue.taches:
        if t.code in codes and t.code not in vus:
            vus.add(t.code)
            taches.append({"code": t.code, "priorite": min(3, max(1, t.priorite))})
    dispo = {m.get("module"): (m.get("types") or {}) for m in faits.moyens_disponibles}
    renforts, modules_vus = [], set()
    if faits.renfort_possible:
        for r in lue.renforts[:RENFORTS_MAX]:
            if r.module not in faits.modules_possibles or r.module in modules_vus:
                continue
            modules_vus.add(r.module)
            moyens = []
            for m in r.moyens:
                stock = dispo.get(r.module, {}).get(m.type)
                if isinstance(stock, int) and stock > 0 and m.quantite > 0:
                    moyens.append({"type": m.type, "quantite": min(m.quantite, stock)})
            renforts.append({"module": r.module, "agents": min(AGENTS_RENFORT_MAX, max(1, r.agents)), "moyens": moyens})
    return {"agents": min(max(0, lue.agents), faits.agents_libres), "taches": taches, "renforts": renforts}
