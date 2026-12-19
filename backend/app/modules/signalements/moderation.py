"""Historique des signalements de la wilaya, pour l'administrateur : il repère les auteurs abusifs
(signalements rejetés à répétition) et peut les bannir, c'est-à-dire désactiver leur compte citoyen.
Un compte banni ne peut plus se connecter ; il peut être réactivé."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm, RoleCode
from app.core.database import atomic, get_db
from app.core.exceptions import BusinessRuleError, MotifRequisError, NotFoundError, PermissionDeniedError
from app.core.pagination import Page
from app.core.security import invalider_jetons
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


# Suite 3, tâche 18 : motif du bannissement choisi parmi des motifs prédéfinis (puces à l'écran), avec une précision
# dictée ; plus de texte libre seul. Liste : choix de l'application (aucun texte ne fixe ces motifs).
MOTIFS_BANNISSEMENT: dict[str, str] = {
    "faux_repetes": "Signalements faux à répétition",
    "malveillant": "Signalements malveillants (fausse alerte volontaire)",
    "propos_injurieux": "Propos injurieux ou menaçants dans les signalements",
    "autre": "Autre motif",
}
MotifBannissement = Literal["faux_repetes", "malveillant", "propos_injurieux", "autre"]
PRECISION_BANNISSEMENT_MAX = 500


class BanIn(BaseModel):
    motif: MotifBannissement
    precision: str = Field(default="", max_length=PRECISION_BANNISSEMENT_MAX)


class ModerationService:
    def __init__(self, db: Session):
        self.db = db

    def historique(
        self, admin: User, statut: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[tuple[Signalement, dict]]:
        perimetre = wilaya_administree(self.db, admin)
        if not perimetre:
            return []
        # Lot 1 : les signalements d'exercice (faits par le pilote) ne sont pas des signalements de citoyens.
        stmt = select(Signalement).where(Signalement.commune_id.in_(perimetre), Signalement.exercice.is_not(True))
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
            .where(Signalement.auteur_id.in_(auteurs), Signalement.commune_id.in_(perimetre),
                   Signalement.exercice.is_not(True))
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

    def bannir(self, user_id: int, motif: str, admin: User, precision: str = "") -> User:
        user = self._auteur(user_id, admin)
        if motif not in MOTIFS_BANNISSEMENT:
            raise BusinessRuleError("Motif inconnu : choisissez-le dans la liste.")
        texte = (precision or "").strip()
        if motif == "autre" and len(texte) < 5:
            raise MotifRequisError("Précisez le motif (5 caractères au moins).")
        with atomic(self.db):
            user.actif = False
            invalider_jetons(user)  # suite 4, tâche 29 : réactivé plus tard, il devra se reconnecter
            journaliser(self.db, admin, "COMPTE_BANNI", "utilisateur", user.id, motif=motif,
                        motif_libelle=MOTIFS_BANNISSEMENT[motif], precision=texte or None)
        return user

    def reactiver(self, user_id: int, admin: User) -> User:
        user = self._auteur(user_id, admin)
        with atomic(self.db):
            user.actif = True
            journaliser(self.db, admin, "COMPTE_REACTIVE", "utilisateur", user.id)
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
    user = service.bannir(user_id, data.motif, admin, data.precision)
    perimetre = wilaya_administree(db, admin)
    return _auteur_out(user, service._compteurs({user.id}, perimetre)[user.id])


@router.post("/auteurs/{user_id}/reactiver", response_model=AuteurOut)
def reactiver(user_id: int, db: Session = Depends(get_db), admin: User = Depends(_moderateur)) -> AuteurOut:
    service = ModerationService(db)
    user = service.reactiver(user_id, admin)
    perimetre = wilaya_administree(db, admin)
    return _auteur_out(user, service._compteurs({user.id}, perimetre)[user.id])
