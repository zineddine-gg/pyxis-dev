"""L5 : suivi des mesures de relèvement par les modules qui en ont la charge.

Règles (vérifiées par le serveur, choix de l'application OC-L5) :
- lecture : mêmes lecteurs que les points de situation (l'autorité du territoire du plan ou d'un niveau supérieur, le
  PCF et le PCO d'un module mobilisé sur le plan) ; le suivi d'un plan levé reste lisible ;
- modification : pendant la phase de relèvement d'un plan déclenché, par le PCF ou le PCO d'un module chargé de la
  mesure, mobilisé sur le plan, d'un territoire concerné par le plan ; un module ne change que sa propre ligne ;
- l'état se choisit dans la liste (non commencée, en cours, faite) ; la précision dictée l'accompagne, jamais seule ;
- chaque changement est journalisé (main courante du plan) ; le rapport de levée reprend le suivi.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.releve.models import SuiviReleve
from app.modules.releve.referentiel import COMMENTAIRE_MAX, ETATS, MESURES

ROLES = (RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE)


def _iso(valeur: datetime | None) -> str | None:
    if valeur is None:
        return None
    if valeur.tzinfo is None:
        valeur = valeur.replace(tzinfo=UTC)
    return valeur.isoformat()


class ReleveService:
    def __init__(self, db: Session):
        self.db = db
        self.points = PointSituationService(db)

    # ------------------------------------------------------------------ données

    def _modules(self) -> dict[int, Module]:
        numeros = {n for m in MESURES.values() for n in m["modules"]}
        return {m.numero: m for m in self.db.scalars(select(Module).where(Module.numero.in_(numeros)))}

    def _lignes(self, plan: Plan) -> dict[tuple[str, int], SuiviReleve]:
        return {(s.mesure, s.module_id): s for s in self.db.scalars(select(SuiviReleve).where(SuiviReleve.plan_id == plan.id))}

    @staticmethod
    def _mobilises(plan: Plan, actifs: bool) -> set[int]:
        return {mm.module.numero for mm in plan.modules if mm.libere_le is None or not actifs}

    def _peut_modifier(self, user: User, plan: Plan, numero: int) -> bool:
        return (
            plan.actif
            and plan.phase == "rehabilitation"
            and user.role_code in ROLES
            and user.module is not None
            and user.module.numero == numero
            and user.territoire_id in self.points._territoires_module(plan)
            and numero in self._mobilises(plan, actifs=True)
        )

    def mesures(self, plan: Plan, user: User | None = None) -> list[dict]:
        """Les mesures et, pour chacune, les modules qui en ont la charge et qui sont (ou ont été) mobilisés sur le
        plan. Une mesure dont aucun module n'est mobilisé n'apparaît pas."""
        modules = self._modules()
        lignes = self._lignes(plan)
        mobilises = self._mobilises(plan, actifs=False)
        actifs = self._mobilises(plan, actifs=True)
        resultat = []
        for code, mesure in MESURES.items():
            suivis = []
            for numero in mesure["modules"]:
                module = modules.get(numero)
                if module is None or numero not in mobilises:
                    continue
                ligne = lignes.get((code, module.id))
                etat = ligne.etat if ligne else "non_commence"
                suivis.append({
                    "numero": numero,
                    "nom": module.nom,
                    "mobilise": numero in actifs,
                    "etat": etat,
                    "etat_libelle": ETATS[etat],
                    "commentaire": ligne.commentaire if ligne else None,
                    "maj_le": _iso(ligne.maj_le) if ligne else None,
                    "peut_modifier": user is not None and self._peut_modifier(user, plan, numero),
                })
            if suivis:
                faits = sum(1 for s in suivis if s["etat"] == "fait")
                resultat.append({"code": code, "libelle": mesure["libelle"], "faits": faits, "total": len(suivis),
                                 "modules": suivis})
        return resultat

    # ------------------------------------------------------------------ routes

    def lire(self, plan_id: int, user: User) -> dict:
        plan = self.points._plan_lisible(plan_id, user)
        try:
            self.points._lecteur(user, plan)
        except PermissionDeniedError:
            raise PermissionDeniedError(
                "Le suivi du relèvement est réservé à l'autorité et aux modules mobilisés sur le plan."
            ) from None
        return {
            "plan_id": plan.id,
            "reference": plan.reference,
            "libelle": plan.libelle,
            "actif": plan.actif,
            "phase": plan.phase,
            "en_releve": plan.phase == "rehabilitation",
            "mesures": self.mesures(plan, user),
        }

    def modifier(self, plan_id: int, user: User, mesure: str, etat: str, commentaire: str | None) -> dict:
        plan = self.points._plan_lisible(plan_id, user)
        if mesure not in MESURES:
            raise NotFoundError("Mesure de relèvement inconnue.")
        if etat not in ETATS:
            raise BusinessRuleError("État inconnu : non commencée, en cours ou faite.")
        texte = (commentaire or "").strip() or None
        if texte is not None and len(texte) > COMMENTAIRE_MAX:
            raise BusinessRuleError(f"La précision dictée ne dépasse pas {COMMENTAIRE_MAX} caractères.")
        if user.role_code not in ROLES or user.module is None:
            raise PermissionDeniedError("Seuls le PCF et le PCO d'un module chargé de la mesure la suivent.")
        numero = user.module.numero
        if numero not in MESURES[mesure]["modules"]:
            raise PermissionDeniedError("Votre module n'est pas chargé de cette mesure de relèvement.")
        if user.territoire_id not in self.points._territoires_module(plan):
            raise PermissionDeniedError("Votre territoire n'est pas concerné par ce plan.")
        if not plan.actif:
            raise ConflictError("Le plan est levé : le suivi du relèvement ne se modifie plus.")
        if plan.phase != "rehabilitation":
            raise ConflictError("Le suivi des mesures commence avec la phase de relèvement.")
        if numero not in self._mobilises(plan, actifs=True):
            raise ConflictError("Votre module n'est pas mobilisé sur ce plan.")
        ligne = self.db.scalar(select(SuiviReleve).where(
            SuiviReleve.plan_id == plan.id, SuiviReleve.mesure == mesure, SuiviReleve.module_id == user.module_id))
        with atomic(self.db):
            if ligne is None:
                ligne = SuiviReleve(plan_id=plan.id, mesure=mesure, module_id=user.module_id, maj_par_id=user.id)
                self.db.add(ligne)
            ligne.etat = etat
            ligne.commentaire = texte
            ligne.maj_par_id = user.id
            ligne.maj_le = datetime.now(UTC)
            self.db.flush()
            # La précision dictée reste hors de la main courante (pas de texte libre) ; le rapport de levée la reprend.
            journaliser(self.db, user, "RELEVE_MESURE", "plan", plan.id, module=numero, mesure=mesure, etat=etat,
                        libelle=MESURES[mesure]["libelle"])
        return self.lire(plan_id, user)

    # ------------------------------------------------------------------ rapport de levée

    def pour_rapport(self, plan: Plan) -> list[dict] | None:
        """Suivi à la levée, pour le rapport : absent (None) si le plan n'est jamais passé en relèvement."""
        if plan.phase != "rehabilitation":
            return None
        return [
            {"code": m["code"], "libelle": m["libelle"],
             "modules": [{k: s[k] for k in ("numero", "nom", "etat", "etat_libelle", "commentaire", "maj_le")}
                         for s in m["modules"]]}
            for m in self.mesures(plan)
        ]
