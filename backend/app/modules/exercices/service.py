"""Programme annuel des exercices (L6, EQ02-455 ; décret 19-59, art. 47) : programmer, lancer, annuler, rappeler.

Choix de l'application (L6, à valider) :
- le titulaire de l'autorité du territoire (président de l'APC pour la commune, wali pour la wilaya) programme et
  annule ; le secrétaire général du territoire lit le programme ; le wali lit aussi celui des communes de sa wilaya ;
- lancer un exercice déclenche le plan du territoire en exercice (`plans.exercice`, même circuit qu'un plan réel,
  notifications préfixées « [EXERCICE] ») ; le lancement suit les règles du déclenchement (autorité ou son
  représentant, un plan par type et par territoire) et n'est permis qu'à partir de la date prévue ;
- un rappel est envoyé une fois, `RAPPEL_JOURS` jours avant la date, à l'autorité et au secrétaire général ;
- correction du 11/12 (art. 47 : programme établi « en concertation avec la protection civile ») : l'exercice
  programmé est soumis au PCF du module 1 (Protection civile) du territoire, qui donne un avis (favorable, ou
  favorable avec réserves et une précision dictée) ; l'autorité n'arrête l'exercice qu'après cet avis, et seul un
  exercice arrêté se lance ;
- relecture L6 (choix de l'application) : tant que l'avis manque, l'autorité peut redemander l'avis (route
  « relancer »), et le rappel automatique avant la date le redemande aussi (exercices programmés avant la correction,
  ou quand aucun PCF du module 1 n'était désigné) ; l'annulation prévient aussi le PCF du module 1, sollicité pour
  l'avis.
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
    AVIS_PC, MOTIFS_ANNULATION, PRECISION_MAX, RAPPEL_JOURS, ExerciceProgramme,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import autorites_crise, est_autorite
from app.modules.plans.service import PlanService
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository


# Protection civile : module 1 du référentiel (fiche 06).
MODULE_SECOURS = 1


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
        if territoire is None or not (
            user.role_code in (RoleCode.PRESIDENT_APC, RoleCode.WALI, RoleCode.SECRETAIRE_GENERAL)
            or self._pcf_secours(user)
        ):
            raise PermissionDeniedError(
                "Le programme des exercices se lit par l'autorité, le secrétaire général et le PCF de la Protection civile."
            )
        ids = {territoire.id}
        if territoire.type == "wilaya":
            ids |= {c.id for c in self.territoires.children(territoire.id)}
        return ids

    def _pcf_secours(self, user: User) -> bool:
        return user.role_code == RoleCode.DIRECTEUR_MODULE and user.module is not None \
            and user.module.numero == MODULE_SECOURS

    def _pcf_du_territoire(self, territoire: Territoire) -> list[User]:
        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is None:
            return []
        return self.users.active({RoleCode.DIRECTEUR_MODULE}, {secours.id}, {territoire.id})

    def _sg(self, territoire: Territoire) -> list[User]:
        return self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={territoire.id})

    def _du_territoire(self, exercice_id: int, user: User) -> ExerciceProgramme:
        """Suite 2, tâche 14 (décision de l'utilisateur) : un exercice d'un autre territoire répond 404 partout
        (/lancer, /avis, /arreter), avant tout contrôle de rôle ou d'état. Le territoire du compte, et pour un compte de
        wilaya ses communes, comme pour la lecture."""
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        territoire = user.territoire
        ids = set()
        if territoire is not None:
            ids = {territoire.id}
            if territoire.type == "wilaya":
                ids |= {c.id for c in self.territoires.children(territoire.id)}
        if exercice is None or exercice.territoire_id not in ids:
            raise NotFoundError("Exercice introuvable.")
        return exercice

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
            # Art. 47 : concertation avec la Protection civile, dont l'avis est demandé avant l'arrêt de l'exercice.
            self._demander_avis(exercice)
            # Programmé à moins de RAPPEL_JOURS jours : le rappel part tout de suite (une fois) ; l'avis vient
            # d'être demandé, il n'est pas redemandé.
            self._rappeler(exercice, aujourdhui, redemander_avis=False)
        self.db.refresh(exercice)
        return exercice

    def annuler(self, exercice_id: int, user: User, motif: str, precision: str = "") -> ExerciceProgramme:
        self._du_territoire(exercice_id, user)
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
            # Le PCF du module 1 a été sollicité pour l'avis (et prévenu de l'arrêt) : il apprend aussi l'annulation.
            notifier(
                self.db, [*self._sg(territoire), *self._pcf_du_territoire(territoire)], Evenement.EXERCICE_ANNULE,
                f"Exercice du {_jour(exercice.date_prevue)} sur {territoire.nom} annulé. Motif : "
                f"{MOTIFS_ANNULATION[motif]}{' — ' + texte if texte else ''}.",
                "exercice", exercice.id, exercice=True,
            )
            journaliser(self.db, user, "EXERCICE_ANNULE", "exercice", exercice.id, territoire=territoire.nom,
                        motif=motif, precision=texte or None, exercice=True)
        self.db.refresh(exercice)
        return exercice

    # ------------------------------------------------------------------ avis et arrêt (art. 47)

    def donner_avis(self, exercice_id: int, user: User, avis: str, precision: str = "") -> ExerciceProgramme:
        """PCF du module 1 du territoire de l'exercice : avis favorable, ou avec réserves (précision obligatoire).
        Il peut le changer tant que l'autorité n'a pas arrêté l'exercice."""
        self._du_territoire(exercice_id, user)
        if not self._pcf_secours(user):
            raise PermissionDeniedError("Seul le PCF de la Protection civile (module 1) donne son avis sur un exercice.")
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None or exercice.territoire_id != user.territoire_id:
            raise NotFoundError("Exercice introuvable.")
        if exercice.statut != "prevu":
            raise ConflictError("Cet exercice est déjà lancé ou annulé.")
        if exercice.arrete_le is not None:
            raise ConflictError("L'autorité a déjà arrêté cet exercice.")
        if avis not in AVIS_PC:
            raise BusinessRuleError("Avis inconnu.")
        texte = (precision or "").strip()
        if len(texte) > PRECISION_MAX:
            raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
        if avis == "reserves" and len(texte) < 5:
            raise BusinessRuleError("Précisez vos réserves (5 caractères au moins).")
        territoire = exercice.territoire
        with atomic(self.db):
            exercice.avis_pc = avis
            exercice.avis_precision = texte
            exercice.avis_par_id = user.id
            exercice.avis_le = _now()
            self.db.flush()
            notifier(
                self.db, autorites_crise(self.db, territoire), Evenement.EXERCICE_AVIS_DONNE,
                f"Protection civile : {AVIS_PC[avis].lower()} sur l'exercice du {_jour(exercice.date_prevue)} "
                f"({territoire.nom}){' — ' + texte if texte else ''}. Vous pouvez arrêter l'exercice.",
                "exercice", exercice.id, exercice=True,
            )
            journaliser(self.db, user, "EXERCICE_AVIS", "exercice", exercice.id, territoire=territoire.nom,
                        avis=avis, precision=texte or None, exercice=True)
        self.db.refresh(exercice)
        return exercice

    def _demander_avis(self, exercice: ExerciceProgramme, relance: bool = False) -> list[User]:
        """Art. 47 : concertation avec la Protection civile ; avis demandé au PCF du module 1 du territoire."""
        territoire = exercice.territoire
        pcf = self._pcf_du_territoire(territoire)
        notifier(
            self.db, pcf, Evenement.EXERCICE_AVIS_DEMANDE,
            f"{'Avis toujours attendu' if relance else 'Avis demandé'} : exercice "
            f"{exercice.type_ref.libelle.lower()} programmé sur {territoire.nom} le {_jour(exercice.date_prevue)} "
            "(décret 19-59, art. 47).",
            "exercice", exercice.id, exercice=True,
        )
        return pcf

    def relancer_avis(self, exercice_id: int, user: User) -> ExerciceProgramme:
        """L'autorité redemande l'avis de la Protection civile tant qu'il manque (exercice programmé avant la
        correction, PCF désigné après la programmation, ou demande restée sans suite)."""
        self._du_territoire(exercice_id, user)
        territoire = self._territoire_autorite(user)
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None or exercice.territoire_id != territoire.id:
            raise NotFoundError("Exercice introuvable.")
        if exercice.statut != "prevu":
            raise ConflictError("Cet exercice est déjà lancé ou annulé.")
        if exercice.arrete_le is not None:
            raise ConflictError("Cet exercice est déjà arrêté.")
        if exercice.avis_pc is not None:
            raise ConflictError("La Protection civile a déjà donné son avis.")
        if not self._pcf_du_territoire(territoire):
            raise ConflictError(
                "Aucun PCF de la Protection civile (module 1) n'est désigné sur ce territoire : désignez-le d'abord."
            )
        with atomic(self.db):
            pcf = self._demander_avis(exercice, relance=True)
            journaliser(self.db, user, "EXERCICE_AVIS_RELANCE", "exercice", exercice.id, territoire=territoire.nom,
                        destinataires=[u.id for u in pcf], exercice=True)
        self.db.refresh(exercice)
        return exercice

    def arreter(self, exercice_id: int, user: User) -> ExerciceProgramme:
        """L'autorité arrête l'exercice au programme, après l'avis de la Protection civile."""
        self._du_territoire(exercice_id, user)
        territoire = self._territoire_autorite(user)
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None or exercice.territoire_id != territoire.id:
            raise NotFoundError("Exercice introuvable.")
        if exercice.statut != "prevu":
            raise ConflictError("Cet exercice est déjà lancé ou annulé.")
        if exercice.arrete_le is not None:
            raise ConflictError("Cet exercice est déjà arrêté.")
        if exercice.avis_pc is None:
            raise ConflictError("L'avis de la Protection civile (PCF du module 1) est attendu avant d'arrêter l'exercice.")
        with atomic(self.db):
            exercice.arrete_le = _now()
            exercice.arrete_par_id = user.id
            self.db.flush()
            notifier(
                self.db, [*self._sg(territoire), *self._pcf_du_territoire(territoire)], Evenement.EXERCICE_ARRETE,
                f"Exercice du {_jour(exercice.date_prevue)} sur {territoire.nom} arrêté au programme "
                f"({exercice.type_ref.libelle.lower()}).",
                "exercice", exercice.id, exercice=True,
            )
            journaliser(self.db, user, "EXERCICE_ARRETE", "exercice", exercice.id, territoire=territoire.nom,
                        avis=exercice.avis_pc, exercice=True)
        self.db.refresh(exercice)
        return exercice

    # ------------------------------------------------------------------ lancement

    def lancer(self, exercice_id: int, user: User, gravite: str | None = None) -> ExerciceProgramme:
        """Déclenche le plan du territoire en exercice (mêmes droits et règles que le déclenchement : l'autorité ou son
        représentant en cours, un plan actif par type et par territoire)."""
        exercice = self._du_territoire(exercice_id, user)
        territoire = exercice.territoire
        if exercice.statut != "prevu":
            raise ConflictError("Cet exercice est déjà lancé ou annulé.")
        if exercice.arrete_le is None:
            raise ConflictError("Arrêtez d'abord l'exercice, après l'avis de la Protection civile (art. 47).")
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

    def _rappeler(self, exercice: ExerciceProgramme, aujourdhui: date, redemander_avis: bool = True) -> bool:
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
        # Avis toujours manquant à l'approche de la date : redemandé au PCF du module 1 avec le rappel (une fois).
        if redemander_avis and exercice.avis_pc is None and exercice.arrete_le is None:
            self._demander_avis(exercice, relance=True)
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
