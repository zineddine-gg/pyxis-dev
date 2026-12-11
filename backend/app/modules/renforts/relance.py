"""OC-13 C3 (D39) : renfort sans réponse relancé au PCO demandé, puis signalé aux PCF ; refus porté aux PCF (RG-O49).

Base : décret 19-59, art. 32 (wilaya) et 39 (commune) : le PCO formule ses demandes de renfort au PCF. Depuis L1
(11/12), la demande du PCO attend d'abord la validation de son PCF (`RenfortService.valider`) : tant qu'il n'a pas
validé, c'est LUI qui est relancé (même délai, au plus RELANCES_MAX fois, colonnes `relances_pcf` et
`derniere_relance_pcf_le`). La chaîne ne s'arrête jamais (relecture L1) : un délai après la dernière relance restée
sans réponse, ou dès un délai si plus aucun PCF n'est joignable, la demande est transmise d'office au module demandé
(`validation` = « sans_reponse » ou « sans_pcf ») ; le PCO qui l'a formulée et le PCF resté muet en sont prévenus.
Une fois transmise, la demande suit les règles ci-dessous, comptées depuis sa transmission
(`transmise_le`, ou la création pour une demande d'avant L1). Le reste est un choix de l'application (OC-13) :

- délai : 5 minutes pour un renfort « immédiat », 15 minutes pour les autres (réglables par l'administrateur) ;
- relance : passé un délai sans réponse, le PCO demandé reçoit une relance, au plus une par délai et au plus
  RELANCES_MAX en tout (au-delà, le PCF a déjà été prévenu et suit la demande) ;
- remontée : passés deux délais sans réponse depuis la demande (le « délai suivant »), le PCF du module demandé et
  celui de la Protection civile sont prévenus, une seule fois, même si aucune relance n'a pu partir (PCO absent) ;
- refus : dès que le PCO refuse, les deux PCF reçoivent le motif ; si le renfort avait été signalé sans réponse et
  qu'il est finalement accepté, ou annulé à la clôture de l'intervention, ils en sont informés aussi.

Une relance ou une remontée n'est comptée et journalisée que si elle a atteint au moins un destinataire ; sinon on
réessaie au passage suivant. Les colonnes de suivi sont modifiées par une mise à jour conditionnelle (la demande doit
être encore sans réponse et pas déjà relancée ou remontée) : deux planificateurs lancés en même temps, ou une réponse
arrivée pendant la tâche, ne produisent ni relance en double ni relance d'une demande déjà traitée.

PCF du module demandé : son directeur dans la commune du signalement, sinon dans la wilaya (pas de repli sur la
Protection civile, qui est prévenue de toute façon). PCF de la Protection civile : même règle pour le module de
l'intervention qui a demandé le renfort (celle de la Protection civile), comme `InterventionService.pcf_de`.

Pas de marqueur d'exercice : ni les signalements ni les interventions n'en portent (il n'existe que sur les plans) ;
les relances suivent la demande de renfort d'origine, qui n'en a pas non plus.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.core.access.permissions import AUTORITES, RoleCode
from app.core.database import atomic
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.interventions.models import ACTIVES, DemandeAppui, Intervention
from app.modules.journal.service import journaliser
from app.modules.notifications.models import Notification
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.repository import PlanRepository
from app.modules.signalements.models import Routage
from app.modules.signalements.routage import pco_du_module
from app.modules.territoires.models import Territoire

# Relances au plus par demande (choix de l'application : au-delà, le PCF a déjà été prévenu).
RELANCES_MAX = 3
DELAI_IMMEDIAT, DELAI_AUTRE = 5, 15


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    """SQLite renvoie des dates sans fuseau : on les considère en UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _joignables(users: list[User]) -> list[User]:
    """Ceux à qui `notifier` enverra vraiment : comptes actifs, sans les autorités (RG-O18)."""
    return [u for u in users if u is not None and u.actif and u.role_code not in AUTORITES]


class RelanceRenfortService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    # ------------------------------------------------------------------ destinataires

    def pcf_du_module(self, module_id: int, commune: Territoire | None) -> list[User]:
        """Directeur (PCF) du module dans la commune, sinon dans sa wilaya ; sans repli sur un autre module."""
        if commune is None:
            return []
        for territoire_id in [commune.id] + ([commune.parent_id] if commune.parent_id else []):
            pcf = self.users.active({RoleCode.DIRECTEUR_MODULE}, {module_id}, {territoire_id})
            if pcf:
                return _joignables(pcf)
        return []

    def pcf_a_prevenir(self, appui: DemandeAppui) -> tuple[list[User], list[User]]:
        """(PCF du module demandé, PCF de la Protection civile qui a demandé le renfort)."""
        commune = appui.intervention.signalement.commune_ref
        return (
            self.pcf_du_module(appui.module_sollicite_id, commune),
            self.pcf_du_module(appui.intervention.module_id, commune),
        )

    def _prevenir_pcf(self, appui: DemandeAppui, evenement: Evenement, message: str) -> list[Notification]:
        """Le PCF de la Protection civile ouvre l'intervention qui a demandé le renfort ; celui du module demandé ne la
        voit pas (règle des interventions) : sa notification n'ouvre rien, le message se suffit."""
        du_module, de_la_pc = self.pcf_a_prevenir(appui)
        envoyees = notifier(self.db, de_la_pc, evenement, message, "intervention", appui.intervention_id)
        deja = {u.id for u in de_la_pc}
        envoyees += notifier(self.db, [u for u in du_module if u.id not in deja], evenement, message)
        return envoyees

    @staticmethod
    def _decrire(appui: DemandeAppui) -> str:
        intervention = appui.intervention
        signalement = intervention.signalement
        module = appui.module_sollicite
        return (f"module {module.numero} ({module.nom}), {intervention.reference} — "
                f"{signalement.reference} ({signalement.commune})")

    # ------------------------------------------------------------------ refus et acceptation (immédiats)

    def signaler_refus(self, appui: DemandeAppui, motif: str) -> list[int]:
        """Le PCO demandé refuse : les deux PCF reçoivent le motif. Renvoie les comptes prévenus."""
        envoyees = self._prevenir_pcf(
            appui, Evenement.RENFORT_REFUSE,
            f"Renfort refusé à la Protection civile — {self._decrire(appui)} : {motif}",
        )
        return [n.destinataire_id for n in envoyees]

    def _remontee_validee(self, appui: DemandeAppui) -> bool:
        """Vrai si la remontée aux PCF est enregistrée en base, même par la tâche périodique dans une autre session.

        L'objet en mémoire peut dater d'avant la remontée (chargé au début de la requête) : on écrit d'abord le
        changement d'état puis on relit `remontee_le` dans la base. Sous PostgreSQL, l'écriture attend le verrou de
        ligne posé par la tâche, donc la relecture voit sa remontée validée ; si la réponse passe la première, la mise à
        jour conditionnelle de la tâche (`etat == 'envoyee'`) échoue et aucune remontée n'a lieu."""
        self.db.flush()
        self.db.refresh(appui, ["remontee_le"])
        return appui.remontee_le is not None

    def signaler_acceptation(self, appui: DemandeAppui) -> list[int]:
        """Renfort signalé sans réponse puis accepté : les PCF prévenus apprennent que la demande est traitée."""
        if not self._remontee_validee(appui):
            return []
        envoyees = self._prevenir_pcf(
            appui, Evenement.RENFORT_REPONSE,
            f"Renfort finalement accepté — {self._decrire(appui)} : le module envoie ses agents.",
        )
        return [n.destinataire_id for n in envoyees]

    def signaler_annulation(self, appui: DemandeAppui) -> list[int]:
        """Renfort signalé sans réponse puis annulé (intervention close) : les PCF prévenus n'ont plus à le suivre."""
        if not self._remontee_validee(appui):
            return []
        envoyees = self._prevenir_pcf(
            appui, Evenement.RENFORT_REPONSE,
            f"Renfort annulé — {self._decrire(appui)} : la situation est maîtrisée, la demande restée sans réponse "
            "est close.",
        )
        return [n.destinataire_id for n in envoyees]

    # ------------------------------------------------------------------ délais

    def delais(self) -> tuple[int, int]:
        """(délai d'un renfort « immédiat », délai des autres), en minutes."""
        params = PlanRepository(self.db).parametres()
        return (params.relance_renfort_immediat_minutes or DELAI_IMMEDIAT, params.relance_renfort_minutes or DELAI_AUTRE)

    @staticmethod
    def delai_de(appui: DemandeAppui, delais: tuple[int, int]) -> int:
        return delais[0] if appui.urgence == "immediat" else delais[1]

    # ------------------------------------------------------------------ tâche périodique

    def rappeler(self, now: datetime | None = None) -> list[tuple[int, str]]:
        """Renvoie (demande, « relance », « remontee », « relance_pcf » ou « transmise ») pour chaque envoi parvenu à au
        moins un destinataire (« transmise » : demande jamais validée, transmise d'office au module demandé)."""
        now = now or _now()
        envoyes: list[tuple[int, str]] = []
        with atomic(self.db):
            delais = self.delais()
            appuis = list(self.db.scalars(
                select(DemandeAppui)
                .join(Intervention, DemandeAppui.intervention_id == Intervention.id)
                .where(DemandeAppui.etat.in_(("envoyee", "a_valider")), Intervention.etat.in_(ACTIVES))
                .order_by(DemandeAppui.id)
            ))
            for appui in appuis:
                minutes = self.delai_de(appui, delais)
                delai = timedelta(minutes=minutes)
                if appui.etat == "a_valider":
                    suite = self._suivre_validation(appui, delai, now)
                    if suite:
                        envoyes.append((appui.id, suite))
                    continue
                ecoule = now - _aware(appui.depart_le)
                if ecoule < delai:
                    continue
                derniere = _aware(appui.derniere_relance_le) if appui.derniere_relance_le else None
                if (
                    (appui.relances or 0) < RELANCES_MAX
                    and (derniere is None or now - derniere >= delai)
                    and self._relancer(appui, ecoule, now)
                ):
                    envoyes.append((appui.id, "relance"))
                if appui.remontee_le is None and ecoule >= 2 * delai and self._remonter(appui, ecoule, now):
                    envoyes.append((appui.id, "remontee"))
            self.db.flush()
        return envoyes

    def _suivre_validation(self, appui: DemandeAppui, delai: timedelta, now: datetime) -> str | None:
        """L1 : demande pas encore validée par le PCF de la Protection civile : c'est lui qui est relancé, au plus
        RELANCES_MAX fois, une par délai. Un délai après la dernière relance sans réponse, ou si plus aucun PCF n'est
        joignable, la demande part d'office au module demandé (la chaîne ne s'arrête jamais)."""
        ecoule = now - _aware(appui.cree_le)
        if ecoule < delai:
            return None
        derniere = _aware(appui.derniere_relance_pcf_le) if appui.derniere_relance_pcf_le else None
        if derniere is not None and now - derniere < delai:
            return None
        intervention = appui.intervention
        dest = self.pcf_du_module(intervention.module_id, intervention.signalement.commune_ref)
        if not dest:
            # Le PCF de la création n'est plus joignable (compte désactivé, aucun PCF de wilaya) : comme à la création
            # sans PCF, la demande part directement.
            return "transmise" if self._transmettre_d_office(appui, "sans_pcf", [], ecoule, now) else None
        if (appui.relances_pcf or 0) >= RELANCES_MAX:
            return "transmise" if self._transmettre_d_office(appui, "sans_reponse", dest, ecoule, now) else None
        return "relance_pcf" if self._relancer_pcf(appui, dest, ecoule, now) else None

    def _transmettre_d_office(
        self, appui: DemandeAppui, validation: str, pcf_muets: list[User], ecoule: timedelta, now: datetime,
    ) -> bool:
        """Demande jamais validée : transmise au module demandé sans la validation du PCF. Mise à jour conditionnelle
        (la demande doit être encore « à valider ») : une validation, un refus ou une annulation arrivés pendant la
        tâche gagnent, et deux planificateurs ne la transmettent pas deux fois."""
        resultat = self.db.execute(
            update(DemandeAppui)
            .where(DemandeAppui.id == appui.id, DemandeAppui.etat == "a_valider")
            .values(etat="envoyee", validation=validation, transmise_le=now)
            .execution_options(synchronize_session=False)
        )
        if resultat.rowcount != 1:
            self.db.expire(appui)
            return False
        for cle, valeur in (("etat", "envoyee"), ("validation", validation), ("transmise_le", now)):
            set_committed_value(appui, cle, valeur)
        from app.modules.renforts.service import RenfortService  # import ici : service importe ce module

        dest = RenfortService(self.db)._transmettre(appui, quand=now)
        intervention = appui.intervention
        module = appui.module_sollicite
        minutes = int(ecoule.total_seconds() // 60)
        relances = appui.relances_pcf or 0
        cause = (f"votre PCF n'a pas répondu malgré {relances} relance(s)" if validation == "sans_reponse"
                 else "aucun PCF n'est plus joignable")
        demandeurs = {u.id: u for u in (appui.demandeur, intervention.responsable) if u is not None}
        notifier(
            self.db, _joignables(list(demandeurs.values())), Evenement.RENFORT_TRANSMIS,
            f"Renfort transmis d'office au module {module.numero} ({module.nom}) — {intervention.reference} : {cause} "
            f"depuis {minutes} min.",
            "intervention", intervention.id,
        )
        if pcf_muets:
            notifier(
                self.db, [u for u in pcf_muets if u.id not in demandeurs], Evenement.RENFORT_TRANSMIS,
                f"Renfort transmis sans votre validation au module {module.numero} ({module.nom}) — "
                f"{intervention.reference} : resté sans réponse malgré {relances} relance(s). Le PCO du module répond.",
                "intervention", intervention.id,
            )
        journaliser(
            self.db, None, "RENFORT_TRANSMIS_D_OFFICE", "intervention", intervention.id,
            renfort=appui.id, module=module.numero, validation=validation, relances=relances, minutes=minutes,
            urgence=appui.urgence, pcf=[u.id for u in pcf_muets], destinataires=[u.id for u in dest],
        )
        return True

    def _relancer_pcf(self, appui: DemandeAppui, dest: list[User], ecoule: timedelta, now: datetime) -> bool:
        intervention = appui.intervention
        numero = (appui.relances_pcf or 0) + 1
        if not self._marquer(appui, func.coalesce(DemandeAppui.relances_pcf, 0) == numero - 1, etat="a_valider",
                             relances_pcf=numero, derniere_relance_pcf_le=now):
            return False
        minutes = int(ecoule.total_seconds() // 60)
        module = appui.module_sollicite
        signalement = intervention.signalement
        notifier(
            self.db, dest, Evenement.RELANCE_VALIDATION_RENFORT,
            f"Relance n° {numero} — {'renfort IMMÉDIAT' if appui.urgence == 'immediat' else 'renfort'} du module "
            f"{module.numero} ({module.nom}) demandé par votre PCO il y a {minutes} min, toujours à valider : "
            f"{intervention.reference} ({signalement.reference}, {signalement.commune}). Validez-le pour le transmettre, "
            "ou refusez-le avec un motif.",
            "intervention", intervention.id,
        )
        journaliser(
            self.db, None, "RENFORT_RELANCE_PCF", "intervention", intervention.id,
            renfort=appui.id, module=module.numero, relance=numero, minutes=minutes, urgence=appui.urgence,
            destinataires=[u.id for u in dest],
        )
        return True

    def _marquer(self, appui: DemandeAppui, condition, etat: str = "envoyee", **valeurs) -> bool:
        """Mise à jour conditionnelle : vrai seulement si la demande est encore sans réponse et dans l'état attendu."""
        resultat = self.db.execute(
            update(DemandeAppui)
            .where(DemandeAppui.id == appui.id, DemandeAppui.etat == etat, condition)
            .values(**valeurs)
            .execution_options(synchronize_session=False)
        )
        if resultat.rowcount != 1:
            self.db.expire(appui)
            return False
        for cle, valeur in valeurs.items():
            set_committed_value(appui, cle, valeur)  # déjà écrit en base : pas de seconde mise à jour
        return True

    def _relancer(self, appui: DemandeAppui, ecoule: timedelta, now: datetime) -> bool:
        signalement = appui.intervention.signalement
        module = appui.module_sollicite
        dest = _joignables(pco_du_module(self.db, module, signalement.commune_ref))
        if not dest:
            return False  # personne à relancer : rien n'est compté, on réessaie au passage suivant
        numero = (appui.relances or 0) + 1
        if not self._marquer(appui, func.coalesce(DemandeAppui.relances, 0) == numero - 1,
                             relances=numero, derniere_relance_le=now):
            return False
        # Un PCO qui remplace celui de la demande (nouvelle désignation, repli) doit pouvoir y répondre.
        deja = {r.destinataire_id for r in signalement.routages if r.module_id == module.id}
        for user in dest:
            if user.id not in deja:
                self.db.add(Routage(signalement_id=signalement.id, module_id=module.id, destinataire_id=user.id,
                                    motif="appui"))
        minutes = int(ecoule.total_seconds() // 60)
        immediat = appui.urgence == "immediat"
        notifier(
            self.db, dest, Evenement.RELANCE_RENFORT,
            f"Relance n° {numero} — {'renfort IMMÉDIAT' if immediat else 'renfort'} demandé par la Protection civile "
            f"il y a {minutes} min, toujours sans réponse : {signalement.reference} ({signalement.commune}). "
            "Acceptez en envoyant vos agents, ou refusez avec un motif.",
            "signalement", signalement.id,
        )
        journaliser(
            self.db, None, "RENFORT_RELANCE", "intervention", appui.intervention_id,
            renfort=appui.id, module=module.numero, relance=numero, minutes=minutes, urgence=appui.urgence,
            destinataires=[u.id for u in dest],
        )
        return True

    def _remonter(self, appui: DemandeAppui, ecoule: timedelta, now: datetime) -> bool:
        du_module, de_la_pc = self.pcf_a_prevenir(appui)
        if not (du_module or de_la_pc):
            return False  # aucun PCF joignable : rien n'est noté, on réessaie au passage suivant
        if not self._marquer(appui, DemandeAppui.remontee_le.is_(None), remontee_le=now):
            return False
        minutes = int(ecoule.total_seconds() // 60)
        relances = appui.relances or 0
        envoyees = self._prevenir_pcf(
            appui, Evenement.RENFORT_SANS_REPONSE,
            f"Renfort {'IMMÉDIAT ' if appui.urgence == 'immediat' else ''}sans réponse depuis {minutes} min — "
            f"{self._decrire(appui)} : le PCO du module n'a pas répondu à la Protection civile"
            + (f" malgré {relances} relance(s)." if relances else " et n'a pas pu être relancé (aucun PCO joignable).")
            + " La demande reste adressée au PCO du module.",
        )
        journaliser(
            self.db, None, "RENFORT_SANS_REPONSE", "intervention", appui.intervention_id,
            renfort=appui.id, module=appui.module_sollicite.numero, minutes=minutes, relances=relances,
            urgence=appui.urgence, pcf=sorted({n.destinataire_id for n in envoyees}),
        )
        return True


__all__ = ["RELANCES_MAX", "RelanceRenfortService"]
