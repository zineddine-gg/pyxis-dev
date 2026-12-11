"""Décisions d'évacuation enregistrées et transmises aux modules (OC-12 C2, D28, BF42, RG-O44).

AUCUN TEXTE ne dit qui décide une évacuation (voir models.py) : le circuit ci-dessous est un CHOIX DE L'APPLICATION,
le point à confirmer n° 3 de l'OC-12 (« le directeur du PCF, P/APC ou wali, sur proposition du PCO de la Protection
civile »), soumis à l'approbation du Product Owner.

Droits, contrôlés ici (rôle et territoire) :
- proposer : le PCO de la Protection civile (module 1) du territoire du plan, ou d'une commune d'un plan de wilaya,
  tant que le plan est déclenché ; il peut retirer sa proposition tant qu'elle n'est pas décidée ;
- décider, refuser, lever : l'autorité du plan (président de l'APC pour un plan communal, wali pour un plan de wilaya),
  la seule qui gère le plan (`PlanService.peut_gerer`). Elle peut aussi décider directement, sans proposition (choix
  de l'application : l'autorité dirige les secours, décret 19-59, art. 29 et 36) ;
- lire : l'autorité du territoire du plan ou d'un niveau supérieur, les PCO et PCF de la Protection civile concernés
  par le plan (toutes les évacuations, propositions comprises) ; les PCO et PCF d'un module prévenu, sur un territoire
  prévenu, ne lisent que les évacuations décidées (en cours ou levées) qui le concernent ;
- accuser réception : un PCO ou PCF d'un module prévenu, sur un territoire prévenu, d'une évacuation en cours.

Zone : une zone du référentiel (zones_risque, D15/D29) qui concerne le territoire du plan, ou un cercle tracé sur la
carte (centre et rayon). Aucune donnée inventée : il n'existe pas de table des quartiers.

Transmission : PCO et PCF des modules cochés (par défaut 1, 2, 7, 12, et 3 s'il est mobilisé ; le module 1 toujours),
sur les territoires prévenus : celui du plan, celui de la zone évacuée et, pour une zone du référentiel, les communes
qu'elle concerne dans le territoire du plan. Seulement le territoire du plan : pas les communes voisines. Le citoyen
n'est pas visé ici (SMS : D32). Chaque étape est notifiée, journalisée (objet « plan », donc reprise par la main
courante et la chronologie du rapport de levée) et porte le marqueur d'exercice du plan.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.evacuations.models import (
    CONSIGNES_EVACUATION,
    DECIDEE,
    LEVEE,
    LEVEE_AVEC_PLAN,
    MODULE_SANTE,
    MODULE_SECOURS,
    MODULES_PAR_DEFAUT,
    MOTIFS_EVACUATION,
    MOTIFS_LEVEE,
    MOTIFS_LEVEE_TOUS,
    MOTIFS_REFUS,
    PRECISION_MAX,
    PROPOSEE,
    RAYON_MAX,
    RAYON_MIN,
    REFUSEE,
    RETIREE,
    AccuseEvacuation,
    Evacuation,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import (
    au_nom_de, autorites_crise, conduit_crise, delegation_de, informer_autorite_representee,
)
from app.modules.plans.models import Plan
from app.modules.plans.repository import PlanRepository
from app.modules.risques.models import ZoneRisque
from app.modules.risques.service import distance_km
from app.modules.risques.surveillance import SurveillanceZoneService
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

ROLES_MODULE_LECTEURS = {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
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


def lieu(evacuation: Evacuation) -> str:
    """« zone « Oued Soummam — rive gauche » (El Kseur) » ou « cercle de 500 m (El Kseur) » : aucun texte libre."""
    if evacuation.zone_id is not None or (evacuation.rayon_m is None and evacuation.zone_libelle):
        return f"zone « {evacuation.zone_libelle} » ({evacuation.territoire.nom})"
    return f"cercle de {evacuation.rayon_m} m ({evacuation.territoire.nom})"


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

    def peut_proposer(self, user: User, plan: Plan) -> bool:
        """PCO de la Protection civile du territoire du plan ou d'une de ses communes ; plan déclenché."""
        return (
            plan.actif
            and user.role_code == RoleCode.RESPONSABLE_MODULE
            and self._numero(user) == MODULE_SECOURS
            and user.territoire_id in self._descendants_de(plan.territoire)
        )

    @staticmethod
    def peut_decider(user: User, plan: Plan) -> bool:
        """L'autorité du plan (président de l'APC ou wali), celle qui le gère, ou son représentant en cours (L2)."""
        return plan.actif and conduit_crise(user, plan.territoire)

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

    def modules_par_defaut(self, plan: Plan) -> list[int]:
        """1, 2, 7, 12, et la santé (3) si elle est mobilisée sur le plan. Choix de l'application."""
        numeros = set(MODULES_PAR_DEFAUT)
        if any(mm.module.numero == MODULE_SANTE and mm.libere_le is None for mm in plan.modules):
            numeros.add(MODULE_SANTE)
        return sorted(numeros)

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
        """Listes du formulaire, pour le PCO de la Protection civile (proposer) ou l'autorité du plan (décider)."""
        plan = self._plan_lisible(plan_id, user)
        if not plan.actif:
            raise ConflictError("Ce plan est levé : plus aucune évacuation ne peut y être proposée ni décidée.")
        decideur = self.peut_decider(user, plan)
        if not decideur and not self.peut_proposer(user, plan):
            raise PermissionDeniedError(
                "Seuls le PCO de la Protection civile (proposer) et l'autorité du plan (décider) saisissent une évacuation."
            )
        actifs = {mm.module.numero for mm in plan.modules if mm.libere_le is None}
        defaut = set(self.modules_par_defaut(plan))
        return {
            "plan": plan,
            "role": "decider" if decideur else "proposer",
            "modules": [
                {"numero": m.numero, "nom": m.nom, "nom_arabe": m.nom_arabe or "", "mobilise": m.numero in actifs,
                 "par_defaut": m.numero in defaut, "obligatoire": m.numero == MODULE_SECOURS}
                for m in sorted(self.modules.list(), key=lambda m: m.numero)
            ],
            "zones": self.zones_possibles(plan),
            "communes": self.communes_du_plan(plan),
        }

    # ------------------------------------------------------------------ validation

    def _modules(self, numeros: list[int] | None, plan: Plan) -> list[int]:
        """Modules prévenus : existants, chacun une fois, le module 1 toujours ; vide = liste par défaut."""
        if not numeros:
            return self.modules_par_defaut(plan)
        connus = {m.numero for m in self.modules.list()}
        inconnus = [n for n in numeros if n not in connus]
        if inconnus:
            raise BusinessRuleError(f"Module inconnu : {inconnus[0]}.")
        return sorted(set(numeros) | {MODULE_SECOURS})

    def _consignes(self, codes: list[str] | None) -> list[str]:
        codes = list(dict.fromkeys(codes or []))
        if any(c not in CONSIGNES_EVACUATION for c in codes):
            raise BusinessRuleError("Consigne inconnue : choisissez-la dans la liste.")
        return codes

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

    # ------------------------------------------------------------------ proposer ou décider directement

    def creer(self, plan_id: int, user: User, donnees: dict) -> Evacuation:
        plan = self._plan_lisible(plan_id, user)
        decideur = conduit_crise(user, plan.territoire, self.db)
        if not decideur and not (
            user.role_code == RoleCode.RESPONSABLE_MODULE and self._numero(user) == MODULE_SECOURS
            and user.territoire_id in self._descendants_de(plan.territoire)
        ):
            if user.role_code == RoleCode.RESPONSABLE_MODULE and self._numero(user) == MODULE_SECOURS:
                # PCO de la Protection civile de la wilaya sur un plan communal : il lit, sans proposer.
                raise PermissionDeniedError("L'évacuation est proposée par le PCO de la Protection civile du territoire du plan.")
            raise PermissionDeniedError(
                "Seuls le PCO de la Protection civile (proposition) et l'autorité du plan (décision) saisissent une évacuation."
            )
        if not plan.actif:
            raise ConflictError("Ce plan est levé : plus aucune évacuation ne peut y être proposée ni décidée.")
        motif = str(donnees.get("motif_code") or "")
        precision = _precision(motif, donnees.get("precision"), MOTIFS_EVACUATION, "Motif")
        emprise = self._emprise(plan, donnees)
        consignes = self._consignes(donnees.get("consignes"))
        consigne_precision = self._texte(donnees.get("consigne_precision"))
        modules = self._modules(donnees.get("modules"), plan)
        maintenant = _now()
        with atomic(self.db):
            evacuation = Evacuation(
                plan_id=plan.id, exercice=plan.exercice, motif_code=motif, precision=precision, consignes=consignes,
                consigne_precision=consigne_precision, modules=modules, cree_le=maintenant, **emprise,
            )
            if decideur:
                # Décision directe de l'autorité (choix de l'application).
                evacuation.etat, evacuation.decidee_par_id, evacuation.decidee_le = DECIDEE, user.id, maintenant
            else:
                evacuation.etat, evacuation.proposee_par_id, evacuation.proposee_le = PROPOSEE, user.id, maintenant
            self.db.add(evacuation)
            self.db.flush()
            self.db.refresh(evacuation)
            if decideur:
                dest = self._transmettre(evacuation, user)
                journaliser(self.db, user, "EVACUATION_DECIDEE", "plan", plan.id, evacuation=evacuation.id,
                            motif=motif, modules=modules, directe=True, destinataires=len(dest),
                            **au_nom_de(user, plan.territoire, self.db))
                self._informer_titulaire(user, evacuation, "décidée")
            else:
                notifier(
                    self.db, autorites_crise(self.db, plan.territoire), Evenement.EVACUATION_PROPOSEE,
                    f"Évacuation proposée par la Protection civile ({user.territoire.nom}) — {_initiale(plan.libelle)} : "
                    f"{lieu(evacuation)}. Motif : {texte_motif(motif, precision, MOTIFS_EVACUATION)}. "
                    "Décidez-la ou refusez-la.",
                    "evacuation", evacuation.id, exercice=plan.exercice,
                )
                journaliser(self.db, user, "EVACUATION_PROPOSEE", "plan", plan.id, evacuation=evacuation.id,
                            motif=motif, modules=modules)
        self.db.refresh(evacuation)
        return evacuation

    # ------------------------------------------------------------------ décision de l'autorité

    def _a_decider(self, evacuation_id: int, user: User) -> Evacuation:
        evacuation = self._lisible(evacuation_id, user)
        if not conduit_crise(user, evacuation.plan.territoire, self.db):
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
        modules = self._modules(donnees.get("modules") or evacuation.modules, plan)
        consignes = self._consignes(donnees.get("consignes")) if donnees.get("consignes") is not None else evacuation.consignes
        precision = donnees.get("consigne_precision")
        consigne_precision = self._texte(precision) if precision is not None else evacuation.consigne_precision
        with atomic(self.db):
            self._passer(evacuation, PROPOSEE, dict(
                etat=DECIDEE, decidee_par_id=user.id, decidee_le=_now(), modules=modules, consignes=consignes,
                consigne_precision=consigne_precision,
            ))
            dest = self._transmettre(evacuation, user)
            journaliser(self.db, user, "EVACUATION_DECIDEE", "plan", plan.id, evacuation=evacuation.id,
                        motif=evacuation.motif_code, modules=modules, directe=False, destinataires=len(dest),
                        **au_nom_de(user, plan.territoire, self.db))
            self._informer_titulaire(user, evacuation, "décidée")
        self.db.refresh(evacuation)
        return evacuation

    def _informer_titulaire(self, user: User, evacuation: Evacuation, quoi: str, motif: str | None = None) -> None:
        """L2 : décision prise par le représentant du wali ou du président de l'APC : l'autorité en est prévenue."""
        plan = evacuation.plan
        informer_autorite_representee(
            self.db, user, plan.territoire,
            f"Évacuation {quoi} — {_initiale(plan.libelle)} : {lieu(evacuation)}" + (f". Motif : {motif}" if motif else ""),
            "evacuation", evacuation.id, exercice=plan.exercice,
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
                        motif=motif_code, **au_nom_de(user, plan.territoire, self.db))
            self._informer_titulaire(user, evacuation, "refusée", texte_motif(motif_code, texte, MOTIFS_REFUS))
        self.db.refresh(evacuation)
        return evacuation

    def lever(self, evacuation_id: int, user: User, motif_code: str, precision: str | None) -> Evacuation:
        """Fin de l'évacuation : les modules prévenus et la Protection civile le sont aussi."""
        evacuation = self._a_decider(evacuation_id, user)
        if evacuation.etat != DECIDEE:
            raise ConflictError("Seule une évacuation en cours peut être levée.")
        texte = _precision(motif_code, precision, MOTIFS_LEVEE, "Motif de levée")
        plan = evacuation.plan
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
            journaliser(self.db, user, "EVACUATION_LEVEE", "plan", plan.id, evacuation=evacuation.id, motif=motif_code,
                        **au_nom_de(user, plan.territoire, self.db))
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
        propositions en attente retirées. Les modules reçoivent déjà la levée du plan : pas d'autre notification."""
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
                journaliser(self.db, auteur, "EVACUATION_LEVEE", "plan", plan.id, evacuation=evacuation.id,
                            motif=LEVEE_AVEC_PLAN)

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


__all__ = [
    "EvacuationService", "MOTIFS_LEVEE_TOUS", "lieu", "texte_consignes", "texte_motif",
]
