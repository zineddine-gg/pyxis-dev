"""Suite 6, tâche 41 (premier temps) : anomalies constatées par des règles, sans IA.

Chaque règle est une fonction écrite à la main, avec un seuil réglable (`REGLAGES`, surchargeable par
CONSEIL_REGLAGES), une justification et un texte en français et en arabe. Les seuils sont des choix de l'application :
aucun texte officiel ne les fixe, et l'écran le dit. Les règles lisent toute la situation du plan (la visibilité par
compte est appliquée à l'affichage, dans anomalies.py). Lecture seule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.config import get_settings

# Seuils par défaut (choix de l'application).
REGLAGES: dict[str, dict] = {
    "module_sans_point": {"minutes": 60},
    "renfort_sans_reponse": {"minutes": 30},
    "signalements_groupes": {"nombre": 3, "rayon_km": 1.0, "distance_intervention_km": 2.0, "heures": 2},
    "exercice_ouvert": {"heures": 12},
    "relevement_sans_mesure": {"heures": 24},
}
# Module des transports (organismes/autorites.py : « Directeur des Transports »).
MODULE_TRANSPORT = 12


def reglage(regle: str, cle: str):
    surcharge = (get_settings().conseil_reglages or {}).get(regle, {})
    return surcharge.get(cle, REGLAGES[regle][cle])


# code → (gravité, texte FR, texte AR, justification FR). Les textes prennent les valeurs du constat.
REGLES: dict[str, tuple[str, str, str, str]] = {
    "evacuation_exigee_absente": (
        "haute", "Risque {type} : l'application prévoit une évacuation au déclenchement, aucune n'est enregistrée.",
        "خطر {type}: يقتضي التطبيق إخلاءً عند التفعيل، ولا يوجد أي إخلاء مسجل.",
        "Types C1, C2, C4, C5, C6 et C9 : évacuation décidée au déclenchement (choix de l'application, L3)."),
    "evacuation_sans_abri": (
        "haute", "Évacuation n° {evacuation} décidée, aucun site d'hébergement ouvert pour ce plan.",
        "الإخلاء رقم {evacuation} مقرر، ولا يوجد أي موقع إيواء مفتوح لهذا المخطط.",
        "Les personnes évacuées doivent pouvoir être accueillies."),
    "evacuation_sans_transport": (
        "moyenne", "Évacuation n° {evacuation} décidée sans le module des transports.",
        "الإخلاء رقم {evacuation} مقرر دون مقياس النقل.",
        "Le module 12 (transports) fait partie des modules prévenus par défaut d'une évacuation (choix de l'application)."),
    "evacuation_sans_perimetre": (
        "haute", "Évacuation n° {evacuation} décidée sans périmètre de sécurité (ni zone, ni rayon).",
        "الإخلاء رقم {evacuation} مقرر دون محيط أمني (لا منطقة ولا نصف قطر).",
        "Sans périmètre, les modules ne savent pas où s'arrête la zone évacuée."),
    "module_sans_point": (
        "moyenne", "Module {module} engagé depuis {minutes} minutes sans point de situation.",
        "المقياس {module} ملتزم منذ {minutes} دقيقة دون نقطة وضعية.",
        "Seuil réglable ; le rythme normal des points est fixé dans les paramètres du plan."),
    "renfort_sans_reponse": (
        "moyenne", "Demande de renfort n° {renfort} au module {module} sans réponse depuis {minutes} minutes.",
        "طلب التعزيز رقم {renfort} إلى المقياس {module} دون رد منذ {minutes} دقيقة.",
        "Seuil réglable."),
    "module_sans_responsable": (
        "haute", "Module {module} mobilisé sans directeur (PCF) ni responsable (PCO) joignable sur le territoire.",
        "المقياس {module} معبأ دون مدير ولا مسؤول يمكن الاتصال به في الإقليم.",
        "Joignable : un compte actif avec au moins un numéro enregistré."),
    "agent_deja_occupe": (
        "haute", "Un agent du module {module} est confirmé sur ce plan et sur un autre plan en cours.",
        "عون من المقياس {module} مؤكد على هذا المخطط وعلى مخطط آخر جارٍ.",
        "Un agent ne peut pas être à deux endroits."),
    "signalements_groupes": (
        "moyenne", "{nombre} signalements à moins de {rayon} km les uns des autres en {heures} h, aucune intervention à "
                   "moins de {distance} km.",
        "{nombre} بلاغات متقاربة (أقل من {rayon} كم) خلال {heures} سا، ولا تدخل على بعد أقل من {distance} كم.",
        "Seuils réglables."),
    "victimes_en_baisse": (
        "haute", "Module {module} : le nombre de {colonne} passe de {avant} à {apres} sans explication.",
        "المقياس {module}: عدد {colonne_ar} ينتقل من {avant} إلى {apres} دون تفسير.",
        "Un décès ne s'annule pas ; des disparus en moins doivent se retrouver ailleurs dans le bilan."),
    "heberges_au_dessus": (
        "haute", "Un site d'hébergement accueille {occupation} personnes pour {capacite} places.",
        "موقع إيواء يستقبل {occupation} شخصاً مقابل {capacite} مكاناً.",
        "Capacité tirée du document de la Protection civile."),
    "moyens_au_dessus": (
        "moyenne", "Moyen « {moyen} » : {engage} engagés dans les points de situation pour {recense} recensés.",
        "الوسيلة «{moyen}»: {engage} ملتزمة في نقاط الوضعية مقابل {recense} محصاة.",
        "On ne peut pas engager plus que ce qui est recensé."),
    "zone_interdite_apres_levee": (
        "moyenne", "Plan levé, la zone « {zone} » est toujours interdite.",
        "رُفع المخطط، والمنطقة «{zone}» لا تزال محظورة.",
        "La levée du plan n'enlève pas l'interdiction : il faut la lever à part."),
    "relevement_sans_mesure": (
        "moyenne", "Phase de relèvement depuis {heures} h : aucune mesure de relèvement lancée.",
        "مرحلة التعافي منذ {heures} سا: لم يُطلق أي إجراء تعافٍ.",
        "Seuil réglable."),
    "exercice_ouvert": (
        "basse", "EXERCICE déclenché depuis {heures} h et toujours ouvert.",
        "تمرين مفعل منذ {heures} سا ولا يزال مفتوحاً.",
        "Seuil réglable : un exercice dure en général quelques heures."),
}
COLONNES_AR = {"deces": "الوفيات", "disparus": "المفقودين"}


@dataclass
class Constat:
    regle: str
    cle: str
    valeurs: dict = field(default_factory=dict)
    module: int | None = None
    objet_type: str | None = None
    objet_id: int | None = None

    @property
    def gravite(self) -> str:
        return REGLES[self.regle][0]


def texte(regle: str, valeurs: dict, langue: str) -> str:
    gabarit = REGLES[regle][2 if langue == "ar" else 1]
    try:
        return gabarit.format(**valeurs)
    except (KeyError, IndexError):
        return gabarit


def _aware(d: datetime | None) -> datetime | None:
    if d is not None and d.tzinfo is None:
        return d.replace(tzinfo=UTC)
    return d


def _minutes(depuis: datetime | None, maintenant: datetime) -> int:
    return int((maintenant - _aware(depuis)).total_seconds() // 60) if depuis else 0


def detecter(db: Session, plan, maintenant: datetime | None = None) -> list[Constat]:
    """Toutes les règles sur un plan. L'ordre des constats est fixe (règle puis objet)."""
    maintenant = maintenant or datetime.now(UTC)
    constats: list[Constat] = []
    for fonction in _REGLES:
        constats.extend(fonction(db, plan, maintenant))
    return constats


# ------------------------------------------------------------------------------------------------- évacuations
def _evacuations(db, plan):
    from app.modules.evacuations.models import DECIDEE, PROPOSEE, Evacuation

    return list(db.scalars(select(Evacuation).where(Evacuation.plan_id == plan.id,
                                                    Evacuation.etat.in_((PROPOSEE, DECIDEE)))
                           .order_by(Evacuation.id)))


def r_evacuation_exigee(db, plan, maintenant):
    from app.modules.evacuations.models import TYPES_EVACUATION_DECLENCHEMENT, Evacuation

    if not plan.actif or plan.type_code not in TYPES_EVACUATION_DECLENCHEMENT:
        return []
    toutes = db.scalars(select(Evacuation.id).where(Evacuation.plan_id == plan.id)).first()
    if toutes is not None:
        return []  # une évacuation existe ou a existé (refusée, levée : l'humain a tranché)
    return [Constat("evacuation_exigee_absente", "evacuation_exigee_absente", {"type": plan.type_code})]


def r_evacuation_conditions(db, plan, maintenant):
    from app.modules.evacuations.models import DECIDEE
    from app.modules.hebergement.models import OccupationSite

    if not plan.actif:
        return []
    constats = []
    abri = db.scalars(select(OccupationSite.id).where(OccupationSite.plan_id == plan.id,
                                                      OccupationSite.ferme_le.is_(None))).first()
    for e in _evacuations(db, plan):
        if e.etat != DECIDEE:
            continue
        v = {"evacuation": e.id}
        if abri is None:
            constats.append(Constat("evacuation_sans_abri", f"evacuation_sans_abri:{e.id}", v, None, "evacuation", e.id))
        modules = {int(m) for m in (e.modules or []) if str(m).isdigit()}
        if MODULE_TRANSPORT not in modules:
            constats.append(Constat("evacuation_sans_transport", f"evacuation_sans_transport:{e.id}", v,
                                    MODULE_TRANSPORT, "evacuation", e.id))
        if not e.rayon_m and e.zone_id is None:
            constats.append(Constat("evacuation_sans_perimetre", f"evacuation_sans_perimetre:{e.id}", v, None,
                                    "evacuation", e.id))
    return constats


# ------------------------------------------------------------------------------------------------- modules
def _mobilises(plan):
    return [mm for mm in plan.modules if mm.libere_le is None]


def r_module_sans_point(db, plan, maintenant):
    from app.modules.plans.models import PointSituation

    if not plan.actif:
        return []
    seuil = reglage("module_sans_point", "minutes")
    avec_point = set(db.scalars(select(PointSituation.module_id).where(PointSituation.plan_id == plan.id)))
    constats = []
    for mm in _mobilises(plan):
        if (mm.etat or "engage") != "engage" or mm.module_id in avec_point:
            continue
        minutes = _minutes(mm.engage_le or mm.mobilise_le, maintenant)
        if minutes >= seuil:
            constats.append(Constat("module_sans_point", f"module_sans_point:{mm.module.numero}",
                                    {"module": mm.module.numero, "minutes": minutes}, mm.module.numero))
    return constats


def _territoires(db, plan) -> set[int]:
    from app.modules.territoires.repository import TerritoireRepository

    return set(TerritoireRepository(db).descendant_ids(plan.territoire))


def r_module_sans_responsable(db, plan, maintenant):
    from app.modules.auth.models import User

    if not plan.actif:
        return []
    territoires = _territoires(db, plan)
    roles = (RoleCode.DIRECTEUR_MODULE.value, RoleCode.RESPONSABLE_MODULE.value)
    constats = []
    for mm in _mobilises(plan):
        chefs = db.scalars(select(User).where(User.module_id == mm.module_id, User.territoire_id.in_(territoires),
                                              User.actif.is_(True))).all()
        joignables = [u for u in chefs if u.role_code in roles and (u.telephone or u.telephone2 or u.telephone_fixe)]
        if not joignables:
            constats.append(Constat("module_sans_responsable", f"module_sans_responsable:{mm.module.numero}",
                                    {"module": mm.module.numero}, mm.module.numero))
    return constats


def r_agent_deja_occupe(db, plan, maintenant):
    from app.modules.plans.models import Participation, Plan

    if not plan.actif:
        return []
    ici = db.scalars(select(Participation).where(Participation.plan_id == plan.id,
                                                 Participation.etat == "confirme")).all()
    if not ici:
        return []
    stmt = select(Participation.agent_id).join(Plan, Participation.plan_id == Plan.id).where(
        Participation.plan_id != plan.id, Participation.etat == "confirme", Plan.etat == "declenche",
        Participation.agent_id.in_([p.agent_id for p in ici]))
    if not plan.exercice:
        # Relecture des lots 0-1 (règle du 14/12) : un agent appelé en exercice reste appelable pour le réel ; sa
        # participation à un exercice n'est pas une anomalie du plan réel.
        stmt = stmt.where(Plan.exercice.is_(False))
    ailleurs = set(db.scalars(stmt))
    constats = []
    for p in sorted(ici, key=lambda p: p.id):
        if p.agent_id in ailleurs:
            # La clé porte l'identifiant de la participation, jamais le nom de l'agent.
            constats.append(Constat("agent_deja_occupe", f"agent_deja_occupe:{p.id}", {"module": p.module.numero},
                                    p.module.numero, "participation", p.id))
    return constats


# ------------------------------------------------------------------------------------------------- renforts
def r_renfort_sans_reponse(db, plan, maintenant):
    from app.modules.interventions.models import DemandeAppui, Intervention
    from app.modules.signalements.models import Signalement

    if not plan.actif:
        return []
    seuil = reglage("renfort_sans_reponse", "minutes")
    territoires = _territoires(db, plan)
    demandes = db.scalars(select(DemandeAppui).join(Intervention, DemandeAppui.intervention_id == Intervention.id)
                          .join(Signalement, Intervention.signalement_id == Signalement.id)
                          .where(Signalement.commune_id.in_(territoires), Signalement.exercice.is_not(True),
                                 DemandeAppui.etat.in_(("a_valider", "envoyee")),
                                 DemandeAppui.cree_le >= _aware(plan.declenche_le) - timedelta(hours=1))
                          .order_by(DemandeAppui.id)).all()
    constats = []
    for d in demandes:
        minutes = _minutes(d.cree_le, maintenant)
        if minutes >= seuil:
            numero = d.module_sollicite.numero if getattr(d, "module_sollicite", None) else None
            constats.append(Constat("renfort_sans_reponse", f"renfort_sans_reponse:{d.id}",
                                    {"renfort": d.id, "module": numero, "minutes": minutes}, numero, "renfort", d.id))
    return constats


# ------------------------------------------------------------------------------------------------- signalements
def r_signalements_groupes(db, plan, maintenant):
    from app.modules.interventions.models import Intervention
    from app.modules.risques.service import distance_km
    from app.modules.signalements.models import Signalement

    if not plan.actif:
        return []
    nombre = reglage("signalements_groupes", "nombre")
    rayon = reglage("signalements_groupes", "rayon_km")
    distance = reglage("signalements_groupes", "distance_intervention_km")
    heures = reglage("signalements_groupes", "heures")
    territoires = _territoires(db, plan)
    recents = db.scalars(select(Signalement).where(
        Signalement.commune_id.in_(territoires), Signalement.latitude.is_not(None), Signalement.longitude.is_not(None),
        Signalement.exercice.is_not(True),  # lot 1 : le conseiller ne lit que le réel
        Signalement.cree_le >= maintenant - timedelta(hours=heures)).order_by(Signalement.id)).all()
    if len(recents) < nombre:
        return []
    ouvertes = db.execute(select(Signalement.latitude, Signalement.longitude)
                          .join(Intervention, Intervention.signalement_id == Signalement.id)
                          .where(Intervention.fin.is_(None), Signalement.latitude.is_not(None),
                                 Signalement.exercice.is_not(True), Signalement.commune_id.in_(territoires))).all()
    # 25/12 : signalements déjà regroupés avec une alerte prise en charge (signalements/groupes.py) : rien à proposer.
    en_charge = set(db.scalars(select(Intervention.signalement_id).where(Intervention.fin.is_(None))))
    recents = [s for s in recents if (s.principal_id or s.id) not in en_charge]
    deja: set[int] = set()
    constats = []
    for s in recents:
        if s.id in deja:
            continue
        groupe = [o for o in recents if distance_km(s.latitude, s.longitude, o.latitude, o.longitude) <= rayon]
        if len(groupe) < nombre:
            continue
        if any(distance_km(s.latitude, s.longitude, lat, lon) <= distance for lat, lon in ouvertes):
            continue
        deja.update(o.id for o in groupe)
        constats.append(Constat("signalements_groupes", f"signalements_groupes:{min(o.id for o in groupe)}",
                                {"nombre": len(groupe), "rayon": rayon, "heures": heures, "distance": distance},
                                None, "signalement", min(o.id for o in groupe)))
    return constats


# ------------------------------------------------------------------------------------------------- bilan
def r_victimes_en_baisse(db, plan, maintenant):
    from app.modules.plans.models import PointSituation

    points = db.scalars(select(PointSituation).where(PointSituation.plan_id == plan.id)
                        .order_by(PointSituation.cree_le, PointSituation.id)).unique().all()
    par_module: dict[int, list] = {}
    for pt in points:
        par_module.setdefault(pt.module.numero, []).append(pt)
    constats = []
    for numero, pts in sorted(par_module.items()):
        if len(pts) < 2:
            continue
        avant, apres = pts[-2], pts[-1]
        if apres.deces < avant.deces:
            constats.append(Constat("victimes_en_baisse", f"victimes_en_baisse:{numero}:deces",
                                    {"module": numero, "colonne": "décès", "colonne_ar": COLONNES_AR["deces"],
                                     "avant": avant.deces, "apres": apres.deces}, numero, "point", apres.id))
        if apres.disparus < avant.disparus:
            retrouves = avant.disparus - apres.disparus
            ailleurs = sum(getattr(apres, c) - getattr(avant, c) for c in ("deces", "blesses", "sinistres", "heberges"))
            if ailleurs < retrouves:
                constats.append(Constat("victimes_en_baisse", f"victimes_en_baisse:{numero}:disparus",
                                        {"module": numero, "colonne": "disparus", "colonne_ar": COLONNES_AR["disparus"],
                                         "avant": avant.disparus, "apres": apres.disparus}, numero, "point", apres.id))
    return constats


def r_heberges_au_dessus(db, plan, maintenant):
    from app.modules.hebergement.models import OccupationSite, SiteHebergement

    lignes = db.execute(select(OccupationSite, SiteHebergement).join(SiteHebergement, OccupationSite.site_id ==
                                                                      SiteHebergement.id)
                        .where(OccupationSite.plan_id == plan.id, OccupationSite.ferme_le.is_(None))
                        .order_by(OccupationSite.id)).all()
    return [Constat("heberges_au_dessus", f"heberges_au_dessus:{site.id}",
                    {"occupation": occ.occupation, "capacite": site.capacite}, None, "site", site.id)
            for occ, site in lignes if site.capacite and occ.occupation > site.capacite]


def r_moyens_au_dessus(db, plan, maintenant):
    from app.modules.moyens.models import Moyen
    from app.modules.plans.models import PointSituation, PointSituationMoyen

    points = db.scalars(select(PointSituation).where(PointSituation.plan_id == plan.id)
                        .order_by(PointSituation.cree_le, PointSituation.id)).unique().all()
    derniers: dict[int, PointSituation] = {}
    for pt in points:
        derniers[pt.module_id] = pt
    if not derniers:
        return []
    lignes = db.scalars(select(PointSituationMoyen).where(
        PointSituationMoyen.point_id.in_([pt.id for pt in derniers.values()]),
        PointSituationMoyen.moyen_id.is_not(None))).all()
    engages: dict[int, int] = {}
    for ligne in lignes:
        engages[ligne.moyen_id] = engages.get(ligne.moyen_id, 0) + (ligne.quantite or 0)
    constats = []
    for moyen_id, quantite in sorted(engages.items()):
        moyen = db.get(Moyen, moyen_id)
        if moyen is not None and quantite > (moyen.quantite or 0):
            constats.append(Constat("moyens_au_dessus", f"moyens_au_dessus:{moyen_id}",
                                    {"moyen": moyen.designation, "engage": quantite, "recense": moyen.quantite or 0},
                                    None, "moyen", moyen_id))
    return constats


# ------------------------------------------------------------------------------------------------- après le plan
def r_zone_interdite_apres_levee(db, plan, maintenant):
    from app.modules.evacuations.models import Evacuation
    from app.modules.risques.models import ETAT_INTERDITE, ZoneRisque

    if plan.actif:
        return []
    zones = db.scalars(select(ZoneRisque).join(Evacuation, Evacuation.zone_id == ZoneRisque.id).where(
        Evacuation.plan_id == plan.id, ZoneRisque.etat_surveillance == ETAT_INTERDITE).distinct()).all()
    # Une zone reste interdite à juste titre si un autre plan en cours la couvre.
    from app.modules.plans.models import Plan

    autres = set(db.scalars(select(Evacuation.zone_id).join(Plan, Evacuation.plan_id == Plan.id).where(
        Plan.etat == "declenche", Plan.id != plan.id, Evacuation.zone_id.is_not(None))))
    return [Constat("zone_interdite_apres_levee", f"zone_interdite_apres_levee:{z.id}", {"zone": z.libelle}, None,
                    "zone", z.id) for z in sorted(zones, key=lambda z: z.id) if z.id not in autres]


def r_relevement_sans_mesure(db, plan, maintenant):
    from app.modules.journal.models import Journal
    from app.modules.releve.models import SuiviReleve

    if not plan.actif or plan.phase != "rehabilitation":
        return []
    passage = db.scalars(select(Journal.date).where(Journal.objet_type == "plan", Journal.objet_id == plan.id,
                                                    Journal.action == "PLAN_PHASE").order_by(Journal.id.desc())).first()
    heures = int(_minutes(passage or plan.declenche_le, maintenant) // 60)
    if heures < reglage("relevement_sans_mesure", "heures"):
        return []
    lancee = db.scalars(select(SuiviReleve.id).where(SuiviReleve.plan_id == plan.id,
                                                     or_(SuiviReleve.etat != "non_commence"))).first()
    if lancee is not None:
        return []
    return [Constat("relevement_sans_mesure", "relevement_sans_mesure", {"heures": heures})]


def r_exercice_ouvert(db, plan, maintenant):
    if not plan.actif or not plan.exercice:
        return []
    heures = int(_minutes(plan.declenche_le, maintenant) // 60)
    if heures < reglage("exercice_ouvert", "heures"):
        return []
    return [Constat("exercice_ouvert", "exercice_ouvert", {"heures": heures})]


_REGLES = (
    r_evacuation_exigee, r_evacuation_conditions, r_module_sans_point, r_renfort_sans_reponse,
    r_module_sans_responsable, r_agent_deja_occupe, r_signalements_groupes, r_victimes_en_baisse,
    r_heberges_au_dessus, r_moyens_au_dessus, r_zone_interdite_apres_levee, r_relevement_sans_mesure,
    r_exercice_ouvert,
)
