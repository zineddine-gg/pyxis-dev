"""Interventions des modules (RG-O05 à RG-O07) : lancer, affecter des agents, demander un appui,
clôturer ; tâches et comptes rendus des agents.

Chaîne quand la situation échappe au module : l'agent de terrain alerte son PCO (le message radio),
le PCO déclare « hors de contrôle » et prévient le PCF, le PCF demande au président de l'APC de
déclencher le plan ORSEC communal. S'il n'y a pas de PCF sur le territoire, la demande part
directement au président de l'APC pour que la chaîne ne s'arrête jamais.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.access.permissions import AUTORITES, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.hors_ligne.service import Envoi, HorsLigneService, details_envoi, heure_locale, heure_reelle
from app.modules.interventions.models import (
    ETATS_AFFECTATION,
    TypeActionHorsLigne,
    NIVEAUX_ALERTE,
    AffectationAgent,
    Intervention,
)
from app.modules.interventions.repository import InterventionRepository
from app.modules.risques.occupation import MESSAGE_OCCUPE, agents_occupes, occupations
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.demandes import DemandeService
from app.modules.plans.destinataires import autorites_crise
from app.modules.plans.models import Plan
from app.modules.renforts.relance import RelanceRenfortService
from app.modules.signalements.referentiels import Statut
from app.modules.signalements.models import Signalement
from app.modules.signalements.routage import MODULE_SECOURS, pco_du_module
from app.modules.signalements.service import SignalementService
from app.modules.territoires.scope import territoires_couverts

STATUTS_INTERVENABLES = {Statut.CONFIRME, Statut.EN_INTERVENTION, Statut.HORS_CONTROLE}


def _now() -> datetime:
    return datetime.now(UTC)


class InterventionService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = InterventionRepository(db)
        self.users = UserRepository(db)
        self.modules = ModuleRepository(db)
        self.signalements = SignalementService(db)

    # ------------------------------------------------------------------ lecture

    def list_for(
        self, user: User, actives: bool = False, limit: int | None = None, offset: int = 0
    ) -> list[Intervention]:
        """Le PCO voit son module dans sa commune (et les interventions qu'il dirige ailleurs), le PCF son
        module sur son territoire et les situations hors de contrôle qui lui sont remontées, l'autorité
        toutes les interventions de son territoire (en lecture)."""
        from app.modules.plans.destinataires import delegation_de

        communes = territoires_couverts(self.db, user)
        if user.role_code in AUTORITES:
            rows = self.repo.list(communes, None, actives)
        elif user.role_code == RoleCode.RESPONSABLE_MODULE:
            rows = self._fusion(
                self.repo.list(communes, user.module_id, actives),
                self.repo.list_by_responsable(user.id, actives),
            )
        elif user.role_code == RoleCode.DIRECTEUR_MODULE:
            interventions = self.repo.list(communes, user.module_id, actives)
            remontees = [
                i for i in self.repo.list(communes, None, actives)
                if i.module_id != user.module_id and i.pcf_saisi_le is not None and self.est_pcf(user, i)
            ]
            rows = self._fusion(interventions, remontees)
        else:
            rows = []
        if user.role_code not in AUTORITES and delegation_de(self.db, user) is not None:
            # L2 : le représentant en cours de l'autorité lit aussi comme elle (son territoire est celui de la délégation).
            rows = self._fusion(rows, self.repo.list(communes, None, actives))
        return rows if limit is None else rows[offset:offset + limit]

    @staticmethod
    def _fusion(*listes: list[Intervention]) -> list[Intervention]:
        uniques = {i.id: i for liste in listes for i in liste}
        return sorted(uniques.values(), key=lambda i: (i.debut, i.id), reverse=True)

    def get_for(self, intervention_id: int, user: User) -> Intervention:
        intervention = self.repo.get(intervention_id)
        if intervention is None or intervention not in self.list_for(user):
            raise NotFoundError("Intervention introuvable.")
        return intervention

    def agents_du_module(
        self, user: User, limit: int | None = None, offset: int = 0,
    ) -> list[tuple[User, int, int]]:
        """Agents du module de la personne sur son territoire, avec leur nombre de tâches en cours : (agent, toutes
        missions, missions réelles seulement). Une mission réelle ne regarde que le second (le réel passe d'abord)."""
        if user.module_id is None:
            return []
        agents = self.users.active({RoleCode.AGENT_MODULE}, {user.module_id}, territoires_couverts(self.db, user))
        toutes, reelles = occupations(self.db, {a.id for a in agents})
        rows = [(a, toutes.get(a.id, 0), reelles.get(a.id, 0)) for a in agents]
        return rows if limit is None else rows[offset:offset + limit]

    # ------------------------------------------------------------------ qui agit : PCO et PCF

    @staticmethod
    def est_pco(user: User, signalement: Signalement, module_id: int) -> bool:
        """PCO du module dans la commune de l'incident, ou PCO à qui l'alerte a été routée (repli)."""
        return (
            user.role_code == RoleCode.RESPONSABLE_MODULE
            and user.module_id == module_id
            and (user.territoire_id == signalement.commune_id or any(r.destinataire_id == user.id for r in signalement.routages))
        )

    def _exiger_pco(self, user: User, intervention: Intervention) -> None:
        if intervention.responsable_id != user.id and not self.est_pco(user, intervention.signalement, intervention.module_id):
            raise PermissionDeniedError("Seul le PCO (responsable du module engagé) peut agir sur cette intervention.")

    def pcf_de(self, intervention: Intervention) -> list[User]:
        """PCF à prévenir : directeur du module couvrant la commune (commune, sinon wilaya), à défaut celui
        du module 1 (Protection civile)."""
        commune = intervention.signalement.commune_ref
        if commune is None:
            return []
        secours = self.modules.by_numero(MODULE_SECOURS)
        territoires = [commune.id] + ([commune.parent_id] if commune.parent_id else [])
        for module_id in dict.fromkeys([intervention.module_id] + ([secours.id] if secours else [])):
            for territoire_id in territoires:
                pcf = self.users.active({RoleCode.DIRECTEUR_MODULE}, {module_id}, {territoire_id})
                if pcf:
                    return pcf
        return []

    def est_pcf(self, user: User, intervention: Intervention) -> bool:
        return user.role_code == RoleCode.DIRECTEUR_MODULE and user.id in {u.id for u in self.pcf_de(intervention)}

    # ------------------------------------------------------------------ lancer et affecter (RG-O05)

    def _agents(
        self, responsable: User, agent_ids: list[int], deja: set[int] | None = None, exercice: bool = True,
    ) -> list[User]:
        """Le PCO envoie les agents disponibles de son module et de sa commune, sans autre mission ouverte (un agent
        n'a qu'une mission à la fois, zone ou intervention). `deja` : agents déjà sur cette intervention (ignorés)."""
        deja = deja or set()
        ids = [i for i in dict.fromkeys(agent_ids) if i not in deja]
        occupes = agents_occupes(self.db, set(ids), pour_exercice=exercice)
        agents = []
        for agent_id in ids:
            agent = self.users.get(agent_id)
            if (
                agent is None
                or not agent.actif
                or agent.role_code != RoleCode.AGENT_MODULE
                or agent.module_id != responsable.module_id
                or agent.territoire_id != responsable.territoire_id
            ):
                raise BusinessRuleError("Chaque agent doit appartenir à votre module et à votre commune.")
            if not agent.disponible:
                raise BusinessRuleError(f"{agent.nom_complet} n'est pas disponible.")
            if agent.id in occupes:
                raise ConflictError(MESSAGE_OCCUPE.format(nom=agent.nom_complet))
            agents.append(agent)
        return agents

    def _affecter(self, intervention: Intervention, agents: list[User]) -> list[AffectationAgent]:
        deja = {a.agent_id for a in intervention.affectations}
        nouvelles = []
        for agent in agents:
            if agent.id in deja:
                continue
            affectation = self.repo.add_affectation(AffectationAgent(intervention_id=intervention.id, agent_id=agent.id))
            nouvelles.append(affectation)
            # Lot 1 : la tâche d'un signalement d'exercice est marquée « [EXERCICE] » (marqueur de l'affectation).
            notifier(
                self.db, [agent], Evenement.AFFECTATION,
                f"Nouvelle tâche : {intervention.reference} — {intervention.signalement.commune}"
                f" ({intervention.signalement.reference}).",
                "affectation", affectation.id,
            )
        return nouvelles

    def lancer(self, signalement_id: int, responsable: User, agent_ids: list[int]) -> Intervention:
        signalement = self.signalements.get_for(signalement_id, responsable)
        if not self.est_pco(responsable, signalement, responsable.module_id):
            raise PermissionDeniedError("Seul le PCO du module qui a reçu l'alerte peut lancer l'intervention.")
        if signalement.statut not in STATUTS_INTERVENABLES:
            raise ConflictError("Confirmez d'abord le signalement avant de lancer une intervention.")
        self._exiger_depart(signalement, responsable)
        # L1 : répondre à un renfort transmis (validé) engage le module ; sinon, il doit déjà être engagé.
        renforts = self.repo.appuis_for(signalement.id, responsable.module_id)
        if not renforts:
            self._exiger_engage(responsable, signalement)
        if self.repo.active_for(signalement.id, responsable.module_id):
            raise ConflictError("Votre module a déjà une intervention en cours sur ce signalement.")
        agents = self._agents(responsable, agent_ids, exercice=bool(signalement.exercice))
        with atomic(self.db):
            if renforts:
                from app.modules.plans.engagement import EngagementService

                EngagementService(self.db).engager_par_renfort(
                    responsable.module_id, signalement.commune_ref, responsable, renforts[0].id,
                    type_code=signalement.type_code, exercice=bool(signalement.exercice),
                )
            intervention = self.repo.add(
                Intervention(signalement_id=signalement.id, module_id=responsable.module_id, responsable_id=responsable.id)
            )
            self.db.refresh(intervention)
            self._affecter(intervention, agents)
            if signalement.statut == Statut.CONFIRME:
                signalement.statut = Statut.EN_INTERVENTION
            self.accepter_renforts(intervention, responsable)
            journaliser(
                self.db, responsable, "INTERVENTION_LANCEE", "intervention", intervention.id,
                signalement=signalement.id, agents=[a.id for a in agents],
            )
            notifier(
                self.db, [signalement.auteur], Evenement.SIGNALEMENT_SUIVI,
                f"Une équipe intervient pour votre signalement {signalement.reference}.", "signalement", signalement.id,
            )
        self.db.refresh(intervention)
        return intervention

    def affecter(self, intervention_id: int, responsable: User, agent_ids: list[int]) -> Intervention:
        intervention = self.get_for(intervention_id, responsable)
        self._exiger_pco(responsable, intervention)
        if not intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        self._exiger_engage(responsable, intervention.signalement)
        agents = self._agents(responsable, agent_ids, {a.agent_id for a in intervention.affectations},
                              exercice=bool(intervention.signalement.exercice))
        with atomic(self.db):
            nouvelles = self._affecter(intervention, agents)
            journaliser(self.db, responsable, "AGENTS_AFFECTES", "intervention", intervention.id, agents=[a.agent_id for a in nouvelles])
        self.db.refresh(intervention)
        return intervention

    # ------------------------------------------------------------------ renforts (RG-O06, OC-11)

    def _exiger_depart(self, signalement: Signalement, responsable: User) -> None:
        """La Protection civile part en premier ; un autre module part quand elle lui demande un renfort.
        (Un module qui avait pris en charge l'alerte avant l'OC-11 garde la main sur elle.)"""
        if responsable.module is not None and responsable.module.numero == MODULE_SECOURS:
            return
        if signalement.module_id == responsable.module_id or self.repo.appuis_for(signalement.id, responsable.module_id):
            return
        raise ConflictError("Votre module est en alerte : il part quand la Protection civile lui demande un renfort.")

    def _exiger_engage(self, responsable: User, signalement: Signalement) -> None:
        """L1 : un module mobilisé « en attente » sur un plan réel de la commune (ou de sa wilaya) n'envoie pas d'agents
        sur le terrain tant que son PCF ne l'a pas engagé (ou qu'il n'a pas accepté un renfort validé)."""
        from app.modules.plans.engagement import EngagementService

        EngagementService(self.db).exiger_engage(
            responsable.module_id, signalement.commune_ref, signalement.type_code, exercice=bool(signalement.exercice)
        )

    def accepter_renforts(
        self, intervention: Intervention, responsable: User, appuis: list | None = None, details: dict | None = None,
    ) -> None:
        """Les demandes en attente pour ce module reçoivent cette intervention comme réponse. L4 : `appuis` = la demande
        acceptée par le PCF du module (circuit « pcf ») ; `details` : ajoutés à la ligne du journal."""
        for appui in self.repo.appuis_for(intervention.signalement_id, intervention.module_id) if appuis is None else appuis:
            appui.etat = "acceptee"
            appui.repondu_le = _now()
            appui.repondu_par_id = responsable.id
            appui.intervention_renfort_id = intervention.id
            self.db.flush()
            agents = len([a for a in self.repo.affectations_de(intervention.id) if a.etat != "termine"])
            notifier(
                self.db, [appui.intervention.responsable], Evenement.RENFORT_REPONSE,
                f"Renfort accepté — module {appui.module_sollicite.numero} ({appui.module_sollicite.nom}) envoie "
                f"{agents} agent(s) pour {appui.intervention.reference}.",
                "intervention", appui.intervention_id,
            )
            # OC-13 C3 (D39) : renfort déjà signalé sans réponse aux PCF : ils apprennent qu'il est accepté.
            pcf = RelanceRenfortService(self.db).signaler_acceptation(appui, sauf={responsable.id})
            journaliser(
                self.db, responsable, "RENFORT_ACCEPTE", "intervention", appui.intervention_id,
                renfort=appui.id, intervention_renfort=intervention.id, agents=agents,
                **({"pcf": sorted(set(pcf))} if pcf else {}), **(details or {}),
            )

    # ------------------------------------------------------------------ hors de contrôle (RG-O07)

    def declarer_hors_controle(self, intervention_id: int, auteur: User, motif: str):
        """Le PCO déclare la situation hors de contrôle et prévient le PCF, qui saisira le président de l'APC.

        Renvoie l'intervention, la demande (seulement si aucun PCF n'a pu être prévenu) et les PCF prévenus.
        """
        texte = exiger_motif(motif)
        intervention = self.repo.get(intervention_id)
        if intervention is None:
            raise NotFoundError("Intervention introuvable.")
        if auteur.role_code != RoleCode.RESPONSABLE_MODULE:
            raise PermissionDeniedError("Seul le PCO du module engagé déclare « hors de contrôle » : il prévient le PCF.")
        self._exiger_pco(auteur, intervention)
        if intervention.etat != "en_cours":
            raise ConflictError("Seule une intervention en cours peut être déclarée hors de contrôle.")
        signalement = intervention.signalement
        with atomic(self.db):
            intervention.etat = "hors_controle"
            intervention.motif_hors_controle = texte
            signalement.statut = Statut.HORS_CONTROLE
            pcf = self.pcf_de(intervention)
            demande = None
            if pcf:
                intervention.pcf_saisi_le = _now()
                notifier(
                    self.db, pcf, Evenement.HORS_CONTROLE,
                    f"Le PCO {auteur.nom_complet} (module {intervention.module.numero}) déclare {intervention.reference} "
                    f"hors de contrôle à {signalement.commune} : {texte} {self._suite_hors_controle(intervention)}",
                    "intervention", intervention.id,
                )
            else:
                # Aucun PCF sur ce territoire : la demande part directement au président de l'APC.
                demande = DemandeService(self.db).creer_hors_controle(intervention, auteur, texte)
            journaliser(
                self.db, auteur, "HORS_CONTROLE", "intervention", intervention.id,
                motif=texte, pcf=[u.id for u in pcf], demande=demande.id if demande else None,
            )
        self.db.refresh(intervention)
        return intervention, demande, pcf

    def demander_plan(self, intervention_id: int, pcf: User, motif: str):
        """Le PCF demande au président de l'APC de déclencher le plan communal (RG-O07)."""
        texte = exiger_motif(motif)
        intervention = self.get_for(intervention_id, pcf)
        if not self.est_pcf(pcf, intervention):
            raise PermissionDeniedError("Seul le PCF (directeur du module) prévenu de cette situation peut saisir le maire.")
        if not intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        if any(d.etat == "en_attente" for d in intervention.demandes):
            raise ConflictError("Une demande attend déjà la décision du président de l'APC.")
        signalement = intervention.signalement
        with atomic(self.db):
            if intervention.etat == "en_cours":
                intervention.etat = "hors_controle"
                intervention.motif_hors_controle = texte
                signalement.statut = Statut.HORS_CONTROLE
            demande = DemandeService(self.db).creer_hors_controle(intervention, pcf, texte)
            if demande is None:
                # L1 : seul un plan du même type de catastrophe rend la demande sans objet.
                raise ConflictError(
                    f"Un plan ORSEC de ce type de catastrophe est déjà actif sur {signalement.commune} : le module y "
                    "est mobilisé."
                )
            notifier(
                self.db, [intervention.responsable], Evenement.DEMANDE_TRANSMISE,
                f"Le PCF {pcf.nom_complet} a demandé au président de l'APC de {signalement.commune} de déclencher "
                f"le plan ORSEC ({intervention.reference}).",
                "intervention", intervention.id,
            )
            journaliser(self.db, pcf, "PLAN_DEMANDE_PAR_PCF", "intervention", intervention.id, demande=demande.id, motif=texte)
        self.db.refresh(intervention)
        return intervention, demande

    # ------------------------------------------------------------------ plan déjà déclenché : escalade à la wilaya

    def plan_couvrant(self, intervention: Intervention) -> Plan | None:
        """Plan déjà déclenché pour ce type de catastrophe : celui de la wilaya s'il existe, sinon celui de la commune.
        Lot 1 (18/12) : de la même nature que le signalement (un vrai signalement : le plan réel, un exercice ne compte
        jamais ; un signalement d'exercice : le plan d'exercice)."""
        commune = intervention.signalement.commune_ref
        if commune is None or not intervention.active:
            return None
        demandes = DemandeService(self.db)
        exercice = bool(intervention.signalement.exercice)
        for territoire_id in (commune.parent_id, commune.id):
            plan = (demandes.plan_couvrant(territoire_id, intervention.signalement.type_code, exercice=exercice)
                    if territoire_id else None)
            if plan is not None:
                return plan
        return None

    def _suite_hors_controle(self, intervention: Intervention) -> str:
        """Ce que le PCF peut faire ensuite, selon le plan déjà déclenché."""
        plan = self.plan_couvrant(intervention)
        if plan is None:
            return "Demandez au président de l'APC de déclencher le plan ORSEC."
        if plan.niveau == "commune":
            return "Le plan communal est déjà déclenché : demandez l'escalade au plan de wilaya si ses moyens ne suffisent plus."
        return "Le plan de wilaya est déjà déclenché."

    def demander_escalade(self, intervention_id: int, pcf: User, motif: str) -> Intervention:
        """Le plan communal ne suffit plus : le PCF demande au président de l'APC de saisir le wali.

        Le PCF ne saisit jamais le wali lui-même : c'est le président de l'APC qui demande le plan de wilaya
        (`DemandeService.demander_niveau_superieur`). Nouvel envoi possible après le délai de relance des demandes."""
        texte = exiger_motif(motif)
        intervention = self.get_for(intervention_id, pcf)
        if not self.est_pcf(pcf, intervention):
            raise PermissionDeniedError("Seul le PCF (directeur du module) prévenu de cette situation peut saisir le maire.")
        if not intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        signalement = intervention.signalement
        plan = self.plan_couvrant(intervention)
        if plan is None:
            raise ConflictError("Aucun plan communal n'est déclenché pour ce type de catastrophe : demandez d'abord le plan communal.")
        if plan.niveau != "commune":
            raise ConflictError("Le plan de wilaya est déjà déclenché pour ce type de catastrophe.")
        demandes = DemandeService(self.db)
        parent = signalement.commune_ref.parent
        if parent is not None and any(
            d.type_code in (None, plan.type_code) and bool(d.exercice) == bool(plan.exercice)
            for d in demandes.repo.pending(parent.id, any_signalement=True)
        ):
            raise ConflictError("Le plan de wilaya est déjà demandé : la demande attend la décision du wali.")
        maintenant = _now()
        delai = demandes.repo.parametres().delai_relance_minutes
        if intervention.escalade_le is not None:
            dernier = intervention.escalade_le
            dernier = dernier if dernier.tzinfo else dernier.replace(tzinfo=UTC)
            if maintenant - dernier < timedelta(minutes=delai):
                raise ConflictError(f"Escalade déjà demandée : vous pourrez la redemander {delai} minutes après le dernier envoi.")
        with atomic(self.db):
            if intervention.etat == "en_cours":
                intervention.etat = "hors_controle"
                intervention.motif_hors_controle = texte
                signalement.statut = Statut.HORS_CONTROLE
            intervention.escalade_le = maintenant
            apcs = autorites_crise(self.db, plan.territoire)
            notifier(
                self.db, apcs, Evenement.PROPOSITION_ESCALADE,
                f"Le PCF {pcf.nom_complet} (module {intervention.module.numero}) demande l'escalade : le plan communal de "
                f"{signalement.commune} ne suffit plus ({intervention.reference}). Motif : {texte} Vous pouvez demander "
                "le plan de wilaya au wali.",
                "plan", plan.id, exercice=plan.exercice,
            )
            notifier(
                self.db, [intervention.responsable], Evenement.DEMANDE_TRANSMISE,
                f"Le PCF {pcf.nom_complet} a demandé au président de l'APC de {signalement.commune} l'escalade au plan de "
                f"wilaya ({intervention.reference}).",
                "intervention", intervention.id,
            )
            journaliser(self.db, pcf, "ESCALADE_DEMANDEE_PAR_PCF", "intervention", intervention.id, plan=plan.id,
                        motif=texte, autorites=[a.id for a in apcs])
        self.db.refresh(intervention)
        return intervention

    # ------------------------------------------------------------------ alerte du terrain

    def alerter_pco(
        self, affectation_id: int, agent: User, niveau: str, message: str, envoi: Envoi | None = None
    ) -> AffectationAgent:
        """L'agent sur place prévient son PCO que la situation est hors de contrôle ou très grave."""
        return HorsLigneService(self.db).executer(
            agent, envoi, "alerte", affectation_id,
            lambda: self._alerter_pco(affectation_id, agent, niveau, message, envoi),
            lambda: self._tache_de(affectation_id, agent),
            intervention_id=self._intervention_de(affectation_id, agent),
        )

    def _intervention_de(self, affectation_id: int, agent: User) -> int | None:
        """Intervention de la tâche, pour la trace de l'envoi (rien si la tâche n'est pas celle de l'agent)."""
        affectation = self.repo.get_affectation(affectation_id)
        return affectation.intervention_id if affectation is not None and affectation.agent_id == agent.id else None

    def _tache_de(self, affectation_id: int, agent: User) -> AffectationAgent:
        affectation = self.repo.get_affectation(affectation_id)
        if affectation is None or affectation.agent_id != agent.id:
            raise NotFoundError("Tâche introuvable.")
        return affectation

    @staticmethod
    def _exiger_intervention_active(intervention: Intervention) -> None:
        """Refus motivé d'une action arrivée après la clôture (souvent un envoi fait hors ligne)."""
        if not intervention.active:
            fin = f" le {heure_locale(intervention.fin)}" if intervention.fin else ""
            raise ConflictError(f"Refusé : l'intervention {intervention.reference} a été close{fin} par le PCO.")

    def _alerter_pco(self, affectation_id: int, agent: User, niveau: str, message: str, envoi: Envoi | None) -> AffectationAgent:
        if niveau not in NIVEAUX_ALERTE:
            raise BusinessRuleError("Niveau d'alerte inconnu.")
        texte = exiger_motif(message)
        affectation = self._tache_de(affectation_id, agent)
        intervention = affectation.intervention
        self._exiger_intervention_active(intervention)
        if affectation.etat == "termine":
            raise ConflictError("Refusé : cette tâche est terminée.")
        fait_le = heure_reelle(envoi, depuis=affectation.affecte_le)
        with atomic(self.db):
            affectation.alerte_niveau = niveau
            affectation.alerte_message = texte
            affectation.alerte_le = fait_le
            notifier(
                self.db, [intervention.responsable], Evenement.ALERTE_TERRAIN,
                f"Alerte du terrain — {agent.nom_complet} ({intervention.reference}, {intervention.signalement.commune}) : "
                f"{NIVEAUX_ALERTE[niveau]}. « {texte} »"
                + (f" (envoyée hors ligne, faite le {heure_locale(fait_le)})" if details_envoi(envoi, fait_le).get("differe") else ""),
                "intervention", intervention.id,
            )
            journaliser(
                self.db, agent, "ALERTE_TERRAIN", "affectation", affectation.id,
                niveau=niveau, message=texte, **details_envoi(envoi, fait_le),
            )
        return affectation

    # ------------------------------------------------------------------ clôture

    def _retour_experience(self, intervention: Intervention, avis: dict[int, bool], commentaire: str | None) -> None:
        missions = {m.id: m for a in intervention.appuis for m in a.missions}
        inconnues = set(avis) - set(missions)
        if inconnues:
            raise BusinessRuleError("Une mission notée n'appartient pas à cette intervention.")
        for mission_id, utile in avis.items():
            missions[mission_id].utile = utile
        if commentaire and commentaire.strip():
            intervention.retour_commentaire = commentaire.strip()

    def _annuler_renforts(self, intervention: Intervention) -> None:
        """Les demandes restées sans réponse tombent : le module est prévenu qu'il n'a plus à partir. Celles qui
        attendaient encore la validation du PCF (L1) tombent aussi : le module n'en a jamais rien su."""
        for appui in intervention.appuis:
            if appui.etat == "a_valider":
                appui.etat = "annulee"
                continue
            if appui.etat == "envoyee":
                appui.etat = "annulee"
                message = (f"Renfort annulé — {intervention.signalement.reference} ({intervention.signalement.commune}) : "
                           "la situation est maîtrisée, vous n'avez plus à partir.")
                if appui.circuit == "pcf":
                    # L4 : renfort décidé par le PCF du module demandé : c'est lui qui est prévenu (il ne lit pas le
                    # signalement : le message se suffit).
                    dest = RelanceRenfortService(self.db).pcf_du_module(appui.module_sollicite_id,
                                                                        intervention.signalement.commune_ref)
                    notifier(self.db, dest, Evenement.RENFORT_REPONSE, message)
                else:
                    dest = pco_du_module(self.db, appui.module_sollicite, intervention.signalement.commune_ref)
                    notifier(self.db, dest, Evenement.RENFORT_REPONSE, message, "signalement", intervention.signalement_id)
                # OC-13 C3 (D39) : renfort déjà signalé sans réponse aux PCF : ils apprennent qu'il est annulé.
                RelanceRenfortService(self.db).signaler_annulation(appui, sauf={u.id for u in dest})

    def cloturer(
        self, intervention_id: int, responsable: User, avis: dict[int, bool] | None = None, commentaire: str | None = None
    ) -> Intervention:
        """Situation maîtrisée : l'intervention est close et les agents libérés de leur tâche."""
        intervention = self.get_for(intervention_id, responsable)
        self._exiger_pco(responsable, intervention)
        if not intervention.active:
            raise ConflictError("Cette intervention est déjà close.")
        with atomic(self.db):
            self._retour_experience(intervention, avis or {}, commentaire)
            self._annuler_renforts(intervention)
            # L4 : demandes d'agents et de moyens encore à traiter par le PCF : annulées.
            from app.modules.demandes_pcf.service import DemandeInterneService

            DemandeInterneService(self.db).annuler_pour(intervention)
            intervention.etat = "maitrisee"
            intervention.fin = _now()
            for affectation in intervention.affectations:
                if affectation.etat != "termine":
                    affectation.etat = "termine"
                    affectation.etat_le = intervention.fin
            signalement = intervention.signalement
            if not [i for i in self.repo.active_for(signalement.id) if i.id != intervention.id]:
                signalement.statut = Statut.MAITRISE
                notifier(
                    self.db, [signalement.auteur], Evenement.SIGNALEMENT_SUIVI,
                    f"La situation signalée ({signalement.reference}) est maîtrisée. Merci de votre signalement.",
                    "signalement", signalement.id,
                )
            journaliser(
                self.db, responsable, "INTERVENTION_CLOTUREE", "intervention", intervention.id,
                missions_notees=len(avis or {}), commentaire=bool(intervention.retour_commentaire),
            )
        self.db.refresh(intervention)
        return intervention

    # ------------------------------------------------------------------ agent : tâches et compte rendu

    def taches(self, agent: User, limit: int | None = None, offset: int = 0) -> list[AffectationAgent]:
        rows = self.repo.affectations_of(agent.id)
        return rows if limit is None else rows[offset:offset + limit]

    def maj_affectation(
        self, affectation_id: int, agent: User, etat: str | None, compte_rendu: str | None, envoi: Envoi | None = None
    ) -> AffectationAgent:
        return HorsLigneService(self.db).executer(
            agent, envoi, "tache", affectation_id,
            lambda: self._maj_affectation(affectation_id, agent, etat, compte_rendu, envoi),
            lambda: self._tache_de(affectation_id, agent),
            type_action=(TypeActionHorsLigne.CHANGEMENT_ETAT_TACHE if etat else TypeActionHorsLigne.DEPOT_COMPTE_RENDU).value,
            intervention_id=self._intervention_de(affectation_id, agent),
        )

    def _maj_affectation(
        self, affectation_id: int, agent: User, etat: str | None, compte_rendu: str | None, envoi: Envoi | None
    ) -> AffectationAgent:
        affectation = self._tache_de(affectation_id, agent)
        self._exiger_intervention_active(affectation.intervention)
        if etat is not None:
            if ETATS_AFFECTATION.index(etat) < ETATS_AFFECTATION.index(affectation.etat):
                raise ConflictError("Refusé : une tâche ne revient pas en arrière.")
            if etat == "termine" and not (compte_rendu or affectation.compte_rendu or "").strip():
                raise BusinessRuleError("Ajoutez un compte rendu pour terminer la tâche.")
        elif affectation.etat == "termine":
            raise ConflictError("Refusé : cette tâche est terminée.")
        fait_le = heure_reelle(envoi, depuis=affectation.affecte_le)
        with atomic(self.db):
            if etat is not None and etat != affectation.etat:
                affectation.etat = etat
                affectation.etat_le = fait_le
            if compte_rendu is not None and compte_rendu.strip():
                affectation.compte_rendu = compte_rendu.strip()
            journaliser(
                self.db, agent, "TACHE_MAJ", "affectation", affectation.id,
                etat=affectation.etat, compte_rendu=bool(compte_rendu), **details_envoi(envoi, fait_le),
            )
        return affectation
