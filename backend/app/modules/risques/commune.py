"""L5 : page citoyenne « Risques de ma commune » (route publique, sans compte, sans donnée personnelle).

Zones à risque actives qui concernent une commune : celles placées sur la commune ; celles d'une autre commune ou de
la wilaya qui la citent parmi les communes concernées (risque partagé, fiche 11-01.ا) ; celles de la wilaya sans
emprise (tout le territoire, ex. zone sismique). Pour chaque type de catastrophe présent, les consignes saisies par
l'administrateur (TypeCatastrophe.consignes, RG11) : aucune consigne inventée.
Correction L5 (loi 24-04, art. 10 : le citoyen est informé des risques de son lieu de résidence) : une zone de la wilaya
tracée en cercle apparaît pour toute commune qu'elle touche, calculé par la carte. La base n'a pas les limites des
communes : la commune est touchée quand son centre est dans le cercle (une commune sans centre connu ne l'est pas).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.organismes.models import TypeCatastrophe
from app.modules.risques.models import NIVEAUX_RISQUE, ZoneRisque
from app.modules.risques.service import distance_km
from app.modules.territoires.models import Territoire

_ORDRE_NIVEAU = {"eleve": 0, "moyen": 1, "faible": 2}


def _cite(zone: ZoneRisque, nom: str) -> bool:
    cible = nom.strip().casefold()
    return any(isinstance(c, str) and c.strip().casefold() == cible for c in zone.communes or [])


def _touche(zone: ZoneRisque, commune: Territoire) -> bool:
    """Le cercle de la zone contient le centre de la commune (faute de limites des communes dans la base)."""
    if zone.latitude is None or zone.longitude is None or not zone.rayon_m:
        return False
    if commune.latitude is None or commune.longitude is None:
        return False
    return distance_km(zone.latitude, zone.longitude, commune.latitude, commune.longitude) * 1000 <= zone.rayon_m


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
        de_la_wilaya = wilaya is not None and zone.territoire_id == wilaya.id
        if sur_la_commune or toute_la_wilaya or _cite(zone, commune.nom):
            portee = "commune" if sur_la_commune else ("wilaya" if toute_la_wilaya else "partagee")
        elif de_la_wilaya and _touche(zone, commune):
            portee = "cercle"
        else:
            continue
        zones.append((zone, portee))
    zones.sort(key=lambda z: (_ORDRE_NIVEAU.get(z[0].niveau, 3), z[0].type_code, z[0].libelle))
    types = {t.code: t for t in db.scalars(select(TypeCatastrophe))}
    codes = list(dict.fromkeys(z.type_code for z, _ in zones))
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
                "portee": portee,
                "sources": [{"titre": s.get("titre", ""), "url": s.get("url", "")} for s in z.sources or []
                            if isinstance(s, dict)],
            }
            for z, portee in zones
        ],
        "types": [
            {"code": code, "libelle": types[code].libelle if code in types else code,
             "consignes": (types[code].consignes or "") if code in types else ""}
            for code in codes
        ],
    }
