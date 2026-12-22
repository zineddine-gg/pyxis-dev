"""Circuit de rédaction du plan ORSEC : ouverture → fiches confiées aux PCF → remise → revue → contrôles →
soumission → approbation par l'autorité (arrêté) → en vigueur ; la version précédente est archivée.

Répartition stricte des rôles :
- le secrétaire général ouvre la rédaction, désigne le PCF de chaque module, relance, revoit les fiches remises
  (valider ou renvoyer avec un motif) et soumet le plan ; il ne remplit jamais une fiche lui-même ;
- seul le PCF désigné remplit la fiche de son module, et seulement tant qu'elle n'est pas remise ;
- chaque personne de la fiche (responsable, suppléants, agents) est un compte actif du module sur le territoire
  du plan : nom, prénom, e-mail, organisme et numéros viennent du compte ; le PCF indique la fonction dans le
  module et la catégorie (cadre, maîtrise, exécution). Personne ne peut être inventé dans la fiche.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.cachets.service import CachetService, est_secretariat_communal, est_secretariat_plan
from app.modules.designations import horloge
from app.modules.designations.models import ETATS_OCCUPANTS, Designation, Periode
from app.modules.journal.service import journaliser
from app.modules.moyens.service import MoyenService
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.plans.destinataires import autorites_de, est_autorite
from app.modules.redaction import controles as cc
from app.modules.redaction import preparation
from app.modules.redaction import csv_import
from app.modules.redaction import verrou
from app.modules.redaction.models import ETATS_FIGES, ETATS_OUVERTS, FichePlan, ImportCsv, PlanOrsec
from app.modules.redaction.scans import ScanStorage
from app.modules.redaction.referentiel import (
    MISSIONS_TYPE,
    MOYENS_MAX,
    SUPPLEANTS,
    categorie_valide,
    fonction_valide,
    missions_par_phase,
    missions_valides,
    moyen_valide,
)
from app.modules.territoires.repository import TerritoireRepository

_ETATS_OUVERTS = ETATS_OUVERTS
# Le responsable du module est son directeur (PCF) ou son responsable (PCO) ; les suppléants et les agents sont
# n'importe quel compte du module.
ROLES_RESPONSABLE = {RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE}
MEMBRES_MAX = 500
_IDENTITE = ("nom", "prenom", "email", "telephone", "telephone2")


def _now() -> datetime:
    return datetime.now(UTC)


def _prenom_nom(nom_complet: str) -> tuple[str, str]:
    """« Amine Haddad » → (Amine, Haddad). Un intitulé de compte (« Agent 2 module 5 — El Kseur ») n'est pas
    découpé : il va entier dans le nom, le compte suffit à identifier la personne."""
    propre = nom_complet.replace("(démo)", "").strip()
    mots = propre.split()
    if len(mots) in (2, 3) and not any(c.isdigit() or c in "—()" for c in propre):
        return mots[0], " ".join(mots[1:])
    return "", propre


def _vide(p: object) -> bool:
    """Ligne de personne laissée vide dans le formulaire (aucun compte choisi, aucune identité)."""
    if not isinstance(p, dict):
        return True
    return not isinstance(p.get("compte_id"), int) and not any(str(p.get(k) or "").strip() for k in _IDENTITE)


def categorie_par_defaut(user: User) -> str:
    return "cadre" if user.role_code in ROLES_RESPONSABLE else "execution"


DELIBERATION_MAX = 40


def scan_storage() -> ScanStorage:
    from app.core.config import get_settings

    settings = get_settings()
    return ScanStorage(settings.upload_dir, settings.max_scan_mb)


# Complément de la tâche 51 (suite 7) : actes signés joints au plan, et états où l'autorité peut les joindre.
ACTES_SCAN = ("deliberation", "arrete_designation", "arrete_approbation")
ETATS_SCAN_ACTE = ("soumis", "vise_attente", "approuve", "en_vigueur")
# Champs d'une fiche comparés d'une version à l'autre (tableau « التحيين »).
CHAMPS_FICHE = ("responsable", "suppleants", "membres", "missions", "missions_releve", "moyens")


class RedactionService:
    def __init__(self, db: Session, scans: ScanStorage | None = None):
        self.db = db
        self.users = UserRepository(db)
        self._scans = scans

    @property
    def scans(self) -> ScanStorage:
        if self._scans is None:
            self._scans = scan_storage()
        return self._scans

    # ------------------------------------------------------------------ droits

    @staticmethod
    def est_sg(user: User, plan: PlanOrsec) -> bool:
        return user.role_code == RoleCode.SECRETAIRE_GENERAL and user.territoire_id == plan.territoire_id

    # ------------------------------------------------------------------ semestre du plan (OC-10)

    def futur(self, plan: PlanOrsec) -> bool:
        """Plan préparé pour le prochain semestre : les personnes et le rédacteur viennent des désignations de ce
        semestre. Plan du semestre en cours (ou plus ancien, ou sans semestre) : règle d'avant, rôle du compte."""
        return horloge.est_futur(self.db, plan.periode_id)

    def _directeur_designe(self, compte_id: int, module_id: int, territoire_id: int, periode_id: int) -> Designation | None:
        return self.db.scalar(select(Designation).where(
            Designation.compte_id == compte_id, Designation.role_code == RoleCode.DIRECTEUR_MODULE,
            Designation.module_id == module_id, Designation.territoire_id == territoire_id,
            Designation.periode_id == periode_id, Designation.etat.in_(ETATS_OCCUPANTS)).limit(1))

    def _directeurs_designes(self, territoire_id: int, periode_id: int) -> dict[int, User]:
        designations = self.db.scalars(select(Designation).where(
            Designation.role_code == RoleCode.DIRECTEUR_MODULE, Designation.territoire_id == territoire_id,
            Designation.periode_id == periode_id, Designation.etat.in_(ETATS_OCCUPANTS)).order_by(Designation.id))
        return {d.module_id: d.compte for d in designations if d.compte.actif}

    def est_pcf_du_module(self, user: User, fiche: FichePlan) -> bool:
        plan = fiche.plan
        if self.futur(plan):
            return self._directeur_designe(user.id, fiche.module_id, plan.territoire_id, plan.periode_id) is not None
        return (
            user.role_code == RoleCode.DIRECTEUR_MODULE
            and user.module_id == fiche.module_id
            and user.territoire_id == plan.territoire_id
        )

    def est_redacteur(self, user: User, fiche: FichePlan) -> bool:
        """Le PCF désigné par le secrétaire général pour cette fiche (lui seul la remplit)."""
        return self.est_pcf_du_module(user, fiche) and fiche.redacteur_id == user.id

    @staticmethod
    def _lit_le_plan(user: User, plan: PlanOrsec) -> bool:
        if user.territoire_id == plan.territoire_id:
            return user.role_code in (RoleCode.SECRETAIRE_GENERAL, RoleCode.DIRECTEUR_MODULE) or est_autorite(user, plan.territoire)
        # Le wali suit les plans communaux de sa wilaya (lecture).
        return user.role_code == RoleCode.WALI and plan.territoire.parent_id == user.territoire_id

    def peut_lire_fiche(self, user: User, fiche: FichePlan) -> bool:
        plan = fiche.plan
        # Directeur désigné pour le semestre du plan préparé d'avance (même encore sans rôle) : sa fiche.
        if self.futur(plan) and self.est_pcf_du_module(user, fiche):
            return True
        if user.role_code == RoleCode.DIRECTEUR_MODULE:
            return self.est_pcf_du_module(user, fiche)
        if user.role_code in (RoleCode.RESPONSABLE_MODULE, RoleCode.AGENT_MODULE):
            # Le PCO et l'agent consultent la fiche de leur module dans le plan en vigueur de leur commune.
            return user.module_id == fiche.module_id and user.territoire_id == plan.territoire_id and plan.etat == "en_vigueur"
        return self._lit_le_plan(user, plan)

    # ------------------------------------------------------------------ lecture

    def get(self, plan_id: int) -> PlanOrsec:
        plan = self.db.get(PlanOrsec, plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        return plan

    def get_for(self, plan_id: int, user: User) -> PlanOrsec:
        plan = self.get(plan_id)
        if not self._lit_le_plan(user, plan):
            raise NotFoundError("Plan introuvable.")
        return plan

    def get_entier_for(self, plan_id: int, user: User) -> PlanOrsec:
        """Le plan entier (export, contrôles). Pour le plan du prochain semestre, réservé au secrétaire général et à
        l'autorité : un directeur n'y lit que sa fiche (règle C8), pas les équipes prévues des autres modules."""
        plan = self.get_for(plan_id, user)
        coordonne = user.role_code in (RoleCode.SECRETAIRE_GENERAL, RoleCode.WALI) or est_autorite(user, plan.territoire)
        if self.futur(plan) and not coordonne:
            raise NotFoundError("Plan introuvable.")
        return plan

    def list(self, user: User) -> list[PlanOrsec]:
        if user.territoire_id is None:
            return []
        stmt = select(PlanOrsec)
        if user.role_code == RoleCode.WALI:
            from app.modules.territoires.models import Territoire

            communes = select(Territoire.id).where(Territoire.parent_id == user.territoire_id)
            stmt = stmt.where((PlanOrsec.territoire_id == user.territoire_id) | PlanOrsec.territoire_id.in_(communes))
        else:
            stmt = stmt.where(PlanOrsec.territoire_id == user.territoire_id)
        plans = list(self.db.scalars(stmt.order_by(PlanOrsec.territoire_id, PlanOrsec.version.desc())))
        return [p for p in plans if self._lit_le_plan(user, p)]

    def fiche(self, fiche_id: int, user: User) -> FichePlan:
        fiche = self.db.get(FichePlan, fiche_id)
        if fiche is None or not self.peut_lire_fiche(user, fiche):
            raise NotFoundError("Fiche introuvable.")
        return fiche

    def fiches_du_module(self, user: User) -> list[FichePlan]:
        """Fiche du module de l'utilisateur : plan en vigueur (PCO, agent) et version en cours de rédaction (PCF) ;
        pour un directeur désigné au prochain semestre, la fiche de son module dans le plan de ce semestre."""
        fiches: list[FichePlan] = []
        if user.module_id is not None and user.territoire_id is not None and user.role_code in cc.ROLES_FICHE:
            etats = (
                ("en_vigueur",) if user.role_code in (RoleCode.RESPONSABLE_MODULE, RoleCode.AGENT_MODULE)
                else ("en_vigueur", "en_redaction", "soumis", "vise_attente")
            )
            stmt = (
                select(FichePlan)
                .join(PlanOrsec, FichePlan.plan_id == PlanOrsec.id)
                .where(FichePlan.module_id == user.module_id, PlanOrsec.territoire_id == user.territoire_id, PlanOrsec.etat.in_(etats))
                .order_by(PlanOrsec.version.desc())
            )
            fiches = [f for f in self.db.scalars(stmt) if not self.futur(f.plan)]
        en_cours = horloge.periode_en_cours(self.db)
        prevues = list(self.db.scalars(
            select(Designation).join(Periode, Designation.periode_id == Periode.id).where(
                Designation.compte_id == user.id, Designation.role_code == RoleCode.DIRECTEUR_MODULE,
                Designation.etat.in_(ETATS_OCCUPANTS), Periode.debut > en_cours.debut)))
        for d in prevues:
            stmt = (
                select(FichePlan).join(PlanOrsec, FichePlan.plan_id == PlanOrsec.id)
                .where(FichePlan.module_id == d.module_id, PlanOrsec.territoire_id == d.territoire_id,
                       PlanOrsec.periode_id == d.periode_id, PlanOrsec.etat.in_(("en_redaction", "soumis", "vise_attente", "approuve")))
                .order_by(PlanOrsec.version.desc())
            )
            fiches = list(self.db.scalars(stmt)) + fiches
        return fiches

    # ------------------------------------------------------------------ ouverture (secrétaire général)

    def revision_ouverte(self, plan: PlanOrsec) -> bool:
        """Une nouvelle version du plan de ce territoire est en rédaction ou soumise."""
        return self.db.scalar(
            select(PlanOrsec.id).where(PlanOrsec.territoire_id == plan.territoire_id, PlanOrsec.etat.in_(_ETATS_OUVERTS)).limit(1)
        ) is not None

    def rapports_rattaches(self, plan: PlanOrsec) -> list:
        """Rapports de levée et d'exercice rattachés à ce plan (art. 48), du plus récent au plus ancien."""
        from app.modules.rapports.models import RapportLevee

        return list(self.db.scalars(
            select(RapportLevee).where(RapportLevee.plan_orsec_id == plan.id).order_by(RapportLevee.cree_le.desc())
        ))

    def _en_vigueur(self, territoire_id: int) -> PlanOrsec | None:
        return self.db.scalar(select(PlanOrsec).where(PlanOrsec.territoire_id == territoire_id, PlanOrsec.etat == "en_vigueur"))

    def ouvrir(self, sg: User, echeance: date | None = None, periode: str = "en_cours") -> PlanOrsec:
        """Ouvre une version du plan pour le semestre en cours (règle d'avant) ou, pendant la préparation, pour le
        prochain semestre (OC-10) : la fiche de chaque module va au directeur désigné pour ce semestre."""
        territoire = sg.territoire
        if sg.role_code != RoleCode.SECRETAIRE_GENERAL or territoire is None or territoire.type not in ("commune", "wilaya"):
            raise PermissionDeniedError("Seul le secrétaire général d'une commune ou d'une wilaya ouvre la rédaction.")
        if periode not in ("en_cours", "prochaine"):
            raise BusinessRuleError("Semestre du plan : « en_cours » ou « prochaine ».")
        aujourdhui = horloge.aujourdhui(self.db)
        if echeance is not None and echeance < aujourdhui:
            raise BusinessRuleError("L'échéance ne peut pas être dans le passé.")
        semestre = horloge.periode_en_cours(self.db) if periode == "en_cours" else horloge.periode_prochaine(self.db)
        if periode == "prochaine":
            if aujourdhui < semestre.fenetre_debut:
                raise BusinessRuleError(
                    f"La préparation d'{semestre.libelle} ouvre le {semestre.fenetre_debut.strftime('%d/%m/%Y')}."
                )
            if echeance is None:
                echeance = semestre.debut - timedelta(days=1)
            if echeance > semestre.debut:
                raise BusinessRuleError(
                    f"L'échéance de remise doit précéder le {semestre.debut.strftime('%d/%m/%Y')}, jour de la bascule "
                    f"d'{semestre.libelle}."
                )
            deja = self.db.scalar(select(PlanOrsec).where(
                PlanOrsec.territoire_id == territoire.id, PlanOrsec.periode_id == semestre.id,
                PlanOrsec.etat.in_(("approuve", "en_vigueur"))).limit(1))
            if deja is not None:
                raise ConflictError(f"Le plan d'{semestre.libelle} est déjà approuvé (version {deja.version}).")
        ouvert = self.db.scalar(
            select(PlanOrsec).where(PlanOrsec.territoire_id == territoire.id, PlanOrsec.etat.in_(_ETATS_OUVERTS))
        )
        if ouvert is not None:
            raise ConflictError(f"La version {ouvert.version} est déjà en cours ({ouvert.etat.replace('_', ' ')}).")
        precedent = self._en_vigueur(territoire.id)
        version = (self.db.scalar(select(func.max(PlanOrsec.version)).where(PlanOrsec.territoire_id == territoire.id)) or 0) + 1
        modules = list(self.db.scalars(select(Module).order_by(Module.numero)))
        if periode == "prochaine":
            pcfs = self._directeurs_designes(territoire.id, semestre.id)
        else:
            pcfs = {
                u.module_id: u
                for u in reversed(self.users.active({RoleCode.DIRECTEUR_MODULE}, territoire_ids={territoire.id}))
            }
        with atomic(self.db):
            plan = PlanOrsec(
                territoire_id=territoire.id, niveau=territoire.type, version=version, echeance=echeance, ouvert_par_id=sg.id,
                periode_id=semestre.id,
                # Suite 13, tâche 100 : le texte de la synthèse des risques est repris, le SG le met à jour.
                synthese_risques=precedent.synthese_risques if precedent else None,
            )
            self.db.add(plan)
            self.db.flush()
            anciennes = {f.module_id: f for f in precedent.fiches} if precedent else {}
            for module in modules:
                base = anciennes.get(module.id)
                pcf = pcfs.get(module.id)
                self.db.add(FichePlan(
                    plan_id=plan.id,
                    module_id=module.id,
                    redacteur_id=pcf.id if pcf else None,
                    # Pré-remplissage : la version en vigueur, sinon les missions types du canevas.
                    responsable=dict(base.responsable) if base else {},
                    suppleants=list(base.suppleants) if base else [],
                    membres=list(base.membres) if base else [],
                    missions=list(base.missions) if base else list(MISSIONS_TYPE.get(module.numero, [])),
                    # L5 : missions de relèvement reprises de la version en vigueur (aucune mission type n'est classée
                    # en relèvement d'office : choix de l'application, le PCF les classe).
                    missions_releve=list(base.missions_releve or []) if base else [],
                    moyens=list(base.moyens) if base else [],
                ))
            self.db.flush()
            self.db.refresh(plan)
            limite = f" avant le {echeance.strftime('%d/%m/%Y')}" if echeance else ""
            if periode == "prochaine":
                limite += f" (plan d'{semestre.libelle}, en vigueur le {semestre.debut.strftime('%d/%m/%Y')})"
            for fiche in plan.fiches:
                if fiche.redacteur is not None:
                    notifier(
                        self.db, [fiche.redacteur], Evenement.FICHE_DEMANDEE,
                        f"{sg.nom_complet}, secrétaire général ({territoire.nom}), ouvre la version {version} du plan ORSEC : "
                        f"remplissez la fiche du module {fiche.module.numero} (responsable, deux suppléants et agents choisis "
                        f"parmi les comptes du module, avec leurs deux numéros et leur e-mail ; moyens matériels){limite}.",
                        "fiche", fiche.id,
                    )
            journaliser(
                self.db, sg, "PLAN_ORSEC_OUVERT", "plan_orsec", plan.id, version=version, territoire=territoire.nom,
                sans_pcf=[f.module.numero for f in plan.fiches if f.redacteur_id is None], periode=semestre.libelle,
            )
        return plan

    def relancer(self, sg: User, plan_id: int, message: str, module_ids: list[int] | None = None) -> list[FichePlan]:
        """Le secrétaire général écrit aux PCF dont la fiche n'est pas remise (ou à ceux qu'il choisit)."""
        plan = self.get_for(plan_id, sg)
        if not self.est_sg(sg, plan):
            raise PermissionDeniedError("Seul le secrétaire général du territoire relance les PCF.")
        if plan.etat != "en_redaction":
            raise ConflictError(verrou.message(plan))
        texte = exiger_motif(message, minimum=3)
        cibles = [
            f for f in plan.fiches
            if (module_ids and f.module_id in module_ids) or (not module_ids and f.etat in ("a_remplir", "a_corriger"))
        ]
        with atomic(self.db):
            for fiche in cibles:
                fiche.relances += 1
                fiche.derniere_relance_le = _now()
                if fiche.redacteur is not None:
                    notifier(
                        self.db, [fiche.redacteur], Evenement.FICHE_RELANCE,
                        f"Message du secrétaire général ({plan.territoire.nom}) — fiche du module {fiche.module.numero} : {texte}",
                        "fiche", fiche.id,
                    )
            journaliser(self.db, sg, "FICHES_RELANCEES", "plan_orsec", plan.id, modules=[f.module.numero for f in cibles], message=texte)
        return cibles

    def pcf_candidats(self, sg: User, fiche_id: int) -> list[User]:
        """Directeurs du module (PCF) sur le territoire du plan, que le secrétaire général peut désigner."""
        fiche = self.fiche(fiche_id, sg)
        if not self.est_sg(sg, fiche.plan):
            raise PermissionDeniedError("Seul le secrétaire général désigne le PCF d'un module.")
        if self.futur(fiche.plan):
            pcf = self._directeurs_designes(fiche.plan.territoire_id, fiche.plan.periode_id).get(fiche.module_id)
            return [pcf] if pcf is not None else []
        return self.users.active({RoleCode.DIRECTEUR_MODULE}, {fiche.module_id}, {fiche.plan.territoire_id})

    def affecter(self, sg: User, fiche_id: int, redacteur_id: int) -> FichePlan:
        fiche = self.fiche(fiche_id, sg)
        if not self.est_sg(sg, fiche.plan):
            raise PermissionDeniedError("Seul le secrétaire général confie une fiche.")
        if fiche.etat in ("remise", "validee"):
            raise ConflictError("Fiche remise ou validée : renvoyez-la d'abord au PCF pour changer de rédacteur.")
        redacteur = self.users.get(redacteur_id)
        if redacteur is None or not self.est_pcf_du_module(redacteur, fiche) or not redacteur.actif:
            raise BusinessRuleError("Choisissez le PCF de ce module sur votre territoire.")
        with atomic(self.db):
            fiche.redacteur_id = redacteur.id
            notifier(self.db, [redacteur], Evenement.FICHE_DEMANDEE,
                     f"Le secrétaire général ({fiche.plan.territoire.nom}) vous désigne pour remplir la fiche du module "
                     f"{fiche.module.numero} du plan ORSEC : agents mobilisables en cas de déclenchement (choisis parmi les "
                     f"comptes du module : noms, deux numéros, e-mail), responsable et suppléants, moyens matériels.",
                     "fiche", fiche.id)
            journaliser(self.db, sg, "FICHE_AFFECTEE", "fiche", fiche.id, redacteur=redacteur.id)
        self.db.refresh(fiche)
        return fiche

    # ------------------------------------------------------------------ rédaction (PCF désigné)

    def etats_modifiables(self, user: User, fiche: FichePlan) -> tuple[str, ...]:
        """Seul le PCF désigné remplit sa fiche, tant qu'elle n'est pas remise (ou après un renvoi)."""
        return ("a_remplir", "a_corriger") if self.est_redacteur(user, fiche) else ()

    def _modifiable(self, user: User, fiche_id: int) -> FichePlan:
        fiche = self.fiche(fiche_id, user)
        if not self.etats_modifiables(user, fiche):
            raise PermissionDeniedError(
                "Seul le PCF désigné du module remplit cette fiche ; le secrétaire général la revoit une fois remise."
            )
        if fiche.plan.etat != "en_redaction":
            raise ConflictError(verrou.message(fiche.plan))
        if fiche.etat not in self.etats_modifiables(user, fiche):
            raise ConflictError("La fiche est remise : attendez la revue du secrétaire général.")
        return fiche

    def _du_redacteur(self, user: User, fiche_id: int) -> FichePlan:
        fiche = self.fiche(fiche_id, user)
        if not self.est_redacteur(user, fiche):
            raise PermissionDeniedError("Réservé au PCF désigné pour cette fiche.")
        return fiche

    def _territoires(self, fiche: FichePlan) -> set[int]:
        """Territoire du plan, et ses communes pour un plan de wilaya."""
        return TerritoireRepository(self.db).descendant_ids(fiche.plan.territoire)

    def _comptes(self, fiche: FichePlan) -> dict[int, User]:
        """Comptes actifs du module sur le territoire du plan : les seules personnes admises dans la fiche. Plan du
        prochain semestre : les comptes désignés dans l'unité pour ce semestre, avec le rôle de leur désignation."""
        if self.futur(fiche.plan):
            return cc.comptes_designes(self.db, fiche.plan.territoire_id, fiche.plan.periode_id, {fiche.module_id})
        comptes = self.users.active(cc.ROLES_FICHE, {fiche.module_id}, self._territoires(fiche))
        return {u.id: u for u in comptes}

    def personne_du_compte(self, user: User, fiche: FichePlan, fonction: object = None, categorie: object = None) -> dict:
        """Personne de la fiche tirée d'un compte : identité et contacts du compte, fonction et catégorie du PCF."""
        prenom, nom = _prenom_nom(user.nom_complet)
        qui = user.nom_complet.replace("(démo)", "").strip()
        return {
            "compte_id": user.id,
            "nom": nom,
            "prenom": prenom,
            "email": user.email,
            "telephone": user.telephone or "",
            "telephone2": user.telephone2 or "",
            "organisme": user.organisme.nom if user.organisme else fiche.module.nom,
            "commune": user.territoire.nom if user.territoire else "",
            # Plan d'un semestre préparé d'avance : par défaut, le rôle de la désignation de ce semestre.
            "fonction": fonction_valide(
                fonction if str(fonction or "").strip() else getattr(user, "fonction_par_defaut", None) or user.role.libelle, qui
            ),
            "categorie": categorie_valide(categorie if str(categorie or "").strip() else categorie_par_defaut(user), qui),
        }

    def _personne(self, data: dict, comptes: dict[int, User], fiche: FichePlan, role: str) -> dict:
        compte_id = data.get("compte_id")
        if not isinstance(compte_id, int):
            qui = f"{data.get('prenom') or ''} {data.get('nom') or ''}".strip() or "personne saisie à la main"
            raise BusinessRuleError(
                f"{role} ({qui}) : choisissez la personne parmi les comptes du module. Une personne sans compte sur la "
                f"plateforme ne peut pas figurer dans la fiche."
            )
        compte = comptes.get(compte_id)
        if compte is None:
            raise BusinessRuleError(
                f"{role} : le compte n° {compte_id} n'est pas un compte actif du module {fiche.module.numero} sur ce territoire."
            )
        if role == "Responsable" and compte.role_code not in ROLES_RESPONSABLE:
            raise BusinessRuleError(
                f"Le responsable du module est son directeur (PCF) ou son responsable (PCO) : {compte.nom_complet} est "
                f"{compte.role.libelle.lower()}."
            )
        return self.personne_du_compte(compte, fiche, data.get("fonction"), data.get("categorie"))

    @staticmethod
    def _unicite(responsable: dict, suppleants: list[dict], membres: list[dict]) -> None:
        vus: dict[int, str] = {}
        for p in [responsable, *suppleants, *membres]:
            cid = p.get("compte_id") if p else None
            if not isinstance(cid, int):
                continue
            if cid in vus:
                raise BusinessRuleError(
                    f"{cc.nom_de(p)} figure deux fois dans la fiche : une personne n'y apparaît qu'une fois "
                    f"(responsable, suppléant ou agent)."
                )
            vus[cid] = cc.nom_de(p)

    def _ecrire_personnes(self, fiche: FichePlan, changes: dict, comptes: dict[int, User] | None = None) -> None:
        comptes = comptes if comptes is not None else self._comptes(fiche)
        responsable, suppleants, membres = dict(fiche.responsable or {}), list(fiche.suppleants or []), list(fiche.membres or [])
        if "responsable" in changes:
            r = changes["responsable"] or {}
            responsable = {} if _vide(r) else self._personne(r, comptes, fiche, "Responsable")
        if "suppleants" in changes:
            lignes = [p for p in changes["suppleants"] or [] if not _vide(p)]
            if len(lignes) > SUPPLEANTS:
                raise BusinessRuleError("Deux suppléants au plus.")
            suppleants = [self._personne(p, comptes, fiche, f"Suppléant {i}") for i, p in enumerate(lignes, start=1)]
        if "membres" in changes:
            lignes = [p for p in changes["membres"] or [] if not _vide(p)]
            if len(lignes) > MEMBRES_MAX:
                raise BusinessRuleError(f"{MEMBRES_MAX} agents au plus.")
            membres = [self._personne(p, comptes, fiche, "Agent") for p in lignes]
        self._unicite(responsable, suppleants, membres)
        fiche.responsable, fiche.suppleants, fiche.membres = responsable, suppleants, membres

    def _moyens(self, fiche: FichePlan, lignes: list) -> list[dict]:
        """Moyens matériels contrôlés : ceux repris de l'inventaire doivent en faire partie ; pas de doublon."""
        brutes = [m for m in lignes or [] if isinstance(m, dict) and (str(m.get("designation") or "").strip() or isinstance(m.get("moyen_id"), int))]
        if len(brutes) > MOYENS_MAX:
            raise BusinessRuleError(f"{MOYENS_MAX} lignes de moyens au plus.")
        inventaire = {m.id for m in MoyenService(self.db).du_module(fiche.module_id, self._territoires(fiche))}
        propres, ids, designations = [], set(), set()
        for rang, brut in enumerate(brutes, start=1):
            ligne = moyen_valide(brut, rang)
            moyen_id = ligne.get("moyen_id")
            if moyen_id is not None:
                if moyen_id not in inventaire:
                    raise BusinessRuleError(f"Moyens, ligne {rang} : ce moyen n'est pas dans l'inventaire du module sur ce territoire.")
                if moyen_id in ids:
                    raise BusinessRuleError(f"Moyens, ligne {rang} : moyen déjà repris dans la fiche.")
                ids.add(moyen_id)
            cle = (ligne["designation"].lower(), ligne["localisation"].lower())
            if moyen_id is None and cle in designations:
                raise BusinessRuleError(f"Moyens, ligne {rang} : « {ligne['designation']} » figure deux fois (regroupez les quantités).")
            designations.add(cle)
            propres.append(ligne)
        return propres

    def moyens_du_module(self, user: User, fiche_id: int) -> list[dict]:
        """Inventaire du module sur le territoire du plan (écran « Moyens »), à reprendre dans la fiche."""
        fiche = self._du_redacteur(user, fiche_id)
        return [
            {"moyen_id": m.id, "designation": m.designation, "nature": m.type, "quantite": m.quantite or 1,
             "etat": "indisponible" if m.etat == "indisponible" else "disponible", "localisation": m.commune or ""}
            for m in MoyenService(self.db).du_module(fiche.module_id, self._territoires(fiche))
            # L4 (tâche C) : une réserve de la wilaya (loi 24-04, art. 77 à 79) n'est pas reprise dans une fiche.
            if m.type != "reserve"
        ]

    def _inscrire_moyens(self, plan: PlanOrsec) -> int:
        """À l'entrée en vigueur : les moyens saisis à la main dans les fiches rejoignent l'inventaire des
        modules, pour que PCO, PCF et agents les retrouvent dans leur écran « Moyens »."""
        moyens, inscrits = MoyenService(self.db), 0
        for fiche in plan.fiches:
            lignes = []
            for m in fiche.moyens or []:
                if not isinstance(m.get("moyen_id"), int):
                    cree = moyens.inscrire(fiche.module_id, plan.territoire_id, plan.territoire.nom,
                                           m.get("designation", ""), m.get("nature", ""), int(m.get("quantite") or 1),
                                           m.get("etat") or "disponible")
                    if cree is not None:
                        m = {**m, "moyen_id": cree.id}
                        inscrits += 1
                lignes.append(m)
            fiche.moyens = lignes
        return inscrits

    def comptes_du_module(self, user: User, fiche_id: int) -> list[dict]:
        """Comptes enregistrés du module sur le territoire du plan (agents, PCO, PCF) : le PCF désigné y choisit
        le responsable, les suppléants et les agents. Identité, e-mail et numéros viennent de la base."""
        fiche = self._du_redacteur(user, fiche_id)
        lignes = []
        for u in sorted(self._comptes(fiche).values(), key=lambda u: (u.role_code != RoleCode.DIRECTEUR_MODULE,
                                                                      u.role_code != RoleCode.RESPONSABLE_MODULE, u.nom_complet)):
            lignes.append({**self.personne_du_compte(u, fiche), "role": u.role_code, "role_libelle": u.role.libelle,
                           "peut_etre_responsable": u.role_code in ROLES_RESPONSABLE})
        return lignes

    def modifier_fiche(self, user: User, fiche_id: int, changes: dict) -> FichePlan:
        fiche = self._modifiable(user, fiche_id)
        with atomic(self.db):
            if {"responsable", "suppleants", "membres"} & changes.keys():
                self._ecrire_personnes(fiche, changes)
            if "missions" in changes or "missions_releve" in changes:
                # L5 : missions groupées par phase (urgence puis relèvement) ; une mission n'est que dans une phase.
                fiche.missions, fiche.missions_releve = missions_par_phase(
                    changes["missions"] if "missions" in changes else fiche.missions,
                    changes["missions_releve"] if "missions_releve" in changes else fiche.missions_releve,
                )
            if "moyens" in changes:
                fiche.moyens = self._moyens(fiche, changes["moyens"])
            journaliser(self.db, user, "FICHE_MODIFIEE", "fiche", fiche.id, champs=sorted(changes))
        self.db.refresh(fiche)
        return fiche

    def _rafraichir(self, fiche: FichePlan, comptes: dict[int, User]) -> None:
        """Reprend des comptes les numéros et l'e-mail à jour (fonction et catégorie gardées)."""
        def maj(p: dict) -> dict:
            compte = comptes.get(p.get("compte_id")) if isinstance(p, dict) else None
            if compte is None or compte.module_id != fiche.module_id:
                return p
            return self.personne_du_compte(compte, fiche, p.get("fonction"), p.get("categorie"))

        fiche.responsable = maj(fiche.responsable) if fiche.responsable else {}
        fiche.suppleants = [maj(p) for p in fiche.suppleants or []]
        fiche.membres = [maj(p) for p in fiche.membres or []]

    def _exiger_complete(self, fiche: FichePlan, comptes: dict[int, User], action: str) -> None:
        problemes = cc.problemes_fiche(fiche, comptes)
        details = [d for code in cc.CODES_FICHE for d in problemes[code]]
        if details:
            suite = f" (et {len(details) - 5} autre(s))" if len(details) > 5 else ""
            # Suite 2, tâche 15 : la même liste en arabe (détails traduits un à un).
            action_ar = {"remettre": "تسليمها", "valider": "المصادقة عليها"}.get(action, action)
            suite_ar = f" (و{len(details) - 5} أخرى)" if len(details) > 5 else ""
            raise BusinessRuleError(
                f"Fiche incomplète, impossible de la {action} : " + " ; ".join(details[:5]) + suite + ".",
                message_ar=f"البطاقة ناقصة، يستحيل {action_ar}: " + "؛ ".join(cc.detail_ar(d) for d in details[:5])
                + suite_ar + ".",
            )

    def remettre(self, user: User, fiche_id: int) -> FichePlan:
        fiche = self._modifiable(user, fiche_id)
        comptes = self._comptes(fiche)
        with atomic(self.db):
            self._rafraichir(fiche, comptes)
            self._exiger_complete(fiche, comptes, "remettre")
            fiche.etat = "remise"
            fiche.remise_le = _now()
            fiche.commentaire = None
            sgs = self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={fiche.plan.territoire_id})
            notifier(self.db, sgs, Evenement.FICHE_REMISE,
                     f"{user.nom_complet} remet la fiche du module {fiche.module.numero} ({len(fiche.membres)} agents).", "fiche", fiche.id)
            journaliser(self.db, user, "FICHE_REMISE", "fiche", fiche.id, agents=len(fiche.membres))
        self.db.refresh(fiche)
        return fiche

    # ------------------------------------------------------------------ import CSV (PCF désigné)

    def import_apercu(self, user: User, fiche_id: int, contenu: bytes, nom_fichier: str) -> ImportCsv:
        """Aperçu : chaque ligne désigne (par son e-mail, sinon par son nom) un compte actif du module sur le
        territoire. Les lignes sans compte (nom, prénom, deux numéros) forment la liste des comptes à créer."""
        from app.modules.redaction.demandes_comptes import DemandesComptesService

        fiche = self._modifiable(user, fiche_id)
        lignes, erreurs = csv_import.lire(contenu)
        comptes = self._comptes(fiche)
        par_email = {u.email.lower(): u for u in comptes.values()}
        direction = {p.get("compte_id") for p in [fiche.responsable or {}, *(fiche.suppleants or [])] if p}
        valides, sans_compte = [], []
        for ligne in lignes:
            compte = par_email.get(ligne["email"]) if ligne["email"] else DemandesComptesService.compte_du_nom(
                ligne["nom"], ligne["prenom"], list(comptes.values()))
            if compte is None:
                if ligne["nom"] and ligne["prenom"]:
                    sans_compte.append(ligne)
                else:
                    erreurs.append({"ligne": ligne["ligne"], "message": f"{ligne['email']} : aucun compte actif du module "
                                    f"{fiche.module.numero} sur ce territoire. Pour demander sa création, indiquez nom, prénom et deux numéros."})
                continue
            attendu = csv_import.sans_accents(compte.nom_complet)
            if ligne["email"] and any(ligne[k] and csv_import.sans_accents(ligne[k]) not in attendu for k in ("nom", "prenom")):
                erreurs.append({"ligne": ligne["ligne"], "message": f"{ligne['email']} : le nom indiqué ne correspond pas au compte ({compte.nom_complet})."})
                continue
            if compte.id in direction:
                erreurs.append({"ligne": ligne["ligne"], "message": f"{compte.nom_complet} est déjà responsable ou suppléant dans la fiche."})
                continue
            try:
                valides.append(self.personne_du_compte(compte, fiche, ligne["fonction"], ligne["categorie"]))
            except BusinessRuleError as exc:
                erreurs.append({"ligne": ligne["ligne"], "message": str(exc)})
        # Agents sans compte : mêmes contrôles qu'une demande de création (numéros, homonymes, demandes en attente).
        a_creer, refus = DemandesComptesService(self.db).verifier(user, fiche.module_id, [
            {**l, "categorie": l["categorie"] or "execution", "fonction": l["fonction"] or "Agent de module"} for l in sans_compte])
        for rang, ligne in enumerate(a_creer):
            ligne["ligne"] = next((l["ligne"] for l in sans_compte if l["nom"] == ligne["nom"] and l["prenom"] == ligne["prenom"]), rang)
        erreurs += [{"ligne": e["ligne"], "message": f"Sans compte — {e['message']}"} for e in refus]
        erreurs.sort(key=lambda e: e["ligne"])
        with atomic(self.db):
            imp = ImportCsv(fiche_id=fiche.id, auteur_id=user.id, nom_fichier=(nom_fichier or "")[:160], lignes=valides,
                            erreurs=erreurs, a_creer=a_creer)
            self.db.add(imp)
            self.db.flush()
            journaliser(self.db, user, "IMPORT_CSV_APERCU", "fiche", fiche.id, fichier=nom_fichier, valides=len(valides),
                        erreurs=len(erreurs), sans_compte=len(a_creer))
        self.db.refresh(imp)
        return imp

    def comptes_a_creer(self, user: User, fiche_id: int, personnes: list[dict], envoyer: bool):
        """Agents sans compte : vérification (e-mails proposés, erreurs), puis envoi de la demande à l'administrateur."""
        from app.modules.redaction.demandes_comptes import DemandesComptesService

        fiche = self._du_redacteur(user, fiche_id)
        if fiche.plan.etat != "en_redaction":
            raise ConflictError(verrou.message(fiche.plan))
        service = DemandesComptesService(self.db)
        if envoyer:
            demande = service.envoyer(user, fiche, personnes)
            return demande.lignes, [], demande
        lignes, erreurs = service.verifier(user, fiche.module_id, personnes)
        return lignes, erreurs, None

    def import_appliquer(self, user: User, import_id: int, remplacer: bool = True) -> FichePlan:
        imp = self.db.get(ImportCsv, import_id)
        if imp is None or imp.auteur_id != user.id:
            raise NotFoundError("Import introuvable.")
        fiche = self._modifiable(user, imp.fiche_id)
        if imp.applique:
            raise ConflictError("Cet import est déjà appliqué.")
        if not imp.lignes:
            raise BusinessRuleError("Aucun agent avec un compte à importer (demandez d'abord la création des comptes manquants).")
        if remplacer:
            membres = list(imp.lignes)
        else:
            deja = {p.get("compte_id") for p in fiche.membres or []}
            membres = list(fiche.membres or []) + [p for p in imp.lignes if p.get("compte_id") not in deja]
        with atomic(self.db):
            # Tout est revérifié : un compte a pu être désactivé ou changer de module depuis l'aperçu.
            self._ecrire_personnes(fiche, {"membres": membres})
            imp.applique = True
            journaliser(self.db, user, "IMPORT_CSV_APPLIQUE", "fiche", fiche.id, import_id=imp.id, lignes=len(imp.lignes), remplacer=remplacer)
        self.db.refresh(fiche)
        return fiche

    # ------------------------------------------------------------------ revue et soumission (secrétaire général)

    def revoir(self, sg: User, fiche_id: int, valider: bool, commentaire: str | None = None) -> FichePlan:
        fiche = self.fiche(fiche_id, sg)
        if not self.est_sg(sg, fiche.plan):
            raise PermissionDeniedError("Seul le secrétaire général revoit les fiches.")
        if fiche.plan.etat != "en_redaction":
            raise ConflictError(verrou.message(fiche.plan))
        # Valider : seulement une fiche remise par le PCF. Renvoyer au PCF : une fiche remise, ou déjà validée.
        if valider and fiche.etat != "remise":
            raise ConflictError("Seule une fiche remise par le PCF peut être validée.")
        if not valider and fiche.etat not in ("remise", "validee"):
            raise ConflictError("Seule une fiche remise peut être renvoyée au PCF.")
        texte = None if valider else exiger_motif(commentaire)
        with atomic(self.db):
            if valider:
                # Les comptes ont pu changer depuis la remise (désactivation, changement de module).
                comptes = self._comptes(fiche)
                self._rafraichir(fiche, comptes)
                self._exiger_complete(fiche, comptes, "valider")
            fiche.etat = "validee" if valider else "a_corriger"
            fiche.validee_le = _now() if valider else None
            fiche.commentaire = texte
            if fiche.redacteur is not None:
                notifier(
                    self.db, [fiche.redacteur], Evenement.FICHE_VALIDEE if valider else Evenement.FICHE_A_CORRIGER,
                    f"Fiche du module {fiche.module.numero} validée par le secrétaire général." if valider
                    else f"Fiche du module {fiche.module.numero} à corriger : {texte}",
                    "fiche", fiche.id,
                )
            journaliser(self.db, sg, "FICHE_VALIDEE" if valider else "FICHE_A_CORRIGER", "fiche", fiche.id, commentaire=texte)
        self.db.refresh(fiche)
        return fiche

    def controler(self, plan_id: int, user: User) -> list[dict]:
        return cc.controler(self.get_entier_for(plan_id, user))

    def soumettre(self, sg: User, plan_id: int) -> PlanOrsec:
        plan = self.get_for(plan_id, sg)
        if not self.est_sg(sg, plan):
            raise PermissionDeniedError("Seul le secrétaire général soumet le plan.")
        if plan.etat != "en_redaction":
            raise ConflictError(verrou.message(plan))
        resultats = cc.controler(plan)
        echecs = cc.bloquants(resultats)
        if echecs:
            raise BusinessRuleError(f"Contrôles non satisfaits : {', '.join(echecs)}.")
        # OC-12 C1 (D27) : pas de soumission sans PV clos de la commission pour cette version, ni avec un désaccord
        # non tranché (BF29, RG-O25). Vérifié ici aussi, même si la clôture du PV le garantit déjà. Le PV ne vaut
        # que s'il est clos après le dernier renvoi et la dernière validation d'une fiche, pour le semestre du plan.
        from app.modules.redaction.commission import CommissionService

        commission = CommissionService(self.db)
        blocage = commission.blocage(plan)
        if blocage:
            raise BusinessRuleError(blocage)
        pvs = [r.id for r in commission.pv_valables(plan)]
        with atomic(self.db):
            plan.etat = "soumis"
            plan.soumis_le = _now()
            plan.controles = resultats
            plan.motif_renvoi = None
            notifier(self.db, autorites_de(self.db, plan.territoire), Evenement.PLAN_A_APPROUVER,
                     f"{plan.libelle} vous est soumis pour approbation par le secrétaire général.", "plan_orsec", plan.id)
            journaliser(self.db, sg, "PLAN_ORSEC_SOUMIS", "plan_orsec", plan.id, version=plan.version, pv_commission=pvs)
        self.db.refresh(plan)
        return plan

    # ------------------------------------------------------------------ approbation (autorité)

    # ------------------------------------------------------------------ L5 : scans signés (plan, visa du wali)

    def peut_deposer_scan_plan(self, user: User, plan: PlanOrsec) -> bool:
        """L'autorité du territoire (P/APC ou wali) dépose le scan du plan imprimé, signé et cacheté, avant de
        l'approuver ; seulement tant que le plan lui est soumis."""
        return plan.etat == "soumis" and est_autorite(user, plan.territoire)

    def deposer_scan_plan(self, user: User, plan_id: int, flux: BinaryIO, type_media: str | None) -> PlanOrsec:
        plan = self.get_for(plan_id, user)
        if not est_autorite(user, plan.territoire):
            raise PermissionDeniedError("Seule l'autorité du territoire dépose le scan signé du plan.")
        if plan.etat != "soumis":
            raise ConflictError("Le scan du plan se dépose quand le plan est soumis à l'approbation.")
        nom = self.scans.save(flux, type_media)
        ancien = plan.scan_plan
        try:
            with atomic(self.db):
                verrou.verrouiller(self.db, plan, "soumis")
                plan.scan_plan = nom
                plan.scan_plan_le = _now()
                journaliser(self.db, user, "PLAN_ORSEC_SCAN_DEPOSE", "plan_orsec", plan.id, remplace=bool(ancien))
        except BaseException:
            self.scans.delete(nom)
            raise
        if ancien:
            self.scans.delete(ancien)
        self.db.refresh(plan)
        return plan

    def deposer_scan_visa(self, wali: User, plan_id: int, flux: BinaryIO, type_media: str | None) -> PlanOrsec:
        """Le wali dépose le scan du plan communal visé (signé et cacheté) ; il vise ensuite (`viser`)."""
        plan = self.get_for(plan_id, wali)
        if plan.niveau != "commune" or wali.role_code != RoleCode.WALI or plan.territoire.parent_id != wali.territoire_id:
            raise PermissionDeniedError("Seul le wali de la wilaya dépose le scan du visa du plan communal.")
        if plan.etat != "vise_attente":
            raise ConflictError("Le plan n'attend pas le visa du wali.")
        nom = self.scans.save(flux, type_media)
        ancien = plan.scan_visa
        try:
            with atomic(self.db):
                verrou.verrouiller(self.db, plan, "vise_attente")
                plan.scan_visa = nom
                plan.scan_visa_le = _now()
                journaliser(self.db, wali, "PLAN_ORSEC_SCAN_VISA_DEPOSE", "plan_orsec", plan.id, remplace=bool(ancien))
        except BaseException:
            self.scans.delete(nom)
            raise
        if ancien:
            self.scans.delete(ancien)
        self.db.refresh(plan)
        return plan

    def fichier_scan(self, user: User, plan_id: int, quoi: str):
        """Chemin du scan (plan ou visa) : mêmes droits que la lecture du plan entier (fiche 10)."""
        plan = self.get_entier_for(plan_id, user)
        nom = plan.scan_plan if quoi == "plan" else plan.scan_visa
        chemin = self.scans.path(nom)
        if chemin is None:
            raise NotFoundError("Aucun scan déposé.")
        return chemin, self.scans.media_type(nom), f"{plan.reference}-{'visa' if quoi == 'visa' else 'plan'}{chemin.suffix}"

    # ------------------------------------------------------------------ complément de la tâche 51 : actes signés

    def peut_deposer_scan_acte(self, user: User, plan: PlanOrsec) -> bool:
        """L'autorité du territoire (P/APC, wali) joint au plan les scans de ses actes signés (délibération, arrêté de
        désignation des responsables des 13 modules, arrêté d'approbation), du dépôt pour approbation jusqu'à
        l'archivage. Suite 13, tâche 100 : la délibération est obligatoire pour approuver ; les deux arrêtés restent
        facultatifs (choix de l'application)."""
        return plan.etat in ETATS_SCAN_ACTE and est_autorite(user, plan.territoire)

    def deposer_scan_acte(self, user: User, plan_id: int, quoi: str, flux: BinaryIO, type_media: str | None) -> PlanOrsec:
        if quoi not in ACTES_SCAN:
            raise NotFoundError("Acte inconnu.")
        plan = self.get_for(plan_id, user)
        if not est_autorite(user, plan.territoire):
            raise PermissionDeniedError("Seule l'autorité du territoire joint les actes signés du plan.")
        if plan.etat not in ETATS_SCAN_ACTE:
            raise ConflictError("Les actes signés se joignent au plan soumis, approuvé ou en vigueur.")
        etat = plan.etat
        nom = self.scans.save(flux, type_media)
        ancien = (plan.scans_actes or {}).get(quoi, {}).get("fichier")
        try:
            with atomic(self.db):
                verrou.verrouiller(self.db, plan, etat)
                scans = dict(plan.scans_actes or {})
                scans[quoi] = {"fichier": nom, "le": _now().isoformat()}
                plan.scans_actes = scans
                journaliser(self.db, user, "PLAN_ORSEC_ACTE_JOINT", "plan_orsec", plan.id, acte=quoi,
                            remplace=bool(ancien))
        except BaseException:
            self.scans.delete(nom)
            raise
        if ancien:
            self.scans.delete(ancien)
        self.db.refresh(plan)
        return plan

    def fichier_scan_acte(self, user: User, plan_id: int, quoi: str):
        """Mêmes droits que la lecture du plan entier (fiche 10), comme les scans du plan et du visa."""
        if quoi not in ACTES_SCAN:
            raise NotFoundError("Acte inconnu.")
        plan = self.get_entier_for(plan_id, user)
        nom = (plan.scans_actes or {}).get(quoi, {}).get("fichier")
        chemin = self.scans.path(nom)
        if chemin is None:
            raise NotFoundError("Aucun scan déposé.")
        return chemin, self.scans.media_type(nom), f"{plan.reference}-{quoi.replace('_', '-')}{chemin.suffix}"

    # ------------------------------------------------------------------ complément de la tâche 51 : secrétariat

    @staticmethod
    def est_secretariat(user: User, plan: PlanOrsec) -> bool:
        """Chef de la Protection civile (directeur du module 1) du territoire du plan : commune ou, suite 8, wilaya."""
        return (plan.niveau in ("commune", "wilaya") and est_secretariat_plan(user)
                and user.territoire_id == plan.territoire_id)

    @staticmethod
    def acte_avant_secretariat(plan: PlanOrsec) -> bool:
        """Le secrétariat signe en dernier : après le visa du wali (plan communal), après l'approbation du wali (plan de
        wilaya, suite 8)."""
        fait = plan.vise_le if plan.niveau == "commune" else plan.decide_le
        return fait is not None and plan.etat in ("approuve", "en_vigueur")

    def secretariat_signe(self, plan: PlanOrsec) -> bool:
        return any(c.acte == "secretariat" for c in CachetService(self.db).du_plan(plan.id))

    def peut_viser_secretariat(self, user: User, plan: PlanOrsec) -> bool:
        return (self.est_secretariat(user, plan) and self.acte_avant_secretariat(plan)
                and not self.secretariat_signe(plan))

    def viser_secretariat(self, user: User, plan_id: int) -> PlanOrsec:
        """Signature et cachet du secrétariat du plan (chef de la Protection civile), EN DERNIER : après le visa du wali
        pour un plan communal (fiche « التأشيرة » du dossier réel), après l'approbation du wali pour un plan de wilaya
        (suite 8, tâche 57, choix de l'application). Ne change pas l'état du plan ; copie figée comme
        pour l'approbation et le visa. Choix de l'application : le cachet et la signature déposés sont exigés (l'acte
        n'est que cela), une seule fois par version."""
        plan = self.get_for(plan_id, user)
        if not self.est_secretariat(user, plan):
            raise PermissionDeniedError(
                "Seul le chef de la Protection civile (module 1 du territoire du plan) signe le secrétariat du plan."
            )
        if not self.acte_avant_secretariat(plan):
            if plan.niveau == "commune":
                raise ConflictError("Le secrétariat signe après le visa du wali, sur le plan approuvé ou en vigueur.")
            raise ConflictError("Le secrétariat signe après l'approbation du wali, sur le plan approuvé ou en vigueur.")
        if self.secretariat_signe(plan):
            raise ConflictError("Le secrétariat a déjà signé cette version du plan.")
        cachets = CachetService(self.db)
        copies = cachets.preparer_copie(user)
        if set(copies) != {"cachet", "signature"}:
            cachets.annuler_copie(copies)
            raise BusinessRuleError("Déposez d'abord votre cachet et votre signature (Mon profil).")
        etat = plan.etat
        try:
            with atomic(self.db):
                verrou.verrouiller(self.db, plan, etat)
                anciennes = cachets.attacher(plan, "secretariat", user, copies)
                journaliser(self.db, user, "PLAN_ORSEC_VISA_SECRETARIAT", "plan_orsec", plan.id, version=plan.version)
        except BaseException:
            cachets.annuler_copie(copies)
            raise
        cachets.nettoyer(anciennes)
        self.db.refresh(plan)
        return plan

    # ------------------------------------------------------------------ complément de la tâche 51 : التحيين

    def mises_a_jour(self, plan: PlanOrsec) -> list[dict]:
        """Tableau « التحيين » : une ligne par version approuvée définitivement (visa du wali pour un plan communal,
        approbation du wali pour un plan de wilaya), jusqu'à la version du plan, avec les modules dont la fiche a
        changé par rapport à la version approuvée précédente et ce qui a changé. Rien d'autre n'est déduit."""
        versions = list(self.db.scalars(
            select(PlanOrsec).where(PlanOrsec.territoire_id == plan.territoire_id, PlanOrsec.version <= plan.version,
                                    PlanOrsec.etat.in_(ETATS_FIGES)).order_by(PlanOrsec.version)
        ))
        lignes: list[dict] = []
        precedentes: dict[int, FichePlan] | None = None
        for v in versions:
            # Plan communal : date du visa ; plan visé avant la règle du visa, ou plan de wilaya : date de l'approbation.
            le = (v.vise_le if v.niveau == "commune" else None) or v.decide_le or v.en_vigueur_le
            if le is None:
                continue
            fiches = {f.module_id: f for f in v.fiches}
            changes: list[dict] = []
            if precedentes is not None:
                for module_id, fiche in sorted(fiches.items(), key=lambda kv: kv[1].module.numero):
                    avant = precedentes.get(module_id)
                    champs = [c for c in CHAMPS_FICHE
                              if avant is None or (getattr(fiche, c) or []) != (getattr(avant, c) or [])]
                    if champs:
                        changes.append({"module": fiche.module.numero, "champs": champs})
            lignes.append({"version": v.version, "le": le, "arrete_numero": v.arrete_numero,
                           "premiere": precedentes is None, "modules": changes})
            precedentes = fiches
        return lignes

    @staticmethod
    def _deliberation(numero: str | None, jour: date | None, plan: PlanOrsec) -> tuple[str, date]:
        assemblee = "l'APC" if plan.niveau == "commune" else "l'APW"
        texte = " ".join((numero or "").split())
        if not texte:
            raise BusinessRuleError(f"Indiquez le numéro de la délibération de {assemblee}.")
        if len(texte) > DELIBERATION_MAX:
            raise BusinessRuleError(f"Numéro de délibération : {DELIBERATION_MAX} caractères au plus.")
        if jour is None:
            raise BusinessRuleError(f"Indiquez la date de la délibération de {assemblee}.")
        # Date du jour en Algérie (UTC+1, sans heure d'été) : entre minuit et 1 h, la date UTC est encore celle de la veille.
        if jour > (_now() + timedelta(hours=1)).date():
            raise BusinessRuleError("La date de la délibération ne peut pas être dans le futur.")
        # Suite 13, tâche 100 : l'assemblée délibère sur cette version du plan, donc pas avant son ouverture.
        ouvert_le = plan.ouvert_le if plan.ouvert_le.tzinfo else plan.ouvert_le.replace(tzinfo=UTC)
        ouverture = (ouvert_le + timedelta(hours=1)).date()
        if jour < ouverture:
            raise BusinessRuleError(
                f"La délibération ne peut pas être plus ancienne que l'ouverture de cette version du plan "
                f"({ouverture.strftime('%d/%m/%Y')}).")
        return texte, jour

    def decider(self, autorite: User, plan_id: int, approuver: bool, arrete: str | None = None, motif: str | None = None,
                deliberation_numero: str | None = None, deliberation_date: date | None = None) -> PlanOrsec:
        """Décision de l'autorité du territoire sur le plan soumis. Plan de wilaya : le wali l'approuve, il entre en
        vigueur (ou est approuvé pour le prochain semestre). Plan communal : l'approbation du P/APC le fait passer
        « en attente du visa du wali » (décret 19-59, art. 10) ; c'est le visa qui le met en vigueur (`viser` ; choix de
        l'application, le texte ne dit pas quand le plan entre en vigueur)."""
        plan = self.get_for(plan_id, autorite)
        if not est_autorite(autorite, plan.territoire):
            raise PermissionDeniedError("Seule l'autorité du territoire approuve ce plan.")
        if plan.etat != "soumis":
            raise ConflictError("Le plan n'est pas soumis à l'approbation.")
        if approuver and not (arrete or "").strip():
            raise BusinessRuleError("Indiquez le numéro de l'arrêté d'approbation.")
        deliberation = None
        if approuver:
            # L5 : délibération de l'APC / APW (numéro et date) et scan signé du plan, obligatoires pour approuver.
            deliberation = self._deliberation(deliberation_numero, deliberation_date, plan)
            if self.scans.path(plan.scan_plan) is None:
                raise BusinessRuleError("Déposez d'abord le scan du plan imprimé, signé et cacheté (PDF ou image).")
            # Suite 13, tâche 100 : la délibération elle-même est jointe (décret 19-59, art. 10), et ce que demande
            # l'art. 9 est toujours là (un plan soumis avant cette règle se renvoie au secrétaire général).
            if self.scans.path((plan.scans_actes or {}).get("deliberation", {}).get("fichier")) is None:
                raise BusinessRuleError("Joignez d'abord le scan de la délibération (PDF ou image).")
            manquants = [code for code, details in preparation.manques(self.db, plan).items() if details]
            if manquants:
                raise BusinessRuleError(f"Contrôles non satisfaits : {', '.join(manquants)}. Renvoyez le plan au "
                                        f"secrétaire général.")
        texte = None if approuver else exiger_motif(motif)
        sgs = self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={plan.territoire_id})
        a_viser = approuver and plan.niveau == "commune" and plan.territoire.parent is not None
        # Suite 7, tâche 51 : copie figée du cachet et de la signature de l'autorité, attachée au plan avec l'acte
        # (fichiers recopiés avant la transaction, supprimés si l'acte échoue).
        cachets = CachetService(self.db)
        copies = cachets.preparer_copie(autorite) if approuver else {}
        anciennes_copies: list[str] = []
        try:
            self._decider_ecrire(plan, autorite, approuver, a_viser, arrete, texte, deliberation, sgs, cachets, copies,
                                 anciennes_copies)
        except BaseException:
            cachets.annuler_copie(copies)
            raise
        cachets.nettoyer(anciennes_copies)
        for renvoye in self._scans_renvoyes:
            self.scans.delete(renvoye)
        self.db.refresh(plan)
        return plan

    def _decider_ecrire(self, plan: PlanOrsec, autorite: User, approuver: bool, a_viser: bool, arrete: str | None,
                        texte: str | None, deliberation, sgs: list[User], cachets: CachetService,
                        copies: dict[str, str], anciennes_copies: list[str]) -> None:
        """Transaction de `decider` (approbation ou renvoi)."""
        self._scans_renvoyes: list[str] = []
        with atomic(self.db):
            if a_viser:
                verrou.verrouiller(self.db, plan, "soumis", "vise_attente")
            elif approuver:
                verrou.verrouiller(self.db, plan, "soumis")
            else:
                verrou.verrouiller(self.db, plan, "soumis", "en_redaction")
            plan.decide_par_id = autorite.id
            plan.decide_le = _now()
            plan.vise_par_id = None
            plan.vise_le = None
            if deliberation is not None:
                plan.deliberation_numero, plan.deliberation_date = deliberation
            if a_viser:
                plan.arrete_numero = arrete.strip()[:40]
                walis = autorites_de(self.db, plan.territoire.parent)
                notifier(self.db, walis, Evenement.PLAN_A_VISER,
                         f"{plan.libelle} approuvé par {autorite.nom_complet} (arrêté n° {plan.arrete_numero}) : "
                         f"il attend votre visa (décret 19-59, art. 10).", "plan_orsec", plan.id)
                notifier(self.db, sgs, Evenement.PLAN_APPROUVE,
                         f"{plan.libelle} approuvé par le président de l'APC (arrêté n° {plan.arrete_numero}) : "
                         f"en attente du visa du wali.", "plan_orsec", plan.id)
                journaliser(self.db, autorite, "PLAN_ORSEC_APPROUVE_APC", "plan_orsec", plan.id, arrete=plan.arrete_numero,
                            deliberation=plan.deliberation_numero, deliberation_le=plan.deliberation_date.isoformat())
                anciennes_copies += cachets.attacher(plan, "approbation", autorite, copies)
            elif approuver:
                plan.arrete_numero = arrete.strip()[:40]
                # Attachée avant l'entrée en vigueur : la copie du document figé (D48) la contient.
                anciennes_copies += cachets.attacher(plan, "approbation", autorite, copies)
                self._entrer_en_vigueur(plan, autorite, sgs, "PLAN_ORSEC_APPROUVE")
                if plan.niveau == "wilaya":
                    # Suite 8, tâche 57 : le secrétariat du plan de wilaya (directeur de la Protection civile) signe
                    # et cachète en dernier, après l'approbation du wali.
                    secretariat = [u for u in self.users.active({RoleCode.DIRECTEUR_MODULE},
                                                                territoire_ids={plan.territoire_id})
                                   if est_secretariat_plan(u)]
                    notifier(self.db, secretariat, Evenement.PLAN_APPROUVE,
                             f"{plan.libelle} approuvé par le wali : signez et cachetez le secrétariat du plan "
                             f"(Mon profil).", "plan_orsec", plan.id)
            else:
                plan.motif_renvoi = texte
                # Le scan signé valait pour la version soumise : renvoyée, elle sera modifiée puis signée de nouveau.
                # De même pour la délibération de l'assemblée : la version corrigée sera délibérée de nouveau.
                actes = dict(plan.scans_actes or {})
                deliberation_jointe = actes.pop("deliberation", {}).get("fichier")
                self._scans_renvoyes = [f for f in (plan.scan_plan, deliberation_jointe) if f]
                plan.scan_plan, plan.scan_plan_le, plan.scans_actes = None, None, actes or None
                notifier(self.db, sgs, Evenement.PLAN_RENVOYE, f"{plan.libelle} renvoyé : {texte}", "plan_orsec", plan.id)
                journaliser(self.db, autorite, "PLAN_ORSEC_RENVOYE", "plan_orsec", plan.id, motif=texte)

    def peut_viser(self, user: User, plan: PlanOrsec) -> bool:
        """Seul le wali de la wilaya de la commune vise le plan communal approuvé par le P/APC."""
        return (plan.etat == "vise_attente" and plan.niveau == "commune" and user.role_code == RoleCode.WALI
                and plan.territoire.parent_id is not None and user.territoire_id == plan.territoire.parent_id)

    def viser(self, wali: User, plan_id: int) -> PlanOrsec:
        """Visa du wali (décret 19-59, art. 10). Choix de l'application : le plan entre alors en vigueur (ou est
        approuvé pour le prochain semestre) et n'est plus modifiable. Le wali vise, il ne refuse pas (lettre de
        l'art. 10, choix du chef de projet du 10/12/2026, OC-15) : un plan qui ne lui convient pas se traite hors de
        l'application, avec le P/APC."""
        plan = self.get_for(plan_id, wali)
        if plan.niveau != "commune" or wali.role_code != RoleCode.WALI or plan.territoire.parent_id != wali.territoire_id:
            raise PermissionDeniedError("Seul le wali de la wilaya vise le plan ORSEC communal.")
        if plan.etat != "vise_attente":
            raise ConflictError("Le plan n'attend pas le visa du wali.")
        if self.scans.path(plan.scan_visa) is None:
            raise BusinessRuleError("Déposez d'abord le scan du plan visé, signé et cacheté (PDF ou image).")
        sgs = self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={plan.territoire_id})
        apcs = autorites_de(self.db, plan.territoire)
        # Suite 7, tâche 51 : copie figée du cachet et de la signature du wali, attachée au plan avec le visa.
        cachets = CachetService(self.db)
        copies = cachets.preparer_copie(wali)
        try:
            with atomic(self.db):
                verrou.verrouiller(self.db, plan, "vise_attente")
                plan.vise_par_id = wali.id
                plan.vise_le = _now()
                anciennes_copies = cachets.attacher(plan, "visa", wali, copies)
                self._entrer_en_vigueur(plan, wali, sgs + apcs, "PLAN_ORSEC_VISE", visa=True)
                # Complément de la tâche 51 : le secrétariat du plan (chef de l'unité de la Protection civile) signe
                # et cachète en dernier, après le visa.
                secretariat = [u for u in self.users.active({RoleCode.DIRECTEUR_MODULE}, territoire_ids={plan.territoire_id})
                               if est_secretariat_communal(u)]
                notifier(self.db, secretariat, Evenement.PLAN_APPROUVE,
                         f"{plan.libelle} visé par le wali : signez et cachetez le secrétariat du plan (Mon profil).",
                         "plan_orsec", plan.id)
        except BaseException:
            cachets.annuler_copie(copies)
            raise
        cachets.nettoyer(anciennes_copies)
        self.db.refresh(plan)
        return plan

    def _figer_document(self, plan: PlanOrsec, acteur: User) -> None:
        """Suite 4, tâche 26 : copie du document (D48) figée à l'approbation définitive, avec les moyens à signaler et
        les réserves de ce jour. Un plan déjà figé garde sa copie."""
        if plan.document_fige:
            return
        from app.modules.redaction.router import figer_document

        self.db.flush()
        figer_document(self.db, plan, acteur)

    def _entrer_en_vigueur(self, plan: PlanOrsec, acteur: User, destinataires: list[User], action: str,
                           visa: bool = False) -> None:
        """Effets de l'approbation définitive (wali pour un plan de wilaya, visa du wali pour un plan communal) :
        en vigueur, ou approuvé pour le prochain semestre (OC-10). L'état du plan est déjà verrouillé par l'appelant."""
        redacteurs = [f.redacteur for f in plan.fiches if f.redacteur is not None]
        quoi = f"{plan.libelle} {'visé par le wali' if visa else 'approuvé'} (arrêté n° {plan.arrete_numero})"
        if self.futur(plan):
            # OC-10 : plan du prochain semestre approuvé avant l'échéance ; il entre en vigueur à la bascule.
            semestre = self.db.get(Periode, plan.periode_id)
            plan.etat = "approuve"
            self._figer_document(plan, acteur)
            quand = f"il entrera en vigueur le {semestre.debut.strftime('%d/%m/%Y')} ({semestre.libelle})"
            notifier(self.db, destinataires + redacteurs, Evenement.PLAN_APPROUVE, f"{quoi} : {quand}.", "plan_orsec", plan.id)
            journaliser(self.db, acteur, action, "plan_orsec", plan.id, arrete=plan.arrete_numero,
                        deliberation=plan.deliberation_numero, periode=semestre.libelle,
                        en_vigueur_le=semestre.debut.isoformat())
            return
        ancien = self._en_vigueur(plan.territoire_id)
        if ancien is not None and ancien.id != plan.id:
            ancien.etat = "archive"
            ancien.archive_le = _now()
        plan.etat = "en_vigueur"
        moyens_inscrits = self._inscrire_moyens(plan)
        plan.en_vigueur_le = _now()
        self._figer_document(plan, acteur)
        notifier(self.db, destinataires + redacteurs, Evenement.PLAN_APPROUVE,
                 f"{quoi} : il est en vigueur et n'est plus modifiable.", "plan_orsec", plan.id)
        journaliser(self.db, acteur, action, "plan_orsec", plan.id, arrete=plan.arrete_numero,
                    deliberation=plan.deliberation_numero, archive=ancien.id if ancien else None,
                    moyens_inscrits=moyens_inscrits)
        # OC-10 : un plan non remis à l'échéance et approuvé ensuite régularise le retard signalé.
        from app.modules.designations.bascule import CycleService

        CycleService(self.db).regulariser(plan, acteur)
