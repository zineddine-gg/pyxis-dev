"""Service de détection et de signalement IA des anomalies d'évacuation (IA3).

Décision AVIS_15_CHOIX.md (point 1, 10/12/2026) :
- À la mise en œuvre du plan, l'évacuation concerne les risques
  1, 3, 5, 6, 8, 11, 13, 15, 17 et 18 de l'article 3 de la loi n° 24-04.
- La Protection civile (module 1) peut déclarer « évacuation non faite ».
- L'IA signale cette anomalie, ou une évacuation manquante alors que le risque l'exige,
  au PCF concerné (PCF du module 1 + autorité directrice du PCF).
- Simple signalement avec sa raison — JAMAIS d'action automatique (même principe que D35 / EQ02-387).

À côté de L3 (service.py, `AnomalieEvacuation`, table anomalies_evacuation) : là, la Protection civile signale à la main
une évacuation en cours non faite, que l'autorité traite ; ici, l'IA contrôle le plan entier (table
anomalies_evacuation_ia) et le PCF en prend connaissance. Les deux ne se mélangent pas.

Droits (règles de Sami et règles L3, la plus stricte l'emporte) : 404 pour un plan d'un autre territoire ; lecture,
vérification et prise de connaissance réservées à l'autorité du plan (ou à son représentant en cours, ou au wali d'un
plan communal rattaché : `conduit_plan`) et à la Protection civile concernée ; les autres modules ne voient rien.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.config import get_settings
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.evacuations.models import (
    ANOMALIE_MANQUANTE,
    ANOMALIE_NON_FAITE,
    CORRESPONDANCE_TYPE_RISQUES_24_04,
    DECIDEE,
    MODULE_SECOURS,
    MOTIFS_EVACUATION_NON_FAITE,
    PRECISION_MAX,
    PROPOSEE,
    RISQUES_EVACUATION_LOI_24_04,
    STATUT_ANOMALIE_ACQUITTEE,
    STATUT_ANOMALIE_SIGNALEE,
    AnomalieEvacuationIA,
    Evacuation,
)
from app.modules.evacuations.service import EvacuationService
from app.modules.journal.service import journaliser
from app.modules.notifications.service import PREFIXE_EXERCICE, Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import au_nom_de_plan, autorites_crise, conduit_plan, delegation_de
from app.modules.plans.models import Plan
from app.modules.plans.repository import PlanRepository
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

log = logging.getLogger("cadm.evacuations.anomalies")

ROLES_LECTEURS_ANOMALIES = {
    RoleCode.RESPONSABLE_MODULE,
    RoleCode.DIRECTEUR_MODULE,
    RoleCode.PRESIDENT_APC,
    RoleCode.WALI,
    RoleCode.MINISTRE,
}

SOURCES_OFFICIELLES = [
    "Loi n° 24-04 du 26 février 2024, art. 3 (risques 1, 3, 5, 6, 8, 11, 13, 15, 17, 18)",
    "Décret exécutif n° 19-59, art. 43 (module 1 : Secours, sauvetage et évacuation)",
]

MENTION_GOUVERNANCE = (
    "Simple signalement IA au PCF concerné : aucune action automatique n'a été déclenchée "
    "(décision humaine obligatoire — règle IA3 / D35)."
)


# Libellé de la phase donné à l'analyse (les codes internes ne s'affichent pas).
PHASES = {"rehabilitation": "relèvement"}


def _now() -> datetime:
    return datetime.now(UTC)


def _analyse_locale_fallback(payload: dict) -> dict:
    """Analyse locale déterministe identique à ai-service/app/api/anomalies.py (utilisée en repli si ai-service est
    indisponible afin de ne jamais perdre un signalement critique)."""
    code = str(payload.get("type_code") or "").strip().upper()
    risques = list(CORRESPONDANCE_TYPE_RISQUES_24_04.get(code, []))
    risque_explicite = payload.get("risque_loi_24_04")
    if isinstance(risque_explicite, int) and risque_explicite in RISQUES_EVACUATION_LOI_24_04:
        if risque_explicite not in risques:
            risques.append(risque_explicite)
            risques.sort()

    risques_libelles = [f"n° {n} ({RISQUES_EVACUATION_LOI_24_04[n]})" for n in risques if n in RISQUES_EVACUATION_LOI_24_04]
    libelle_type = str(payload.get("type_libelle") or code)
    plan_ref = str(payload.get("plan_reference") or "")
    plan_lib = str(payload.get("plan_libelle") or "")
    territoire = str(payload.get("territoire") or "")
    prefixe = "[EXERCICE] " if payload.get("exercice") else ""

    if payload.get("declaration_non_faite"):
        motif = str(payload.get("motif_declaration") or "").strip()
        precision = str(payload.get("precision_declaration") or "").strip()
        complement = ""
        if motif and precision:
            complement = f" Motif déclaré : {motif} ({precision})."
        elif motif:
            complement = f" Motif déclaré : {motif}."
        elif precision:
            complement = f" Précision : {precision}."
        ref_loi = (
            f" Ce plan ({code} — {libelle_type}) relève des risques de l'art. 3 de la loi n° 24-04 "
            f"soumis à évacuation : {', '.join(risques_libelles)}."
            if risques_libelles
            else f" Plan concerné : {code} — {libelle_type}."
        )
        return {
            "anomalie_detectee": True,
            "type_anomalie": ANOMALIE_NON_FAITE,
            "gravite": "haute",
            "raison": (
                f"{prefixe}Anomalie signalée sur {plan_ref} ({plan_lib}, territoire : {territoire}) : "
                f"la Protection civile a déclaré une « évacuation non faite ».{complement}{ref_loi}"
            ),
            "recommandation_humaine": (
                "Vérifier immédiatement auprès du PCO de la Protection civile (module 1) les obstacles "
                "empêchant l'évacuation, coordonner les moyens (modules 1, 2, 7, 12) et statuer sur la "
                "décision d'évacuation au niveau du PCF."
            ),
            "risques_loi_24_04": risques,
            "risques_libelles": risques_libelles,
            "action_automatique": False,
            "mention_gouvernance": MENTION_GOUVERNANCE,
            "sources": list(SOURCES_OFFICIELLES),
        }

    nb_dec = int(payload.get("nb_evacuations_decidees") or 0)
    nb_prop = int(payload.get("nb_evacuations_proposees") or 0)
    if risques and nb_dec == 0:
        if nb_prop > 0:
            etat_evac = f"{nb_prop} proposition(s) d'évacuation en attente de décision, mais aucune évacuation décidée à ce stade"
            gravite = "moyenne"
        else:
            etat_evac = "aucune évacuation proposée ni décidée à ce stade"
            gravite = "haute"
        return {
            "anomalie_detectee": True,
            "type_anomalie": ANOMALIE_MANQUANTE,
            "gravite": gravite,
            "raison": (
                f"{prefixe}Évacuation manquante détectée sur {plan_ref} ({plan_lib}, phase : {payload.get('phase', 'urgence')}) : "
                f"le risque {code} ({libelle_type}) correspond au(x) risque(s) {', '.join(risques_libelles)} "
                f"de l'art. 3 de la loi n° 24-04 qui prévoient une évacuation, or il y a {etat_evac}."
            ),
            "recommandation_humaine": (
                "Faire un point rapide avec le PCO de la Protection civile (module 1) pour confirmer si "
                "une évacuation de population doit être engagée ou si la mise à l'abri sur place suffit."
            ),
            "risques_loi_24_04": risques,
            "risques_libelles": risques_libelles,
            "action_automatique": False,
            "mention_gouvernance": MENTION_GOUVERNANCE,
            "sources": list(SOURCES_OFFICIELLES),
        }

    if not risques:
        raison = (
            f"Aucune anomalie d'évacuation détectée sur {plan_ref} : la catégorie {code} ({libelle_type}) "
            "ne fait pas partie des risques 1, 3, 5, 6, 8, 11, 13, 15, 17 et 18 de l'art. 3 de la loi n° 24-04 "
            "imposant une évacuation systématique."
        )
    else:
        raison = f"Aucune anomalie d'évacuation détectée sur {plan_ref} : {nb_dec} évacuation(s) déjà décidée(s) pour le risque {code}."

    return {
        "anomalie_detectee": False,
        "type_anomalie": "aucune",
        "gravite": "aucune",
        "raison": raison,
        "recommandation_humaine": "Aucune action requise au titre du contrôle d'évacuation.",
        "risques_loi_24_04": risques,
        "risques_libelles": risques_libelles,
        "action_automatique": False,
        "mention_gouvernance": MENTION_GOUVERNANCE,
        "sources": list(SOURCES_OFFICIELLES),
    }


def _appeler_ai_service(payload: dict) -> dict:
    """Interroge ai-service (/anomalies/evacuation), avec repli déterministe local en cas d'indisponibilité."""
    settings = get_settings()
    url = f"{settings.ai_service_url.rstrip('/')}/anomalies/evacuation"
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                data["action_automatique"] = False
                return data
            log.warning("ai-service /anomalies/evacuation HTTP %s — repli local activé.", resp.status_code)
    except Exception as exc:
        log.warning("ai-service indisponible (%s) — repli local activé pour IA3.", exc)
    return _analyse_locale_fallback(payload)


class AnomalieEvacuationIAService:
    """Détection et signalement IA des anomalies d'évacuation au PCF (IA3)."""

    def __init__(self, db: Session):
        self.db = db
        self.plans = PlanRepository(db)
        self.users = UserRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)
        self.evacuations = EvacuationService(db)  # mêmes droits de lecture que les anomalies de L3

    @staticmethod
    def _numero(user: User) -> int | None:
        return user.module.numero if user.module is not None else None

    def _territoires_plan(self, plan: Plan) -> set[int]:
        t = plan.territoire
        if plan.niveau == "commune":
            return {t.id} | ({t.parent_id} if t.parent_id else set())
        return self.territoires.descendant_ids(t)

    def _plan_lisible(self, plan_id: int, user: User) -> Plan:
        plan = self.plans.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        if user.role_code != RoleCode.MINISTRE and plan.territoire_id not in territoires_concernes(self.db, user):
            raise NotFoundError("Plan introuvable.")
        return plan

    def _est_protection_civile_plan(self, user: User, plan: Plan) -> bool:
        """PCO ou PCF de la Protection civile (module 1) concerné par le plan."""
        return (
            user.role_code in (RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE)
            and self._numero(user) == MODULE_SECOURS
            and user.territoire_id in self._territoires_plan(plan)
        )

    def peut_lire(self, user: User, plan: Plan) -> bool:
        """Autorité du plan (ou d'un niveau supérieur) et Protection civile concernée, comme pour L3."""
        return self.evacuations.peut_lire_anomalies(user, plan)

    def _verifier_role(self, user: User) -> None:
        """Compte d'un autre métier (citoyen, agent, secrétaire général non délégué…) : refusé."""
        if user.role_code not in ROLES_LECTEURS_ANOMALIES and delegation_de(self.db, user) is None:
            raise PermissionDeniedError("Les signalements d'anomalies d'évacuation sont réservés aux responsables ORSEC.")

    def peut_declarer_non_faite(self, user: User, plan: Plan) -> bool:
        """Seule la Protection civile (module 1) sur un plan actif peut déclarer « évacuation non faite »."""
        return plan.actif and self._est_protection_civile_plan(user, plan)

    def peut_verifier(self, user: User, plan: Plan) -> bool:
        """Protection civile (M1) ou autorité du plan (ou son représentant). Les PCF des autres modules, admis par la
        version d'origine, ne le sont pas ici : ils ne lisent pas les anomalies d'évacuation (règle L3)."""
        return plan.actif and (
            conduit_plan(user, plan, self.db) or self._est_protection_civile_plan(user, plan)
        )

    def peut_acquitter(self, user: User, anomalie: AnomalieEvacuationIA) -> bool:
        """Le PCF concerné (directeur de module M1 ou autorité directrice du PCF) peut prendre connaissance."""
        if anomalie.statut != STATUT_ANOMALIE_SIGNALEE:
            return False
        plan = anomalie.plan
        if conduit_plan(user, plan, self.db):
            return True
        return (
            user.role_code == RoleCode.DIRECTEUR_MODULE
            and self._numero(user) == MODULE_SECOURS
            and user.territoire_id in self._territoires_plan(plan)
        )

    def _destinataires_pcf(self, plan: Plan) -> list[User]:
        """PCF concernés par le plan : directeurs de module de la Protection civile (module 1) sur le territoire
        du plan (commune et wilaya) + autorité du plan (directeur du PCF communal ou de wilaya)."""
        dest: list[User] = []
        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is not None:
            dest.extend(
                self.users.active({RoleCode.DIRECTEUR_MODULE}, {secours.id}, self._territoires_plan(plan))
            )
        dest.extend(autorites_crise(self.db, plan.territoire))
        return dest

    def _compter_evacuations(self, plan_id: int) -> tuple[int, int]:
        evacs = list(self.db.scalars(select(Evacuation).where(Evacuation.plan_id == plan_id)))
        decidees = sum(1 for e in evacs if e.etat == DECIDEE)
        proposees = sum(1 for e in evacs if e.etat == PROPOSEE)
        return decidees, proposees

    def _payload_plan(
        self,
        plan: Plan,
        declaration_non_faite: bool = False,
        motif_code: str | None = None,
        precision: str = "",
        risque_loi_24_04: int | None = None,
    ) -> dict:
        decidees, proposees = self._compter_evacuations(plan.id)
        motif_libelle = MOTIFS_EVACUATION_NON_FAITE.get(motif_code or "", "") if motif_code else ""
        return {
            "plan_reference": plan.reference,
            "plan_libelle": plan.libelle,
            "territoire": plan.territoire.nom,
            "type_code": plan.type_code,
            "type_libelle": plan.type_ref.libelle if plan.type_ref is not None else plan.type_code,
            "phase": PHASES.get(plan.phase, plan.phase),
            "exercice": bool(plan.exercice),
            "nb_evacuations_decidees": decidees,
            "nb_evacuations_proposees": proposees,
            "declaration_non_faite": declaration_non_faite,
            "motif_declaration": motif_libelle,
            "precision_declaration": precision,
            "risque_loi_24_04": risque_loi_24_04,
        }

    def declarer_non_faite(
        self,
        plan_id: int,
        user: User,
        motif_code: str,
        precision: str | None = None,
        risque_loi_24_04: int | None = None,
    ) -> AnomalieEvacuationIA:
        """La Protection civile déclare « évacuation non faite » ; l'IA formule et signale l'anomalie au PCF.
        Simple signalement : AUCUNE action automatique."""
        plan = self._plan_lisible(plan_id, user)
        if not plan.actif:
            raise ConflictError("Ce plan est levé : aucune anomalie d'évacuation ne peut être déclarée.")
        if not self._est_protection_civile_plan(user, plan):
            raise PermissionDeniedError(
                "Seule la Protection civile (module 1) concernée par ce plan peut déclarer une « évacuation non faite »."
            )
        if motif_code not in MOTIFS_EVACUATION_NON_FAITE:
            raise BusinessRuleError("Motif inconnu : choisissez un motif dans la liste.")
        texte = (precision or "").strip()
        if len(texte) > PRECISION_MAX:
            raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
        if motif_code == "autre" and len(texte) < 3:
            raise BusinessRuleError("Motif « Autre » : veuillez préciser la raison (3 caractères minimum).")

        payload = self._payload_plan(
            plan,
            declaration_non_faite=True,
            motif_code=motif_code,
            precision=texte,
            risque_loi_24_04=risque_loi_24_04,
        )
        analyse = _appeler_ai_service(payload)

        with atomic(self.db):
            anomalie = AnomalieEvacuationIA(
                plan_id=plan.id,
                territoire_id=plan.territoire_id,
                type_anomalie=ANOMALIE_NON_FAITE,
                gravite=analyse.get("gravite", "haute"),
                statut=STATUT_ANOMALIE_SIGNALEE,
                exercice=plan.exercice,
                motif_code=motif_code,
                precision=texte,
                raison=analyse["raison"],
                recommandation_humaine=analyse.get("recommandation_humaine", ""),
                risques_loi_24_04=list(analyse.get("risques_loi_24_04", [])),
                sources=list(analyse.get("sources", SOURCES_OFFICIELLES)),
                declaree_par_id=user.id,
                signalee_le=_now(),
            )
            self.db.add(anomalie)
            self.db.flush()

            destinataires = self._destinataires_pcf(plan)
            notifs = notifier(
                self.db,
                destinataires,
                Evenement.ANOMALIE_EVACUATION_IA,
                # « [EXERCICE] » est déjà ajouté au début par notifier.
                f"[Signalement IA] {anomalie.raison.removeprefix(PREFIXE_EXERCICE)} — Simple signalement, aucune action automatique.",
                "plan",
                plan.id,
                exercice=plan.exercice,
            )
            anomalie.destinataires_notifies = len(notifs)
            journaliser(
                self.db,
                user,
                "ANOMALIE_EVACUATION_IA_SIGNALEE",
                "plan",
                plan.id,
                anomalie=anomalie.id,
                type_anomalie=ANOMALIE_NON_FAITE,
                motif=motif_code,
                risques_loi_24_04=anomalie.risques_loi_24_04,
                action_automatique=False,
                destinataires=len(notifs),
            )
        self.db.refresh(anomalie)
        return anomalie

    def verifier_plan(
        self,
        plan_id: int,
        user: User,
        risque_loi_24_04: int | None = None,
    ) -> dict:
        """Analyse IA d'un plan actif : détecte si une évacuation manque alors que le risque de l'art. 3 loi 24-04
        (1, 3, 5, 6, 8, 11, 13, 15, 17, 18) l'exige, et signale au PCF concerné (aucune action automatique)."""
        plan = self._plan_lisible(plan_id, user)
        if not plan.actif:
            raise ConflictError("Ce plan est levé.")
        if not self.peut_verifier(user, plan):
            raise PermissionDeniedError(
                "Seules la Protection civile et l'autorité du plan peuvent vérifier les évacuations."
            )

        payload = self._payload_plan(plan, declaration_non_faite=False, risque_loi_24_04=risque_loi_24_04)
        analyse = _appeler_ai_service(payload)

        if not analyse.get("anomalie_detectee"):
            return {
                "anomalie_detectee": False,
                "deja_signalee": False,
                "anomalie": None,
                "raison": analyse["raison"],
                "recommandation_humaine": analyse.get("recommandation_humaine", ""),
                "risques_loi_24_04": list(analyse.get("risques_loi_24_04", [])),
                "action_automatique": False,
                "mention_gouvernance": MENTION_GOUVERNANCE,
                "sources": list(analyse.get("sources", SOURCES_OFFICIELLES)),
            }

        existante = self.db.scalar(
            select(AnomalieEvacuationIA).where(
                AnomalieEvacuationIA.plan_id == plan.id,
                AnomalieEvacuationIA.type_anomalie == ANOMALIE_MANQUANTE,
                AnomalieEvacuationIA.statut == STATUT_ANOMALIE_SIGNALEE,
            )
        )
        if existante is not None:
            return {
                "anomalie_detectee": True,
                "deja_signalee": True,
                "anomalie": existante,
                "raison": existante.raison,
                "recommandation_humaine": existante.recommandation_humaine,
                "risques_loi_24_04": list(existante.risques_loi_24_04 or []),
                "action_automatique": False,
                "mention_gouvernance": MENTION_GOUVERNANCE,
                "sources": list(existante.sources or SOURCES_OFFICIELLES),
            }

        with atomic(self.db):
            anomalie = AnomalieEvacuationIA(
                plan_id=plan.id,
                territoire_id=plan.territoire_id,
                type_anomalie=ANOMALIE_MANQUANTE,
                gravite=analyse.get("gravite", "haute"),
                statut=STATUT_ANOMALIE_SIGNALEE,
                exercice=plan.exercice,
                motif_code=None,
                precision="",
                raison=analyse["raison"],
                recommandation_humaine=analyse.get("recommandation_humaine", ""),
                risques_loi_24_04=list(analyse.get("risques_loi_24_04", [])),
                sources=list(analyse.get("sources", SOURCES_OFFICIELLES)),
                declaree_par_id=None,
                signalee_le=_now(),
            )
            self.db.add(anomalie)
            self.db.flush()

            destinataires = self._destinataires_pcf(plan)
            notifs = notifier(
                self.db,
                destinataires,
                Evenement.ANOMALIE_EVACUATION_IA,
                # « [EXERCICE] » est déjà ajouté au début par notifier.
                f"[Signalement IA] {anomalie.raison.removeprefix(PREFIXE_EXERCICE)} — Simple signalement, aucune action automatique.",
                "plan",
                plan.id,
                exercice=plan.exercice,
            )
            anomalie.destinataires_notifies = len(notifs)
            journaliser(
                self.db,
                user,
                "ANOMALIE_EVACUATION_IA_SIGNALEE",
                "plan",
                plan.id,
                anomalie=anomalie.id,
                type_anomalie=ANOMALIE_MANQUANTE,
                risques_loi_24_04=anomalie.risques_loi_24_04,
                action_automatique=False,
                destinataires=len(notifs),
            )
        self.db.refresh(anomalie)
        return {
            "anomalie_detectee": True,
            "deja_signalee": False,
            "anomalie": anomalie,
            "raison": anomalie.raison,
            "recommandation_humaine": anomalie.recommandation_humaine,
            "risques_loi_24_04": list(anomalie.risques_loi_24_04 or []),
            "action_automatique": False,
            "mention_gouvernance": MENTION_GOUVERNANCE,
            "sources": list(anomalie.sources or SOURCES_OFFICIELLES),
        }

    def acquitter(self, anomalie_id: int, user: User) -> AnomalieEvacuationIA:
        """Le PCF concerné accuse prise en compte du signalement IA (aucune action automatique)."""
        anomalie = self.db.get(AnomalieEvacuationIA, anomalie_id)
        if anomalie is None:
            raise NotFoundError("Anomalie d'évacuation introuvable.")
        if user.role_code != RoleCode.MINISTRE and anomalie.plan.territoire_id not in territoires_concernes(self.db, user):
            raise NotFoundError("Anomalie d'évacuation introuvable.")
        if not self.peut_lire(user, anomalie.plan):
            raise PermissionDeniedError("Seul le PCF concerné (ou l'autorité du plan) peut acquitter ce signalement.")
        if anomalie.statut != STATUT_ANOMALIE_SIGNALEE:
            return anomalie
        if not self.peut_acquitter(user, anomalie):
            raise PermissionDeniedError("Seul le PCF concerné (ou l'autorité du plan) peut acquitter ce signalement.")

        with atomic(self.db):
            anomalie.statut = STATUT_ANOMALIE_ACQUITTEE
            anomalie.acquittee_par_id = user.id
            anomalie.acquittee_le = _now()
            self.db.flush()
            journaliser(
                self.db,
                user,
                "ANOMALIE_EVACUATION_IA_ACQUITTEE",
                "plan",
                anomalie.plan_id,
                anomalie=anomalie.id,
                **au_nom_de_plan(user, anomalie.plan, self.db),
            )
        self.db.refresh(anomalie)
        return anomalie

    def lister_plan(self, plan_id: int, user: User) -> list[AnomalieEvacuationIA]:
        self._verifier_role(user)
        plan = self._plan_lisible(plan_id, user)
        if not self.peut_lire(user, plan):
            return []  # comme L3 : rien pour un module qui n'est pas la Protection civile
        return list(
            self.db.scalars(
                select(AnomalieEvacuationIA)
                .where(AnomalieEvacuationIA.plan_id == plan.id)
                .order_by(AnomalieEvacuationIA.id.desc())
            )
        )

    def lister(self, user: User, seulement_actives: bool = False) -> list[AnomalieEvacuationIA]:
        self._verifier_role(user)
        stmt = select(AnomalieEvacuationIA).join(Plan, AnomalieEvacuationIA.plan_id == Plan.id)
        if user.role_code != RoleCode.MINISTRE:
            stmt = stmt.where(Plan.territoire_id.in_(territoires_concernes(self.db, user)))
        if seulement_actives:
            stmt = stmt.where(AnomalieEvacuationIA.statut == STATUT_ANOMALIE_SIGNALEE, Plan.etat == "declenche")
        rows = self.db.scalars(stmt.order_by(AnomalieEvacuationIA.id.desc()).limit(100))
        return [a for a in rows if self.peut_lire(user, a.plan)]
