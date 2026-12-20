from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.llm.client import LLMError
from app.llm.generator import generer_scenario
from app.models.scenario import Scenario
from app.schemas.scenario import (
    ChangementStatut,
    DemandeScenario,
    ScenarioRecu,
    ScenarioResume,
)

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


def _recu(row: Scenario) -> ScenarioRecu:
    return ScenarioRecu(
        id=row.id,
        titre=row.titre,
        statut=row.statut,
        document_source=row.document_source,
        created_at=row.created_at,
        contenu=row.contenu,
    )


@router.post("", response_model=ScenarioRecu, status_code=201)
def creer(demande: DemandeScenario, db: Session = Depends(get_db)):
    """Generate a scenario from the corpus. It is always saved as « brouillon »."""
    try:
        jeu = generer_scenario(db, demande.theme, demande.document_source, demande.k)
    except LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    row = Scenario(
        titre=jeu.titre,
        document_source=demande.document_source,
        contenu=jeu.model_dump(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _recu(row)


@router.get("", response_model=list[ScenarioResume])
def lister(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Scenario).order_by(Scenario.id.desc()).limit(limit).offset(offset)
    ).all()


@router.get("/{scenario_id}", response_model=ScenarioRecu)
def detail(scenario_id: int, db: Session = Depends(get_db)):
    row = db.get(Scenario, scenario_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Scénario introuvable")
    return _recu(row)


@router.patch("/{scenario_id}/statut", response_model=ScenarioRecu)
def valider(scenario_id: int, demande: ChangementStatut, db: Session = Depends(get_db)):
    """A human validates the scenario: the AI never does."""
    row = db.get(Scenario, scenario_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Scénario introuvable")
    row.statut = demande.statut
    db.commit()
    db.refresh(row)
    return _recu(row)
