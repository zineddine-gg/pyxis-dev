"""Lot 0 (18/12) : modules prévus d'un plan déclenché, figés au déclenchement.

Décision du chef de projet (18/12) : les modules mobilisés d'un plan sont SEULEMENT ceux prévus pour son type de
catastrophe (table OC-11, `ModuleParType`). Aucun chemin ne permet d'en ajouter ou d'en changer, sauf le passage urgence
→ relèvement prévu par la même table. Pour qu'une révision de la table (par exemple d'après la fiche 02 du canevas)
ne change pas un plan déjà déclenché, la liste des deux phases est copiée sur le plan au déclenchement
(`Plan.modules_prevus`). Choix de l'application : aucun texte ne parle d'une table modifiée pendant un plan.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository


def numeros_prevus(db: Session, plan, phase: str) -> list[int]:
    """Numéros des modules prévus pour ce plan et cette phase ; un ancien plan sans liste figée prend la table."""
    figes = (plan.modules_prevus or {}).get(phase) if isinstance(plan.modules_prevus, dict) else None
    if figes is not None:
        return sorted(int(n) for n in figes)
    return [m.numero for m in ModuleRepository(db).modules_for(plan.type_code, phase)]


def modules_prevus_du_plan(db: Session, plan, phase: str) -> list[Module]:
    numeros = numeros_prevus(db, plan, phase)
    if not numeros:
        return []
    return list(db.scalars(select(Module).where(Module.numero.in_(numeros)).order_by(Module.numero)))
