"""Coordination de l'intervention : la Protection civile et tous les modules engagés (OC-12 C5, D31, BF45).

Choix de l'application (aucun texte ne décrit cette coordination ; demande du PO à la revue du sprint 6, élargie le
05/12 par l'utilisateur : « la coordination, c'est entre tous les modules et la Protection civile ») :
- une coordination par alerte confirmée par la Protection civile ; le module 2 y est associé d'office à la
  confirmation (voir `association.py`) ;
- modules engagés, calculés ici à partir des données, jamais d'une liste en dur (`modules_engages`) : la Protection
  civile (module 1) ; les modules de la case « Intervention » du type qui ont été alertés à la confirmation (routage
  « confirmation », table de l'OC-11) ; le module 2 associé (routage « securite » ou coordination) ; les modules en
  renfort (demande de renfort acceptée) ; tout module qui a une intervention sur l'alerte. Un module demandé en
  renfort qui n'a pas encore répondu n'est pas engagé ;
- la Protection civile (PCO du module 1) pose ou modifie le périmètre de sécurité : un cercle (centre, par défaut le
  lieu du signalement comme pour les renforts, et rayon de 50 m à 10 km) et une consigne courte ; les PCO de tous les
  modules engagés sont prévenus à chaque changement ;
- un fil commun : chaque message porte le module auteur et un type choisi dans une liste (`CATEGORIES` : périmètre,
  fermeture de route, évacuation d'un secteur, point de regroupement, besoin d'appui…). Il va à tous les modules
  engagés, ou à certains d'entre eux (destinataires ciblés). Un message ciblé n'est lu que par le module auteur, les
  modules visés, la Protection civile (qui coordonne) et l'autorité ; il prévient les PCO des modules visés et, si
  l'auteur n'est pas la Protection civile, ceux de la Protection civile. Messages de 1 à 1 000 caractères, jamais
  modifiés ni supprimés ; le journal garde le fait, pas le texte ;
- les zones interdites d'accès sont une autre tâche (D30) ; la fermeture des routes reste une mission de renfort
  demandée par la Protection civile (OC-11) : le fil sert à se coordonner, pas à mobiliser.

Droits (tous vérifiés ici) :
- écrire : le PCO d'un module engagé (dans la commune de l'incident, ou qui a reçu l'alerte en repli, ou qui dirige
  une intervention de son module sur l'alerte) ; le périmètre : la Protection civile seule ;
- lire : ces mêmes PCO. Les PCF (directeurs de module) et l'autorité du territoire (président de l'APC, wali,
  ministre) la lisent seulement quand l'application leur montre déjà la situation, c'est-à-dire une intervention sur
  cette alerte, selon la règle des interventions (`InterventionService.list_for`) : le PCF, les interventions de son
  module sur son territoire et les situations hors de contrôle qui lui sont remontées ; l'autorité, les interventions
  de son territoire. Une alerte seulement confirmée ne leur est pas montrée : la coordination non plus. Un lecteur ne
  voit, dans la coordination, que les interventions que cette même règle lui montre ;
- tout autre compte, dont le PCO d'un module non engagé : 404 (on ne révèle pas l'alerte) ; un lecteur qui veut
  écrire : 403 ;
- seulement pour une alerte confirmée ; plus d'écriture une fois la situation maîtrisée ou close (409).

Lot 1 (18/12) : un signalement d'exercice (créé par le pilote d'un exercice programmé) a sa coordination comme un vrai ;
ses notifications portent « [EXERCICE] » (nature du signalement d'origine, plans/perimetre.py) et l'écran la marque.
"""

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import AUTORITES, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.coordination_securite.association import associer_module_securite, coordination_de
from app.modules.coordination_securite.models import (
    CATEGORIE_DEFAUT,
    CATEGORIES,
    CONSIGNE_MAX,
    MODULE_SECURITE,
    TEXTE_MAX,
    CoordinationSecurite,
    MessageSecurite,
)
from app.modules.interventions.models import DemandeAppui, Intervention
from app.modules.interventions.service import InterventionService
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.signalements.models import Routage, Signalement
from app.modules.signalements.referentiels import Statut
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.territoires.scope import territoires_couverts

# Alertes qui ont une coordination (confirmées), et celles où l'on peut encore écrire (situation en cours).
STATUTS_COORDINATION = {Statut.CONFIRME, Statut.EN_INTERVENTION, Statut.HORS_CONTROLE, Statut.MAITRISE, Statut.CLOS}
STATUTS_ACTIFS = {Statut.CONFIRME, Statut.EN_INTERVENTION, Statut.HORS_CONTROLE}
# Rôle d'un compte dans la coordination : PCO de la Protection civile, du module 2, d'un autre module engagé, ou
# lecteur (PCF, autorité).
SECOURS, SECURITE, MODULE, LECTURE = "secours", "securite", "module", "lecture"
ROLES_ECRITURE = {SECOURS, SECURITE, MODULE}
# Pourquoi un module est engagé (le premier trouvé dans cet ordre).
ENGAGE_SECOURS, ENGAGE_RENFORT, ENGAGE_TYPE, ENGAGE_SECURITE, ENGAGE_INTERVENTION = (
    "secours", "renfort", "type", "securite", "intervention",
)
# Routages qui engagent un module : alerte de la case « Intervention » du type, association du module 2.
_ROUTAGES_ENGAGEANTS = {"confirmation": ENGAGE_TYPE, "securite": ENGAGE_SECURITE}
EXTRAIT_MAX = 140


def _now() -> datetime:
    return datetime.now(UTC)


def _texte(value: object) -> str:
    """Retours à la ligne gardés, blancs en bout de ligne retirés ; 1 à TEXTE_MAX caractères."""
    lignes = [ligne.rstrip() for ligne in str(value or "").replace("\r\n", "\n").split("\n")]
    texte = "\n".join(lignes).strip()
    if not texte:
        raise BusinessRuleError("Le message est vide.")
    if len(texte) > TEXTE_MAX:
        raise BusinessRuleError(f"Le message ne doit pas dépasser {TEXTE_MAX} caractères ({len(texte)} actuellement).")
    return texte


def _extrait(texte: str) -> str:
    ligne = " ".join(texte.split())
    return ligne if len(ligne) <= EXTRAIT_MAX else ligne[: EXTRAIT_MAX - 1].rstrip() + "…"


def numero_auteur(message: MessageSecurite) -> int | None:
    """Numéro du module auteur ; déduit du côté pour un message d'avant l'élargissement (sans `module_id`)."""
    if message.module is not None:
        return message.module.numero
    return {SECOURS: MODULE_SECOURS, SECURITE: MODULE_SECURITE}.get(message.cote)


class CoordinationSecuriteService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        modules = ModuleRepository(db)
        self.secours: Module | None = modules.by_numero(MODULE_SECOURS)
        self.securite: Module | None = modules.by_numero(MODULE_SECURITE)
        # Ce qu'un lecteur voit déjà, par compte : (alertes, interventions). Calculé une seule fois, le service vivant
        # le temps d'une requête (le détail s'en sert pour le rôle, puis pour la liste des interventions).
        self._vues: dict[int, tuple[frozenset[int], frozenset[int]]] = {}
        # Modules engagés, par alerte (même durée de vie).
        self._engages: dict[int, list[tuple[Module, str]]] = {}

    # ------------------------------------------------------------------ qui prend part

    def modules_engages(self, signalement: Signalement) -> list[tuple[Module, str]]:
        """Modules engagés sur l'alerte, par numéro, avec la raison (`ENGAGE_*`). Calculés à partir des données : la
        Protection civile, les renforts acceptés, les modules alertés de la case « Intervention » du type, le module 2
        associé, puis tout module qui a une intervention sur l'alerte."""
        if signalement.id in self._engages:
            return self._engages[signalement.id]
        motifs: dict[int, str] = {}

        def ajouter(module_id: int | None, motif: str) -> None:
            if module_id is not None and module_id not in motifs:
                motifs[module_id] = motif

        if self.secours is not None:
            ajouter(self.secours.id, ENGAGE_SECOURS)
        renforts = self.db.scalars(
            select(DemandeAppui.module_sollicite_id)
            .join(Intervention, DemandeAppui.intervention_id == Intervention.id)
            .where(Intervention.signalement_id == signalement.id, DemandeAppui.etat == "acceptee")
            .order_by(DemandeAppui.id)
        )
        for module_id in renforts:
            ajouter(module_id, ENGAGE_RENFORT)
        routes = self.db.execute(
            select(Routage.module_id, Routage.motif)
            .where(Routage.signalement_id == signalement.id, Routage.motif.in_(_ROUTAGES_ENGAGEANTS))
            .order_by(Routage.id)
        ).all()
        for motif in _ROUTAGES_ENGAGEANTS:  # « confirmation » d'abord : le module 2 de la case reste « type »
            for module_id, motif_route in routes:
                if motif_route == motif:
                    ajouter(module_id, _ROUTAGES_ENGAGEANTS[motif])
        coordination = coordination_de(self.db, signalement)
        if coordination is not None:
            ajouter(coordination.module_id, ENGAGE_SECURITE)
        for intervention in signalement.interventions:
            ajouter(intervention.module_id, ENGAGE_INTERVENTION)
        modules = {m.id: m for m in self.db.scalars(select(Module).where(Module.id.in_(list(motifs))))}
        rows = sorted(
            ((modules[module_id], motif) for module_id, motif in motifs.items() if module_id in modules),
            key=lambda r: (r[0].numero, r[0].id),
        )
        self._engages[signalement.id] = rows
        return rows

    def _ids_engages(self, signalement: Signalement) -> set[int]:
        return {m.id for m, _ in self.modules_engages(signalement)}

    def _pco(self, user: User, signalement: Signalement, module_id: int) -> bool:
        """PCO du module dans la commune, ou qui a reçu l'alerte (repli), ou qui dirige une intervention du module."""
        if user.role_code != RoleCode.RESPONSABLE_MODULE or user.module_id != module_id:
            return False
        return InterventionService.est_pco(user, signalement, module_id) or any(
            i.module_id == module_id and i.responsable_id == user.id for i in signalement.interventions
        )

    def _cote(self, module_id: int) -> str:
        if self.secours is not None and module_id == self.secours.id:
            return SECOURS
        if self.securite is not None and module_id == self.securite.id:
            return SECURITE
        return MODULE

    @staticmethod
    def _lecteur(user: User) -> bool:
        """PCF (directeur d'un module) ou autorité (président de l'APC, wali, ministre) : lecteur possible, si la
        règle des interventions lui montre déjà la situation."""
        return user.role_code == RoleCode.DIRECTEUR_MODULE or user.role_code in AUTORITES

    def _vues_par(self, user: User) -> tuple[frozenset[int], frozenset[int]]:
        """Alertes et interventions que l'application montre déjà au compte : la règle de
        `InterventionService.list_for`, reprise telle quelle (le PCF, son module sur son territoire et les situations
        hors de contrôle qui lui sont remontées ; l'autorité, toutes les interventions de son territoire). Calculées une
        seule fois par compte pendant la requête."""
        if user.id not in self._vues:
            rows = InterventionService(self.db).list_for(user)
            self._vues[user.id] = (frozenset(i.signalement_id for i in rows), frozenset(i.id for i in rows))
        return self._vues[user.id]

    def alertes_vues(self, user: User) -> frozenset[int]:
        """Alertes dont le compte voit déjà une intervention."""
        return self._vues_par(user)[0]

    def interventions_vues(self, user: User) -> frozenset[int]:
        """Identifiants des interventions que le compte voit déjà."""
        return self._vues_par(user)[1]

    def role(self, user: User, signalement: Signalement) -> str | None:
        """« secours », « securite », « module », « lecture » ou None (rien à voir)."""
        if signalement.statut not in STATUTS_COORDINATION or signalement.commune_id is None:
            return None
        if user.role_code == RoleCode.RESPONSABLE_MODULE:
            module_id = user.module_id
            if module_id is None or module_id not in self._ids_engages(signalement):
                return None
            return self._cote(module_id) if self._pco(user, signalement, module_id) else None
        if not self._lecteur(user):
            return None
        # PCF et autorité : seulement une situation que l'application leur montre déjà (une intervention sur l'alerte).
        return LECTURE if signalement.id in self.alertes_vues(user) else None

    def interventions(self, user: User, signalement: Signalement, role: str) -> list[Intervention]:
        """Interventions des modules sur l'alerte ; un lecteur n'y voit que celles qu'on lui montre déjà."""
        rows = list(signalement.interventions)
        if role == LECTURE:
            vues = self.interventions_vues(user)
            rows = [i for i in rows if i.id in vues]
        return rows

    def pco_du_module(self, signalement: Signalement, module: Module | None) -> list[User]:
        """PCO d'un module : ceux de la commune, ceux qui ont reçu l'alerte, ceux qui dirigent une intervention."""
        if module is None:
            return []
        routes = self.db.scalars(
            select(Routage).where(Routage.signalement_id == signalement.id, Routage.module_id == module.id)
        )
        candidats = [r.destinataire for r in routes]
        candidats += self.users.active({RoleCode.RESPONSABLE_MODULE}, {module.id}, {signalement.commune_id})
        candidats += [i.responsable for i in signalement.interventions if i.module_id == module.id]
        uniques = {
            u.id: u for u in candidats
            if u is not None and u.actif and u.role_code == RoleCode.RESPONSABLE_MODULE and u.module_id == module.id
        }
        return sorted(uniques.values(), key=lambda u: (u.nom_complet, u.id))

    # Ancien nom (un côté = un module) : gardé pour les appels existants.
    pco_du_cote = pco_du_module

    def _pco_des(self, signalement: Signalement, modules: list[Module], sauf: User) -> list[User]:
        dest: dict[int, User] = {}
        for module in modules:
            for u in self.pco_du_module(signalement, module):
                if u.id != sauf.id:
                    dest.setdefault(u.id, u)
        return list(dest.values())

    # ------------------------------------------------------------------ messages visibles

    def message_visible(self, user: User, message: MessageSecurite) -> bool:
        """Un message à tous est lu par tous ; un message ciblé par le module auteur, les modules visés, la Protection
        civile (PCO et PCF du module 1, qui coordonne) et l'autorité."""
        if not message.destinataires or user.role_code in AUTORITES:
            return True
        numero = user.module.numero if user.module is not None else None
        if numero is None:
            return False
        return numero == MODULE_SECOURS or numero == numero_auteur(message) or numero in message.destinataires

    def fil(self, user: User, coordination: CoordinationSecurite | None) -> list[MessageSecurite]:
        if coordination is None:
            return []
        return [m for m in coordination.messages if self.message_visible(user, m)]

    # ------------------------------------------------------------------ lecture

    def _signalement(self, signalement_id: int) -> Signalement:
        signalement = self.db.get(Signalement, signalement_id)
        if signalement is None:
            raise NotFoundError("Coordination de l'intervention introuvable.")
        return signalement

    def lire(self, signalement_id: int, user: User) -> tuple[Signalement, CoordinationSecurite | None, str]:
        signalement = self._signalement(signalement_id)
        role = self.role(user, signalement)
        if role is None:
            # Même réponse qu'un identifiant inexistant : on ne révèle pas les alertes des autres.
            raise NotFoundError("Coordination de l'intervention introuvable.")
        return signalement, coordination_de(self.db, signalement), role

    def lister(
        self, user: User, limit: int | None = None, offset: int = 0
    ) -> list[tuple[Signalement, CoordinationSecurite | None, str]]:
        """Alertes confirmées où le compte prend part (PCO d'un module engagé) ou qu'il peut lire (PCF, autorité,
        quand une intervention sur l'alerte leur est déjà montrée)."""
        # Un signalement regroupé n'a pas sa propre coordination : elle est sur le principal de sa carte.
        stmt = select(Signalement).where(Signalement.statut.in_(STATUTS_COORDINATION), Signalement.principal_id.is_(None))
        if user.role_code == RoleCode.RESPONSABLE_MODULE:
            if user.module_id is None:
                return []
            stmt = stmt.where(or_(
                Signalement.commune_id.in_(territoires_couverts(self.db, user)),
                Signalement.id.in_(select(Routage.signalement_id).where(Routage.destinataire_id == user.id)),
                Signalement.id.in_(select(Intervention.signalement_id).where(Intervention.responsable_id == user.id)),
            ))
        elif self._lecteur(user):
            vues = self.alertes_vues(user)
            if not vues:
                return []
            stmt = stmt.where(Signalement.id.in_(vues))
        else:
            return []
        rows = []
        for signalement in self.db.scalars(stmt.order_by(Signalement.cree_le.desc(), Signalement.id.desc())):
            role = self.role(user, signalement)
            if role is not None:
                rows.append((signalement, role))
        if limit is not None:
            rows = rows[offset:offset + limit]
        return [(s, coordination_de(self.db, s), role) for s, role in rows]

    # ------------------------------------------------------------------ écriture

    def _pour_ecrire(self, signalement_id: int, user: User, roles: set[str], refus: str) -> tuple[Signalement, str]:
        signalement, _, role = self.lire(signalement_id, user)
        if role not in roles:
            raise PermissionDeniedError(refus)
        if signalement.statut not in STATUTS_ACTIFS:
            raise ConflictError(f"La situation {signalement.reference} est maîtrisée ou close : la coordination est terminée.")
        return signalement, role

    def _coordination(self, signalement: Signalement) -> CoordinationSecurite:
        coordination = associer_module_securite(self.db, signalement)
        if coordination is None:
            raise ConflictError("Le module 2 « Sécurité et ordre public » n'existe pas dans le référentiel.")
        return coordination

    def _cibles(self, signalement: Signalement, user: User, destinataires: list[int] | None) -> list[int] | None:
        """Numéros des modules visés, vérifiés : modules engagés, autres que celui de l'auteur. None : tous."""
        if not destinataires:
            return None
        engages = {m.numero for m, _ in self.modules_engages(signalement)}
        numeros = sorted(set(destinataires))
        hors = [n for n in numeros if n not in engages]
        if hors:
            raise BusinessRuleError(
                f"Module(s) {', '.join(str(n) for n in hors)} non engagé(s) sur cette intervention : "
                "choisissez parmi les modules engagés."
            )
        mien = user.module.numero if user.module is not None else None
        numeros = [n for n in numeros if n != mien]
        if not numeros:
            raise BusinessRuleError("Choisissez au moins un module engagé autre que le vôtre.")
        return numeros

    def ecrire(
        self,
        signalement_id: int,
        user: User,
        texte: str,
        categorie: str | None = None,
        destinataires: list[int] | None = None,
    ) -> MessageSecurite:
        """Message d'un PCO engagé à tous les modules engagés, ou à certains ; les PCO visés sont prévenus (et la
        Protection civile, quand l'auteur est un autre module)."""
        signalement, role = self._pour_ecrire(
            signalement_id, user, ROLES_ECRITURE,
            "Seuls les PCO de la Protection civile et des modules engagés échangent sur cette intervention.",
        )
        propre = _texte(texte)
        code = categorie or CATEGORIE_DEFAUT
        if code not in CATEGORIES:
            raise BusinessRuleError("Type de message inconnu : choisissez-le dans la liste.")
        cibles = self._cibles(signalement, user, destinataires)
        engages = [m for m, _ in self.modules_engages(signalement)]
        with atomic(self.db):
            coordination = self._coordination(signalement)
            # Par la relation : le fil déjà chargé reçoit aussi le message (la session ne recharge pas après commit).
            message = MessageSecurite(
                coordination=coordination, auteur_id=user.id, cote=role, texte=propre, module_id=user.module_id,
                categorie=code, destinataires=cibles,
            )
            self.db.add(message)
            self.db.flush()
            vises = [m for m in engages if m.numero in cibles] if cibles else list(engages)
            if role != SECOURS and self.secours is not None and self.secours not in vises:
                vises.append(self.secours)  # la Protection civile coordonne : elle est toujours prévenue
            module = user.module
            de = "de la Protection civile" if role == SECOURS else f"du module {module.numero} ({module.nom})"
            notifier(
                self.db, self._pco_des(signalement, vises, user), Evenement.MESSAGE_SECURITE,
                f"{CATEGORIES[code]} — message du PCO {de}"
                + (" (ciblé)" if cibles else "")
                + f" — {signalement.reference} ({signalement.commune}) : « {_extrait(propre)} »",
                "signalement", signalement.id,
            )
            # Le journal garde le fait, jamais le texte du message.
            journaliser(
                self.db, user, "MESSAGE_SECURITE", "signalement", signalement.id,
                coordination=coordination.id, message=message.id, cote=role, module=module.numero, categorie=code,
                destinataires=cibles, longueur=len(propre),
            )
        self.db.refresh(message)
        return message

    def definir_perimetre(
        self,
        signalement_id: int,
        user: User,
        rayon_m: int,
        lat: float | None = None,
        lng: float | None = None,
        consigne: str | None = None,
    ) -> CoordinationSecurite:
        """La Protection civile pose ou modifie le périmètre de sécurité ; les PCO des modules engagés sont prévenus."""
        signalement, _ = self._pour_ecrire(
            signalement_id, user, {SECOURS}, "Seule la Protection civile définit le périmètre de sécurité."
        )
        if (lat is None) != (lng is None):
            raise BusinessRuleError("Le centre du périmètre est incomplet.")
        if lat is None:
            if signalement.latitude is None or signalement.longitude is None:
                raise BusinessRuleError("Le signalement n'a pas de position : indiquez le centre du périmètre.")
            lat, lng = signalement.latitude, signalement.longitude
        consigne = " ".join((consigne or "").split()) or None
        if consigne is not None and len(consigne) > CONSIGNE_MAX:
            raise BusinessRuleError(f"La consigne ne doit pas dépasser {CONSIGNE_MAX} caractères.")
        engages = [m for m, _ in self.modules_engages(signalement)]
        with atomic(self.db):
            coordination = self._coordination(signalement)
            nouveau = (lat, lng, rayon_m, consigne)
            ancien = (
                coordination.perimetre_lat, coordination.perimetre_lng,
                coordination.perimetre_rayon_m, coordination.perimetre_consigne,
            )
            if nouveau == ancien:
                return coordination  # rien n'a changé : personne n'est dérangé
            premier = coordination.perimetre_rayon_m is None
            coordination.perimetre_lat, coordination.perimetre_lng = lat, lng
            coordination.perimetre_rayon_m, coordination.perimetre_consigne = rayon_m, consigne
            coordination.perimetre_maj_le = _now()
            coordination.perimetre_maj_par_id = user.id
            notifier(
                self.db, self._pco_des(signalement, engages, user), Evenement.PERIMETRE_SECURITE,
                f"Périmètre de sécurité {'défini' if premier else 'modifié'} par la Protection civile — "
                f"{signalement.reference} ({signalement.commune}) : rayon de {rayon_m} m"
                + (f". Consigne : {consigne}" if consigne else "") + ".",
                "signalement", signalement.id,
            )
            journaliser(
                self.db, user, "PERIMETRE_SECURITE", "signalement", signalement.id,
                coordination=coordination.id, premier=premier, rayon_m=rayon_m, lat=lat, lng=lng,
                consigne=consigne is not None, modules=[m.numero for m in engages],
            )
        self.db.refresh(coordination)
        return coordination
