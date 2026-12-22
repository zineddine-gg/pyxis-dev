"""L4 (EQ02-453) : tentes des PCO et poste fixe du PCF d'un plan déclenché (décret 19-59, art. 31 et 38 ; le détail
est un choix de l'application, voir models.py).

Droits (contrôlés ici) :
- lire : l'autorité du territoire du plan ou d'un niveau supérieur, et son représentant en cours (`conduit_crise`) ;
  le PCF et le PCO d'un module mobilisé (ou qui l'a été) sur le plan, de son territoire, de la wilaya pour un plan
  communal ou d'une commune pour un plan de wilaya (mêmes lecteurs que les points de situation) ; sinon 403 (404 hors
  du territoire) ;
- « PCO de la Protection civile » : son directeur (DIRECTEUR_MODULE du module 1), qui dirige le PCO (décret, art. 31 et
  38), ou son suppléant (RESPONSABLE_MODULE), par délégation. Tous deux ont les mêmes droits sur la tente ; le directeur
  d'un autre module n'en a aucun ;
- installer une tente : le PCO de la Protection civile (module 1) du territoire du plan ou d'une de ses communes,
  module 1 mobilisé, plan déclenché ; une tente ouverte par plan et par territoire, qui que ce soit qui l'installe ;
- déplacer, fermer une tente : le PCO de la Protection civile du territoire de la tente ;
- rejoindre une tente : le PCO d'un module mobilisé ET engagé sur le terrain (L1) ; un PCO n'est que dans une tente à
  la fois (rejoindre une autre tente le fait partir de la première) ; quitter : le PCO lui-même, sauf celui de la
  Protection civile qui tient seul la tente (il la ferme) ;
- poste fixe : l'autorité du territoire du plan (P/APC ou wali) ou son représentant en cours, jamais un PCF : c'est
  l'autorité qui dirige le poste fixe (décret, art. 29 et 36), les PCF s'y rendent (test du 22/12) ; un par plan, plan
  déclenché seulement ; chaque changement de place est gardé. Il se choisit dans les lieux prédéfinis du territoire (lieux.py), jamais par GPS ni sur la carte.
Position d'une tente : GPS de l'appareil (seulement avec l'accord enregistré du compte) ou point choisi sur la carte ; en Algérie
et à moins de 40 km du centre de la commune (250 km pour une wilaya) : choix de l'application, contre une erreur de
saisie ou de GPS.
Chaque action est journalisée sur le plan (main courante, rapport) avec le marqueur d'exercice, et notifiée.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, DomainError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import au_nom_de, autorites_crise, conduit_crise, informer_autorite_representee
from app.modules.plans.engagement import EngagementService, mobilisation_active, texte_motif
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService, est_directeur_pco
from app.modules.plans.repository import PlanRepository
from app.modules.postes_commandement.lieux import lieux_fixes
from app.modules.postes_commandement.models import (
    CARTE,
    EMPLACEMENTS_FIXE,
    EMPLACEMENTS_TENTE,
    FIXE,
    GPS,
    MOTIFS_AUTOMATIQUES,
    MOTIFS_DEPART,
    MOTIFS_DEPLACEMENT,
    MOTIFS_FERMETURE,
    TENTE,
    AccordGeolocalisation,
    PositionPoste,
    PosteCommandement,
    PresenceTente,
)
from app.modules.risques.service import distance_km
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

# Choix de l'application : cadre de l'Algérie, distance au centre du territoire, précision GPS acceptée.
LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = 18.9, 37.2, -8.7, 12.0
RAYON_KM = {"commune": 40.0, "wilaya": 250.0}
PRECISION_GPS_MAX_M = 1000


def _now() -> datetime:
    return datetime.now(UTC)


def _initiale(texte: str) -> str:
    return texte[:1].lower() + texte[1:]


def libelle_emplacement(poste: PosteCommandement) -> str:
    table = EMPLACEMENTS_TENTE if poste.nature == TENTE else EMPLACEMENTS_FIXE
    return table.get(poste.emplacement_code, poste.emplacement_code)


def libelle_motif(code: str | None) -> str:
    if not code:
        return ""
    for table in (MOTIFS_DEPLACEMENT, MOTIFS_FERMETURE, MOTIFS_DEPART, MOTIFS_AUTOMATIQUES):
        if code in table:
            return table[code]
    return code


class PosteCommandementService:
    def __init__(self, db: Session):
        self.db = db
        self.plans = PlanRepository(db)
        self.points = PointSituationService(db)
        self.engagement = EngagementService(db)
        self.territoires = TerritoireRepository(db)
        self.modules = ModuleRepository(db)
        self.users = UserRepository(db)

    # ------------------------------------------------------------------ accord de géolocalisation

    def accord_actif(self, user: User) -> AccordGeolocalisation | None:
        return self.db.scalars(
            select(AccordGeolocalisation)
            .where(AccordGeolocalisation.compte_id == user.id, AccordGeolocalisation.retire_le.is_(None))
            .order_by(AccordGeolocalisation.id.desc())
        ).first()

    def changer_accord(self, user: User, accord: bool) -> AccordGeolocalisation | None:
        """Donner ou retirer son accord (comptes de l'organisation seulement : la position d'un citoyen ne quitte
        jamais son navigateur, D30). Sans effet s'il est déjà dans cet état ; chaque changement est journalisé."""
        if user.role_code in (RoleCode.CITOYEN, RoleCode.SANS_ROLE):
            raise PermissionDeniedError(
                "L'accord de géolocalisation des postes de commandement concerne les PCO, les PCF et l'autorité."
            )
        actuel = self.accord_actif(user)
        with atomic(self.db):
            if accord and actuel is None:
                actuel = AccordGeolocalisation(compte_id=user.id, donne_le=_now())
                self.db.add(actuel)
                self.db.flush()
                journaliser(self.db, user, "ACCORD_POSITION_DONNE", "utilisateur", user.id)
            elif not accord and actuel is not None:
                actuel.retire_le = _now()
                journaliser(self.db, user, "ACCORD_POSITION_RETIRE", "utilisateur", user.id)
                actuel = None
        return actuel

    # ------------------------------------------------------------------ droits communs

    def _plan(self, plan_id: int) -> Plan:
        plan = self.plans.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        return plan

    def plan_lisible(self, plan_id: int, user: User) -> Plan:
        """Autorité (ou son représentant), PCF et PCO des modules mobilisés ; 404 hors du territoire, 403 sinon."""
        plan = self.points._plan_lisible(plan_id, user)
        try:
            self.points._lecteur(user, plan)
        except PermissionDeniedError:
            raise PermissionDeniedError(
                "Les postes de commandement de ce plan sont réservés à l'autorité et aux PCF et PCO des modules "
                "mobilisés."
            ) from None
        return plan

    @staticmethod
    def _actif(plan: Plan) -> None:
        if not plan.actif:
            raise ConflictError("Ce plan est levé : ses postes de commandement sont fermés.")

    def _position(self, user: User, territoire: Territoire, position: dict) -> dict:
        """Position contrôlée : source, cadre de l'Algérie, accord pour le GPS, précision, distance au territoire."""
        source = position.get("source")
        if source not in (GPS, CARTE):
            raise BusinessRuleError("Source de la position inconnue : GPS de l'appareil ou point choisi sur la carte.")
        lat, lon = float(position["latitude"]), float(position["longitude"])
        if not (LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX):
            raise BusinessRuleError("Position hors d'Algérie : choisissez le point sur la carte.")
        precision = position.get("precision_m")
        if source == GPS:
            if self.accord_actif(user) is None:
                raise ConflictError(
                    "Donnez d'abord votre accord pour enregistrer la position GPS de votre appareil, ou choisissez le "
                    "point sur la carte."
                )
            if precision is None:
                raise BusinessRuleError("Position GPS sans précision : choisissez le point sur la carte.")
            precision = int(precision)
            if precision < 0 or precision > PRECISION_GPS_MAX_M:
                raise BusinessRuleError(
                    f"Position GPS trop imprécise ({precision} m, {PRECISION_GPS_MAX_M} m au plus) : choisissez le "
                    "point sur la carte."
                )
        else:
            precision = None
        rayon = RAYON_KM.get(territoire.type)
        if rayon and territoire.latitude is not None and territoire.longitude is not None:
            if distance_km(lat, lon, territoire.latitude, territoire.longitude) > rayon:
                raise BusinessRuleError(
                    f"Position trop loin de {territoire.nom} (plus de {int(rayon)} km) : vérifiez le point choisi."
                )
        return {"latitude": round(lat, 6), "longitude": round(lon, 6), "source": source, "precision_m": precision}

    def _secours(self) -> Module:
        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is None:
            raise NotFoundError("Module de la Protection civile introuvable.")
        return secours

    def _poste(self, poste_id: int, user: User) -> tuple[PosteCommandement, Plan]:
        poste = self.db.get(PosteCommandement, poste_id)
        if poste is None:
            raise NotFoundError("Poste de commandement introuvable.")
        try:
            plan = self.plan_lisible(poste.plan_id, user)
        except NotFoundError:
            raise NotFoundError("Poste de commandement introuvable.") from None
        return poste, plan

    def tentes_ouvertes(self, plan: Plan) -> list[PosteCommandement]:
        return list(self.db.scalars(
            select(PosteCommandement)
            .where(PosteCommandement.plan_id == plan.id, PosteCommandement.nature == TENTE,
                   PosteCommandement.ferme_le.is_(None))
            .order_by(PosteCommandement.id)
        ))

    def poste_fixe(self, plan: Plan) -> PosteCommandement | None:
        return self.db.scalars(
            select(PosteCommandement)
            .where(PosteCommandement.plan_id == plan.id, PosteCommandement.nature == FIXE,
                   PosteCommandement.ferme_le.is_(None))
            .order_by(PosteCommandement.id.desc())
        ).first()

    def presence_ouverte(self, plan: Plan, pco: User) -> PresenceTente | None:
        return self.db.scalars(
            select(PresenceTente).where(
                PresenceTente.plan_id == plan.id, PresenceTente.pco_id == pco.id, PresenceTente.depart_le.is_(None)
            )
        ).first()

    # ------------------------------------------------------------------ destinataires

    def _pco_modules_actifs(self, plan: Plan, territoire_ids: set[int]) -> list[User]:
        actifs = {mm.module_id for mm in plan.modules if mm.libere_le is None}
        if not actifs:
            return []
        return self.users.active({RoleCode.RESPONSABLE_MODULE}, actifs, territoire_ids)

    def _pcf_secours(self, plan: Plan) -> list[User]:
        return self.engagement.pcf_competents(plan, self._secours().id)

    @staticmethod
    def _sauf(users: list[User], *exclus: User) -> list[User]:
        ids = {u.id for u in exclus}
        return [u for u in users if u.id not in ids]

    def _chef_tente(self, tente: PosteCommandement) -> list[User]:
        """PCO de la Protection civile qui tient la tente : les suppléants du territoire de la tente, et le directeur
        quand il y est."""
        pcos = self.users.active({RoleCode.RESPONSABLE_MODULE}, {self._secours().id}, {tente.territoire_id})
        return pcos + [p.pco for p in tente.presents if est_directeur_pco(p.pco) and self._gerer_tente(p.pco, tente)]

    def _seul_a_tenir(self, user: User, tente: PosteCommandement) -> bool:
        """Personne d'autre de la Protection civile du territoire n'est dans la tente : ce compte ne la laisse pas."""
        return self._gerer_tente(user, tente) and not any(
            p.pco_id != user.id and self._gerer_tente(p.pco, tente) for p in tente.presents
        )

    # ------------------------------------------------------------------ tentes (PCO)

    def _installateur(self, plan: Plan, pco: User) -> None:
        if (
            pco.role_code not in (RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE)
            or pco.module_id is None or pco.territoire is None
        ):
            raise PermissionDeniedError(
                "La tente du PCO est installée par le directeur de la Protection civile ou son suppléant (PCO)."
            )
        if pco.module.numero != MODULE_SECOURS:
            raise PermissionDeniedError(
                "La tente du PCO est installée par la Protection civile (module 1) ; les PCO des autres modules la "
                "rejoignent."
            )
        if pco.territoire_id not in self.territoires.descendant_ids(plan.territoire):
            raise PermissionDeniedError(
                "La tente est installée par le PCO de la Protection civile du territoire du plan (ou d'une de ses "
                "communes)."
            )
        self._actif(plan)
        if mobilisation_active(plan, pco.module_id) is None:
            raise PermissionDeniedError("La Protection civile n'est plus mobilisée sur ce plan.")

    def installer_tente(
        self, plan_id: int, pco: User, position: dict, emplacement_code: str, precision: str = ""
    ) -> PosteCommandement:
        plan = self.plan_lisible(plan_id, pco)
        self._installateur(plan, pco)
        if any(t.territoire_id == pco.territoire_id for t in self.tentes_ouvertes(plan)):
            raise ConflictError(f"Une tente est déjà installée pour {pco.territoire.nom} sur ce plan : déplacez-la.")
        emplacement = texte_motif(EMPLACEMENTS_TENTE, emplacement_code, precision)
        pos = self._position(pco, pco.territoire, position)
        maintenant = _now()
        try:
            return self._installer(plan, pco, pos, emplacement_code, emplacement, precision, maintenant)
        except IntegrityError:
            # Le directeur et son suppléant installent au même moment : une seule tente (index uq_tente_ouverte).
            raise ConflictError(
                f"Une tente est déjà installée pour {pco.territoire.nom} sur ce plan : déplacez-la."
            ) from None

    def _installer(
        self, plan: Plan, pco: User, pos: dict, emplacement_code: str, emplacement: str, precision: str,
        maintenant: datetime,
    ) -> PosteCommandement:
        with atomic(self.db):
            tente = PosteCommandement(
                plan_id=plan.id, nature=TENTE, territoire_id=pco.territoire_id, module_id=pco.module_id,
                emplacement_code=emplacement_code, emplacement_precision=(precision or "").strip(),
                installe_par_id=pco.id, installe_le=maintenant, **pos,
            )
            self.db.add(tente)
            self.db.flush()
            self.db.add(PositionPoste(poste_id=tente.id, motif_code="installation", motif=emplacement[:400],
                                      auteur_id=pco.id, cree_le=maintenant, **pos))
            self._entrer(plan, tente, pco, maintenant)
            message = (
                f"{plan.libelle} : tente du PCO installée par la Protection civile ({pco.territoire.nom}) — "
                f"{_initiale(emplacement)}. Les PCO des modules engagés peuvent la rejoindre."
            )
            destinataires = (
                self._pcf_secours(plan) + autorites_crise(self.db, plan.territoire)
                + self._pco_modules_actifs(plan, {plan.territoire_id, pco.territoire_id})
            )
            notifier(self.db, self._sauf(destinataires, pco), Evenement.TENTE_PCO_INSTALLEE, message, "plan", plan.id,
                     exercice=plan.exercice)
            journaliser(self.db, pco, "TENTE_PCO_INSTALLEE", "plan", plan.id, poste=tente.id,
                        territoire=pco.territoire.nom, module=MODULE_SECOURS, emplacement=emplacement_code,
                        source=pos["source"], latitude=pos["latitude"], longitude=pos["longitude"],
                        exercice=plan.exercice or None)
        self.db.refresh(tente)
        return tente

    def _gerer_tente(self, user: User, tente: PosteCommandement) -> bool:
        """Le directeur de la Protection civile du territoire de la tente, ou son suppléant, la déplace et la ferme."""
        return (
            user.actif and user.role_code in (RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE)
            and user.module is not None
            and user.module.numero == MODULE_SECOURS and user.territoire_id == tente.territoire_id
        )

    def _gerant(self, poste_id: int, user: User) -> tuple[PosteCommandement, Plan]:
        poste, plan = self._poste(poste_id, user)
        if poste.nature != TENTE:
            raise NotFoundError("Tente introuvable.")
        if not self._gerer_tente(user, poste):
            raise PermissionDeniedError("La tente est déplacée ou fermée par le PCO de la Protection civile qui la tient.")
        self._actif(plan)
        if not poste.ouvert:
            raise ConflictError("Cette tente est fermée.")
        return poste, plan

    def deplacer_tente(
        self, poste_id: int, user: User, position: dict, motif_code: str, precision: str = ""
    ) -> PosteCommandement:
        tente, plan = self._gerant(poste_id, user)
        motif = texte_motif(MOTIFS_DEPLACEMENT, motif_code, precision)
        pos = self._position(user, tente.territoire, position)
        with atomic(self.db):
            self._deplacer(tente, user, pos, motif_code, motif)
            message = f"{plan.libelle} : la tente du PCO ({tente.territoire.nom}) change de place — {_initiale(motif)}."
            destinataires = (
                self._pcf_secours(plan) + autorites_crise(self.db, plan.territoire)
                + self._pco_modules_actifs(plan, {plan.territoire_id, tente.territoire_id})
                + [p.pco for p in tente.presents]
            )
            notifier(self.db, self._sauf(destinataires, user), Evenement.TENTE_PCO_DEPLACEE, message, "plan", plan.id,
                     exercice=plan.exercice)
            journaliser(self.db, user, "TENTE_PCO_DEPLACEE", "plan", plan.id, poste=tente.id,
                        territoire=tente.territoire.nom, module=MODULE_SECOURS, motif_code=motif_code,
                        source=pos["source"], latitude=pos["latitude"], longitude=pos["longitude"],
                        exercice=plan.exercice or None)
        self.db.refresh(tente)
        return tente

    def _deplacer(self, poste: PosteCommandement, user: User, pos: dict, motif_code: str, motif: str) -> None:
        maintenant = _now()
        for cle, valeur in pos.items():
            setattr(poste, cle, valeur)
        poste.deplace_le = maintenant
        self.db.add(PositionPoste(poste_id=poste.id, motif_code=motif_code, motif=motif[:400], auteur_id=user.id,
                                  cree_le=maintenant, **pos))
        self.db.flush()

    def fermer_tente(self, poste_id: int, user: User, motif_code: str, precision: str = "") -> PosteCommandement:
        tente, plan = self._gerant(poste_id, user)
        motif = texte_motif(MOTIFS_FERMETURE, motif_code, precision)
        presents = [p.pco for p in tente.presents]
        with atomic(self.db):
            self._fermer(tente, user, motif_code, motif)
            message = f"{plan.libelle} : la tente du PCO ({tente.territoire.nom}) est fermée — {_initiale(motif)}."
            destinataires = self._pcf_secours(plan) + autorites_crise(self.db, plan.territoire) + presents
            notifier(self.db, self._sauf(destinataires, user), Evenement.TENTE_PCO_FERMEE, message, "plan", plan.id,
                     exercice=plan.exercice)
            journaliser(self.db, user, "TENTE_PCO_FERMEE", "plan", plan.id, poste=tente.id,
                        territoire=tente.territoire.nom, module=MODULE_SECOURS, motif_code=motif_code,
                        exercice=plan.exercice or None)
        self.db.refresh(tente)
        return tente

    def _fermer(self, poste: PosteCommandement, user: User | None, motif_code: str, motif: str) -> None:
        maintenant = _now()
        poste.ferme_le = maintenant
        poste.ferme_par_id = user.id if user is not None else None
        poste.motif_fermeture_code = motif_code
        poste.motif_fermeture = motif[:400]
        depart = "levee_plan" if motif_code == "levee_plan" else "tente_fermee"
        for presence in poste.presents:
            presence.depart_le = maintenant
            presence.motif_depart_code = depart
            presence.motif_depart = MOTIFS_AUTOMATIQUES[depart]
        self.db.flush()

    def _entrer(self, plan: Plan, tente: PosteCommandement, pco: User, maintenant: datetime) -> PresenceTente:
        """Ouvre la présence du PCO dans la tente ; s'il était dans une autre tente du plan, il en part."""
        ancienne = self.presence_ouverte(plan, pco)
        if ancienne is not None:
            ancienne.depart_le = maintenant
            ancienne.motif_depart_code = "autre_tente"
            ancienne.motif_depart = MOTIFS_AUTOMATIQUES["autre_tente"]
            self.db.flush()
        presence = PresenceTente(poste_id=tente.id, plan_id=plan.id, pco_id=pco.id, module_id=pco.module_id,
                                 territoire_id=pco.territoire_id, arrivee_le=maintenant)
        self.db.add(presence)
        self.db.flush()
        return presence

    @staticmethod
    def _role_rejoindre(pco: User) -> None:
        if (
            (pco.role_code != RoleCode.RESPONSABLE_MODULE and not est_directeur_pco(pco))
            or pco.module_id is None or pco.territoire is None
        ):
            raise PermissionDeniedError("Seul le PCO d'un module mobilisé rejoint la tente du PCO.")

    def _verifier_rejoindre(self, pco: User, plan: Plan, tente: PosteCommandement) -> None:
        self._role_rejoindre(pco)
        if pco.territoire_id not in self.points._territoires_module(plan):
            raise NotFoundError("Plan introuvable.")
        if tente.nature != TENTE or tente.plan_id != plan.id:
            raise NotFoundError("Tente introuvable.")
        self._actif(plan)
        if not tente.ouvert:
            raise ConflictError("Cette tente est fermée.")
        mm = mobilisation_active(plan, pco.module_id)
        if mm is None:
            raise PermissionDeniedError("Votre module n'est pas mobilisé sur ce plan.")
        if not mm.engage:
            # L1 : un module en attente n'envoie personne sur le terrain ; son PCF l'engage d'abord.
            raise ConflictError("Votre module est en attente : son PCF doit d'abord l'engager sur le terrain.")
        # Choix de l'application (L4) : le PCO de la Protection civile qui tient une tente ouverte du plan ne la laisse
        # pas vide en en rejoignant une autre ; il la ferme ou la déplace d'abord (sauf si son directeur ou son
        # suppléant y est aussi).
        tenue = next(
            (t for t in self.tentes_ouvertes(plan) if t.id != tente.id and self._seul_a_tenir(pco, t)), None
        )
        if tenue is not None:
            raise ConflictError(
                f"Vous tenez la tente de {tenue.territoire.nom} : fermez-la ou déplacez-la avant d'en rejoindre une "
                "autre."
            )

    def tente_du_plan(self, plan: Plan, pco: User) -> PosteCommandement:
        """Tente à rejoindre quand seul le plan est connu : celle du territoire du PCO, sinon la seule tente ouverte."""
        tentes = self.tentes_ouvertes(plan)
        if not tentes:
            raise ConflictError("Aucune tente du PCO n'est installée sur ce plan.")
        siennes = [t for t in tentes if t.territoire_id == pco.territoire_id]
        if siennes:
            return siennes[0]
        if len(tentes) == 1:
            return tentes[0]
        raise ConflictError("Plusieurs tentes sont installées sur ce plan : choisissez celle à rejoindre.")

    def rejoindre_tente(
        self, pco: User, tente_ou_plan: PosteCommandement | Plan | int, par_plan: bool = False
    ) -> PresenceTente:
        """Le PCO rejoint une tente (fonction réutilisable, par exemple quand un module part en renfort) :
        `tente_ou_plan` est une tente, un plan, ou l'identifiant d'une tente (`par_plan=False`) ou d'un plan
        (`par_plan=True`). Sans effet s'il y est déjà ; s'il était dans une autre tente du plan, il en part. Les droits
        sont vérifiés ici. Prévenus : le PCO de la Protection civile qui tient la tente et le PCF du module."""
        if isinstance(tente_ou_plan, int):
            if par_plan:
                # Droits (lecture du plan, puis rôle) avant de dire s'il y a une tente : rien ne fuit hors des PCO.
                plan = self.plan_lisible(tente_ou_plan, pco)
                self._verifier_territoire(pco, plan)
                self._role_rejoindre(pco)
                tente = self.tente_du_plan(plan, pco)
            else:
                tente, plan = self._poste(tente_ou_plan, pco)
        elif isinstance(tente_ou_plan, Plan):
            plan = self.plan_lisible(tente_ou_plan.id, pco)
            self._verifier_territoire(pco, plan)
            self._role_rejoindre(pco)
            tente = self.tente_du_plan(plan, pco)
        else:
            tente = tente_ou_plan
            plan = self._plan(tente.plan_id)
        self._verifier_rejoindre(pco, plan, tente)
        deja = self.presence_ouverte(plan, pco)
        if deja is not None and deja.poste_id == tente.id:
            return deja
        with atomic(self.db):
            presence = self._entrer(plan, tente, pco, _now())
            module = pco.module
            if est_directeur_pco(pco):
                message = (
                    f"{plan.libelle} : le directeur de la Protection civile ({pco.territoire.nom}) rejoint la tente du "
                    f"PCO ({tente.territoire.nom})."
                )
            else:
                message = (
                    f"{plan.libelle} : le PCO du module {module.numero} ({module.nom}, {pco.territoire.nom}) rejoint la "
                    f"tente du PCO ({tente.territoire.nom})."
                )
            destinataires = self._chef_tente(tente) + self.engagement.pcf_competents(plan, pco.module_id)
            notifier(self.db, self._sauf(destinataires, pco), Evenement.PCO_REJOINT_TENTE, message, "plan", plan.id,
                     exercice=plan.exercice)
            journaliser(self.db, pco, "PCO_REJOINT_TENTE", "plan", plan.id, poste=tente.id, module=module.numero,
                        territoire=pco.territoire.nom, tente_territoire=tente.territoire.nom,
                        directeur=est_directeur_pco(pco) or None, exercice=plan.exercice or None)
        self.db.refresh(presence)
        return presence

    def _verifier_territoire(self, pco: User, plan: Plan) -> None:
        if pco.territoire_id not in self.points._territoires_module(plan):
            raise NotFoundError("Plan introuvable.")

    def quitter_tente(self, poste_id: int, pco: User, motif_code: str, precision: str = "") -> PresenceTente:
        tente, plan = self._poste(poste_id, pco)
        self._actif(plan)
        presence = self.presence_ouverte(plan, pco)
        if presence is None or presence.poste_id != tente.id:
            raise ConflictError("Vous n'êtes pas dans cette tente.")
        if self._seul_a_tenir(pco, tente):
            raise ConflictError(
                "Le PCO de la Protection civile tient la tente : il la ferme ou la déplace, il ne la quitte pas."
            )
        motif = texte_motif(MOTIFS_DEPART, motif_code, precision)
        with atomic(self.db):
            presence.depart_le = _now()
            presence.motif_depart_code = motif_code
            presence.motif_depart = motif[:400]
            module = pco.module
            if est_directeur_pco(pco):
                message = (
                    f"{plan.libelle} : le directeur de la Protection civile ({pco.territoire.nom}) quitte la tente du "
                    f"PCO ({tente.territoire.nom}) — {_initiale(motif)}."
                )
            else:
                message = (
                    f"{plan.libelle} : le PCO du module {module.numero} ({module.nom}, {pco.territoire.nom}) quitte la "
                    f"tente du PCO ({tente.territoire.nom}) — {_initiale(motif)}."
                )
            destinataires = self._chef_tente(tente) + self.engagement.pcf_competents(plan, pco.module_id)
            notifier(self.db, self._sauf(destinataires, pco), Evenement.PCO_QUITTE_TENTE, message, "plan", plan.id,
                     exercice=plan.exercice)
            journaliser(self.db, pco, "PCO_QUITTE_TENTE", "plan", plan.id, poste=tente.id, module=module.numero,
                        territoire=pco.territoire.nom, tente_territoire=tente.territoire.nom, motif_code=motif_code,
                        directeur=est_directeur_pco(pco) or None, exercice=plan.exercice or None)
        self.db.refresh(presence)
        return presence

    def sortir_si_plus_pco(self, compte: User) -> int:
        """Changement de directeur en cours de semestre (bascule du suppléant n° 1) : un compte qui n'est plus PCO, ni
        directeur de la Protection civile, n'est plus compté présent dans une tente. Renvoie le nombre de présences
        terminées."""
        if compte.role_code == RoleCode.RESPONSABLE_MODULE or est_directeur_pco(compte):
            return 0
        ouvertes = list(self.db.scalars(
            select(PresenceTente).where(PresenceTente.pco_id == compte.id, PresenceTente.depart_le.is_(None))
        ))
        with atomic(self.db):
            for presence in ouvertes:
                presence.depart_le = _now()
                presence.motif_depart_code = "plus_en_fonction"
                presence.motif_depart = MOTIFS_AUTOMATIQUES["plus_en_fonction"]
            self.db.flush()
            for presence in ouvertes:
                self._sortie_automatique(presence, compte)
        return len(ouvertes)

    def _sortie_automatique(self, presence: PresenceTente, compte: User) -> None:
        """Main courante, et avis à la Protection civile du territoire si plus personne d'elle ne tient la tente."""
        tente, plan = presence.poste, self.db.get(Plan, presence.plan_id)
        journaliser(self.db, None, "PCO_QUITTE_TENTE", "plan", plan.id, poste=tente.id, module=presence.module.numero,
                    territoire=presence.territoire.nom, tente_territoire=tente.territoire.nom,
                    motif_code="plus_en_fonction", exercice=plan.exercice or None)
        self.db.refresh(tente)
        if tente.ferme_le is not None or any(self._gerer_tente(p.pco, tente) for p in tente.presents):
            return
        dest = self.users.active(
            {RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE}, {self._secours().id}, {tente.territoire_id})
        notifier(
            self.db, self._sauf(dest, compte), Evenement.PCO_QUITTE_TENTE,
            f"{plan.libelle} : {compte.nom_complet} n'est plus en fonction et quitte la tente du PCO "
            f"({tente.territoire.nom}). La Protection civile n'y est plus : rejoignez la tente ou fermez-la.",
            "plan", plan.id, exercice=plan.exercice,
        )

    # ------------------------------------------------------------------ poste fixe (PCF)

    def _declarant_fixe(self, plan: Plan, user: User) -> None:
        if not conduit_crise(user, plan.territoire, self.db):
            raise PermissionDeniedError(
                "Le lieu du poste fixe est choisi par l'autorité du plan ("
                "président de l'APC ou wali) ou par son représentant."
            )

    def declarer_poste_fixe(
        self, plan_id: int, user: User, emplacement_code: str, motif_code: str | None = None, precision: str = "",
    ) -> PosteCommandement:
        """Première déclaration ou changement de place (motif obligatoire) du poste fixe, dans un lieu prédéfini."""
        plan = self.plan_lisible(plan_id, user)
        self._declarant_fixe(plan, user)
        self._actif(plan)
        fixe = self.poste_fixe(plan)
        if fixe is None:
            motif = ""
        else:
            motif = texte_motif(MOTIFS_DEPLACEMENT, motif_code, precision)
            if fixe.emplacement_code == emplacement_code:
                raise ConflictError("Le poste fixe est déjà à cet endroit : choisissez un autre lieu de la liste.")
        lieu = next((x for x in lieux_fixes(plan.territoire) if x.code == emplacement_code), None)
        if lieu is None:
            raise BusinessRuleError("Emplacement inconnu : choisissez-le dans la liste.")
        emplacement = EMPLACEMENTS_FIXE[lieu.code]
        pos = {"latitude": lieu.latitude, "longitude": lieu.longitude, "source": lieu.source, "precision_m": None}
        with atomic(self.db):
            if fixe is None:
                maintenant = _now()
                fixe = PosteCommandement(
                    plan_id=plan.id, nature=FIXE, territoire_id=plan.territoire_id, module_id=None,
                    emplacement_code=emplacement_code, emplacement_precision=(precision or "").strip(),
                    installe_par_id=user.id, installe_le=maintenant, **pos,
                )
                self.db.add(fixe)
                self.db.flush()
                self.db.add(PositionPoste(poste_id=fixe.id, motif_code="declaration", motif=emplacement[:400],
                                          auteur_id=user.id, cree_le=maintenant, **pos))
                self.db.flush()
                quoi, code = f"position du poste fixe (PCF) déclarée — {_initiale(emplacement)}", "declaration"
            else:
                fixe.emplacement_code = emplacement_code
                fixe.emplacement_precision = ""
                self._deplacer(fixe, user, pos, motif_code, motif)
                quoi = f"le poste fixe (PCF) change de place — {_initiale(emplacement)} ({_initiale(motif)})"
                code = motif_code
            message = f"{plan.libelle} : {quoi}."
            actifs = [mm.module_id for mm in plan.modules if mm.libere_le is None]
            pcf = [u for mid in actifs for u in self.engagement.pcf_competents(plan, mid)]
            pco_pc = self.users.active({RoleCode.RESPONSABLE_MODULE}, {self._secours().id}, {plan.territoire_id})
            destinataires = pcf + pco_pc + autorites_crise(self.db, plan.territoire)
            notifier(self.db, self._sauf(destinataires, user), Evenement.POSTE_FIXE_POSITION, message, "plan", plan.id,
                     exercice=plan.exercice)
            journaliser(self.db, user, "POSTE_FIXE_POSITION", "plan", plan.id, poste=fixe.id, motif_code=code,
                        emplacement=fixe.emplacement_code, source=pos["source"], latitude=pos["latitude"],
                        longitude=pos["longitude"], exercice=plan.exercice or None,
                        **au_nom_de(user, plan.territoire, self.db))
            informer_autorite_representee(self.db, user, plan.territoire, message, "plan", plan.id,
                                          exercice=plan.exercice)
        self.db.refresh(fixe)
        return fixe

    # ------------------------------------------------------------------ levée du plan

    def fermer_postes_du_plan(self, plan: Plan, acteur: User | None) -> int:
        """À la levée : tentes et poste fixe fermés, présences terminées (dans l'unité de travail de la levée)."""
        postes = list(self.db.scalars(select(PosteCommandement).where(
            PosteCommandement.plan_id == plan.id, PosteCommandement.ferme_le.is_(None)
        )))
        for poste in postes:
            self._fermer(poste, acteur, "levee_plan", MOTIFS_AUTOMATIQUES["levee_plan"])
        if postes:
            journaliser(self.db, acteur, "POSTES_FERMES_LEVEE", "plan", plan.id, postes=[p.id for p in postes],
                        exercice=plan.exercice or None)
        return len(postes)

    # ------------------------------------------------------------------ lecture

    @staticmethod
    def _essai(verification: Callable[..., object], *args: object) -> bool:
        try:
            verification(*args)
        except DomainError:
            return False
        return True

    def lire(self, plan_id: int, user: User) -> dict:
        """Tentes (ouvertes, puis fermées) et poste fixe du plan, avec leurs historiques, et ce que le compte peut y
        faire (boutons de l'écran ; le serveur revérifie à chaque action)."""
        plan = self.plan_lisible(plan_id, user)
        postes = list(self.db.scalars(
            select(PosteCommandement).where(PosteCommandement.plan_id == plan.id).order_by(PosteCommandement.id)
        ))
        tentes = sorted((p for p in postes if p.nature == TENTE), key=lambda p: (not p.ouvert, p.id))
        fixe = next((p for p in reversed(postes) if p.nature == FIXE and p.ouvert), None)
        if fixe is None:
            # Plan levé : le dernier poste fixe, fermé, reste lisible avec son historique.
            fixe = next((p for p in reversed(postes) if p.nature == FIXE), None)
        presence = self.presence_ouverte(plan, user)
        peut_installer = self._essai(self._installateur, plan, user) and not any(
            t.ouvert and t.territoire_id == user.territoire_id for t in tentes
        )
        actions: dict[int, dict[str, bool]] = {}
        for t in tentes:
            if not t.ouvert:
                continue
            gerer = plan.actif and self._gerer_tente(user, t)
            dedans = presence is not None and presence.poste_id == t.id
            actions[t.id] = {
                "gerer": gerer,
                "rejoindre": not dedans and self._essai(self._verifier_rejoindre, user, plan, t),
                "quitter": dedans and plan.actif and not self._seul_a_tenir(user, t),
            }
        pcf: list[tuple[Module, User]] = []
        for mm in sorted((m for m in plan.modules if m.libere_le is None), key=lambda m: m.module.numero):
            pcf += [(mm.module, u) for u in self.engagement.pcf_competents(plan, mm.module_id)]
        return {
            "plan": plan,
            "tentes": tentes,
            "poste_fixe": fixe,
            "pcf": pcf,
            "actions": actions,
            "peut_installer": peut_installer,
            "peut_poste_fixe": plan.actif and self._essai(self._declarant_fixe, plan, user),
            "dans_tente": presence.poste_id if presence is not None else None,
            "accord_position": self.accord_actif(user) is not None,
        }

    def postes_visibles(self, user: User) -> list[tuple[Plan, PosteCommandement]]:
        """Postes ouverts des plans déclenchés que le compte peut lire (carte de la situation) ; les autres plans sont
        passés sous silence."""
        if user.territoire is None and user.role_code != RoleCode.MINISTRE:
            return []
        territoires = territoires_concernes(self.db, user)
        out: list[tuple[Plan, PosteCommandement]] = []
        for plan in self.plans.actives():
            if user.role_code != RoleCode.MINISTRE and plan.territoire_id not in territoires:
                continue
            if not self._essai(self.plan_lisible, plan.id, user):
                continue
            postes = self.db.scalars(
                select(PosteCommandement)
                .where(PosteCommandement.plan_id == plan.id, PosteCommandement.ferme_le.is_(None))
                .order_by(PosteCommandement.id)
            )
            out += [(plan, p) for p in postes]
        return out


def rejoindre_tente(
    db: Session, pco: User, tente_ou_plan: PosteCommandement | Plan | int, par_plan: bool = False
) -> PresenceTente:
    """Raccourci réutilisable (tâche A du lot L4 : le PCO d'un module parti en renfort rejoint la tente du PCO de la
    Protection civile). Voir `PosteCommandementService.rejoindre_tente`."""
    return PosteCommandementService(db).rejoindre_tente(pco, tente_ou_plan, par_plan=par_plan)


def fermer_postes_du_plan(db: Session, plan: Plan, acteur: User | None) -> int:
    return PosteCommandementService(db).fermer_postes_du_plan(plan, acteur)


__all__ = [
    "PosteCommandementService", "fermer_postes_du_plan", "libelle_emplacement", "libelle_motif", "rejoindre_tente",
]
