"""OC-13 C1 (D37) : points de situation du PCO au PCF pendant un plan déclenché, rappel et retard.

Décret 19-59, art. 32 (wilaya) et 39 (commune) : le directeur du PCO « rend compte régulièrement au directeur du PCF
de l'évolution de la situation » ; art. 31 et 38 : le PCO est dirigé par la Protection civile. Le contenu du point,
l'intervalle (réglé par l'administrateur, 30 minutes par défaut), le rappel et le retard sont des choix de
l'application (OC-13). Des chiffres seulement, aucun nom de personne (choix de l'application ; loi 25-11).

Droits, contrôlés ici :
- envoyer : le PCO (responsable) d'un module mobilisé sur le plan, du territoire du plan ou d'une commune qu'il
  contient, tant que le plan est déclenché ; le PCO de la wilaya lit les points de son module sur un plan communal,
  mais ne les envoie pas (403). Pour la Protection civile (module 1), son directeur l'envoie aussi : c'est lui qui
  dirige le PCO (art. 31 et 38), son suppléant l'envoie par délégation. Le directeur d'un autre module ne l'envoie pas ;
- lire tous les points et le bilan : l'autorité du territoire du plan ou d'un niveau supérieur, et le PCF d'un module
  mobilisé sur le plan ;
- un PCO ne lit que les points de son module.

Contenu (choix de l'OC-13, sans texte libre seul) : les cinq chiffres ; les moyens engagés, choisis dans l'inventaire
du module (table moyens, où sont aussi inscrits les moyens du plan ORSEC en vigueur) avec la quantité engagée (au plus
la quantité recensée ; un moyen indisponible ne s'engage pas) ; les besoins, c'est-à-dire l'aide attendue d'un autre
module : module visé, missions prédéfinies de ce module (les phrases des renforts, OC-11, selon le type de catastrophe
du plan) et précision dictée (obligatoire si aucune mission n'est choisie, par exemple pour un module sans phrase
prédéfinie). L'inventaire n'est pas modifié : engager un moyen dans un point ne change pas son état.

Prévenus de chaque point : le PCF du module. L'autorité du plan et son représentant en cours reçoivent aussi, en message
court, chaque point de la Protection civile et, en relèvement (Protection civile libérée), chaque point reçu ; ils sont
prévenus de chaque retard (elle dirige le PCF, art. 29 et 36).

Automatique (tâche périodique) : si le PCO de la Protection civile du territoire du plan n'a envoyé aucun point depuis
un intervalle (ou depuis le déclenchement), il reçoit un rappel, au plus un par intervalle (sur un plan de wilaya, les
points des PCO communaux ne remplacent pas le sien) ; au-delà de deux intervalles, son PCF est prévenu du retard, une
fois tant qu'aucun nouveau point n'arrive. Un rappel ou un retard n'est compté et journalisé que s'il a atteint au
moins un destinataire.

L1 (11/12) : l'intervalle dépend du rythme du plan (plans/delais.py, choix de l'OC-13) : 15 min pour un plan critique
en urgence, 30 min en urgence normale, 120 min en relèvement (qui prime). En relèvement, la Protection civile est
libérée (aucun type ne la garde pour cette phase) : chaque module mobilisé rend alors compte lui-même, au délai du
relèvement ; son PCO (territoire du plan) reçoit le rappel et son PCF le retard, une fois par période et par module
(colonnes de la mobilisation). Choix de l'application : sans cela, le délai du relèvement ne servirait à rien.

L6 (correction du 11/12, partie hébergement soumise à un OC) : l'occupation des sites d'hébergement provisoire ouverts
pour le plan, tenue par le PCO du module 7 (hebergement/), est reprise : dans le formulaire du PCO du module 7 (à côté
du chiffre « hébergés », qu'il peut reprendre), dans le message et le journal de son point, et dans le bilan du plan.
Le chiffre « hébergés » du point reste saisi par le PCO (des sinistrés peuvent être hébergés hors des sites recensés,
par exemple chez des proches) : l'application ne le remplace pas d'office (choix de l'application).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.moyens.repository import MoyenRepository
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.delais import REGIME_LIBELLE, delai_point_situation, regime
from app.modules.plans.destinataires import autorites_crise, conduit_crise
from app.modules.plans.models import Plan, PointSituation, PointSituationBesoin, PointSituationMoyen
from app.modules.plans.repository import PlanRepository
from app.modules.renforts.referentiel import Suggestion, suggestions
from app.modules.signalements.routage import MODULE_SECOURS

# Module « hébergement provisoire » de l'application (fiche 06) ; même valeur que hebergement/models.py.
NUMERO_MODULE_HEBERGEMENT = 7
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

CHIFFRES = ("deces", "blesses", "disparus", "sinistres", "heberges")


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    """SQLite renvoie des dates sans fuseau : on les considère en UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def est_directeur_pco(user: User) -> bool:
    """Directeur de la Protection civile : il dirige le PCO (décret 19-59, art. 31 pour la wilaya, 38 pour la commune)."""
    return user.role_code == RoleCode.DIRECTEUR_MODULE and user.module is not None and user.module.numero == MODULE_SECOURS


def _initiale(texte: str) -> str:
    return texte[:1].lower() + texte[1:]


def resume_moyens(point: PointSituation) -> str:
    """« 2 × Camion-citerne, 1 × Motopompe » (sans la précision dictée, texte libre)."""
    return ", ".join(f"{m.quantite} × {m.libelle}" for m in point.moyens_lignes)


def resume_besoins(point: PointSituation) -> str:
    """« module 3 (Envoyez une ambulance… ; Préparez l'accueil…), module 8 (précision) » : les missions choisies ; un
    module sans mission choisie est cité seul (sa précision dictée est du texte libre, non reprise)."""
    parties = []
    for b in point.besoins_lignes:
        missions = " ; ".join(m["texte"].rstrip(".") for m in b.missions or [])
        parties.append(f"module {b.module.numero}" + (f" ({missions})" if missions else " (voir la précision)"))
    return ", ".join(parties)


class PointSituationService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)
        self.users = UserRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)
        # Suite 4, tâche 30 : territoires concernés par compte, calculés une fois pour la durée du service (une requête).
        self._concernes: dict[int, set[int]] = {}

    # ------------------------------------------------------------------ droits

    def _plan(self, plan_id: int) -> Plan:
        plan = self.repo.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        return plan

    def _plan_lisible(self, plan_id: int, user: User) -> Plan:
        """Même portée que la lecture des plans : son territoire, ce qu'il contient et les niveaux supérieurs."""
        plan = self._plan(plan_id)
        if user.role_code != RoleCode.MINISTRE:
            if user.id not in self._concernes:
                self._concernes[user.id] = territoires_concernes(self.db, user)
            if plan.territoire_id not in self._concernes[user.id]:
                raise NotFoundError("Plan introuvable.")
        return plan

    def _territoires_module(self, plan: Plan) -> set[int]:
        """Où sont les comptes de module concernés : la commune et sa wilaya, ou la wilaya et ses communes."""
        territoire = plan.territoire
        if plan.niveau == "commune":
            return {territoire.id} | ({territoire.parent_id} if territoire.parent_id else set())
        return self.territoires.descendant_ids(territoire)

    @staticmethod
    def _mobilise(plan: Plan, module_id: int, actif_seulement: bool) -> bool:
        return any(mm.module_id == module_id and (mm.libere_le is None or not actif_seulement) for mm in plan.modules)

    def _est_autorite(self, user: User, plan: Plan) -> bool:
        return any(conduit_crise(user, t, self.db) for t in [plan.territoire, *self.territoires.ancestors(plan.territoire)])

    def _lecteur(self, user: User, plan: Plan) -> int | None:
        """None : lit tous les points ; un identifiant de module : ne lit que ce module. Sinon, refus."""
        if self._est_autorite(user, plan):
            return None
        if (
            user.role_code in (RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE)
            and user.module_id is not None
            and user.territoire_id in self._territoires_module(plan)
            and self._mobilise(plan, user.module_id, actif_seulement=False)
        ):
            return None if user.role_code == RoleCode.DIRECTEUR_MODULE else user.module_id
        raise PermissionDeniedError("Les points de situation de ce plan sont réservés à l'autorité et aux modules mobilisés.")

    # ------------------------------------------------------------------ destinataires

    def pcf_de(self, plan: Plan, module_id: int, territoire: Territoire) -> list[User]:
        """PCF à prévenir : directeur du module au niveau du plan, sinon sur le territoire du PCO puis sa wilaya ;
        à défaut, celui de la Protection civile (même logique que pour les interventions)."""
        territoires = list(dict.fromkeys(
            [plan.territoire_id, territoire.id] + ([territoire.parent_id] if territoire.parent_id else [])
        ))
        secours = self.modules.by_numero(MODULE_SECOURS)
        for mid in dict.fromkeys([module_id] + ([secours.id] if secours else [])):
            for territoire_id in territoires:
                pcf = self.users.active({RoleCode.DIRECTEUR_MODULE}, {mid}, {territoire_id})
                if pcf:
                    return pcf
        return []

    def pco_secours(self, plan: Plan) -> list[User]:
        """PCO de la Protection civile du territoire du plan, le seul à qui le rappel sert. Pas de repli sur celui de la
        wilaya pour un plan communal : il n'y envoie pas de point (voir envoyer). Le directeur reçoit le rappel s'il est
        dans la tente du PCO, ou si aucun suppléant ne tient le PCO à sa place."""
        from app.modules.postes_commandement.models import PosteCommandement, PresenceTente

        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is None:
            return []
        pcos = self.users.active({RoleCode.RESPONSABLE_MODULE}, {secours.id}, {plan.territoire_id})
        directeurs = self.users.active({RoleCode.DIRECTEUR_MODULE}, {secours.id}, {plan.territoire_id})
        if not pcos or not directeurs:
            return pcos or directeurs
        presents = set(self.db.scalars(
            select(PresenceTente.pco_id).join(PosteCommandement, PosteCommandement.id == PresenceTente.poste_id)
            .where(PresenceTente.plan_id == plan.id, PresenceTente.depart_le.is_(None),
                   PosteCommandement.territoire_id == plan.territoire_id)
        ))
        return pcos + [d for d in directeurs if d.id in presents]

    def autorites_prevenues(self, plan: Plan, *deja: User) -> list[User]:
        """Autorité du plan et son représentant en cours, sans l'auteur ni les comptes déjà prévenus."""
        exclus = {u.id for u in deja}
        return [u for u in autorites_crise(self.db, plan.territoire) if u.id not in exclus]

    # ------------------------------------------------------------------ envoi

    def _auteur(self, plan_id: int, pco: User) -> Plan:
        """Plan sur lequel ce PCO peut envoyer un point (mêmes règles pour le formulaire et l'envoi)."""
        plan = self._plan(plan_id)
        if (
            (pco.role_code != RoleCode.RESPONSABLE_MODULE and not est_directeur_pco(pco))
            or pco.module_id is None or pco.territoire is None
        ):
            raise PermissionDeniedError("Seul le PCO d'un module mobilisé envoie un point de situation.")
        if pco.territoire_id not in self.territoires.descendant_ids(plan.territoire):
            if pco.territoire_id in self._territoires_module(plan):
                # PCO de la wilaya sur un plan communal : il lit le plan et les points de son module, sans y écrire.
                raise PermissionDeniedError("Le point de situation est envoyé par le PCO du territoire du plan.")
            raise NotFoundError("Plan introuvable.")
        if not plan.actif:
            raise ConflictError("Ce plan est levé : il ne reçoit plus de point de situation.")
        if not self._mobilise(plan, pco.module_id, actif_seulement=True):
            raise PermissionDeniedError("Votre module n'est pas mobilisé sur ce plan.")
        return plan

    def moyens_recenses(self, pco: User) -> list:
        """Inventaire du module du PCO sur son territoire (et ses communes pour un PCO de wilaya), comme l'écran des
        moyens (moyens/service.py, list_for)."""
        return MoyenRepository(self.db).list(self.territoires.descendant_ids(pco.territoire), pco.module_id)

    def _modules_visables(self, pco: User) -> list[Module]:
        return [m for m in self.modules.list() if m.id != pco.module_id]

    def occupation_hebergement(self, plan: Plan, territoire_ids: set[int] | None = None) -> dict | None:
        """L6 (partie OC) : totaux des sites d'hébergement ouverts pour le plan. Sans la partie hébergement (OC
        refusé et retiré), rien."""
        try:
            from app.modules.hebergement.occupation import occupation_du_plan
        except ImportError:  # pragma: no cover - partie OC retirée
            return None
        return occupation_du_plan(self.db, plan.id, territoire_ids)

    def _occupation_du_pco(self, plan: Plan, pco: User) -> dict | None:
        """Occupation des sites du territoire du PCO (et de ses communes), pour le seul PCO du module 7."""
        if pco.module is None or pco.module.numero != NUMERO_MODULE_HEBERGEMENT:
            return None
        return self.occupation_hebergement(plan, set(self.territoires.descendant_ids(pco.territoire)))

    @staticmethod
    def missions_de(module: Module, plan: Plan) -> list[Suggestion]:
        """Missions prédéfinies d'un module pour le type de catastrophe du plan (phrases des renforts, OC-11)."""
        return suggestions(module.numero, plan.type_code)

    def options(self, plan_id: int, pco: User) -> dict:
        """Listes du formulaire : moyens recensés du module, autres modules et leurs missions prédéfinies."""
        plan = self._auteur(plan_id, pco)
        actifs = {mm.module_id for mm in plan.modules if mm.libere_le is None}
        return {
            "type_code": plan.type_code,
            "hebergement": self._occupation_du_pco(plan, pco),
            "moyens": self.moyens_recenses(pco),
            "modules": [
                {"module": m, "mobilise": m.id in actifs, "missions": self.missions_de(m, plan)}
                for m in sorted(self._modules_visables(pco), key=lambda m: (m.id not in actifs, m.numero))
            ],
        }

    def _moyens(self, pco: User, lignes: list[dict]) -> list[PointSituationMoyen]:
        """Moyens engagés : chacun une fois, du module et du territoire du PCO, disponible ou déjà engagé, quantité de 1
        à la quantité recensée."""
        recenses = {m.id: m for m in self.moyens_recenses(pco)}
        vus: set[int] = set()
        out = []
        for ligne in lignes:
            moyen = recenses.get(int(ligne["moyen_id"]))
            if moyen is None:
                raise BusinessRuleError("Un moyen choisi n'est pas recensé dans votre module sur votre territoire.")
            if moyen.id in vus:
                raise BusinessRuleError(f"Le moyen « {moyen.designation} » est choisi deux fois.")
            vus.add(moyen.id)
            quantite = int(ligne["quantite"])
            if quantite < 1:
                raise BusinessRuleError("La quantité engagée d'un moyen doit être d'au moins 1.")
            if quantite > (moyen.quantite or 1):
                raise BusinessRuleError(
                    f"« {moyen.designation} » : {quantite} engagé(s), mais {moyen.quantite or 1} recensé(s) seulement."
                )
            if moyen.etat == "indisponible":
                raise BusinessRuleError(f"« {moyen.designation} » est indisponible : il ne peut pas être engagé.")
            out.append(PointSituationMoyen(moyen_id=moyen.id, libelle=moyen.designation[:120], type=moyen.type,
                                           quantite=quantite))
        return out

    def _besoins(self, plan: Plan, pco: User, lignes: list[dict]) -> list[PointSituationBesoin]:
        """Besoins : un module visé existant, autre que celui du PCO, une fois par point ; missions prédéfinies de ce
        module pour le type du plan, chacune une fois ; au moins une mission ou une précision (3 caractères)."""
        par_numero = {m.numero: m for m in self.modules.list()}
        vus: set[int] = set()
        out = []
        for ligne in lignes:
            module = par_numero.get(int(ligne["module_numero"]))
            if module is None:
                raise BusinessRuleError("Module visé introuvable.")
            if module.id == pco.module_id:
                raise BusinessRuleError("Un besoin s'adresse à un autre module que le vôtre.")
            if module.numero in vus:
                raise BusinessRuleError(f"Le module {module.numero} est visé deux fois : regroupez ses missions.")
            vus.add(module.numero)
            proposees = {s.code: s for s in self.missions_de(module, plan)}
            codes = list(ligne.get("missions") or [])
            if len(set(codes)) != len(codes):
                raise BusinessRuleError(f"Une mission du module {module.numero} est choisie deux fois.")
            inconnues = [c for c in codes if c not in proposees]
            if inconnues:
                raise BusinessRuleError(f"Mission inconnue pour le module {module.numero} et ce type de catastrophe.")
            precision = (ligne.get("precision") or "").strip()
            if not codes and len(precision) < 3:
                raise BusinessRuleError(
                    f"Besoin envers le module {module.numero} : choisissez une mission ou précisez l'aide attendue."
                )
            out.append(PointSituationBesoin(
                module_id=module.id, precision=precision[:500],
                missions=[{"code": c, "texte": proposees[c].texte} for c in codes],
            ))
        return out

    def envoyer(self, plan_id: int, pco: User, donnees: dict) -> PointSituation:
        plan = self._auteur(plan_id, pco)
        chiffres = {k: int(donnees.get(k) or 0) for k in CHIFFRES}
        if any(v < 0 for v in chiffres.values()):
            raise ConflictError("Les chiffres d'un point de situation ne peuvent pas être négatifs.")
        moyens = self._moyens(pco, donnees.get("moyens") or [])
        besoins = self._besoins(plan, pco, donnees.get("besoins_modules") or [])
        precision = (donnees.get("precision_moyens") or "").strip()[:500]
        hebergement = self._occupation_du_pco(plan, pco)
        with atomic(self.db):
            point = PointSituation(
                plan_id=plan.id, module_id=pco.module_id, territoire_id=pco.territoire_id, auteur_id=pco.id,
                moyens_engages=precision, besoins="", **chiffres,
            )
            point.moyens_lignes = moyens
            point.besoins_lignes = besoins
            point = self.repo.add(point)
            module = point.module
            message = (
                f"Point de situation du module {module.numero} ({module.nom}, {pco.territoire.nom}) — "
                f"{_initiale(plan.libelle)} : {chiffres['deces']} décès, {chiffres['blesses']} blessés, "
                f"{chiffres['disparus']} disparus, {chiffres['sinistres']} sinistrés, {chiffres['heberges']} hébergés."
                + (f" Moyens engagés : {resume_moyens(point)}." if point.moyens_lignes else "")
                + (f" Besoins : {resume_besoins(point)}." if point.besoins_lignes else "")
                + (
                    f" Sites d'hébergement ouverts : {hebergement['sites_ouverts']}, occupation "
                    f"{hebergement['occupation']} / {hebergement['capacite']} place(s)."
                    if hebergement else ""
                )
            )
            pcf = [u for u in self.pcf_de(plan, pco.module_id, pco.territoire) if u.id != pco.id]
            notifier(self.db, pcf, Evenement.POINT_SITUATION, message, "plan", plan.id, exercice=plan.exercice)
            secours = self.modules.by_numero(MODULE_SECOURS)
            releve = plan.phase == "rehabilitation" and not (
                secours is not None and self._mobilise(plan, secours.id, actif_seulement=True)
            )
            if module.numero == MODULE_SECOURS or releve:
                if module.numero == MODULE_SECOURS:
                    court = (
                        f"{plan.libelle} : point de situation de la Protection civile ({pco.territoire.nom}) — "
                        f"{chiffres['deces']} décès, {chiffres['blesses']} blessés, {chiffres['disparus']} disparus, "
                        f"{chiffres['sinistres']} sinistrés, {chiffres['heberges']} hébergés."
                    )
                else:
                    court = (
                        f"{plan.libelle} : point de situation du module {module.numero} ({pco.territoire.nom}) — "
                        f"{chiffres['deces']} décès, {chiffres['blesses']} blessés, {chiffres['disparus']} disparus, "
                        f"{chiffres['sinistres']} sinistrés, {chiffres['heberges']} hébergés."
                    )
                notifier(self.db, self.autorites_prevenues(plan, pco, *pcf), Evenement.POINT_SITUATION, court, "plan",
                         plan.id, exercice=plan.exercice)
            journaliser(self.db, pco, "POINT_SITUATION", "plan", plan.id, point=point.id, module=module.numero,
                        territoire=pco.territoire.nom, **chiffres,
                        moyens=[{"moyen": m.moyen_id, "quantite": m.quantite} for m in point.moyens_lignes],
                        besoins=[b.module.numero for b in point.besoins_lignes],
                        **({"hebergement": {k: v for k, v in hebergement.items() if k != "maj_le"}} if hebergement else {}))
        self.db.refresh(point)
        return point

    # ------------------------------------------------------------------ lecture

    def _points(self, plan: Plan, module_id: int | None = None):
        stmt = select(PointSituation).where(PointSituation.plan_id == plan.id)
        if module_id is not None:
            stmt = stmt.where(PointSituation.module_id == module_id)
        return stmt.order_by(PointSituation.cree_le.desc(), PointSituation.id.desc())

    def lister(self, plan_id: int, user: User, limit: int | None = None, offset: int = 0) -> list[PointSituation]:
        """Du plus récent au plus ancien."""
        plan = self._plan_lisible(plan_id, user)
        stmt = self._points(plan, self._lecteur(user, plan))
        if limit is not None:
            stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def intervalle_minutes(self, plan: Plan) -> int:
        """Délai attendu entre deux points de la Protection civile pour ce plan (rythme : gravité et phase)."""
        with atomic(self.db):
            return delai_point_situation(self.repo.parametres(), plan)

    def dernier_point_secours(self, plan: Plan) -> PointSituation | None:
        """Dernier point du PCO de la Protection civile du territoire du plan, le seul que le rappel vise : c'est lui
        qui dirige le PCO du plan (décret 19-59, art. 31 pour la wilaya, 38 pour la commune) et rend compte au PCF
        (art. 32 et 39). Sur un plan de wilaya, les points des PCO communaux de la Protection civile restent dans le
        bilan (derniers points), mais ne comptent ni pour le rappel ni pour le retard."""
        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is None:
            return None
        stmt = self._points(plan, secours.id).where(PointSituation.territoire_id == plan.territoire_id)
        return self.db.scalars(stmt.limit(1)).first()

    def retard_minutes(self, plan: Plan, dernier: PointSituation | None, intervalle: int, now: datetime) -> int | None:
        """Minutes au-delà de l'intervalle depuis le dernier point de la Protection civile (ou le déclenchement) ;
        None pour un plan levé ou quand la Protection civile n'est plus mobilisée (relèvement). L1 : le délai suit le
        rythme du plan (gravité, phase)."""
        secours = self.modules.by_numero(MODULE_SECOURS)
        if not plan.actif or secours is None or not self._mobilise(plan, secours.id, actif_seulement=True):
            return None
        reference = _aware(dernier.cree_le if dernier else plan.declenche_le)
        ecoule = (now - reference).total_seconds() / 60
        return max(0, int(ecoule - intervalle))

    def modules_en_retard(self, plan: Plan, now: datetime | None = None) -> set[int]:
        """Suite 11, tâche 88 (tableau des modules trié par urgence) : modules dont le point de situation est en
        retard, selon les règles du rappel (inchangées) : en urgence, seulement la Protection civile du territoire du
        plan ; en relèvement, chaque module mobilisé (son PCO du territoire du plan). Retard : plus d'un intervalle
        depuis le dernier point (ou depuis le déclenchement)."""
        if not plan.actif:
            return set()
        now = now or _now()
        intervalle = self.intervalle_minutes(plan)
        en_retard: set[int] = set()
        if regime(plan) != "releve":
            secours = self.modules.by_numero(MODULE_SECOURS)
            retard = self.retard_minutes(plan, self.dernier_point_secours(plan), intervalle, now)
            if secours is not None and retard:
                en_retard.add(secours.id)
            return en_retard
        for mm in plan.modules:
            if mm.libere_le is not None:
                continue
            dernier = self.db.scalars(
                self._points(plan, mm.module_id).where(PointSituation.territoire_id == plan.territoire_id).limit(1)
            ).first()
            reference = _aware(dernier.cree_le if dernier else (mm.mobilise_le or plan.declenche_le))
            if (now - reference).total_seconds() / 60 > intervalle:
                en_retard.add(mm.module_id)
        return en_retard

    def bilan(self, plan_id: int, user: User, now: datetime | None = None) -> dict:
        """Dernier point de chaque module (et de chaque territoire, pour un plan de wilaya) et retard du PCO de la
        Protection civile du territoire du plan. Réservé à l'autorité et aux PCF des modules mobilisés."""
        plan = self._plan_lisible(plan_id, user)
        if self._lecteur(user, plan) is not None:
            raise PermissionDeniedError("Le bilan du plan est réservé à l'autorité et aux PCF des modules mobilisés.")
        return self.donnees_bilan(plan, now)

    def donnees_bilan(self, plan: Plan, now: datetime | None = None) -> dict:
        """Le bilan d'un plan, sans contrôle de droits : pour la route ci-dessus (droits vérifiés) et pour le point
        envoyé au niveau supérieur (OC-13 C5, D41, tâche périodique)."""
        derniers: dict[tuple[int, int], PointSituation] = {}
        for point in self.db.scalars(self._points(plan)):
            derniers.setdefault((point.module_id, point.territoire_id), point)
        points = sorted(derniers.values(), key=lambda p: (p.module.numero, p.territoire.nom))
        secours = self.dernier_point_secours(plan)
        intervalle = self.intervalle_minutes(plan)
        return {
            "plan": plan,
            "phase": plan.phase,
            "gravite": plan.gravite or "normale",
            "regime": regime(plan),
            "intervalle_minutes": intervalle,
            "protection_civile": secours,
            "derniers_points": points,
            "retard_minutes": self.retard_minutes(plan, secours, intervalle, now or _now()),
            # L6 (partie OC) : occupation des sites d'hébergement ouverts pour le plan (tous ses territoires).
            "hebergement": self.occupation_hebergement(plan),
        }

    # ------------------------------------------------------------------ rappel et retard (tâche périodique)

    def rappeler(self, now: datetime | None = None) -> list[tuple[int, str]]:
        """Renvoie (plan, « rappel » ou « retard ») pour chaque rappel ou retard parvenu à au moins un destinataire."""
        now = now or _now()
        envoyes: list[tuple[int, str]] = []
        with atomic(self.db):
            secours = self.modules.by_numero(MODULE_SECOURS)
            if secours is None:
                return envoyes
            params = self.repo.parametres()
            for plan in self.repo.actives():
                if not self._mobilise(plan, secours.id, actif_seulement=True):
                    if plan.phase == "rehabilitation":
                        envoyes += self._rappeler_releve(plan, params, now)
                    continue
                # L1 : rythme propre à chaque plan (gravité, phase), même sur un territoire qui en a plusieurs.
                minutes = delai_point_situation(params, plan)
                rythme = REGIME_LIBELLE[regime(plan)]
                intervalle = timedelta(minutes=minutes)
                dernier = self.dernier_point_secours(plan)
                reference = _aware(dernier.cree_le if dernier else plan.declenche_le)
                ecoule = now - reference
                if ecoule < intervalle:
                    continue
                depuis = (f"depuis son dernier point ({int(ecoule.total_seconds() // 60)} min)" if dernier
                          else f"depuis le déclenchement ({int(ecoule.total_seconds() // 60)} min)")
                rappel = _aware(plan.point_rappel_le) if plan.point_rappel_le else None
                # Rappel et retard ne sont notés, journalisés et comptés que s'ils ont atteint quelqu'un (ex. aucun
                # PCO de la Protection civile sur le territoire du plan : rien n'est envoyé, on réessaie au passage
                # suivant).
                if (rappel is None or rappel < reference or now - rappel >= intervalle) and notifier(
                    self.db, self.pco_secours(plan), Evenement.RAPPEL_POINT_SITUATION,
                    f"{plan.libelle} ({plan.type_ref.libelle.lower()}) : aucun point de situation de la Protection "
                    f"civile {depuis}. Rendez compte au PCF (un point toutes les {minutes} min, rythme : {rythme}).",
                    "plan", plan.id, exercice=plan.exercice,
                ):
                    plan.point_rappel_le = now
                    journaliser(self.db, None, "POINT_SITUATION_RAPPEL", "plan", plan.id,
                                minutes=int(ecoule.total_seconds() // 60), delai=minutes, regime=regime(plan))
                    envoyes.append((plan.id, "rappel"))
                # Un retard par période sans point : on garde le début de la période (dernier point ou déclenchement),
                # pas l'heure du signalement. Un point daté juste avant le signalement mais enregistré après (envoi en
                # cours pendant la tâche) ouvre ainsi une nouvelle période, dont le retard sera signalé à son tour.
                retard = _aware(plan.point_retard_le) if plan.point_retard_le else None
                if ecoule >= 2 * intervalle and (retard is None or retard < reference) and notifier(
                    self.db, self.pcf_de(plan, secours.id, plan.territoire) + self.autorites_prevenues(plan),
                    Evenement.RETARD_POINT_SITUATION,
                    f"{plan.libelle} ({plan.type_ref.libelle.lower()}) : le PCO de la Protection civile n'a envoyé "
                    f"aucun point de situation {depuis} (un point attendu toutes les {minutes} min, rythme : {rythme}).",
                    "plan", plan.id, exercice=plan.exercice,
                ):
                    plan.point_retard_le = reference
                    journaliser(self.db, None, "POINT_SITUATION_RETARD", "plan", plan.id,
                                minutes=int(ecoule.total_seconds() // 60), delai=minutes, regime=regime(plan))
                    envoyes.append((plan.id, "retard"))
            self.db.flush()
        return envoyes

    def _rappeler_releve(self, plan: Plan, params, now: datetime) -> list[tuple[int, str]]:
        """Relèvement sans la Protection civile : chaque module mobilisé rend compte au délai du relèvement. Le point
        attendu est celui du PCO du territoire du plan ; la période part de son dernier point, ou de la mobilisation
        du module si elle est plus récente."""
        minutes = delai_point_situation(params, plan)
        intervalle = timedelta(minutes=minutes)
        envoyes: list[tuple[int, str]] = []
        for mm in self.repo.active_modules(plan.id):
            module = mm.module
            if module.numero == MODULE_SECOURS:
                continue
            dernier = self.db.scalars(
                self._points(plan, mm.module_id).where(PointSituation.territoire_id == plan.territoire_id).limit(1)
            ).first()
            reference = _aware(mm.mobilise_le)
            if dernier is not None and _aware(dernier.cree_le) > reference:
                reference = _aware(dernier.cree_le)
            ecoule = now - reference
            if ecoule < intervalle:
                continue
            ecoule_min = int(ecoule.total_seconds() // 60)
            depuis = (f"depuis son dernier point ({ecoule_min} min)" if dernier is not None
                      and _aware(dernier.cree_le) >= _aware(mm.mobilise_le) else f"depuis sa mobilisation ({ecoule_min} min)")
            quoi = f"{plan.libelle} ({plan.type_ref.libelle.lower()}), phase de relèvement"
            pcos = self.users.active({RoleCode.RESPONSABLE_MODULE}, {mm.module_id}, {plan.territoire_id})
            rappel = _aware(mm.point_rappel_le) if mm.point_rappel_le else None
            if (rappel is None or rappel < reference or now - rappel >= intervalle) and notifier(
                self.db, pcos, Evenement.RAPPEL_POINT_SITUATION,
                f"{quoi} : aucun point de situation du module {module.numero} {depuis}. Rendez compte au PCF (un "
                f"point toutes les {minutes} min en relèvement).",
                "plan", plan.id, exercice=plan.exercice,
            ):
                mm.point_rappel_le = now
                journaliser(self.db, None, "POINT_SITUATION_RAPPEL", "plan", plan.id, module=module.numero,
                            minutes=ecoule_min, delai=minutes, regime=regime(plan))
                envoyes.append((plan.id, "rappel"))
            retard = _aware(mm.point_retard_le) if mm.point_retard_le else None
            if ecoule >= 2 * intervalle and (retard is None or retard < reference) and notifier(
                self.db, self.pcf_de(plan, mm.module_id, plan.territoire) + self.autorites_prevenues(plan),
                Evenement.RETARD_POINT_SITUATION,
                f"{quoi} : le PCO du module {module.numero} n'a envoyé aucun point de situation {depuis} (un point "
                f"attendu toutes les {minutes} min en relèvement).",
                "plan", plan.id, exercice=plan.exercice,
            ):
                mm.point_retard_le = reference
                journaliser(self.db, None, "POINT_SITUATION_RETARD", "plan", plan.id, module=module.numero,
                            minutes=ecoule_min, delai=minutes, regime=regime(plan))
                envoyes.append((plan.id, "retard"))
        return envoyes


__all__ = ["CHIFFRES", "PointSituationService", "est_directeur_pco", "resume_besoins", "resume_moyens"]
