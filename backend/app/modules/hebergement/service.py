"""Sites d'hébergement provisoire du module 7 (L6 ; décret 19-59, art. 16 ; loi 24-04, art. 68). Partie soumise à un
ordre de changement (OC) avant fusion.

Choix de l'application (L6, à valider dans l'OC) :
- le PCF du module 7 d'un territoire recense les sites de son territoire à partir des documents de la Protection civile
  (référence du document obligatoire) et les retire avec un motif ; rien n'est pré-rempli ;
- pendant un plan déclenché sur le territoire du site (ou sur sa wilaya) où le module 7 est mobilisé, le PCO ou le PCF
  du module 7 du territoire du site l'ouvre, tient son occupation (nombre de personnes, jamais plus que la capacité)
  et le ferme ;
- l'autorité, le secrétaire général et les comptes des modules du territoire lisent les sites ; les lecteurs du plan
  lisent l'hébergement du plan (sites ouverts, occupation, capacité), repris à la console du plan.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.hebergement.models import (
    CAPACITE_MAX, MOTIFS_RETRAIT, NOM_MAX, NUMERO_MODULE_HEBERGEMENT, SOURCE_MAX, OccupationSite, SiteHebergement,
)
from app.modules.journal.service import journaliser
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.models import Plan
from app.modules.plans.service import PlanService
from app.modules.territoires.repository import TerritoireRepository


def _now() -> datetime:
    return datetime.now(UTC)


class HebergementService:
    def __init__(self, db: Session):
        self.db = db
        self.territoires = TerritoireRepository(db)
        self.module7 = ModuleRepository(db).by_numero(NUMERO_MODULE_HEBERGEMENT)

    # ------------------------------------------------------------------ droits

    def _du_module7(self, user: User, roles: set[str]) -> bool:
        return (
            self.module7 is not None and user.module_id == self.module7.id and user.role_code in roles
            and user.territoire_id is not None
        )

    def _exiger_pcf(self, user: User) -> None:
        if not self._du_module7(user, {RoleCode.DIRECTEUR_MODULE}):
            raise PermissionDeniedError("Seul le PCF du module 7 recense les sites d'hébergement de son territoire.")

    def territoires_lisibles(self, user: User) -> set[int]:
        territoire = user.territoire
        if territoire is None:
            raise PermissionDeniedError("Compte sans territoire.")
        ids = {territoire.id}
        if territoire.type == "wilaya":
            ids |= {c.id for c in self.territoires.children(territoire.id)}
        return ids

    # ------------------------------------------------------------------ sites

    def lister(self, user: User, territoire_id: int | None = None, avec_retires: bool = False) -> list[SiteHebergement]:
        ids = self.territoires_lisibles(user)
        if territoire_id is not None:
            if territoire_id not in ids:
                return []
            ids = {territoire_id}
        stmt = select(SiteHebergement).where(SiteHebergement.territoire_id.in_(ids))
        if not avec_retires:
            stmt = stmt.where(SiteHebergement.actif.is_(True))
        return list(self.db.scalars(stmt.order_by(SiteHebergement.nom, SiteHebergement.id)))

    def ajouter(self, user: User, nom: str, capacite: int, source_document: str) -> SiteHebergement:
        self._exiger_pcf(user)
        nom = (nom or "").strip()
        source = (source_document or "").strip()
        if not 3 <= len(nom) <= NOM_MAX:
            raise BusinessRuleError(f"Le nom du site compte de 3 à {NOM_MAX} caractères.")
        if not 5 <= len(source) <= SOURCE_MAX:
            raise BusinessRuleError(
                "Indiquez la référence du document de la Protection civile d'où vient le site (5 caractères au moins)."
            )
        if not 1 <= capacite <= CAPACITE_MAX:
            raise BusinessRuleError("Capacité invalide.")
        with atomic(self.db):
            doublon = self.db.scalar(
                select(SiteHebergement).where(
                    SiteHebergement.territoire_id == user.territoire_id, SiteHebergement.actif.is_(True),
                    SiteHebergement.nom == nom,
                ).limit(1)
            )
            if doublon is not None:
                raise ConflictError("Un site de ce nom est déjà recensé sur votre territoire.")
            site = SiteHebergement(
                territoire_id=user.territoire_id, nom=nom, capacite=capacite, source_document=source,
                cree_par_id=user.id, cree_le=_now(),
            )
            self.db.add(site)
            self.db.flush()
            journaliser(self.db, user, "HEBERGEMENT_SITE_AJOUTE", "site_hebergement", site.id,
                        territoire=user.territoire.nom, nom=nom, capacite=capacite, source=source)
        self.db.refresh(site)
        return site

    def retirer(self, site_id: int, user: User, motif: str) -> SiteHebergement:
        self._exiger_pcf(user)
        site = self.db.get(SiteHebergement, site_id)
        if site is None or site.territoire_id != user.territoire_id:
            raise NotFoundError("Site introuvable.")
        if not site.actif:
            raise ConflictError("Ce site est déjà retiré.")
        if motif not in MOTIFS_RETRAIT:
            raise BusinessRuleError("Motif inconnu.")
        ouvert = self.db.scalar(
            select(OccupationSite).join(Plan, OccupationSite.plan_id == Plan.id).where(
                OccupationSite.site_id == site.id, OccupationSite.ferme_le.is_(None), Plan.etat == "declenche",
            ).limit(1)
        )
        if ouvert is not None:
            raise ConflictError("Ce site est ouvert pendant un plan en cours : fermez-le d'abord.")
        with atomic(self.db):
            site.actif = False
            site.retire_le = _now()
            site.retire_par_id = user.id
            site.motif_retrait = motif
            self.db.flush()
            journaliser(self.db, user, "HEBERGEMENT_SITE_RETIRE", "site_hebergement", site.id,
                        territoire=site.territoire.nom, nom=site.nom, motif=motif)
        self.db.refresh(site)
        return site

    def positionner(self, site_id: int, user: User, latitude: float, longitude: float) -> SiteHebergement:
        """Suite 9, tâche 67a : le PCF du module 7 place un site de son territoire sur la carte (choix de
        l'application)."""
        self._exiger_pcf(user)
        site = self.db.get(SiteHebergement, site_id)
        if site is None or not site.actif or site.territoire_id != user.territoire_id:
            raise NotFoundError("Site introuvable.")
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise BusinessRuleError("Position invalide.")
        with atomic(self.db):
            site.latitude = latitude
            site.longitude = longitude
            self.db.flush()
            journaliser(self.db, user, "HEBERGEMENT_SITE_POSITIONNE", "site_hebergement", site.id,
                        territoire=site.territoire.nom, nom=site.nom, latitude=latitude, longitude=longitude)
        self.db.refresh(site)
        return site

    # ------------------------------------------------------------------ pendant un plan

    def _module7_mobilise(self, plan: Plan) -> bool:
        return self.module7 is not None and any(
            m.module_id == self.module7.id and m.libere_le is None for m in plan.modules
        )

    def _site_et_plan(self, plan_id: int, site_id: int, user: User) -> tuple[Plan, SiteHebergement]:
        if not self._du_module7(user, {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}):
            raise PermissionDeniedError("Seuls le PCO et le PCF du module 7 tiennent l'occupation des sites.")
        plan = self.db.get(Plan, plan_id)
        site = self.db.get(SiteHebergement, site_id)
        if site is None or not site.actif or site.territoire_id != user.territoire_id:
            raise NotFoundError("Site introuvable.")
        if plan is None or plan.territoire_id not in {site.territoire_id, site.territoire.parent_id}:
            raise NotFoundError("Plan introuvable.")
        if not plan.actif:
            raise ConflictError("Ce plan n'est plus en cours.")
        if not self._module7_mobilise(plan):
            raise ConflictError("Le module 7 n'est pas mobilisé sur ce plan.")
        return plan, site

    def _occupation(self, plan_id: int, site_id: int) -> OccupationSite | None:
        return self.db.scalar(
            select(OccupationSite).where(OccupationSite.plan_id == plan_id, OccupationSite.site_id == site_id)
        )

    def ouvrir(self, plan_id: int, site_id: int, user: User) -> OccupationSite:
        plan, site = self._site_et_plan(plan_id, site_id, user)
        occupation = self._occupation(plan.id, site.id)
        if occupation is not None and occupation.ouvert:
            raise ConflictError("Ce site est déjà ouvert pour ce plan.")
        now = _now()
        with atomic(self.db):
            if occupation is None:
                occupation = OccupationSite(plan_id=plan.id, site_id=site.id, ouvert_le=now, ouvert_par_id=user.id,
                                            occupation=0, maj_le=now, maj_par_id=user.id)
                self.db.add(occupation)
            else:
                # Réouverture : l'occupation repart de zéro (choix de l'application).
                occupation.ferme_le = None
                occupation.ferme_par_id = None
                occupation.ouvert_le = now
                occupation.ouvert_par_id = user.id
                occupation.occupation = 0
                occupation.maj_le = now
                occupation.maj_par_id = user.id
            self.db.flush()
            journaliser(self.db, user, "HEBERGEMENT_SITE_OUVERT", "plan", plan.id, site=site.id, nom=site.nom,
                        capacite=site.capacite, exercice=plan.exercice)
        self.db.refresh(occupation)
        return occupation

    def mettre_a_jour(self, plan_id: int, site_id: int, user: User, occupation_nb: int) -> OccupationSite:
        plan, site = self._site_et_plan(plan_id, site_id, user)
        occupation = self._occupation(plan.id, site.id)
        if occupation is None or not occupation.ouvert:
            raise ConflictError("Ouvrez d'abord ce site pour ce plan.")
        if not 0 <= occupation_nb <= site.capacite:
            raise BusinessRuleError(f"L'occupation va de 0 à la capacité du site ({site.capacite}).")
        with atomic(self.db):
            occupation.occupation = occupation_nb
            occupation.maj_le = _now()
            occupation.maj_par_id = user.id
            self.db.flush()
            journaliser(self.db, user, "HEBERGEMENT_OCCUPATION", "plan", plan.id, site=site.id, nom=site.nom,
                        occupation=occupation_nb, capacite=site.capacite, exercice=plan.exercice)
        self.db.refresh(occupation)
        return occupation

    def fermer(self, plan_id: int, site_id: int, user: User) -> OccupationSite:
        plan, site = self._site_et_plan(plan_id, site_id, user)
        occupation = self._occupation(plan.id, site.id)
        if occupation is None or not occupation.ouvert:
            raise ConflictError("Ce site n'est pas ouvert pour ce plan.")
        with atomic(self.db):
            occupation.ferme_le = _now()
            occupation.ferme_par_id = user.id
            self.db.flush()
            journaliser(self.db, user, "HEBERGEMENT_SITE_FERME", "plan", plan.id, site=site.id, nom=site.nom,
                        occupation=occupation.occupation, exercice=plan.exercice)
        self.db.refresh(occupation)
        return occupation

    # ------------------------------------------------------------------ lecture du plan

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[tuple[SiteHebergement, OccupationSite | None]]]:
        """Sites du territoire du plan (et de ses communes pour un plan de wilaya), avec leur ouverture pour ce plan.
        Lecture par les comptes qui lisent le plan (PlanService.get_for)."""
        plan = PlanService(self.db).get_for(plan_id, user)
        ids = {plan.territoire_id}
        if plan.territoire.type == "wilaya":
            ids |= {c.id for c in self.territoires.children(plan.territoire_id)}
        sites = list(self.db.scalars(
            select(SiteHebergement).where(SiteHebergement.territoire_id.in_(ids), SiteHebergement.actif.is_(True))
            .order_by(SiteHebergement.nom, SiteHebergement.id)
        ))
        occupations = {
            o.site_id: o for o in self.db.scalars(select(OccupationSite).where(OccupationSite.plan_id == plan.id))
        }
        return plan, [(s, occupations.get(s.id)) for s in sites]
