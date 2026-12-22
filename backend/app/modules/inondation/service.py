"""Plan d'intervention inondation : consultation du plan de la DPC et suivi des démarches des modules.

Règles (toutes vérifiées par le serveur) :
- le suivi n'existe que pour un plan « Inondations » (C2) visible par le compte ;
- seuls les 9 modules décrits par le plan inondation de la DPC ont des démarches (la fiche 02 du canevas ORSEC, elle,
  mobilise les 13 modules) ;
- une action se coche ou se décoche seulement pendant que le plan est déclenché, par un compte du module,
  sur un territoire concerné par le plan : le PCF du module pour l'alerte n° 1, l'alerte n° 2 et le PCF,
  le responsable du module (PCO) pour les actions au PCO ; le module doit être mobilisé sur le plan ;
- chaque geste est journalisé.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.inondation import referentiel as ref
from app.modules.inondation.models import ActionInondation
from app.modules.journal.service import journaliser
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan
from app.modules.plans.service import PlanService
from app.modules.risques.models import ZoneRisque

TYPE_INONDATION = "C2"
ROLE_LIBELLE = {RoleCode.DIRECTEUR_MODULE: "PCF du module", RoleCode.RESPONSABLE_MODULE: "Responsable du module (PCO)"}


class InondationService:
    def __init__(self, db: Session):
        self.db = db
        self.plans = PlanService(db)

    # ------------------------------------------------------------------ référentiel

    def _modules(self) -> dict[int, Module]:
        return {m.numero: m for m in self.db.scalars(select(Module).where(Module.numero.in_(ref.MODULES_INONDATION)))}

    def referentiel(self) -> dict:
        modules = self._modules()
        return {
            "source": ref.SOURCE,
            "declencheurs": ref.DECLENCHEURS_ALERTE_1,
            "phases": [
                {**{k: v for k, v in phase.items() if k != "actions"},
                 "role_libelle": ROLE_LIBELLE[RoleCode(phase["role"])],
                 "actions": [{"code": code, "libelle": libelle} for code, libelle in phase["actions"]]}
                for phase in ref.PHASES
            ],
            "modules": [
                {"numero": numero, "nom": modules[numero].nom if numero in modules else fiche["intitule"], **fiche}
                for numero, fiche in sorted(ref.MODULES.items())
            ],
            "sites": [{"secteur": s, "commune": c, "sites": list(sites)} for s, c, sites in ref.SITES_HEBERGEMENT],
            "points_sensibles": [{"commune": c, "point": p, "structure": s} for c, p, s in ref.POINTS_SENSIBLES],
            "bilan_feux": ref.BILAN_FEUX,
        }

    def public(self) -> dict:
        """Information de la population : sites d'hébergement, secours (Protection civile, santé), voies inondées,
        zones à risque actives (plan inondation et bilan feux de la DPC) et actions de sensibilisation."""
        zones = self.db.scalars(select(ZoneRisque).where(ZoneRisque.actif.is_(True)).order_by(ZoneRisque.id))
        return {
            "source": ref.SOURCE,
            "sites": [{"secteur": s, "commune": c, "sites": list(sites)} for s, c, sites in ref.SITES_HEBERGEMENT],
            "secours": [{"nom": n, "commune": c, "nature": "protection_civile"} for n, c in ref.UNITES_PROTECTION_CIVILE]
            + [{"nom": n, "commune": c, "nature": "sante"} for n, c in ref.ETABLISSEMENTS_SANTE],
            "voies": [{"commune": c, "voie": v} for c, v in ref.VOIES_A_EVITER],
            "zones": [
                {"libelle": z.libelle, "commune": z.territoire.nom, "type_code": z.type_code, "niveau": z.niveau,
                 "latitude": z.latitude, "longitude": z.longitude, "rayon_m": z.rayon_m}
                for z in zones
            ],
            "sensibilisation": [{"date": d, "commune": c, "lieu": lieu, "partenaires": p}
                                for d, c, lieu, p in ref.SENSIBILISATION_FEUX_2024],
        }

    # ------------------------------------------------------------------ suivi des démarches

    def plans_inondation(self, user: User) -> list[Plan]:
        return [p for p in self.plans.actifs(user) if p.type_code == TYPE_INONDATION]

    def _plan(self, user: User, plan_id: int) -> Plan:
        plan = self.plans.get_for(plan_id, user)
        if plan.type_code != TYPE_INONDATION:
            raise BusinessRuleError("Ce plan n'est pas un plan « Inondations » : pas de démarches du plan inondation.")
        return plan

    def _mobilises(self, plan: Plan) -> set[int]:
        return {m.module.numero for m in plan.modules if m.libere_le is None}

    def _peut_agir(self, user: User, plan: Plan) -> bool:
        return (
            plan.actif
            and user.role_code in ROLE_LIBELLE
            and user.module is not None
            and user.territoire_id in self.plans._territoires_module(plan)
        )

    def suivi(self, user: User, plan_id: int) -> dict:
        plan = self._plan(user, plan_id)
        faites = {(a.module_id, a.code): a for a in self.db.scalars(
            select(ActionInondation).where(ActionInondation.plan_id == plan.id))}
        modules = self._modules()
        mobilises = self._mobilises(plan)
        peut_agir = self._peut_agir(user, plan)
        total = sum(len(phase["actions"]) for phase in ref.PHASES)
        lignes = []
        for numero in ref.MODULES_INONDATION:
            module = modules.get(numero)
            if module is None:
                continue
            phases = []
            for phase in ref.PHASES:
                actions = []
                for code, libelle in phase["actions"]:
                    action = faites.get((module.id, code))
                    actions.append({
                        "code": code, "libelle": libelle, "fait": action is not None,
                        "fait_par": action.fait_par.nom_complet if action else None,
                        "fait_le": action.fait_le if action else None,
                    })
                phases.append({
                    "code": phase["code"], "faites": sum(a["fait"] for a in actions), "total": len(actions),
                    "peut_cocher": peut_agir and numero in mobilises and user.module.numero == numero
                    and user.role_code == phase["role"],
                    "actions": actions,
                })
            faites_module = sum(p["faites"] for p in phases)
            lignes.append({
                "numero": numero, "nom": module.nom, "fiche": ref.MODULES[numero]["fiche"],
                "mobilise": numero in mobilises, "faites": faites_module, "total": total,
                "est_mon_module": user.module is not None and user.module.numero == numero, "phases": phases,
            })
        lignes.sort(key=lambda m: (not m["est_mon_module"], m["numero"]))
        return {"plan_id": plan.id, "reference": plan.reference, "libelle": plan.libelle, "actif": plan.actif,
                "phase": plan.phase, "exercice": plan.exercice, "declenche_le": plan.declenche_le, "modules": lignes}

    def cocher(self, user: User, plan_id: int, numero: int, code: str, fait: bool) -> dict:
        plan = self._plan(user, plan_id)
        phase = ref.ACTIONS.get(code)
        if phase is None:
            raise BusinessRuleError("Action inconnue du plan d'intervention inondation (fiche 03-01).")
        if numero not in ref.MODULES:
            raise BusinessRuleError("Le plan inondation de la Protection civile ne décrit aucune démarche pour ce module.")
        if not plan.actif:
            raise BusinessRuleError("Le plan est levé : les démarches ne se modifient plus.")
        if user.role_code not in ROLE_LIBELLE or user.module is None or user.module.numero != numero:
            raise PermissionDeniedError("Seuls le PCF et le responsable du module cochent les démarches de leur module.")
        if user.role_code != phase["role"]:
            raise PermissionDeniedError(
                f"« {phase['titre']} » relève du {ROLE_LIBELLE[RoleCode(phase['role'])].lower()}.")
        if user.territoire_id not in self.plans._territoires_module(plan):
            raise PermissionDeniedError("Votre territoire n'est pas concerné par ce plan.")
        if numero not in self._mobilises(plan):
            raise BusinessRuleError("Votre module n'est pas mobilisé sur ce plan.")
        existante = self.db.scalar(select(ActionInondation).where(
            ActionInondation.plan_id == plan.id, ActionInondation.module_id == user.module_id, ActionInondation.code == code))
        libelle = dict(phase["actions"])[code]
        with atomic(self.db):
            if fait and existante is None:
                action = ActionInondation(plan_id=plan.id, module_id=user.module_id, code=code, fait_par_id=user.id)
                self.db.add(action)
                self.db.flush()
                journaliser(self.db, user, "INONDATION_ACTION_FAITE", "plan", plan.id, module=numero, code=code,
                            libelle=libelle)
            elif not fait and existante is not None:
                self.db.delete(existante)
                journaliser(self.db, user, "INONDATION_ACTION_ANNULEE", "plan", plan.id, module=numero, code=code,
                            libelle=libelle)
        return self.suivi(user, plan_id)
