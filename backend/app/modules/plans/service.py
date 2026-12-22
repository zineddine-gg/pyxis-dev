"""Déclenchement, phases et levée des plans ORSEC (RG-O09 à RG-O17, RG-O21).

À chaque déclenchement, les voisins de même niveau et le niveau supérieur passent en alerte, et seules
leurs autorités sont notifiées (règle d'or). Un plan de niveau supérieur englobe les plans actifs des
territoires qu'il contient.

L1 (11/12) : plusieurs plans peuvent être actifs en même temps sur un territoire (inondation et feu, par exemple),
un seul par type de catastrophe : déclencher un plan du même type sur le même territoire est refusé (409). Chaque plan
garde ses propres données ; l'englobement, le rattachement au plan de wilaya, la mise en alerte et la clôture des
demandes se font entre plans du même type.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.designations import horloge
from app.modules.hors_ligne.service import Envoi, HorsLigneService, details_envoi, heure_locale, heure_reelle
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import PHASES, Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import (
    agents_appelables, au_nom_de, autorites_crise, citoyens_de, conduit_crise, delegation_de,
    au_nom_de_plan, conduit_plan, informer_autorite_representee, informer_decision, roles_modules,
)
from app.modules.rapports.repository import RapportRepository
from app.modules.plans.historique import dernieres_participations, modules_affiches
from app.modules.rapports.service import RapportService
from app.modules.signalements.referentiels import CATEGORIES
from app.modules.plans.engagement import etat_initial
from app.modules.plans.modules_prevus import modules_prevus_du_plan
from app.modules.plans.models import (
    GRAVITES_PLAN, MOTIFS_GRAVITE, NIVEAU_LIBELLE, DemandeDeclenchement, MiseEnAlerte, ModuleMobilise, Participation,
    Plan,
)
from app.modules.plans.repository import PlanRepository
from app.modules.signalements.models import Signalement
from app.modules.signalements.repository import SignalementRepository
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

# Deux phases (sprint 5) : urgence (code « urgence ») puis relèvement (reconstruction).
PHASE_LIBELLE = {"urgence": "urgence", "rehabilitation": "relèvement"}
PHASE_NOM = {"urgence": "phase d'urgence", "rehabilitation": "phase de relèvement"}
_ROLES_MODULE = {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}


def _now() -> datetime:
    return datetime.now(UTC)


def _initiale(texte: str) -> str:
    """« Plan communal — El Kseur » → « plan communal — El Kseur » (le nom de la commune garde sa majuscule)."""
    return texte[:1].lower() + texte[1:]


class PlanService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)

    # ------------------------------------------------------------------ lecture

    def get(self, plan_id: int) -> Plan:
        plan = self.repo.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        return plan

    def _scope(self, user: User) -> set[int] | None:
        return None if user.role_code == RoleCode.MINISTRE else territoires_concernes(self.db, user)

    def get_for(self, plan_id: int, user: User) -> Plan:
        plan = self.get(plan_id)
        scope = self._scope(user)
        if scope is not None and plan.territoire_id not in scope:
            raise NotFoundError("Plan introuvable.")
        return plan

    def actifs(self, user: User) -> list[Plan]:
        """Le maire voit sa commune, le wali sa wilaya, le ministre tout (plus les plans qui les englobent)."""
        return self.repo.actives(self._scope(user))

    def list(self, user: User, etat: str | None = None, limit: int | None = None, offset: int = 0) -> list[Plan]:
        return self.repo.list(self._scope(user), etat, limit=limit, offset=offset)

    def alertes(self, user: User) -> list[MiseEnAlerte]:
        return self.repo.alerts(self._scope(user))

    def peut_gerer(self, user: User, plan: Plan) -> bool:
        """Décide sur le plan : son autorité (ou son représentant) et, suite 3, l'autorité du plan qui l'englobe."""
        return plan.actif and conduit_plan(user, plan, self.db)

    def peut_lever(self, user: User, plan: Plan) -> bool:
        """La levée reste à l'autorité du plan (ou son représentant) : le wali ne lève pas un plan communal rattaché
        (suite 3 ; décision de l'utilisateur du 14/12 : on garde ce choix, la levée reste au P/APC)."""
        return plan.actif and conduit_crise(user, plan.territoire, self.db)

    def situation_publique(self) -> tuple[list[Plan], list[MiseEnAlerte]]:
        """Plans réels déclenchés et territoires en alerte (les exercices ne sont pas diffusés)."""
        return self.repo.actives(exercice=False), [a for a in self.repo.alerts() if not a.plan_source.exercice]

    def situation(self, user: User, commune_id: int | None = None) -> tuple[Territoire | None, Plan | None, MiseEnAlerte | None]:
        """Commune du citoyen (choisie, sinon celle de son dernier signalement) : plan qui la couvre, ou alerte."""
        commune = self.territoires.get(commune_id) if commune_id else None
        if commune is None and user.territoire is not None and user.territoire.type == "commune":
            commune = user.territoire
        if commune is None:
            dernier = next((s for s in SignalementRepository(self.db).list(auteur_id=user.id) if s.commune_id), None)
            commune = dernier.commune_ref if dernier else None
        if commune is None or commune.type != "commune":
            return None, None, None
        # Un exercice n'est jamais montré au public : il cacherait une vraie alerte (relecture du 22/12).
        plans = [p for p in self.plans_de_commune(commune) if not p.exercice]
        if plans:
            return commune, plans[0], None
        alertes = [a for a in self.repo.alerts({commune.id}) if not a.plan_source.exercice]
        return commune, None, alertes[0] if alertes else None

    def plans_de_commune(self, commune: Territoire) -> list[Plan]:
        """L1 : tous les plans actifs qui couvrent la commune (la commune, puis sa wilaya, puis le niveau national),
        du plus proche au plus large et, sur un même territoire, du plus récent au plus ancien."""
        plans: list[Plan] = []
        for territoire in [commune, *self.territoires.ancestors(commune)]:
            plans.extend(self.repo.actifs_sur(territoire.id))
        return plans

    # ------------------------------------------------------------------ déclenchement

    def declencher(
        self,
        autorite: User,
        type_code: str | None,
        motif: str,
        exercice: bool = False,
        demande: DemandeDeclenchement | None = None,
        territoire: Territoire | None = None,
        gravite: str | None = None,
        evacuation: dict | None = None,
        evacuation_exigee: bool = False,
    ) -> Plan:
        """L3 : `evacuation` (zone, motif, consignes, modules) crée l'évacuation décidée dans la même transaction, pour
        les types où elle est décidée au déclenchement ; l'alerte de l'autorité du même type sur ce territoire est
        close (le plan prend le relais).
        `evacuation_exigee` (relecture du 12/12) : déclenchement par l'autorité (route du plan, acceptation d'une
        demande) : pour C1, C2, C4, C5, C6, C9, la zone d'évacuation est obligatoire (décision de l'utilisateur du
        10/12 : l'autorité évacue au déclenchement), hors niveau national (hors périmètre). Le lancement d'un exercice
        programmé (L6) ne l'exige pas : l'autorité peut décider l'évacuation pendant l'exercice."""
        from app.modules.evacuations.models import TYPES_EVACUATION_DECLENCHEMENT
        from app.modules.evacuations.service import EvacuationService
        from app.modules.plans.alerte_autorite import AlerteAutoriteService

        territoire = territoire or autorite.territoire
        if territoire is None or not conduit_crise(autorite, territoire, self.db):
            raise PermissionDeniedError("Vous n'êtes pas l'autorité de ce territoire : déclenchement refusé.")
        texte = exiger_motif(motif)
        type_ = self.modules.get_type(type_code or "")
        if type_ is None:
            raise NotFoundError("Type de catastrophe inconnu.")
        if gravite is not None and gravite not in GRAVITES_PLAN:
            raise NotFoundError("Gravité inconnue (normale ou critique).")
        # L1 : un autre type de catastrophe peut avoir son plan en même temps ; le même type, non (doublon).
        # Suite 2, tâche 14 (décision de l'utilisateur) : un exercice ne bloque jamais le plan réel du même type ; un
        # exercice, lui, est refusé par tout plan du même type (réel ou exercice), comme l'alerte d'exercice.
        deja = self.repo.actif_du_type(territoire.id, type_.code, exercice=None if exercice else False)
        exercice_en_cours = None if exercice else self.repo.actif_du_type(territoire.id, type_.code, exercice=True)
        if deja is not None:
            raise ConflictError(
                f"Un plan « {type_.libelle.lower()} » est déjà actif sur {territoire.nom} ({deja.reference}) : "
                "un seul plan par type de catastrophe et par territoire."
            )
        if exercice:
            # Relecture des lots 0-1 (choix de l'application) : un plan d'exercice qui ne vient pas d'un exercice
            # programmé en cours (déclenchement direct, laissé ouvert par décision du chef de projet) ne s'ajoute pas à
            # un exercice programmé du même type en cours sur un territoire qui recoupe le sien : il bloquerait son
            # circuit (demande « hors de contrôle » sans objet, signalement orphelin).
            from app.modules.exercices.service import MESSAGE_AUTRE_EXERCICE, exercices_en_cours_du_type
            from app.modules.plans.perimetre import exercice_id_de_demande

            propre = exercice_id_de_demande(self.db, demande) if demande is not None else None
            if any(e.id != propre for e in exercices_en_cours_du_type(self.db, territoire, type_.code, descendants=True)):
                raise ConflictError(MESSAGE_AUTRE_EXERCICE)
        gravite, source_gravite = self._gravite_initiale(gravite, demande)
        if (evacuation_exigee and evacuation is None and type_.code in TYPES_EVACUATION_DECLENCHEMENT
                and territoire.type != "national"):
            raise BusinessRuleError(
                f"Pour « {type_.libelle.lower()} », l'évacuation est décidée au déclenchement : indiquez la zone "
                "d'évacuation (zone du référentiel ou cercle sur la carte), son motif et ses consignes."
            )
        if evacuation is not None and type_.code not in TYPES_EVACUATION_DECLENCHEMENT:
            raise BusinessRuleError(
                f"Pour « {type_.libelle.lower()} », l'évacuation n'est pas décidée au déclenchement : décidez-la pendant "
                "le plan si elle est nécessaire."
            )

        with atomic(self.db):
            plan = self.repo.add(
                Plan(
                    niveau=territoire.type,
                    territoire_id=territoire.id,
                    type_code=type_.code,
                    phase="urgence",
                    etat="declenche",
                    declenche_par_id=autorite.id,
                    motif=texte,
                    exercice=exercice,
                    gravite=gravite,
                    demande_origine_id=demande.id if demande else None,
                    # OC-10 : semestre ORSEC en cours (historique des plans déclenchés et de leurs bilans).
                    periode_id=horloge.periode_en_cours(self.db).id,
                    # Lot 0 : modules du type figés pour les deux phases (voir Plan.modules_prevus).
                    modules_prevus={
                        etape: [m.numero for m in self.modules.modules_for(type_.code, etape)] for etape in PHASES
                    },
                )
            )
            self.db.refresh(plan)
            # Lot 1 (18/12) : plan d'exercice né d'une demande d'exercice : il reprend l'exercice du programme (et ne
            # reprend que ses signalements, plans/perimetre.py).
            from app.modules.exercices.service import rattacher_plan

            rattacher_plan(self.db, plan, demande)
            englobes = self._englober(plan)
            mobilises = self._mobiliser(plan, self.modules_prevus(plan, "urgence"))
            self._notifier_declenchement(plan, mobilises)
            # L3 : l'alerte mise par l'autorité pour ce type est close par le plan.
            alertes_closes = AlerteAutoriteService(self.db).clore_par_plan(plan, autorite)
            # OC-13 C5 (D41) : avant la cascade, qui ne met pas en alerte une wilaya déjà sous plan.
            englobant = self._informer_wali(plan)
            alertes = self._cascade(plan)
            self._clore_demandes(plan, autorite, demande)
            if exercice_en_cours is not None:
                self._inviter_a_lever_exercice(plan, exercice_en_cours, autorite)
            # Relecture des lots 0-1 (règle du 14/12) : exercice programmé du même type en cours sur un territoire qui
            # recoupe celui du plan réel, avec ou sans plan d'exercice : son autorité et son pilote sont invités à
            # l'arrêter (le réel n'est jamais bloqué).
            from app.modules.exercices.service import inviter_a_arreter_pour_plan

            inviter_a_arreter_pour_plan(
                self.db, plan, autorite, exercice_en_cours.id if exercice_en_cours is not None else None,
            )
            journaliser(
                self.db, autorite, "PLAN_DECLENCHE", "plan", plan.id,
                niveau=plan.niveau, territoire=territoire.nom, type=type_.code, exercice=exercice,
                modules=[m.numero for m in mobilises], engages=[m.numero for m in mobilises if m.numero == MODULE_SECOURS],
                englobes=[p.id for p in englobes],
                alertes=[a.territoire.nom for a in alertes], demande=demande.id if demande else None,
                englobant=englobant.id if englobant else None, gravite=gravite, gravite_source=source_gravite,
                # L3 : l'évacuation décidée au déclenchement est journalisée juste après (EVACUATION_DECIDEE,
                # au_declenchement) : la chronologie et la main courante commencent par le déclenchement du plan.
                evacuation=evacuation is not None, alertes_autorite_closes=[a.id for a in alertes_closes],
                **au_nom_de(autorite, territoire, self.db),
            )
            # L3 : évacuation décidée au déclenchement (après la mobilisation : modules par défaut, santé comprise), dans
            # la même transaction : une zone invalide annule tout le déclenchement.
            if evacuation is not None:
                EvacuationService(self.db).decider_au_declenchement(plan, autorite, evacuation)
            informer_autorite_representee(
                self.db, autorite, territoire,
                f"{plan.libelle} déclenché ({type_.libelle.lower()}). Motif : {texte}", "plan", plan.id,
                exercice=exercice,
            )
        self.db.refresh(plan)
        return plan

    def modules_prevus(self, plan: Plan, phase: str) -> list[Module]:
        """Lot 0 (18/12) : modules prévus pour ce plan et cette phase, figés au déclenchement (`Plan.modules_prevus`).
        Un ancien plan sans cette liste prend la table type → modules en vigueur (comme avant)."""
        return modules_prevus_du_plan(self.db, plan, phase)

    def _inviter_a_lever_exercice(self, plan: Plan, exercice: Plan, autorite: User) -> None:
        """Suite 2, tâche 14 (décision de l'utilisateur) : le plan réel est déclenché alors qu'un exercice du même type
        est en cours sur le territoire. Les deux restent séparés (rien n'est mélangé) ; l'autorité, et son représentant
        en cours, sont invités à arrêter l'exercice (lever le plan d'exercice). Choix de l'application : invitation
        seulement, l'exercice n'est pas levé d'office."""
        notifier(
            self.db, autorites_crise(self.db, plan.territoire), Evenement.EXERCICE_A_ARRETER,
            f"{plan.libelle} déclenché ({plan.type_ref.libelle.lower()}) alors que l'exercice {exercice.reference} du "
            f"même type est en cours sur {plan.territoire.nom} : arrêtez l'exercice (levée du plan d'exercice). Les "
            "deux plans restent séparés.",
            "plan", exercice.id, exercice=True,
        )
        journaliser(
            self.db, autorite, "EXERCICE_A_ARRETER", "plan", exercice.id, plan_reel=plan.id, type=plan.type_code,
            territoire=plan.territoire.nom, exercice=True,
        )

    def _gravite_initiale(self, choisie: str | None, demande: DemandeDeclenchement | None) -> tuple[str, str]:
        """L1 : gravité du nouveau plan et sa source. Choix de l'autorité d'abord ; sinon « critique » si le signalement
        d'origine (de la demande ou de son intervention) a la gravité 4 (« Critique ») ; sinon « normale »."""
        if choisie is not None:
            return choisie, "autorite"
        signalement = None
        if demande is not None and demande.signalement_id is not None:
            signalement = self.db.get(Signalement, demande.signalement_id)
        if signalement is None and demande is not None and demande.intervention is not None:
            signalement = demande.intervention.signalement
        if signalement is not None and (signalement.gravite or 0) >= 4:
            return "critique", "signalement"
        return "normale", "defaut"

    def _englober(self, plan: Plan) -> list[Plan]:
        """Les plans actifs des territoires contenus passent sous la direction du nouveau plan. L1 : seulement ceux du
        même type (un plan de wilaya « inondation » n'englobe pas un plan communal « feu de forêt »)."""
        children = {t.id for t in self.territoires.children(plan.territoire_id)}
        englobes = [
            p for p in self.repo.actives(children)
            if p.exercice == plan.exercice and p.type_code == plan.type_code
        ]
        for child in englobes:
            child.plan_englobant_id = plan.id
        self.db.flush()
        return englobes

    def _mobiliser(self, plan: Plan, modules: list[Module]) -> list[Module]:
        """Mobilise les modules et appelle leurs agents disponibles sur le territoire du plan (RG-O10, RG-O11).
        L1 : la Protection civile est engagée tout de suite ; les autres modules sont « en attente » (ils se préparent)
        jusqu'à ce que leur PCF les engage (`engagement.py`). (Le module supplémentaire de l'OC-13 C6 est retiré.)

        Chaque mobilisation a sa ligne et chaque appel sa participation : un module libéré (au passage en relèvement)
        puis mobilisé de nouveau reçoit une nouvelle ligne, et ses agents (libérés, donc appelables) un nouvel appel.
        L'historique reste entier : durée de chaque période, présence des agents, réponses liées à leur appel (une
        réponse à un appel terminé reste refusée). Les lecteurs regroupent les lignes d'un même module (voir
        `historique`)."""
        deja = {mm.module_id for mm in self.repo.active_modules(plan.id)}
        nouveaux = [m for m in modules if m.id not in deja]
        for module in nouveaux:
            self.repo.add(ModuleMobilise(plan_id=plan.id, module_id=module.id, **etat_initial(module.numero)))
        territoire_ids = self.territoires.descendant_ids(plan.territoire)
        agents = agents_appelables(
            self.db, {m.id for m in nouveaux}, territoire_ids, exclus=self.repo.mobilised_agent_ids(pour_exercice=plan.exercice)
        )
        for agent in agents:
            participation = self.repo.add(Participation(plan_id=plan.id, agent_id=agent.id, module_id=agent.module_id))
            notifier(
                self.db, [agent], Evenement.APPEL,
                f"Appel : {_initiale(plan.libelle)} ({plan.type_ref.libelle.lower()}). Confirmez votre participation.",
                "participation", participation.id, exercice=plan.exercice,
            )
        if plan.phase == "rehabilitation" and nouveaux:
            # Module mobilisé pendant le relèvement (renfort) : son compte rendu de la phase est demandé tout de
            # suite, il devra être remis avant la levée. (Au passage en relèvement, changer_phase s'en charge.)
            RapportService(self.db).demander_comptes_rendus(plan, "rehabilitation", nouveaux, renfort=True)
        return nouveaux

    def _territoires_module(self, plan: Plan) -> set[int]:
        """Où sont les rôles de module concernés : la commune et sa wilaya, ou la wilaya et ses communes."""
        territoire = plan.territoire
        if plan.niveau == "commune":
            return {territoire.id} | ({territoire.parent_id} if territoire.parent_id else set())
        if plan.niveau == "wilaya":
            return self.territoires.descendant_ids(territoire)
        return {t.id for t in self.territoires.list("wilaya")}

    def _notifier_declenchement(self, plan: Plan, mobilises: list[Module]) -> None:
        territoire, type_ = plan.territoire, plan.type_ref
        quoi = f"{plan.libelle} déclenché ({type_.libelle.lower()})"
        roles = _ROLES_MODULE if plan.niveau != "national" else {RoleCode.DIRECTEUR_MODULE}
        # L1 : la Protection civile part tout de suite ; les autres modules se préparent, leur PCF les engage.
        engages = {m.id for m in mobilises if m.numero == MODULE_SECOURS}
        notifier(
            self.db,
            roles_modules(self.db, engages, self._territoires_module(plan), roles),
            Evenement.PLAN_DECLENCHE,
            f"{quoi} : votre module est mobilisé et engagé sur le terrain (première sur le terrain).",
            "plan", plan.id, exercice=plan.exercice,
        )
        notifier(
            self.db,
            roles_modules(self.db, {m.id for m in mobilises} - engages, self._territoires_module(plan), roles),
            Evenement.PLAN_DECLENCHE,
            f"{quoi} : votre module est mobilisé, en attente : préparez-vous. Son PCF l'engage sur le terrain "
            "(« Engager mon module ») quand c'est nécessaire.",
            "plan", plan.id, exercice=plan.exercice,
        )
        if plan.niveau == "wilaya":
            apcs = [a for c in self.territoires.children(territoire.id) for a in autorites_crise(self.db, c)]
            notifier(self.db, apcs, Evenement.PLAN_DECLENCHE, f"{quoi}.", "plan", plan.id, exercice=plan.exercice)
            # Le wali informe le ministre de l'Intérieur (décret 19-59).
            if territoire.parent is not None:
                notifier(self.db, autorites_crise(self.db, territoire.parent), Evenement.PLAN_DECLENCHE, f"{quoi}.",
                         "plan", plan.id, exercice=plan.exercice)
        if plan.niveau == "national":
            walis = [a for w in self.territoires.list("wilaya") for a in autorites_crise(self.db, w)]
            notifier(self.db, walis, Evenement.PLAN_DECLENCHE, f"{quoi}.", "plan", plan.id, exercice=plan.exercice)
        consignes = f" Consignes : {type_.consignes}" if type_.consignes else ""
        # Suite 1 : un exercice n'est jamais diffusé au public (comme les alertes d'exercice, relecture L3 du 12/12).
        if not plan.exercice:
            notifier(
                self.db,
                citoyens_de(self.db, self.territoires.descendant_ids(territoire)),
                Evenement.CONSIGNES,
                f"{quoi}.{consignes}",
                "plan", plan.id, exercice=plan.exercice,
            )

    def _informer_wali(self, plan: Plan) -> Plan | None:
        """OC-13 C5 (D41) : le P/APC « en informe, immédiatement, le wali » (décret 19-59, art. 35).

        Sans plan de wilaya actif, la mise en alerte de la wilaya (art. 27, `_cascade`) prévient déjà le wali. Avec un
        plan de wilaya actif, la cascade ne met pas la wilaya en alerte : avant l'OC-13, le wali n'apprenait donc rien.
        Il est désormais prévenu, et le plan communal est rattaché au plan de wilaya (même logique que `_englober`
        quand le plan de wilaya vient après), sauf si l'un est un exercice et l'autre non (choix de l'application).
        Renvoie le plan de wilaya auquel le plan communal est rattaché.

        L1 : seulement au plan de wilaya du même type (plusieurs plans de wilaya de types différents peuvent être
        actifs). Sans plan de wilaya de ce type, la cascade met la wilaya en alerte pour ce type et prévient le wali."""
        wilaya = plan.territoire.parent
        if plan.niveau != "commune" or wilaya is None:
            return None
        # Suite 2, tâche 14 : un réel et un exercice du même type peuvent coexister ; le plan de même nature d'abord.
        plan_wilaya = (self.repo.actif_du_type(wilaya.id, plan.type_code, exercice=plan.exercice)
                       or self.repo.actif_du_type(wilaya.id, plan.type_code))
        if plan_wilaya is None:
            return None
        rattache = plan_wilaya.exercice == plan.exercice
        if rattache:
            plan.plan_englobant_id = plan_wilaya.id
            self.db.flush()
        notifier(
            self.db, autorites_crise(self.db, wilaya), Evenement.PLAN_DECLENCHE,
            f"{plan.libelle} déclenché ({plan.type_ref.libelle.lower()}) : le président de l'APC vous en informe "
            "(décret 19-59, art. 35). "
            + (f"Il est rattaché au {_initiale(plan_wilaya.libelle)} en cours."
               if rattache else f"Le {_initiale(plan_wilaya.libelle)} en cours reste distinct (exercice et plan réel)."),
            "plan", plan.id, exercice=plan.exercice,
        )
        return plan_wilaya if rattache else None

    def _cascade(self, plan: Plan) -> list[MiseEnAlerte]:
        """Voisins de même niveau et niveau supérieur sans plan actif du même type : mise en alerte et notification.
        L1 : un territoire déjà sous un plan d'un autre type est mis en alerte pour ce nouveau type.

        L3 (11/12) : CHOIX DE L'APPLICATION, gardé tel quel. Le décret 19-59 (art. 27 et 34) confie la mise en alerte
        au wali et au président de l'APC, pour leur propre territoire (voir `alerte_autorite.py`) ; il ne prévoit pas
        que le déclenchement d'un plan mette AUTOMATIQUEMENT en alerte les territoires voisins. Ici, les voisins et le
        niveau supérieur sont mis en alerte d'office pour qu'ils se préparent ; leur autorité reste seule à décider
        d'un plan ou d'une alerte de son territoire. Écart à faire valider par le Product Owner."""
        territoire = plan.territoire
        cibles = [(v, "limitrophe") for v in self.territoires.neighbours(territoire.id)]
        # Décret 19-59 : un plan communal met la wilaya en alerte (art. 27) ; le niveau national n'est mis en
        # alerte que lorsque plusieurs plans de wilaya sont déclenchés (art. 22). Aucun plan n'est proposé
        # automatiquement : l'autorité décide, d'elle-même ou sur demande.
        parent = territoire.parent
        if parent is not None and (parent.type != "national" or self._plusieurs_plans_wilaya(plan)):
            cibles.append((parent, "niveau_superieur"))
        alertes = []
        for cible, raison in cibles:
            # Suite 2, tâche 14 : un exercice en cours chez le voisin n'empêche pas l'alerte d'un plan réel.
            if self.repo.actif_du_type(cible.id, plan.type_code, exercice=None if plan.exercice else False) is not None:
                continue
            alerte = self.repo.add(MiseEnAlerte(territoire_id=cible.id, plan_source_id=plan.id, raison=raison))
            alertes.append(alerte)
            notifier(
                self.db,
                autorites_crise(self.db, cible),
                Evenement.MISE_EN_ALERTE,
                f"{cible.nom} passe en état d'alerte : {_initiale(plan.libelle)} déclenché ({plan.type_ref.libelle.lower()}).",
                "plan", plan.id, exercice=plan.exercice,
            )
        self.db.flush()
        return alertes

    def _plusieurs_plans_wilaya(self, plan: Plan) -> bool:
        """Décret 19-59, art. 22 : le plan ORSEC national est mis en état d'alerte « lorsqu'au moins, un plan ORSEC
        inter-wilaya ou plusieurs plans ORSEC de wilayas sont déclenchés ». L1 (choix de l'application) : on compte des
        wilayas distinctes sous un plan du même type (deux plans de types différents dans une même wilaya ne font pas
        « plusieurs wilayas »)."""
        wilayas = {t.id for t in self.territoires.list("wilaya")}
        actifs = [
            p for p in self.repo.actives(wilayas, niveau="wilaya")
            if p.exercice == plan.exercice and p.type_code == plan.type_code
        ]
        return len({p.territoire_id for p in actifs}) >= 2

    def _clore_demandes(self, plan: Plan, autorite: User, origine: DemandeDeclenchement | None) -> None:
        """Les demandes en attente pour ce territoire et ce type de catastrophe (ou sans type) sont satisfaites par le
        déclenchement. L1 : une demande d'un autre type reste en attente (elle vise un autre plan)."""
        for demande in self.repo.pending(plan.territoire_id, any_signalement=True):
            if origine is not None and demande.id == origine.id:
                continue
            if demande.type_code is not None and demande.type_code != plan.type_code:
                continue
            # Lot 1 (18/12) : un plan d'exercice ne satisfait pas une vraie demande, ni l'inverse.
            if bool(demande.exercice) != bool(plan.exercice):
                continue
            demande.etat = "acceptee"
            demande.traitee_le = _now()
            demande.traitee_par_id = autorite.id
            journaliser(self.db, autorite, "DEMANDE_SATISFAITE", "demande", demande.id, plan=plan.id,
                        **au_nom_de(autorite, plan.territoire, self.db))

    # ------------------------------------------------------------------ gravité (L1)

    def changer_gravite(self, plan_id: int, gravite: str, autorite: User, motif_code: str, precision: str = "") -> Plan:
        """L1 (11/12) : l'autorité du plan (ou son représentant) le passe en gravité critique ou normale, avec un motif
        prédéfini (précision obligatoire pour « autre »). Le rythme des points de situation suit (plans/delais.py) ;
        les PCO et PCF des modules mobilisés en sont prévenus. Choix de l'OC-13 (aucun texte ne fixe de gravité)."""
        plan = self._gerable(plan_id, autorite)
        if gravite not in GRAVITES_PLAN:
            raise NotFoundError("Gravité inconnue (normale ou critique).")
        libelle = MOTIFS_GRAVITE.get(motif_code)
        if libelle is None:
            raise NotFoundError("Motif inconnu.")
        texte = (precision or "").strip()[:500]
        if motif_code == "autre":
            texte = exiger_motif(texte)
        ancienne = plan.gravite or "normale"
        if gravite == ancienne:
            raise ConflictError(f"Le plan est déjà en gravité {GRAVITES_PLAN[gravite]}.")
        from app.modules.plans.delais import REGIME_LIBELLE, delai_point_situation, delai_point_superieur, regime

        with atomic(self.db):
            plan.gravite = gravite
            plan.gravite_le = _now()
            self.db.flush()
            params = self.repo.parametres()
            rythme = (f"rythme : {REGIME_LIBELLE[regime(plan)]}, un point de situation toutes les "
                      f"{delai_point_situation(params, plan)} min au PCF")
            if plan.phase == "rehabilitation":
                rythme += " (en relèvement, le délai du relèvement prime)"
            message = (f"{plan.libelle} ({plan.type_ref.libelle.lower()}) : gravité {GRAVITES_PLAN[gravite]} "
                       f"(motif : {libelle.lower()}) ; {rythme}.")
            module_ids = {mm.module_id for mm in self.repo.active_modules(plan.id)}
            notifier(self.db, roles_modules(self.db, module_ids, self._territoires_module(plan)), Evenement.GRAVITE_PLAN,
                     message, "plan", plan.id, exercice=plan.exercice)
            journaliser(
                self.db, autorite, "PLAN_GRAVITE", "plan", plan.id, de=ancienne, vers=gravite, motif_code=motif_code,
                exercice=plan.exercice,
                delai_point=delai_point_situation(params, plan), delai_superieur=delai_point_superieur(params, plan),
                **au_nom_de_plan(autorite, plan, self.db),
            )
            informer_decision(
                self.db, autorite, plan, f"{plan.libelle} : gravité {GRAVITES_PLAN[gravite]} ({libelle.lower()})",
            )
        self.db.refresh(plan)
        return plan

    # ------------------------------------------------------------------ phases (RG-O16)

    def _gerable(self, plan_id: int, autorite: User, englobante: bool = True) -> Plan:
        """Plan actif sur lequel le compte décide. Suite 3 : l'autorité du plan englobant (wali pour un plan communal
        rattaché) décide aussi, sauf pour la levée (`englobante=False`)."""
        plan = self.get(plan_id)
        droit = conduit_plan(autorite, plan, self.db) if englobante else conduit_crise(autorite, plan.territoire, self.db)
        if not droit:
            raise PermissionDeniedError(
                "Seule l'autorité du niveau et du territoire du plan (ou son représentant) peut le gérer."
                if not englobante or plan.plan_englobant_id is None else
                "Seule l'autorité du plan, celle du plan qui l'englobe, ou leur représentant peut le gérer."
            )
        if not plan.actif:
            raise ConflictError("Ce plan est déjà levé.")
        return plan

    def changer_phase(self, plan_id: int, phase: str, autorite: User) -> Plan:
        """Urgence → relèvement : la phase d'urgence se termine, chaque module qui y était engagé rend
        son compte rendu pour elle ; chaque module mobilisé pour le relèvement reçoit tout de suite la demande de
        son compte rendu de relèvement, à rédiger pendant la phase. Tous seront exigés à la levée. Une phase ne
        revient pas en arrière."""
        plan = self._gerable(plan_id, autorite)
        if phase not in PHASES:
            raise NotFoundError("Phase inconnue.")
        if phase == plan.phase:
            raise ConflictError(f"Le plan est déjà en {PHASE_NOM[phase]}.")
        if PHASES.index(phase) < PHASES.index(plan.phase):
            raise ConflictError(f"Le plan est en {PHASE_NOM[plan.phase]} : une phase ne revient pas en arrière.")
        with atomic(self.db):
            engages = [mm.module for mm in self.repo.active_modules(plan.id)]
            ancienne = plan.phase
            self._appliquer_phase(plan, phase, autorite)
            rapports = RapportService(self.db)
            # Fin de la phase d'urgence : compte rendu de chaque module qui y était engagé.
            rapports.demander_comptes_rendus(plan, "urgence", engages)
            # Début du relèvement : compte rendu de chaque module mobilisé pour elle, à remettre avant la levée.
            rapports.demander_comptes_rendus(plan, "rehabilitation", [mm.module for mm in self.repo.active_modules(plan.id)])
            # OC-13 C5 (D41) : point de situation au wali (plan communal) ou au ministre (plan de wilaya) à chaque
            # changement de phase ; l'intervalle des points suivants repart de là.
            from app.modules.plans.points_superieurs import PointSuperieurService

            PointSuperieurService(self.db).au_changement_de_phase(plan, ancienne)
        self.db.refresh(plan)
        return plan

    def _appliquer_phase(self, plan: Plan, phase: str, autorite: User) -> None:
        """Libère les modules absents de la nouvelle phase (et leurs agents), mobilise les nouveaux. L1 : les nouveaux
        sont en attente (sauf la Protection civile), ceux qui restent gardent leur état. Une ancienne ligne de module
        supplémentaire (OC-13 C6, retiré) reste mobilisée jusqu'à la levée.

        Les plans englobés gardent leur phase : leurs autorités reçoivent une proposition et décident.
        """
        attendus = self.modules_prevus(plan, phase)
        attendus_ids = {m.id for m in attendus}
        liberes = [mm for mm in self.repo.active_modules(plan.id) if mm.module_id not in attendus_ids and not mm.supplementaire]
        agents_liberes = self._liberer(plan, {mm.module_id for mm in liberes})
        for mm in liberes:
            mm.libere_le = _now()
        nouveaux = self._mobiliser(plan, attendus)
        ancienne = plan.phase
        plan.phase = phase
        notifier(
            self.db, agents_liberes, Evenement.LIBERATION,
            f"{plan.libelle} : passage en {PHASE_NOM[phase]}, votre module est libéré. Merci.",
            "plan", plan.id, exercice=plan.exercice,
        )
        supplementaires = {mm.module_id for mm in self.repo.active_modules(plan.id) if mm.supplementaire}
        en_attente = {m.id for m in nouveaux if m.numero != MODULE_SECOURS}
        notifier(
            self.db,
            roles_modules(
                self.db, (attendus_ids | {mm.module_id for mm in liberes} | supplementaires) - en_attente,
                self._territoires_module(plan),
            ),
            Evenement.CHANGEMENT_PHASE,
            f"{plan.libelle} : passage en {PHASE_NOM[phase]}.",
            "plan", plan.id, exercice=plan.exercice,
        )
        notifier(
            self.db, roles_modules(self.db, en_attente, self._territoires_module(plan)), Evenement.CHANGEMENT_PHASE,
            f"{plan.libelle} : passage en {PHASE_NOM[phase]}. Votre module est mobilisé, en attente : préparez-vous. "
            "Son PCF l'engage sur le terrain (« Engager mon module ») quand c'est nécessaire.",
            "plan", plan.id, exercice=plan.exercice,
        )
        journaliser(
            self.db, autorite, "PLAN_PHASE", "plan", plan.id, de=ancienne, vers=phase, exercice=plan.exercice,
            liberes=sorted(mm.module.numero for mm in liberes), mobilises=[m.numero for m in nouveaux],
            en_attente=sorted(m.numero for m in nouveaux if m.numero != MODULE_SECOURS),
            **au_nom_de_plan(autorite, plan, self.db),
        )
        informer_decision(self.db, autorite, plan, f"{plan.libelle} : passage en {PHASE_NOM[phase]}")
        # Chaque autorité décide de la phase de son propre plan : on le propose aux plans englobés.
        for englobe in plan.plans_englobes:
            if englobe.actif and englobe.phase != phase:
                notifier(
                    self.db, autorites_crise(self.db, englobe.territoire), Evenement.CHANGEMENT_PHASE,
                    f"{plan.libelle} passe en {PHASE_NOM[phase]}. Vous pouvez faire de même pour le "
                    f"{_initiale(englobe.libelle)} si la situation le permet.",
                    "plan", englobe.id, exercice=plan.exercice,
                )

    def _liberer(self, plan: Plan, module_ids: set[int] | None = None) -> list[User]:
        """Libère les participations (toutes, ou celles de certains modules) et renvoie les agents concernés."""
        agents = []
        for participation in self.repo.participations(plan.id):
            if module_ids is not None and participation.module_id not in module_ids:
                continue
            if participation.etat in ("appele", "confirme"):
                participation.etat = "libere"
                participation.libere_le = _now()
                agents.append(participation.agent)
        return agents

    # L1 (11/12) : le module supplémentaire (OC-13 C6, D42 : POST /api/plans/{id}/modules) est retiré : « les modules
    # qui ne sont pas prévus pour le type n'interviennent pas ». Les anciennes lignes (supplementaire=True) restent
    # lues par l'historique, la main courante et le rapport.

    # ------------------------------------------------------------------ levée (RG-O17)

    def lever(self, plan_id: int, autorite: User, motif: str) -> Plan:
        """Levée, seulement depuis la phase de relèvement (on ne passe pas de l'urgence à la levée), et
        seulement une fois remis les comptes rendus des deux phases : celui d'urgence de chaque module engagé dans
        l'urgence, celui de relèvement de chaque module mobilisé pour le relèvement. Sinon, refus (409)
        qui nomme les modules et les phases manquants, et les modules sans compte de PCF sur le territoire (il faut
        créer le compte : personne d'autre ne peut rédiger). Le rapport général est ainsi complet dès la levée."""
        plan = self._gerable(plan_id, autorite, englobante=False)
        texte = exiger_motif(motif)
        rapports = RapportService(self.db)
        if plan.phase == "rehabilitation":
            # Filet de sécurité (plan passé en relèvement avant ce contrôle) : un module mobilisé pour la
            # relèvement sans compte rendu demandé le reçoit maintenant ; la demande reste même si la levée est
            # refusée, pour que le PCF puisse le rédiger.
            with atomic(self.db):
                rapports.demander_comptes_rendus(plan, "rehabilitation", [mm.module for mm in self.repo.active_modules(plan.id)])
        possible, raison, raison_ar = rapports.controle_levee_bilingue(plan)
        if not possible:
            raise ConflictError(raison, message_ar=raison_ar)
        with atomic(self.db):
            plan.etat = "leve"
            plan.leve_le = _now()
            plan.leve_par_id = autorite.id
            plan.motif_levee = texte
            # Suite 2, tâche 14 (décision de l'utilisateur) : l'avis de levée va à tous les modules mobilisés pendant le
            # plan, même ceux libérés avant (au passage en relèvement, par exemple).
            module_ids = set(self.db.scalars(
                select(ModuleMobilise.module_id).where(ModuleMobilise.plan_id == plan.id)
            ))
            for mm in self.repo.active_modules(plan.id):
                mm.libere_le = _now()
            agents = self._liberer(plan)
            # L4 : les tentes du PCO et le poste fixe du plan sont fermés (présences terminées, journal).
            from app.modules.postes_commandement.service import fermer_postes_du_plan

            fermer_postes_du_plan(self.db, plan, autorite)
            self.db.flush()

            quoi = f"{plan.libelle} levé"
            notifier(self.db, agents, Evenement.PLAN_LEVE, f"{quoi} : vous êtes libéré. Merci.", "plan", plan.id, exercice=plan.exercice)
            notifier(
                self.db, roles_modules(self.db, module_ids, self._territoires_module(plan)), Evenement.PLAN_LEVE,
                f"{quoi}.", "plan", plan.id, exercice=plan.exercice,
            )
            # Suite 1 : la levée d'un exercice n'est pas diffusée au public non plus.
            if not plan.exercice:
                notifier(
                    self.db, citoyens_de(self.db, self.territoires.descendant_ids(plan.territoire)), Evenement.PLAN_LEVE,
                    f"{quoi}. Restez prudents et suivez les consignes des autorités.", "plan", plan.id, exercice=plan.exercice,
                )

            # Les alertes causées par ce plan sont levées ; celles d'un autre plan actif restent.
            leves = []
            for alerte in self.repo.alerts_from(plan.id):
                alerte.levee = _now()
                leves.append(alerte.territoire)
            self.db.flush()
            for territoire in leves:
                encore = self.repo.is_on_alert(territoire.id)
                message = (
                    f"Alerte levée pour {territoire.nom} : {quoi.lower()}."
                    + (" Le territoire reste en alerte du fait d'un autre plan." if encore else "")
                )
                notifier(self.db, autorites_crise(self.db, territoire), Evenement.ALERTE_LEVEE, message, "plan", plan.id, exercice=plan.exercice)

            # Les plans englobés restent actifs : on propose seulement à leurs autorités de les lever.
            for englobe in plan.plans_englobes:
                if englobe.actif:
                    notifier(
                        self.db, autorites_crise(self.db, englobe.territoire), Evenement.PROPOSITION_LEVEE,
                        f"{quoi}. Vous pouvez lever le {_initiale(englobe.libelle)} si la situation le permet"
                        + (" (passez-le d'abord en phase de relèvement)." if englobe.phase != "rehabilitation" else "."),
                        "plan", englobe.id, exercice=plan.exercice,
                    )
            # OC-12 C2 (D28) : les évacuations en cours sont levées avec le plan, les propositions en attente retirées.
            from app.modules.evacuations.service import EvacuationService

            EvacuationService(self.db).clore_avec_plan(plan, autorite)
            journaliser(
                self.db, autorite, "PLAN_LEVE", "plan", plan.id, motif=texte, exercice=plan.exercice,
                alertes_levees=[t.nom for t in leves], englobes_actifs=[p.id for p in plan.plans_englobes if p.actif],
                **au_nom_de(autorite, plan.territoire, self.db),
            )
            informer_autorite_representee(
                self.db, autorite, plan.territoire, f"{quoi}. Motif : {texte}", "plan", plan.id, exercice=plan.exercice,
            )
            # Rapport détaillé pour l'autorité de niveau supérieur (art. 48) ; les comptes rendus sont déjà tous remis.
            rapports.creer(plan)
        self.db.refresh(plan)
        return plan

    # ------------------------------------------------------------------ effectifs et participations (RG-O11)

    def effectifs(self, plan_id: int, user: User) -> tuple[Plan, list[dict]]:
        """Une entrée par module : mobilisé s'il a une mobilisation en cours ; chaque agent une seule fois, avec son
        dernier appel (un module libéré puis mobilisé de nouveau a plusieurs lignes et ses agents plusieurs appels).

        PCO et PCF : seulement ceux du territoire du plan (la commune et sa wilaya, ou la wilaya et ses communes), comme
        pour les points de situation. Le même module d'une autre commune ne voit pas le plan (404, comme `get_for`) :
        les effectifs donnent les noms et les téléphones des agents."""
        plan = self.get(plan_id)
        if user.role_code in _ROLES_MODULE and delegation_de(self.db, user) is None:
            if user.territoire_id not in self._territoires_module(plan):
                raise NotFoundError("Plan introuvable.")
            mobilises = {mm.module_id for mm in plan.modules}
            if user.module_id not in mobilises:
                raise PermissionDeniedError("Votre module n'est pas mobilisé sur ce plan.")
        else:
            plan = self.get_for(plan_id, user)
        par_module: dict[int, dict] = {}
        for mm in plan.modules:
            entry = par_module.setdefault(mm.module_id, {"module": mm.module, "mobilise": False, "agents": [], "etat": None})
            entry["mobilise"] = entry["mobilise"] or mm.libere_le is None
            if mm.libere_le is None:
                entry["etat"] = mm.etat or "engage"
        for participation in dernieres_participations(self.repo.participations(plan.id)):
            entry = par_module.setdefault(
                participation.module_id, {"module": participation.module, "mobilise": False, "agents": [], "etat": None}
            )
            entry["agents"].append(participation)
        return plan, sorted(par_module.values(), key=lambda e: e["module"].numero)

    def tableau_situation(self, plan_id: int, user: User) -> tuple[Plan, list[dict]]:
        """Tableau de situation du PCF (D38) : par module mobilisé, interventions, agents, renforts (avec leur
        date de création pour l'ancienneté), missions, comptes rendus et dernier bilan.

        Ouvert à l'autorité du plan (et aux niveaux supérieurs) et au PCF de chaque module mobilisé. Le PCO n'y a
        pas accès : le tableau sert à diriger, pas à conduire l'intervention du module au quotidien.
        """
        plan = self.get(plan_id)
        # L2 : le représentant de l'autorité (même PCF) voit le tableau comme l'autorité.
        pcf = user.role_code == RoleCode.DIRECTEUR_MODULE and delegation_de(self.db, user) is None
        if pcf:
            mobilises = {mm.module_id for mm in plan.modules}
            if user.module_id not in mobilises or user.territoire_id not in self.territoires.descendant_ids(
                plan.territoire
            ):
                raise PermissionDeniedError("Votre module n'est pas mobilisé sur ce plan.")
        elif user.role_code in _ROLES_MODULE and delegation_de(self.db, user) is None:
            raise PermissionDeniedError(
                "Le tableau de situation est ouvert à l'autorité et au PCF de chaque module mobilisé."
            )
        else:
            plan = self.get_for(plan_id, user)

        rapports = RapportRepository(self.db)
        territoires = self.territoires.descendant_ids(plan.territoire)
        interventions = rapports.interventions(territoires, plan.declenche_le, plan.leve_le, plan=plan)
        participations = self.repo.participations(plan.id)
        comptes = rapports.comptes_rendus_du_plan(plan.id)

        # Modules du tableau : ceux mobilisés par le plan, et ceux qui ont une intervention ou un compte rendu.
        modules: dict[int, Module] = {}
        mobilisation: dict[int, ModuleMobilise] = {}
        # Une ligne par module : sa mobilisation en cours, sinon la plus récente (module libéré puis mobilisé de nouveau).
        for mm in modules_affiches(plan.modules):
            mobilisation[mm.module_id] = mm
            modules.setdefault(mm.module_id, mm.module)
        for intervention in interventions:
            modules.setdefault(intervention.module_id, intervention.module)
        for compte in comptes:
            modules.setdefault(compte.module_id, compte.module)

        interventions_par_module: dict[int, list] = {}
        for intervention in interventions:
            interventions_par_module.setdefault(intervention.module_id, []).append(intervention)
        participations_par_module: dict[int, list] = {}
        for participation in participations:
            participations_par_module.setdefault(participation.module_id, []).append(participation)
        comptes_par_module: dict[int, list] = {}
        for compte in comptes:
            comptes_par_module.setdefault(compte.module_id, []).append(compte)

        lignes = []
        for module_id, module in sorted(modules.items(), key=lambda kv: kv[1].numero):
            mm = mobilisation.get(module_id)
            agents = sorted(participations_par_module.get(module_id, []), key=lambda p: p.agent.nom_complet)
            mes_interventions = sorted(
                interventions_par_module.get(module_id, []), key=lambda i: i.debut, reverse=True
            )
            # Renforts demandés par les interventions du module, et ceux reçus en réponse à une autre intervention.
            renforts, vus = [], set()
            for intervention in mes_interventions:
                for renfort in [*intervention.appuis, *intervention.renforts_recus]:
                    if renfort.id not in vus:
                        vus.add(renfort.id)
                        renforts.append(renfort)
            renforts.sort(key=lambda a: a.cree_le)
            crs = sorted(comptes_par_module.get(module_id, []), key=lambda c: c.id)
            dernier = next(
                (c for c in sorted(crs, key=lambda c: c.remis_le or c.maj_le, reverse=True) if c.bilan.strip()),
                None,
            )
            lignes.append({
                "module": module,
                "mobilise": bool(mm and mm.libere_le is None),
                # L1 : état de la mobilisation en cours (en attente ou engagé) ; vide si le module n'est plus mobilisé.
                "etat": (mm.etat or "engage") if mm and mm.libere_le is None else None,
                "engage_le": mm.engage_le if mm else None,
                "mobilise_le": mm.mobilise_le if mm else None,
                "libere_le": mm.libere_le if mm else None,
                "agents": agents,
                "interventions": mes_interventions,
                "renforts": renforts,
                "comptes_rendus": crs,
                "dernier_bilan": dernier,
            })
        # Le PCF ne voit que son propre module ; l'autorité voit tous les modules mobilisés.
        if pcf:
            lignes = [ligne for ligne in lignes if ligne["module"].id == user.module_id]
        return plan, lignes

    def appels(self, agent: User, limit: int | None = None, offset: int = 0) -> list[Participation]:
        rows = self.repo.participations_of(agent.id)
        return rows if limit is None else rows[offset:offset + limit]

    def repondre(self, participation_id: int, agent: User, confirme: bool, envoi: Envoi | None = None) -> Participation:
        return HorsLigneService(self.db).executer(
            agent, envoi, "appel", participation_id,
            lambda: self._repondre(participation_id, agent, confirme, envoi),
            lambda: self._appel_de(participation_id, agent),
        )

    def _appel_de(self, participation_id: int, agent: User) -> Participation:
        participation = self.repo.get_participation(participation_id)
        if participation is None or participation.agent_id != agent.id:
            raise NotFoundError("Appel introuvable.")
        return participation

    def _repondre(self, participation_id: int, agent: User, confirme: bool, envoi: Envoi | None) -> Participation:
        participation = self._appel_de(participation_id, agent)
        plan = participation.plan
        if not plan.actif:
            leve = f" le {heure_locale(plan.leve_le)}" if plan.leve_le else ""
            raise ConflictError(f"Refusé : le plan {plan.reference} a été levé{leve}.")
        if participation.etat == "libere":
            raise ConflictError(self._refus_libere(participation))
        if participation.etat != "appele":
            raise ConflictError("Refusé : cet appel a déjà reçu une réponse.")
        fait_le = heure_reelle(envoi, depuis=participation.appele_le)
        with atomic(self.db):
            participation.etat = "confirme" if confirme else "indisponible"
            participation.confirme_le = fait_le
            journaliser(
                self.db, agent, "PARTICIPATION_" + participation.etat.upper(), "participation", participation.id,
                plan=participation.plan_id, **details_envoi(envoi, fait_le),
            )
        return participation

    def _refus_libere(self, participation: Participation) -> str:
        """Réponse à un appel terminé (module libéré). Si le module a été mobilisé de nouveau et que l'agent attend un
        nouvel appel sur ce plan, le message l'y renvoie (OC-13 C6) ; la réponse reste refusée."""
        rappele = any(
            p.id > participation.id and p.agent_id == participation.agent_id
            and p.module_id == participation.module_id and p.etat == "appele"
            for p in self.repo.participations(participation.plan_id)
        )
        if rappele:
            return "Refusé : cet appel est terminé, votre module a été mobilisé de nouveau. Répondez au nouvel appel."
        return "Refusé : votre module a été libéré de ce plan."


class ParametresService:
    """Délai de relance des demandes sans réponse, modifiable par l'administrateur."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)

    def get(self):
        with atomic(self.db):
            return self.repo.parametres()

    def update(self, changes: dict, acteur: User):
        with atomic(self.db):
            params = self.repo.parametres()
            for key, value in changes.items():
                # Suite 4, tâche 27 : un texte vidé efface le responsable ou le contact de la notice.
                if isinstance(value, str):
                    value = value.strip() or None
                setattr(params, key, value)
            # Suite 9, tâche 65 (choix de l'application) : les poids de la note d'un exercice gardent leurs totaux.
            from app.modules.exercices.notation import verifier_poids

            verifier_poids(params)
            # Le texte du responsable et du contact n'est pas recopié au journal (il peut contenir une adresse
            # électronique : décision 7 de la tâche 26, loi 25-11).
            journalises = {k: ("modifié" if isinstance(v, str) else v) for k, v in changes.items()}
            journaliser(self.db, acteur, "PARAMETRES_MODIFIES", "parametres", params.id, changements=journalises)
        return params


__all__ = ["NIVEAU_LIBELLE", "PHASE_LIBELLE", "PHASE_NOM", "ParametresService", "PlanService"]
