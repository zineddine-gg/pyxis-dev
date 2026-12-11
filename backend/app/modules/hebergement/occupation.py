"""Occupation des sites d'hébergement provisoire ouverts pour un plan (L6, module 7 ; partie soumise à un OC).

Correction du 11/12 : l'occupation tenue par le PCO (ou le PCF) du module 7 est reprise dans le point de situation
(formulaire du PCO du module 7 et bilan du plan). Ce ne sont que des totaux de ce qui a été saisi sur les sites ouverts :
rien n'est estimé ni inventé. Pas de contrôle de droits ici : l'appelant les a vérifiés.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.hebergement.models import OccupationSite, SiteHebergement


def occupation_du_plan(db: Session, plan_id: int, territoire_ids: set[int] | None = None) -> dict | None:
    """Sites ouverts (non fermés) pour ce plan, éventuellement limités à des territoires : nombre, places, occupation
    et dernière mise à jour. None si aucun site n'est ouvert."""
    stmt = (
        select(OccupationSite)
        .join(SiteHebergement, OccupationSite.site_id == SiteHebergement.id)
        .where(OccupationSite.plan_id == plan_id, OccupationSite.ferme_le.is_(None))
    )
    if territoire_ids is not None:
        stmt = stmt.where(SiteHebergement.territoire_id.in_(territoire_ids))
    ouverts = list(db.scalars(stmt))
    if not ouverts:
        return None
    return {
        "sites_ouverts": len(ouverts),
        "capacite": sum(o.site.capacite for o in ouverts),
        "occupation": sum(o.occupation or 0 for o in ouverts),
        "maj_le": max(o.maj_le for o in ouverts),
    }
