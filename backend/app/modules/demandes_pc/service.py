"""Suite 9, tâche 66 : préparation des modules mobilisés et demandes précises de la Protection civile.

Droits (contrôlés ici, 403 / 404 / 409 ; tout est un choix de l'application, voir models.py) :
- lire la préparation : l'autorité du plan (ou d'un niveau supérieur), la Protection civile du plan (PCF et PCO du
  module 1) : tous les modules mobilisés ; le PCF compétent d'un module mobilisé : son module seulement. Les noms des
  agents ne sont donnés qu'au PCF de leur module ;
- déclarer « prêt » / « pas prêt » : le PCF compétent d'un module mobilisé (non libéré), plan déclenché ;
- demander une action : la Protection civile du plan seulement (décision 6 du 18/12 : pas de tâche autonome pour un
  autre module). Le PCO demande à son PCF, qui transmet ou refuse ; le PCF de la Protection civile peut aussi demander
  lui-même (transmise tout de suite). L'action doit être dans la liste fermée du module (référentiel de la tâche 64) et
  le module mobilisé (non libéré) sur le plan ;
- engager ses agents et rendre compte (faite, impossible avec motif) : le PCF compétent du module demandé ;
- annuler : la Protection civile, tant que la demande n'est pas terminée ;
- lire les demandes : l'autorité et la Protection civile lisent tout ; le PCF et le PCO d'un module mobilisé lisent
  les demandes faites à leur module.
Chaque étape est journalisée sur le plan (main courante, sans les précisions dictées ni les noms des agents), avec le
marqueur d'exercice.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, DomainError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.demandes_pc.models import (
    A_VALIDER,
    AGENTS_MAX,
    ANNULEE,
    EN_COURS,
    FAITE,
    IMPOSSIBLE,
    MOTIFS_ANNULATION,
    MOTIFS_IMPOSSIBLE,
    MOTIFS_PAS_PRET,
    MOTIFS_REFUS_DEMANDE_PC,
    OUVERTES,
    PAS_PRET,
    PRET,
    REFUSEE,
    TRANSMISE,
    DemandeActionPc,
    PreparationModule,
)
from app.modules.demandes_pcf.service import RessourcesPcf
from app.modules.exercices import attendus as referentiel
from app.modules.interventions.models import Intervention
from app.modules.journal.fonctions import fonction
from app.modules.journal.service import journaliser
from app.modules.moyens.repository import MoyenRepository
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.engagement import EngagementService, mobilisation_active, texte_motif
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.risques.occupation import agents_occupes
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.territoires.repository import TerritoireRepository

# Types de l'inventaire comptés comme véhicules (le reste, hors réserve de la wilaya, comme moyens).
TYPES_VEHICULES = ("vehicule", "engin")
DEMANDES_MAX = 300

ACTIONS_JOURNAL = (
    "PREPARATION_DECLAREE", "DEMANDE_PC_CREEE", "DEMANDE_PC_TRANSMISE", "DEMANDE_PC_REFUSEE",
    "DEMANDE_PC_ENGAGEE", "DEMANDE_PC_FAITE", "DEMANDE_PC_IMPOSSIBLE", "DEMANDE_PC_ANNULEE",
)
ACTIONS_DEMANDES = tuple(a for a in ACTIONS_JOURNAL if a.startswith("DEMANDE_PC_"))
_FERME = "Ce plan est levé : la préparation et les demandes de la Protection civile sont closes."


def _now() -> datetime:
    return datetime.now(UTC)


def action_du_referentiel(code: str) -> referentiel.Attendu | None:
    return referentiel.par_code(code)


def libelle_action(code: object) -> str:
    action = action_du_referentiel(str(code))
    return action.fr if action is not None else "action"


class _Acces:
    """Qui est qui sur un plan : autorité, Protection civile, PCF d'un module."""

    def __init__(self, db: Session):
        self.db = db
        self.points = PointSituationService(db)
        self.engagement = EngagementService(db)
        self.modules = ModuleRepository(db)
        self.users = UserRepository(db)
        self._secours: Module | None = None

    @property
    def secours(self) -> Module | None:
        if self._secours is None:
            self._secours = self.modules.by_numero(MODULE_SECOURS)
        return self._secours

    def plan(self, plan_id: int, user: User) -> Plan:
        return self.points._plan_lisible(plan_id, user)

    def autorite(self, user: User, plan: Plan) -> bool:
        return self.points._est_autorite(user, plan)

    def protection_civile(self, user: User, plan: Plan) -> bool:
        """PCF ou PCO de la Protection civile, sur le territoire du plan (ou sa wilaya), module 1 mobilisé."""
        secours = self.secours
        return (
            secours is not None
            and user.role_code in (RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE)
            and user.module_id == secours.id
            and user.territoire_id in self.points._territoires_module(plan)
            and self.points._mobilise(plan, secours.id, actif_seulement=False)
        )

    def pcf_secours(self, user: User, plan: Plan) -> bool:
        return self.secours is not None and self.engagement.est_pcf_du_module(user, plan, self.secours.id)

    def pco_secours(self, user: User, plan: Plan) -> bool:
        return user.role_code == RoleCode.RESPONSABLE_MODULE and self.protection_civile(user, plan)

    def pcf_du_module(self, user: User, plan: Plan, module_id: int) -> bool:
        return self.engagement.est_pcf_du_module(user, plan, module_id)

    def pcf_secours_competents(self, plan: Plan) -> list[User]:
        return self.engagement.pcf_competents(plan, self.secours.id) if self.secours else []


class PreparationService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = _Acces(db)

    def _modules_visibles(self, user: User, plan: Plan) -> list[Module]:
        actifs = sorted((mm.module for mm in plan.modules if mm.libere_le is None), key=lambda m: m.numero)
        if self.acces.autorite(user, plan) or self.acces.protection_civile(user, plan):
            return actifs
        if (
            user.role_code == RoleCode.DIRECTEUR_MODULE and user.module_id is not None
            and any(mm.module_id == user.module_id for mm in plan.modules)
            and self.acces.pcf_du_module(user, plan, user.module_id)
        ):
            return [m for m in actifs if m.id == user.module_id]
        raise PermissionDeniedError("La préparation des modules est réservée à l'autorité du plan, à la Protection "
                                    "civile et au PCF de chaque module mobilisé.")

    def peut_lire(self, user: User, plan: Plan) -> bool:
        try:
            self._modules_visibles(user, plan)
        except DomainError:
            return False
        return True

    def peut_declarer(self, user: User, plan: Plan) -> bool:
        return (
            plan.actif and user.role_code == RoleCode.DIRECTEUR_MODULE and user.module_id is not None
            and mobilisation_active(plan, user.module_id) is not None
            and self.acces.pcf_du_module(user, plan, user.module_id)
        )

    def derniere(self, plan: Plan, module_id: int) -> PreparationModule | None:
        return self.db.scalars(
            select(PreparationModule)
            .where(PreparationModule.plan_id == plan.id, PreparationModule.module_id == module_id)
            .order_by(PreparationModule.declare_le.desc(), PreparationModule.id.desc())
            .limit(1)
        ).first()

    def ressources(self, plan: Plan, module: Module, noms: bool) -> dict:
        """Agents disponibles (actifs, disponibles, sans autre mission) et moyens prêts de l'inventaire du module, sur
        le territoire du plan (la commune et sa wilaya, ou la wilaya et ses communes)."""
        territoires = self.acces.points._territoires_module(plan)
        agents = self.acces.users.active({RoleCode.AGENT_MODULE}, {module.id}, territoires)
        occupes = agents_occupes(self.db, {a.id for a in agents})
        disponibles = [a for a in agents if a.actif and a.disponible and a.id not in occupes]
        moyens = [m for m in MoyenRepository(self.db).list(territoires, module.id)
                  if m.etat == "disponible" and m.type != "reserve"]
        return {
            "agents_total": len(agents),
            "agents_disponibles": len(disponibles),
            "agents": ([{"id": a.id, "nom_complet": a.nom_complet, "disponible": bool(a.disponible),
                         "occupe": a.id in occupes} for a in agents] if noms else None),
            "vehicules_prets": sum(m.quantite or 0 for m in moyens if m.type in TYPES_VEHICULES),
            "moyens_prets": sum(m.quantite or 0 for m in moyens if m.type not in TYPES_VEHICULES),
        }

    def lire(self, plan_id: int, user: User) -> tuple[Plan, list[dict]]:
        plan = self.acces.plan(plan_id, user)
        lignes = []
        for module in self._modules_visibles(user, plan):
            noms = user.role_code == RoleCode.DIRECTEUR_MODULE and user.module_id == module.id
            lignes.append({"module": module, "declaration": self.derniere(plan, module.id),
                           **self.ressources(plan, module, noms)})
        return plan, lignes

    def declarer(self, plan_id: int, user: User, etat: str, motif_code: str | None, precision: str) -> PreparationModule:
        plan = self.acces.plan(plan_id, user)
        if not plan.actif:
            raise ConflictError(_FERME)
        if not self.peut_declarer(user, plan):
            raise PermissionDeniedError("Seul le PCF d'un module mobilisé sur le plan déclare la préparation de son "
                                        "module.")
        if etat not in (PRET, PAS_PRET):
            raise BusinessRuleError("État inconnu : choisissez « prêt » ou « pas prêt ».")
        texte = ""
        if etat == PAS_PRET:
            texte = texte_motif(MOTIFS_PAS_PRET, motif_code, precision)
        else:
            motif_code, precision = None, ""
        module = user.module
        with atomic(self.db):
            declaration = PreparationModule(
                plan_id=plan.id, module_id=module.id, etat=etat, motif_code=motif_code,
                precision=(precision or "").strip(), declare_par_id=user.id, fonction=fonction(user),
                exercice=bool(plan.exercice), declare_le=_now(),
            )
            self.db.add(declaration)
            self.db.flush()
            if etat == PAS_PRET:
                destinataires = [u for u in self.acces.pcf_secours_competents(plan) if u.id != user.id]
                if destinataires:
                    notifier(self.db, destinataires, Evenement.MODULE_PAS_PRET,
                             f"{plan.libelle} — le module {module.numero} ({module.nom}) se déclare pas prêt : {texte}",
                             "plan", plan.id, exercice=plan.exercice)
            journaliser(self.db, user, "PREPARATION_DECLAREE", "plan", plan.id, preparation=declaration.id,
                        module=module.numero, etat=etat, motif_code=motif_code, exercice=plan.exercice or None)
        self.db.refresh(declaration)
        return declaration


class DemandePcService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = _Acces(db)

    # ------------------------------------------------------------------ liste fermée

    @staticmethod
    def actions_du_module(plan: Plan, numero: int) -> list[referentiel.Attendu]:
        """Liste fermée des actions que la PC peut demander à ce module sur ce plan (référentiel de la tâche 64). Un
        module ajouté par l'autorité hors de la table du type reçoit les actions communes à tous les types."""
        if plan.type_code and numero in referentiel.modules_du_type(plan.type_code, referentiel.URGENCE):
            return referentiel.demandes_possibles(numero, plan.type_code)
        return [a for a in referentiel.attendus(None, numero, referentiel.URGENCE)
                if a.acteur == "pc_demande" and a.types is None]

    def modules_demandables(self, plan: Plan) -> list[tuple[Module, list[referentiel.Attendu]]]:
        out = []
        for mm in sorted(plan.modules, key=lambda m: m.module.numero):
            if mm.libere_le is None and mm.module.numero != MODULE_SECOURS:
                actions = self.actions_du_module(plan, mm.module.numero)
                if actions:
                    out.append((mm.module, actions))
        return out

    # ------------------------------------------------------------------ droits

    def _module_seul(self, user: User, plan: Plan) -> int | None:
        """None : lit toutes les demandes ; un identifiant : seulement celles faites à ce module."""
        if self.acces.autorite(user, plan) or self.acces.protection_civile(user, plan):
            return None
        if (
            user.role_code in (RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE) and user.module_id is not None
            and user.territoire_id in self.acces.points._territoires_module(plan)
            and any(mm.module_id == user.module_id for mm in plan.modules)
        ):
            return user.module_id
        raise PermissionDeniedError("Les demandes de la Protection civile sont réservées à l'autorité du plan, à la "
                                    "Protection civile et aux modules mobilisés.")

    def peut_lire(self, user: User, plan: Plan) -> bool:
        try:
            self._module_seul(user, plan)
        except DomainError:
            return False
        return True

    def peut_demander(self, user: User, plan: Plan) -> bool:
        return plan.actif and (self.acces.pcf_secours(user, plan) or self.acces.pco_secours(user, plan))

    def droits(self, user: User, plan: Plan, d: DemandeActionPc) -> dict[str, bool]:
        actif = plan.actif
        pcf_pc = actif and self.acces.pcf_secours(user, plan)
        pc = actif and (pcf_pc or self.acces.pco_secours(user, plan))
        pcf_module = actif and self.acces.pcf_du_module(user, plan, d.module_id)
        return {
            "peut_transmettre": pcf_pc and d.etat == A_VALIDER,
            "peut_refuser": pcf_pc and d.etat == A_VALIDER,
            "peut_engager": pcf_module and d.etat == TRANSMISE,
            "peut_rendre_compte": pcf_module and d.etat in (TRANSMISE, EN_COURS),
            "peut_annuler": pc and d.etat in OUVERTES,
        }

    # ------------------------------------------------------------------ lecture

    def du_plan(self, plan: Plan, module_id: int | None = None) -> list[DemandeActionPc]:
        stmt = select(DemandeActionPc).where(DemandeActionPc.plan_id == plan.id)
        if module_id is not None:
            # Un module ne voit que ce que la Protection civile lui a transmis (pas les demandes de son PCO en
            # attente de validation, ni celles que son PCF a refusées sans les transmettre).
            stmt = stmt.where(DemandeActionPc.module_id == module_id, DemandeActionPc.transmise_le.is_not(None))
        return list(self.db.scalars(stmt.order_by(DemandeActionPc.cree_le, DemandeActionPc.id)))

    def lisibles_ids(self, plan: Plan, user: User) -> list[int] | None:
        """Pour la main courante : None (tout), ou les demandes que ce compte lit."""
        module_id = self._module_seul(user, plan)
        return None if module_id is None else [d.id for d in self.du_plan(plan, module_id)]

    def lire(self, plan_id: int, user: User) -> tuple[Plan, list[DemandeActionPc]]:
        plan = self.acces.plan(plan_id, user)
        return plan, self.du_plan(plan, self._module_seul(user, plan))[-DEMANDES_MAX:]

    def _demande(self, demande_id: int, user: User) -> tuple[DemandeActionPc, Plan]:
        demande = self.db.get(DemandeActionPc, demande_id)
        if demande is None:
            raise NotFoundError("Demande de la Protection civile introuvable.")
        plan = self.acces.plan(demande.plan_id, user)
        module_id = self._module_seul(user, plan)
        if module_id is not None and (module_id != demande.module_id or demande.transmise_le is None):
            raise NotFoundError("Demande de la Protection civile introuvable.")
        if not plan.actif:
            raise ConflictError(_FERME)
        return demande, plan

    # ------------------------------------------------------------------ circuit

    def _notifier_module(self, plan: Plan, d: DemandeActionPc, auteur: User) -> None:
        destinataires = [u for u in self.acces.engagement.pcf_competents(plan, d.module_id) if u.id != auteur.id]
        if destinataires:
            notifier(self.db, destinataires, Evenement.DEMANDE_ACTION_PC,
                     f"{plan.libelle} — la Protection civile demande au module {d.module.numero} : "
                     f"{libelle_action(d.action_code)}", "plan", plan.id, exercice=plan.exercice)

    def _notifier_pc(self, plan: Plan, d: DemandeActionPc, auteur: User, message: str) -> None:
        """Le PCO qui a demandé et le PCF de la Protection civile (sauf l'auteur) : message complet, en phrases du
        fichier des traductions (app/core/messages_ar.py)."""
        destinataires = {u.id: u for u in self.acces.pcf_secours_competents(plan)}
        destinataires[d.demandeur.id] = d.demandeur
        destinataires.pop(auteur.id, None)
        if destinataires:
            notifier(self.db, destinataires.values(), Evenement.DEMANDE_ACTION_PC_REPONSE, message, "plan", plan.id,
                     exercice=plan.exercice)

    def _journal(self, user: User, action: str, plan: Plan, d: DemandeActionPc, **details: object) -> None:
        journaliser(self.db, user, action, "plan", plan.id, demande_pc=d.id, module=d.module.numero,
                    action_code=d.action_code, exercice=plan.exercice or None, **details)

    def demander(self, plan_id: int, user: User, module_numero: int, action_code: str, intervention_id: int | None,
                 precision: str) -> DemandeActionPc:
        plan = self.acces.plan(plan_id, user)
        if not plan.actif:
            raise ConflictError(_FERME)
        pcf_pc = self.acces.pcf_secours(user, plan)
        if not (pcf_pc or self.acces.pco_secours(user, plan)):
            raise PermissionDeniedError("Seule la Protection civile du plan demande une action à un module.")
        module = self.acces.modules.by_numero(module_numero)
        if module is None or module.numero == MODULE_SECOURS or mobilisation_active(plan, module.id) is None:
            raise BusinessRuleError("Ce module n'est pas mobilisé sur ce plan.")
        if action_code not in {a.code for a in self.actions_du_module(plan, module.numero)}:
            raise BusinessRuleError("Cette action n'est pas dans la liste des actions que la Protection civile peut "
                                    "demander à ce module.")
        if intervention_id is not None:
            intervention = self.db.get(Intervention, intervention_id)
            territoires = {plan.territoire_id} | TerritoireRepository(self.db).descendant_ids(plan.territoire)
            if intervention is None or intervention.signalement is None \
                    or intervention.signalement.commune_id not in territoires:
                raise BusinessRuleError("Intervention introuvable sur le territoire du plan.")
        deja = self.db.scalars(select(DemandeActionPc).where(
            DemandeActionPc.plan_id == plan.id, DemandeActionPc.module_id == module.id,
            DemandeActionPc.action_code == action_code, DemandeActionPc.etat.in_(OUVERTES),
            DemandeActionPc.intervention_id.is_(None) if intervention_id is None
            else DemandeActionPc.intervention_id == intervention_id,
        )).first()
        if deja is not None:
            raise ConflictError("Cette action est déjà demandée à ce module et n'est pas terminée.")
        with atomic(self.db):
            maintenant = _now()
            demande = DemandeActionPc(
                plan_id=plan.id, module_id=module.id, action_code=action_code, intervention_id=intervention_id,
                precision=(precision or "").strip(), etat=TRANSMISE if pcf_pc else A_VALIDER,
                exercice=bool(plan.exercice), demandeur_id=user.id, demandeur_fonction=fonction(user),
                cree_le=maintenant, valide_par_id=user.id if pcf_pc else None,
                transmise_le=maintenant if pcf_pc else None,
            )
            self.db.add(demande)
            self.db.flush()
            self.db.refresh(demande)
            if pcf_pc:
                self._notifier_module(plan, demande, user)
            else:
                destinataires = [u for u in self.acces.pcf_secours_competents(plan) if u.id != user.id]
                if destinataires:
                    notifier(self.db, destinataires, Evenement.DEMANDE_ACTION_PC,
                             f"{plan.libelle} — le PCO de la Protection civile demande au module {module.numero} : "
                             f"{libelle_action(action_code)} (à transmettre)", "plan", plan.id,
                             exercice=plan.exercice)
            self._journal(user, "DEMANDE_PC_CREEE", plan, demande, transmise=pcf_pc,
                          intervention=intervention_id)
        self.db.refresh(demande)
        return demande

    def transmettre(self, demande_id: int, user: User) -> DemandeActionPc:
        demande, plan = self._demande(demande_id, user)
        if not self.acces.pcf_secours(user, plan):
            raise PermissionDeniedError("Seul le PCF de la Protection civile transmet la demande de son PCO.")
        if demande.etat != A_VALIDER:
            raise ConflictError("Cette demande a déjà été traitée.")
        with atomic(self.db):
            demande.etat, demande.valide_par_id, demande.transmise_le = TRANSMISE, user.id, _now()
            self._notifier_module(plan, demande, user)
            self._journal(user, "DEMANDE_PC_TRANSMISE", plan, demande)
        self.db.refresh(demande)
        return demande

    def refuser(self, demande_id: int, user: User, motif_code: str, precision: str) -> DemandeActionPc:
        demande, plan = self._demande(demande_id, user)
        if not self.acces.pcf_secours(user, plan):
            raise PermissionDeniedError("Seul le PCF de la Protection civile transmet la demande de son PCO.")
        if demande.etat != A_VALIDER:
            raise ConflictError("Cette demande a déjà été traitée.")
        texte = texte_motif(MOTIFS_REFUS_DEMANDE_PC, motif_code, precision)
        with atomic(self.db):
            demande.etat, demande.valide_par_id, demande.termine_le = REFUSEE, user.id, _now()
            demande.motif_code, demande.motif_precision = motif_code, (precision or "").strip()
            self._notifier_pc(plan, demande, user,
                              f"{plan.libelle} — demande non transmise au module {demande.module.numero} ({texte}) : "
                              f"{libelle_action(demande.action_code)}")
            self._journal(user, "DEMANDE_PC_REFUSEE", plan, demande, motif_code=motif_code)
        self.db.refresh(demande)
        return demande

    def engager(self, demande_id: int, user: User, agent_ids: list[int]) -> DemandeActionPc:
        demande, plan = self._demande(demande_id, user)
        if not self.acces.pcf_du_module(user, plan, demande.module_id):
            raise PermissionDeniedError("Seul le PCF du module demandé engage ses agents et rend compte.")
        if demande.etat != TRANSMISE:
            raise ConflictError("Cette demande a déjà été traitée.")
        if not agent_ids:
            raise BusinessRuleError("Choisissez au moins un agent du module.")
        if len(agent_ids) > AGENTS_MAX:
            raise BusinessRuleError(f"{AGENTS_MAX} agents au plus.")
        agents = RessourcesPcf(self.db).choisir_agents(user, agent_ids)
        with atomic(self.db):
            demande.etat, demande.executant_id, demande.engagee_le = EN_COURS, user.id, _now()
            demande.agents, demande.nb_agents = [a.id for a in agents], len(agents)
            self._notifier_pc(plan, demande, user,
                              f"{plan.libelle} — le module {demande.module.numero} engage {len(agents)} agent(s) : "
                              f"{libelle_action(demande.action_code)}")
            self._journal(user, "DEMANDE_PC_ENGAGEE", plan, demande, agents=len(agents))
        self.db.refresh(demande)
        return demande

    def rendre_compte(self, demande_id: int, user: User, resultat: str, motif_code: str | None,
                      precision: str) -> DemandeActionPc:
        demande, plan = self._demande(demande_id, user)
        if not self.acces.pcf_du_module(user, plan, demande.module_id):
            raise PermissionDeniedError("Seul le PCF du module demandé engage ses agents et rend compte.")
        if resultat == FAITE:
            if demande.etat != EN_COURS:
                raise ConflictError("Engagez d'abord vos agents : une action faite l'a été par les agents du module.")
            motif_code, texte = None, ""
        elif resultat == IMPOSSIBLE:
            if demande.etat not in (TRANSMISE, EN_COURS):
                raise ConflictError("Cette demande a déjà été traitée.")
            texte = texte_motif(MOTIFS_IMPOSSIBLE, motif_code, precision)
        else:
            raise BusinessRuleError("Résultat inconnu : choisissez « faite » ou « impossible ».")
        with atomic(self.db):
            demande.etat, demande.termine_le, demande.executant_id = resultat, _now(), user.id
            demande.motif_code = motif_code
            demande.motif_precision = (precision or "").strip() if resultat == IMPOSSIBLE else ""
            numero = demande.module.numero
            action = libelle_action(demande.action_code)
            self._notifier_pc(plan, demande, user,
                              f"{plan.libelle} — action faite par le module {numero} : {action}" if resultat == FAITE
                              else f"{plan.libelle} — action impossible pour le module {numero} ({texte}) : {action}")
            self._journal(user, "DEMANDE_PC_FAITE" if resultat == FAITE else "DEMANDE_PC_IMPOSSIBLE", plan, demande,
                          motif_code=motif_code)
        self.db.refresh(demande)
        return demande

    def annuler(self, demande_id: int, user: User, motif_code: str, precision: str) -> DemandeActionPc:
        demande, plan = self._demande(demande_id, user)
        if not (self.acces.pcf_secours(user, plan) or self.acces.pco_secours(user, plan)):
            raise PermissionDeniedError("Seule la Protection civile du plan annule sa demande.")
        if demande.etat not in OUVERTES:
            raise ConflictError("Cette demande a déjà été traitée.")
        texte_motif(MOTIFS_ANNULATION, motif_code, precision)
        with atomic(self.db):
            etait_transmise = demande.etat in (TRANSMISE, EN_COURS)
            demande.etat, demande.termine_le = ANNULEE, _now()
            demande.motif_code, demande.motif_precision = motif_code, (precision or "").strip()
            if etait_transmise:
                destinataires = [u for u in self.acces.engagement.pcf_competents(plan, demande.module_id)
                                 if u.id != user.id]
                if destinataires:
                    notifier(self.db, destinataires, Evenement.DEMANDE_ACTION_PC_REPONSE,
                             f"{plan.libelle} — la Protection civile annule sa demande au module "
                             f"{demande.module.numero} : {libelle_action(demande.action_code)}", "plan", plan.id,
                             exercice=plan.exercice)
            self._journal(user, "DEMANDE_PC_ANNULEE", plan, demande, motif_code=motif_code)
        self.db.refresh(demande)
        return demande


# ---------------------------------------------------------------------- main courante

_MOTIFS = {
    "DEMANDE_PC_REFUSEE": MOTIFS_REFUS_DEMANDE_PC,
    "DEMANDE_PC_IMPOSSIBLE": MOTIFS_IMPOSSIBLE,
    "DEMANDE_PC_ANNULEE": MOTIFS_ANNULATION,
}


def libelle_main_courante(action: str, d: dict) -> str:
    """Phrase de la main courante : module, action du référentiel et motif choisis dans les listes ; jamais la
    précision dictée ni le nom d'un agent."""
    module = f"module {d.get('module', '?')}"
    if action == "PREPARATION_DECLAREE":
        if d.get("etat") == PRET:
            return f"Le PCF du {module} déclare son module prêt."
        motif = MOTIFS_PAS_PRET.get(str(d.get("motif_code")), "")
        return f"Le PCF du {module} déclare son module pas prêt" + (f" : « {motif} »." if motif else ".")
    quoi = f"« {libelle_action(d.get('action_code'))} »"
    motif = _MOTIFS.get(action, {}).get(str(d.get("motif_code")), "")
    suite = f" : « {motif} »." if motif else "."
    if action == "DEMANDE_PC_CREEE":
        if d.get("transmise"):
            return f"Le PCF de la Protection civile demande au {module} : {quoi}."
        return f"Le PCO de la Protection civile demande au {module} : {quoi} (à transmettre par son PCF)."
    if action == "DEMANDE_PC_TRANSMISE":
        return f"Demande transmise au {module} par le PCF de la Protection civile : {quoi}."
    if action == "DEMANDE_PC_REFUSEE":
        return f"Demande au {module} non transmise par le PCF de la Protection civile ({quoi})" + suite
    if action == "DEMANDE_PC_ENGAGEE":
        return f"Le {module} engage {d.get('agents', '?')} agent(s) pour {quoi}."
    if action == "DEMANDE_PC_FAITE":
        return f"Le {module} rend compte : {quoi} faite."
    if action == "DEMANDE_PC_IMPOSSIBLE":
        return f"Le {module} rend compte : {quoi} impossible" + suite
    return f"Demande au {module} annulée par la Protection civile ({quoi})" + suite


__all__ = ["DemandePcService", "PreparationService", "libelle_main_courante"]
