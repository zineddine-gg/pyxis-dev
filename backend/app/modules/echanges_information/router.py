"""Routes des échanges entre le président de l'APC (commune) ou le wali (wilaya) et le PCF du module 4 de son
territoire (D16)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.echanges_information.models import COTES, MessageInformation
from app.modules.echanges_information.service import (
    LIMITE_DEFAUT,
    LIMITE_MAX,
    TEXTE_MAX,
    EchangeInformationService,
    nom_du_territoire,
    titre_officiel,
)
from app.modules.plans.models import Plan

router = APIRouter(prefix="/api/echanges-information", tags=["Échanges d'information"])

_acces = require_permission(Perm.INFORMATION_ECHANGER)


class ParticipantOut(BaseModel):
    id: int
    nom: str
    role: str
    # Titre officiel (ex. « Président de l'APC de … », « Cabinet de wilaya ») ; vide : l'écran affiche le nom.
    titre: str | None

    @classmethod
    def of(cls, user: User, cote: str) -> "ParticipantOut":
        return cls(id=user.id, nom=user.nom_complet, role=COTES[cote], titre=titre_officiel(user))


class PlanActifOut(BaseModel):
    id: int
    reference: str
    libelle: str
    type_libelle: str
    exercice: bool

    @classmethod
    def of(cls, plan: Plan) -> "PlanActifOut":
        return cls(id=plan.id, reference=plan.reference, libelle=plan.libelle,
                   type_libelle=plan.type_ref.libelle if plan.type_ref else plan.type_code, exercice=plan.exercice)


class MessageOut(BaseModel):
    id: int
    cote: str
    de_moi: bool
    auteur: ParticipantOut
    texte: str
    plan_id: int | None
    plan_reference: str | None
    cree_le: datetime
    lu_le: datetime | None

    @classmethod
    def of(cls, m: MessageInformation, user: User) -> "MessageOut":
        return cls(id=m.id, cote=m.cote, de_moi=m.auteur_id == user.id, auteur=ParticipantOut.of(m.auteur, m.cote),
                   texte=m.texte, plan_id=m.plan_id, plan_reference=m.plan.reference if m.plan else None,
                   cree_le=m.cree_le, lu_le=m.lu_le)


class ConversationOut(BaseModel):
    territoire_id: int
    territoire: str
    # Nom seul (« El Kseur ») : l'écran compose « la commune de … » dans la langue choisie.
    territoire_nom: str = ""
    territoire_type: str
    cote: str
    interlocuteurs: list[ParticipantOut]
    peut_ecrire: bool
    plans_actifs: list[PlanActifOut]
    messages: list[MessageOut]
    a_plus: bool
    non_lus: int
    texte_max: int


class MessageIn(BaseModel):
    # Garde-fou de taille ; la limite exacte (2 000 caractères, sans les blancs de bord) est vérifiée par le service.
    texte: str = Field(max_length=TEXTE_MAX * 2)
    plan_id: int | None = None


class CompteOut(BaseModel):
    non_lus: int


@router.get("", response_model=ConversationOut)
def conversation(
    limit: int = Query(default=LIMITE_DEFAUT, ge=1, le=LIMITE_MAX),
    avant: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    user: User = Depends(_acces),
) -> ConversationOut:
    service = EchangeInformationService(db)
    cote = service.cote(user)
    autre = service.cote_en_face(cote, user.territoire)
    interlocuteurs = service.interlocuteurs(user)
    messages, a_plus = service.conversation(user, limit, avant)
    territoire = user.territoire
    return ConversationOut(
        territoire_id=territoire.id, territoire=nom_du_territoire(territoire), territoire_nom=territoire.nom,
        territoire_type=territoire.type,
        cote=cote, interlocuteurs=[ParticipantOut.of(u, autre) for u in interlocuteurs],
        peut_ecrire=bool(interlocuteurs), plans_actifs=[PlanActifOut.of(p) for p in service.plans_actifs(user)],
        messages=[MessageOut.of(m, user) for m in messages], a_plus=a_plus, non_lus=service.non_lus(user),
        texte_max=TEXTE_MAX,
    )


@router.get("/non-lus", response_model=CompteOut)
def unread(db: Session = Depends(get_db), user: User = Depends(_acces)) -> CompteOut:
    return CompteOut(non_lus=EchangeInformationService(db).non_lus(user))


@router.post("/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def send(data: MessageIn, db: Session = Depends(get_db), user: User = Depends(_acces)) -> MessageOut:
    return MessageOut.of(EchangeInformationService(db).envoyer(user, data.texte, data.plan_id), user)


@router.post("/lu", response_model=CompteOut)
def mark_read(db: Session = Depends(get_db), user: User = Depends(_acces)) -> CompteOut:
    """Marque comme lus les messages reçus ; renvoie le nombre de messages qui restent non lus (zéro)."""
    service = EchangeInformationService(db)
    service.marquer_lus(user)
    return CompteOut(non_lus=service.non_lus(user))
