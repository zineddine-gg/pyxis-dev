"""Suite 13, tâche 100 : ce qui doit être prêt avant de soumettre ou d'approuver le plan (décret 19-59, art. 9).

L'art. 9 : le plan est élaboré sur la base « de la connaissance des risques menaçant la wilaya ou la commune, en fonction
de l'historicité et de la cartographie y afférentes » et de « la synthèse de l'analyse des risques ». D'où trois contrôles,
bloquants à la soumission et vérifiés de nouveau à l'approbation :
- CC-13 : au moins une zone à risque sur la carte du plan (fiche 01) ;
- CC-14 : l'historique des catastrophes est rempli, ou le secrétaire général déclare « aucune catastrophe connue » ;
- CC-15 : la synthèse de l'analyse des risques est dictée (ou écrite), ou jointe en PDF ou en image.

Choix de l'application : la déclaration et la synthèse appartiennent à une version du plan, sont écrites par le secrétaire
général du territoire tant que le plan est en rédaction, et ne bougent plus ensuite (`verrou`). Le texte de la synthèse est
repris de la version en vigueur à l'ouverture d'une nouvelle version, comme les fiches ; la pièce jointe et la déclaration
ne le sont pas.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import BinaryIO

from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.redaction import verrou
from app.modules.redaction.models import PlanOrsec

SYNTHESE_MIN = 30
SYNTHESE_MAX = 6000
CODES = ("CC-13", "CC-14", "CC-15")


def zones(plan: PlanOrsec) -> list:
    """Zones à risque de la carte du plan : les mêmes que la fiche 01 et l'export."""
    from app.modules.redaction.export import zones_du_plan

    return zones_du_plan(plan)


def nombre_evenements(db: Session, plan: PlanOrsec) -> int:
    from app.modules.redaction.historique_catastrophes import HistoriqueService

    return len(HistoriqueService(db).lignes(plan))


def manques(db: Session, plan: PlanOrsec) -> dict[str, list[str]]:
    """Ce qui manque, par contrôle (détails en français, traduits par `controles.detail_ar`)."""
    res: dict[str, list[str]] = {code: [] for code in CODES}
    if not zones(plan):
        res["CC-13"].append("Aucune zone à risque sur la carte du territoire")
    if plan.aucune_catastrophe_le is None and nombre_evenements(db, plan) == 0:
        res["CC-14"].append("Historique vide : saisissez les catastrophes passées ou déclarez « aucune catastrophe connue »")
    if not (plan.synthese_risques or "").strip() and not plan.synthese_fichier:
        res["CC-15"].append("Synthèse de l'analyse des risques absente")
    return res


class PreparationService:
    def __init__(self, db: Session):
        from app.modules.redaction.service import RedactionService

        self.db = db
        self.redaction = RedactionService(db)

    def plan(self, user: User, plan_id: int) -> PlanOrsec:
        return self.redaction.get_entier_for(plan_id, user)

    @staticmethod
    def peut_modifier(user: User, plan: PlanOrsec) -> bool:
        return (plan.etat == "en_redaction" and user.role_code == RoleCode.SECRETAIRE_GENERAL
                and user.territoire_id == plan.territoire_id)

    def _exiger(self, user: User, plan_id: int) -> PlanOrsec:
        plan = self.redaction.get_for(plan_id, user)
        if user.role_code != RoleCode.SECRETAIRE_GENERAL or user.territoire_id != plan.territoire_id:
            raise PermissionDeniedError("Seul le secrétaire général du territoire prépare cette partie du plan.")
        verrou.exiger_en_redaction(plan)
        return plan

    def declarer_aucune_catastrophe(self, user: User, plan_id: int, declare: bool) -> PlanOrsec:
        plan = self._exiger(user, plan_id)
        if declare and nombre_evenements(self.db, plan):
            raise ConflictError("L'historique contient déjà des catastrophes : la déclaration n'a pas lieu d'être.")
        with atomic(self.db):
            verrou.verrouiller(self.db, plan)
            plan.aucune_catastrophe_le = datetime.now(UTC) if declare else None
            plan.aucune_catastrophe_par_id = user.id if declare else None
            journaliser(self.db, user, "PLAN_ORSEC_AUCUNE_CATASTROPHE", "plan_orsec", plan.id, declare=declare)
        self.db.refresh(plan)
        return plan

    def ecrire_synthese(self, user: User, plan_id: int, texte: str | None) -> PlanOrsec:
        plan = self._exiger(user, plan_id)
        propre = "\n".join(" ".join(ligne.split()) for ligne in (texte or "").strip().splitlines()).strip()
        if propre and len(propre) < SYNTHESE_MIN:
            raise BusinessRuleError(f"Synthèse de l'analyse des risques : {SYNTHESE_MIN} caractères au moins.")
        if len(propre) > SYNTHESE_MAX:
            raise BusinessRuleError(f"Synthèse de l'analyse des risques : {SYNTHESE_MAX} caractères au plus.")
        with atomic(self.db):
            verrou.verrouiller(self.db, plan)
            plan.synthese_risques = propre or None
            plan.synthese_le, plan.synthese_par_id = datetime.now(UTC), user.id
            journaliser(self.db, user, "PLAN_ORSEC_SYNTHESE", "plan_orsec", plan.id, caracteres=len(propre))
        self.db.refresh(plan)
        return plan

    def joindre_synthese(self, user: User, plan_id: int, flux: BinaryIO, type_media: str | None) -> PlanOrsec:
        plan = self._exiger(user, plan_id)
        nom = self.redaction.scans.save(flux, type_media)
        try:
            return self._changer_piece(user, plan, nom)
        except BaseException:
            self.redaction.scans.delete(nom)
            raise

    def retirer_piece(self, user: User, plan_id: int) -> PlanOrsec:
        plan = self._exiger(user, plan_id)
        if not plan.synthese_fichier:
            raise NotFoundError("Aucun document joint.")
        return self._changer_piece(user, plan, None)

    def _changer_piece(self, user: User, plan: PlanOrsec, nom: str | None) -> PlanOrsec:
        ancien = plan.synthese_fichier
        with atomic(self.db):
            verrou.verrouiller(self.db, plan)
            plan.synthese_fichier = nom
            plan.synthese_le, plan.synthese_par_id = datetime.now(UTC), user.id
            journaliser(self.db, user, "PLAN_ORSEC_SYNTHESE_JOINTE" if nom else "PLAN_ORSEC_SYNTHESE_RETIREE",
                        "plan_orsec", plan.id, remplace=bool(ancien))
        if ancien:
            self.redaction.scans.delete(ancien)
        self.db.refresh(plan)
        return plan

    def piece(self, user: User, plan_id: int):
        plan = self.plan(user, plan_id)
        chemin = self.redaction.scans.path(plan.synthese_fichier)
        if chemin is None:
            raise NotFoundError("Aucun document joint.")
        return (chemin, self.redaction.scans.media_type(plan.synthese_fichier),
                f"{plan.reference}-synthese-risques{chemin.suffix}")
