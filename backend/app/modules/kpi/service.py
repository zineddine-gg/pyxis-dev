"""Règles métier KPI : période et filtres demandés, assemblage de la réponse API."""

from datetime import datetime, time, timezone
import re

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.modules.kpi import repository
from app.modules.kpi.schemas import KpiTableauDeBordOut

GRANULARITES = ("heure", "jour", "semaine")
_TYPE_CATASTROPHE = re.compile(r"C(?:[1-9]|10)")


def _analyser_date(valeur: str, fin_de_journee: bool) -> datetime:
    """Lit une date ISO (date seule ou date et heure). Une date seule couvre toute la journée."""
    texte = valeur.strip()
    try:
        moment = datetime.fromisoformat(texte)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Format de date invalide. Utilisez ISO (YYYY-MM-DD ou YYYY-MM-DDTHH:MM:SS).",
        ) from None

    if "T" not in texte and " " not in texte:
        moment = datetime.combine(moment.date(), time.max if fin_de_journee else time.min)

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _obtenir_periode_client(request: Request) -> dict:
    """Extrait les dates et la granularité depuis les query params."""
    debut_str = request.query_params.get("debut")
    fin_str = request.query_params.get("fin")
    granularite = request.query_params.get("granularite", "jour")
    if granularite not in GRANULARITES:
        granularite = "jour"

    if not debut_str or not fin_str:
        raise HTTPException(
            status_code=400,
            detail="Les paramètres 'debut' et 'fin' sont requis (format ISO : YYYY-MM-DD ou YYYY-MM-DDTHH:MM:SS).",
        )

    debut = _analyser_date(debut_str, fin_de_journee=False)
    fin = _analyser_date(fin_str, fin_de_journee=True)
    if debut > fin:
        raise HTTPException(status_code=400, detail="La date de début doit précéder la date de fin.")

    return {"debut": debut, "fin": fin, "granularite": granularite, "fuseau": "UTC"}


def _entier_optionnel(valeur: str | None, nom: str) -> int | None:
    if valeur is None or valeur.strip() == "":
        return None
    try:
        return int(valeur)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Le paramètre '{nom}' doit être un entier.") from None


def _obtenir_filtres_client(request: Request) -> repository.Filtres:
    """Lit les filtres facultatifs : commune, type de catastrophe, événement, type de moyen."""
    commune_id = _entier_optionnel(request.query_params.get("commune_id"), "commune_id")

    type_code = (request.query_params.get("type_code") or "").strip().upper() or None
    if type_code is not None and not _TYPE_CATASTROPHE.fullmatch(type_code):
        raise HTTPException(
            status_code=400,
            detail="Le paramètre 'type_code' doit être une catégorie de C1 à C10.",
        )

    evenement = (request.query_params.get("evenement") or "").strip() or None

    type_moyen = (request.query_params.get("type_moyen") or "").strip().lower() or None
    if type_moyen is not None and type_moyen not in repository.TYPES_MOYEN:
        raise HTTPException(
            status_code=400,
            detail="Le paramètre 'type_moyen' doit être vehicule, engin, materiel, equipe ou medical.",
        )

    return repository.Filtres(
        commune_id=commune_id,
        type_code=type_code,
        evenement=evenement,
        type_moyen=type_moyen,
    )


def kpi_tableau_debord(request: Request, db: Session, user) -> dict:
    """Endpoint principal : retourne toutes les données KPI pour le tableau de bord."""
    periode = _obtenir_periode_client(request)
    debut, fin, granularite = periode["debut"], periode["fin"], periode["granularite"]
    filtres = _obtenir_filtres_client(request)

    resume = repository.resume(db, user, debut, fin, granularite, filtres)
    series = {
        "signalements": repository.series_signalements(db, user, debut, fin, granularite, filtres),
        "decisions": repository.series_decision(db, user, debut, fin, granularite, filtres),
        "gravite": repository.series_gravite(db, user, debut, fin, granularite, filtres),
        "temps_reponse": repository.series_temps_reponse(db, user, debut, fin, granularite, filtres),
        "mobilisation": repository.series_mobilisation(db, user, debut, fin, granularite, filtres),
    }
    repartition = repository.repartition_gravite(db, user, debut, fin, filtres)
    modules = repository.modules_detail(db, user, debut, fin, filtres)
    moyens = repository.moyens_disponibilite(db, user, filtres)
    crise = repository.plans_en_cours(db, user)

    return KpiTableauDeBordOut(
        periode={
            "debut": debut.isoformat(),
            "fin": fin.isoformat(),
            "granularite": granularite,
            "fuseau": periode["fuseau"],
        },
        filtres={
            "commune_id": filtres.commune_id,
            "type_code": filtres.type_code,
            "evenement": filtres.evenement,
            "type_moyen": filtres.type_moyen,
        },
        resume=resume,
        series=series,
        repartition_gravite=repartition,
        modules=modules,
        moyens=moyens,
        crise=crise,
        lu_le=datetime.now(timezone.utc).isoformat(),
    ).model_dump()
