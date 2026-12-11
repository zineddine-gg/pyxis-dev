"""Historique des signalements de la wilaya, pour l'administrateur : il repère les auteurs abusifs
(signalements rejetés à répétition) et peut les bannir, c'est-à-dire désactiver leur compte citoyen.
Un compte banni ne peut plus se connecter ; il peut être réactivé."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm, RoleCode
from app.core.database import atomic, get_db
from app.core.exceptions import NotFoundError, PermissionDeniedError, exiger_motif
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import CATEGORIES, Statut
from app.modules.territoires.scope import wilaya_administree

router = APIRouter(prefix="/api/admin/signalements", tags=["Administration"])
_moderateur = require_permission(Perm.SIGNALEMENT_MODERER)


class AuteurOut(BaseModel):
    id: int
    nom_complet: str
    email: str
    role_code: str
    actif: bool
    signalements: int
    rejetes: int


class HistoriqueOut(BaseModel):
    id: int
    reference: str
    cree_le: datetime
    categorie_libelle: str
    description: str
    commune: str
    statut: str
    gravite: int | None
    motif_decision: str | None
    auteur: AuteurOut


class BanIn(BaseModel):
    motif: str = Field(default="", max_length=500)


class ModerationService:
    def __init__(self, db: Session):
        self.db = db

    def historique(
        self, admin: User, statut: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[tuple[Signalement, dict]]:
        perimetre = wilaya_administree(self.db, admin)
        if not perimetre:
            return []
        stmt = select(Signalement).where(Signalement.commune_id.in_(perimetre))
        if statut:
            stmt = stmt.where(Signalement.statut == statut)
        rows = list(
            self.db.scalars(
                stmt.order_by(Signalement.cree_le.desc(), Signalement.id.desc()).limit(limit).offset(offset)
            )
        )
        compteurs = self._compteurs({s.auteur_id for s in rows}, perimetre)
        return [(s, compteurs.get(s.auteur_id, {"signalements": 0, "rejetes": 0})) for s in rows]

    def _compteurs(self, auteurs: set[int], perimetre: set[int]) -> dict[int, dict[str, int]]:
        """Pour chaque auteur : nombre de signalements dans la wilaya, et combien ont été rejetés."""
        if not auteurs:
            return {}
        stmt = (
            select(
                Signalement.auteur_id,
                func.count(Signalement.id),
                func.sum(case((Signalement.statut == Statut.REJETE, 1), else_=0)),
            )
            .where(Signalement.auteur_id.in_(auteurs), Signalement.commune_id.in_(perimetre))
            .group_by(Signalement.auteur_id)
        )
        return {a: {"signalements": n, "rejetes": int(r or 0)} for a, n, r in self.db.execute(stmt)}

    def _auteur(self, user_id: int, admin: User) -> User:
        """Citoyen qui a signalé au moins une fois dans la wilaya de l'administrateur."""
        perimetre = wilaya_administree(self.db, admin)
        user = self.db.get(User, user_id)
        a_signale = perimetre and self.db.scalar(
            select(func.count(Signalement.id)).where(Signalement.auteur_id == user_id, Signalement.commune_id.in_(perimetre))
        )
        if user is None or not a_signale:
            raise NotFoundError("Auteur introuvable dans les signalements de votre wilaya.")
        if user.role_code != RoleCode.CITOYEN:
            raise PermissionDeniedError("Seul un compte citoyen peut être banni ; les autres comptes se gèrent dans « Comptes ».")
        return user

    def bannir(self, user_id: int, motif: str, admin: User) -> User:
        user = self._auteur(user_id, admin)
        texte = exiger_motif(motif)
        with atomic(self.db):
            user.actif = False
            journaliser(self.db, admin, "COMPTE_BANNI", "utilisateur", user.id, email=user.email, motif=texte)
        return user

    def reactiver(self, user_id: int, admin: User) -> User:
        user = self._auteur(user_id, admin)
        with atomic(self.db):
            user.actif = True
            journaliser(self.db, admin, "COMPTE_REACTIVE", "utilisateur", user.id, email=user.email)
        return user


def _auteur_out(user: User, compteur: dict) -> AuteurOut:
    return AuteurOut(
        id=user.id, nom_complet=user.nom_complet, email=user.email, role_code=user.role_code, actif=user.actif,
        signalements=compteur["signalements"], rejetes=compteur["rejetes"],
    )


@router.get("", response_model=list[HistoriqueOut])
def historique(
    statut: str | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    admin: User = Depends(_moderateur),
) -> list[HistoriqueOut]:
    return [
        HistoriqueOut(
            id=s.id,
            reference=s.reference,
            cree_le=s.cree_le,
            categorie_libelle=CATEGORIES.get(s.categorie, s.categorie),
            description=s.description,
            commune=s.commune_ref.nom if s.commune_ref else s.commune,
            statut=s.statut,
            gravite=s.gravite,
            motif_decision=s.motif_decision,
            auteur=_auteur_out(s.auteur, compteur),
        )
        for s, compteur in ModerationService(db).historique(admin, statut, page.limit, page.offset)
    ]


@router.post("/auteurs/{user_id}/bannir", response_model=AuteurOut)
def bannir(user_id: int, data: BanIn, db: Session = Depends(get_db), admin: User = Depends(_moderateur)) -> AuteurOut:
    service = ModerationService(db)
    user = service.bannir(user_id, data.motif, admin)
    perimetre = wilaya_administree(db, admin)
    return _auteur_out(user, service._compteurs({user.id}, perimetre)[user.id])


@router.post("/auteurs/{user_id}/reactiver", response_model=AuteurOut)
def reactiver(user_id: int, db: Session = Depends(get_db), admin: User = Depends(_moderateur)) -> AuteurOut:
    service = ModerationService(db)
    user = service.reactiver(user_id, admin)
    perimetre = wilaya_administree(db, admin)
    return _auteur_out(user, service._compteurs({user.id}, perimetre)[user.id])
