"""Programme annuel des exercices (L6, EQ02-455 ; décret 19-59, art. 47) : programmer, lancer, annuler, rappeler.

Choix de l'application (L6, à valider) :
- le titulaire de l'autorité du territoire (président de l'APC pour la commune, wali pour la wilaya) programme et
  annule ; le secrétaire général du territoire lit le programme ; le wali lit aussi celui des communes de sa wilaya ;
- lancer un exercice déclenche le plan du territoire en exercice (`plans.exercice`, même circuit qu'un plan réel,
  notifications préfixées « [EXERCICE] ») ; le lancement suit les règles du déclenchement (autorité ou son
  représentant, un plan par type et par territoire) et n'est permis qu'à partir de la date prévue ;
- un rappel est envoyé une fois, `RAPPEL_JOURS` jours avant la date, à l'autorité et au secrétaire général.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.designations import horloge
from app.modules.exercices.models import (
    MOTIFS_ANNULATION, PRECISION_MAX, RAPPEL_JOURS, ExerciceProgramme,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import autorites_crise, est_autorite
from app.modules.plans.service import PlanService
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository


def _now() -> datetime:
    return datetime.now(UTC)


def _jour(d: date) -> str:
    return d.strftime("%d/%m/%Y")


class ExerciceService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.territoires = TerritoireRepository(db)
        self.modules = ModuleRepository(db)

    # ------------------------------------------------------------------ droits

    def _territoire_autorite(self, user: User) -> Territoire:
        territoire = user.territoire
        if user.role_code not in (RoleCode.PRESIDENT_APC, RoleCode.WALI) or territoire is None \
                or not est_autorite(user, territoire):
            raise PermissionDeniedError(
                "Seuls le wali (wilaya) et le président de l'APC (commune) programment les exercices de leur territoire."
            )
        return territoire

    def territoires_lisibles(self, user: User) -> set[int]:
        """L'autorité et le secrétaire général : leur territoire ; le wali et le SG de wilaya : aussi ses communes."""
        territoire = user.territoire
        if territoire is None or user.role_code not in (
            RoleCode.PRESIDENT_APC, RoleCode.WALI, RoleCode.SECRETAIRE_GENERAL,
        ):
            raise PermissionDeniedError("Le programme des exercices se lit par l'autorité et le secrétaire général.")
        ids = {territoire.id}
        if territoire.type == "wilaya":
            ids |= {c.id for c in self.territoires.children(territoire.id)}
        return ids

    def _sg(self, territoire: Territoire) -> list[User]:
        return self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={territoire.id})

    def get_for(self, exercice_id: int, user: User) -> ExerciceProgramme:
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None or exercice.territoire_id not in self.territoires_lisibles(user):
            raise NotFoundError("Exercice introuvable.")
        return exercice

    # ------------------------------------------------------------------ lecture

    def lister(self, user: User, annee: int | None = None) -> list[ExerciceProgramme]:
        stmt = select(ExerciceProgramme).where(ExerciceProgramme.territoire_id.in_(self.territoires_lisibles(user)))
        if annee is not None:
            stmt = stmt.where(ExerciceProgramme.annee == annee)
        return list(self.db.scalars(stmt.order_by(ExerciceProgramme.date_prevue, ExerciceProgramme.id)))

    # ------------------------------------------------------------------ programmation

    def programmer(self, user: User, date_prevue: date, type_code: str) -> ExerciceProgramme:
        territoire = self._territoire_autorite(user)
        type_ = self.modules.get_type(type_code or "")
        if type_ is None:
            raise NotFoundError("Type de catastrophe inconnu.")
        aujourdhui = horloge.aujourdhui(self.db)
        if date_prevue < aujourdhui:
            raise BusinessRuleError("La date de l'exercice ne peut pas être dans le passé.")
        # Choix de l'application : le programme est celui de l'année en cours ou de la suivante.
        if date_prevue.year > aujourdhui.year + 1:
            raise BusinessRuleError("Programmez les exercices de cette année ou de l'année prochaine.")
        with atomic(self.db):
            doublon = self.db.scalar(
                select(ExerciceProgramme).where(
                    ExerciceProgramme.territoire_id == territoire.id,
                    ExerciceProgramme.type_code == type_.code,
                    ExerciceProgramme.date_prevue == date_prevue,
                    ExerciceProgramme.statut == "prevu",
                ).limit(1)
            )
            if doublon is not None:
                raise ConflictError("Un exercice de ce type est déjà programmé à cette date.")
            exercice = ExerciceProgramme(
                territoire_id=territoire.id, annee=date_prevue.year, date_prevue=date_prevue, type_code=type_.code,
                statut="prevu", cree_par_id=user.id, cree_le=_now(),
            )
            self.db.add(exercice)
            self.db.flush()
            notifier(
                self.db, self._sg(territoire), Evenement.EXERCICE_PROGRAMME,
                f"Exercice programmé sur {territoire.nom} le {_jour(date_prevue)} : {type_.libelle.lower()} "
                "(décret 19-59, art. 47).",
                "exercice", exercice.id, exercice=True,
            )
            journaliser(
                self.db, user, "EXERCICE_PROGRAMME", "exercice", exercice.id, territoire=territoire.nom,
                type=type_.code, date=date_prevue.isoformat(), exercice=True,
            )
            # Programmé à moins de RAPPEL_JOURS jours : le rappel part tout de suite (une fois).
            self._rappeler(exercice, aujourdhui)
        self.db.refresh(exercice)
        return exercice

    def annuler(self, exercice_id: int, user: User, motif: str, precision: str = "") -> ExerciceProgramme:
        territoire = self._territoire_autorite(user)
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None or exercice.territoire_id != territoire.id:
            raise NotFoundError("Exercice introuvable.")
        if exercice.statut != "prevu":
            raise ConflictError("Seul un exercice programmé, pas encore lancé, s'annule.")
        if motif not in MOTIFS_ANNULATION:
            raise BusinessRuleError("Motif inconnu.")
        texte = (precision or "").strip()
        if len(texte) > PRECISION_MAX:
            raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
        if motif == "autre" and len(texte) < 5:
            raise BusinessRuleError("Précisez le motif (5 caractères au moins).")
        with atomic(self.db):
            exercice.statut = "annule"
            exercice.annule_le = _now()
            exercice.annule_par_id = user.id
            exercice.motif_annulation = motif
            exercice.precision_annulation = texte
            self.db.flush()
            notifier(
                self.db, self._sg(territoire), Evenement.EXERCICE_ANNULE,
                f"Exercice du {_jour(exercice.date_prevue)} sur {territoire.nom} annulé. Motif : "
                f"{MOTIFS_ANNULATION[motif]}{' — ' + texte if texte else ''}.",
                "exercice", exercice.id, exercice=True,
            )
            journaliser(self.db, user, "EXERCICE_ANNULE", "exercice", exercice.id, territoire=territoire.nom,
                        motif=motif, precision=texte or None, exercice=True)
        self.db.refresh(exercice)
        return exercice

    # ------------------------------------------------------------------ lancement

    def lancer(self, exercice_id: int, user: User, gravite: str | None = None) -> ExerciceProgramme:
        """Déclenche le plan du territoire en exercice (mêmes droits et règles que le déclenchement : l'autorité ou son
        représentant en cours, un plan actif par type et par territoire)."""
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None:
            raise NotFoundError("Exercice introuvable.")
        territoire = exercice.territoire
        if exercice.statut != "prevu":
            raise ConflictError("Cet exercice est déjà lancé ou annulé.")
        if exercice.date_prevue > horloge.aujourdhui(self.db):
            raise BusinessRuleError(f"L'exercice se lance à partir du {_jour(exercice.date_prevue)}.")
        with atomic(self.db):
            plan = PlanService(self.db).declencher(
                user, exercice.type_code,
                f"Exercice programmé du {_jour(exercice.date_prevue)} (décret 19-59, art. 47).",
                exercice=True, territoire=territoire, gravite=gravite,
            )
            exercice.statut = "lance"
            exercice.plan_id = plan.id
            exercice.lance_le = _now()
            self.db.flush()
            journaliser(self.db, user, "EXERCICE_LANCE", "exercice", exercice.id, territoire=territoire.nom,
                        plan=plan.id, type=exercice.type_code, exercice=True)
        self.db.refresh(exercice)
        return exercice

    # ------------------------------------------------------------------ rappel

    def _rappeler(self, exercice: ExerciceProgramme, aujourdhui: date) -> bool:
        if exercice.statut != "prevu" or exercice.rappel_le is not None:
            return False
        if exercice.date_prevue - aujourdhui > timedelta(days=RAPPEL_JOURS):
            return False
        territoire = exercice.territoire
        dans = (exercice.date_prevue - aujourdhui).days
        quand = "aujourd'hui" if dans <= 0 else ("demain" if dans == 1 else f"dans {dans} jours")
        notifier(
            self.db, [*autorites_crise(self.db, territoire), *self._sg(territoire)], Evenement.EXERCICE_RAPPEL,
            f"Rappel : exercice {exercice.type_ref.libelle.lower()} sur {territoire.nom} {quand} "
            f"({_jour(exercice.date_prevue)}).",
            "exercice", exercice.id, exercice=True,
        )
        exercice.rappel_le = _now()
        self.db.flush()
        return True

    def rappeler(self) -> list[ExerciceProgramme]:
        """Tâche périodique : rappel des exercices programmés qui approchent (une fois par exercice)."""
        aujourdhui = horloge.aujourdhui(self.db)
        limite = aujourdhui + timedelta(days=RAPPEL_JOURS)
        envoyes = []
        with atomic(self.db):
            candidats = self.db.scalars(
                select(ExerciceProgramme).where(
                    ExerciceProgramme.statut == "prevu",
                    ExerciceProgramme.rappel_le.is_(None),
                    ExerciceProgramme.date_prevue <= limite,
                )
            )
            for exercice in list(candidats):
                if self._rappeler(exercice, aujourdhui):
                    envoyes.append(exercice)
        return envoyes
