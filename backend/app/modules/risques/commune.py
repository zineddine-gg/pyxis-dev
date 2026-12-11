"""L5 : page citoyenne « Risques de ma commune » (route publique, sans compte, sans donnée personnelle).

Zones à risque actives qui concernent une commune : celles placées sur la commune ; celles d'une autre commune ou de
la wilaya qui la citent parmi les communes concernées (risque partagé, fiche 11-01.ا) ; celles de la wilaya sans
emprise (tout le territoire, ex. zone sismique). Pour chaque type de catastrophe présent, les consignes saisies par
l'administrateur (TypeCatastrophe.consignes, RG11) : aucune consigne inventée. Choix de l'application (OC-L5) : une
zone de wilaya en cercle qui ne cite pas la commune n'y est pas reprise (on ne devine pas son étendue).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.organismes.models import TypeCatastrophe
from app.modules.risques.models import NIVEAUX_RISQUE, ZoneRisque
from app.modules.territoires.models import Territoire

_ORDRE_NIVEAU = {"eleve": 0, "moyen": 1, "faible": 2}


def _cite(zone: ZoneRisque, nom: str) -> bool:
    cible = nom.strip().casefold()
    return any(isinstance(c, str) and c.strip().casefold() == cible for c in zone.communes or [])


def risques_de_la_commune(db: Session, commune_id: int) -> dict:
    commune = db.get(Territoire, commune_id)
    if commune is None or commune.type != "commune" or not commune.actif:
        raise NotFoundError("Commune introuvable.")
    wilaya = commune.parent
    voisins = {commune.id} | ({wilaya.id} if wilaya is not None else set())
    if wilaya is not None:
        voisins |= set(db.scalars(select(Territoire.id).where(Territoire.parent_id == wilaya.id)))
    zones = []
    for zone in db.scalars(select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.territoire_id.in_(voisins))):
        sur_la_commune = zone.territoire_id == commune.id
        toute_la_wilaya = wilaya is not None and zone.territoire_id == wilaya.id and zone.latitude is None
        if sur_la_commune or toute_la_wilaya or _cite(zone, commune.nom):
            zones.append((zone, sur_la_commune, toute_la_wilaya))
    zones.sort(key=lambda z: (_ORDRE_NIVEAU.get(z[0].niveau, 3), z[0].type_code, z[0].libelle))
    types = {t.code: t for t in db.scalars(select(TypeCatastrophe))}
    codes = list(dict.fromkeys(z.type_code for z, _, _ in zones))
    return {
        "commune": {"id": commune.id, "nom": commune.nom, "wilaya": wilaya.nom if wilaya else None,
                    "latitude": commune.latitude, "longitude": commune.longitude},
        "zones": [
            {
                "id": z.id, "libelle": z.libelle, "type_code": z.type_code,
                "type_libelle": types[z.type_code].libelle if z.type_code in types else z.type_code,
                "niveau": z.niveau, "niveau_libelle": NIVEAUX_RISQUE.get(z.niveau, z.niveau),
                "description": z.description or "", "latitude": z.latitude, "longitude": z.longitude,
                "rayon_m": z.rayon_m, "territoire": z.territoire.nom,
                "portee": "commune" if sur else ("wilaya" if wilaya_entiere else "partagee"),
                "sources": [{"titre": s.get("titre", ""), "url": s.get("url", "")} for s in z.sources or []
                            if isinstance(s, dict)],
            }
            for z, sur, wilaya_entiere in zones
        ],
        "types": [
            {"code": code, "libelle": types[code].libelle if code in types else code,
             "consignes": (types[code].consignes or "") if code in types else ""}
            for code in codes
        ],
    }
