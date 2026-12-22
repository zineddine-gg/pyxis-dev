"""Programme annuel des exercices (L6, EQ02-455 ; décret 19-59, art. 47) : programmer, lancer, annuler, rappeler.

Choix de l'application (L6, à valider) :
- le titulaire de l'autorité du territoire (président de l'APC pour la commune, wali pour la wilaya) programme et
  annule ; le secrétaire général du territoire lit le programme ; le wali lit aussi celui des communes de sa wilaya ;
- lot 1 (18/12, demande du chef de projet : l'exercice se joue comme en vrai) : le PILOTE (réglage de
  l'administrateur, le secrétaire général du territoire par défaut) lance l'exercice à partir de la date prévue, SANS
  plan ; il envoie le signalement de départ (marqué exercice), qui suit le vrai circuit jusqu'au plan d'exercice
  déclenché par l'autorité sur demande ; il termine l'exercice une fois le plan levé. Notifications préfixées
  « [EXERCICE] » ; un vrai signalement ou un vrai plan du même type passe toujours avant (l'autorité est invitée à
  arrêter l'exercice) ;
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
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.designations import horloge
from app.modules.exercices.models import (
    AVIS_PC, MOTIFS_ANNULATION, MOTIF_INTERRUPTION_PAR_DEFAUT, MOTIFS_INTERRUPTION, OUVERT_RAPPEL_HEURES, PILOTE_PAR_DEFAUT, PILOTES_EXERCICE, PRECISION_MAX, RAPPEL_JOURS,
    ExerciceProgramme,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import autorites_crise, conduit_crise, est_autorite
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository


if TYPE_CHECKING:
    from app.modules.signalements.models import Signalement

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

    # ------------------------------------------------------------------ pilote (lot 1)

    def reglage_pilote(self) -> str:
        """Lot 1 (18/12, choix de l'application) : réglage de l'administrateur ; secrétaire général par défaut."""
        from app.modules.plans.repository import PlanRepository

        valeur = getattr(PlanRepository(self.db).parametres(), "pilote_exercice", None) or PILOTE_PAR_DEFAUT
        return valeur if valeur in PILOTES_EXERCICE else PILOTE_PAR_DEFAUT

    def est_pilote(self, user: User, exercice: ExerciceProgramme) -> bool:
        """Le pilote d'un exercice : selon le réglage, le secrétaire général du territoire de l'exercice, ou son autorité
        (président de l'APC, wali ; pas son représentant). Jamais un compte d'un autre territoire."""
        territoire = exercice.territoire
        if user.territoire_id != territoire.id:
            return False
        if self.reglage_pilote() == "autorite":
            return user.role_code in (RoleCode.PRESIDENT_APC, RoleCode.WALI) and est_autorite(user, territoire)
        return user.role_code == RoleCode.SECRETAIRE_GENERAL

    def _exiger_pilote(self, exercice: ExerciceProgramme, user: User) -> None:
        if not self.est_pilote(user, exercice):
            if self.reglage_pilote() == "autorite":
                raise PermissionDeniedError(
                    "Seul le pilote de l'exercice (l'autorité du territoire) peut faire cette action."
                )
            raise PermissionDeniedError(
                "Seul le pilote de l'exercice (le secrétaire général du territoire) peut faire cette action."
            )

    def pilotes(self, exercice: ExerciceProgramme) -> list[User]:
        territoire = exercice.territoire
        if self.reglage_pilote() == "autorite":
            return [u for u in autorites_crise(self.db, territoire) if self.est_pilote(u, exercice)]
        return self._sg(territoire)

    def peut_interrompre(self, user: User, exercice: ExerciceProgramme) -> bool:
        """Relecture des lots 0-1 (règle du 14/12, choix de l'application) : l'autorité du territoire de l'exercice (et
        son représentant en cours) peut interrompre un exercice lancé pour laisser passer le réel."""
        return exercice.en_cours and conduit_crise(user, exercice.territoire, self.db)

    def _autre_exercice_du_type(self, exercice: ExerciceProgramme, commune: Territoire | None = None) -> bool:
        """Relecture des lots 0-1 (choix de l'application) : un seul exercice d'un type à la fois sur des territoires
        qui se recoupent. Vrai si un autre exercice programmé du même type est en cours, ou si un plan d'exercice du
        même type qui ne vient pas de cet exercice (plan d'exercice déclenché directement, autre exercice) est actif
        sur la commune visée (ou le territoire de l'exercice), un territoire qui la contient ou qu'elle contient."""
        from app.modules.plans.models import Plan

        base = commune or exercice.territoire
        ids = territoires_recoupes(self.db, base) | territoires_recoupes(self.db, exercice.territoire)
        autres = self.db.scalars(select(ExerciceProgramme).where(
            ExerciceProgramme.id != exercice.id, ExerciceProgramme.type_code == exercice.type_code,
            ExerciceProgramme.territoire_id.in_(ids), ExerciceProgramme.statut == "lance",
            ExerciceProgramme.termine_le.is_(None),
        )).first()
        if autres is not None:
            return True
        plan = self.db.scalars(select(Plan).where(
            Plan.etat == "declenche", Plan.exercice.is_(True), Plan.type_code == exercice.type_code,
            Plan.territoire_id.in_(ids),
            (Plan.exercice_id.is_(None)) | (Plan.exercice_id != exercice.id),
        )).first()
        return plan is not None

    # ------------------------------------------------------------------ lancement

    def lancer(self, exercice_id: int, user: User, gravite: str | None = None) -> ExerciceProgramme:
        """Lot 1 (18/12, choix de l'application, demande du chef de projet : « l'exercice se passe comme en vrai ») :
        le pilote lance l'exercice SANS déclencher de plan. Il envoie ensuite le signalement de départ
        (`creer_signalement`) ; le plan d'exercice ne vient que du vrai circuit : la Protection civile confirme, le PCO
        puis le PCF demandent le plan (« hors de contrôle »), l'autorité accepte la demande. `gravite` n'est plus lu :
        la gravité du plan vient de la demande (comme en vrai)."""
        exercice = self._du_territoire(exercice_id, user)
        territoire = exercice.territoire
        self._exiger_pilote(exercice, user)
        if exercice.statut != "prevu":
            raise ConflictError("Cet exercice est déjà lancé ou annulé.")
        if exercice.arrete_le is None:
            raise ConflictError("Arrêtez d'abord l'exercice, après l'avis de la Protection civile (art. 47).")
        if exercice.date_prevue > horloge.aujourdhui(self.db):
            raise BusinessRuleError(f"L'exercice se lance à partir du {_jour(exercice.date_prevue)}.")
        if self._autre_exercice_du_type(exercice):
            raise ConflictError(MESSAGE_AUTRE_EXERCICE)
        with atomic(self.db):
            exercice.statut = "lance"
            exercice.lance_le = _now()
            exercice.lance_par_id = user.id
            self.db.flush()
            # Les joueurs apprennent seulement que l'exercice a commencé (rien du scénario) : l'autorité, le SG et le
            # PCF de la Protection civile du territoire.
            notifier(
                self.db,
                [*autorites_crise(self.db, territoire), *self._sg(territoire), *self._pcf_du_territoire(territoire)],
                Evenement.EXERCICE_LANCE,
                f"Exercice {exercice.type_ref.libelle.lower()} lancé sur {territoire.nom} : les signalements de "
                "l'exercice arrivent comme de vrais signalements, marqués « EXERCICE ».",
                "exercice", exercice.id, exercice=True,
            )
            journaliser(self.db, user, "EXERCICE_LANCE", "exercice", exercice.id, territoire=territoire.nom,
                        type=exercice.type_code, exercice=True, exercice_id=exercice.id)
        self.db.refresh(exercice)
        return exercice

    # ------------------------------------------------------------------ signalement de départ (lot 1)

    def creer_signalement(self, exercice_id: int, user: User, data) -> "Signalement":
        """Le pilote envoie un signalement d'exercice (le signalement de départ, ou un suivant). Il est routé à la
        Protection civile comme un vrai signalement et suit le vrai circuit ; il est marqué exercice de bout en bout.

        Contrôles (choix de l'application) : exercice lancé et pas terminé ; commune du territoire de l'exercice ; type
        de l'exercice ; refusé si un plan réel du même type est actif sur la commune (le réel passe d'abord, comme
        pour l'alerte d'exercice du L3)."""
        from app.core.config import get_settings
        from app.modules.signalements.referentiels import type_of
        from app.modules.signalements.service import SignalementService
        from app.modules.signalements.storage import PhotoStorage

        exercice = self._du_territoire(exercice_id, user)
        self._exiger_pilote(exercice, user)
        if exercice.statut != "lance":
            raise ConflictError("Lancez d'abord l'exercice.")
        if not exercice.en_cours:
            raise ConflictError("Cet exercice est terminé : il ne reçoit plus de signalement.")
        if jeu_fini(self.db, exercice):
            raise ConflictError("Le plan d'exercice est levé : le jeu est fini, terminez l'exercice.")
        if type_of(data.categorie) != exercice.type_code:
            raise BusinessRuleError("Le signalement de l'exercice doit être du type de catastrophe de l'exercice.")
        territoire = exercice.territoire
        communes = {territoire.id} | self.territoires.descendant_ids(territoire)
        if data.commune_id is None or data.commune_id not in communes:
            raise BusinessRuleError("Choisissez une commune du territoire de l'exercice.")
        from app.modules.plans.repository import PlanRepository

        repo = PlanRepository(self.db)
        commune = self.territoires.get(data.commune_id)
        for t in [commune, *self.territoires.ancestors(commune)] if commune is not None else []:
            if repo.actif_du_type(t.id, exercice.type_code, exercice=False) is not None:
                raise ConflictError(
                    "Un plan réel de ce type est en cours sur ce territoire : le réel passe d'abord, l'exercice ne "
                    "reçoit plus de signalement."
                )
        if self._autre_exercice_du_type(exercice, commune):
            raise ConflictError(MESSAGE_AUTRE_EXERCICE)
        if (data.latitude is None or data.longitude is None) and commune is not None \
                and commune.latitude is not None and commune.longitude is not None:
            # Relecture des lots 0-1 (choix de l'application) : sans point choisi, le signalement d'exercice prend le
            # centre de la commune (position approximative, annoncée à l'écran) : périmètre de sécurité, agents proches
            # et mini-carte fonctionnent comme pour un vrai signalement.
            from app.modules.signalements.referentiels import SourcePosition

            data = data.model_copy(update={"latitude": commune.latitude, "longitude": commune.longitude,
                                           "source_position": SourcePosition.MANUELLE})
        settings = get_settings()
        service = SignalementService(self.db, PhotoStorage(settings.upload_dir, settings.max_photo_mb))
        return service.create(user, data, exercice_id=exercice.id)

    def signalements(self, exercice_id: int, user: User) -> list["Signalement"]:
        """Signalements envoyés pour cet exercice (pilote seulement)."""
        from app.modules.signalements.models import Signalement

        exercice = self._du_territoire(exercice_id, user)
        self._exiger_pilote(exercice, user)
        return list(self.db.scalars(
            select(Signalement).where(Signalement.exercice_id == exercice.id).order_by(Signalement.id)
        ))

    def chronologie(self, exercice_id: int, user: User) -> list:
        """Lot 1 : journal horodaté de l'exercice (pilote seulement ; base de la note du lot 4, aucune note ici)."""
        exercice = self._du_territoire(exercice_id, user)
        self._exiger_pilote(exercice, user)
        return journal_de_l_exercice(self.db, exercice)

    # ------------------------------------------------------------------ fin de l'exercice (lot 1)

    def terminer(self, exercice_id: int, user: User) -> ExerciceProgramme:
        """Le pilote termine l'exercice. Ses plans d'exercice, s'ils ont été déclenchés, doivent d'abord être levés par
        l'autorité (rapport de l'art. 48)."""
        exercice = self._du_territoire(exercice_id, user)
        self._exiger_pilote(exercice, user)
        return self._clore(exercice, user, "terminee")

    def interrompre(self, exercice_id: int, user: User, motif: str | None = None, precision: str = "") -> ExerciceProgramme:
        """Relecture des lots 0-1 (règle du 14/12 : le réel passe d'abord ; choix de l'application) : l'autorité du
        territoire de l'exercice (ou son représentant en cours), invitée à arrêter l'exercice, l'interrompt elle-même.
        Un plan d'exercice encore actif se lève d'abord (comme pour le pilote : rapport de l'art. 48).
        Suite 13, tâche 102 : le motif, choisi dans la liste (le réel d'abord par défaut), va au rapport de l'exercice."""
        exercice = self._du_territoire(exercice_id, user)
        if not conduit_crise(user, exercice.territoire, self.db):
            raise PermissionDeniedError("Seule l'autorité du territoire de l'exercice l'interrompt.")
        motif = motif or MOTIF_INTERRUPTION_PAR_DEFAUT
        if motif not in MOTIFS_INTERRUPTION:
            raise BusinessRuleError("Choisissez le motif de l'interruption dans la liste.")
        precision = " ".join((precision or "").split())
        if len(precision) > PRECISION_MAX:
            raise BusinessRuleError(f"Précision : {PRECISION_MAX} caractères au plus.")
        if motif == "autre" and len(precision) < 5:
            raise BusinessRuleError("Précisez le motif de l'interruption (5 caractères au moins).")
        return self._clore(exercice, user, "interrompue", motif, precision)

    def _clore(self, exercice: ExerciceProgramme, user: User, fin: str, motif: str | None = None,
               precision: str = "") -> ExerciceProgramme:
        """Fin de l'exercice (choix de l'application) : plus rien de l'exercice ne reste en cours. Refusé tant qu'un plan
        portant cet exercice est actif. Les signalements d'exercice encore ouverts sont clos et leurs interventions
        terminées ; les demandes de déclenchement de cet exercice encore en attente sont refusées (« exercice
        terminé ») : elles ne sont plus relancées et ne peuvent plus être acceptées."""
        from app.modules.interventions.models import ACTIVES, Intervention
        from app.modules.signalements.models import Signalement
        from app.modules.signalements.referentiels import Statut

        if exercice.statut != "lance" or exercice.termine_le is not None:
            raise ConflictError("Seul un exercice lancé, pas encore terminé, se termine.")
        if plans_actifs_de_l_exercice(self.db, exercice):
            raise ConflictError("Le plan d'exercice est encore actif : l'autorité le lève d'abord (rapport, art. 48).")
        maintenant = _now()
        with atomic(self.db):
            demandes = demandes_en_attente_de_l_exercice(self.db, exercice)
            for demande in demandes:
                demande.etat = "refusee"
                demande.motif_refus = MOTIF_DEMANDE_EXERCICE_TERMINE
                demande.traitee_le = maintenant
                demande.traitee_par_id = user.id
            ouverts = list(self.db.scalars(select(Signalement).where(
                Signalement.exercice_id == exercice.id,
                Signalement.statut.not_in((Statut.REJETE, Statut.CLOS)),
            )))
            interventions = list(self.db.scalars(select(Intervention).where(
                Intervention.signalement_id.in_([s.id for s in ouverts] or [0]), Intervention.etat.in_(ACTIVES),
            )))
            for intervention in interventions:
                intervention.etat = "terminee"
                intervention.fin = maintenant
                for affectation in intervention.affectations:
                    if affectation.etat != "termine":
                        affectation.etat = "termine"
                        affectation.etat_le = maintenant
            for signalement in ouverts:
                signalement.statut = Statut.CLOS
            exercice.termine_le = maintenant
            exercice.termine_par = user  # la relation, pas la clé : le rapport la lit dans la même transaction
            exercice.fin = fin
            exercice.motif_fin, exercice.precision_fin = motif, precision
            self.db.flush()
            territoire = exercice.territoire
            raison = MOTIFS_INTERRUPTION[motif][0] if motif else ""
            raison = raison[:1].lower() + raison[1:]
            message = (
                f"Exercice {exercice.type_ref.libelle.lower()} sur {territoire.nom} terminé par le pilote."
                if fin == "terminee" else
                f"Exercice {exercice.type_ref.libelle.lower()} sur {territoire.nom} interrompu par l'autorité : {raison}."
            )
            notifier(
                self.db,
                [*autorites_crise(self.db, territoire), *self._sg(territoire), *self._pcf_du_territoire(territoire),
                 *self.pilotes(exercice), *[d.auteur for d in demandes if d.auteur is not None]],
                Evenement.EXERCICE_TERMINE, message, "exercice", exercice.id, exercice=True,
            )
            journaliser(
                self.db, user, "EXERCICE_TERMINE" if fin == "terminee" else "EXERCICE_INTERROMPU", "exercice",
                exercice.id, territoire=territoire.nom, fin=fin, motif_fin=motif,
                signalements_clos=[s.id for s in ouverts], interventions_terminees=[i.id for i in interventions],
                demandes_refusees=[d.id for d in demandes], plan=exercice.plan_id, exercice=True,
                exercice_id=exercice.id,
            )
            self.db.flush()
            # Suite 13, tâche 102 (art. 48) : tout exercice fini laisse un rapport, même sans plan déclenché.
            from app.modules.exercices.rapport import RapportExerciceService, clore_avec_rapport

            RapportExerciceService(self.db).creer(exercice)
        clore_avec_rapport(self.db, exercice)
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
            envoyes += self._rappeler_ouverts()
        return envoyes

    def _rappeler_ouverts(self) -> list[ExerciceProgramme]:
        """Relecture des lots 0-1 (choix de l'application) : un exercice lancé depuis plus de `OUVERT_RAPPEL_HEURES`
        heures sans être terminé est rappelé une fois au pilote et à l'autorité. C'est un contrôle, pas une aide de
        l'IA : il remplace la règle « exercice resté ouvert » du conseiller, muet pendant l'exercice."""
        limite = _now() - timedelta(hours=OUVERT_RAPPEL_HEURES)
        rappeles = []
        candidats = self.db.scalars(select(ExerciceProgramme).where(
            ExerciceProgramme.statut == "lance", ExerciceProgramme.termine_le.is_(None),
            ExerciceProgramme.ouvert_rappel_le.is_(None), ExerciceProgramme.lance_le.is_not(None),
        ))
        for exercice in list(candidats):
            lance = exercice.lance_le if exercice.lance_le.tzinfo else exercice.lance_le.replace(tzinfo=UTC)
            if lance > limite:
                continue
            territoire = exercice.territoire
            heures = int((_now() - lance).total_seconds() // 3600)
            notifier(
                self.db, [*self.pilotes(exercice), *autorites_crise(self.db, territoire)], Evenement.EXERCICE_RAPPEL,
                f"Exercice {exercice.type_ref.libelle.lower()} sur {territoire.nom} ouvert depuis {heures} h : "
                "levez son plan d'exercice puis terminez-le.",
                "exercice", exercice.id, exercice=True,
            )
            journaliser(self.db, None, "EXERCICE_OUVERT_RAPPEL", "exercice", exercice.id, heures=heures,
                        exercice=True, exercice_id=exercice.id)
            exercice.ouvert_rappel_le = _now()
            rappeles.append(exercice)
        self.db.flush()
        return rappeles


# ---------------------------------------------------------------------- liens avec le vrai circuit (lot 1)


MESSAGE_AUTRE_EXERCICE = (
    "Un autre exercice de ce type est en cours sur ce territoire (exercice programmé ou plan d'exercice) : "
    "terminez-le d'abord."
)
MOTIF_DEMANDE_EXERCICE_TERMINE = "Exercice terminé : la demande de l'exercice est close."


def territoires_recoupes(db: Session, territoire: Territoire) -> set[int]:
    """Le territoire, ceux qui le contiennent et ceux qu'il contient."""
    repo = TerritoireRepository(db)
    return {territoire.id} | {a.id for a in repo.ancestors(territoire)} | set(repo.descendant_ids(territoire))


def plans_de_l_exercice(db: Session, exercice: ExerciceProgramme) -> list:
    """Tous les plans d'exercice qui portent cet exercice du programme (plan communal, plan de wilaya demandé au
    niveau supérieur…)."""
    from app.modules.plans.models import Plan

    return list(db.scalars(select(Plan).where(Plan.exercice_id == exercice.id).order_by(Plan.id)))


def plans_actifs_de_l_exercice(db: Session, exercice: ExerciceProgramme) -> list:
    return [p for p in plans_de_l_exercice(db, exercice) if p.actif]


def jeu_fini(db: Session, exercice: ExerciceProgramme) -> bool:
    """Un plan d'exercice a été déclenché pour cet exercice et tous ses plans sont levés : le pilote n'envoie plus de
    signalement, il termine l'exercice."""
    plans = plans_de_l_exercice(db, exercice)
    return bool(plans) and not any(p.actif for p in plans)


def demandes_en_attente_de_l_exercice(db: Session, exercice: ExerciceProgramme) -> list:
    from app.modules.plans.models import DemandeDeclenchement
    from app.modules.plans.perimetre import exercice_id_de_demande

    demandes = db.scalars(select(DemandeDeclenchement).where(
        DemandeDeclenchement.etat == "en_attente", DemandeDeclenchement.exercice.is_(True),
    ).order_by(DemandeDeclenchement.id))
    return [d for d in demandes if exercice_id_de_demande(db, d) == exercice.id]


def exiger_exercice_en_cours_pour_demande(db: Session, demande) -> None:
    """Relecture des lots 0-1 : une demande d'exercice dont l'exercice est terminé ne déclenche plus de plan (409)."""
    from app.modules.plans.perimetre import exercice_id_de_demande

    if not demande.exercice:
        return
    exercice_id = exercice_id_de_demande(db, demande)
    exercice = db.get(ExerciceProgramme, exercice_id) if exercice_id is not None else None
    if exercice is not None and not exercice.en_cours:
        raise ConflictError("L'exercice de cette demande est terminé : elle ne déclenche plus de plan.")


def rattacher_plan(db: Session, plan, demande) -> None:
    """Lot 1 : un plan d'exercice déclenché sur une demande d'exercice reprend l'exercice du programme (signalement
    d'origine, ou plan d'exercice du territoire demandeur pour une demande du niveau supérieur). Le premier plan devient
    le plan de l'exercice programmé (console, rapport de l'art. 48)."""
    from app.modules.plans.perimetre import exercice_id_de_demande

    if not plan.exercice or demande is None:
        return
    exercice_id = exercice_id_de_demande(db, demande)
    if exercice_id is None:
        return
    exercice = db.get(ExerciceProgramme, exercice_id)
    # Relecture des lots 0-1 : garde-fou, le plan d'exercice a le type de l'exercice programmé (le type d'un
    # signalement d'exercice ne change pas : signalements/service.py).
    if exercice is None or exercice.type_code != plan.type_code:
        return
    plan.exercice_id = exercice_id
    if exercice.plan_id is None:
        exercice.plan_id = plan.id
    db.flush()


def journal_de_l_exercice(db: Session, exercice: ExerciceProgramme) -> list:
    """Lot 1 (18/12) : toutes les lignes du journal qui portent cet exercice du programme (`details.exercice_id`),
    dans l'ordre des heures : lancement, signalements, confirmation, interventions, renforts, demande « hors de
    contrôle », déclenchement, points de situation, évacuation, levée, fin. Le filtre sur le JSON est fait ici (même
    code pour SQLite et PostgreSQL). Aucune note n'est calculée (lot 4)."""
    from app.modules.journal.models import Journal

    depuis = exercice.lance_le or exercice.cree_le
    # Relecture des lots 0-1 : filtre fait en base (SQLite json_extract, PostgreSQL ->>), plus de lecture du journal
    # entier en mémoire ; vérifié encore ici.
    stmt = select(Journal).where(Journal.details["exercice_id"].as_integer() == exercice.id)
    if depuis is not None:
        stmt = stmt.where(Journal.date >= depuis - timedelta(minutes=1))
    lignes = db.scalars(stmt.order_by(Journal.date, Journal.id))
    return [j for j in lignes if isinstance(j.details, dict) and j.details.get("exercice_id") == exercice.id]


def exercices_en_cours_du_type(
    db: Session, commune: Territoire, type_code: str | None, descendants: bool = False,
) -> list[ExerciceProgramme]:
    """Exercices lancés, pas terminés, de ce type, sur la commune ou un territoire qui la contient (et, avec
    `descendants`, un territoire qu'elle contient : plan réel de wilaya, exercice communal)."""
    if type_code is None:
        return []
    territoires = TerritoireRepository(db)
    ids = territoires_recoupes(db, commune) if descendants else (
        {commune.id} | {a.id for a in territoires.ancestors(commune)})
    candidats = db.scalars(select(ExerciceProgramme).where(
        ExerciceProgramme.territoire_id.in_(ids), ExerciceProgramme.type_code == type_code,
        ExerciceProgramme.statut == "lance", ExerciceProgramme.termine_le.is_(None),
    ))
    return [e for e in candidats if e.en_cours]


def inviter_a_arreter_pour_signalement(db: Session, signalement, par: User | None) -> list[ExerciceProgramme]:
    """Lot 1 (règle du 14/12 : le réel passe avant l'exercice) : un VRAI signalement d'un type confirmé par la
    Protection civile alors qu'un exercice du même type est en cours sur sa commune (ou un territoire qui la contient)
    suit son circuit normal, rien ne le bloque ; l'autorité de l'exercice (et son représentant en cours) est invitée à
    arrêter l'exercice. Choix de l'application : l'invitation part à la confirmation (une fausse alerte rejetée ne
    dérange pas l'exercice), une fois par signalement et par exercice."""
    if signalement.exercice or signalement.commune_ref is None:
        return []
    exercices = exercices_en_cours_du_type(db, signalement.commune_ref, signalement.type_code)
    for exercice in exercices:
        territoire = exercice.territoire
        # Relecture des lots 0-1 : l'autorité (qui peut interrompre) ET le pilote (qui peut terminer) sont prévenus.
        notifier(
            db, _invites(db, exercice), Evenement.EXERCICE_A_ARRETER,
            f"Vrai signalement {signalement.reference} confirmé ({exercice.type_ref.libelle.lower()}, "
            f"{signalement.commune}) pendant l'exercice du même type sur {territoire.nom} : le réel passe d'abord, "
            "arrêtez l'exercice.",
            "exercice", exercice.id, exercice=True,
        )
        journaliser(
            db, par, "EXERCICE_A_ARRETER", "exercice", exercice.id, signalement_reel=signalement.id,
            type=exercice.type_code, territoire=territoire.nom, plan=exercice.plan_id, exercice=True,
            exercice_id=exercice.id,
        )
    return exercices


def _invites(db: Session, exercice: ExerciceProgramme) -> list[User]:
    vus: dict[int, User] = {}
    for u in [*autorites_crise(db, exercice.territoire), *ExerciceService(db).pilotes(exercice)]:
        vus.setdefault(u.id, u)
    return list(vus.values())


def inviter_a_arreter_pour_plan(db: Session, plan, par: User | None, deja_plan_id: int | None = None) -> list:
    """Relecture des lots 0-1 (règle du 14/12) : un VRAI plan est déclenché (demande acceptée ou déclenchement direct
    par l'autorité) alors qu'un exercice programmé du même type est en cours sur son territoire, un territoire qui le
    contient ou qu'il contient, même si cet exercice n'a pas encore de plan. Le réel n'est pas bloqué ; l'autorité et le
    pilote de l'exercice sont invités à l'arrêter (une fois par plan réel et par exercice). `deja_plan_id` : plan
    d'exercice déjà signalé par `PlanService._inviter_a_lever_exercice` (pas d'invitation en double)."""
    if plan.exercice:
        return []
    exercices = [
        e for e in exercices_en_cours_du_type(db, plan.territoire, plan.type_code, descendants=True)
        if deja_plan_id is None or e.plan_id != deja_plan_id
    ]
    for exercice in exercices:
        territoire = exercice.territoire
        notifier(
            db, _invites(db, exercice), Evenement.EXERCICE_A_ARRETER,
            f"{plan.libelle} déclenché ({exercice.type_ref.libelle.lower()}) pendant l'exercice du même type sur "
            f"{territoire.nom} : le réel passe d'abord, arrêtez l'exercice.",
            "exercice", exercice.id, exercice=True,
        )
        journaliser(
            db, par, "EXERCICE_A_ARRETER", "exercice", exercice.id, plan_reel=plan.id, type=exercice.type_code,
            territoire=territoire.nom, exercice=True, exercice_id=exercice.id,
        )
    return exercices
