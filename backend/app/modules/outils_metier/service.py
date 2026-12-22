"""Suite 9, tâche 67a : outils métier des modules 4, 7, 12, 2 et 8 (voir models.py ; tout est un choix de
l'application, à écrire dans un futur OC). Droits dans acces.py. Chaque action est journalisée sur le plan avec le
marqueur d'exercice ; aucune donnée n'est pré-remplie.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.evacuations.models import DECIDEE, Evacuation
from app.modules.hebergement.models import OccupationSite, SiteHebergement
from app.modules.hebergement.service import HebergementService
from app.modules.journal.fonctions import fonction
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.outils_metier.acces import AccesOutils
from app.modules.outils_metier.models import (
    A_VALIDER,
    ANNULEE,
    ARRIVEE,
    CHAMP_MAX,
    CONSIGNES_AXE,
    CONSIGNES_PAR_ETAT,
    DEVIE,
    EN_ROUTE,
    ENVOYE,
    ETATS_AXE,
    MODELES_COMMUNIQUE,
    MODULE_COMMUNICATION,
    MODULE_HEBERGEMENT,
    MODULE_TRANSPORT,
    MODULES_AXES,
    MOTIFS_ANNULATION_ROTATION,
    MOTIFS_REFUS_COMMUNIQUE,
    PERSONNES_MAX,
    POINTS_AXE_MAX,
    PREVUE,
    REFUSE,
    ROTATIONS_OUVERTES,
    VEHICULES_MAX,
    Communique,
    EtatAxe,
    EvacuationSite,
    RotationTransport,
)
from app.modules.plans.destinataires import (
    au_nom_de_plan, autorites_crise, conduit_plan, informer_decision, plan_englobant_actif,
)
from app.modules.plans.engagement import texte_motif
from app.modules.plans.models import Plan

COMMUNIQUES_MAX = 200


def _now() -> datetime:
    return datetime.now(UTC)


def _champ(valeur: object, nom: str) -> str:
    texte = str(valeur or "").strip()
    if not 1 <= len(texte) <= CHAMP_MAX:
        raise BusinessRuleError(f"Le champ « {nom} » est obligatoire ({CHAMP_MAX} caractères au plus).")
    return texte


# ====================================================================== communiqués (module 4)


class CommuniqueService:
    """Module 4 : rédaction à partir d'un modèle, validation par l'autorité du plan avant l'envoi (Q6.1)."""

    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    @staticmethod
    def rendre(modele_code: str, champs: dict) -> tuple[dict[str, str], str, str]:
        modele = MODELES_COMMUNIQUE.get(modele_code)
        if modele is None:
            raise BusinessRuleError("Modèle de communiqué inconnu.")
        inconnus = set(champs or {}) - set(modele["champs"])
        if inconnus:
            raise BusinessRuleError("Champ inconnu pour ce modèle.")
        remplis = {c: _champ((champs or {}).get(c), c) for c in modele["champs"]}
        return remplis, modele["fr"].format(**remplis), modele["ar"].format(**remplis)

    def _lire(self, user: User, plan: Plan) -> None:
        self.acces.exiger_lecture(user, plan, (MODULE_COMMUNICATION,),
                                  "Les communiqués de ce plan sont réservés à l'autorité, à la Protection civile et au module 4.")

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[Communique]]:
        plan = self.acces.plan(plan_id, user)
        self._lire(user, plan)
        return plan, list(self.db.scalars(
            select(Communique).where(Communique.plan_id == plan.id).order_by(Communique.id.desc())
        ))

    def _communique(self, communique_id: int, user: User) -> tuple[Plan, Communique]:
        c = self.db.get(Communique, communique_id)
        if c is None:
            raise NotFoundError("Communiqué introuvable.")
        plan = self.acces.plan(c.plan_id, user)
        self._lire(user, plan)
        return plan, c

    def rediger(self, plan_id: int, user: User, modele_code: str, champs: dict, sms: bool) -> Communique:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_ecriture(user, plan, (MODULE_COMMUNICATION,),
                                   "Seuls le PCF et le PCO du module 4 rédigent les communiqués de ce plan.")
        remplis, texte_fr, texte_ar = self.rendre(modele_code, champs)
        nombre = len(self.db.scalars(select(Communique.id).where(Communique.plan_id == plan.id)).all())
        if nombre >= COMMUNIQUES_MAX:
            raise ConflictError("Trop de communiqués sur ce plan.")
        with atomic(self.db):
            c = Communique(
                plan_id=plan.id, exercice=plan.exercice, modele_code=modele_code, champs=remplis, texte_fr=texte_fr,
                texte_ar=texte_ar, sms=bool(sms), etat=A_VALIDER, redige_par_id=user.id,
                redacteur_fonction=fonction(user), cree_le=_now(),
            )
            self.db.add(c)
            self.db.flush()
            journaliser(self.db, user, "COMMUNIQUE_REDIGE", "plan", plan.id, communique=c.id, modele=modele_code,
                        sms=c.sms, exercice=plan.exercice)
            # Ceux qui peuvent décider : l'autorité du plan et son représentant ; plan rattaché : aussi ceux du plan
            # de wilaya qui l'englobe.
            parent = plan_englobant_actif(plan)
            decideurs = autorites_crise(self.db, plan.territoire)
            decideurs += autorites_crise(self.db, parent.territoire) if parent is not None else []
            notifier(self.db, [u for u in decideurs if u.id != user.id], Evenement.COMMUNIQUE_A_VALIDER,
                     f"Communiqué du module 4 à valider avant l'envoi aux citoyens ({c.reference}).",
                     "plan", plan.id, exercice=plan.exercice)
        self.db.refresh(c)
        return c

    def _exiger_autorite(self, user: User, plan: Plan, c: Communique) -> None:
        # Décision (audit du 22/12, B-40) : lire le plan ne suffit pas ; un niveau supérieur ne décide que s'il conduit le
        # plan qui englobe celui-ci.
        if not conduit_plan(user, plan, self.db):
            raise PermissionDeniedError("Seule l'autorité du plan valide ou refuse un communiqué.")
        if not plan.actif:
            raise ConflictError("Ce plan n'est plus en cours : ses outils métier sont en lecture seule.")
        if c.etat != A_VALIDER:
            raise ConflictError("Ce communiqué est déjà traité.")

    def valider(self, communique_id: int, user: User) -> Communique:
        plan, c = self._communique(communique_id, user)
        self._exiger_autorite(user, plan, c)
        # Exercice : jamais envoyé aux citoyens (règle des exercices) ; réel : citoyens des communes du plan.
        citoyens = [] if plan.exercice else self.acces.citoyens_du_plan(plan)
        with atomic(self.db):
            c.etat = ENVOYE
            c.decide_par_id = user.id
            c.decide_le = _now()
            c.nb_citoyens = len(citoyens)
            self.db.flush()
            if citoyens:
                # SMS demandé : événement CONSIGNES (doublé d'un SMS si la passerelle est activée et l'événement retenu
                # dans SMS_GATE_EVENEMENTS) ; sinon dans l'application seulement.
                evenement = Evenement.CONSIGNES if c.sms else Evenement.COMMUNIQUE_OFFICIEL
                notifier(self.db, citoyens, evenement, f"Communiqué officiel : {c.texte_fr}", "plan", plan.id)
            journaliser(self.db, user, "COMMUNIQUE_VALIDE", "plan", plan.id, communique=c.id,
                        citoyens=len(citoyens), sms=c.sms, exercice=plan.exercice,
                        **au_nom_de_plan(user, plan, self.db))
            notifier(self.db, self.acces.comptes_du_module(plan, MODULE_COMMUNICATION), Evenement.COMMUNIQUE_DECIDE,
                     f"Communiqué validé par l'autorité et envoyé ({c.reference}).", "plan", plan.id,
                     exercice=plan.exercice)
            informer_decision(self.db, user, plan, f"Communiqué {c.reference} validé et envoyé aux citoyens"
                              if not plan.exercice else f"Communiqué {c.reference} validé")
        self.db.refresh(c)
        return c

    def refuser(self, communique_id: int, user: User, motif_code: str, precision: str) -> Communique:
        plan, c = self._communique(communique_id, user)
        self._exiger_autorite(user, plan, c)
        motif = texte_motif(MOTIFS_REFUS_COMMUNIQUE, motif_code, precision)
        with atomic(self.db):
            c.etat = REFUSE
            c.decide_par_id = user.id
            c.decide_le = _now()
            c.motif_code = motif_code
            c.motif_precision = (precision or "").strip()
            self.db.flush()
            journaliser(self.db, user, "COMMUNIQUE_REFUSE", "plan", plan.id, communique=c.id, motif=motif_code,
                        exercice=plan.exercice, **au_nom_de_plan(user, plan, self.db))
            notifier(self.db, self.acces.comptes_du_module(plan, MODULE_COMMUNICATION), Evenement.COMMUNIQUE_DECIDE,
                     f"Communiqué refusé par l'autorité ({c.reference}) : {motif}", "plan", plan.id,
                     exercice=plan.exercice)
            informer_decision(self.db, user, plan, f"Communiqué {c.reference} refusé")
        self.db.refresh(c)
        return c


# ====================================================================== axes (modules 2 et 8)


def _points(points: list) -> list[list[float]]:
    if not isinstance(points, list) or not 2 <= len(points) <= POINTS_AXE_MAX:
        raise BusinessRuleError(f"Tracez l'axe sur la carte : de 2 à {POINTS_AXE_MAX} points.")
    propres = []
    for p in points:
        try:
            lat, lng = float(p[0]), float(p[1])
        except (TypeError, ValueError, IndexError):
            raise BusinessRuleError("Point de l'axe invalide.") from None
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise BusinessRuleError("Point de l'axe invalide.")
        propres.append([lat, lng])
    return propres


def _etat_axe(etat: str, deviation: str, consigne_code: str) -> str:
    if etat not in ETATS_AXE:
        raise BusinessRuleError("État de l'axe inconnu.")
    if consigne_code not in CONSIGNES_PAR_ETAT[etat]:
        raise BusinessRuleError("Consigne inconnue pour cet état de l'axe.")
    deviation = (deviation or "").strip()
    if len(deviation) > CHAMP_MAX:
        raise BusinessRuleError(f"La déviation ne doit pas dépasser {CHAMP_MAX} caractères.")
    if etat == DEVIE and len(deviation) < 3:
        raise BusinessRuleError("Indiquez la déviation de l'axe.")
    return deviation if etat == DEVIE else ""


class AxeService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[EtatAxe]]:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_lecture(user, plan, MODULES_AXES,
                                  "Les axes de ce plan sont réservés à l'autorité, à la Protection civile et aux modules 2 et 8.")
        return plan, list(self.db.scalars(select(EtatAxe).where(EtatAxe.plan_id == plan.id).order_by(EtatAxe.id)))

    def creer(self, plan_id: int, user: User, nom: str, points: list, etat: str, deviation: str,
              consigne_code: str) -> EtatAxe:
        plan = self.acces.plan(plan_id, user)
        numero = self.acces.exiger_ecriture(user, plan, MODULES_AXES,
                                            "Seuls le PCF et le PCO des modules 2 et 8 tiennent l'état des axes.")
        nom = _champ(nom, "axe")
        trace = _points(points)
        deviation = _etat_axe(etat, deviation, consigne_code)
        now = _now()
        with atomic(self.db):
            axe = EtatAxe(
                plan_id=plan.id, exercice=plan.exercice, module_id=self.acces.module(numero).id, nom=nom, points=trace,
                etat=etat, deviation=deviation, consigne_code=consigne_code, cree_par_id=user.id, cree_le=now,
                maj_par_id=user.id, maj_le=now, maj_fonction=fonction(user),
            )
            self.db.add(axe)
            self.db.flush()
            journaliser(self.db, user, "AXE_ETAT", "plan", plan.id, axe=axe.id, nom=nom, etat=etat,
                        consigne=consigne_code, exercice=plan.exercice)
        self.db.refresh(axe)
        return axe

    def changer(self, axe_id: int, user: User, etat: str, deviation: str, consigne_code: str) -> EtatAxe:
        axe = self.db.get(EtatAxe, axe_id)
        if axe is None:
            raise NotFoundError("Axe introuvable.")
        plan = self.acces.plan(axe.plan_id, user)
        numero = self.acces.exiger_ecriture(user, plan, MODULES_AXES,
                                            "Seuls le PCF et le PCO des modules 2 et 8 tiennent l'état des axes.")
        if self.acces.module(numero).id != axe.module_id:
            raise PermissionDeniedError("Seul le module qui a saisi cet axe en change l'état.")
        deviation = _etat_axe(etat, deviation, consigne_code)
        with atomic(self.db):
            axe.etat = etat
            axe.deviation = deviation
            axe.consigne_code = consigne_code
            axe.maj_par_id = user.id
            axe.maj_le = _now()
            axe.maj_fonction = fonction(user)
            self.db.flush()
            journaliser(self.db, user, "AXE_ETAT", "plan", plan.id, axe=axe.id, nom=axe.nom, etat=etat,
                        consigne=consigne_code, exercice=plan.exercice)
        self.db.refresh(axe)
        return axe


# ====================================================================== rotations (module 12)


class RotationService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    def _lire(self, user: User, plan: Plan) -> None:
        self.acces.exiger_lecture(user, plan, (MODULE_TRANSPORT, MODULE_HEBERGEMENT),
                                  "Les rotations de ce plan sont réservées à l'autorité, à la Protection civile et aux modules 12 et 7.")

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[RotationTransport]]:
        plan = self.acces.plan(plan_id, user)
        self._lire(user, plan)
        return plan, list(self.db.scalars(
            select(RotationTransport).where(RotationTransport.plan_id == plan.id).order_by(RotationTransport.id)
        ))

    def _site_ouvert(self, plan: Plan, site_id: int) -> SiteHebergement:
        occupation = self.db.scalar(select(OccupationSite).where(
            OccupationSite.plan_id == plan.id, OccupationSite.site_id == site_id, OccupationSite.ferme_le.is_(None),
        ))
        if occupation is None:
            raise ConflictError("Ce site d'hébergement n'est pas ouvert pour ce plan.")
        return occupation.site

    def _evacuation(self, plan: Plan, evacuation_id: int | None) -> Evacuation | None:
        if evacuation_id is None:
            return None
        evacuation = self.db.get(Evacuation, evacuation_id)
        if evacuation is None or evacuation.plan_id != plan.id:
            raise NotFoundError("Évacuation introuvable.")
        if evacuation.etat != DECIDEE:
            raise ConflictError("Cette évacuation n'est pas décidée.")
        return evacuation

    def creer(self, plan_id: int, user: User, site_id: int, evacuation_id: int | None, depart: str, personnes: int,
              vehicules: int) -> RotationTransport:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_ecriture(user, plan, (MODULE_TRANSPORT,),
                                   "Seuls le PCF et le PCO du module 12 organisent les rotations de transport.")
        site = self._site_ouvert(plan, site_id)
        evacuation = self._evacuation(plan, evacuation_id)
        depart = _champ(depart, "départ")
        if not 1 <= personnes <= PERSONNES_MAX or not 1 <= vehicules <= VEHICULES_MAX:
            raise BusinessRuleError("Nombre de personnes ou de véhicules invalide.")
        with atomic(self.db):
            r = RotationTransport(
                plan_id=plan.id, exercice=plan.exercice, site_id=site.id,
                evacuation_id=evacuation.id if evacuation else None, depart=depart, personnes=personnes,
                vehicules=vehicules, etat=PREVUE, cree_par_id=user.id, cree_le=_now(),
            )
            self.db.add(r)
            self.db.flush()
            journaliser(self.db, user, "ROTATION_PREVUE", "plan", plan.id, rotation=r.id, site=site.id,
                        personnes=personnes, vehicules=vehicules, exercice=plan.exercice)
        self.db.refresh(r)
        return r

    def _rotation(self, rotation_id: int, user: User) -> tuple[Plan, RotationTransport]:
        r = self.db.get(RotationTransport, rotation_id)
        if r is None:
            raise NotFoundError("Rotation introuvable.")
        plan = self.acces.plan(r.plan_id, user)
        self.acces.exiger_ecriture(user, plan, (MODULE_TRANSPORT,),
                                   "Seuls le PCF et le PCO du module 12 organisent les rotations de transport.")
        return plan, r

    def avancer(self, rotation_id: int, user: User, etat: str) -> RotationTransport:
        plan, r = self._rotation(rotation_id, user)
        attendu = {EN_ROUTE: PREVUE, ARRIVEE: EN_ROUTE}.get(etat)
        if attendu is None:
            raise BusinessRuleError("État de la rotation inconnu.")
        if r.etat != attendu:
            raise ConflictError("Cette rotation n'est pas à cette étape.")
        now = _now()
        with atomic(self.db):
            r.etat = etat
            if etat == EN_ROUTE:
                r.parti_le = now
            else:
                r.arrive_le = now
            self.db.flush()
            journaliser(self.db, user, "ROTATION_PARTIE" if etat == EN_ROUTE else "ROTATION_ARRIVEE", "plan",
                        plan.id, rotation=r.id, site=r.site_id, personnes=r.personnes, exercice=plan.exercice)
        self.db.refresh(r)
        return r

    def annuler(self, rotation_id: int, user: User, motif_code: str, precision: str) -> RotationTransport:
        plan, r = self._rotation(rotation_id, user)
        if r.etat not in ROTATIONS_OUVERTES:
            raise ConflictError("Cette rotation est déjà terminée.")
        texte_motif(MOTIFS_ANNULATION_ROTATION, motif_code, precision)
        with atomic(self.db):
            r.etat = ANNULEE
            r.annule_le = _now()
            r.motif_code = motif_code
            r.motif_precision = (precision or "").strip()
            self.db.flush()
            journaliser(self.db, user, "ROTATION_ANNULEE", "plan", plan.id, rotation=r.id, motif=motif_code,
                        exercice=plan.exercice)
        self.db.refresh(r)
        return r


# ====================================================================== évacuation → site (module 7)


class EvacuationSiteService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[EvacuationSite]]:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_lecture(user, plan, (MODULE_HEBERGEMENT, MODULE_TRANSPORT),
                                  "Les liens entre évacuations et sites sont réservés à l'autorité, à la Protection civile et aux modules 7 et 12.")
        return plan, list(self.db.scalars(
            select(EvacuationSite).where(EvacuationSite.plan_id == plan.id).order_by(EvacuationSite.id)
        ))

    def lier(self, plan_id: int, site_id: int, user: User, evacuation_id: int, personnes_prevues: int) -> EvacuationSite:
        plan, site = HebergementService(self.db)._site_et_plan(plan_id, site_id, user)
        occupation = self.db.scalar(select(OccupationSite).where(
            OccupationSite.plan_id == plan.id, OccupationSite.site_id == site.id, OccupationSite.ferme_le.is_(None),
        ))
        if occupation is None:
            raise ConflictError("Ouvrez d'abord ce site pour ce plan.")
        evacuation = self.db.get(Evacuation, evacuation_id)
        if evacuation is None or evacuation.plan_id != plan.id:
            raise NotFoundError("Évacuation introuvable.")
        if evacuation.etat != DECIDEE:
            raise ConflictError("Cette évacuation n'est pas décidée.")
        if not 0 <= personnes_prevues <= site.capacite:
            raise BusinessRuleError(f"Les personnes prévues vont de 0 à la capacité du site ({site.capacite}).")
        existant = self.db.scalar(select(EvacuationSite).where(
            EvacuationSite.evacuation_id == evacuation.id, EvacuationSite.site_id == site.id,
        ))
        if existant is not None:
            raise ConflictError("Cette évacuation est déjà orientée vers ce site.")
        with atomic(self.db):
            lien = EvacuationSite(plan_id=plan.id, evacuation_id=evacuation.id, site_id=site.id,
                                  personnes_prevues=personnes_prevues, lie_par_id=user.id, lie_le=_now())
            self.db.add(lien)
            self.db.flush()
            journaliser(self.db, user, "EVACUATION_ORIENTEE_SITE", "plan", plan.id, evacuation=evacuation.id,
                        site=site.id, nom=site.nom, personnes=personnes_prevues, exercice=plan.exercice)
        self.db.refresh(lien)
        return lien

    def retirer(self, lien_id: int, user: User) -> None:
        lien = self.db.get(EvacuationSite, lien_id)
        if lien is None:
            raise NotFoundError("Lien introuvable.")
        plan, site = HebergementService(self.db)._site_et_plan(lien.plan_id, lien.site_id, user)
        with atomic(self.db):
            self.db.delete(lien)
            self.db.flush()
            journaliser(self.db, user, "EVACUATION_ORIENTATION_RETIREE", "plan", plan.id, evacuation=lien.evacuation_id,
                        site=site.id, exercice=plan.exercice)


# ====================================================================== citoyen


def consigne_axe(code: str) -> dict[str, str]:
    return CONSIGNES_AXE.get(code, {"fr": "", "ar": ""})


class OutilsCitoyenService:
    """Ce qui concerne le citoyen dans sa commune : communiqués envoyés, sites ouverts placés sur la carte, axes fermés
    ou déviés avec leur consigne ; tâche 67b : secteurs où l'eau n'est pas potable (consigne) et points de distribution
    ouverts. Plans réels seulement (un exercice n'est jamais montré au citoyen)."""

    def __init__(self, db: Session):
        self.db = db

    def pour(self, user: User, commune_id: int | None) -> tuple[list, list, list, list, list]:
        from app.modules.plans.service import PlanService

        service = PlanService(self.db)
        commune, _plan, _alerte = service.situation(user, commune_id)
        if commune is None:
            return [], [], [], [], []
        plans = [p for p in service.plans_de_commune(commune) if not p.exercice]
        ids = [p.id for p in plans]
        if not ids:
            return [], [], [], [], []
        communiques = list(self.db.scalars(
            select(Communique).where(Communique.plan_id.in_(ids), Communique.etat == ENVOYE)
            .order_by(Communique.decide_le.desc(), Communique.id.desc()).limit(20)
        ))
        sites = [
            (o.site, o) for o in self.db.scalars(
                select(OccupationSite).where(OccupationSite.plan_id.in_(ids), OccupationSite.ferme_le.is_(None))
                .order_by(OccupationSite.id)
            )
            if o.site.actif
        ]
        axes = list(self.db.scalars(
            select(EtatAxe).where(EtatAxe.plan_id.in_(ids), EtatAxe.etat != "degage").order_by(EtatAxe.id)
        ))
        # Suite 9, tâche 67b : consignes sur l'eau du robinet et points de distribution ouverts.
        from app.modules.outils_metier.service_terrain import pour_citoyen

        eau, distributions = pour_citoyen(self.db, ids)
        return communiques, sites, axes, eau, distributions
