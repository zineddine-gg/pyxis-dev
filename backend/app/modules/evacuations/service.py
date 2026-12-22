"""Décisions d'évacuation enregistrées et transmises aux modules (OC-12 C2, D28, BF42, RG-O44).

AUCUN TEXTE ne dit qui décide une évacuation (voir models.py) : le circuit ci-dessous est un CHOIX DE L'APPLICATION,
le point à confirmer n° 3 de l'OC-12 (« le directeur du PCF, P/APC ou wali, sur proposition du PCO de la Protection
civile »), soumis à l'approbation du Product Owner.

Droits, contrôlés ici (rôle et territoire) :
- proposer : le PCO de la Protection civile (module 1) du territoire du plan, ou d'une commune d'un plan de wilaya,
  tant que le plan est déclenché ; il peut retirer sa proposition tant qu'elle n'est pas décidée ;
- décider, refuser, lever : l'autorité du plan (président de l'APC pour un plan communal, wali pour un plan de wilaya),
  celle qui gère le plan (`PlanService.peut_gerer`), et (suite 3) le wali sur un plan communal rattaché à son plan
  de wilaya du même type, le président de l'APC en étant prévenu. Elle peut aussi décider directement, sans
  proposition (choix de l'application : l'autorité dirige les secours, décret 19-59, art. 29 et 36) ;
- lire : l'autorité du territoire du plan ou d'un niveau supérieur, les PCO et PCF de la Protection civile concernés
  par le plan (toutes les évacuations, propositions comprises) ; les PCO et PCF d'un module prévenu, sur un territoire
  prévenu, ne lisent que les évacuations décidées (en cours ou levées) qui le concernent ;
- accuser réception : un PCO ou PCF d'un module prévenu, sur un territoire prévenu, d'une évacuation en cours.

Zone : une zone du référentiel (zones_risque, D15/D29) qui concerne le territoire du plan, ou un cercle tracé sur la
carte (centre et rayon). Aucune donnée inventée : il n'existe pas de table des quartiers.

Transmission : PCO et PCF de TOUS les modules mobilisés sur le plan (suite 11, tâche 84, règle du chef de projet du
19/12 : les modules ne se choisissent jamais ; ils sont fixés par le type de catastrophe au déclenchement, lot 0),
sur les territoires prévenus : celui du plan, celui de la zone évacuée et, pour une zone du référentiel, les communes
qu'elle concerne dans le territoire du plan. Seulement le territoire du plan : pas les communes voisines. Chaque étape
est notifiée, journalisée (objet « plan », donc reprise par la main courante et la chronologie du rapport de levée) et
porte le marqueur d'exercice du plan.

Habitants (audit du 22/12, BV-03 ; décret 19-59, art. 16 : « protection des personnes », « communication de crise » ;
l'annonce par l'application, ses destinataires et ses mots sont un choix de l'application) : la décision (au
déclenchement ou pendant le plan) et la fin d'une évacuation (levée seule ou avec le plan) sont annoncées aux citoyens
des communes concernées (`citoyens_concernes`, même logique que l'interdiction d'accès) : lieu à quitter, numéros des
secours, consignes choisies, site d'accueil déjà ouvert pour le plan. Message à part de celui du déclenchement. Jamais
en exercice ; jamais de motif, de précision dictée, de module ni de personne. Doublé d'un SMS si la passerelle est
activée et l'événement EVACUATION_CITOYENS ajouté à SMS_GATE_EVENEMENTS. La carte publique (`evacuations_publiques`)
montre les évacuations en cours. Les autorités des communes dont les habitants sont prévenus le sont aussi
(`_prevenir_communes`), même si le plan est celui d'une autre commune.

L3 (11/12, Jira EQ02-452), décision de l'utilisateur :
- ce n'est plus la Protection civile qui propose l'évacuation : la proposition par le PCO est RETIRÉE (route et bouton ;
  `creer` et `options` refusent tout compte qui n'est pas l'autorité du plan). Les anciennes propositions restent
  lisibles, et l'autorité les décide, les refuse ou les laisse retirer comme avant ;
- pour les types de `TYPES_EVACUATION_DECLENCHEMENT` (C1, C2, C4, C5, C6, C9), l'autorité saisit la zone dans le
  formulaire de déclenchement : l'évacuation est créée décidée (en cours) dans la même transaction que le plan
  (`decider_au_declenchement`) et transmise aux modules comme une décision directe ;
- la Protection civile (PCO ou PCF concernés par le plan) signale « évacuation non faite » ou « pas commencée » sur
  une évacuation en cours (motif prédéfini, précision dictée, position facultative) : c'est une ANOMALIE, notifiée aux
  autorités (`autorites_crise`), journalisée (main courante, rapport de levée), que l'autorité marque « traitée » avec
  un motif prédéfini. Aucune détection par l'IA (pôle IA, EQ02-459).
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.evacuations.models import (
    CONSIGNES_CITOYEN,
    CONSIGNES_EVACUATION,
    DECIDEE,
    LEVEE,
    LEVEE_AVEC_PLAN,
    MODULE_SECOURS,
    MOTIFS_EVACUATION,
    MOTIFS_LEVEE,
    MOTIFS_LEVEE_TOUS,
    MOTIFS_ANOMALIE,
    MOTIFS_REFUS,
    MOTIFS_TRAITEMENT_ANOMALIE,
    NATURES_ANOMALIE,
    ORIGINES_ZONE,
    PRECISION_MAX,
    PROPOSEE,
    RAISON_ZONE_MAX,
    RAYON_MAX,
    RAYON_MIN,
    REFUSEE,
    RETIREE,
    TYPES_EVACUATION_DECLENCHEMENT,
    AccuseEvacuation,
    AnomalieEvacuation,
    Evacuation,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import (
    au_nom_de_plan, autorites_crise, conduit_crise, conduit_plan, delegation_de, informer_decision,
)
from app.modules.plans.models import Plan
from app.modules.plans.repository import PlanRepository
from app.modules.risques.models import ETAT_INTERDITE, ZoneRisque
from app.modules.risques.service import distance_km
from app.modules.risques.surveillance import SurveillanceZoneService
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

ROLES_MODULE_LECTEURS = {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
_SEULE_AUTORITE = (
    "Seule l'autorité du plan (président de l'APC ou wali) ou son représentant décide une évacuation : la Protection "
    "civile ne la propose plus, elle signale une évacuation non faite."
)
LIMITE_LISTE = 200


def _now() -> datetime:
    return datetime.now(UTC)


def _initiale(texte: str) -> str:
    return texte[:1].lower() + texte[1:]


def _extrait(texte: str, n: int = 160) -> str:
    texte = " ".join(texte.split())
    return texte if len(texte) <= n else texte[: n - 1].rstrip() + "…"


def _precision(code: str, precision: str | None, libelles: dict[str, str], quoi: str) -> str:
    """Motif prédéfini connu ; précision dictée facultative, obligatoire (3 caractères) pour « autre »."""
    if code not in libelles:
        raise BusinessRuleError(f"{quoi} inconnu : choisissez-le dans la liste.")
    texte = (precision or "").strip()
    if len(texte) > PRECISION_MAX:
        raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
    if code == "autre" and len(texte) < 3:
        raise BusinessRuleError(f"{quoi} « Autre » : précisez-le.")
    return texte


def texte_motif(code: str | None, precision: str | None, libelles: dict[str, str]) -> str:
    libelle = libelles.get(code or "", code or "")
    precision = (precision or "").strip()
    if code == "autre" and precision:
        return _extrait(precision)
    return f"{libelle} ({_extrait(precision)})" if precision else libelle


def texte_consignes(codes: list[str] | None) -> str:
    return " ; ".join(CONSIGNES_EVACUATION.get(c, c) for c in codes or [])


def _cercle(evacuation: Evacuation) -> tuple[float, float, int] | None:
    """Centre et rayon de l'évacuation, si elle est tracée."""
    if evacuation.latitude is None or evacuation.longitude is None or not evacuation.rayon_m:
        return None
    return evacuation.latitude, evacuation.longitude, evacuation.rayon_m


def lieu(evacuation: Evacuation) -> str:
    """« zone « Oued Soummam — rive gauche » (El Kseur) » ou « cercle de 500 m (El Kseur) » : aucun texte libre."""
    if evacuation.zone_id is not None or (evacuation.rayon_m is None and evacuation.zone_libelle):
        return f"zone « {evacuation.zone_libelle} » ({evacuation.territoire.nom})"
    return f"cercle de {evacuation.rayon_m} m ({evacuation.territoire.nom})"


def consignes_citoyen(codes: list[str] | None) -> list[str]:
    """Consignes choisies par l'autorité, dites aux habitants (celles des services sont reformulées)."""
    return [CONSIGNES_CITOYEN[c] for c in codes or [] if c in CONSIGNES_CITOYEN]


class EvacuationService:
    def __init__(self, db: Session):
        self.db = db
        self.plans = PlanRepository(db)
        self.users = UserRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)
        self._surveillance: SurveillanceZoneService | None = None
        self._descendants: dict[int, set[int]] = {}

    @property
    def surveillance(self) -> SurveillanceZoneService:
        if self._surveillance is None:
            self._surveillance = SurveillanceZoneService(self.db)
        return self._surveillance

    # ------------------------------------------------------------------ territoires

    def _descendants_de(self, territoire: Territoire) -> set[int]:
        if territoire.id not in self._descendants:
            self._descendants[territoire.id] = self.territoires.descendant_ids(territoire)
        return self._descendants[territoire.id]

    def _territoires_module(self, plan: Plan) -> set[int]:
        """Comptes de module concernés par le plan : la commune et sa wilaya, ou la wilaya et ses communes."""
        territoire = plan.territoire
        if plan.niveau == "commune":
            return {territoire.id} | ({territoire.parent_id} if territoire.parent_id else set())
        return self._descendants_de(territoire)

    def territoires_prevenus(self, evacuation: Evacuation) -> set[int]:
        """Celui du plan, celui de la zone évacuée et, pour une zone du référentiel, les communes qu'elle concerne dans
        le territoire du plan (jamais les communes voisines d'un plan communal)."""
        plan = evacuation.plan
        ids = {plan.territoire_id, evacuation.territoire_id}
        if evacuation.zone is not None:
            ids |= self.surveillance.communes_de_la_zone(evacuation.zone) & self._descendants_de(plan.territoire)
        return ids

    # ------------------------------------------------------------------ droits

    def _plan(self, plan_id: int) -> Plan:
        plan = self.plans.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        return plan

    def _plan_lisible(self, plan_id: int, user: User) -> Plan:
        plan = self._plan(plan_id)
        if user.role_code != RoleCode.MINISTRE and plan.territoire_id not in territoires_concernes(self.db, user):
            raise NotFoundError("Plan introuvable.")
        return plan

    def _autorite_lectrice(self, user: User, plan: Plan) -> bool:
        return any(conduit_crise(user, t, self.db) for t in [plan.territoire, *self.territoires.ancestors(plan.territoire)])

    @staticmethod
    def _numero(user: User) -> int | None:
        return user.module.numero if user.module is not None else None

    def _secours_du_plan(self, user: User, plan: Plan) -> bool:
        """PCO ou PCF de la Protection civile dont le territoire est concerné par le plan."""
        return (
            user.role_code in ROLES_MODULE_LECTEURS
            and self._numero(user) == MODULE_SECOURS
            and user.territoire_id in self._territoires_module(plan)
        )

    def _module_prevenu(self, user: User, evacuation: Evacuation) -> bool:
        return (
            user.role_code in ROLES_MODULE_LECTEURS
            and self._numero(user) in set(evacuation.modules or [])
            and user.territoire_id in self.territoires_prevenus(evacuation)
        )

    def peut_lire(self, user: User, evacuation: Evacuation) -> bool:
        plan = evacuation.plan
        if self._autorite_lectrice(user, plan) or self._secours_du_plan(user, plan):
            return True
        return evacuation.etat in (DECIDEE, LEVEE) and self._module_prevenu(user, evacuation)

    def peut_lire_anomalies(self, user: User, plan: Plan) -> bool:
        """L3 (relecture du 12/12) : les anomalies « évacuation non faite » (précision dictée, position) sont réservées à
        l'autorité du plan (ou d'un niveau supérieur) et à la Protection civile concernée, comme dans la main courante
        (`main_courante._droits_des_routes`). Les autres modules prévenus de l'évacuation ne les voient pas, ni les
        agents (même de la Protection civile) : décision de l'utilisateur du 14/12 (suite 2, tâche 14)."""
        return self._autorite_lectrice(user, plan) or self._secours_du_plan(user, plan)

    def peut_proposer(self, user: User, plan: Plan) -> bool:
        """L3 : la proposition par le PCO de la Protection civile est retirée ; plus personne ne propose."""
        return False

    def peut_signaler(self, user: User, evacuation: Evacuation) -> bool:
        """L3 : PCO ou PCF de la Protection civile concernés par le plan, sur une évacuation en cours."""
        return evacuation.etat == DECIDEE and evacuation.plan.actif and self._secours_du_plan(user, evacuation.plan)

    def peut_traiter(self, user: User, anomalie: AnomalieEvacuation) -> bool:
        """L3 : l'autorité du plan (ou son représentant en cours) marque une anomalie ouverte « traitée ». Suite 3 : le
        wali aussi, sur un plan communal rattaché à son plan de wilaya."""
        return anomalie.ouverte and anomalie.plan.actif and conduit_plan(user, anomalie.plan, self.db)

    @staticmethod
    def peut_decider(user: User, plan: Plan) -> bool:
        """L'autorité du plan (président de l'APC ou wali), celle qui le gère, ou son représentant en cours (L2) ; suite 3 :
        aussi l'autorité du plan qui l'englobe (wali pour un plan communal rattaché)."""
        return plan.actif and conduit_plan(user, plan)

    def peut_accuser(self, user: User, evacuation: Evacuation) -> bool:
        """Module prévenu, évacuation en cours, pas encore accusée par son module sur son territoire."""
        return (
            evacuation.etat == DECIDEE and evacuation.plan.actif and self._module_prevenu(user, evacuation)
            and self.accuse_de(user, evacuation) is None
        )

    def accuse_de(self, user: User, evacuation: Evacuation) -> AccuseEvacuation | None:
        return next(
            (a for a in evacuation.accuses if a.module_id == user.module_id and a.territoire_id == user.territoire_id),
            None,
        )

    def _lisible(self, evacuation_id: int, user: User) -> Evacuation:
        evacuation = self.db.get(Evacuation, evacuation_id)
        if evacuation is None:
            raise NotFoundError("Évacuation introuvable.")
        if user.role_code != RoleCode.MINISTRE and evacuation.plan.territoire_id not in territoires_concernes(self.db, user):
            raise NotFoundError("Évacuation introuvable.")
        if not self.peut_lire(user, evacuation):
            raise PermissionDeniedError(
                "Cette évacuation est réservée à l'autorité du plan, à la Protection civile et aux modules prévenus."
            )
        return evacuation

    # ------------------------------------------------------------------ listes du formulaire

    def modules_mobilises(self, plan: Plan) -> set[int]:
        """Numéros des modules mobilisés (non libérés) sur le plan. Lus en base pour un plan enregistré : au
        déclenchement (L3), la relation `plan.modules` peut avoir été chargée avant la mobilisation."""
        if getattr(plan, "id", None) is None:  # formulaire du déclenchement : plan pas encore créé
            return {mm.module.numero for mm in plan.modules if mm.libere_le is None}
        return {mm.module.numero for mm in self.plans.active_modules(plan.id)}

    def modules_prevenus(self, plan: Plan) -> list[int]:
        """Suite 11, tâche 84 (règle du chef de projet du 19/12) : les modules ne se choisissent jamais. Une évacuation
        prévient d'office TOUS les modules mobilisés (non libérés) sur le plan, fixés par le type de catastrophe au
        déclenchement (lot 0). Plus de liste « par défaut » (1, 2, 3, 7, 12)."""
        return sorted(self.modules_mobilises(plan))

    def _zone_concerne(self, zone: ZoneRisque, plan: Plan) -> bool:
        """Zone en service, du territoire du plan (ou d'une de ses communes), ou qui concerne la commune du plan
        (zone d'une commune voisine qui la cite, zone de wilaya qui la couvre)."""
        if not zone.actif:
            return False
        if zone.territoire_id in self._descendants_de(plan.territoire):
            return True
        return plan.territoire_id in self.surveillance.communes_de_la_zone(zone)

    def zones_possibles(self, plan: Plan) -> list[ZoneRisque]:
        candidats = self._descendants_de(plan.territoire) | {t.id for t in self.territoires.ancestors(plan.territoire)}
        if plan.niveau == "commune" and plan.territoire.parent_id:
            # Zones des communes voisines de la même wilaya qui citent la commune du plan.
            candidats |= {c.id for c in self.territoires.list("commune", parent_id=plan.territoire.parent_id)}
        zones = self.db.scalars(
            select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.territoire_id.in_(candidats))
            .order_by(ZoneRisque.libelle)
        )
        return [z for z in zones if self._zone_concerne(z, plan)]

    def communes_du_plan(self, plan: Plan) -> list[Territoire]:
        if plan.niveau == "commune":
            return [plan.territoire]
        return self.territoires.list("commune", parent_id=plan.territoire_id)

    def options(self, plan_id: int, user: User) -> dict:
        """Listes du formulaire de décision, pour l'autorité du plan (L3 : la Protection civile ne propose plus)."""
        plan = self._plan_lisible(plan_id, user)
        if not plan.actif:
            raise ConflictError("Ce plan est levé : plus aucune évacuation ne peut y être décidée.")
        if not self.peut_decider(user, plan):
            raise PermissionDeniedError(_SEULE_AUTORITE)
        return {"plan": plan, "role": "decider", **self.listes(plan)}

    def listes(self, plan: Plan) -> dict:
        """Modules, zones et communes proposés pour une évacuation de ce plan (aussi au déclenchement, L3)."""
        actifs = self.modules_mobilises(plan)
        return {
            # Suite 11, tâche 84 : liste en lecture seule (« Seront prévenus ») ; tous les modules mobilisés le sont.
            "modules": [
                {"numero": m.numero, "nom": m.nom, "nom_arabe": m.nom_arabe or "", "mobilise": True,
                 "par_defaut": True, "obligatoire": True}
                for m in sorted(self.modules.list(), key=lambda m: m.numero)
                if m.numero in actifs
            ],
            "zones": self.zones_possibles(plan),
            "communes": self.communes_du_plan(plan),
        }

    def options_declenchement(self, user: User, type_code: str) -> dict:
        """L3 : listes du formulaire de déclenchement (avant que le plan existe) pour le territoire de l'autorité et le
        type choisi. Les modules « mobilisés » sont ceux que le déclenchement mobilisera (phase d'urgence du type)."""
        territoire = user.territoire
        if territoire is None or not conduit_crise(user, territoire, self.db):
            raise PermissionDeniedError("Vous n'êtes pas l'autorité de ce territoire.")
        type_ = self.modules.get_type(type_code or "")
        if type_ is None:
            raise NotFoundError("Type de catastrophe inconnu.")
        brouillon = SimpleNamespace(
            id=None, territoire=territoire, territoire_id=territoire.id, niveau=territoire.type, actif=True,
            modules=[SimpleNamespace(module=m, libere_le=None) for m in self.modules.modules_for(type_.code, "urgence")],
        )
        return {
            "territoire": territoire, "type": type_,
            "au_declenchement": type_.code in TYPES_EVACUATION_DECLENCHEMENT,
            **self.listes(brouillon),
        }

    # ------------------------------------------------------------------ validation

    def _modules(self, numeros: list[int] | None, plan: Plan) -> list[int]:
        """Suite 11, tâche 84 : modules prévenus = tous les modules mobilisés du plan. Une liste envoyée est refusée
        (422) : l'autorité ne choisit pas les modules."""
        if numeros:
            raise BusinessRuleError(
                "Les modules ne se choisissent pas : tous les modules mobilisés sur le plan sont prévenus.",
                message_ar="المقاييس لا تُختار: كل المقاييس المجندة في المخطط تُبلَّغ.",
            )
        prevenus = self.modules_prevenus(plan)
        if not prevenus:
            raise BusinessRuleError(
                "Aucun module n'est mobilisé sur ce plan : l'évacuation ne peut être transmise à personne.",
                message_ar="لا يوجد مقياس مجند في هذا المخطط: لا يمكن إبلاغ الإخلاء لأحد.",
            )
        return prevenus

    def _consignes(self, codes: list[str] | None) -> list[str]:
        codes = list(dict.fromkeys(codes or []))
        if any(c not in CONSIGNES_EVACUATION for c in codes):
            raise BusinessRuleError("Consigne inconnue : choisissez-la dans la liste.")
        return codes

    def _origine_zone(self, donnees: dict, plan: Plan) -> tuple[str, str]:
        """Suite 10, tâche 70 : origine de la zone et raison de la proposition. Pendant un exercice, l'IA d'aide est
        muette (lot 1) : une zone « proposée par l'IA » y est refusée. Sans proposition, pas de raison gardée."""
        origine = str(donnees.get("zone_origine") or "")
        if origine and origine not in ORIGINES_ZONE:
            raise BusinessRuleError("Origine de la zone inconnue.")
        if plan.exercice and origine.startswith("ia_"):
            raise BusinessRuleError("Exercice : la proposition de zone par l'IA est coupée ; tracez la zone vous-même.")
        raison = (donnees.get("zone_raison") or "").strip() if origine and origine != "manuelle" else ""
        if len(raison) > RAISON_ZONE_MAX:
            raise BusinessRuleError(f"La raison de la proposition ne doit pas dépasser {RAISON_ZONE_MAX} caractères.")
        return origine, raison

    def _texte(self, valeur: str | None) -> str:
        texte = (valeur or "").strip()
        if len(texte) > PRECISION_MAX:
            raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
        return texte

    def _emprise(self, plan: Plan, donnees: dict) -> dict:
        """Zone du référentiel OU cercle (centre et rayon), et le territoire évacué."""
        zone_id = donnees.get("zone_id")
        lat, lng, rayon = donnees.get("latitude"), donnees.get("longitude"), donnees.get("rayon_m")
        cercle = lat is not None or lng is not None or rayon is not None
        if (zone_id is None) == (not cercle):
            raise BusinessRuleError("Choisissez une zone du référentiel OU tracez un cercle sur la carte (pas les deux).")
        communes = {t.id: t for t in self.communes_du_plan(plan)}
        commune_id = donnees.get("commune_id")
        if commune_id is not None and plan.niveau == "commune" and commune_id != plan.territoire_id:
            raise BusinessRuleError("La commune évacuée est celle du plan.")
        if commune_id is not None and plan.niveau != "commune" and commune_id not in communes:
            raise BusinessRuleError("Cette commune n'est pas dans le territoire du plan.")
        if zone_id is not None:
            zone = self.db.get(ZoneRisque, int(zone_id))
            if zone is None or not self._zone_concerne(zone, plan):
                raise BusinessRuleError("Cette zone n'est pas une zone en service du territoire du plan.")
            if plan.niveau == "commune":
                territoire_id = plan.territoire_id
            elif zone.territoire.type == "commune":
                # Zone d'une commune : c'est elle qui est évacuée ; une autre commune choisie est une erreur (ses
                # modules seraient prévenus à la place de ceux de la commune réellement évacuée).
                if commune_id is not None and commune_id != zone.territoire_id:
                    raise BusinessRuleError(
                        f"Cette zone est dans la commune de {zone.territoire.nom} : choisissez cette commune."
                    )
                territoire_id = zone.territoire_id
            elif commune_id is not None:
                # Zone de wilaya : la commune choisie doit être l'une de celles que la zone concerne.
                if commune_id not in self.surveillance.communes_de_la_zone(zone):
                    raise BusinessRuleError("Cette commune n'est pas concernée par la zone choisie.")
                territoire_id = commune_id
            else:
                territoire_id = zone.territoire_id
            a_emprise = zone.rayon_m is not None and zone.latitude is not None and zone.longitude is not None
            return {
                "zone_id": zone.id, "zone_libelle": zone.libelle[:150], "territoire_id": territoire_id,
                "latitude": zone.latitude if a_emprise else None, "longitude": zone.longitude if a_emprise else None,
                "rayon_m": zone.rayon_m if a_emprise else None,
            }
        if lat is None or lng is None or rayon is None:
            raise BusinessRuleError("Cercle incomplet : cliquez le centre sur la carte et choisissez un rayon.")
        if not (-90 <= float(lat) <= 90 and -180 <= float(lng) <= 180):
            raise BusinessRuleError("Position du centre invalide.")
        if not RAYON_MIN <= int(rayon) <= RAYON_MAX:
            raise BusinessRuleError(f"Le rayon doit être compris entre {RAYON_MIN} et {RAYON_MAX} m.")
        if plan.niveau == "commune":
            territoire_id = plan.territoire_id
        elif commune_id is not None:
            territoire_id = commune_id
        else:
            # Plan de wilaya sans commune choisie : celle dont le centre est le plus proche du centre du cercle.
            situees = [c for c in communes.values() if c.latitude is not None and c.longitude is not None]
            if not situees:
                raise BusinessRuleError("Choisissez la commune évacuée.")
            territoire_id = min(situees, key=lambda c: distance_km(float(lat), float(lng), c.latitude, c.longitude)).id
        return {
            "zone_id": None, "zone_libelle": "", "territoire_id": territoire_id,
            "latitude": float(lat), "longitude": float(lng), "rayon_m": int(rayon),
        }

    # ------------------------------------------------------------------ destinataires

    def _comptes_modules(self, evacuation: Evacuation, numeros: list[int] | None = None) -> list[User]:
        numeros = numeros if numeros is not None else list(evacuation.modules or [])
        ids = {m.id for m in self.modules.list() if m.numero in set(numeros)}
        if not ids:
            return []
        return self.users.active(ROLES_MODULE_LECTEURS, ids, self.territoires_prevenus(evacuation))

    def _pco_secours(self, plan: Plan) -> list[User]:
        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is None:
            return []
        return self.users.active({RoleCode.RESPONSABLE_MODULE}, {secours.id}, {plan.territoire_id})

    def _message_decision(self, evacuation: Evacuation) -> str:
        plan = evacuation.plan
        consignes = texte_consignes(evacuation.consignes)
        return (
            f"Évacuation décidée par l'autorité — {_initiale(plan.libelle)} : {lieu(evacuation)}. "
            f"Motif : {texte_motif(evacuation.motif_code, evacuation.precision, MOTIFS_EVACUATION)}."
            + (f" Consignes : {consignes}." if consignes else "")
            + (f" {_extrait(evacuation.consigne_precision)}" if evacuation.consigne_precision else "")
            + f" Modules prévenus : {', '.join(str(n) for n in evacuation.modules)}. Accusez réception."
        )

    def _transmettre(self, evacuation: Evacuation, auteur: User) -> list[User]:
        """Décision transmise aux PCO et PCF des modules prévenus, sur les territoires prévenus, et au PCO qui l'a
        proposée."""
        dest = self._comptes_modules(evacuation)
        if evacuation.proposee_par is not None:
            dest.append(evacuation.proposee_par)
        dest = [u for u in dest if u.id != auteur.id]
        notifier(self.db, dest, Evenement.EVACUATION_DECIDEE, self._message_decision(evacuation),
                 "evacuation", evacuation.id, exercice=evacuation.exercice)
        return dest

    # ------------------------------------------------------------------ habitants (BV-03, décret 19-59, art. 16)

    def territoires_citoyens(self, evacuation: Evacuation) -> set[int]:
        """Territoires dont les habitants sont prévenus : ceux de la zone et ceux qu'elle cite (comme l'interdiction
        d'accès) ; si l'autorité n'évacue qu'une commune d'une zone plus large, cette commune seule ; pour un cercle, la
        commune évacuée et celles de la wilaya dont le centre est dans le cercle."""
        from app.modules.risques.interdiction import InterdictionService

        zone, territoire = evacuation.zone, evacuation.territoire
        if zone is not None and zone.territoire_id == territoire.id:
            return InterdictionService(self.db).territoires_citoyens(zone)
        ids = {territoire.id} if zone is not None else self._descendants_de(territoire) | {territoire.id}
        if zone is None and evacuation.latitude is not None and evacuation.longitude is not None and evacuation.rayon_m:
            wilaya = territoire.parent if territoire.type == "commune" and territoire.parent is not None else territoire
            ids |= {
                t.id for t in self.db.scalars(select(Territoire).where(Territoire.id.in_(self._descendants_de(wilaya))))
                if t.type == "commune" and t.latitude is not None and t.longitude is not None
                and distance_km(evacuation.latitude, evacuation.longitude, t.latitude, t.longitude) * 1000
                <= evacuation.rayon_m
            }
        return ids

    def citoyens_concernes(self, evacuation: Evacuation) -> list[User]:
        return self.users.active({RoleCode.CITOYEN}, None, self.territoires_citoyens(evacuation))

    def _communes_citoyens(self, evacuation: Evacuation) -> list[Territoire]:
        """Communes dont les habitants sont prévenus, la commune évacuée d'abord."""
        lignes = self.db.scalars(select(Territoire).where(
            Territoire.id.in_(self.territoires_citoyens(evacuation)), Territoire.type == "commune"))
        return sorted(lignes, key=lambda t: (t.id != evacuation.territoire_id, t.nom))

    def lieu_habitants(self, evacuation: Evacuation) -> tuple[list[str], str | None]:
        """Noms des communes prévenues, ou nom de la wilaya quand elle est concernée tout entière (zone sans tracé)."""
        communes = [t.nom for t in self._communes_citoyens(evacuation)]
        if evacuation.territoire.type != "commune" and (evacuation.latitude is None or not communes):
            return [], evacuation.territoire.nom
        return communes or [evacuation.territoire.nom], None

    def _lieu_citoyen(self, evacuation: Evacuation) -> str:
        """Le lieu à quitter, en clair pour un habitant ; trois communes au plus sont nommées (longueur d'un SMS)."""
        communes, wilaya = self.lieu_habitants(evacuation)
        ou = f"wilaya de {wilaya}" if wilaya else ", ".join(communes[:3]) + ("…" if len(communes) > 3 else "")
        if evacuation.zone_id is not None or (evacuation.rayon_m is None and evacuation.zone_libelle):
            return f"la zone « {evacuation.zone_libelle} » ({ou})"
        return f"le cercle de {evacuation.rayon_m} m montré sur la carte de l'application ({ou})"

    def _prevenir_communes(self, evacuation: Evacuation, auteur: User, fin: bool = False) -> int:
        """Choix de l'application : l'autorité (et son représentant) de chaque commune dont les habitants sont prévenus
        l'apprend aussi, ainsi que les PCO et PCF de la Protection civile des communes que le plan ne prévient pas. Pas
        l'auteur, ni l'autorité du plan (qui décide ou est informée à part). Rien en exercice, comme les habitants."""
        if evacuation.plan.exercice or evacuation.exercice:
            return 0
        plan, secours = evacuation.plan, self.modules.by_numero(MODULE_SECOURS)
        deja = {auteur.id} | {u.id for u in autorites_crise(self.db, plan.territoire)}
        prevenus = self.territoires_prevenus(evacuation)
        dest: dict[int, User] = {}
        for commune in self._communes_citoyens(evacuation):
            comptes = list(autorites_crise(self.db, commune))
            if secours is not None and commune.id not in prevenus:
                comptes += self.users.active(ROLES_MODULE_LECTEURS, {secours.id}, {commune.id})
            dest.update({u.id: u for u in comptes if u.id not in deja})
        libelle, endroit = _initiale(plan.libelle), self._lieu_citoyen(evacuation)
        if fin:
            texte = f"Fin de l'évacuation annoncée aux habitants de votre commune — {libelle} : {endroit}."
        else:
            texte = (f"Évacuation annoncée aux habitants de votre commune par l'autorité du plan — {libelle} : "
                     f"{endroit}.")
        notifier(self.db, dest.values(), Evenement.EVACUATION_COMMUNE_LEVEE if fin else Evenement.EVACUATION_COMMUNE,
                 texte, None, None)
        return len(dest)

    def _sites_ouverts(self, evacuation: Evacuation) -> list[str]:
        """Sites d'accueil déjà ouverts pour le plan par le module 7 : ceux reliés à cette évacuation, sinon ceux du
        plan ; jamais un site plein ni situé dans le cercle à évacuer. Vide tant qu'aucun site n'est ouvert."""
        from app.modules.hebergement.models import OccupationSite
        from app.modules.outils_metier.models import EvacuationSite

        relies = set(self.db.scalars(
            select(EvacuationSite.site_id).where(EvacuationSite.evacuation_id == evacuation.id)
        ))
        sites = []
        for o in self.db.scalars(select(OccupationSite).where(
            OccupationSite.plan_id == evacuation.plan_id, OccupationSite.ferme_le.is_(None),
        ).order_by(OccupationSite.id)):
            s = o.site
            if not s.actif or o.occupation >= s.capacite or (relies and s.id not in relies):
                continue
            if None not in (s.latitude, s.longitude, evacuation.latitude, evacuation.longitude, evacuation.rayon_m) and (
                distance_km(evacuation.latitude, evacuation.longitude, s.latitude, s.longitude) * 1000 <= evacuation.rayon_m
            ):
                continue
            sites.append(s.nom)
        return sites[:3]

    def _prevenir_citoyens(self, evacuation: Evacuation) -> int:
        """Évacuation décidée : les habitants savent quel lieu quitter et comment. Rien en exercice."""
        if evacuation.plan.exercice or evacuation.exercice:
            return 0
        citoyens = self.citoyens_concernes(evacuation)
        consignes = " ; ".join(consignes_citoyen(evacuation.consignes))
        sites = ", ".join(self._sites_ouverts(evacuation))
        texte = (
            f"ÉVACUATION : quittez {self._lieu_citoyen(evacuation)} sans attendre. En danger, appelez le 14 ou le 1021 "
            "(Protection civile)."
            + (f" Consignes : {consignes}." if consignes else "")
            + (f" Accueil ouvert : {sites}." if sites else "")
        )
        notifier(self.db, citoyens, Evenement.EVACUATION_CITOYENS, texte, None, None)
        return len(citoyens)

    def _prevenir_citoyens_fin(self, evacuation: Evacuation, motif_code: str) -> int:
        """Fin de l'évacuation. Le retour n'est annoncé que si l'autorité l'a autorisé (motif de levée)."""
        if evacuation.plan.exercice or evacuation.exercice:
            return 0
        citoyens = self.citoyens_concernes(evacuation)
        if motif_code == "retour_autorise":
            texte = f"Fin de l'évacuation : {self._lieu_citoyen(evacuation)}. Vous pouvez rentrer chez vous. Restez prudents."
        else:
            texte = (f"Fin de l'évacuation : {self._lieu_citoyen(evacuation)}. Attendez les consignes des autorités avant de "
                     "rentrer chez vous.")
        notifier(self.db, citoyens, Evenement.EVACUATION_CITOYENS_LEVEE, texte, None, None)
        return len(citoyens)

    # ------------------------------------------------------------------ proposer ou décider directement

    def creer(self, plan_id: int, user: User, donnees: dict) -> Evacuation:
        """Décision directe de l'autorité du plan pendant le plan. L3 : la proposition par la Protection civile est
        retirée (403 pour tout autre compte)."""
        plan = self._plan_lisible(plan_id, user)
        if not conduit_plan(user, plan, self.db):
            raise PermissionDeniedError(_SEULE_AUTORITE)
        if not plan.actif:
            raise ConflictError("Ce plan est levé : plus aucune évacuation ne peut y être décidée.")
        return self._decider_directement(plan, user, donnees, au_declenchement=False)

    def decider_au_declenchement(self, plan: Plan, user: User, donnees: dict) -> Evacuation:
        """L3 : appelé par `PlanService.declencher`, dans sa transaction, après la mobilisation des modules. Réservé aux
        types de `TYPES_EVACUATION_DECLENCHEMENT` (pour les autres, l'autorité décide pendant le plan si besoin)."""
        if plan.type_code not in TYPES_EVACUATION_DECLENCHEMENT:
            raise BusinessRuleError(
                "Pour ce type de catastrophe, l'évacuation n'est pas décidée au déclenchement : décidez-la pendant le "
                "plan si elle est nécessaire."
            )
        return self._decider_directement(plan, user, donnees, au_declenchement=True)

    def _decider_directement(self, plan: Plan, user: User, donnees: dict, au_declenchement: bool) -> Evacuation:
        motif = str(donnees.get("motif_code") or "")
        precision = _precision(motif, donnees.get("precision"), MOTIFS_EVACUATION, "Motif")
        emprise = self._emprise(plan, donnees)
        consignes = self._consignes(donnees.get("consignes"))
        consigne_precision = self._texte(donnees.get("consigne_precision"))
        modules = self._modules(donnees.get("modules"), plan)
        origine, raison = self._origine_zone(donnees, plan)
        maintenant = _now()
        with atomic(self.db):
            evacuation = Evacuation(
                plan_id=plan.id, exercice=plan.exercice, motif_code=motif, precision=precision, consignes=consignes,
                consigne_precision=consigne_precision, modules=modules, cree_le=maintenant, etat=DECIDEE,
                decidee_par_id=user.id, decidee_le=maintenant, au_declenchement=au_declenchement,
                zone_origine=origine, zone_raison=raison, **emprise,
            )
            self.db.add(evacuation)
            self.db.flush()
            self.db.refresh(evacuation)
            dest = self._transmettre(evacuation, user)
            citoyens = self._prevenir_citoyens(evacuation)
            self._prevenir_communes(evacuation, user)
            journaliser(self.db, user, "EVACUATION_DECIDEE", "plan", plan.id, evacuation=evacuation.id,
                        motif=motif, modules=modules, directe=True, au_declenchement=au_declenchement,
                        zone_origine=origine or None, destinataires=len(dest), citoyens=citoyens, exercice=plan.exercice, **au_nom_de_plan(user, plan, self.db))
            self._informer_titulaire(user, evacuation, "décidée")
        self.db.refresh(evacuation)
        return evacuation

    # ------------------------------------------------------------------ décision de l'autorité

    def _a_decider(self, evacuation_id: int, user: User) -> Evacuation:
        evacuation = self._lisible(evacuation_id, user)
        if not conduit_plan(user, evacuation.plan, self.db):
            raise PermissionDeniedError("Seule l'autorité du plan (président de l'APC ou wali) ou son représentant décide "
                                        "d'une évacuation.")
        if not evacuation.plan.actif:
            raise ConflictError("Ce plan est levé.")
        return evacuation

    def _passer(self, evacuation: Evacuation, depuis: str, valeurs: dict) -> None:
        """Changement d'état conditionnel : deux décisions simultanées ne passent pas toutes les deux."""
        table = Evacuation.__table__
        fait = self.db.execute(
            update(table).where(table.c.id == evacuation.id, table.c.etat == depuis).values(**valeurs)
        ).rowcount
        if not fait:
            raise ConflictError("Cette évacuation vient de changer d'état : rechargez.")
        self.db.refresh(evacuation)

    def decider(self, evacuation_id: int, user: User, donnees: dict) -> Evacuation:
        """L'autorité décide une évacuation proposée ; elle arrête les modules prévenus et peut compléter les
        consignes (vide : celles de la proposition)."""
        evacuation = self._a_decider(evacuation_id, user)
        if evacuation.etat != PROPOSEE:
            raise ConflictError("Seule une évacuation proposée peut être décidée.")
        plan = evacuation.plan
        # Suite 11, tâche 84 : une ancienne proposition décidée prévient aussi tous les modules mobilisés.
        modules = self._modules(donnees.get("modules"), plan)
        consignes = self._consignes(donnees.get("consignes")) if donnees.get("consignes") is not None else evacuation.consignes
        precision = donnees.get("consigne_precision")
        consigne_precision = self._texte(precision) if precision is not None else evacuation.consigne_precision
        with atomic(self.db):
            self._passer(evacuation, PROPOSEE, dict(
                etat=DECIDEE, decidee_par_id=user.id, decidee_le=_now(), modules=modules, consignes=consignes,
                consigne_precision=consigne_precision,
            ))
            dest = self._transmettre(evacuation, user)
            citoyens = self._prevenir_citoyens(evacuation)
            self._prevenir_communes(evacuation, user)
            journaliser(self.db, user, "EVACUATION_DECIDEE", "plan", plan.id, evacuation=evacuation.id,
                        motif=evacuation.motif_code, modules=modules, directe=False, destinataires=len(dest),
                        citoyens=citoyens, exercice=plan.exercice,
                        **au_nom_de_plan(user, plan, self.db))
            self._informer_titulaire(user, evacuation, "décidée")
        self.db.refresh(evacuation)
        return evacuation

    def _informer_titulaire(self, user: User, evacuation: Evacuation, quoi: str, motif: str | None = None) -> None:
        """L2 : décision prise par le représentant du wali ou du président de l'APC : l'autorité en est prévenue.
        Suite 3 : décision du wali sur un plan communal rattaché : le président de l'APC en est prévenu."""
        plan = evacuation.plan
        informer_decision(
            self.db, user, plan,
            f"Évacuation {quoi} — {_initiale(plan.libelle)} : {lieu(evacuation)}" + (f". Motif : {motif}" if motif else ""),
            "evacuation", evacuation.id,
        )

    def refuser(self, evacuation_id: int, user: User, motif_code: str, precision: str | None) -> Evacuation:
        evacuation = self._a_decider(evacuation_id, user)
        if evacuation.etat != PROPOSEE:
            raise ConflictError("Seule une évacuation proposée peut être refusée.")
        texte = _precision(motif_code, precision, MOTIFS_REFUS, "Motif de refus")
        plan = evacuation.plan
        with atomic(self.db):
            self._passer(evacuation, PROPOSEE, dict(
                etat=REFUSEE, refusee_par_id=user.id, refusee_le=_now(), refus_motif_code=motif_code,
                refus_precision=texte,
            ))
            dest = self._pco_secours(plan) + ([evacuation.proposee_par] if evacuation.proposee_par else [])
            notifier(
                self.db, dest, Evenement.EVACUATION_REFUSEE,
                f"Évacuation refusée par l'autorité — {_initiale(plan.libelle)} : {lieu(evacuation)}. "
                f"Motif : {texte_motif(motif_code, texte, MOTIFS_REFUS)}.",
                "evacuation", evacuation.id, exercice=plan.exercice,
            )
            journaliser(self.db, user, "EVACUATION_REFUSEE", "plan", plan.id, evacuation=evacuation.id,
                        motif=motif_code, **au_nom_de_plan(user, plan, self.db))
            self._informer_titulaire(user, evacuation, "refusée", texte_motif(motif_code, texte, MOTIFS_REFUS))
        self.db.refresh(evacuation)
        return evacuation

    def _autre_evacuation_en_cours(self, evacuation: Evacuation) -> bool:
        """Une autre évacuation réelle, décidée et pas levée (de ce plan ou d'un autre plan actif), touche le même
        endroit : cercles qui se recoupent ; sans cercle des deux côtés, communes prévenues en commun."""
        autres = self.db.scalars(select(Evacuation).join(Plan, Evacuation.plan_id == Plan.id).where(
            Evacuation.id != evacuation.id, Evacuation.etat == DECIDEE, Evacuation.exercice.is_(False),
            Plan.etat == "declenche", Plan.exercice.is_(False)))
        cercle = _cercle(evacuation)
        ici: set[int] | None = None
        for autre in autres:
            autre_cercle = _cercle(autre)
            if cercle and autre_cercle:
                (lat1, lon1, r1), (lat2, lon2, r2) = cercle, autre_cercle
                if distance_km(lat1, lon1, lat2, lon2) * 1000 < r1 + r2:
                    return True
                continue
            ici = self.territoires_citoyens(evacuation) if ici is None else ici
            if ici & self.territoires_citoyens(autre):
                return True
        return False

    def lever(self, evacuation_id: int, user: User, motif_code: str, precision: str | None) -> Evacuation:
        """Fin de l'évacuation : les modules prévenus, la Protection civile et les habitants le sont aussi."""
        evacuation = self._a_decider(evacuation_id, user)
        if evacuation.etat != DECIDEE:
            raise ConflictError("Seule une évacuation en cours peut être levée.")
        texte = _precision(motif_code, precision, MOTIFS_LEVEE, "Motif de levée")
        plan = evacuation.plan
        if (motif_code == "retour_autorise" and not plan.exercice and evacuation.zone is not None
                and evacuation.zone.etat_surveillance == ETAT_INTERDITE):
            # Les habitants liraient « vous pouvez rentrer » alors que l'accès à la même zone leur est interdit.
            raise ConflictError(
                "L'accès à cette zone est encore interdit : le module 2 doit le rouvrir avant que le retour des habitants "
                "soit autorisé. Pour lever l'évacuation maintenant, choisissez un autre motif."
            )
        if motif_code == "retour_autorise" and not plan.exercice and self._autre_evacuation_en_cours(evacuation):
            # Relecture du 22/12 : les mêmes habitants ne lisent pas « vous pouvez rentrer » et « quittez les lieux ».
            raise ConflictError(
                "Une autre évacuation est encore en cours au même endroit : le retour des habitants ne peut pas être "
                "autorisé. Levez-la d'abord, ou choisissez un autre motif."
            )
        with atomic(self.db):
            self._passer(evacuation, DECIDEE, dict(
                etat=LEVEE, levee_par_id=user.id, levee_le=_now(), levee_motif_code=motif_code, levee_precision=texte,
            ))
            dest = self._comptes_modules(evacuation) + ([evacuation.proposee_par] if evacuation.proposee_par else [])
            notifier(
                self.db, [u for u in dest if u.id != user.id], Evenement.EVACUATION_LEVEE,
                f"Évacuation levée par l'autorité — {_initiale(plan.libelle)} : {lieu(evacuation)}. "
                f"Motif : {texte_motif(motif_code, texte, MOTIFS_LEVEE)}.",
                "evacuation", evacuation.id, exercice=plan.exercice,
            )
            citoyens = self._prevenir_citoyens_fin(evacuation, motif_code)
            self._prevenir_communes(evacuation, user, fin=True)
            journaliser(self.db, user, "EVACUATION_LEVEE", "plan", plan.id, evacuation=evacuation.id, motif=motif_code,
                        citoyens=citoyens, **au_nom_de_plan(user, plan, self.db))
            self._informer_titulaire(user, evacuation, "levée", texte_motif(motif_code, texte, MOTIFS_LEVEE))
        self.db.refresh(evacuation)
        return evacuation

    def retirer(self, evacuation_id: int, user: User) -> Evacuation:
        """Le PCO qui l'a proposée retire sa proposition, tant que l'autorité n'a pas tranché."""
        evacuation = self._lisible(evacuation_id, user)
        if evacuation.proposee_par_id != user.id:
            raise PermissionDeniedError("Seul le PCO qui l'a proposée retire une proposition d'évacuation.")
        if evacuation.etat != PROPOSEE:
            raise ConflictError("Cette proposition a déjà été décidée ou refusée.")
        plan = evacuation.plan
        with atomic(self.db):
            self._passer(evacuation, PROPOSEE, dict(etat=RETIREE))
            notifier(
                self.db, autorites_crise(self.db, plan.territoire), Evenement.EVACUATION_RETIREE,
                f"Proposition d'évacuation retirée par la Protection civile — {_initiale(plan.libelle)} : "
                f"{lieu(evacuation)}.",
                "evacuation", evacuation.id, exercice=plan.exercice,
            )
            journaliser(self.db, user, "EVACUATION_RETIREE", "plan", plan.id, evacuation=evacuation.id)
        self.db.refresh(evacuation)
        return evacuation

    def accuser(self, evacuation_id: int, user: User) -> Evacuation:
        """Un PCO ou PCF d'un module prévenu accuse réception pour son module et son territoire (une fois ; un second
        accusé du même module ne change rien)."""
        evacuation = self._lisible(evacuation_id, user)
        if not self._module_prevenu(user, evacuation):
            raise PermissionDeniedError("Seuls les modules prévenus accusent réception d'une évacuation.")
        if evacuation.etat != DECIDEE or not evacuation.plan.actif:
            raise ConflictError("Cette évacuation n'est plus en cours.")
        if self.accuse_de(user, evacuation) is not None:
            return evacuation
        with atomic(self.db):
            deja = self.db.scalar(select(AccuseEvacuation.id).where(
                AccuseEvacuation.evacuation_id == evacuation.id, AccuseEvacuation.module_id == user.module_id,
                AccuseEvacuation.territoire_id == user.territoire_id,
            ))
            if deja is None:
                self.db.add(AccuseEvacuation(evacuation_id=evacuation.id, module_id=user.module_id,
                                             territoire_id=user.territoire_id, par_id=user.id, le=_now()))
                self.db.flush()
                journaliser(self.db, user, "EVACUATION_RECUE", "plan", evacuation.plan_id, evacuation=evacuation.id,
                            module=self._numero(user), territoire=user.territoire.nom)
        self.db.expire(evacuation, ["accuses"])
        self.db.refresh(evacuation)
        return evacuation

    # ------------------------------------------------------------------ levée du plan

    def clore_avec_plan(self, plan: Plan, auteur: User) -> None:
        """Appelé dans la transaction de la levée du plan : les évacuations en cours sont levées avec lui, les
        propositions en attente retirées. Les modules reçoivent déjà la levée du plan ; les habitants apprennent en plus
        la fin de chaque évacuation (le message de levée du plan n'en parle pas)."""
        maintenant = _now()
        table = Evacuation.__table__
        for evacuation in list(self.db.scalars(
            select(Evacuation).where(Evacuation.plan_id == plan.id, Evacuation.etat.in_((PROPOSEE, DECIDEE)))
        )):
            if evacuation.etat == DECIDEE:
                valeurs = dict(etat=LEVEE, levee_par_id=auteur.id, levee_le=maintenant, levee_motif_code=LEVEE_AVEC_PLAN)
            else:
                valeurs = dict(etat=RETIREE)
            fait = self.db.execute(
                update(table).where(table.c.id == evacuation.id, table.c.etat == evacuation.etat).values(**valeurs)
            ).rowcount
            if fait and valeurs["etat"] == LEVEE:
                citoyens = self._prevenir_citoyens_fin(evacuation, LEVEE_AVEC_PLAN)
                self._prevenir_communes(evacuation, auteur, fin=True)
                journaliser(self.db, auteur, "EVACUATION_LEVEE", "plan", plan.id, evacuation=evacuation.id,
                            motif=LEVEE_AVEC_PLAN, citoyens=citoyens)

    # ------------------------------------------------------------------ L3 : « évacuation non faite »

    def signaler(self, evacuation_id: int, user: User, donnees: dict) -> AnomalieEvacuation:
        """La Protection civile (PCO ou PCF concernés par le plan) signale qu'une évacuation en cours n'est pas faite ou
        pas commencée : motif prédéfini, précision dictée (obligatoire pour « autre »), position facultative."""
        evacuation = self._lisible(evacuation_id, user)
        plan = evacuation.plan
        if not self._secours_du_plan(user, plan):
            raise PermissionDeniedError(
                "Seuls le PCO et le PCF de la Protection civile concernés par le plan signalent une évacuation non faite."
            )
        if evacuation.etat != DECIDEE or not plan.actif:
            raise ConflictError("Cette évacuation n'est plus en cours.")
        nature = str(donnees.get("nature") or "")
        if nature not in NATURES_ANOMALIE:
            raise BusinessRuleError("Choisissez « non faite » ou « pas commencée ».")
        motif = str(donnees.get("motif_code") or "")
        precision = _precision(motif, donnees.get("precision"), MOTIFS_ANOMALIE, "Motif")
        lat, lng = donnees.get("latitude"), donnees.get("longitude")
        if (lat is None) != (lng is None):
            raise BusinessRuleError("Position incomplète : donnez la latitude et la longitude, ou aucune des deux.")
        with atomic(self.db):
            anomalie = AnomalieEvacuation(
                evacuation_id=evacuation.id, plan_id=plan.id, exercice=plan.exercice, nature=nature, motif_code=motif,
                precision=precision, latitude=lat, longitude=lng, territoire_id=user.territoire_id,
                signalee_par_id=user.id, signalee_le=_now(),
            )
            self.db.add(anomalie)
            self.db.flush()
            self.db.refresh(anomalie)
            notes = notifier(
                self.db, autorites_crise(self.db, plan.territoire), Evenement.EVACUATION_NON_FAITE,
                f"{NATURES_ANOMALIE[nature]} ({evacuation.reference}, {lieu(evacuation)}) — signalée par la Protection "
                f"civile ({user.territoire.nom}). Motif : {texte_motif(motif, precision, MOTIFS_ANOMALIE)}. "
                "Marquez-la traitée une fois la situation prise en main.",
                "evacuation", evacuation.id, exercice=plan.exercice,
            )
            journaliser(self.db, user, "EVACUATION_NON_FAITE", "plan", plan.id, evacuation=evacuation.id,
                        anomalie=anomalie.id, nature=nature, motif=motif, territoire=user.territoire.nom,
                        position=lat is not None, destinataires=len(notes), exercice=plan.exercice)
        self.db.refresh(anomalie)
        return anomalie

    def traiter(self, anomalie_id: int, user: User, motif_code: str, precision: str | None) -> AnomalieEvacuation:
        """L'autorité du plan (ou son représentant) marque l'anomalie « traitée » avec un motif prédéfini."""
        anomalie = self.db.get(AnomalieEvacuation, anomalie_id)
        if anomalie is None:
            raise NotFoundError("Anomalie introuvable.")
        evacuation = self._lisible(anomalie.evacuation_id, user)
        plan = evacuation.plan
        if not conduit_plan(user, plan, self.db):
            raise PermissionDeniedError("Seule l'autorité du plan (ou son représentant) traite une anomalie d'évacuation.")
        if not anomalie.ouverte:
            raise ConflictError("Cette anomalie est déjà traitée.")
        if not plan.actif:
            raise ConflictError("Ce plan est levé.")
        texte = _precision(motif_code, precision, MOTIFS_TRAITEMENT_ANOMALIE, "Motif")
        with atomic(self.db):
            table = AnomalieEvacuation.__table__
            fait = self.db.execute(
                update(table).where(table.c.id == anomalie.id, table.c.traitee_le.is_(None)).values(
                    traitee_le=_now(), traitee_par_id=user.id, traitement_motif_code=motif_code,
                    traitement_precision=texte,
                )
            ).rowcount
            if not fait:
                raise ConflictError("Cette anomalie vient d'être traitée : rechargez.")
            self.db.refresh(anomalie)
            notifier(
                self.db, [anomalie.signalee_par] if anomalie.signalee_par_id != user.id else [],
                Evenement.ANOMALIE_EVACUATION_TRAITEE,
                f"Anomalie {anomalie.reference} ({evacuation.reference}) traitée par l'autorité. "
                f"Motif : {texte_motif(motif_code, texte, MOTIFS_TRAITEMENT_ANOMALIE)}.",
                "evacuation", evacuation.id, exercice=plan.exercice,
            )
            journaliser(self.db, user, "EVACUATION_ANOMALIE_TRAITEE", "plan", plan.id, evacuation=evacuation.id,
                        anomalie=anomalie.id, motif=motif_code, exercice=plan.exercice,
                        **au_nom_de_plan(user, plan, self.db))
            self._informer_titulaire(user, evacuation, "non faite : anomalie traitée",
                                     texte_motif(motif_code, texte, MOTIFS_TRAITEMENT_ANOMALIE))
        self.db.refresh(anomalie)
        return anomalie

    def anomalies_plan(self, plan_id: int, user: User, ouvertes: bool = False) -> list[AnomalieEvacuation]:
        """Anomalies des évacuations du plan lisibles par le compte (les ouvertes d'abord) : liste vide pour un compte
        qui n'est ni l'autorité ni la Protection civile concernée (`peut_lire_anomalies`)."""
        plan = self._plan_lisible(plan_id, user)
        if not self.peut_lire_anomalies(user, plan):
            return []
        stmt = select(AnomalieEvacuation).where(AnomalieEvacuation.plan_id == plan_id)
        if ouvertes:
            stmt = stmt.where(AnomalieEvacuation.traitee_le.is_(None))
        rows = list(self.db.scalars(stmt.order_by(AnomalieEvacuation.id.desc()).limit(LIMITE_LISTE)))
        lisibles = [a for a in rows if self.peut_lire(user, a.evacuation)]
        return sorted(lisibles, key=lambda a: (not a.ouverte, -a.id))

    # ------------------------------------------------------------------ lecture

    def lister_plan(self, plan_id: int, user: User) -> list[Evacuation]:
        plan = self._plan_lisible(plan_id, user)
        if user.role_code not in ROLES_MODULE_LECTEURS and not self._autorite_lectrice(user, plan):
            raise PermissionDeniedError("Les évacuations sont réservées à l'autorité et aux modules concernés.")
        rows = self.db.scalars(
            select(Evacuation).where(Evacuation.plan_id == plan.id).order_by(Evacuation.id.desc()).limit(LIMITE_LISTE)
        )
        return _trier([e for e in rows if self.peut_lire(user, e)])

    def lister(self, user: User, en_cours: bool = True) -> list[Evacuation]:
        """Évacuations lisibles par le compte, sur les plans de son territoire (ou qui le contiennent)."""
        if user.role_code not in ROLES_MODULE_LECTEURS and user.role_code not in (
            RoleCode.PRESIDENT_APC, RoleCode.WALI, RoleCode.MINISTRE
        ) and delegation_de(self.db, user) is None:
            raise PermissionDeniedError("Les évacuations sont réservées à l'autorité et aux modules concernés.")
        stmt = select(Evacuation).join(Plan, Evacuation.plan_id == Plan.id)
        if user.role_code != RoleCode.MINISTRE:
            stmt = stmt.where(Plan.territoire_id.in_(territoires_concernes(self.db, user)))
        if en_cours:
            stmt = stmt.where(Evacuation.etat.in_((PROPOSEE, DECIDEE)), Plan.etat == "declenche")
        rows = self.db.scalars(stmt.order_by(Evacuation.id.desc()).limit(LIMITE_LISTE))
        return _trier([e for e in rows if self.peut_lire(user, e)])

    def detail(self, evacuation_id: int, user: User) -> Evacuation:
        return self._lisible(evacuation_id, user)


def _trier(evacuations: list[Evacuation]) -> list[Evacuation]:
    """À décider d'abord, puis en cours, puis le reste ; les plus récentes d'abord dans chaque groupe."""
    ordre = {PROPOSEE: 0, DECIDEE: 1, LEVEE: 2, REFUSEE: 3, RETIREE: 4}
    return sorted(evacuations, key=lambda e: (ordre.get(e.etat, 5), -e.id))


# ---------------------------------------------------------------------- route publique (BV-03)


def evacuations_publiques(db: Session) -> list[dict]:
    """Évacuations en cours des plans réels, pour la carte du citoyen : lieu, rayon, consignes et date ; rien d'autre
    (ni motif, ni précision dictée, ni module, ni personne)."""
    lignes = list(db.scalars(
        select(Evacuation).join(Plan, Evacuation.plan_id == Plan.id)
        .where(Evacuation.etat == DECIDEE, Evacuation.exercice.is_(False), Plan.etat == "declenche",
               Plan.exercice.is_(False))
        .order_by(Evacuation.decidee_le.desc(), Evacuation.id.desc())
    ))
    service = EvacuationService(db)
    lieux = {e.id: service.lieu_habitants(e) for e in lignes}
    return [
        {
            "id": e.id, "zone": e.zone_libelle or None, "communes": lieux[e.id][0], "wilaya": lieux[e.id][1],
            "latitude": e.latitude, "longitude": e.longitude, "rayon_m": e.rayon_m, "consignes": consignes_citoyen(e.consignes),
            "depuis": e.decidee_le,
        }
        for e in lignes
    ]


__all__ = [
    "EvacuationService", "evacuations_publiques", "MOTIFS_LEVEE_TOUS", "lieu", "texte_consignes", "texte_motif",
]
