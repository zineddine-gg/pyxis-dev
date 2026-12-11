"""OC-12 C1 (D27) : réunions de la commission et procès-verbal exigé avant la soumission du plan ORSEC.

Base légale : décret 19-59, art. 8, qui dit seulement que la commission est présidée par le secrétaire général et que
son secrétariat est assuré par la Protection civile. Tout le reste est un choix de l'application (l'art. 13 renvoie à
un guide ministériel que nous n'avons pas, la composition est fixée par un arrêté que nous n'avons pas). Aucun texte ne
prévoit de vote ni de position « d'accord / pas d'accord » des modules : il n'y en a pas. Déroulé :
1. le SG convoque : date et heure, lieu, ordre du jour (points prédéfinis, précision dictée) ; chaque module du plan
   reçoit une convocation, et son directeur désigné une notification ; le directeur accuse réception en ouvrant la
   convocation (« J'ai pris connaissance ») ;
2. pointage : chaque directeur pointe « Je suis présent », de 30 minutes avant l'heure de la réunion jusqu'à la
   clôture (instant de la commission : `maintenant`, qui suit l'horloge du cycle et la démonstration) ; le SG voit
   présents et absents ;
3. les modules discutent en séance ; chaque module présent dépose ses remarques (plusieurs, éventuellement sur une
   fiche du plan), qu'il peut retirer tant que le PV n'est pas clos ;
4. le secrétariat (directeur du module 1, Protection civile, art. 8) rédige le brouillon du PV et peut pointer un
   directeur présent ; le SG relit le brouillon, le corrige au besoin et clôt le PV, à partir de l'heure de la réunion. Le PV figé contient : président,
   secrétariat (Protection civile), date, lieu, ordre du jour, présents, absents, remarques par module, texte du PV ;
- le SG annule une réunion convoquée, avec un motif ;
- tous les modules du plan doivent être présents pour clore le PV (choix de l'utilisateur du 06/12, aucun texte ne
  fixe de quorum ; point à confirmer de l'OC-12) ; sinon le SG voit les absents et reconvoque la commission
  (`reconvoquer` : la réunion est annulée avec ce motif et une nouvelle est convoquée, même ordre du jour) ;
- le plan n'est pas soumis sans PV clos pour cette version, ni pendant qu'une réunion est encore ouverte (BF29,
  RG-O25, BF41, RG-O43) ; un PV ne vaut que s'il est clos après le dernier renvoi du plan par l'autorité et après la
  dernière validation d'une fiche, pour le semestre du plan ;
- toute écriture verrouille la réunion dans sa transaction (UPDATE conditionnel sur l'état « convoquee ») : clôture,
  annulation, lecture, pointage, remarques et texte du PV passent l'un après l'autre ; rien n'est écrit dans une
  réunion close ou annulée entre-temps, et le PV figé contient tout ce qui a été écrit avant la clôture.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.designations import horloge
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.redaction import verrou
from app.modules.redaction.models import (
    POINTS_ORDRE_DU_JOUR,
    ConvocationCommission,
    FichePlan,
    PlanOrsec,
    RemarqueCommission,
    ReunionCommission,
)
from app.modules.redaction.service import RedactionService

LIEU_MIN = 3
LIEU_MAX = 200
PRECISION_ODJ_MAX = 1000
MOTIF_MAX = 1000
REMARQUE_MIN = 5
REMARQUE_MAX = 2000
TEXTE_PV_MIN = 20
TEXTE_PV_MAX = 10000
# Pointage ouvert 30 minutes avant l'heure de la réunion (choix de l'OC-12).
POINTAGE_AVANT = timedelta(minutes=30)
# Une convocation au-delà d'un an est sans doute une erreur de saisie.
DELAI_MAX = timedelta(days=366)
BASE_LEGALE = (
    "Décret 19-59, art. 8 : commission présidée par le secrétaire général, secrétariat assuré par la Protection civile. "
    "Convocation, pointage, remarques des modules et procès-verbal : choix de l'application (OC-12)."
)
NOUVEAU_PV = "convoquez de nouveau la commission et clôturez un nouveau procès-verbal avant de soumettre le plan."


def texte_blocage(raison: dict) -> str:
    """Phrase française d'une raison de blocage (`CommissionService.raison_blocage`) : message du refus de la
    soumission ; l'écran, lui, traduit le code."""
    code = raison["code"]
    if code == "reunion_ouverte":
        return "Une réunion de la commission est encore ouverte : clôturez son procès-verbal avant de soumettre le plan."
    if code == "aucun_pv":
        return ("Aucun procès-verbal de la commission pour cette version du plan : convoquez la commission et "
                "clôturez son procès-verbal avant de soumettre le plan.")
    if code == "renvoi":
        return (f"Le plan a été renvoyé par l'autorité le {_quand(raison['date'])}, après le dernier procès-verbal de la "
                f"commission : {NOUVEAU_PV}")
    if code == "fiche_validee":
        return (f"La fiche du module {raison['module']} a été validée le {_quand(raison['date'])}, après le "
                f"dernier procès-verbal de la commission : {NOUVEAU_PV}")
    semestre = f" ({raison['semestre']})" if raison.get("semestre") else ""
    return (f"Le dernier procès-verbal de la commission a été clos pour un autre semestre que celui du "
            f"plan{semestre} : {NOUVEAU_PV}")


def _now() -> datetime:
    return datetime.now(UTC)


def _utc(d: datetime) -> datetime:
    """Date enregistrée en UTC (SQLite la rend parfois sans fuseau)."""
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _iso(d: datetime | None) -> str | None:
    if d is None:
        return None
    return _utc(d).isoformat()


def _quand(d: datetime) -> str:
    """Date et heure en Algérie, pour les messages."""
    return _utc(d).astimezone(horloge.ALGERIE).strftime("%d/%m/%Y à %H:%M")


def _texte(valeur: str | None, quoi: str, minimum: int, maximum: int) -> str:
    texte = (valeur or "").strip()
    if len(texte) < minimum:
        raise BusinessRuleError(f"{quoi} : {minimum} caractères au moins.")
    if len(texte) > maximum:
        raise BusinessRuleError(f"{quoi} : {maximum} caractères au plus.")
    return texte


def ordre_du_jour(points: Iterable[str] | None, precision: str | None) -> tuple[list[str], str | None, str]:
    """Points prédéfinis (au moins un, sans doublon, dans l'ordre de la liste) et précision dictée (obligatoire pour
    « autre ») ; renvoie les codes, la précision et le texte complet de l'ordre du jour."""
    choisis = list(points or [])
    if any(p not in POINTS_ORDRE_DU_JOUR for p in choisis):
        raise BusinessRuleError("Point de l'ordre du jour inconnu : choisissez-le dans la liste.")
    if not choisis:
        raise BusinessRuleError("Ordre du jour : choisissez au moins un point.")
    codes = [code for code in POINTS_ORDRE_DU_JOUR if code in choisis]
    detail = (precision or "").strip()
    if len(detail) > PRECISION_ODJ_MAX:
        raise BusinessRuleError(f"Précision de l'ordre du jour : {PRECISION_ODJ_MAX} caractères au plus.")
    if "autre" in codes:
        detail = exiger_motif(detail)
    texte = " ; ".join(POINTS_ORDRE_DU_JOUR[c] for c in codes)
    if detail:
        texte = f"{texte}. {detail}"
    return codes, detail or None, texte


class CommissionService:
    def __init__(self, db: Session):
        self.db = db
        self.redaction = RedactionService(db)

    # ------------------------------------------------------------------ droits

    def module_dirige(self, user: User, plan: PlanOrsec) -> FichePlan | None:
        """Fiche du module dont l'utilisateur est le directeur désigné sur le territoire du plan (pour le plan du
        prochain semestre : sa désignation de ce semestre, comme pour la fiche)."""
        if not self.redaction.futur(plan) and user.role_code != RoleCode.DIRECTEUR_MODULE:
            return None
        return next((f for f in plan.fiches if self.redaction.est_pcf_du_module(user, f)), None)

    def peut_lire(self, user: User, plan: PlanOrsec) -> bool:
        """Comme le plan rédigé : SG, directeurs des modules du territoire, autorité (et le wali pour les plans
        communaux de sa wilaya) ; plus le directeur désigné d'un module pour le plan du prochain semestre."""
        return self.redaction._lit_le_plan(user, plan) or self.module_dirige(user, plan) is not None

    def _plan(self, user: User, plan_id: int) -> PlanOrsec:
        plan = self.redaction.get(plan_id)
        if not self.peut_lire(user, plan):
            raise NotFoundError("Plan introuvable.")
        return plan

    def _exiger_sg(self, user: User, plan: PlanOrsec, quoi: str) -> None:
        if not self.redaction.est_sg(user, plan):
            raise PermissionDeniedError(f"Seul le secrétaire général du territoire {quoi}.")

    def est_secretaire(self, user: User, plan: PlanOrsec) -> bool:
        """Secrétariat de la commission = la Protection civile (décret 19-59, art. 8), c'est-à-dire le directeur
        désigné du module 1 du territoire : il tient les présences et rédige le brouillon du PV ; le SG préside,
        relit et clôt (choix du chef de projet du 10/12/2026, OC-15)."""
        fiche = self.module_dirige(user, plan)
        return fiche is not None and fiche.module.numero == 1

    def _exiger_secretaire(self, user: User, plan: PlanOrsec, quoi: str) -> None:
        if not self.est_secretaire(user, plan):
            raise PermissionDeniedError(
                f"Seul le secrétariat de la commission (directeur du module 1, Protection civile) {quoi}."
            )

    def _exiger_directeur(self, user: User, plan: PlanOrsec, quoi: str) -> FichePlan:
        fiche = self.module_dirige(user, plan)
        if fiche is None:
            raise PermissionDeniedError(f"Seul le directeur désigné d'un module du territoire {quoi}.")
        return fiche

    @staticmethod
    def _exiger_ouverte(reunion: ReunionCommission) -> None:
        if reunion.etat == "pv_clos":
            raise ConflictError("Le procès-verbal de cette réunion est clos : il ne peut plus être modifié.")
        if reunion.etat != "convoquee":
            raise ConflictError("Cette réunion est annulée.")
        if reunion.plan.etat != "en_redaction":
            raise ConflictError(verrou.message(reunion.plan))

    # ------------------------------------------------------------------ verrou de la réunion

    def _verrouiller(self, reunion: ReunionCommission, etat: str | None = None) -> None:
        """Première écriture de toute transaction qui modifie une réunion : UPDATE conditionnel sur l'état « convoquee »
        (sous PostgreSQL, la ligne reste verrouillée jusqu'à la fin de la transaction ; SQLite n'admet qu'une écriture
        à la fois). Clôture, annulation, lecture, pointage, remarques et texte du PV passent ainsi l'un après l'autre ;
        si la réunion n'est plus convoquée (PV clos ou réunion annulée entre-temps), rien n'est écrit (409). `etat` :
        le nouvel état (clôture) ; sans lui, l'état est réécrit tel quel."""
        table = ReunionCommission.__table__
        resultat = self.db.execute(
            update(table).where(table.c.id == reunion.id, table.c.etat == "convoquee")
            .values(etat=etat if etat is not None else table.c.etat)
        )
        if resultat.rowcount == 1:
            return
        actuel = self.db.scalar(select(table.c.etat).where(table.c.id == reunion.id))
        if actuel == "pv_clos":
            raise ConflictError("Le procès-verbal de cette réunion vient d'être clos : il ne peut plus être modifié.")
        raise ConflictError("Cette réunion vient d'être annulée.")

    def _relire(self, reunion: ReunionCommission) -> None:
        """Convocations, remarques et brouillon du PV relus en base après le verrou, et non ceux que la session garde
        en mémoire (une autre requête a pu écrire depuis la lecture de la réunion)."""
        self.db.expire(reunion, ["convocations", "remarques", "texte_pv"])
        list(self.db.scalars(
            select(ConvocationCommission).where(ConvocationCommission.reunion_id == reunion.id)
            .execution_options(populate_existing=True)
        ))
        list(self.db.scalars(
            select(RemarqueCommission).where(RemarqueCommission.reunion_id == reunion.id)
            .execution_options(populate_existing=True)
        ))

    def _convocation(self, reunion: ReunionCommission, fiche: FichePlan) -> ConvocationCommission:
        """Convocation du module, relue en base ; créée si elle manque (réunion convoquée avant cette règle)."""
        convocation = self.db.scalar(
            select(ConvocationCommission)
            .where(ConvocationCommission.reunion_id == reunion.id, ConvocationCommission.module_id == fiche.module_id)
            .execution_options(populate_existing=True)
        )
        if convocation is None:
            convocation = ConvocationCommission(reunion_id=reunion.id, module_id=fiche.module_id)
            self.db.add(convocation)
            self.db.flush()
        return convocation

    # ------------------------------------------------------------------ lecture

    def reunions_du_plan(self, plan: PlanOrsec) -> list[ReunionCommission]:
        return list(self.db.scalars(
            select(ReunionCommission).where(ReunionCommission.plan_id == plan.id).order_by(ReunionCommission.id)
        ))

    def lister(self, user: User, plan_id: int) -> tuple[PlanOrsec, list[ReunionCommission]]:
        plan = self._plan(user, plan_id)
        return plan, self.reunions_du_plan(plan)

    def reunion(self, user: User, plan_id: int, reunion_id: int) -> ReunionCommission:
        plan = self._plan(user, plan_id)
        reunion = self.db.get(ReunionCommission, reunion_id)
        if reunion is None or reunion.plan_id != plan.id:
            raise NotFoundError("Réunion introuvable.")
        return reunion

    def numero(self, reunion: ReunionCommission) -> int:
        ids = [r.id for r in self.reunions_du_plan(reunion.plan)]
        return ids.index(reunion.id) + 1 if reunion.id in ids else len(ids)

    def maintenant(self) -> datetime:
        """Instant présent pour la commission : l'heure réelle, avec le jour de l'horloge du cycle
        (`horloge.aujourdhui` : date simulée en démonstration, date fixée dans les tests) quand il diffère du jour réel."""
        reel = datetime.now(horloge.ALGERIE)
        jour = horloge.aujourdhui(self.db)
        if jour != reel.date():
            reel = datetime.combine(jour, reel.timetz())
        return reel.astimezone(UTC)

    @staticmethod
    def pointage_ouvert_le(reunion: ReunionCommission) -> datetime:
        return _utc(reunion.date_reunion) - POINTAGE_AVANT

    def pointage_ouvert(self, reunion: ReunionCommission) -> bool:
        """Le pointage est ouvert de 30 minutes avant l'heure de la réunion jusqu'à la clôture."""
        return self.maintenant() >= self.pointage_ouvert_le(reunion)

    def date_atteinte(self, reunion: ReunionCommission) -> bool:
        """L'heure de la réunion est arrivée : le PV se clôt à partir de cet instant (pas dès le matin du jour)."""
        return self.maintenant() >= _utc(reunion.date_reunion)

    @staticmethod
    def lignes(reunion: ReunionCommission) -> list[tuple[FichePlan, ConvocationCommission | None]]:
        """Une ligne par module du plan, dans l'ordre des numéros, avec sa convocation (aucune pour une réunion
        convoquée avant cette règle)."""
        par_module = {c.module_id: c for c in reunion.convocations}
        fiches = sorted(reunion.plan.fiches, key=lambda f: f.module.numero)
        return [(f, par_module.get(f.module_id)) for f in fiches]

    # ------------------------------------------------------------------ blocage de la soumission

    @staticmethod
    def dernier_renvoi(plan: PlanOrsec) -> datetime | None:
        """Date du dernier renvoi du plan par l'autorité. Seul le renvoi remet un plan en rédaction
        (`RedactionService.decider` note alors la date de la décision et le motif ; le motif est effacé à la
        soumission suivante) : pour un plan en rédaction ou soumis, la dernière décision de l'autorité est donc le
        dernier renvoi."""
        if plan.etat in ("en_redaction", "soumis") and plan.decide_le is not None:
            return _utc(plan.decide_le)
        return None

    @staticmethod
    def derniere_validation(plan: PlanOrsec) -> FichePlan | None:
        """Fiche du plan validée en dernier par le secrétaire général (aucune si aucune fiche n'est validée)."""
        validees = [f for f in plan.fiches if f.validee_le is not None]
        return max(validees, key=lambda f: _utc(f.validee_le)) if validees else None

    def raison_perime(self, plan: PlanOrsec, reunion: ReunionCommission) -> dict | None:
        """Pourquoi le PV clos de cette réunion ne vaut pas pour la soumission du plan (code et paramètres, que
        l'écran traduit), ou rien s'il vaut."""
        clos_le = _utc(reunion.pv_clos_le) if reunion.pv_clos_le is not None else None
        renvoi = self.dernier_renvoi(plan)
        if renvoi is not None and (clos_le is None or clos_le <= renvoi):
            return {"code": "renvoi", "date": renvoi}
        fiche = self.derniere_validation(plan)
        if fiche is not None and (clos_le is None or clos_le <= _utc(fiche.validee_le)):
            return {"code": "fiche_validee", "date": _utc(fiche.validee_le), "module": fiche.module.numero}
        if reunion.periode_id != plan.periode_id:
            periode = plan.periode
            return {"code": "semestre", "semestre": periode.libelle if periode is not None else None,
                    "annee": periode.annee if periode is not None else None,
                    "semestre_numero": periode.semestre if periode is not None else None}
        return None

    def pv_perime(self, plan: PlanOrsec, reunion: ReunionCommission) -> str | None:
        """Pourquoi le PV clos de cette réunion ne vaut pas pour la soumission du plan, ou rien s'il vaut."""
        raison = self.raison_perime(plan, reunion)
        return texte_blocage(raison) if raison else None

    def pv_valables(self, plan: PlanOrsec) -> list[ReunionCommission]:
        """Réunions dont le PV clos vaut pour la soumission du plan (voir `pv_perime`)."""
        return [r for r in self.reunions_du_plan(plan) if r.etat == "pv_clos" and self.pv_perime(plan, r) is None]

    def raison_blocage(self, plan: PlanOrsec) -> dict | None:
        """Ce qui empêche la soumission du plan du côté de la commission (BF29, RG-O25), ou rien : un code
        (`reunion_ouverte`, `aucun_pv`, `renvoi`, `fiche_validee`, `semestre`) et ses paramètres, pour que l'écran
        l'affiche dans la langue du compte."""
        reunions = [r for r in self.reunions_du_plan(plan) if r.etat != "annulee"]
        if any(r.etat == "convoquee" for r in reunions):
            return {"code": "reunion_ouverte"}
        clos = [r for r in reunions if r.etat == "pv_clos"]
        if not clos:
            return {"code": "aucun_pv"}
        if any(self.raison_perime(plan, r) is None for r in clos):
            return None
        # Aucun PV ne vaut : la raison donnée est celle du dernier PV clos.
        dernier = max(clos, key=lambda r: (_utc(r.pv_clos_le) if r.pv_clos_le else datetime.min.replace(tzinfo=UTC), r.id))
        return self.raison_perime(plan, dernier)

    def blocage(self, plan: PlanOrsec) -> str | None:
        """Ce qui empêche la soumission du plan du côté de la commission, en clair (message du refus), ou rien."""
        raison = self.raison_blocage(plan)
        return texte_blocage(raison) if raison else None

    # ------------------------------------------------------------------ destinataires

    def directeurs(self, plan: PlanOrsec) -> list[User]:
        """Directeurs désignés des modules du territoire pour le semestre du plan."""
        if self.redaction.futur(plan):
            return list(self.redaction._directeurs_designes(plan.territoire_id, plan.periode_id).values())
        return self.redaction.users.active({RoleCode.DIRECTEUR_MODULE}, territoire_ids={plan.territoire_id})

    def secretariat(self, plan: PlanOrsec) -> str:
        """Secrétariat de la commission : la Protection civile (art. 8), c'est-à-dire le directeur du module 1."""
        fiche = next((f for f in plan.fiches if f.module.numero == 1), None)
        directeur = None
        if fiche is not None:
            directeur = next((u for u in self.directeurs(plan) if self.redaction.est_pcf_du_module(u, fiche)), None)
        return f"Protection civile (module 1) — {directeur.nom_complet}" if directeur else "Protection civile (module 1)"

    # ------------------------------------------------------------------ 1. convocation (secrétaire général)

    def _date_valide(self, date_reunion: datetime) -> datetime:
        if date_reunion.tzinfo is None:
            # Heure saisie sans fuseau : heure d'Algérie.
            date_reunion = date_reunion.replace(tzinfo=horloge.ALGERIE)
        date_reunion = date_reunion.astimezone(UTC)
        aujourdhui = horloge.aujourdhui(self.db)
        if horloge.date_de(date_reunion) < aujourdhui:
            raise BusinessRuleError("La date de la réunion ne peut pas être dans le passé.")
        # Comparée à l'horloge de la commission, comme la date passée ci-dessus : avec le jour simulé de la
        # démonstration avancé d'un an, l'heure réelle refuserait toute convocation.
        if date_reunion > self.maintenant() + DELAI_MAX:
            raise BusinessRuleError("La date de la réunion est à plus d'un an : vérifiez-la.")
        return date_reunion

    def absents(self, reunion: ReunionCommission) -> list[FichePlan]:
        """Modules du plan qui n'ont pas pointé leur présence (tous doivent être présents pour clore le PV)."""
        return [f for f, c in self.lignes(reunion) if c is None or c.present_le is None]

    def convoquer(self, sg: User, plan_id: int, date_reunion: datetime, lieu: str, points: Iterable[str],
                  precision: str | None = None) -> ReunionCommission:
        plan = self._plan(sg, plan_id)
        self._exiger_sg(sg, plan, "convoque la commission")
        if plan.etat != "en_redaction":
            raise ConflictError(verrou.message(plan))
        lieu = _texte(lieu, "Lieu de la réunion", LIEU_MIN, LIEU_MAX)
        codes, precision, texte_odj = ordre_du_jour(points, precision)
        date_reunion = self._date_valide(date_reunion)
        ouverte = self.db.scalar(select(ReunionCommission).where(
            ReunionCommission.plan_id == plan.id, ReunionCommission.etat == "convoquee").limit(1))
        if ouverte is not None:
            raise ConflictError("Une réunion de la commission est déjà convoquée pour ce plan : clôturez son procès-verbal ou annulez-la.")
        directeurs = self.directeurs(plan)
        with atomic(self.db):
            reunion = ReunionCommission(plan_id=plan.id, convoquee_par_id=sg.id, date_reunion=date_reunion, lieu=lieu,
                                        ordre_du_jour=texte_odj, points_odj=codes, precision_odj=precision,
                                        periode_id=plan.periode_id)
            self.db.add(reunion)
            self.db.flush()
            # Une convocation par module du plan ; sans directeur si le module n'en a pas de désigné.
            sans_directeur = []
            for fiche in sorted(plan.fiches, key=lambda f: f.module.numero):
                directeur = next((u for u in directeurs if self.redaction.est_pcf_du_module(u, fiche)), None)
                if directeur is None:
                    sans_directeur.append(fiche.module.numero)
                self.db.add(ConvocationCommission(reunion_id=reunion.id, module_id=fiche.module_id,
                                                  directeur_id=directeur.id if directeur else None))
            self.db.flush()
            notifier(
                self.db, directeurs, Evenement.COMMISSION_CONVOQUEE,
                f"{sg.nom_complet}, secrétaire général ({plan.territoire.nom}), convoque la commission du plan ORSEC "
                f"(version {plan.version}) le {_quand(date_reunion)}, lieu : {lieu}. Ordre du jour : {texte_odj} "
                f"Ouvrez la convocation pour en accuser réception ; pointez votre présence (« Je suis présent ») à "
                f"partir du {_quand(date_reunion - POINTAGE_AVANT)}.",
                "reunion_commission", reunion.id,
            )
            journaliser(self.db, sg, "COMMISSION_CONVOQUEE", "reunion_commission", reunion.id, plan_id=plan.id,
                        version=plan.version, date=date_reunion.isoformat(), lieu=lieu, points=codes,
                        modules_sans_directeur=sans_directeur)
        self.db.refresh(reunion)
        return reunion

    def annuler(self, sg: User, plan_id: int, reunion_id: int, motif: str | None) -> ReunionCommission:
        reunion = self.reunion(sg, plan_id, reunion_id)
        plan = reunion.plan
        self._exiger_sg(sg, plan, "annule une réunion de la commission")
        self._exiger_ouverte(reunion)
        texte = _texte(exiger_motif(motif), "Motif de l'annulation", 5, MOTIF_MAX)
        with atomic(self.db):
            self._verrouiller(reunion)
            reunion.etat = "annulee"
            reunion.motif_annulation = texte
            notifier(self.db, self.directeurs(plan), Evenement.COMMISSION_ANNULEE,
                     f"Réunion de la commission du plan ORSEC (version {plan.version}, {plan.territoire.nom}) annulée : {texte}",
                     "reunion_commission", reunion.id)
            journaliser(self.db, sg, "COMMISSION_ANNULEE", "reunion_commission", reunion.id, plan_id=plan.id, motif=texte)
        self.db.refresh(reunion)
        return reunion

    def reconvoquer(self, sg: User, plan_id: int, reunion_id: int, date_reunion: datetime,
                    lieu: str | None = None) -> ReunionCommission:
        """Modules absents : la réunion est annulée (motif : la liste des absents) et la commission est convoquée à
        nouveau, même ordre du jour, à la nouvelle date (et au même lieu sauf autre choix)."""
        reunion = self.reunion(sg, plan_id, reunion_id)
        plan = reunion.plan
        self._exiger_sg(sg, plan, "reconvoque la commission")
        self._exiger_ouverte(reunion)
        manquants = self.absents(reunion)
        if not manquants:
            raise ConflictError("Tous les modules sont présents : clôturez le procès-verbal.")
        self._date_valide(date_reunion)
        nouveau_lieu = _texte(lieu, "Lieu de la réunion", LIEU_MIN, LIEU_MAX) if lieu else reunion.lieu
        points, precision = list(reunion.points_odj or []), reunion.precision_odj
        ordre_du_jour(points, precision)
        motif = ("Reconvoquée : modules absents "
                 + ", ".join(str(f.module.numero) for f in manquants) + ".")[:MOTIF_MAX]
        self.annuler(sg, plan_id, reunion_id, motif)
        return self.convoquer(sg, plan_id, date_reunion, nouveau_lieu, points, precision)

    # ------------------------------------------------------------------ 1 bis. accusé de lecture (directeur)

    def accuser_lecture(self, user: User, plan_id: int, reunion_id: int) -> ReunionCommission:
        """Le directeur a ouvert la convocation de son module (« J'ai pris connaissance ») ; sans effet la deuxième fois."""
        reunion = self.reunion(user, plan_id, reunion_id)
        plan = reunion.plan
        fiche = self._exiger_directeur(user, plan, "accuse réception de la convocation de son module")
        self._exiger_ouverte(reunion)
        with atomic(self.db):
            self._verrouiller(reunion)
            convocation = self._convocation(reunion, fiche)
            if convocation.lue_le is None:
                convocation.lue_le = self.maintenant()
                convocation.directeur_id = user.id
                journaliser(self.db, user, "COMMISSION_CONVOCATION_LUE", "reunion_commission", reunion.id,
                            plan_id=plan.id, module=fiche.module.numero)
        self.db.expire(reunion, ["convocations"])
        self.db.refresh(reunion)
        return reunion

    # ------------------------------------------------------------------ 2. pointage (directeur)

    def pointer(self, user: User, plan_id: int, reunion_id: int) -> ReunionCommission:
        """« Je suis présent » : de 30 minutes avant l'heure de la réunion jusqu'à la clôture ; vaut aussi accusé de
        lecture ; sans effet la deuxième fois."""
        reunion = self.reunion(user, plan_id, reunion_id)
        plan = reunion.plan
        fiche = self._exiger_directeur(user, plan, "pointe la présence de son module")
        self._exiger_ouverte(reunion)
        if not self.pointage_ouvert(reunion):
            raise BusinessRuleError(
                f"Le pointage ouvre 30 minutes avant la réunion, le {_quand(self.pointage_ouvert_le(reunion))}."
            )
        with atomic(self.db):
            self._verrouiller(reunion)
            convocation = self._convocation(reunion, fiche)
            if convocation.present_le is None:
                instant = self.maintenant()
                convocation.present_le = instant
                convocation.lue_le = convocation.lue_le or instant
                convocation.directeur_id = user.id
                journaliser(self.db, user, "COMMISSION_PRESENCE", "reunion_commission", reunion.id,
                            plan_id=plan.id, module=fiche.module.numero)
        self.db.expire(reunion, ["convocations"])
        self.db.refresh(reunion)
        return reunion

    def pointer_pour(self, secretaire: User, plan_id: int, reunion_id: int, fiche_id: int) -> ReunionCommission:
        """Le secrétariat (module 1) tient les présences : il pointe un module dont le directeur est dans la salle
        sans passer par l'application. Mêmes règles que « Je suis présent » (fenêtre de pointage, réunion ouverte,
        sans effet la deuxième fois) ; seul un module dont le directeur a été convoqué peut être pointé."""
        reunion = self.reunion(secretaire, plan_id, reunion_id)
        plan = reunion.plan
        self._exiger_secretaire(secretaire, plan, "pointe la présence des autres modules")
        self._exiger_ouverte(reunion)
        if not self.pointage_ouvert(reunion):
            raise BusinessRuleError(
                f"Le pointage ouvre 30 minutes avant la réunion, le {_quand(self.pointage_ouvert_le(reunion))}."
            )
        fiche = next((f for f in plan.fiches if f.id == fiche_id), None)
        if fiche is None:
            raise BusinessRuleError("Module inconnu : choisissez-le dans la liste des modules convoqués.")
        with atomic(self.db):
            self._verrouiller(reunion)
            convocation = self._convocation(reunion, fiche)
            if convocation.directeur_id is None:
                raise BusinessRuleError(
                    f"Module {fiche.module.numero} : aucun directeur désigné n'a été convoqué, il ne peut pas être pointé."
                )
            if convocation.present_le is None:
                instant = self.maintenant()
                convocation.present_le = instant
                convocation.lue_le = convocation.lue_le or instant
                journaliser(self.db, secretaire, "COMMISSION_PRESENCE", "reunion_commission", reunion.id,
                            plan_id=plan.id, module=fiche.module.numero, par_secretariat=True)
        self.db.expire(reunion, ["convocations"])
        self.db.refresh(reunion)
        return reunion

    # ------------------------------------------------------------------ 3. remarques (directeur d'un module présent)

    def remarquer(self, user: User, plan_id: int, reunion_id: int, texte: str | None,
                  fiche_id: int | None = None) -> ReunionCommission:
        reunion = self.reunion(user, plan_id, reunion_id)
        plan = reunion.plan
        fiche = self._exiger_directeur(user, plan, "dépose les remarques de son module")
        self._exiger_ouverte(reunion)
        contenu = _texte(texte, "Remarque", REMARQUE_MIN, REMARQUE_MAX)
        cible = None
        if fiche_id is not None:
            cible = next((f for f in plan.fiches if f.id == fiche_id), None)
            if cible is None:
                raise BusinessRuleError("Fiche inconnue : choisissez-la dans la liste des fiches du plan.")
        with atomic(self.db):
            self._verrouiller(reunion)
            if self._convocation(reunion, fiche).present_le is None:
                raise BusinessRuleError(
                    "Pointez d'abord la présence de votre module (« Je suis présent ») : seuls les modules présents "
                    "déposent des remarques."
                )
            remarque = RemarqueCommission(reunion_id=reunion.id, module_id=fiche.module_id, auteur_id=user.id,
                                          fiche_id=cible.id if cible else None, texte=contenu,
                                          creee_le=self.maintenant())
            self.db.add(remarque)
            self.db.flush()
            journaliser(self.db, user, "COMMISSION_REMARQUE", "reunion_commission", reunion.id, plan_id=plan.id,
                        module=fiche.module.numero, remarque_id=remarque.id,
                        fiche_module=cible.module.numero if cible else None)
        self.db.expire(reunion, ["remarques"])
        self.db.refresh(reunion)
        return reunion

    def retirer_remarque(self, user: User, plan_id: int, reunion_id: int, remarque_id: int) -> ReunionCommission:
        reunion = self.reunion(user, plan_id, reunion_id)
        plan = reunion.plan
        fiche = self._exiger_directeur(user, plan, "retire une remarque de son module")
        self._exiger_ouverte(reunion)
        with atomic(self.db):
            self._verrouiller(reunion)
            remarque = self.db.get(RemarqueCommission, remarque_id, populate_existing=True)
            if remarque is None or remarque.reunion_id != reunion.id:
                raise NotFoundError("Remarque introuvable.")
            if remarque.module_id != fiche.module_id:
                raise PermissionDeniedError("Seul le directeur du module qui a déposé la remarque la retire.")
            self.db.delete(remarque)
            self.db.flush()
            journaliser(self.db, user, "COMMISSION_REMARQUE_RETIREE", "reunion_commission", reunion.id,
                        plan_id=plan.id, module=fiche.module.numero, remarque_id=remarque_id)
        self.db.expire(reunion, ["remarques"])
        self.db.refresh(reunion)
        return reunion

    # ------------------------------------------------------------------ 4. procès-verbal (secrétariat, puis SG)

    def rediger_pv(self, secretaire: User, plan_id: int, reunion_id: int, texte: str | None) -> ReunionCommission:
        """Brouillon du texte du PV, rédigé par le secrétariat (module 1, art. 8), modifiable jusqu'à la clôture ;
        le SG le relit et peut le corriger en le clôturant (`cloturer`)."""
        reunion = self.reunion(secretaire, plan_id, reunion_id)
        plan = reunion.plan
        self._exiger_secretaire(secretaire, plan, "rédige le brouillon du procès-verbal")
        self._exiger_ouverte(reunion)
        contenu = (texte or "").strip()
        if len(contenu) > TEXTE_PV_MAX:
            raise BusinessRuleError(f"Texte du procès-verbal : {TEXTE_PV_MAX} caractères au plus.")
        with atomic(self.db):
            self._verrouiller(reunion)
            reunion.texte_pv = contenu or None
            journaliser(self.db, secretaire, "COMMISSION_PV_REDIGE", "reunion_commission", reunion.id, plan_id=plan.id,
                        caracteres=len(contenu))
        self.db.refresh(reunion)
        return reunion

    def contenu_pv(self, reunion: ReunionCommission, clos_par: User | None = None, clos_le: datetime | None = None) -> dict:
        """Contenu du PV : figé à la clôture, calculé à la volée tant que la réunion est ouverte."""
        if reunion.etat == "pv_clos" and reunion.pv:
            return reunion.pv
        plan = reunion.plan

        def module(f: FichePlan) -> dict:
            return {"module_id": f.module_id, "module_numero": f.module.numero, "module_nom": f.module.nom,
                    "module_nom_arabe": f.module.nom_arabe}

        presents, absents = [], []
        for fiche, convocation in self.lignes(reunion):
            directeur = convocation.directeur.nom_complet if convocation and convocation.directeur else None
            if convocation is not None and convocation.present_le is not None:
                presents.append({**module(fiche), "directeur": directeur, "present_le": _iso(convocation.present_le)})
            else:
                absents.append({**module(fiche), "directeur": directeur,
                                "convocation_lue": convocation is not None and convocation.lue_le is not None})
        remarques = sorted(reunion.remarques, key=lambda r: (r.module.numero, r.id))
        return {
            "numero": self.numero(reunion),
            "plan_id": plan.id, "plan_reference": plan.reference, "plan": plan.libelle, "version": plan.version,
            "president": f"{reunion.convoquee_par.nom_complet}, secrétaire général",
            "secretariat": self.secretariat(plan),
            "convoquee_le": _iso(reunion.convoquee_le), "date_reunion": _iso(reunion.date_reunion),
            "lieu": reunion.lieu, "ordre_du_jour": reunion.ordre_du_jour,
            "points_odj": list(reunion.points_odj or []), "precision_odj": reunion.precision_odj,
            "presents": presents,
            "absents": absents,
            "remarques": [{
                "id": r.id, "module_id": r.module_id, "module_numero": r.module.numero, "module_nom": r.module.nom,
                "module_nom_arabe": r.module.nom_arabe, "auteur": r.auteur.nom_complet, "texte": r.texte,
                "fiche_id": r.fiche_id, "fiche_module_numero": r.fiche.module.numero if r.fiche else None,
                "creee_le": _iso(r.creee_le),
            } for r in remarques],
            "texte": reunion.texte_pv,
            "clos_par": clos_par.nom_complet if clos_par else None, "clos_le": _iso(clos_le),
            "base_legale": BASE_LEGALE,
        }

    def cloturer(self, sg: User, plan_id: int, reunion_id: int, texte_pv: str | None = None) -> ReunionCommission:
        """Clôture du PV par le SG, à partir de l'heure de la réunion, avec le texte du PV (`texte_pv`, ou à défaut le
        brouillon enregistré). Le PV figé reprend tout ce qui a été écrit dans la réunion avant la clôture."""
        reunion = self.reunion(sg, plan_id, reunion_id)
        plan = reunion.plan
        self._exiger_sg(sg, plan, "clôt le procès-verbal de la commission")
        self._exiger_ouverte(reunion)
        if not self.date_atteinte(reunion):
            raise BusinessRuleError(
                f"La réunion n'a pas encore eu lieu (prévue le {_quand(reunion.date_reunion)}) : le procès-verbal se "
                f"clôt à partir de l'heure de la réunion."
            )
        quoi = "Texte du procès-verbal"
        nouveau = _texte(texte_pv, quoi, TEXTE_PV_MIN, TEXTE_PV_MAX) if texte_pv is not None else None
        if nouveau is None:
            _texte(reunion.texte_pv, quoi, TEXTE_PV_MIN, TEXTE_PV_MAX)
        # Deux instants : `pv_clos_le`, l'heure réelle, comparée à celles des validations de fiches et du renvoi par
        # l'autorité, elles aussi réelles (`pv_perime`) ; dans le PV, l'heure de la commission (jour simulé en
        # démonstration), jamais avant l'heure de la réunion, pour qu'un PV ne soit pas clos avant sa réunion.
        maintenant = _now()
        clos_le_pv = max(self.maintenant(), _utc(reunion.date_reunion))
        with atomic(self.db):
            # Verrou et changement d'état d'abord : une lecture, un pointage, une remarque ou un brouillon écrits en
            # même temps passent avant (relus ci-dessous, ils figurent au PV) ou après (refusés, la réunion n'étant
            # plus convoquée).
            self._verrouiller(reunion, "pv_clos")
            self._relire(reunion)
            # Présences relues après le verrou (un pointage arrivé entre-temps compte).
            manquants = self.absents(reunion)
            if manquants:
                raise BusinessRuleError(
                    "Tous les modules doivent être présents pour clore le procès-verbal. Absents : "
                    + ", ".join(f"module {f.module.numero}" for f in manquants)
                    + ". Attendez leur pointage ou reconvoquez la commission."
                )
            if nouveau is not None:
                reunion.texte_pv = nouveau
            else:
                # Brouillon relu après le verrou : il a pu être effacé entre-temps (transaction annulée).
                _texte(reunion.texte_pv, quoi, TEXTE_PV_MIN, TEXTE_PV_MAX)
            pv = self.contenu_pv(reunion, sg, clos_le_pv)
            reunion.pv = pv
            reunion.etat = "pv_clos"
            reunion.pv_clos_le = maintenant
            reunion.pv_clos_par_id = sg.id
            notifier(self.db, self.directeurs(plan), Evenement.COMMISSION_PV_CLOS,
                     f"Procès-verbal de la commission du plan ORSEC (version {plan.version}, {plan.territoire.nom}) clos par "
                     f"le secrétaire général : {len(pv['presents'])} module(s) présent(s), {len(pv['absents'])} absent(s), "
                     f"{len(pv['remarques'])} remarque(s).", "reunion_commission", reunion.id)
            journaliser(self.db, sg, "COMMISSION_PV_CLOS", "reunion_commission", reunion.id, plan_id=plan.id,
                        presents=[m["module_numero"] for m in pv["presents"]],
                        absents=[m["module_numero"] for m in pv["absents"]], remarques=len(pv["remarques"]))
        self.db.refresh(reunion)
        return reunion
