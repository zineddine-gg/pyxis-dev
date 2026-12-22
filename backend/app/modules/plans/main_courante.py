"""OC-13 C4 (D40) : main courante du plan, chronologie horodatée tenue automatiquement depuis le déclenchement.

Aucun texte ne décrit une main courante : son contenu, ses lecteurs et sa forme sont des choix de l'application
(OC-13). Elle sert de base à la chronologie du rapport de levée (décret 19-59, art. 48), qui la reprend.

Source : le journal des décisions (RG-O20), qui reste réservé à l'administrateur. La main courante n'en expose rien
directement : le serveur choisit les lignes du plan et les réécrit en phrases lisibles, sans code brut, sans texte
libre (motifs, messages, précisions dictées) et sans donnée personnelle (ni nom de citoyen, ni téléphone, ni adresse, ni
position). L'auteur d'une ligne est donné par sa fonction (« PCO du module 1 — El Kseur »), pas par son nom : celle
qu'il avait au moment de l'action, recopiée dans la ligne du journal (journal/fonctions.py). Pour une ligne écrite
avant cette recopie, la fonction actuelle du compte est reprise ; un compte sans fonction n'est jamais présenté comme
la plateforme (« Fonction non enregistrée »).

Périmètre :
- les décisions du plan lui-même (déclenchement, phases, module supplémentaire, levée, points de situation, rappels
  et retards, comptes rendus demandés et remis, démarches du plan inondation) ;
- depuis le déclenchement (et jusqu'à la levée), celles des signalements et des interventions du territoire du plan
  (et de ses communes pour un plan de wilaya) : signalement confirmé, modules prévenus, périmètre de sécurité,
  intervention lancée, agents affectés, renforts demandés, acceptés ou refusés, hors de contrôle, demande du PCF,
  clôture.
Les lignes antérieures au déclenchement ne sont pas dans la main courante (le hors de contrôle qui a provoqué le plan
non plus). La chronologie du rapport de levée y ajoute, comme avant l'OC-13, la demande de déclenchement d'origine et
les réponses des agents à leur appel.

Lecture (contrôlée ici, mêmes lecteurs que les points de situation, `PointSituationService._lecteur`) : l'autorité du
territoire du plan ou d'un niveau supérieur, le PCF et le PCO d'un module mobilisé (ou qui l'a été) sur le plan, de
son territoire, de la wilaya pour un plan communal ou d'une commune pour un plan de wilaya. Un PCO lit la main
courante du plan, comme le prévoit l'OC (« lecture par … les PCO des modules mobilisés »), sauf les points de
situation des autres modules : comme pour la route des points de situation (D37), il ne lit que ceux de son module
(et les rappels et retards seulement s'il est PCO de la Protection civile, qu'ils visent). Choix de l'application, le
plus strict compatible avec l'OC. De même, hors autorité, une ligne n'est montrée que si la route d'origine la donne
au compte (`_droits_des_routes`) : évacuations (D28), comptes rendus en retard (D43), agents sans réponse (D43). Tout autre compte : 403 (404 hors de son territoire). Lecture seule.

Lot 1 (18/12) : la nature du signalement est explicite. La main courante d'un plan d'exercice ne reprend que les
signalements de son exercice programmé (et leurs interventions) ; celle d'un plan réel n'en reprend jamais
(plans/perimetre.py, `condition_signalements`). La réponse dit si le plan est un exercice.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import PermissionDeniedError
from app.modules.auth.models import User
from app.modules.interventions.models import DemandeAppui, Intervention
from app.modules.journal.fonctions import ACTIONS_AVEC_FONCTION, fonction
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.models import Participation, Plan, PointSituation
from app.modules.plans.points_situation import CHIFFRES, PointSituationService, resume_besoins, resume_moyens
from app.modules.rapports.models import CompteRenduModule
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import CATEGORIES as CATEGORIES_SIGNALEMENT
from app.modules.signalements.referentiels import GRAVITES
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository

CATEGORIES = {
    "phase": "Phases du plan",
    "signalement": "Signalements confirmés",
    "intervention": "Interventions",
    "renfort": "Renforts",
    "hors_controle": "Hors de contrôle",
    "point_situation": "Points de situation",
    "compte_rendu": "Comptes rendus",
    "module": "Modules",
    "evacuation": "Évacuations",
    "poste": "Postes de commandement",
    "message": "Messages entre PCF",
    # L4 (tâche C) : registre des réquisitions de l'autorité du plan
    "requisition": "Réquisitions",
    # Suite, tâche 8 : registre des décisions des PCF
    "decision": "Décisions des PCF",
    # Suite 2, tâche 14 (décision de l'utilisateur du 14/12) : suivi en direct (tâche 13)
    "suivi": "Suivi en direct",
    # Suite 9, tâche 66 : préparation des modules et demandes précises de la Protection civile
    "demande_pc": "Demandes de la Protection civile",
}

# Actions de la main courante : catégorie et titre court. Le titre est aussi l'« action » de la chronologie du rapport
# de levée (format inchangé). Une action absente de cette table n'apparaît ni dans la main courante ni dans le rapport :
# jamais de code brut à l'écran.
ACTIONS: dict[str, tuple[str, str]] = {
    # Décisions du plan
    "PLAN_DECLENCHE": ("phase", "Déclenchement du plan"),
    "PLAN_PHASE": ("phase", "Changement de phase"),
    "PLAN_LEVE": ("phase", "Levée du plan"),
    # L1 : gravité du plan changée par l'autorité (rythme des points de situation)
    "PLAN_GRAVITE": ("phase", "Gravité du plan modifiée"),
    "PLAN_MODULE_SUPPLEMENTAIRE": ("module", "Module supplémentaire mobilisé par l'autorité"),
    # L1 : module engagé sur le terrain par son PCF (ou par un renfort accepté), ou remis en attente
    "MODULE_ENGAGE": ("module", "Module engagé sur le terrain"),
    "MODULE_EN_ATTENTE": ("module", "Module remis en attente"),
    "INONDATION_ACTION_FAITE": ("module", "Démarche du plan inondation faite"),
    "INONDATION_ACTION_ANNULEE": ("module", "Démarche du plan inondation décochée"),
    # L5 : suivi des mesures de relèvement par les modules qui en ont la charge
    "RELEVE_MESURE": ("module", "Mesure de relèvement suivie"),
    "RELEVE_MODULE_DESIGNE": ("module", "Module chargé d'une mesure de relèvement"),
    "COMPTES_RENDUS_DEMANDES": ("compte_rendu", "Comptes rendus demandés aux modules"),
    "COMPTE_RENDU_REMIS": ("compte_rendu", "Compte rendu d'un module remis"),
    "POINT_SITUATION": ("point_situation", "Point de situation d'un module"),
    "POINT_SITUATION_RAPPEL": ("point_situation", "Rappel du point de situation à la Protection civile"),
    "POINT_SITUATION_RETARD": ("point_situation", "Retard du point de situation signalé au PCF"),
    # OC-13 C7 (D43) : rappels automatiques et relances
    "COMPTE_RENDU_RAPPEL": ("compte_rendu", "Rappel du compte rendu au PCF"),
    "COMPTES_RENDUS_EN_RETARD": ("compte_rendu", "Comptes rendus en retard signalés à l'autorité"),
    "APPELS_SANS_REPONSE": ("module", "Agents sans réponse signalés au PCO"),
    "APPELS_RELANCES": ("module", "Agents relancés par leur PCO"),
    # OC-12 C2 (D28) : évacuations (proposition, décision, refus, levée, retrait, accusés de réception des modules)
    "EVACUATION_PROPOSEE": ("evacuation", "Évacuation proposée par la Protection civile"),
    "EVACUATION_DECIDEE": ("evacuation", "Évacuation décidée par l'autorité"),
    "EVACUATION_REFUSEE": ("evacuation", "Évacuation refusée par l'autorité"),
    "EVACUATION_LEVEE": ("evacuation", "Évacuation levée"),
    "EVACUATION_RETIREE": ("evacuation", "Proposition d'évacuation retirée"),
    "EVACUATION_RECUE": ("evacuation", "Évacuation reçue par un module"),
    # L3 (11/12) : « évacuation non faite » signalée par la Protection civile, puis traitée par l'autorité
    "EVACUATION_NON_FAITE": ("evacuation", "Évacuation non faite signalée par la Protection civile"),
    "EVACUATION_ANOMALIE_TRAITEE": ("evacuation", "Anomalie d'évacuation traitée par l'autorité"),
    # OC-13 C5 (D41) : point de situation envoyé au wali (plan communal) ou au ministre (plan de wilaya)
    "POINT_SUPERIEUR": ("point_situation", "Point de situation envoyé au niveau supérieur"),
    # L4 (EQ02-453) : tente du PCO et poste fixe du PCF (sans coordonnées : elles restent dans l'historique)
    "TENTE_PCO_INSTALLEE": ("poste", "Tente du PCO installée"),
    "TENTE_PCO_DEPLACEE": ("poste", "Tente du PCO déplacée"),
    "TENTE_PCO_FERMEE": ("poste", "Tente du PCO fermée"),
    "PCO_REJOINT_TENTE": ("poste", "Un PCO rejoint la tente"),
    "PCO_QUITTE_TENTE": ("poste", "Un PCO quitte la tente"),
    "POSTE_FIXE_POSITION": ("poste", "Position du poste fixe"),
    "POSTES_FERMES_LEVEE": ("poste", "Postes de commandement fermés à la levée"),
    # L4 (tâche A) : messages entre PCF (phrase prédéfinie seulement, jamais la précision dictée)
    "MESSAGE_PCF": ("message", "Message entre PCF"),
    # Suite, tâche 8 : décision d'un PCF (motif prédéfini et modules concernés ; jamais la précision dictée)
    "DECISION_PCF": ("decision", "Décision d'un PCF"),
    # L4 (tâche C) : réquisitions de l'autorité (catégorie, quantité, motif ou état au retour choisis dans les listes ;
    # jamais la désignation, le propriétaire, l'arrêté ni la précision dictée)
    "REQUISITION_ENREGISTREE": ("requisition", "Réquisition enregistrée"),
    "REQUISITION_RESTITUEE": ("requisition", "Réquisition restituée"),
    # Signalements du territoire
    "SIGNALEMENT_CONFIRME": ("signalement", "Signalement confirmé par la Protection civile"),
    "MODULES_ALERTES": ("signalement", "Modules d'intervention prévenus"),
    # Interventions du territoire
    "INTERVENTION_LANCEE": ("intervention", "Intervention lancée"),
    "AGENTS_AFFECTES": ("intervention", "Agents affectés à une intervention"),
    "PERIMETRE_SECURITE": ("intervention", "Périmètre de sécurité"),
    "INTERVENTION_CLOTUREE": ("intervention", "Intervention clôturée"),
    "RENFORT_DEMANDE": ("renfort", "Renfort demandé"),
    "RENFORT_VALIDE": ("renfort", "Renfort validé par le PCF et transmis"),
    "RENFORT_REJETE": ("renfort", "Renfort refusé par le PCF"),
    "RENFORT_TRANSMIS_D_OFFICE": ("renfort", "Renfort transmis d'office sans la validation du PCF"),
    "RENFORT_ACCEPTE": ("renfort", "Renfort accepté"),
    "RENFORT_REFUSE": ("renfort", "Renfort refusé"),
    # L4 (tâche A) : agents et moyens demandés par un PCO à son PCF
    "DEMANDE_INTERNE_CREEE": ("renfort", "Agents et moyens demandés au PCF"),
    "DEMANDE_INTERNE_SERVIE": ("renfort", "Agents et moyens envoyés par le PCF"),
    "DEMANDE_INTERNE_REFUSEE": ("renfort", "Demande d'agents et de moyens refusée par le PCF"),
    "DEMANDE_INTERNE_ANNULEE": ("renfort", "Demande d'agents et de moyens annulée : intervention close"),
    "HORS_CONTROLE": ("hors_controle", "Situation déclarée hors de contrôle"),
    "PLAN_DEMANDE_PAR_PCF": ("hors_controle", "Déclenchement du plan demandé par le PCF"),
    "ESCALADE_DEMANDEE_PAR_PCF": ("hors_controle", "Escalade au plan de wilaya demandée par le PCF"),
    # Suite 2, tâche 14 (décision de l'utilisateur du 14/12) : les journaux du suivi en direct (tâche 13)
    "SUIVI_DEBUT": ("suivi", "Suivi en direct commencé"),
    "SUIVI_TRACES_TELECHARGEES": ("suivi", "Traces du suivi téléchargées"),
    "SUIVI_TRACES_SUPPRIMEES": ("suivi", "Traces du suivi supprimées"),
    # Suite 9, tâche 66 : préparation d'un module (état et motif choisis dans la liste) et demandes de la Protection
    # civile (module, action du référentiel, motif ; jamais la précision dictée ni le nom d'un agent)
    "PREPARATION_DECLAREE": ("module", "Préparation d'un module déclarée"),
    "DEMANDE_PC_CREEE": ("demande_pc", "Action demandée par la Protection civile"),
    "DEMANDE_PC_TRANSMISE": ("demande_pc", "Demande transmise au module par le PCF de la Protection civile"),
    "DEMANDE_PC_REFUSEE": ("demande_pc", "Demande non transmise par le PCF de la Protection civile"),
    "DEMANDE_PC_ENGAGEE": ("demande_pc", "Agents engagés par le module pour la demande"),
    "DEMANDE_PC_FAITE": ("demande_pc", "Action demandée faite"),
    "DEMANDE_PC_IMPOSSIBLE": ("demande_pc", "Action demandée impossible"),
    "DEMANDE_PC_ANNULEE": ("demande_pc", "Demande annulée par la Protection civile"),
}
# Reprises par la chronologie du rapport de levée seulement (comme avant l'OC-13) : la demande d'origine, antérieure au
# déclenchement, et les réponses des agents à leur appel (une ligne par agent, trop nombreuses pour la main courante).
ACTIONS_RAPPORT: dict[str, tuple[str, str]] = {
    "DEMANDE_CREEE": ("phase", "Demande de déclenchement"),
    "DEMANDE_RELANCEE": ("phase", "Demande de déclenchement relancée"),
    "DEMANDE_ACCEPTEE": ("phase", "Demande acceptée"),
    "DEMANDE_SATISFAITE": ("phase", "Demande satisfaite"),
    "PARTICIPATION_CONFIRME": ("module", "Agent présent"),
    "PARTICIPATION_INDISPONIBLE": ("module", "Agent indisponible"),
}
TITRES = {code: titre for code, (_, titre) in {**ACTIONS, **ACTIONS_RAPPORT}.items()}
TITRES_POSTES = tuple(code for code, (cat, _) in ACTIONS.items() if cat == "poste")
# Toute action de la main courante doit porter la fonction de son auteur au moment de l'action (journal/fonctions.py).
if not set(TITRES) <= ACTIONS_AVEC_FONCTION:
    raise RuntimeError(f"Actions sans fonction recopiée : {sorted(set(TITRES) - ACTIONS_AVEC_FONCTION)}")
# Rappels et retards : ils visent le PCO de la Protection civile (module 1) du territoire du plan.
_ACTIONS_PC = ("POINT_SITUATION_RAPPEL", "POINT_SITUATION_RETARD")
# Lignes dont la main courante applique les droits de la route d'origine (choix de l'application : la main courante
# ne montre jamais ce que la route elle-même refuse au compte) :
# - évacuations (D28, `EvacuationService.peut_lire`) : propositions, refus et retraits réservés à l'autorité et à la
#   Protection civile du plan ; un autre module ne lit que les évacuations décidées (ou levées) dont il est prévenu ;
_ACTIONS_EVACUATION = tuple(code for code in ACTIONS if code.startswith("EVACUATION_"))
_ACTIONS_EVACUATION_DECIDEE = ("EVACUATION_DECIDEE", "EVACUATION_LEVEE", "EVACUATION_RECUE")
# - comptes rendus en retard et rappels aux PCF (D43, route /comptes-rendus-retard) : autorité et PCF seulement ;
_ACTIONS_RETARD_CR = ("COMPTE_RENDU_RAPPEL", "COMPTES_RENDUS_EN_RETARD")
# - agents sans réponse et relances (D43, route /agents-sans-reponse) : PCO et PCF de leur module seulement.
_ACTIONS_APPELS = ("APPELS_SANS_REPONSE", "APPELS_RELANCES")
# - messages entre PCF (L4, route /messages-pcf) : PCF et autorité ; un PCO ne les lit pas.
_ACTIONS_MESSAGES = ("MESSAGE_PCF",)
# - réquisitions (L4, route /requisitions) : autorité et PCF ; un PCO ne les lit pas.
_ACTIONS_REQUISITIONS = ("REQUISITION_ENREGISTREE", "REQUISITION_RESTITUEE")
# - décisions des PCF (suite, tâche 8, route /decisions-pcf) : un PCO ne lit que celles qui concernent son module ou
#   qui viennent de son PCF.
_ACTIONS_DECISIONS = ("DECISION_PCF",)
# - suivi en direct (suite 2, tâche 14) : les traces (téléchargement, suppression) suivent la route /traces, réservée à
#   l'autorité ; le début du suivi d'un compte suit la carte du suivi : un PCF ou un PCO ne lit que ceux de son module.
ACTIONS_SUIVI = tuple(code for code, (cat, _) in ACTIONS.items() if cat == "suivi")
# - suite 9, tâche 66 : la préparation d'un module (route /preparation : autorité, Protection civile, PCF du module) et
#   les demandes de la Protection civile (route /demandes-pc : un autre module ne lit que celles faites à son module).
_ACTIONS_PREPARATION = ("PREPARATION_DECLAREE",)
_ACTIONS_DEMANDES_PC = tuple(code for code, (cat, _) in ACTIONS.items() if cat == "demande_pc")
_ACTIONS_SUIVI_TRACES = ("SUIVI_TRACES_TELECHARGEES", "SUIVI_TRACES_SUPPRIMEES")

_PHASE_NOM = {"urgence": "phase d'urgence", "evaluation": "phase d'évaluation et de contrôle",
              "rehabilitation": "phase de relèvement"}
_URGENCE_RENFORT = {"immediat": "immédiat", "des_que_possible": "dès que possible"}
_CHIFFRE_LIBELLE = {"deces": "décès", "blesses": "blessé(s)", "disparus": "disparu(s)", "sinistres": "sinistré(s)",
                    "heberges": "hébergé(s)"}


def _initiale(texte: str) -> str:
    return texte[:1].lower() + texte[1:]


def _majuscule(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


def _numeros(valeurs: object) -> str:
    nombres = sorted(int(v) for v in (valeurs or []) if isinstance(v, int) or str(v).isdigit())
    return ", ".join(str(n) for n in nombres)


@dataclass
class Entree:
    """Une ligne de la main courante."""

    id: int
    date: datetime
    action: str  # code interne, jamais affiché
    categorie: str
    titre: str
    libelle: str
    module: Module | None = None
    territoire: Territoire | None = None
    acteur: User | None = None
    details: dict = field(default_factory=dict)

    @property
    def categorie_libelle(self) -> str:
        return CATEGORIES[self.categorie]

    @property
    def fonction(self) -> str:
        """Fonction de l'auteur au moment de l'action (recopiée dans la ligne), sinon sa fonction actuelle."""
        recopiee = self.details.get("fonction")
        if isinstance(recopiee, str) and recopiee:
            return recopiee
        return fonction(self.acteur)


class MainCouranteService:
    def __init__(self, db: Session):
        self.db = db
        self.territoires = TerritoireRepository(db)
        self.modules = ModuleRepository(db)
        self._par_numero: dict[int, Module | None] = {}

    # ------------------------------------------------------------------ lecture (route)

    def lire(
        self, plan_id: int, user: User, categorie: str | None = None, limit: int = 50, offset: int = 0,
        recent_d_abord: bool = False,
    ) -> tuple[Plan, int, list[Entree]]:
        """Page de la main courante : (plan, nombre total de lignes, lignes de la page). Ordre chronologique, ou du
        plus récent au plus ancien."""
        points = PointSituationService(self.db)
        plan = points._plan_lisible(plan_id, user)
        try:
            module_seul = points._lecteur(user, plan)
        except PermissionDeniedError:
            raise PermissionDeniedError(
                "La main courante de ce plan est réservée à l'autorité et aux PCF et PCO des modules mobilisés."
            ) from None
        actions = tuple(code for code, (cat, _) in ACTIONS.items() if categorie is None or cat == categorie)
        stmt = self._requete(plan, actions)
        if module_seul is not None:
            # PCO : les points de situation de son module seulement (même règle que la route des points, D37).
            numero = user.module.numero
            visibles = [
                and_(Journal.action == "POINT_SITUATION", Journal.details["module"].as_integer() == numero),
                # L1 : en relèvement, les rappels et retards visent chaque module (détail « module ») : le PCO lit
                # ceux de son module.
                and_(Journal.action.in_(_ACTIONS_PC), Journal.details["module"].as_integer() == numero),
            ]
            if numero == MODULE_SECOURS:
                # Rappels et retards de la phase d'urgence : ils visent la Protection civile (pas de détail « module »).
                visibles.append(and_(Journal.action.in_(_ACTIONS_PC), Journal.details["module"].as_integer().is_(None)))
            stmt = stmt.where(or_(Journal.action.not_in(("POINT_SITUATION", *_ACTIONS_PC)), *visibles))
        stmt = self._droits_des_routes(stmt, plan, user, module_seul)
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        ordre = (Journal.date.desc(), Journal.id.desc()) if recent_d_abord else (Journal.date, Journal.id)
        lignes = self.db.scalars(stmt.order_by(*ordre).limit(limit).offset(offset))
        return plan, total, [self._entree(plan, ligne) for ligne in lignes]

    def _droits_des_routes(self, stmt: Select, plan: Plan, user: User, module_seul: int | None) -> Select:
        """Retire les lignes que la route d'origine refuserait au compte (voir `_ACTIONS_EVACUATION` et suivantes).
        L'autorité du plan (ou d'un niveau supérieur) lit tout."""
        from app.modules.evacuations.models import DECIDEE, LEVEE, Evacuation
        from app.modules.evacuations.service import EvacuationService

        evacuations = EvacuationService(self.db)
        if evacuations._autorite_lectrice(user, plan):
            return stmt
        if not evacuations._secours_du_plan(user, plan):
            lisibles = [
                e.id for e in self.db.scalars(select(Evacuation).where(Evacuation.plan_id == plan.id))
                if e.etat in (DECIDEE, LEVEE) and evacuations._module_prevenu(user, e)
            ]
            stmt = stmt.where(or_(
                Journal.action.not_in(_ACTIONS_EVACUATION),
                and_(Journal.action.in_(_ACTIONS_EVACUATION_DECIDEE),
                     Journal.details["evacuation"].as_integer().in_(lisibles)),
            ))
        if module_seul is not None:
            # PCO : la route des comptes rendus en retard lui répond 403, celle des messages entre PCF aussi.
            stmt = stmt.where(Journal.action.not_in(_ACTIONS_RETARD_CR + _ACTIONS_MESSAGES + _ACTIONS_REQUISITIONS))
            from app.modules.demandes_pcf.decisions import DecisionPcfService

            decisions = DecisionPcfService(self.db)
            lisibles_d = [d.id for d in decisions.lisibles(plan, user.module.numero)]
            stmt = stmt.where(or_(Journal.action.not_in(_ACTIONS_DECISIONS),
                                  Journal.details["decision"].as_integer().in_(lisibles_d)))
        numero = user.module.numero if user.module is not None else None
        stmt = self._droits_demandes_pc(stmt, plan, user, numero)
        stmt = stmt.where(Journal.action.not_in(_ACTIONS_SUIVI_TRACES))
        stmt = stmt.where(or_(Journal.action != "SUIVI_DEBUT", Journal.details["module"].as_integer() == numero))
        return stmt.where(or_(Journal.action.not_in(_ACTIONS_APPELS), Journal.details["module"].as_integer() == numero))

    def _droits_demandes_pc(self, stmt: Select, plan: Plan, user: User, numero: int | None) -> Select:
        """Suite 9, tâche 66 : hors autorité et Protection civile, la préparation et les demandes de la PC d'un autre
        module ne sont pas montrées (mêmes règles que les routes /preparation et /demandes-pc)."""
        from app.modules.demandes_pc.service import DemandePcService, PreparationService

        demandes = DemandePcService(self.db)
        if demandes.acces.protection_civile(user, plan):
            return stmt
        if not PreparationService(self.db).peut_lire(user, plan):
            stmt = stmt.where(Journal.action.not_in(_ACTIONS_PREPARATION))
        else:
            stmt = stmt.where(or_(Journal.action.not_in(_ACTIONS_PREPARATION),
                                  Journal.details["module"].as_integer() == numero))
        return stmt.where(or_(Journal.action.not_in(_ACTIONS_DEMANDES_PC),
                              Journal.details["module"].as_integer() == numero))

    # ------------------------------------------------------------------ source commune (rapport de levée)

    def entrees(self, plan: Plan, sauf: tuple[str, ...] = (), rapport: bool = False) -> list[Entree]:
        """Toutes les lignes, dans l'ordre chronologique, sauf les actions `sauf`. `rapport` : y ajoute la demande
        d'origine et les réponses des agents, comme la chronologie du rapport de levée l'a toujours fait."""
        codes = {**ACTIONS, **ACTIONS_RAPPORT} if rapport else ACTIONS
        actions = tuple(code for code in codes if code not in sauf)
        stmt = self._requete(plan, actions, rapport=rapport).order_by(Journal.date, Journal.id)
        return [self._entree(plan, ligne) for ligne in self.db.scalars(stmt)]

    def _requete(self, plan: Plan, actions: tuple[str, ...], rapport: bool = False) -> Select:
        self.db.flush()
        from app.modules.plans.perimetre import condition_signalements

        territoire_ids = self.territoires.descendant_ids(plan.territoire)
        signalements = select(Signalement.id).where(Signalement.commune_id.in_(territoire_ids))
        interventions = (
            select(Intervention.id)
            .join(Signalement, Intervention.signalement_id == Signalement.id)
            .where(Signalement.commune_id.in_(territoire_ids))
        )
        # L1 : un autre plan d'un autre type en même temps sur ce territoire : seulement les signalements (et leurs
        # interventions) de ce plan, jamais ceux de l'autre.
        du_plan = condition_signalements(self.db, plan)
        if du_plan is not None:
            signalements = signalements.where(du_plan)
            interventions = interventions.where(du_plan)
        comptes_rendus = select(CompteRenduModule.id).where(CompteRenduModule.plan_id == plan.id)
        # Événements du territoire : seulement pendant le plan (depuis le déclenchement, jusqu'à la levée).
        fenetre = [Journal.date >= plan.declenche_le]
        if plan.leve_le is not None:
            fenetre.append(Journal.date <= plan.leve_le)
        conditions = [
            and_(Journal.objet_type == "plan", Journal.objet_id == plan.id),
            and_(Journal.objet_type == "compte_rendu", Journal.objet_id.in_(comptes_rendus)),
            and_(Journal.objet_type == "signalement", Journal.objet_id.in_(signalements), *fenetre),
            and_(Journal.objet_type == "intervention", Journal.objet_id.in_(interventions), *fenetre),
        ]
        if rapport:
            participations = select(Participation.id).where(Participation.plan_id == plan.id)
            conditions.append(and_(Journal.objet_type == "participation", Journal.objet_id.in_(participations)))
            if plan.demande_origine_id:
                conditions.append(and_(Journal.objet_type == "demande", Journal.objet_id == plan.demande_origine_id))
        return select(Journal).where(or_(*conditions), Journal.action.in_(actions))

    # ------------------------------------------------------------------ mise en phrases

    def _module(self, numero: object) -> Module | None:
        if not isinstance(numero, int):
            return None
        if numero not in self._par_numero:
            self._par_numero[numero] = self.modules.by_numero(numero)
        return self._par_numero[numero]

    @staticmethod
    def _nom_module(module: Module | None, numero: object = None) -> str:
        if module is None:
            return f"module {numero}" if numero is not None else "module"
        return f"module {module.numero} ({module.nom})"

    def _entree(self, plan: Plan, ligne: Journal) -> Entree:
        categorie, titre = ACTIONS.get(ligne.action) or ACTIONS_RAPPORT[ligne.action]
        details = dict(ligne.details or {})
        entree = Entree(
            id=ligne.id, date=ligne.date, action=ligne.action, categorie=categorie, titre=titre, libelle=titre,
            territoire=plan.territoire, acteur=ligne.acteur, details=details,
        )
        if ligne.objet_type == "signalement":
            self._signalement(entree, self.db.get(Signalement, ligne.objet_id))
        elif ligne.objet_type == "intervention":
            self._intervention(entree, self.db.get(Intervention, ligne.objet_id))
        elif ligne.objet_type == "compte_rendu":
            cr = self.db.get(CompteRenduModule, ligne.objet_id)
            if cr is not None:
                entree.module = cr.module
                if ligne.action == "COMPTE_RENDU_RAPPEL":
                    entree.libelle = (f"Rappel n° {details.get('rappel', '?')} au PCF du {self._nom_module(cr.module)} : "
                                      f"compte rendu de la {_PHASE_NOM.get(cr.phase, cr.phase)} non remis après "
                                      f"{details.get('minutes', '?')} min.")
                else:
                    entree.libelle = (f"Compte rendu du {self._nom_module(cr.module)} remis pour la "
                                      f"{_PHASE_NOM.get(cr.phase, cr.phase)}.")
        elif ligne.objet_type == "plan":
            self._plan(entree, plan)
        return entree

    def _plan(self, e: Entree, plan: Plan) -> None:
        d = e.details
        if e.action == "PLAN_DECLENCHE":
            type_ = plan.type_ref.libelle if plan.type_ref else plan.type_code
            e.libelle = (f"Déclenchement du {_initiale(plan.libelle)} ({type_.lower()})"
                         + (", en exercice" if plan.exercice else "")
                         + (f" ; modules mobilisés : {_numeros(d.get('modules'))}." if d.get("modules") else "."))
        elif e.action == "PLAN_PHASE":
            e.libelle = f"Passage en {_PHASE_NOM.get(d.get('vers'), 'phase suivante')}"
            if d.get("liberes"):
                e.libelle += f" ; modules libérés : {_numeros(d['liberes'])}"
            if d.get("mobilises"):
                e.libelle += f" ; modules mobilisés : {_numeros(d['mobilises'])}"
            e.libelle += "."
        elif e.action == "PLAN_LEVE":
            e.libelle = f"Levée du {_initiale(plan.libelle)}."
        elif e.action == "PLAN_GRAVITE":
            from app.modules.plans.models import MOTIFS_GRAVITE

            # Motif choisi dans la liste seulement (jamais la précision dictée).
            motif = MOTIFS_GRAVITE.get(str(d.get("motif_code")), "")
            e.libelle = (f"Gravité du plan : {d.get('vers', '?')}"
                         + (f" ({_initiale(motif)})" if motif else "")
                         + (f" ; un point de situation attendu toutes les {d['delai_point']} min."
                            if isinstance(d.get("delai_point"), int) else "."))
        elif e.action == "PLAN_MODULE_SUPPLEMENTAIRE":
            e.module = self._module(d.get("module"))
            e.libelle = (f"{_majuscule(self._nom_module(e.module, d.get('module')))} mobilisé en plus par l'autorité"
                         + (f", en {_PHASE_NOM[d['phase']]}" if d.get("phase") in _PHASE_NOM else "") + ".")
        elif e.action in ("MODULE_ENGAGE", "MODULE_EN_ATTENTE"):
            from app.modules.plans.models import MOTIFS_ATTENTE, MOTIFS_AUTOMATIQUES, MOTIFS_ENGAGEMENT

            # Motif choisi dans la liste seulement (jamais la précision dictée).
            e.module = self._module(d.get("module"))
            motifs = {**MOTIFS_ENGAGEMENT, **MOTIFS_ATTENTE, **MOTIFS_AUTOMATIQUES}
            motif = motifs.get(str(d.get("motif_code")), "")
            quoi = "engagé sur le terrain" if e.action == "MODULE_ENGAGE" else "remis en attente"
            e.libelle = (f"{_majuscule(self._nom_module(e.module, d.get('module')))} {quoi}"
                         + (f" ({_initiale(motif)})" if motif else "") + ".")
        elif e.action in ("INONDATION_ACTION_FAITE", "INONDATION_ACTION_ANNULEE"):
            # Libellé de la démarche : référentiel du plan inondation de la DPC, pas un texte libre.
            e.module = self._module(d.get("module"))
            etat = "faite" if e.action == "INONDATION_ACTION_FAITE" else "décochée"
            e.libelle = (f"{_majuscule(self._nom_module(e.module, d.get('module')))} : démarche "
                         f"« {d.get('libelle') or d.get('code') or ''} » {etat}.")
        elif e.action == "RELEVE_MESURE":
            from app.modules.releve.referentiel import ETATS, MESURES

            # Libellés du référentiel seulement (jamais la précision dictée).
            e.module = self._module(d.get("module"))
            mesure = MESURES.get(str(d.get("mesure")), {}).get("libelle") or d.get("libelle") or ""
            e.libelle = (f"{_majuscule(self._nom_module(e.module, d.get('module')))} : mesure de relèvement "
                         f"« {mesure} » {ETATS.get(str(d.get('etat')), '')}.")
        elif e.action == "RELEVE_MODULE_DESIGNE":
            from app.modules.releve.referentiel import MESURES

            e.module = self._module(d.get("module"))
            mesure = MESURES.get(str(d.get("mesure")), {}).get("libelle") or d.get("libelle") or ""
            e.libelle = (f"{_majuscule(self._nom_module(e.module, d.get('module')))} chargé par l'autorité de la mesure "
                         f"de relèvement « {mesure} ».")
        elif e.action == "COMPTES_RENDUS_DEMANDES":
            e.libelle = (f"Comptes rendus de la {_PHASE_NOM.get(d.get('phase'), 'phase')} demandés aux PCF des "
                         f"modules {_numeros(d.get('modules'))}.")
        elif e.action == "POINT_SITUATION":
            self._point(e, d)
        elif e.action == "POINT_SITUATION_RAPPEL" and isinstance(d.get("module"), int):
            # L1 : rappel au PCO d'un module en relèvement.
            e.module = self._module(d["module"])
            e.libelle = (f"Rappel au PCO du {self._nom_module(e.module, d['module'])} : aucun point de situation depuis "
                         f"{d.get('minutes', '?')} min (relèvement"
                         + (f", un point attendu toutes les {d['delai']} min)." if isinstance(d.get("delai"), int)
                            else ")."))
        elif e.action == "POINT_SITUATION_RETARD" and isinstance(d.get("module"), int):
            e.module = self._module(d["module"])
            e.libelle = (f"Point de situation du {self._nom_module(e.module, d['module'])} en retard "
                         f"({d.get('minutes', '?')} min sans point, relèvement) : son PCF est prévenu.")
        elif e.action == "POINT_SITUATION_RAPPEL":
            e.module = self._module(1)
            e.libelle = (f"Rappel au PCO de la Protection civile : aucun point de situation depuis "
                         f"{d.get('minutes', '?')} min"
                         + (f" (un point attendu toutes les {d['delai']} min)." if isinstance(d.get("delai"), int)
                            else "."))
        elif e.action == "POINT_SITUATION_RETARD":
            e.module = self._module(1)
            e.libelle = (f"Point de situation de la Protection civile en retard ({d.get('minutes', '?')} min sans "
                         "point) : son PCF est prévenu.")
        elif e.action == "COMPTES_RENDUS_EN_RETARD":
            e.libelle = (f"Comptes rendus en retard des modules {_numeros(d.get('modules'))} : l'autorité du plan "
                         "en reçoit le récapitulatif.")
        elif e.action == "APPELS_SANS_REPONSE":
            e.module = self._module(d.get("module"))
            lieux = d.get("territoires") if isinstance(d.get("territoires"), list) else []
            e.libelle = (f"{d.get('agents', '?')} agent(s) du {self._nom_module(e.module, d.get('module'))} sans "
                         f"réponse à l'appel après {d.get('minutes', '?')} min"
                         + (f" ({', '.join(str(x) for x in lieux)})" if lieux else "")
                         + " : rappel aux agents, leur PCO est prévenu.")
        elif e.action.startswith("EVACUATION_"):
            self._evacuation(e, d)
        elif e.action == "POINT_SUPERIEUR":
            # Destinataire et raison de l'envoi seulement : les chiffres sont dans le point (écran du niveau supérieur).
            qui = "au ministre de l'Intérieur" if d.get("destinataire") == "national" else "au wali"
            pourquoi = {
                "phase": f"passage en {_PHASE_NOM.get(d.get('phase'), 'phase suivante')}",
                "intervalle": "point régulier",
                "manuel": "envoyé par l'autorité du plan",
            }.get(d.get("origine"), "")
            e.libelle = (f"Point de situation envoyé {qui}" + (f" ({pourquoi})" if pourquoi else "")
                         + ("." if d.get("destinataires") else " : aucun compte destinataire, à transmettre par "
                            "l'autorité du plan."))
        elif e.action in TITRES_POSTES:
            self._poste(e, d)
        elif e.action in _ACTIONS_REQUISITIONS:
            from app.modules.requisitions.service import libelle_main_courante

            e.libelle = libelle_main_courante(e.action, d)
        elif e.action in ACTIONS_SUIVI:
            self._suivi(e, d)
        elif e.action in _ACTIONS_PREPARATION + _ACTIONS_DEMANDES_PC:
            from app.modules.demandes_pc.service import libelle_main_courante as libelle_demande_pc

            e.module = self._module(d.get("module"))
            e.libelle = libelle_demande_pc(e.action, d)
        elif e.action == "MESSAGE_PCF":
            from app.modules.demandes_pcf.models import PHRASES_MESSAGE_PCF

            e.module = self._module(d.get("module"))
            phrase = PHRASES_MESSAGE_PCF.get(str(d.get("phrase_code")), "")
            e.libelle = (f"Message du PCF du {self._nom_module(e.module, d.get('module'))} aux PCF du plan"
                         + (f" : « {phrase} »." if phrase else "."))
        elif e.action == "DECISION_PCF":
            from app.modules.demandes_pcf.models import MOTIFS_DECISION_PCF

            e.module = self._module(d.get("module"))
            motif = MOTIFS_DECISION_PCF.get(str(d.get("motif_code")), "")
            concernes = _numeros(d.get("modules"))
            e.libelle = (f"Décision du PCF du {self._nom_module(e.module, d.get('module'))}"
                         + (f" : « {motif} »" if motif else "")
                         + (f" (modules concernés : {concernes})" if concernes else "") + ".")
        elif e.action == "APPELS_RELANCES":
            e.module = self._module(d.get("module"))
            e.libelle = (f"Le PCO du {self._nom_module(e.module, d.get('module'))} relance "
                         f"{d.get('agents', '?')} agent(s) sans réponse à l'appel.")

    def _suivi(self, e: Entree, d: dict) -> None:
        """Suite 2, tâche 14 : suivi en direct ; jamais une position ni un nom de fichier, seulement qui et combien."""
        if e.action == "SUIVI_DEBUT":
            e.module = self._module(d.get("module"))
            qui = {"pco": "du PCO", "pcf": "du PCF", "agent": "d'un agent"}.get(str(d.get("fonction")), "d'un compte")
            module = f" du {self._nom_module(e.module, d.get('module'))}" if d.get("module") is not None else ""
            e.libelle = f"Suivi en direct {qui}{module} commencé (premières positions reçues)."
        elif e.action == "SUIVI_TRACES_TELECHARGEES":
            format_ = str(d.get("format") or "").upper()
            nb = d.get("positions")
            par = " par l'autorité du plan de wilaya qui englobe ce plan" if d.get("par_wali") else ""
            e.libelle = (f"Traces du suivi téléchargées{par}" + (f" ({format_})" if format_ else "")
                         + (f" : {nb} position(s)." if isinstance(nb, int) else "."))
        else:
            nb = d.get("positions")
            e.libelle = ("Traces du suivi supprimées 30 jours après la levée"
                         + (f" ({nb} position(s))." if isinstance(nb, int) else "."))

    def _poste(self, e: Entree, d: dict) -> None:
        """L4 : tente du PCO et poste fixe ; emplacement et motif choisis dans les listes (jamais la précision dictée
        ni les coordonnées)."""
        from app.modules.postes_commandement.models import EMPLACEMENTS_FIXE, EMPLACEMENTS_TENTE, MOTIFS_DEPART
        from app.modules.postes_commandement.service import libelle_motif

        ou = f" ({d['territoire']})" if isinstance(d.get("territoire"), str) else ""
        motif = libelle_motif(d.get("motif_code")) if isinstance(d.get("motif_code"), str) else ""
        if e.action == "TENTE_PCO_INSTALLEE":
            e.module = self._module(1)
            lieu = EMPLACEMENTS_TENTE.get(str(d.get("emplacement")), "")
            e.libelle = (f"Tente du PCO installée par la Protection civile{ou}"
                         + (f" : {_initiale(lieu)}" if lieu else "") + ".")
        elif e.action == "TENTE_PCO_DEPLACEE":
            e.module = self._module(1)
            e.libelle = f"Tente du PCO{ou} déplacée" + (f" ({_initiale(motif)})" if motif else "") + "."
        elif e.action == "TENTE_PCO_FERMEE":
            e.module = self._module(1)
            e.libelle = f"Tente du PCO{ou} fermée" + (f" ({_initiale(motif)})" if motif else "") + "."
        elif e.action in ("PCO_REJOINT_TENTE", "PCO_QUITTE_TENTE"):
            e.module = self._module(d.get("module"))
            tente = f" ({d['tente_territoire']})" if isinstance(d.get("tente_territoire"), str) else ""
            qui = ("Le directeur de la Protection civile" if d.get("directeur")
                   else f"Le PCO du {self._nom_module(e.module, d.get('module'))}")
            if e.action == "PCO_REJOINT_TENTE":
                e.libelle = f"{qui}{ou} rejoint la tente du PCO{tente}."
            else:
                depart = MOTIFS_DEPART.get(str(d.get("motif_code")), "") or motif
                e.libelle = (f"{qui}{ou} quitte la tente du PCO{tente}"
                             + (f" ({_initiale(depart)})" if depart else "") + ".")
        elif e.action == "POSTE_FIXE_POSITION":
            lieu = EMPLACEMENTS_FIXE.get(str(d.get("emplacement")), "")
            if d.get("motif_code") == "declaration":
                e.libelle = "Position du poste fixe (PCF) déclarée" + (f" : {_initiale(lieu)}" if lieu else "") + "."
            else:
                e.libelle = "Le poste fixe (PCF) change de place" + (f" ({_initiale(motif)})" if motif else "") + "."
        elif e.action == "POSTES_FERMES_LEVEE":
            e.libelle = "Postes de commandement (tentes et poste fixe) fermés à la levée du plan."

    def _evacuation(self, e: Entree, d: dict) -> None:
        """Zone (libellé du référentiel ou rayon du cercle), motif et consignes choisis dans les listes, modules
        prévenus : jamais les précisions dictées (texte libre)."""
        from app.modules.evacuations.models import (
            CONSIGNES_EVACUATION, MOTIFS_ANOMALIE, MOTIFS_EVACUATION, MOTIFS_LEVEE_TOUS, MOTIFS_REFUS,
            MOTIFS_TRAITEMENT_ANOMALIE, NATURES_ANOMALIE, Evacuation,
        )
        from app.modules.evacuations.service import lieu

        evacuation = self.db.get(Evacuation, d["evacuation"]) if isinstance(d.get("evacuation"), int) else None
        e.module = self._module(1)
        if evacuation is None:
            return
        e.territoire = evacuation.territoire
        ou = lieu(evacuation)
        motif = MOTIFS_EVACUATION.get(evacuation.motif_code, "")
        if e.action == "EVACUATION_PROPOSEE":
            e.libelle = f"Évacuation proposée par la Protection civile : {ou}, motif « {motif} »."
        elif e.action == "EVACUATION_DECIDEE":
            numeros = _numeros(d.get("modules")) or _numeros(evacuation.modules)
            consignes = [CONSIGNES_EVACUATION[c] for c in evacuation.consignes or [] if c in CONSIGNES_EVACUATION]
            e.module = None
            quand = " au déclenchement du plan" if d.get("au_declenchement") else (
                " (sans proposition)" if d.get("directe") else "")
            e.libelle = (f"Évacuation décidée par l'autorité{quand} : {ou}, "
                         f"motif « {motif} »" + (f" ; consignes : {' ; '.join(consignes)}" if consignes else "")
                         + f" ; modules prévenus : {numeros}.")
        elif e.action == "EVACUATION_REFUSEE":
            e.module = None
            e.libelle = (f"Évacuation refusée par l'autorité : {ou}, motif du refus "
                         f"« {MOTIFS_REFUS.get(str(d.get('motif')), '')} ».")
        elif e.action == "EVACUATION_LEVEE":
            e.module = None
            e.libelle = (f"Évacuation levée : {ou}, motif « {MOTIFS_LEVEE_TOUS.get(str(d.get('motif')), '')} ».")
        elif e.action == "EVACUATION_RETIREE":
            e.libelle = f"Proposition d'évacuation retirée par la Protection civile : {ou}."
        elif e.action == "EVACUATION_RECUE":
            e.module = self._module(d.get("module"))
            e.libelle = (f"{_majuscule(self._nom_module(e.module, d.get('module')))}"
                         + (f" ({d['territoire']})" if isinstance(d.get("territoire"), str) else "")
                         + f" accuse réception de l'évacuation : {ou}.")
        elif e.action == "EVACUATION_NON_FAITE":
            e.module = self._module(1)
            nature = NATURES_ANOMALIE.get(str(d.get("nature")), "Évacuation non faite")
            e.libelle = (f"{nature} signalée par la Protection civile"
                         + (f" ({d['territoire']})" if isinstance(d.get("territoire"), str) else "")
                         + f" : {ou}, motif « {MOTIFS_ANOMALIE.get(str(d.get('motif')), '')} ».")
        elif e.action == "EVACUATION_ANOMALIE_TRAITEE":
            e.module = None
            e.libelle = (f"Anomalie d'évacuation traitée par l'autorité : {ou}, motif "
                         f"« {MOTIFS_TRAITEMENT_ANOMALIE.get(str(d.get('motif')), '')} ».")

    def _point(self, e: Entree, d: dict) -> None:
        """Chiffres du point, moyens engagés et besoins choisis dans les listes (missions prédéfinies) ; jamais les
        précisions dictées ni le texte libre d'un point ancien (« besoins signalés » s'il y en a)."""
        point = self.db.get(PointSituation, d["point"]) if isinstance(d.get("point"), int) else None
        suite = ""
        if point is not None:
            e.module, e.territoire = point.module, point.territoire
            chiffres = {k: getattr(point, k) for k in CHIFFRES}
            lieu = point.territoire.nom
            if point.moyens_lignes:
                suite += f" Moyens engagés : {resume_moyens(point)}."
            if point.besoins_lignes:
                suite += f" Besoins : {resume_besoins(point)}."
            elif point.besoins:
                suite += " Besoins signalés."
        else:
            e.module = self._module(d.get("module"))
            chiffres = {k: int(d.get(k) or 0) for k in CHIFFRES}
            lieu = d.get("territoire")
            numeros = [n for n in d.get("besoins") or [] if isinstance(n, int)] if isinstance(d.get("besoins"), list) else []
            if numeros:
                suite += f" Besoins envers les modules {', '.join(str(n) for n in numeros)}."
        texte = ", ".join(f"{chiffres[k]} {_CHIFFRE_LIBELLE[k]}" for k in CHIFFRES)
        e.libelle = (f"Point de situation du {self._nom_module(e.module, d.get('module'))}"
                     + (f", {lieu}" if lieu else "") + f" : {texte}." + suite)

    def _signalement(self, e: Entree, s: Signalement | None) -> None:
        if s is None:
            return
        d = e.details
        e.territoire = s.commune_ref or e.territoire
        commune = s.commune_ref.nom if s.commune_ref is not None else s.commune
        type_ = CATEGORIES_SIGNALEMENT.get(s.categorie, "événement")
        if e.action == "SIGNALEMENT_CONFIRME":
            e.module = self._module(d.get("module")) or self._module(1)
            gravite = GRAVITES.get(d.get("gravite"))
            e.libelle = (f"Signalement {s.reference} ({type_.lower()}, {commune}) confirmé par la Protection civile"
                         + (f", gravité {gravite.lower()}" if gravite else "")
                         + (f" ; type corrigé : {d['type_corrige'].lower()}" if d.get("type_corrige") else "") + ".")
        elif e.action == "MODULES_ALERTES":
            e.libelle = (f"Signalement {s.reference} ({commune}) : modules prévenus pour l'intervention : "
                         f"{_numeros(d.get('modules')) or 'aucun'}"
                         + (f" ; sans PCO : {_numeros(d['sans_responsable'])}" if d.get("sans_responsable") else "")
                         + ".")
        elif e.action == "PERIMETRE_SECURITE":
            e.module = self._module(1)
            e.libelle = (f"Périmètre de sécurité {'posé' if d.get('premier') else 'modifié'} par la Protection civile "
                         f"autour du signalement {s.reference} ({commune}) : rayon de {d.get('rayon_m', '?')} m"
                         + (", avec une consigne" if d.get("consigne") else "") + ".")

    def _intervention(self, e: Entree, i: Intervention | None) -> None:
        if i is None:
            return
        d = e.details
        signalement = i.signalement
        e.module = i.module
        if signalement is not None and signalement.commune_ref is not None:
            e.territoire = signalement.commune_ref
        lieu = f" ({e.territoire.nom})" if e.territoire is not None else ""
        module = self._nom_module(i.module)
        if e.action == "INTERVENTION_LANCEE":
            agents = len(d.get("agents") or [])
            e.libelle = (f"Intervention {i.reference}{lieu} lancée par le {module}"
                         + (f" sur le signalement {signalement.reference}" if signalement is not None else "")
                         + f", {agents} agent(s) engagé(s).")
        elif e.action == "AGENTS_AFFECTES":
            e.libelle = f"Intervention {i.reference}{lieu} : {len(d.get('agents') or [])} agent(s) de plus."
        elif e.action == "INTERVENTION_CLOTUREE":
            e.libelle = f"Intervention {i.reference}{lieu} du {module} clôturée : situation maîtrisée."
        elif e.action == "RENFORT_DEMANDE":
            e.module = self._module(d.get("module"))
            urgence = _URGENCE_RENFORT.get(d.get("urgence"), "dès que possible")
            e.libelle = (f"Le {module} demande le renfort du {self._nom_module(e.module, d.get('module'))} pour "
                         f"l'intervention {i.reference}{lieu} — {urgence}, {d.get('missions', 0)} mission(s)"
                         + (" ; demande soumise à son PCF." if d.get("etat") == "a_valider" else "."))
        elif e.action in ("RENFORT_VALIDE", "RENFORT_REJETE"):
            from app.modules.interventions.models import MOTIFS_REJET_RENFORT

            e.module = self._module(d.get("module"))
            demande = self._nom_module(e.module, d.get("module"))
            if e.action == "RENFORT_VALIDE":
                e.libelle = (f"Le PCF du {module} valide le renfort du {demande} pour l'intervention {i.reference}{lieu} :"
                             " la demande est transmise au module.")
            else:
                motif = MOTIFS_REJET_RENFORT.get(str(d.get("motif_code")), "")
                e.libelle = (f"Le PCF du {module} refuse de transmettre le renfort du {demande} pour l'intervention "
                             f"{i.reference}{lieu}" + (f" ({_initiale(motif)})" if motif else "") + ".")
        elif e.action == "RENFORT_TRANSMIS_D_OFFICE":
            e.module = self._module(d.get("module"))
            demande = self._nom_module(e.module, d.get("module"))
            cause = (f"son PCF n'a pas répondu malgré {d.get('relances', 0)} relance(s)"
                     if d.get("validation") == "sans_reponse" else "aucun PCF n'est joignable")
            e.libelle = (f"Le renfort du {demande} demandé par le {module} pour l'intervention {i.reference}{lieu} est "
                         f"transmis d'office au module : {cause}.")
        elif e.action in ("RENFORT_ACCEPTE", "RENFORT_REFUSE"):
            appui = self.db.get(DemandeAppui, d["renfort"]) if isinstance(d.get("renfort"), int) else None
            if appui is not None:
                e.module = appui.module_sollicite
            sollicite = self._nom_module(e.module) if appui is not None else "module sollicité"
            # L4 : décidé par le PCF du module demandé (« par » = pcf).
            qui = f"Le PCF du {sollicite}" if d.get("par") == "pcf" else f"Le {sollicite}"
            if e.action == "RENFORT_ACCEPTE":
                agents = d.get("agents")
                moyens = d.get("moyens") if isinstance(d.get("moyens"), int) else 0
                e.libelle = (f"{qui} accepte le renfort demandé pour l'intervention {i.reference}{lieu}"
                             + (f" : {agents} agent(s)" if isinstance(agents, int) else "")
                             + (f" et {moyens} moyen(s)" if moyens else "")
                             + (" envoyé(s)." if isinstance(agents, int) or moyens else "."))
            else:
                from app.modules.demandes_pcf.models import MOTIFS_REFUS_PCF

                motif = MOTIFS_REFUS_PCF.get(str(d.get("motif_code")), "") if d.get("par") == "pcf" else ""
                e.libelle = (f"{qui} refuse le renfort demandé pour l'intervention {i.reference}{lieu}"
                             + (f" ({_initiale(motif)})" if motif else "") + ".")
        elif e.action == "DEMANDE_INTERNE_ANNULEE":
            e.libelle = (f"La demande d'agents et de moyens du PCO du {module} pour l'intervention {i.reference}{lieu} "
                         "est annulée : l'intervention est close.")
        elif e.action in ("DEMANDE_INTERNE_CREEE", "DEMANDE_INTERNE_SERVIE", "DEMANDE_INTERNE_REFUSEE"):
            from app.modules.demandes_pcf.models import MOTIFS_DEMANDE_INTERNE, MOTIFS_REFUS_PCF

            moyens = d.get("moyens") if isinstance(d.get("moyens"), int) else 0
            if e.action == "DEMANDE_INTERNE_CREEE":
                motif = MOTIFS_DEMANDE_INTERNE.get(str(d.get("motif_code")), "")
                e.libelle = (f"Le PCO du {module} demande à son PCF {d.get('agents', 0)} agent(s)"
                             + (f" et {moyens} moyen(s)" if moyens else "")
                             + f" pour l'intervention {i.reference}{lieu}" + (f" ({_initiale(motif)})" if motif else "")
                             + ".")
            elif e.action == "DEMANDE_INTERNE_SERVIE":
                agents = len(d.get("agents") or []) if isinstance(d.get("agents"), list) else 0
                e.libelle = (f"Le PCF du {module} envoie {agents} agent(s)" + (f" et {moyens} moyen(s)" if moyens else "")
                             + f" pour l'intervention {i.reference}{lieu}.")
            else:
                motif = MOTIFS_REFUS_PCF.get(str(d.get("motif_code")), "")
                e.libelle = (f"Le PCF du {module} refuse la demande d'agents et de moyens de l'intervention "
                             f"{i.reference}{lieu}" + (f" ({_initiale(motif)})" if motif else "") + ".")
        elif e.action == "HORS_CONTROLE":
            # Ne dire « prévenu » que si le journal le montre : `pcf` = comptes prévenus, `demande` = demande de
            # déclenchement créée à défaut de PCF. Une ligne sans ces renseignements n'affirme rien.
            e.libelle = f"Intervention {i.reference}{lieu} du {module} déclarée hors de contrôle par son PCO"
            pcf = d.get("pcf")
            if isinstance(pcf, list) and pcf:
                e.libelle += " ; le PCF est prévenu." if len(pcf) == 1 else f" ; {len(pcf)} PCF sont prévenus."
            elif isinstance(pcf, list):
                e.libelle += (" ; aucun PCF n'a pu être prévenu : la demande de déclenchement est transmise au "
                              "président de l'APC." if d.get("demande") else " ; aucun PCF n'a pu être prévenu.")
            else:
                e.libelle += "."
        elif e.action == "PLAN_DEMANDE_PAR_PCF":
            e.libelle = (f"Le PCF du {module} demande à l'autorité le déclenchement du plan "
                         f"(intervention {i.reference}{lieu}).")
        elif e.action == "ESCALADE_DEMANDEE_PAR_PCF":
            e.libelle = (f"Le PCF du {module} demande à l'autorité l'escalade au plan de wilaya "
                         f"(intervention {i.reference}{lieu}).")


__all__ = ["ACTIONS", "ACTIONS_RAPPORT", "CATEGORIES", "TITRES", "Entree", "MainCouranteService", "fonction"]
