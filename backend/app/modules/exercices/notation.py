"""Suite 9, tâche 65 : la note d'un exercice, calculée par des règles (décision 4 du chef de projet, 18/12).

La note se lit dans les tables et le journal horodaté de l'exercice (lot 1) et se compare au référentiel des actions
attendues (tâche 64, `exercices/attendus.py`). L'IA ne la calcule jamais et ne la change jamais : elle écrit seulement,
une fois l'exercice terminé, un commentaire (route « après l'exercice » de la suite 6).

Grille (tout est un choix de l'application, à écrire dans un futur OC ; poids réglables par l'administrateur) :

- **Note d'un module, sur 20** : réactivité 6, étapes attendues faites 6, comptes rendus 4, coordination 2,
  conformité aux textes 2.
- **Note globale, sur 20** : chaîne d'alerte 40 %, modules 40 % (moyenne des modules prévus pour le type, le module 1
  compte double), autorité 20 %.
- **Barème d'un délai** : 100 % si le délai est tenu, 50 % jusqu'au double, 0 au-delà ou si l'action manque (« au
  double » est déjà la règle des retards dans l'application).

Une action que la machine ne voit pas dans les tables (contrôle « manuel ») ne compte que si le pilote a constaté
qu'elle est faite ou non. Une action faite « à la demande de la Protection civile » ne compte que si la Protection
civile l'a demandée (tâche 66). Chaque point perdu est expliqué, en français et en arabe.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError
from app.modules.exercices import attendus as referentiel
from app.modules.exercices.attendus import RELEVEMENT, URGENCE, Attendu

VERSION_GRILLE = "suite9-65-1"

# Poids réglables (paramètres de l'administrateur) : nom -> (défaut, total de son groupe).
POIDS_GLOBAL = ("note_poids_chaine", "note_poids_modules", "note_poids_autorite")
POIDS_MODULE = ("note_poids_reactivite", "note_poids_etapes", "note_poids_comptes_rendus", "note_poids_coordination",
                "note_poids_conformite")
POIDS_DEFAUT = {"note_poids_chaine": 40, "note_poids_modules": 40, "note_poids_autorite": 20,
                "note_poids_reactivite": 6, "note_poids_etapes": 6, "note_poids_comptes_rendus": 4,
                "note_poids_coordination": 2, "note_poids_conformite": 2}
# Choix de l'application : le module 1 (Protection civile, qui intervient sur le terrain) compte double dans la moyenne
# des modules ; l'autorité est notée sur ses étapes (12) et ses délais (8).
POIDS_MODULE_1 = 2
AUTORITE_ETAPES, AUTORITE_DELAIS = 12, 8

CRITERES = {
    "reactivite": ("Réactivité", "سرعة الاستجابة"),
    "etapes": ("Étapes attendues faites", "الخطوات المنتظرة المنجزة"),
    "comptes_rendus": ("Comptes rendus", "التقارير"),
    "coordination": ("Coordination", "التنسيق"),
    "conformite": ("Conformité aux textes", "المطابقة للنصوص"),
    "chaine": ("Chaîne d'alerte", "سلسلة الإنذار"),
    "delais": ("Délais", "الآجال"),
}

FAIT, MANQUE, NON_COMPTE = "fait", "manque", "non_compte"


def verifier_poids(params) -> None:
    """Les trois parts de la note globale font 100 ; les cinq critères d'un module font 20 (choix de l'application)."""
    globale = sum(int(getattr(params, k, None) if getattr(params, k, None) is not None else POIDS_DEFAUT[k])
                  for k in POIDS_GLOBAL)
    module = sum(int(getattr(params, k, None) if getattr(params, k, None) is not None else POIDS_DEFAUT[k])
                 for k in POIDS_MODULE)
    if globale != 100:
        raise BusinessRuleError(
            f"Les parts de la note globale (chaîne d'alerte, modules, autorité) doivent faire 100 % (ici {globale})."
        )
    if module != 20:
        raise BusinessRuleError(f"Les critères de la note d'un module doivent faire 20 points (ici {module}).")


def poids(params) -> dict[str, int]:
    return {k: int(getattr(params, k, None) if getattr(params, k, None) is not None else v)
            for k, v in POIDS_DEFAUT.items()}


def bareme(minutes: float | None, reference: int | None) -> float:
    """1 si le délai est tenu, 0,5 jusqu'au double, 0 au-delà ou si l'action n'est pas faite."""
    if minutes is None or not reference:
        return 0.0
    if minutes <= reference:
        return 1.0
    if minutes <= 2 * reference:
        return 0.5
    return 0.0


def _aware(d: datetime | None) -> datetime | None:
    if d is None:
        return None
    return d if d.tzinfo is not None else d.replace(tzinfo=UTC)


def _minutes(depuis: datetime | None, fait: datetime | None) -> float | None:
    if depuis is None or fait is None:
        return None
    return max(0.0, (_aware(fait) - _aware(depuis)).total_seconds() / 60)


def _arrondi(x: float) -> float:
    return round(x + 1e-9, 1)


def _mod(n: int) -> tuple[str, str]:
    return f"module {n}", f"المقياس {n}"


# ---------------------------------------------------------------------- faits de l'exercice


@dataclass
class Faits:
    """Ce que la note lit dans les tables : heures des étapes de l'exercice joué."""

    type_code: str
    plan: object | None = None
    signalement: object | None = None
    intervention: object | None = None
    demande: object | None = None
    sur_place_le: datetime | None = None
    perimetre_le: datetime | None = None
    renfort_demande_le: datetime | None = None
    hors_controle_le: datetime | None = None
    declenche_le: datetime | None = None
    passage_le: datetime | None = None
    leve_le: datetime | None = None
    fin_le: datetime | None = None
    rapport_art48: bool = False
    prevus: dict[str, list[int]] = field(default_factory=dict)
    engage_le: dict[int, datetime | None] = field(default_factory=dict)
    agents_prets_le: dict[int, datetime | None] = field(default_factory=dict)
    points: dict[int, list[datetime]] = field(default_factory=dict)  # points de situation par module
    points_superieurs: dict[str, list[datetime]] = field(default_factory=dict)  # par phase
    evacuations: list[tuple[datetime, list[int], dict[int, datetime]]] = field(default_factory=list)
    comptes_rendus: dict[tuple[int, str], tuple[datetime | None, datetime | None]] = field(default_factory=dict)
    tente_le: datetime | None = None
    appuis_recus: dict[int, list[bool]] = field(default_factory=dict)  # module -> [répondu ?]
    interdictions: list[tuple[datetime, datetime | None]] = field(default_factory=list)
    constats: dict[str, bool] = field(default_factory=dict)
    demandes_pc: dict[str, list[tuple[datetime, datetime | None]]] = field(default_factory=dict)


def plan_de_l_exercice(db: Session, exercice):
    """Le plan d'exercice noté : celui que le programme garde (premier plan né du circuit), sinon le premier."""
    from app.modules.exercices.service import plans_de_l_exercice
    from app.modules.plans.models import Plan

    if exercice.plan_id is not None:
        return db.get(Plan, exercice.plan_id)
    plans = plans_de_l_exercice(db, exercice)
    return plans[0] if plans else None


def lire_faits(db: Session, exercice) -> Faits:
    from app.modules.coordination_securite.models import CoordinationSecurite
    from app.modules.evacuations.models import DECIDEE, LEVEE, Evacuation
    from app.modules.exercices.models import ExerciceConstat
    from app.modules.interventions.models import AffectationAgent, DemandeAppui, Intervention
    from app.modules.journal.models import Journal
    from app.modules.organismes.models import Module
    from app.modules.plans.models import DemandeDeclenchement, ModuleMobilise, Participation, PointSituation, \
        PointSuperieur
    from app.modules.postes_commandement.models import TENTE, PosteCommandement
    from app.modules.rapports.models import CompteRenduModule, RapportLevee
    from app.modules.signalements.models import Signalement

    f = Faits(type_code=exercice.type_code, fin_le=_aware(exercice.termine_le))
    numeros = {m.id: m.numero for m in db.scalars(select(Module))}
    f.constats = {c.code: c.fait for c in db.scalars(
        select(ExerciceConstat).where(ExerciceConstat.exercice_id == exercice.id))}

    # Chaîne d'alerte : le signalement de départ (le premier envoyé par le pilote), son intervention.
    f.signalement = db.scalars(select(Signalement).where(Signalement.exercice_id == exercice.id)
                               .order_by(Signalement.cree_le, Signalement.id)).first()
    if f.signalement is not None:
        f.intervention = db.scalars(select(Intervention).where(Intervention.signalement_id == f.signalement.id)
                                    .order_by(Intervention.debut, Intervention.id)).first()
        coordination = db.scalars(select(CoordinationSecurite).where(
            CoordinationSecurite.signalement_id == f.signalement.id,
            CoordinationSecurite.perimetre_maj_le.is_not(None)).order_by(CoordinationSecurite.perimetre_maj_le)).first()
        f.perimetre_le = _aware(coordination.perimetre_maj_le) if coordination else None
    if f.intervention is not None:
        i = f.intervention
        f.hors_controle_le = _aware(i.pcf_saisi_le)
        appui = db.scalars(select(DemandeAppui).where(DemandeAppui.intervention_id == i.id)
                           .order_by(DemandeAppui.cree_le)).first()
        f.renfort_demande_le = _aware(appui.cree_le) if appui else None
        affectations = list(db.scalars(select(AffectationAgent).where(AffectationAgent.intervention_id == i.id)))
        heures = [_aware(j.date) for j in db.scalars(select(Journal).where(
            Journal.action == "TACHE_MAJ", Journal.objet_type == "affectation",
            Journal.objet_id.in_([a.id for a in affectations] or [0])))
            if isinstance(j.details, dict) and j.details.get("etat") in ("sur_place", "termine")]
        heures += [_aware(a.etat_le) for a in affectations if a.etat == "sur_place" and a.etat_le is not None]
        f.sur_place_le = min(heures) if heures else None
        f.demande = db.scalars(select(DemandeDeclenchement).where(DemandeDeclenchement.intervention_id == i.id)
                               .order_by(DemandeDeclenchement.cree_le)).first()

    plan = plan_de_l_exercice(db, exercice)
    f.plan = plan
    if plan is None:
        return f
    if plan.demande_origine_id is not None:
        f.demande = db.get(DemandeDeclenchement, plan.demande_origine_id) or f.demande
    f.declenche_le, f.leve_le = _aware(plan.declenche_le), _aware(plan.leve_le)
    passage = db.scalars(select(Journal).where(Journal.action == "PLAN_PHASE", Journal.objet_type == "plan",
                                               Journal.objet_id == plan.id).order_by(Journal.date)).all()
    passage = [j for j in passage if isinstance(j.details, dict) and j.details.get("vers") == RELEVEMENT]
    f.passage_le = _aware(passage[0].date) if passage else None
    f.rapport_art48 = db.scalar(select(RapportLevee.id).where(RapportLevee.plan_id == plan.id)) is not None
    prevus = plan.modules_prevus or {}
    f.prevus = {URGENCE: sorted(prevus.get(URGENCE) or referentiel.modules_du_type(plan.type_code, URGENCE)),
                RELEVEMENT: sorted(prevus.get(RELEVEMENT) or referentiel.modules_du_type(plan.type_code, RELEVEMENT))}
    for mm in db.scalars(select(ModuleMobilise).where(ModuleMobilise.plan_id == plan.id)):
        n = numeros.get(mm.module_id)
        if n is not None and mm.engage_le is not None:
            ancien = f.engage_le.get(n)
            f.engage_le[n] = min(filter(None, [ancien, _aware(mm.engage_le)]))
    for p in db.scalars(select(Participation).where(Participation.plan_id == plan.id,
                                                    Participation.confirme_le.is_not(None))):
        n = numeros.get(p.module_id)
        ancien = f.agents_prets_le.get(n)
        f.agents_prets_le[n] = min(filter(None, [ancien, _aware(p.confirme_le)]))
    for p in db.scalars(select(PointSituation).where(PointSituation.plan_id == plan.id).order_by(PointSituation.cree_le)):
        f.points.setdefault(numeros.get(p.module_id), []).append(_aware(p.cree_le))
    for p in db.scalars(select(PointSuperieur).where(PointSuperieur.plan_id == plan.id).order_by(PointSuperieur.cree_le)):
        f.points_superieurs.setdefault(p.phase, []).append(_aware(p.cree_le))
    for e in db.scalars(select(Evacuation).where(Evacuation.plan_id == plan.id, Evacuation.decidee_le.is_not(None),
                                                 Evacuation.etat.in_((DECIDEE, LEVEE))).order_by(Evacuation.decidee_le)):
        accuses = {}
        for a in e.accuses:
            n = numeros.get(a.module_id)
            if n is not None and (n not in accuses or _aware(a.le) < accuses[n]):
                accuses[n] = _aware(a.le)
        f.evacuations.append((_aware(e.decidee_le), sorted(int(m) for m in (e.modules or [])), accuses))
    for cr in db.scalars(select(CompteRenduModule).where(CompteRenduModule.plan_id == plan.id)):
        f.comptes_rendus[(numeros.get(cr.module_id), cr.phase)] = (_aware(cr.demande_le), _aware(cr.remis_le))
    tente = db.scalars(select(PosteCommandement).where(PosteCommandement.plan_id == plan.id,
                                                       PosteCommandement.nature == TENTE)
                       .order_by(PosteCommandement.installe_le)).first()
    f.tente_le = _aware(tente.installe_le) if tente else None
    # Renforts reçus par chaque module pendant l'exercice (interventions des signalements de l'exercice).
    interventions = [i.id for i in db.scalars(select(Intervention).join(Signalement).where(
        Signalement.exercice_id == exercice.id))]
    for a in db.scalars(select(DemandeAppui).where(DemandeAppui.intervention_id.in_(interventions or [0]))):
        n = numeros.get(a.module_sollicite_id)
        f.appuis_recus.setdefault(n, []).append(a.repondu_le is not None or a.etat not in ("en_attente",))
    f.interdictions = _interdictions(db, exercice, plan)
    f.demandes_pc = _demandes_pc(db, exercice, plan, numeros)
    return f


def _interdictions(db: Session, exercice, plan) -> list[tuple[datetime, datetime | None]]:
    """Interdictions d'accès confiées au module 2 sur le territoire du plan pendant l'exercice (demande → prise)."""
    from app.modules.risques.models import ChargeInterdiction
    from app.modules.territoires.repository import TerritoireRepository

    ids = {plan.territoire_id} | set(TerritoireRepository(db).descendant_ids(plan.territoire))
    debut = _aware(exercice.lance_le) or _aware(plan.declenche_le)
    fin = _aware(plan.leve_le) or _aware(exercice.termine_le)
    lignes = []
    for c in db.scalars(select(ChargeInterdiction).where(ChargeInterdiction.territoire_id.in_(ids))):
        cree = _aware(c.cree_le)
        if debut is not None and cree < debut or fin is not None and cree > fin:
            continue
        lignes.append((cree, _aware(c.prise_le)))
    return lignes


def _demandes_pc(db: Session, exercice, plan, numeros) -> dict[str, list[tuple[datetime, datetime | None]]]:
    """Demandes précises de la Protection civile à un module (tâche 66), par code d'action : (demandée, faite).
    Une demande refusée ou annulée ne compte pas. Sans la table de la tâche 66 (branche pas encore intégrée), rien :
    ces actions ne sont alors pas comptées."""
    try:
        from app.modules.demandes_pc.models import ANNULEE, FAITE, REFUSEE, DemandeActionPc
    except ImportError:
        return {}
    lignes: dict[str, list[tuple[datetime, datetime | None]]] = {}
    for d in db.scalars(select(DemandeActionPc).where(DemandeActionPc.plan_id == plan.id,
                                                      DemandeActionPc.etat.not_in((REFUSEE, ANNULEE)))
                        .order_by(DemandeActionPc.cree_le)):
        lignes.setdefault(d.action_code, []).append(
            (_aware(d.cree_le), _aware(d.termine_le) if d.etat == FAITE else None))
    return lignes


# ---------------------------------------------------------------------- évaluation d'une action attendue


@dataclass
class Evaluation:
    attendu: Attendu
    statut: str
    fait_le: datetime | None = None
    depuis_le: datetime | None = None
    reference: int | None = None


def _depuis(f: Faits, depuis: str | None) -> datetime | None:
    s, i = f.signalement, f.intervention
    return {
        "signalement": _aware(s.cree_le) if s is not None else None,
        "confirmation": _aware(s.decide_le) if s is not None else None,
        "intervention": _aware(i.debut) if i is not None else None,
        "hors_controle": f.hors_controle_le,
        "demande_declenchement": _aware(f.demande.cree_le) if f.demande is not None else None,
        "declenchement": f.declenche_le,
        "evacuation": f.evacuations[0][0] if f.evacuations else None,
        "passage_releve": f.passage_le,
    }.get(depuis or "")


def _premier_apres(heures: list[datetime], depuis: datetime | None) -> datetime | None:
    heures = sorted(h for h in heures if depuis is None or h >= depuis)
    return heures[0] if heures else None


def evaluer(a: Attendu, f: Faits, params) -> Evaluation:
    """Statut d'une action attendue : faite, manquante, ou non comptée (la machine ne peut pas la voir)."""
    reference = int(getattr(params, a.delai)) if a.delai and getattr(params, a.delai, None) else None
    depuis = _depuis(f, a.depuis)
    m = a.module
    s = f.signalement

    def ev(fait_le, statut=None):
        return Evaluation(a, statut or (FAIT if fait_le is not None else MANQUE), fait_le, depuis, reference)

    c = a.controle
    if c in ("manuel", "mesure_releve"):
        if a.code not in f.constats:
            return Evaluation(a, NON_COMPTE)
        return Evaluation(a, FAIT if f.constats[a.code] else MANQUE)
    if c == "demande_pc_executee":
        demandes = f.demandes_pc.get(a.code) or []
        if not demandes:
            return Evaluation(a, NON_COMPTE)
        demande_le, fait_le = demandes[0]
        return Evaluation(a, FAIT if fait_le is not None else MANQUE, fait_le, demande_le, reference)
    if c == "signalement_confirme":
        ok = s is not None and s.decide_le is not None and s.gravite is not None
        return ev(_aware(s.decide_le) if ok else None)
    if c == "intervention_lancee":
        return ev(_aware(f.intervention.debut) if f.intervention is not None else None)
    if c == "agents_sur_place":
        return ev(f.sur_place_le)
    if c == "perimetre_pose":
        return ev(f.perimetre_le)
    if c == "renfort_demande":
        return ev(f.renfort_demande_le)
    if c == "hors_controle":
        return ev(f.hors_controle_le)
    if c == "demande_declenchement":
        return ev(_aware(f.demande.cree_le) if f.demande is not None else None)
    if c == "plan_declenche":
        return ev(f.declenche_le)
    if c == "evacuation_decidee":
        return ev(f.evacuations[0][0] if f.evacuations else None)
    if c == "module_engage":
        return ev(f.engage_le.get(m))
    if c == "agents_prets":
        return ev(f.agents_prets_le.get(m))
    if c == "accuse_evacuation":
        prevenues = [e for e in f.evacuations if m in e[1]]
        if not prevenues:
            return Evaluation(a, NON_COMPTE)
        decidee, _, accuses = prevenues[0]
        return Evaluation(a, FAIT if m in accuses else MANQUE, accuses.get(m), decidee, reference)
    if c == "tente_installee":
        return ev(f.tente_le)
    if c == "interdiction_prise":
        if not f.interdictions:
            return Evaluation(a, NON_COMPTE)
        demande_le, prise_le = f.interdictions[0]
        return Evaluation(a, FAIT if prise_le is not None else MANQUE, prise_le, demande_le, reference)
    if c == "point_situation_pc":
        return ev(_premier_apres(f.points.get(1, []), f.declenche_le))
    if c == "point_situation_module":
        return ev(_premier_apres(f.points.get(m, []), f.passage_le))
    if c == "point_superieur":
        phase = a.phase
        return ev(_premier_apres(f.points_superieurs.get(phase, []), depuis))
    if c == "compte_rendu_phase":
        demande_le, remis_le = f.comptes_rendus.get((m, a.phase), (None, None))
        return Evaluation(a, FAIT if remis_le is not None else MANQUE, remis_le, demande_le, reference)
    if c == "passage_releve":
        return ev(f.passage_le)
    if c == "levee":
        return ev(f.leve_le)
    if c == "rapport_art48":
        return Evaluation(a, FAIT if f.rapport_art48 else MANQUE)
    return Evaluation(a, NON_COMPTE)


def _applicable(a: Attendu, f: Faits) -> bool:
    """L'action est attendue de cet exercice : son type, et sa phase atteinte. Avant le plan, seule la chaîne d'alerte
    (module 1 jusqu'à la demande, autorité qui décide) est attendue ; le relèvement seulement s'il a eu lieu, sauf la
    levée, le rapport et le passage lui-même, attendus de tout plan déclenché."""
    if not a.vaut_pour(f.type_code):
        return False
    if a.module is None and a.controle in ("passage_releve", "levee", "rapport_art48"):
        return f.plan is not None
    if a.phase == RELEVEMENT:
        return f.passage_le is not None
    return True


# ---------------------------------------------------------------------- notes


def _perte(points: float, fr: str, ar: str, code: str = "") -> dict:
    return {"points": _arrondi(points), "fr": fr, "ar": ar, "attendu": code}


def _critere(cle: str, maximum: int, ratio: float, pertes: list[dict], note_fr: str = "", note_ar: str = "") -> dict:
    fr, ar = CRITERES[cle]
    return {"code": cle, "fr": fr, "ar": ar, "max": maximum, "points": _arrondi(maximum * ratio),
            "pertes": [p for p in pertes if p["points"] > 0], "note_fr": note_fr, "note_ar": note_ar}


def _delai_fr(e: Evaluation) -> tuple[str, str]:
    minutes = _minutes(e.depuis_le, e.fait_le)
    if minutes is None:
        return (f"« {e.attendu.fr} » : non fait (référence {e.reference} min)",
                f"« {e.attendu.ar} »: لم يُنجز (المرجع {e.reference} د)")
    return (f"« {e.attendu.fr} » : {math.ceil(minutes)} min pour une référence de {e.reference} min",
            f"« {e.attendu.ar} »: {math.ceil(minutes)} د مقابل مرجع {e.reference} د")


def _etapes(evals: list[Evaluation], maximum: int, quoi: str = "etapes") -> dict:
    comptees = [e for e in evals if e.statut in (FAIT, MANQUE)]
    if not comptees:
        return _critere(quoi, maximum, 1.0, [], "Aucune action vérifiable : rien à perdre.", "لا إجراء قابل للتحقق.")
    manque = [e for e in comptees if e.statut == MANQUE]
    unite = maximum / len(comptees)
    pertes = [_perte(unite, f"Action attendue non faite : {e.attendu.fr}", f"إجراء منتظر لم يُنجز: {e.attendu.ar}",
                     e.attendu.code) for e in manque]
    return _critere(quoi, maximum, (len(comptees) - len(manque)) / len(comptees), pertes)


def _reactivite(evals: list[Evaluation], maximum: int, repli: float, quoi: str = "reactivite") -> dict:
    mesurables = [e for e in evals if e.statut in (FAIT, MANQUE) and e.reference and e.depuis_le is not None]
    if not mesurables:
        return _critere(quoi, maximum, repli, [] if repli >= 1 else [_perte(
            maximum * (1 - repli), "Aucun délai mesurable : la réactivité suit les étapes faites.",
            "لا أجل قابل للقياس: سرعة الاستجابة تتبع الخطوات المنجزة.")],
            "Aucun délai mesurable.", "لا أجل قابل للقياس.")
    unite = maximum / len(mesurables)
    pertes, total = [], 0.0
    for e in mesurables:
        b = bareme(_minutes(e.depuis_le, e.fait_le) if e.statut == FAIT else None, e.reference)
        total += b
        if b < 1:
            fr, ar = _delai_fr(e) if e.statut == FAIT else (
                f"« {e.attendu.fr} » : non fait, aucun point de délai", f"« {e.attendu.ar} »: لم يُنجز، لا نقطة أجل")
            pertes.append(_perte(unite * (1 - b), fr, ar, e.attendu.code))
    return _critere(quoi, maximum, total / len(mesurables), pertes)


def _cadence(heures: list[datetime], debut: datetime | None, fin: datetime | None, reference: int) -> tuple[int, int]:
    """(points faits, points attendus) : un point par période de référence, au moins un."""
    if debut is None:
        return 0, 0
    fin = fin or debut
    duree = max(0.0, (fin - debut).total_seconds() / 60)
    attendus = max(1, int(duree // reference)) if reference else 1
    faits = len([h for h in heures if h >= debut and h <= fin])
    return faits, attendus


def noter_module(numero: int, f: Faits, params, p: dict[str, int]) -> dict:
    urgence = f.prevus.get(URGENCE) or referentiel.modules_du_type(f.type_code, URGENCE)
    phases = [URGENCE] if numero in urgence else []
    if f.passage_le is not None and numero in f.prevus.get(RELEVEMENT, []):
        phases.append(RELEVEMENT)
    actions = [a for a in referentiel.attendus(f.type_code, numero) if a.phase in phases and _applicable(a, f)]
    evals = [evaluer(a, f, params) for a in actions]
    # Comptes rendus et coordination ont leur critère : l'étape « compte rendu » et l'accusé d'évacuation n'y sont
    # comptés qu'une fois.
    a_part = ("compte_rendu_phase", "point_situation_pc", "point_situation_module", "accuse_evacuation")
    etapes = _etapes([e for e in evals if e.attendu.controle not in a_part], p["note_poids_etapes"])
    ratio_etapes = etapes["points"] / p["note_poids_etapes"] if p["note_poids_etapes"] else 1.0
    reactivite = _reactivite(evals, p["note_poids_reactivite"], ratio_etapes)

    # Comptes rendus : compte rendu de chaque phase atteinte, et points de situation à la cadence de référence.
    items: list[tuple[float, str, str]] = []
    for e in evals:
        if e.attendu.controle == "compte_rendu_phase":
            items.append((1.0 if e.statut == FAIT else 0.0, f"Compte rendu non remis : {e.attendu.fr}",
                          f"تقرير لم يُسلَّم: {e.attendu.ar}"))
    cadences = []
    if numero == 1 and URGENCE in phases:
        cadences.append((f.points.get(1, []), f.declenche_le, f.passage_le or f.leve_le,
                         int(params.point_situation_minutes), "urgence"))
    if RELEVEMENT in phases:
        cadences.append((f.points.get(numero, []), f.passage_le, f.leve_le, int(params.point_situation_releve_minutes),
                         "relèvement"))
    for heures, debut, fin, ref, phase in cadences:
        faits, attendus = _cadence(heures, debut, fin, ref)
        if attendus:
            items.append((min(1.0, faits / attendus), f"Points de situation ({phase}) : {faits} sur {attendus} attendus "
                          f"(un toutes les {ref} min)", f"نقاط الوضعية: {faits} من {attendus} منتظرة (واحدة كل {ref} د)"))
    maximum = p["note_poids_comptes_rendus"]
    if items:
        unite = maximum / len(items)
        comptes = _critere("comptes_rendus", maximum, sum(i[0] for i in items) / len(items),
                           [_perte(unite * (1 - r), fr, ar) for r, fr, ar in items if r < 1])
    else:
        comptes = _critere("comptes_rendus", maximum, 1.0, [], "Aucun compte rendu attendu.", "لا تقرير منتظر.")

    # Coordination : renforts reçus traités, accusés d'évacuation.
    items = [(1.0 if r else 0.0, "Renfort reçu resté sans réponse", "طلب دعم بقي دون رد")
             for r in f.appuis_recus.get(numero, [])]
    for e in evals:
        if e.attendu.controle == "accuse_evacuation" and e.statut in (FAIT, MANQUE):
            items.append((1.0 if e.statut == FAIT else 0.0, "Évacuation décidée sans accusé du module",
                          "إخلاء مقرر دون إشعار من المقياس"))
    maximum = p["note_poids_coordination"]
    if items:
        unite = maximum / len(items)
        coordination = _critere("coordination", maximum, sum(i[0] for i in items) / len(items),
                                [_perte(unite * (1 - r), fr, ar) for r, fr, ar in items if r < 1])
    else:
        coordination = _critere("coordination", maximum, 1.0, [], "Rien à coordonner pendant cet exercice.",
                                "لا شيء للتنسيق خلال هذا التمرين.")

    # Conformité aux textes : les actions que prescrit un texte (décret 19-59, loi 24-04, canevas) sont faites.
    textes = [e for e in evals if e.attendu.sources]
    conformite = _etapes(textes, p["note_poids_conformite"], "conformite")

    criteres = [reactivite, etapes, comptes, coordination, conformite]
    non_comptes = [{"code": e.attendu.code, "fr": e.attendu.fr, "ar": e.attendu.ar} for e in evals
                   if e.statut == NON_COMPTE]
    nom_fr, nom_ar = _mod(numero)
    return {"module": numero, "fr": nom_fr, "ar": nom_ar, "phases": phases,
            "note": _arrondi(sum(c["points"] for c in criteres)), "sur": 20, "criteres": criteres,
            "non_comptes": non_comptes,
            "faites": [e.attendu.code for e in evals if e.statut == FAIT],
            "manquantes": [e.attendu.code for e in evals if e.statut == MANQUE]}


ETAPES_CHAINE = (
    # (code, depuis, fait, réglage du délai, fr, ar)
    ("confirmation", "signalement", "confirmation", "delai_confirmation_minutes",
     "Signalement → confirmation par la Protection civile", "البلاغ ← التأكيد من الحماية المدنية"),
    ("intervention", "confirmation", "intervention", "delai_intervention_minutes",
     "Confirmation → intervention lancée", "التأكيد ← إطلاق التدخل"),
    ("sur_place", "intervention", "sur_place", "delai_sur_place_minutes",
     "Intervention → agents sur place", "التدخل ← الأعوان في المكان"),
    ("demande", "hors_controle", "demande_declenchement", "delai_hors_controle_minutes",
     "Hors de contrôle → demande du plan", "خارج السيطرة ← طلب المخطط"),
    ("decision", "demande_declenchement", "declenchement", "delai_relance_minutes",
     "Demande → plan déclenché par l'autorité", "الطلب ← تفعيل المخطط من السلطة"),
)


def noter_chaine(f: Faits, params) -> dict:
    """Chaîne d'alerte, sur 20 : chaque étape du signalement au plan, notée sur son délai de référence."""
    heure = {k: _depuis(f, k) for k in ("signalement", "confirmation", "intervention", "hors_controle",
                                         "demande_declenchement", "declenchement")}
    heure["sur_place"] = f.sur_place_le
    etapes, pertes, total = [], [], 0.0
    unite = 20 / len(ETAPES_CHAINE)
    for code, depuis, fait, reglage, fr, ar in ETAPES_CHAINE:
        ref = int(getattr(params, reglage))
        minutes = _minutes(heure[depuis], heure[fait]) if heure[fait] is not None else None
        b = bareme(minutes, ref)
        total += b
        etapes.append({"code": code, "fr": fr, "ar": ar, "minutes": None if minutes is None else math.ceil(minutes),
                       "reference": ref, "points": _arrondi(unite * b), "max": _arrondi(unite)})
        if b < 1:
            if minutes is None:
                pertes.append(_perte(unite, f"{fr} : étape non faite", f"{ar}: خطوة لم تُنجز", code))
            else:
                pertes.append(_perte(unite * (1 - b), f"{fr} : {math.ceil(minutes)} min pour une référence de {ref} min",
                                     f"{ar}: {math.ceil(minutes)} د مقابل مرجع {ref} د", code))
    return {"note": _arrondi(20 * total / len(ETAPES_CHAINE)), "sur": 20, "etapes": etapes,
            "pertes": [p for p in pertes if p["points"] > 0]}


def noter_autorite(f: Faits, params) -> dict:
    actions = [a for a in referentiel.attendus(f.type_code) if a.module is None and _applicable(a, f)]
    evals = [evaluer(a, f, params) for a in actions]
    etapes = _etapes(evals, AUTORITE_ETAPES)
    repli = etapes["points"] / AUTORITE_ETAPES
    delais = _reactivite(evals, AUTORITE_DELAIS, repli, "delais")
    criteres = [etapes, delais]
    return {"note": _arrondi(sum(c["points"] for c in criteres)), "sur": 20, "criteres": criteres,
            "non_comptes": [{"code": e.attendu.code, "fr": e.attendu.fr, "ar": e.attendu.ar} for e in evals
                            if e.statut == NON_COMPTE]}


def modules_notes(f: Faits) -> list[int]:
    """Modules prévus pour le type (urgence, et relèvement s'il a eu lieu). Un module non prévu n'est jamais noté. Sans
    plan déclenché, les modules du type sont notés quand même : ils n'ont rien pu faire, la chaîne d'alerte l'explique."""
    urgence = f.prevus.get(URGENCE) or referentiel.modules_du_type(f.type_code, URGENCE)
    releve = (f.prevus.get(RELEVEMENT) or []) if f.passage_le is not None else []
    return sorted(set(urgence) | set(releve))


def calculer(db: Session, exercice, params) -> dict:
    """Toutes les notes de l'exercice (même résultat à chaque calcul sur les mêmes données)."""
    p = poids(params)
    f = lire_faits(db, exercice)
    chaine = noter_chaine(f, params)
    autorite = noter_autorite(f, params)
    modules = [noter_module(n, f, params, p) for n in modules_notes(f)]
    total_poids = sum(POIDS_MODULE_1 if m["module"] == 1 else 1 for m in modules)
    moyenne = sum(m["note"] * (POIDS_MODULE_1 if m["module"] == 1 else 1) for m in modules) / total_poids \
        if total_poids else 0.0
    globale = (p["note_poids_chaine"] * chaine["note"] + p["note_poids_modules"] * moyenne
               + p["note_poids_autorite"] * autorite["note"]) / 100
    return {
        "version": VERSION_GRILLE, "poids": p, "plan_id": f.plan.id if f.plan is not None else None,
        "plan_declenche": f.plan is not None, "releve": f.passage_le is not None,
        "global": {"note": _arrondi(globale), "sur": 20, "chaine": chaine["note"], "modules": _arrondi(moyenne),
                   "autorite": autorite["note"]},
        "chaine": chaine, "autorite": autorite, "modules": modules,
    }


def commentaire_regles(resultat: dict) -> tuple[str, str]:
    """Commentaire simple écrit par des règles (toujours là ; l'IA peut écrire en plus sa relecture)."""
    g = resultat["global"]
    fr = [f"Note globale : {g['note']}/20 (chaîne d'alerte {g['chaine']}/20, modules {g['modules']}/20, autorité "
          f"{g['autorite']}/20)."]
    ar = [f"النقطة العامة: {g['note']}/20 (سلسلة الإنذار {g['chaine']}/20، المقاييس {g['modules']}/20، السلطة "
          f"{g['autorite']}/20)."]
    if not resultat["plan_declenche"]:
        fr.append("Aucun plan d'exercice n'a été déclenché : la chaîne d'alerte s'est arrêtée avant le plan.")
        ar.append("لم يُفعَّل أي مخطط تمرين: توقفت سلسلة الإنذار قبل المخطط.")
    modules = sorted(resultat["modules"], key=lambda m: (m["note"], m["module"]))
    if modules:
        bas, haut = modules[0], modules[-1]
        if haut["note"] != bas["note"]:
            fr.append(f"Meilleur module : le module {haut['module']} ({haut['note']}/20) ; à travailler : le module "
                      f"{bas['module']} ({bas['note']}/20).")
            ar.append(f"أفضل مقياس: المقياس {haut['module']} ({haut['note']}/20)؛ للتحسين: المقياس {bas['module']} "
                      f"({bas['note']}/20).")
    pertes = list(resultat["chaine"]["pertes"])
    for c in resultat["autorite"]["criteres"]:
        pertes += c["pertes"]
    for m in resultat["modules"]:
        for c in m["criteres"]:
            pertes += [{**p, "fr": f"Module {m['module']} : {p['fr']}", "ar": f"المقياس {m['module']}: {p['ar']}"}
                       for p in c["pertes"]]
    pertes.sort(key=lambda p: -p["points"])
    if pertes:
        fr.append("Principaux points perdus : " + " ; ".join(p["fr"] for p in pertes[:3]) + ".")
        ar.append("أهم النقاط الضائعة: " + "؛ ".join(p["ar"] for p in pertes[:3]) + ".")
    else:
        fr.append("Aucun point perdu sur ce que la machine peut vérifier.")
        ar.append("لا نقطة ضائعة فيما يمكن للآلة التحقق منه.")
    return " ".join(fr), " ".join(ar)
