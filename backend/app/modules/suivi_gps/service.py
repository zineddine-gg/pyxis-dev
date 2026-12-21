"""Suite, tâche 13 : suivi en direct des PCO, des PCF et des agents pendant un plan déclenché.

Tout ce qui suit est un choix de l'application (aucun texte ne règle ce suivi ; loi 25-11 sur la protection des
données personnelles) :

- en service : plan déclenché ET compte engagé sur ce plan :
  - PCF (directeur du module) : son module est mobilisé sur le plan (engagé ou en attente : le PCF tient le poste fixe
    dès la mobilisation) ;
  - PCO (responsable du module) : son module est mobilisé ET engagé sur le terrain (L1) ;
  - agent : il a confirmé sa participation au plan (appel, RG-O11) et son module est engagé ;
  - toujours sur un territoire concerné par le plan (mêmes règles que les points de situation) ; jamais un citoyen ;
- position : GPS de l'appareil seulement avec l'accord du compte (accord des postes de commandement, L4, révocable) ;
  sans accord, seulement un point choisi sur la carte ; mêmes contrôles que les postes (Algérie, distance au territoire
  du plan, précision) ;
- visibilité (contrôlée ici) : le PCF voit les agents de son module sur son territoire (et, pour choisir les agents
  d'un renfort, les plus proches du lieu, d'après les plans réels seulement) ; le PCO voit les agents de son
  module sur sa commune (ceux qu'il dirige) et, décision de l'utilisateur du 14/12, les agents de son module venus d'une
  autre commune en renfort sur une intervention qu'il dirige, seulement tant que ce renfort dure (intervention active,
  agent pas encore libéré) ; l'autorité du plan et son représentant voient les PCO et les PCF ; chacun
  voit aussi sa propre position ; un plan d'exercice n'est jamais mêlé à un plan réel (une position appartient à un
  plan et porte son marqueur d'exercice) ;
- agents proches (renforts) : décision de l'utilisateur du 14/12, une position de plus de 30 minutes ne sert pas au
  calcul de la distance (l'agent reste dans la liste, sans distance) ;
- conservation : 30 jours après la levée, puis suppression par une tâche périodique ; l'autorité (ou son représentant)
  peut télécharger les traces en CSV ou GPX tant qu'elles existent ; décision de l'utilisateur du 14/12, le wali (ou
  son représentant) peut aussi télécharger celles d'un plan communal rattaché à son plan de wilaya : c'est journalisé
  et le P/APC de la commune est prévenu ; le rapport de levée ne garde qu'un résumé par
  module.
Chaque action est journalisée : début du suivi d'un compte sur un plan, téléchargement, suppression.
"""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime, timedelta
from xml.sax.saxutils import escape, quoteattr

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.csv_sur import cellule
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, DomainError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.hors_ligne.service import HEURE_LOCALE
from app.modules.journal.service import journaliser
from app.modules.plans.engagement import mobilisation_active
from app.modules.plans.models import Participation, Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.plans.repository import PlanRepository
from app.modules.postes_commandement.service import PosteCommandementService
from app.modules.risques.occupation import occupations
from app.modules.risques.service import distance_km
from app.modules.suivi_gps.models import AGENT, CONSERVATION_JOURS, PCF, PCO, PositionSuivi
from app.modules.territoires.scope import territoires_concernes, territoires_couverts

POSITIONS_MAX = 120
# Une position datée à moins de 10 s d'une position déjà reçue du même compte sur le même plan est ignorée (renvoi
# d'une file d'attente, double envoi) ; une position datée de plus de 24 h ou dans le futur est refusée.
ECART_MIN_SECONDES = 10
ANCIENNETE_MAX = timedelta(hours=24)
AVANCE_MAX = timedelta(minutes=2)
RAFRAICHISSEMENT_SECONDES = 15
# Décision de l'utilisateur du 14/12 : au-delà, une position ne sert plus à proposer les agents les plus proches.
POSITION_RECENTE = timedelta(minutes=30)

_FONCTIONS = {RoleCode.RESPONSABLE_MODULE: PCO, RoleCode.DIRECTEUR_MODULE: PCF, RoleCode.AGENT_MODULE: AGENT}


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def fonction_suivie(user: User) -> str | None:
    """pco, pcf ou agent ; None pour un compte qui n'est jamais suivi (citoyen, autorité, administrateur…)."""
    return _FONCTIONS.get(user.role_code)


class SuiviService:
    def __init__(self, db: Session):
        self.db = db
        self.plans = PlanRepository(db)
        self.points = PointSituationService(db)
        self.postes = PosteCommandementService(db)

    # ------------------------------------------------------------------ en service

    def _participe(self, user: User, plan: Plan) -> bool:
        return self.db.scalar(
            select(Participation.id).where(
                Participation.plan_id == plan.id, Participation.agent_id == user.id, Participation.etat == "confirme"
            ).limit(1)
        ) is not None

    def en_service_sur(self, user: User, plan: Plan) -> bool:
        fonction = fonction_suivie(user)
        if fonction is None or user.module_id is None or not plan.actif or not user.actif:
            return False
        if user.territoire_id not in self.points._territoires_module(plan):
            return False
        mm = mobilisation_active(plan, user.module_id)
        if mm is None:
            return False
        if fonction == PCF:
            return True
        if fonction == PCO:
            return mm.engage
        return mm.engage and self._participe(user, plan)

    def services(self, user: User) -> list[Plan]:
        """Plans déclenchés sur lesquels ce compte est en service (du plus récent au plus ancien)."""
        if fonction_suivie(user) is None or user.territoire is None:
            return []
        return [p for p in self.plans.actives(territoires_concernes(self.db, user)) if self.en_service_sur(user, p)]

    def etat(self, user: User) -> dict:
        plans = self.services(user)
        derniere = None
        if plans:
            derniere = self.db.scalar(
                select(func.max(PositionSuivi.releve_le)).where(
                    PositionSuivi.compte_id == user.id, PositionSuivi.plan_id.in_([p.id for p in plans])
                )
            )
        return {
            "suivi_possible": fonction_suivie(user) is not None,
            "en_service": bool(plans),
            "plans": plans,
            "accord": self.postes.accord_actif(user) is not None,
            "derniere_position_le": _aware(derniere),
        }

    # ------------------------------------------------------------------ envoi des positions

    def _releve_le(self, valeur: datetime | None, plan: Plan, maintenant: datetime) -> datetime:
        quand = _aware(valeur) or maintenant
        if quand > maintenant + AVANCE_MAX:
            raise BusinessRuleError("Position datée dans le futur : vérifiez l'heure de l'appareil.")
        if quand < maintenant - ANCIENNETE_MAX or quand < _aware(plan.declenche_le) - AVANCE_MAX:
            raise BusinessRuleError("Position trop ancienne : elle date d'avant le service sur ce plan.")
        return quand

    def envoyer(self, user: User, positions: list[dict]) -> dict:
        """Positions de l'appareil (une, ou la file d'attente gardée hors ligne). Chaque position est enregistrée pour
        chaque plan où le compte est en service. Une position refusée (hors d'Algérie, trop loin, GPS sans accord…)
        n'empêche pas les autres ; si toutes sont refusées, la première erreur est renvoyée."""
        fonction = fonction_suivie(user)
        if fonction is None:
            raise PermissionDeniedError("Le suivi en direct concerne les PCO, les PCF et les agents des modules.")
        if not positions:
            raise BusinessRuleError("Aucune position à enregistrer.")
        if len(positions) > POSITIONS_MAX:
            raise BusinessRuleError(f"{POSITIONS_MAX} positions au plus par envoi.")
        plans = self.services(user)
        if not plans:
            raise ConflictError("Vous n'êtes pas en service sur un plan déclenché : votre position n'est pas suivie.")
        maintenant = _now()
        enregistrees = ignorees = 0
        refus: list[DomainError] = []
        with atomic(self.db):
            for plan in plans:
                deja = [_aware(d) for d in self.db.scalars(
                    select(PositionSuivi.releve_le).where(
                        PositionSuivi.plan_id == plan.id, PositionSuivi.compte_id == user.id
                    )
                )]
                premiere = not deja
                for brute in sorted(positions, key=lambda p: _aware(p.get("releve_le")) or maintenant):
                    try:
                        pos = self.postes._position(user, plan.territoire, brute)
                        quand = self._releve_le(brute.get("releve_le"), plan, maintenant)
                    except DomainError as exc:
                        refus.append(exc)
                        continue
                    if any(abs((quand - d).total_seconds()) < ECART_MIN_SECONDES for d in deja):
                        ignorees += 1
                        continue
                    self.db.add(PositionSuivi(
                        plan_id=plan.id, compte_id=user.id, fonction=fonction, module_id=user.module_id,
                        latitude=pos["latitude"], longitude=pos["longitude"], source=pos["source"],
                        precision_m=pos["precision_m"], releve_le=quand, recu_le=maintenant,
                        exercice=bool(plan.exercice),
                    ))
                    deja.append(quand)
                    enregistrees += 1
                    if premiere:
                        premiere = False
                        journaliser(
                            self.db, user, "SUIVI_DEBUT", "plan", plan.id, fonction=fonction,
                            module=user.module.numero if user.module else None, exercice=plan.exercice or None,
                        )
            if enregistrees == 0 and refus:
                raise refus[0]
        return {"enregistrees": enregistrees, "ignorees": ignorees, "refusees": len(refus),
                "plans": [p.id for p in plans]}

    # ------------------------------------------------------------------ lecture (carte du plan)

    def agents_en_renfort(self, pco: User) -> set[int]:
        """Décision de l'utilisateur du 14/12 : agents de son module (venus d'une autre commune) affectés à une
        intervention active que ce PCO dirige parce qu'elle répond à un renfort accepté ; un agent libéré (« terminé »)
        ou une intervention close sortent de la liste."""
        from app.modules.interventions.models import ACTIVES, AffectationAgent, DemandeAppui, Intervention

        return set(self.db.scalars(
            select(AffectationAgent.agent_id)
            .join(Intervention, Intervention.id == AffectationAgent.intervention_id)
            .join(DemandeAppui, DemandeAppui.intervention_renfort_id == Intervention.id)
            .where(
                Intervention.responsable_id == pco.id, Intervention.module_id == pco.module_id,
                Intervention.etat.in_(ACTIVES), AffectationAgent.etat != "termine", DemandeAppui.etat == "acceptee",
            )
        ))

    def _portee(self, user: User, plan: Plan) -> tuple[str, set[str], int | None, set[int] | None]:
        """(portée, fonctions visibles, module visible, territoires des agents visibles) ; 403 sinon."""
        if self.points._est_autorite(user, plan):
            return "autorite", {PCO, PCF}, None, None
        if (
            user.role_code in (RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE)
            and user.module_id is not None
            and user.territoire_id in self.points._territoires_module(plan)
            and self.points._mobilise(plan, user.module_id, actif_seulement=False)
        ):
            if user.role_code == RoleCode.DIRECTEUR_MODULE:
                return "pcf", {AGENT}, user.module_id, territoires_couverts(self.db, user)
            return "pco", {AGENT}, user.module_id, {user.territoire_id}
        raise PermissionDeniedError(
            "Le suivi en direct de ce plan est réservé à l'autorité et aux PCF et PCO des modules mobilisés."
        )

    def _dernieres(self, plan: Plan) -> list[PositionSuivi]:
        """Dernière position de chaque compte sur ce plan (jamais celles d'un autre plan, exercice ou réel)."""
        ids = select(func.max(PositionSuivi.id)).where(
            PositionSuivi.plan_id == plan.id, PositionSuivi.exercice.is_(bool(plan.exercice))
        ).group_by(PositionSuivi.compte_id)
        return list(self.db.scalars(select(PositionSuivi).where(PositionSuivi.id.in_(ids))))

    def lire(self, plan_id: int, user: User) -> dict:
        plan = self.points._plan_lisible(plan_id, user)
        portee, fonctions, module_id, territoires = self._portee(user, plan)
        renfort = self.agents_en_renfort(user) if portee == "pco" else set()
        visibles = []
        for p in self._dernieres(plan):
            if p.compte_id == user.id:
                visibles.append(p)
                continue
            if p.compte_id in renfort and p.fonction == AGENT and p.module_id == module_id:
                visibles.append(p)
                continue
            if p.fonction not in fonctions:
                continue
            if module_id is not None and p.module_id != module_id:
                continue
            if territoires is not None and p.compte.territoire_id not in territoires:
                continue
            visibles.append(p)
        visibles.sort(key=lambda p: ((p.module.numero if p.module else 99), p.fonction, p.compte.nom_complet))
        return {
            "plan": plan, "portee": portee, "positions": visibles,
            "peut_telecharger": self._peut_telecharger(user, plan)[0] and plan.traces_suivi_supprimees_le is None,
            "traces_supprimees_le": _aware(plan.traces_suivi_supprimees_le),
            "rafraichissement_secondes": RAFRAICHISSEMENT_SECONDES, "lu_le": _now(),
        }

    # ------------------------------------------------------------------ agents les plus proches (renforts)

    def agents_proches(self, user: User, latitude: float, longitude: float) -> list[dict]:
        """Le PCF, quand il choisit les agents d'un renfort ou d'une demande interne : les agents de son module sur son
        territoire, du plus proche au plus loin du lieu, d'après leur dernière position sur un plan RÉEL déclenché (les
        interventions ne portent pas de marqueur d'exercice : une position d'exercice ne sert jamais ici) ; sans
        position, ou avec une position de plus de 30 minutes (décision de l'utilisateur du 14/12), à la fin, sans
        distance (la position trop ancienne reste affichée avec son heure)."""
        if user.role_code != RoleCode.DIRECTEUR_MODULE or user.module_id is None:
            raise PermissionDeniedError("Seul le PCF du module choisit les agents d'un renfort.")
        from app.modules.auth.repository import UserRepository

        agents = UserRepository(self.db).active(
            {RoleCode.AGENT_MODULE}, {user.module_id}, territoires_couverts(self.db, user)
        )
        ids = select(func.max(PositionSuivi.id)).join(Plan, Plan.id == PositionSuivi.plan_id).where(
            PositionSuivi.compte_id.in_([a.id for a in agents]), PositionSuivi.fonction == AGENT,
            PositionSuivi.exercice.is_(False), Plan.exercice.is_(False), Plan.etat == "declenche",
        ).group_by(PositionSuivi.compte_id)
        dernieres = {p.compte_id: p for p in self.db.scalars(select(PositionSuivi).where(PositionSuivi.id.in_(ids)))}
        occupes, occupes_reel = occupations(self.db, {a.id for a in agents})
        limite = _now() - POSITION_RECENTE
        lignes = []
        for agent in agents:
            pos = dernieres.get(agent.id)
            recente = pos is not None and _aware(pos.releve_le) >= limite
            lignes.append({
                "agent": agent, "occupe": agent.id in occupes, "occupe_reel": agent.id in occupes_reel, "position": pos, "position_recente": recente,
                "distance_km": round(distance_km(latitude, longitude, pos.latitude, pos.longitude), 2)
                if recente else None,
            })
        lignes.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 0, x["agent"].nom_complet))
        return lignes

    # ------------------------------------------------------------------ traces (CSV, GPX) pour l'autorité

    def _wali_du_plan_rattache(self, user: User, plan: Plan) -> bool:
        """Décision de l'utilisateur du 14/12 : le plan est un plan communal rattaché (`plan_englobant_id`, même type
        et même nature) à un plan de wilaya dont ce compte est l'autorité (le wali) ou son représentant. Vrai aussi
        après la levée, tant que les traces existent."""
        from app.modules.plans.destinataires import conduit_crise

        parent = plan.plan_englobant
        if parent is None or parent.type_code != plan.type_code or bool(parent.exercice) != bool(plan.exercice):
            return False
        if conduit_crise(user, plan.territoire, self.db):
            return False
        return conduit_crise(user, parent.territoire, self.db)

    def _prevenir_apc(self, plan: Plan, user: User, format_: str) -> None:
        """Le P/APC (et son représentant en cours) apprend que le wali a téléchargé les traces de son plan."""
        from app.modules.journal.fonctions import fonction
        from app.modules.notifications.service import Evenement, notifier
        from app.modules.plans.destinataires import autorites_crise

        notifier(
            self.db, [u for u in autorites_crise(self.db, plan.territoire) if u.id != user.id],
            Evenement.TRACES_SUIVI_TELECHARGEES,
            f"{user.nom_complet} ({fonction(user)}) a téléchargé les traces du suivi en direct de votre plan "
            f"{plan.reference} ({format_.upper()}), au titre du plan de wilaya qui l'englobe.",
            "plan", plan.id, exercice=plan.exercice,
        )

    def _peut_telecharger(self, user: User, plan: Plan) -> tuple[bool, bool]:
        """(peut télécharger, au titre du plan de wilaya qui englobe ce plan). L'autorité du plan ou son représentant ;
        décision de l'utilisateur du 14/12 : aussi le wali (ou son représentant) pour un plan communal rattaché à son
        plan de wilaya. Un niveau supérieur qui lit la carte sans ce rattachement ne télécharge pas."""
        from app.modules.plans.destinataires import conduit_crise

        if conduit_crise(user, plan.territoire, self.db):
            return True, False
        if self._wali_du_plan_rattache(user, plan):
            return True, True
        return False, False

    def _traces(self, plan_id: int, user: User) -> tuple[Plan, list[PositionSuivi], bool]:
        """(plan, positions, par le wali d'un plan rattaché)."""
        plan = self.points._plan_lisible(plan_id, user)
        permis, par_wali = self._peut_telecharger(user, plan)
        if not permis:
            raise PermissionDeniedError(
                "Les traces du suivi sont réservées à l'autorité du plan et à son représentant (et au wali pour un "
                "plan communal rattaché à son plan de wilaya)."
            )
        if plan.traces_suivi_supprimees_le is not None:
            raise ConflictError(
                f"Les traces de ce plan ont été supprimées ({CONSERVATION_JOURS} jours après la levée)."
            )
        positions = list(self.db.scalars(
            select(PositionSuivi)
            .where(PositionSuivi.plan_id == plan.id, PositionSuivi.exercice.is_(bool(plan.exercice)))
            .order_by(PositionSuivi.compte_id, PositionSuivi.releve_le, PositionSuivi.id)
        ))
        return plan, positions, par_wali

    @staticmethod
    def _qui(p: PositionSuivi) -> str:
        libelle = {PCO: "PCO", PCF: "PCF", AGENT: "Agent"}[p.fonction]
        module = f" du module {p.module.numero}" if p.module else ""
        return f"{libelle}{module} : {p.compte.nom_complet}"

    def telecharger(self, plan_id: int, user: User, format_: str) -> tuple[str, str, bytes]:
        """(nom du fichier, type, contenu) ; journalisé."""
        if format_ not in ("csv", "gpx"):
            raise BusinessRuleError("Format inconnu : csv ou gpx.")
        plan, positions, par_wali = self._traces(plan_id, user)
        if format_ == "csv":
            tampon = io.StringIO()
            ecrit = csv.writer(tampon, delimiter=";")
            ecrit.writerow(["plan", "exercice", "fonction", "module", "compte", "date", "heure", "latitude", "longitude",
                            "source", "precision_m"])
            # Fichier ouvert dans un Excel en français : heure locale et virgule décimale (avec un point, Excel lit
            # 4.8511 comme une date, « avr.-11 », et la position est perdue). Le GPX garde les points et l'heure UTC.
            for p in positions:
                quand = _aware(p.releve_le).astimezone(HEURE_LOCALE)
                ecrit.writerow([cellule(plan.reference), "oui" if plan.exercice else "non", cellule(p.fonction),
                                p.module.numero if p.module else "", cellule(p.compte.nom_complet),
                                quand.strftime("%d/%m/%Y"), quand.strftime("%H:%M:%S"),
                                f"{p.latitude:.6f}".replace(".", ","), f"{p.longitude:.6f}".replace(".", ","),
                                p.source,
                                str(p.precision_m).replace(".", ",") if p.precision_m is not None else ""])
            contenu = ("﻿" + tampon.getvalue()).encode("utf-8")
            type_ = "text/csv; charset=utf-8"
        else:
            lignes = ['<?xml version="1.0" encoding="UTF-8"?>',
                      '<gpx version="1.1" creator="CADM ORSEC" xmlns="http://www.topografix.com/GPX/1/1">',
                      f"<metadata><name>{escape(plan.reference)}"
                      f"{' (exercice)' if plan.exercice else ''}</name></metadata>"]
            compte = None
            for p in positions:
                if p.compte_id != compte:
                    if compte is not None:
                        lignes.append("</trkseg></trk>")
                    compte = p.compte_id
                    lignes.append(f"<trk><name>{escape(self._qui(p))}</name><trkseg>")
                lignes.append(
                    f"<trkpt lat={quoteattr(f'{p.latitude:.6f}')} lon={quoteattr(f'{p.longitude:.6f}')}>"
                    f"<time>{_aware(p.releve_le).strftime('%Y-%m-%dT%H:%M:%SZ')}</time></trkpt>"
                )
            if compte is not None:
                lignes.append("</trkseg></trk>")
            lignes.append("</gpx>")
            contenu = "\n".join(lignes).encode("utf-8")
            type_ = "application/gpx+xml"
        with atomic(self.db):
            journaliser(self.db, user, "SUIVI_TRACES_TELECHARGEES", "plan", plan.id, format=format_,
                        positions=len(positions), exercice=plan.exercice or None,
                        par_wali=True if par_wali else None)
            if par_wali:
                self._prevenir_apc(plan, user, format_)
        return f"suivi-{plan.reference}.{format_}", type_, contenu

    # ------------------------------------------------------------------ rapport de levée : résumé par module

    def resume_rapport(self, plan: Plan) -> list[dict]:
        """Par module : nombre de comptes suivis (PCO, PCF, agents), de positions, première et dernière ; jamais les
        points eux-mêmes."""
        lignes = self.db.execute(
            select(PositionSuivi.module_id, PositionSuivi.fonction, func.count(func.distinct(PositionSuivi.compte_id)),
                   func.count(PositionSuivi.id), func.min(PositionSuivi.releve_le), func.max(PositionSuivi.releve_le))
            .where(PositionSuivi.plan_id == plan.id)
            .group_by(PositionSuivi.module_id, PositionSuivi.fonction)
        ).all()
        from app.modules.organismes.models import Module

        par_module: dict[int | None, dict] = {}
        for module_id, fonction, comptes, nb, debut, fin in lignes:
            ligne = par_module.setdefault(module_id, {"pco": 0, "pcf": 0, "agents": 0, "positions": 0,
                                                       "debut": None, "fin": None})
            ligne["agents" if fonction == AGENT else fonction] += comptes
            ligne["positions"] += nb
            debut, fin = _aware(debut), _aware(fin)
            ligne["debut"] = min(filter(None, [ligne["debut"], debut]), default=None)
            ligne["fin"] = max(filter(None, [ligne["fin"], fin]), default=None)
        out = []
        for module_id, ligne in par_module.items():
            module = self.db.get(Module, module_id) if module_id else None
            out.append({
                "numero": module.numero if module else None, "nom": module.nom if module else "",
                "pco": ligne["pco"], "pcf": ligne["pcf"], "agents": ligne["agents"], "positions": ligne["positions"],
                "debut": ligne["debut"].isoformat() if ligne["debut"] else None,
                "fin": ligne["fin"].isoformat() if ligne["fin"] else None,
            })
        out.sort(key=lambda x: (x["numero"] is None, x["numero"] or 0))
        return out

    # ------------------------------------------------------------------ suppression après 30 jours

    def supprimer_expirees(self, maintenant: datetime | None = None) -> list[int]:
        """Plans levés depuis plus de 30 jours : leurs positions sont supprimées (une fois par plan, journalisé)."""
        maintenant = maintenant or _now()
        limite = maintenant - timedelta(days=CONSERVATION_JOURS)
        plans = list(self.db.scalars(
            select(Plan).where(Plan.etat == "leve", Plan.leve_le.is_not(None), Plan.leve_le <= limite,
                               Plan.traces_suivi_supprimees_le.is_(None))
        ))
        faits = []
        for plan in plans:
            with atomic(self.db):
                n = self.db.execute(delete(PositionSuivi).where(PositionSuivi.plan_id == plan.id)).rowcount or 0
                plan.traces_suivi_supprimees_le = maintenant
                journaliser(self.db, None, "SUIVI_TRACES_SUPPRIMEES", "plan", plan.id, positions=n,
                            conservation_jours=CONSERVATION_JOURS, exercice=plan.exercice or None)
            faits.append(plan.id)
        return faits

