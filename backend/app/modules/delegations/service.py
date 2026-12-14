"""Représentant du wali ou du président de l'APC (décret 19-59, art. 29 et 36) : création, liste et révocation des
délégations. L'effet (droits de conduite de la crise, notifications) est dans plans/destinataires.py."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import AUTORITES, ROLES_DELEGUES, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.delegations.models import (
    DUREE_MAX_JOURS, MOTIFS_DELEGATION, PRECISION_DELEGATION_MAX, DelegationAutorite, _aware,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.destinataires import delegation_de, est_autorite
from app.modules.territoires.models import Territoire

# Marge sur le début : une délégation « tout de suite » envoyée quelques secondes plus tard reste acceptée.
_MARGE_DEBUT = timedelta(minutes=5)
_TITRE = {"commune": "président de l'APC", "wilaya": "wali"}


def _now() -> datetime:
    return datetime.now(UTC)


def _date(value: datetime) -> str:
    return _aware(value).strftime("%d/%m/%Y %H:%M")


class DelegationService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    # ------------------------------------------------------------------ droits

    @staticmethod
    def territoire_de(autorite: User) -> Territoire:
        """Territoire de l'autorité qui délègue : le wali (wilaya) ou le président de l'APC (commune). Le ministre n'est
        pas concerné (plans nationaux hors périmètre)."""
        territoire = autorite.territoire
        if (
            autorite.role_code not in (RoleCode.PRESIDENT_APC, RoleCode.WALI) or territoire is None
            or not est_autorite(autorite, territoire)
        ):
            raise PermissionDeniedError(
                "Seuls le wali (wilaya) et le président de l'APC (commune) désignent leur représentant."
            )
        return territoire

    def candidats(self, autorite: User) -> list[User]:
        """Comptes que l'autorité peut désigner : actifs, de son territoire, secrétaire général, directeur (PCF)
        ou responsable de module (PCO) (jamais un citoyen, un agent, l'administrateur ou une autre autorité)."""
        territoire = self.territoire_de(autorite)
        return [u for u in self.users.active(set(ROLES_DELEGUES), territoire_ids={territoire.id}) if u.id != autorite.id]

    # ------------------------------------------------------------------ création

    def creer(
        self, autorite: User, delegue_id: int, debut: datetime | None, fin: datetime, motif: str, precision: str = "",
        now: datetime | None = None,
    ) -> DelegationAutorite:
        now = _aware(now or _now()).astimezone(UTC)
        territoire = self.territoire_de(autorite)
        delegue = self.users.get(delegue_id)
        if delegue is None or not delegue.actif:
            raise NotFoundError("Compte introuvable ou désactivé.")
        if delegue.id == autorite.id:
            raise BusinessRuleError("Vous ne pouvez pas vous désigner vous-même.")
        if delegue.territoire_id != territoire.id:
            raise BusinessRuleError("Le représentant doit être un compte de votre territoire.")
        if delegue.role_code in AUTORITES or delegue.role_code not in ROLES_DELEGUES:
            raise BusinessRuleError(
                "Le représentant est le secrétaire général, un directeur (PCF) ou un responsable de module (PCO) de votre "
                "territoire "
                "(ni citoyen, ni agent, ni administrateur, ni autre autorité)."
            )
        if motif not in MOTIFS_DELEGATION:
            raise BusinessRuleError("Motif inconnu.")
        texte = (precision or "").strip()
        if len(texte) > PRECISION_DELEGATION_MAX:
            raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_DELEGATION_MAX} caractères.")
        if motif == "autre" and len(texte) < 5:
            raise BusinessRuleError("Précisez le motif (5 caractères au moins).")
        # Ramenées en UTC : SQLite garde l'heure sans son décalage et la relit comme UTC (une date « +01:00 » serait
        # décalée d'une heure). Même règle que la commission.
        debut = _aware(debut).astimezone(UTC) if debut is not None else now
        fin = _aware(fin).astimezone(UTC)
        if debut < now - _MARGE_DEBUT:
            raise BusinessRuleError("Le début de la délégation ne peut pas être dans le passé.")
        if debut < now:
            debut = now
        if fin <= debut:
            raise BusinessRuleError("La fin de la délégation doit venir après son début.")
        if fin - debut > timedelta(days=DUREE_MAX_JOURS):
            raise BusinessRuleError(
                f"Une délégation dure {DUREE_MAX_JOURS} jours au plus ; renouvelez-la ensuite par une nouvelle délégation."
            )
        with atomic(self.db):
            # Une seule délégation à la fois par territoire : toute délégation non révoquée qui chevauche est refusée.
            chevauche = self.db.scalar(
                select(DelegationAutorite).where(
                    DelegationAutorite.territoire_id == territoire.id,
                    DelegationAutorite.revoquee_le.is_(None),
                    DelegationAutorite.fin > debut,
                    DelegationAutorite.debut < fin,
                ).limit(1)
            )
            if chevauche is not None:
                raise ConflictError(
                    f"Une délégation à {chevauche.delegue.nom_complet} couvre déjà cette période (jusqu'au "
                    f"{_date(chevauche.fin)}) : révoquez-la d'abord."
                )
            delegation = DelegationAutorite(
                autorite_id=autorite.id, delegue_id=delegue.id, territoire_id=territoire.id, debut=debut, fin=fin,
                motif=motif, precision=texte, cree_le=now,
            )
            self.db.add(delegation)
            self.db.flush()
            titre = _TITRE.get(territoire.type, "autorité")
            message = (
                f"Le {titre} de {territoire.nom} ({autorite.nom_complet}) désigne {delegue.nom_complet} comme son "
                f"représentant pour la conduite de la crise (décret 19-59, art. 29 et 36), du {_date(debut)} au "
                f"{_date(fin)}. Motif : {MOTIFS_DELEGATION[motif]}{' — ' + texte if texte else ''}."
            )
            notifier(self.db, [delegue, *self._sg(territoire)], Evenement.DELEGATION_DONNEE, message,
                     "delegation", delegation.id)
            journaliser(
                self.db, autorite, "DELEGATION_DONNEE", "delegation", delegation.id, territoire=territoire.nom,
                delegue=delegue.nom_complet, delegue_id=delegue.id, debut=debut.isoformat(), fin=fin.isoformat(),
                motif=motif, precision=texte or None,
            )
        self.db.refresh(delegation)
        return delegation

    def _sg(self, territoire: Territoire) -> list[User]:
        return self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={territoire.id})

    # ------------------------------------------------------------------ révocation

    def revoquer(self, delegation_id: int, autorite: User, now: datetime | None = None) -> DelegationAutorite:
        now = now or _now()
        territoire = self.territoire_de(autorite)
        delegation = self.db.get(DelegationAutorite, delegation_id)
        if delegation is None or delegation.territoire_id != territoire.id:
            raise NotFoundError("Délégation introuvable.")
        if delegation.revoquee_le is not None:
            raise ConflictError("Cette délégation est déjà révoquée.")
        if _aware(delegation.fin) <= now:
            raise ConflictError("Cette délégation est déjà terminée.")
        with atomic(self.db):
            delegation.revoquee_le = now
            delegation.revoquee_par_id = autorite.id
            self.db.flush()
            titre = _TITRE.get(territoire.type, "autorité")
            notifier(
                self.db, [delegation.delegue, *self._sg(territoire)], Evenement.DELEGATION_REVOQUEE,
                f"Le {titre} de {territoire.nom} a mis fin à la délégation de {delegation.delegue.nom_complet} "
                f"(prévue jusqu'au {_date(delegation.fin)}).",
                "delegation", delegation.id,
            )
            journaliser(self.db, autorite, "DELEGATION_REVOQUEE", "delegation", delegation.id,
                        territoire=territoire.nom, delegue=delegation.delegue.nom_complet, delegue_id=delegation.delegue_id)
        self.db.refresh(delegation)
        return delegation

    # ------------------------------------------------------------------ lecture

    def lister(self, user: User) -> list[DelegationAutorite]:
        """L'autorité : les délégations de son territoire ; un autre compte : celles dont il est le représentant."""
        stmt = select(DelegationAutorite)
        if user.role_code in (RoleCode.PRESIDENT_APC, RoleCode.WALI):
            territoire = self.territoire_de(user)
            stmt = stmt.where(DelegationAutorite.territoire_id == territoire.id)
        else:
            stmt = stmt.where(DelegationAutorite.delegue_id == user.id)
        return list(self.db.scalars(stmt.order_by(DelegationAutorite.debut.desc(), DelegationAutorite.id.desc()).limit(100)))

    def active_de(self, user: User) -> DelegationAutorite | None:
        """Délégation en cours dont le compte est le représentant (pour /api/auth/me)."""
        return delegation_de(self.db, user)
