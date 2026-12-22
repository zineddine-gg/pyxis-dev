"""Suite 13, tâche 102 : rapport de chaque exercice (décret 19-59, art. 48) et communes sans exercice (art. 47). Routes à
inscrire avant celles de `exercices/router.py` (« /rapports » y serait lu comme un numéro d'exercice)."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.piece_jointe import piece_jointe
from app.modules.auth.models import User
from app.modules.exercices.programme import communes_sans_exercice
from app.modules.exercices.rapport import RapportExercice, RapportExerciceService, rapport_exercice_pdf

router = APIRouter(prefix="/api/exercices", tags=["exercices"])


class RapportExerciceResume(BaseModel):
    exercice_id: int
    reference: str
    type_code: str
    territoire: str
    date_prevue: date
    termine_le: datetime | None
    fin: str
    note: float | None
    destinataire: str
    # Pour l'écran en arabe : rôle et territoire à part (le libellé ci-dessus est en français).
    destinataire_role: str
    destinataire_territoire: str | None = None
    # Aucun compte du destinataire : l'autorité transmet le rapport par ses canaux.
    a_transmettre: bool

    @classmethod
    def of(cls, r: RapportExercice, service: RapportExerciceService) -> "RapportExerciceResume":
        c = r.contenu
        return cls(exercice_id=r.exercice_id, reference=r.reference, type_code=c["type_code"], territoire=c["territoire"],
                   date_prevue=c["date_prevue"], termine_le=c.get("termine_le"), fin=c["fin"],
                   note=(c.get("note") or {}).get("note"), destinataire=service.destinataire_libelle(r),
                   destinataire_role=r.destinataire_role,
                   destinataire_territoire=service.destinataire_territoire(r),
                   a_transmettre=r.destinataires_prevenus == 0)


class RapportExerciceOut(RapportExerciceResume):
    contenu: dict

    @classmethod
    def of(cls, r: RapportExercice, service: RapportExerciceService) -> "RapportExerciceOut":
        return cls(**RapportExerciceResume.of(r, service).model_dump(), contenu=r.contenu)


class CommuneOut(BaseModel):
    id: int
    nom: str


class SansExerciceOut(BaseModel):
    annee: int
    communes: list[CommuneOut]


@router.get("/rapports", response_model=list[RapportExerciceResume])
def list_reports(db: Session = Depends(get_db),
                 user: User = Depends(require_permission(Perm.RAPPORT_LIRE, Perm.EXERCICE_LIRE))) -> list[RapportExerciceResume]:
    service = RapportExerciceService(db)
    return [RapportExerciceResume.of(r, service) for r in service.lister(user)]


@router.get("/communes-sans-exercice", response_model=SansExerciceOut)
def communes_without_exercise(annee: int | None = Query(default=None, ge=2020, le=2100), db: Session = Depends(get_db),
                              user: User = Depends(require_permission(Perm.EXERCICE_LIRE))) -> SansExerciceOut:
    """Le wali (et le secrétaire général de la wilaya) voit les communes sans exercice dans l'année."""
    annee, communes = communes_sans_exercice(db, user, annee)
    return SansExerciceOut(annee=annee, communes=[CommuneOut(id=c.id, nom=c.nom) for c in communes])


@router.get("/{exercice_id}/rapport", response_model=RapportExerciceOut)
def report(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RapportExerciceOut:
    service = RapportExerciceService(db)
    return RapportExerciceOut.of(service.get_for(exercice_id, user), service)


@router.get("/{exercice_id}/rapport/pdf")
def report_pdf(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    service = RapportExerciceService(db)
    rapport = service.get_for(exercice_id, user)
    return Response(content=rapport_exercice_pdf(rapport.contenu, rapport.reference, service.destinataire_libelle(rapport)),
                    media_type="application/pdf", headers=piece_jointe(f"{rapport.reference}.pdf"))
