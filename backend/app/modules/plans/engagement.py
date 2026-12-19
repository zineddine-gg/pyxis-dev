"""L1 (11/12) : modules mobilisés « en attente » puis « engagés » sur le terrain.

Décision de l'utilisateur (aucun texte ne règle ce point : choix de l'application) :

- au déclenchement (et au passage en relèvement), les modules prévus pour le type de catastrophe et la phase
  (`ModuleParType`) sont mobilisés : leurs agents sont appelés, ils se préparent et font leurs points de situation ;
  ils sont « en attente » et n'envoient pas d'agents sur le terrain ;
- la Protection civile (module 1) est toujours la première sur le terrain : engagée dès sa mobilisation ;
- un module passe « engagé » quand SON PCF le décide (« Engager mon module », motif prédéfini et précision
  facultative), ou quand il accepte une demande de renfort validée par le PCF de la Protection civile ;
- son PCF peut le remettre en attente (motif prédéfini), seulement quand aucun de ses agents n'est encore sur le
  terrain du plan (intervention en cours ou mission de zone ouverte) ; la Protection civile reste engagée ;
- « son PCF » : le directeur du module sur le territoire du plan ; pour un plan communal sans directeur du module
  dans la commune, celui de la wilaya (le PCF compétent, comme pour les renforts) ;
- contrôle serveur : un module mobilisé en attente sur un plan réel qui couvre la commune (plan communal ou plan de
  wilaya) ne lance pas d'intervention, n'y ajoute pas d'agents et n'envoie pas d'agents sur une zone (avec plusieurs
  plans : son état sur le plan du type du signalement ou de la zone). Un exercice ne
  bloque pas une intervention réelle ; lot 1 (18/12) : une intervention d'exercice (signalement d'exercice) suit son
  plan d'exercice, avec les mêmes règles ;
- prévenus à chaque changement : l'autorité du plan (et son représentant), le PCO du module, le PCO de la Protection
  civile. Tout est journalisé (main courante, rapport).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import autorites_crise, roles_modules
from app.modules.plans.models import (
    ETATS_MODULE, MOTIFS_ATTENTE, MOTIFS_AUTOMATIQUES, MOTIFS_ENGAGEMENT, ModuleMobilise, Plan,
)
from app.modules.plans.repository import PlanRepository
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository

PRECISION_MAX = 500
ATTENTE, ENGAGE = "attente", "engage"


def _now() -> datetime:
    return datetime.now(UTC)


def texte_motif(motifs: dict[str, str], code: str | None, precision: str = "") -> str:
    """Libellé du motif prédéfini, suivi de la précision (obligatoire pour « autre », 5 caractères au moins)."""
    libelle = motifs.get(code or "")
    if libelle is None:
        raise BusinessRuleError("Motif inconnu : choisissez-le dans la liste.")
    detail = (precision or "").strip()
    if len(detail) > PRECISION_MAX:
        raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
    if code == "autre":
        return f"{libelle} : {exiger_motif(detail)}"
    return f"{libelle} : {detail}" if detail else libelle


def etat_initial(numero: int) -> dict:
    """Valeurs d'une nouvelle mobilisation : la Protection civile engagée, les autres en attente."""
    if numero == MODULE_SECOURS:
        maintenant = _now()
        return {
            "etat": ENGAGE, "engage_le": maintenant, "etat_le": maintenant,
            "etat_motif_code": "premier_sur_le_terrain", "etat_motif": MOTIFS_AUTOMATIQUES["premier_sur_le_terrain"],
        }
    return {"etat": ATTENTE}


def mobilisation_active(plan: Plan, module_id: int) -> ModuleMobilise | None:
    return next((mm for mm in plan.modules if mm.module_id == module_id and mm.libere_le is None), None)


class EngagementService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)
        self.users = UserRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)

    # ------------------------------------------------------------------ qui décide

    def pcf_competents(self, plan: Plan, module_id: int) -> list[User]:
        """Directeur du module sur le territoire du plan ; plan communal sans directeur dans la commune : celui de la
        wilaya."""
        territoires = [plan.territoire_id]
        if plan.niveau == "commune" and plan.territoire.parent_id:
            territoires.append(plan.territoire.parent_id)
        for territoire_id in territoires:
            pcf = [u for u in self.users.active({RoleCode.DIRECTEUR_MODULE}, {module_id}, {territoire_id}) if u.actif]
            if pcf:
                return pcf
        return []

    def est_pcf_du_module(self, user: User, plan: Plan, module_id: int) -> bool:
        return (
            user.role_code == RoleCode.DIRECTEUR_MODULE
            and user.module_id == module_id
            and user.id in {u.id for u in self.pcf_competents(plan, module_id)}
        )

    def peut_piloter(self, user: User, plan: Plan, module_id: int) -> bool:
        return plan.actif and self.est_pcf_du_module(user, plan, module_id)

    def modules_pilotables(self, user: User, plan: Plan) -> set[int]:
        """Numéros des modules du plan que ce compte peut engager ou remettre en attente (son module, s'il en est le
        PCF compétent)."""
        if user.role_code != RoleCode.DIRECTEUR_MODULE or user.module_id is None or not plan.actif:
            return set()
        mm = mobilisation_active(plan, user.module_id)
        if mm is None or mm.module.numero == MODULE_SECOURS or not self.peut_piloter(user, plan, user.module_id):
            return set()
        return {mm.module.numero}

    def _ligne(self, plan_id: int, numero: int, user: User) -> tuple[Plan, ModuleMobilise]:
        plan = self.repo.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        module = self.modules.by_numero(numero)
        if module is None:
            raise NotFoundError("Module inconnu.")
        if not self.est_pcf_du_module(user, plan, module.id):
            raise PermissionDeniedError(
                "Seul le PCF (directeur) du module, sur le territoire du plan, engage son module ou le remet en attente."
            )
        if not plan.actif:
            raise ConflictError("Ce plan est levé.")
        mm = mobilisation_active(plan, module.id)
        if mm is None:
            raise ConflictError(f"Le module {numero} n'est pas mobilisé sur ce plan.")
        return plan, mm

    # ------------------------------------------------------------------ le PCF décide

    def engager(self, plan_id: int, numero: int, user: User, motif_code: str, precision: str = "") -> Plan:
        texte = texte_motif(MOTIFS_ENGAGEMENT, motif_code, precision)
        plan, mm = self._ligne(plan_id, numero, user)
        if mm.engage:
            raise ConflictError(f"Le module {numero} est déjà engagé sur le terrain.")
        with atomic(self.db):
            self._changer(plan, mm, ENGAGE, motif_code, texte, user)
        self.db.refresh(plan)
        return plan

    def mettre_en_attente(self, plan_id: int, numero: int, user: User, motif_code: str, precision: str = "") -> Plan:
        texte = texte_motif(MOTIFS_ATTENTE, motif_code, precision)
        plan, mm = self._ligne(plan_id, numero, user)
        if numero == MODULE_SECOURS:
            raise ConflictError("La Protection civile reste engagée sur le terrain tant que le plan est actif.")
        if not mm.engage:
            raise ConflictError(f"Le module {numero} est déjà en attente.")
        if self._agents_sur_le_terrain(plan, mm.module_id):
            raise ConflictError(
                "Des agents du module sont encore sur le terrain (intervention en cours ou mission de zone ouverte) : "
                "clôturez-les d'abord."
            )
        with atomic(self.db):
            self._changer(plan, mm, ATTENTE, motif_code, texte, user)
        self.db.refresh(plan)
        return plan

    def _agents_sur_le_terrain(self, plan: Plan, module_id: int) -> bool:
        from app.modules.interventions.repository import InterventionRepository
        from app.modules.risques.models import ETATS_MISSION_OUVERTS, MissionZone, ZoneRisque

        territoires = self.territoires.descendant_ids(plan.territoire)
        if InterventionRepository(self.db).list(territoires, module_id, actives=True):
            return True
        ouverte = self.db.scalar(
            select(MissionZone.id)
            .join(ZoneRisque, MissionZone.zone_id == ZoneRisque.id)
            .where(MissionZone.module_id == module_id, MissionZone.etat.in_(tuple(ETATS_MISSION_OUVERTS)),
                   ZoneRisque.territoire_id.in_(territoires))
            .limit(1)
        )
        return ouverte is not None

    # ------------------------------------------------------------------ renfort accepté

    def engager_par_renfort(
        self, module_id: int, commune: Territoire | None, pco: User, renfort_id: int, type_code: str | None = None,
        exercice: bool = False,
    ) -> Plan | None:
        """Le module accepte un renfort validé : il est engagé sur le plan réel le plus proche qui le tient en attente
        (plan communal d'abord, sinon de wilaya). Renvoie ce plan (None si rien n'a changé).

        L1 : avec plusieurs plans sur le territoire, le plan du type de catastrophe du signalement passe en premier ;
        un plan d'un autre type ne sert que si aucun plan de ce type ne mobilise le module."""
        plans = self.plans_couvrants(commune, exercice=exercice)
        if type_code is not None:
            plans = sorted(plans, key=lambda p: p.type_code != type_code)
        for plan in plans:
            mm = mobilisation_active(plan, module_id)
            if mm is None:
                continue
            if mm.engage:
                return None
            self._changer(plan, mm, ENGAGE, "renfort_accepte", MOTIFS_AUTOMATIQUES["renfort_accepte"], pco,
                          renfort=renfort_id)
            return plan
        return None

    # ------------------------------------------------------------------ contrôle avant d'envoyer des agents

    def plans_couvrants(self, territoire: Territoire | None, exercice: bool = False) -> list[Plan]:
        """Plans réels actifs du territoire et des territoires qui le contiennent, du plus proche au plus large. L1 :
        plusieurs plans (de types différents) peuvent être actifs sur un même territoire : tous sont rendus.
        Lot 1 (18/12) : `exercice` = nature du signalement d'origine ; un objet d'exercice regarde les plans d'exercice
        (même circuit qu'en vrai), un vrai objet les plans réels seulement (un exercice ne bloque jamais le réel)."""
        if territoire is None:
            return []
        plans = []
        for t in [territoire, *self.territoires.ancestors(territoire)]:
            plans.extend(p for p in self.repo.actifs_sur(t.id) if bool(p.exercice) == exercice)
        return plans

    def exiger_engage(
        self, module_id: int | None, territoire: Territoire | None, type_code: str | None = None, exercice: bool = False,
    ) -> None:
        """Refus (409) si le module est mobilisé en attente sur un plan réel qui couvre ce territoire, sans y être
        engagé.

        Relecture L1 : avec plusieurs plans, le type de catastrophe (du signalement ou de la zone) décide. Si le module
        est mobilisé sur un plan de ce type, c'est SON état sur ce plan qui compte : être engagé sur le plan d'un autre
        type ne suffit pas. Les autres plans ne servent que si aucun plan de ce type ne mobilise le module (ou si le
        type n'est pas connu), comme `engager_par_renfort`."""
        if module_id is None:
            return
        lignes = [(p, mm) for p in self.plans_couvrants(territoire, exercice=exercice)
                  if (mm := mobilisation_active(p, module_id))]
        du_type = [(p, mm) for p, mm in lignes if type_code is not None and p.type_code == type_code]
        if du_type:
            lignes = du_type
        if lignes and not any(mm.engage for _, mm in lignes):
            plan = lignes[0][0]
            raise ConflictError(
                f"Votre module est mobilisé sur le {plan.libelle[:1].lower()}{plan.libelle[1:]} mais en attente : "
                "son PCF doit l'engager (« Engager mon module ») avant que des agents partent sur le terrain."
            )

    # ------------------------------------------------------------------ changement d'état

    def _changer(
        self, plan: Plan, mm: ModuleMobilise, etat: str, code: str, texte: str, par: User | None, renfort: int | None = None,
    ) -> None:
        from app.modules.plans.destinataires import au_nom_de
        from app.modules.plans.service import PlanService

        maintenant = _now()
        mm.etat = etat
        mm.etat_le = maintenant
        mm.etat_motif_code = code
        mm.etat_motif = texte
        if etat == ENGAGE and mm.engage_le is None:
            mm.engage_le = maintenant
            mm.engage_par_id = par.id if par else None
        self.db.flush()
        module = mm.module
        nom = f"module {module.numero} ({module.nom})"
        evenement = Evenement.MODULE_ENGAGE if etat == ENGAGE else Evenement.MODULE_EN_ATTENTE
        quoi = "engagé sur le terrain" if etat == ENGAGE else "remis en attente"
        message = f"{plan.libelle} : {nom} {quoi}. Motif : {texte}"
        territoires = PlanService(self.db)._territoires_module(plan)
        deja: set[int] = set()

        def envoyer(destinataires: list[User], texte_message: str) -> None:
            nouveaux = [u for u in destinataires if u.id not in deja and (par is None or u.id != par.id)]
            deja.update(u.id for u in nouveaux)
            notifier(self.db, nouveaux, evenement, texte_message, "plan", plan.id, exercice=plan.exercice)

        envoyer(autorites_crise(self.db, plan.territoire), message)
        envoyer(roles_modules(self.db, {module.id}, territoires, {RoleCode.RESPONSABLE_MODULE}),
                message + (" Vous pouvez envoyer vos agents sur le terrain." if etat == ENGAGE
                           else " N'envoyez plus d'agents sur le terrain sans nouvel engagement."))
        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is not None and secours.id != module.id:
            envoyer(roles_modules(self.db, {secours.id}, territoires, {RoleCode.RESPONSABLE_MODULE}), message)
        journaliser(
            self.db, par, "MODULE_ENGAGE" if etat == ENGAGE else "MODULE_EN_ATTENTE", "plan", plan.id,
            module=module.numero, motif_code=code, phase=plan.phase, etat=ETATS_MODULE[etat],
            **({"renfort": renfort} if renfort is not None else {}),
            **(au_nom_de(par, plan.territoire, self.db) if par is not None else {}),
        )


__all__ = ["ATTENTE", "ENGAGE", "EngagementService", "etat_initial", "mobilisation_active", "texte_motif"]
