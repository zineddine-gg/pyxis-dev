"""L5 : suivi des mesures de relèvement par les modules qui en ont la charge.

Règles (vérifiées par le serveur, choix de l'application OC-L5) :
- lecture : mêmes lecteurs que les points de situation (l'autorité du territoire du plan ou d'un niveau supérieur, le
  PCF et le PCO d'un module mobilisé sur le plan) ; le suivi d'un plan levé reste lisible ;
- modification : pendant la phase de relèvement d'un plan déclenché, par le PCF ou le PCO d'un module chargé de la
  mesure, d'un territoire concerné par le plan ; un module ne change que sa propre ligne ;
- relecture L5 (choix le plus strict, OC-15, à faire valider) :
  * un module mobilisé pour le relèvement ne déclare une mesure « en cours » ou « faite » qu'une fois ENGAGÉ par son PCF
    (L1 : un module « en attente » n'a pas d'agents sur le terrain) ; « non commencée » reste possible ;
  * un module chargé d'une mesure mais absent de la table du relèvement du type (OC-11 : la santé, module 3, et la
    solidarité, module 5, ne figurent dans aucune liste du relèvement) est libéré au passage en relèvement ; il suit
    quand même sa mesure (loi 24-04, art. 80 : soutien psychologique et santé) s'il a été ENGAGÉ sur le plan pendant
    l'urgence. Un module jamais engagé n'a pas de ligne : une ligne que personne ne peut remplir n'est pas comptée ;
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
from app.modules.plans.modules_prevus import numeros_prevus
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
        self._releve_par_type: dict[int, set[int]] = {}

    # ------------------------------------------------------------------ données

    def _modules(self) -> dict[int, Module]:
        numeros = {n for m in MESURES.values() for n in m["modules"]}
        return {m.numero: m for m in self.db.scalars(select(Module).where(Module.numero.in_(numeros)))}

    def _lignes(self, plan: Plan) -> dict[tuple[str, int], SuiviReleve]:
        return {(s.mesure, s.module_id): s for s in self.db.scalars(select(SuiviReleve).where(SuiviReleve.plan_id == plan.id))}

    @staticmethod
    def _mobilises(plan: Plan, actifs: bool) -> set[int]:
        return {mm.module.numero for mm in plan.modules if mm.libere_le is None or not actifs}

    def _numeros_releve(self, plan: Plan) -> set[int]:
        """Modules de la table du relèvement pour le type du plan (OC-11, ModuleParType). Lot 0 (18/12) : la liste
        figée au déclenchement du plan d'abord (`Plan.modules_prevus`), la table seulement pour un ancien plan."""
        if plan.id not in self._releve_par_type:
            self._releve_par_type[plan.id] = set(numeros_prevus(self.db, plan, "rehabilitation"))
        return self._releve_par_type[plan.id]

    def _situation(self, plan: Plan, numero: int) -> tuple[bool, bool]:
        """(suivable, peut_avancer) d'un module chargé d'une mesure sur ce plan.

        Mobilisé pour le relèvement (table du type, ou ancienne ligne supplémentaire) : suivable ; il avance (« en
        cours », « faite ») seulement s'il est engagé maintenant. Absent de la table du relèvement (libéré au passage) :
        suivable et peut avancer s'il a été engagé sur le plan. Jamais mobilisé, ou libéré sans avoir été engagé : pas
        de ligne. Après la levée, les mêmes lignes restent (le rapport de levée)."""
        lignes = [mm for mm in plan.modules if mm.module.numero == numero]
        if not lignes:
            return False, False
        actives = [mm for mm in lignes if mm.libere_le is None]
        if numero in self._numeros_releve(plan) or any(mm.supplementaire for mm in lignes):
            return True, any(mm.engage for mm in actives)
        a_ete_engage = any(mm.engage_le is not None or mm.engage for mm in lignes)
        return a_ete_engage, a_ete_engage

    def _peut_modifier(self, user: User, plan: Plan, numero: int) -> bool:
        return (
            plan.actif
            and plan.phase == "rehabilitation"
            and user.role_code in ROLES
            and user.module is not None
            and user.module.numero == numero
            and user.territoire_id in self.points._territoires_module(plan)
            and self._situation(plan, numero)[0]
        )

    def mesures(self, plan: Plan, user: User | None = None) -> list[dict]:
        """Les mesures et, pour chacune, les modules qui en ont la charge et qui peuvent la suivre sur ce plan
        (`_situation`). Une mesure sans module qui puisse la suivre n'apparaît pas."""
        modules = self._modules()
        lignes = self._lignes(plan)
        actifs = self._mobilises(plan, actifs=True)
        resultat = []
        for code, mesure in MESURES.items():
            suivis = []
            for numero in mesure["modules"]:
                module = modules.get(numero)
                if module is None:
                    continue
                suivable, peut_avancer = self._situation(plan, numero)
                ligne = lignes.get((code, module.id))
                if not suivable and ligne is None:
                    continue
                etat = ligne.etat if ligne else "non_commence"
                suivis.append({
                    "numero": numero,
                    "nom": module.nom,
                    "nom_arabe": module.nom_arabe or "",
                    "mobilise": numero in actifs,
                    "peut_avancer": peut_avancer,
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
        suivable, peut_avancer = self._situation(plan, numero)
        if not suivable:
            raise ConflictError("Votre module n'a pas été engagé sur ce plan : il ne suit pas cette mesure.")
        if etat != "non_commence" and not peut_avancer:
            raise ConflictError(
                "Votre module est en attente : son PCF doit d'abord l'engager (« Engager mon module ») avant de "
                "déclarer une mesure en cours ou faite."
            )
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
             "modules": [{k: s[k] for k in ("numero", "nom", "nom_arabe", "etat", "etat_libelle", "commentaire", "maj_le")}
                         for s in m["modules"]]}
            for m in self.mesures(plan)
        ]
