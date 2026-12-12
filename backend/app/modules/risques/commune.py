"""L5 : page citoyenne « Risques de ma commune » (route publique, sans compte, sans donnée personnelle).

Zones à risque actives qui concernent une commune : celles placées sur la commune ; celles d'une autre commune ou de
la wilaya qui la citent parmi les communes concernées (risque partagé, fiche 11-01.ا) ; celles de la wilaya sans
emprise (tout le territoire, ex. zone sismique). Pour chaque type de catastrophe présent, les consignes saisies par
l'administrateur (TypeCatastrophe.consignes, RG11) : aucune consigne inventée.
Correction L5 (loi 24-04, art. 10 : le citoyen est informé des risques de son lieu de résidence) : une zone de la wilaya
tracée en cercle apparaît pour toute commune qu'elle touche, calculé par la carte. Relecture L5 : une seule règle dans
l'application, celle de `SurveillanceZoneService.communes_de_la_zone` (communes citées, communes dont le centre est dans
le cercle, et la commune dont le centre est le plus proche du centre du cercle : la zone est au moins dans celle-là).
Choix de l'application (OC-15) : la base n'a pas les limites des communes, la « commune touchée » se calcule donc par
les centres ; un cercle à cheval sur deux communes sans couvrir le centre de la seconde n'apparaît que dans la première.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.organismes.models import TypeCatastrophe
from app.modules.risques.models import NIVEAUX_RISQUE, ZoneRisque
from app.modules.risques.surveillance import SurveillanceZoneService, _a_une_emprise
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
    surveillance = SurveillanceZoneService(db)
    for zone in db.scalars(select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.territoire_id.in_(voisins))):
        sur_la_commune = zone.territoire_id == commune.id
        toute_la_wilaya = wilaya is not None and zone.territoire_id == wilaya.id and zone.latitude is None
        de_la_wilaya = wilaya is not None and zone.territoire_id == wilaya.id
        if sur_la_commune or toute_la_wilaya or _cite(zone, commune.nom):
            portee = "commune" if sur_la_commune else ("wilaya" if toute_la_wilaya else "partagee")
        elif de_la_wilaya and _a_une_emprise(zone) and commune.id in surveillance.communes_de_la_zone(zone):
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
