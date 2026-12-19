"""Croisement de l'analyse d'une photo avec l'application, par des règles simples et testées, sans IA (tâche 33).

1. Accord ou écart avec le type d'événement choisi par le citoyen (« le citoyen signale une inondation, la photo
   montre un feu »). Un écart n'est qu'une information pour la Protection civile : il ne change rien au signalement.
2. Cause probable : un plan RÉEL déclenché sur le territoire du signalement, ou des signalements proches et récents,
   d'un type qui peut expliquer ce que la photo montre (exemple : route effondrée et plan C1 en cours → « cause
   probable : séismes et risques géologiques, à vérifier »). Sans élément : « cause inconnue ». La cause est toujours
   « à vérifier » : la photo ne la montre jamais.
3. Un exercice et une situation réelle ne sont jamais mélangés : un plan d'exercice n'est jamais une cause probable
   d'un signalement (les signalements viennent des citoyens et sont toujours réels, décision de la suite 3).

Délai (24 h) et distance (10 km) : réglages ANALYSE_PHOTO_CAUSE_DELAI_HEURES et ANALYSE_PHOTO_CAUSE_DISTANCE_KM,
choix de l'application.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.analyse_photo import referentiels as ref
from app.modules.plans.models import Plan
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import Statut, type_of
from app.modules.territoires.repository import TerritoireRepository


def _aware(valeur: datetime) -> datetime:
    return valeur if valeur.tzinfo else valeur.replace(tzinfo=UTC)


def accord_avec_type(categorie: str, analyse: dict) -> dict:
    """`accord` : accord (un élément attendu est vu), ecart (d'autres éléments sont vus, pas ceux attendus),
    rien_de_visible (aucun élément de la liste) ou non_comparable (type qui ne se voit pas, photo inexploitable)."""
    vus = [e["element"] for e in analyse.get("elements", [])]
    attendus = ref.ATTENDUS.get(categorie)
    resultat = {
        "type_declare": categorie,
        "elements_attendus": sorted(attendus) if attendus else [],
        "elements_autres": [],
    }
    if attendus is None or analyse.get("qualite") == "inexploitable":
        return {**resultat, "accord": "non_comparable"}
    if not vus:
        return {**resultat, "accord": "rien_de_visible"}
    if any(v in attendus for v in vus):
        return {**resultat, "accord": "accord", "elements_autres": [v for v in vus if v not in attendus]}
    return {**resultat, "accord": "ecart", "elements_autres": vus}


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def cause_probable(db: Session, signalement: Signalement, analyse: dict) -> dict | None:
    """Rend {"type_code", "source": "plan" | "signalements", "nombre", "a_verifier": True}, ou None (cause inconnue)."""
    candidats: list[str] = []
    for e in analyse.get("elements", []):
        for code in ref.CAUSES_POSSIBLES.get(e["element"], ()):
            if code not in candidats:
                candidats.append(code)
    if not candidats or signalement.commune_id is None:
        return None
    settings = get_settings()
    delai = timedelta(hours=settings.analyse_photo_cause_delai_heures)
    quand = _aware(signalement.cree_le)

    territoires = TerritoireRepository(db)
    commune = territoires.get(signalement.commune_id)
    ids = {signalement.commune_id} | ({a.id for a in territoires.ancestors(commune)} if commune else set())
    plans = list(
        db.scalars(
            select(Plan).where(
                Plan.territoire_id.in_(ids),
                Plan.type_code.in_(candidats),
                # Jamais un exercice (règle 3 ci-dessus).
                or_(Plan.exercice.is_(False), Plan.exercice.is_(None)),
                Plan.declenche_le <= quand + delai,
                or_(Plan.leve_le.is_(None), Plan.leve_le >= quand - delai),
            )
        )
    )
    if plans:
        # Le type le plus en tête de la liste des candidats, puis le plan le plus récent.
        plans.sort(key=lambda p: (candidats.index(p.type_code), -_aware(p.declenche_le).timestamp()))
        return {"type_code": plans[0].type_code, "source": "plan", "nombre": len(plans), "a_verifier": True}

    proches: dict[str, int] = {}
    voisins = db.scalars(
        select(Signalement).where(
            Signalement.id != signalement.id,
            Signalement.statut != Statut.REJETE,
            # Lot 1 : un signalement d'exercice n'aide jamais à analyser un vrai signalement.
            Signalement.exercice.is_not(True),
            Signalement.cree_le >= quand - delai,
            Signalement.cree_le <= quand + delai,
        )
    )
    for autre in voisins:
        code = autre.type_code or type_of(autre.categorie)
        if code not in candidats or not _proche(signalement, autre, settings.analyse_photo_cause_distance_km):
            continue
        proches[code] = proches.get(code, 0) + 1
    if not proches:
        return None
    code = max(proches, key=lambda c: (proches[c], -candidats.index(c)))
    return {"type_code": code, "source": "signalements", "nombre": proches[code], "a_verifier": True}


def _proche(a: Signalement, b: Signalement, distance_km: float) -> bool:
    """Proche : à moins de `distance_km` quand les deux positions sont connues, sinon dans la même commune."""
    if None not in (a.latitude, a.longitude, b.latitude, b.longitude):
        return _distance_km(a.latitude, a.longitude, b.latitude, b.longitude) <= distance_km
    return a.commune_id is not None and a.commune_id == b.commune_id


def croiser(db: Session, signalement: Signalement, analyse: dict) -> dict:
    return {
        "type": accord_avec_type(signalement.categorie, analyse),
        "cause": cause_probable(db, signalement, analyse),
    }


def maintenant() -> datetime:
    return datetime.now(UTC)
