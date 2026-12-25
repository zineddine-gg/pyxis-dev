"""Accès aux données agrégées KPI.

Ce module lit depuis les tables existantes (signalements, interventions, plans,
modules mobilisés, moyens) sans créer de nouvelles tables ni modifier le schéma.
Les regroupements par période sont faits en Python : ils restent ainsi portables
entre PostgreSQL (développement, production) et SQLite (tests).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.interventions.models import ACTIVES, Intervention
from app.modules.moyens.models import Moyen
from app.modules.organismes.models import Module, Organisme
from app.modules.plans.models import ModuleMobilise, Plan
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import GRAVITES, Statut
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes, territoires_couverts

LIBELLES_GRAVITE: dict[int | None, str] = {**GRAVITES, None: "Non qualifié"}
ORDRE_GRAVITE: list[int | None] = [1, 2, 3, 4, None]

TYPES_MOYEN: dict[str, str] = {
    "vehicule": "Véhicule",
    "engin": "Engin",
    "materiel": "Matériel",
    "equipe": "Équipe",
    "medical": "Médical",
}
ORDRE_TYPE_MOYEN: list[str] = list(TYPES_MOYEN)


@dataclass(frozen=True)
class Filtres:
    """Filtres facultatifs du tableau de bord.

    ``commune_id``, ``type_code`` et ``evenement`` s'appliquent aux signalements, aux
    interventions et aux plans. ``type_moyen`` ne concerne que le bloc « moyens de secours ».
    """

    commune_id: int | None = None
    type_code: str | None = None
    evenement: str | None = None
    type_moyen: str | None = None


# ------------------------------------------------------------------ périmètre / périodes


def _perimetre(db: Session, user, concernes: bool = False) -> set[int] | None:
    """Territoires du compte. ``None`` signifie « tout » (compte sans territoire, ex. national)."""
    territoire = getattr(user, "territoire", None)
    if territoire is None:
        return None
    return territoires_concernes(db, user) if concernes else territoires_couverts(db, user)


def _bornes(debut: datetime, fin: datetime, granularite: str) -> list[datetime]:
    """Première borne de chaque intervalle (heure / jour / semaine) de la période."""
    if granularite == "heure":
        courant = debut.replace(minute=0, second=0, microsecond=0)
        pas = timedelta(hours=1)
    elif granularite == "semaine":
        courant = (debut - timedelta(days=debut.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        pas = timedelta(weeks=1)
    else:  # jour
        courant = debut.replace(hour=0, minute=0, second=0, microsecond=0)
        pas = timedelta(days=1)

    bornes: list[datetime] = []
    while courant <= fin and len(bornes) < 5000:
        bornes.append(courant)
        courant += pas
    if not bornes:
        bornes.append(courant)
    return bornes


def _cle(moment: datetime, granularite: str) -> str:
    """Clé lisible d'une date pour un intervalle donné."""
    if granularite == "heure":
        return moment.strftime("%Y-%m-%d %H:00")
    if granularite == "semaine":
        annee, semaine, _ = moment.isocalendar()
        return f"{annee}-W{semaine:02d}"
    return moment.strftime("%Y-%m-%d")


def _cles(bornes: list[datetime], granularite: str) -> list[str]:
    return [_cle(borne, granularite) for borne in bornes]


# ------------------------------------------------------------------ filtres


def _conditions_signalement(db: Session, user, filtres: Filtres) -> list:
    """Conditions communes aux signalements (périmètre du compte + filtres de l'écran)."""
    # Lot 1 (18/12, choix de l'application) : un signalement d'exercice (et son intervention) n'entre jamais dans les
    # indicateurs du réel.
    conditions = [Signalement.exercice.is_not(True)]
    perimetre = _perimetre(db, user)
    if perimetre is not None:
        conditions.append(Signalement.commune_id.in_(perimetre))
    if filtres.commune_id is not None:
        conditions.append(Signalement.commune_id == filtres.commune_id)
    if filtres.type_code:
        conditions.append(Signalement.type_code == filtres.type_code)
    if filtres.evenement:
        conditions.append(Signalement.categorie == filtres.evenement)
    return conditions


def _territoires_du_plan(db: Session, commune_id: int) -> set[int]:
    """La commune et ses niveaux supérieurs : un plan de wilaya couvre aussi la commune."""
    repo = TerritoireRepository(db)
    territoire = repo.get(commune_id)
    if territoire is None:
        return set()
    return {territoire.id} | {ancetre.id for ancetre in repo.ancestors(territoire)}


def _conditions_plan(db: Session, user, filtres: Filtres, reels: bool = False) -> list:
    """Conditions communes aux plans (périmètre du compte + filtres de l'écran). Lot 1 (18/12, choix de
    l'application) : `reels` écarte les plans d'exercice (ils n'entrent pas dans les indicateurs du réel)."""
    conditions = [Plan.exercice.is_not(True)] if reels else []
    perimetre = _perimetre(db, user, concernes=True)
    if perimetre is not None:
        conditions.append(Plan.territoire_id.in_(perimetre))
    if filtres.commune_id is not None:
        couverts = _territoires_du_plan(db, filtres.commune_id) or {-1}
        conditions.append(Plan.territoire_id.in_(couverts))
    if filtres.type_code:
        conditions.append(Plan.type_code == filtres.type_code)
    return conditions


def _conditions_moyen(db: Session, user, filtres: Filtres) -> list:
    """Conditions du bloc « disponibilité des moyens de secours »."""
    # L4 (tâche C) : les réserves de la wilaya (loi 24-04, art. 77 à 79) ne sont pas des moyens de secours des modules
    # (choix de l'application) : elles ne comptent pas dans ce bloc.
    conditions = [Moyen.type != "reserve"]
    perimetre = _perimetre(db, user)
    if perimetre is not None:
        conditions.append(Moyen.territoire_id.in_(perimetre))
    if filtres.commune_id is not None:
        conditions.append(Moyen.territoire_id == filtres.commune_id)
    if filtres.type_moyen:
        conditions.append(Moyen.type == filtres.type_moyen)
    return conditions


# ------------------------------------------------------------------ lecture de base


def _signalements(
    db: Session, user, debut: datetime, fin: datetime, filtres: Filtres | None = None
) -> list:
    """Signalements de la période : (id, cree_le, statut, gravite, module_id, principal_id)."""
    filtres = filtres or Filtres()
    requete = select(
        Signalement.id,
        Signalement.cree_le,
        Signalement.statut,
        Signalement.gravite,
        Signalement.module_id,
        Signalement.principal_id,
    ).where(
        Signalement.cree_le >= debut,
        Signalement.cree_le <= fin,
        *_conditions_signalement(db, user, filtres),
    )
    return list(db.execute(requete).all())


def _interventions(
    db: Session, user, debut: datetime, fin: datetime, filtres: Filtres | None = None
) -> list:
    """Interventions commencées dans la période : (signalement_id, debut, etat, module_id)."""
    filtres = filtres or Filtres()
    signalements_filtres = select(Signalement.id).where(
        *_conditions_signalement(db, user, filtres)
    )
    requete = select(
        Intervention.signalement_id,
        Intervention.debut,
        Intervention.etat,
        Intervention.module_id,
    ).where(
        Intervention.debut >= debut,
        Intervention.debut <= fin,
        Intervention.signalement_id.in_(signalements_filtres),
    )
    return list(db.execute(requete).all())


# Suite, tâche 10 : intervalle de rafraîchissement du tableau de bord pendant une crise. Choix de l'application (la
# carte et les tableaux du plan se rafraîchissent toutes les 15 s, D44 ; les KPI agrègent plus et changent moins vite).
RAFRAICHISSEMENT_CRISE_SECONDES = 30


def plans_en_cours(db: Session, user) -> dict:
    """Plans déclenchés dans le périmètre du compte (sans les filtres de l'écran : une crise n'importe où dans le
    périmètre suffit), réels et exercices comptés séparément."""
    conditions = [Plan.etat == "declenche", *_conditions_plan(db, user, Filtres())]
    lignes = db.execute(select(Plan.exercice, func.count(Plan.id)).where(*conditions).group_by(Plan.exercice)).all()
    comptes = {bool(exercice): nombre for exercice, nombre in lignes}
    return {
        "plans_actifs": comptes.get(False, 0),
        "exercices_actifs": comptes.get(True, 0),
        "rafraichissement_secondes": RAFRAICHISSEMENT_CRISE_SECONDES,
    }


def _modules_mobilises_actifs(
    db: Session, user, filtres: Filtres | None = None
) -> list:
    """Modules mobilisés sur un plan encore déclenché : (module_id, nom)."""
    filtres = filtres or Filtres()
    requete = (
        select(ModuleMobilise.module_id, Module.nom)
        .join(Plan, ModuleMobilise.plan_id == Plan.id)
        .join(Module, ModuleMobilise.module_id == Module.id)
        .where(
            Plan.etat == "declenche",
            ModuleMobilise.libere_le.is_(None),
            *_conditions_plan(db, user, filtres, reels=True),
        )
        .distinct()
    )
    return list(db.execute(requete).all())


def _delais_par_signalement(signalements: list, interventions: list) -> dict[int, float]:
    """Délai (minutes) entre la création du signalement et sa première intervention."""
    cree_le = {s.id: s.cree_le for s in signalements}
    premier_debut: dict[int, datetime] = {}
    for signalement_id, debut, _etat, _module in interventions:
        if signalement_id not in cree_le:
            continue
        if signalement_id not in premier_debut or debut < premier_debut[signalement_id]:
            premier_debut[signalement_id] = debut

    delais: dict[int, float] = {}
    for signalement_id, debut in premier_debut.items():
        minutes = (debut - cree_le[signalement_id]).total_seconds() / 60.0
        if minutes >= 0:
            delais[signalement_id] = minutes
    return delais


# ------------------------------------------------------------------ résumé


def resume(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    granularite: str = "jour",
    filtres: Filtres | None = None,
) -> dict:
    """Calcule le résumé global KPI pour la période et le périmètre donnés."""
    filtres = filtres or Filtres()
    signalements = _signalements(db, user, debut, fin, filtres)
    interventions = _interventions(db, user, debut, fin, filtres)

    total = len(signalements)
    confirmes = sum(1 for s in signalements if s.statut == Statut.CONFIRME)
    rejetes = sum(1 for s in signalements if s.statut == Statut.REJETE)
    non_verifies = sum(1 for s in signalements if s.statut == Statut.NON_VERIFIE)
    actives = sum(1 for i in interventions if i.etat in ACTIVES)

    delais = _delais_par_signalement(signalements, interventions)
    moyenne = round(sum(delais.values()) / len(delais), 1) if delais else 0.0
    # Une catastrophe signalée six fois et prise en charge une fois est prise en charge : on compte les alertes des
    # signalements de la période, même si le premier témoin date d'avant.
    alertes = {s.principal_id or s.id for s in signalements}
    prises = set(db.scalars(select(Intervention.signalement_id).where(
        Intervention.signalement_id.in_(alertes), Intervention.debut <= fin)))
    taux = round((len(prises) / len(alertes) * 100) if alertes else 0.0, 1)

    modules_mobilises = len(
        {module_id for module_id, _nom in _modules_mobilises_actifs(db, user, filtres)}
    )

    return {
        "signalements_total": total,
        "signalements_crees": total,
        "signalements_confirmes": confirmes,
        "signalements_rejetes": rejetes,
        "signalements_non_verifies": non_verifies,
        "interventions_actives": actives,
        "modules_mobilises": modules_mobilises,
        "temps_reponse_moyen_minutes": moyenne,
        "taux_prise_charge": taux,
    }


# ------------------------------------------------------------------ séries temporelles


def series_signalements(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    granularite: str = "jour",
    filtres: Filtres | None = None,
) -> list[dict]:
    """Signalements par période."""
    bornes = _bornes(debut, fin, granularite)
    cles = _cles(bornes, granularite)
    comptes: dict[str, int] = {cle: 0 for cle in cles}
    for signalement in _signalements(db, user, debut, fin, filtres):
        cle = _cle(signalement.cree_le, granularite)
        if cle in comptes:
            comptes[cle] += 1
    return [{"periode": cle, "total": comptes[cle]} for cle in cles]


def series_decision(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    granularite: str = "jour",
    filtres: Filtres | None = None,
) -> list[dict]:
    """Confirmations et rejets par période."""
    bornes = _bornes(debut, fin, granularite)
    cles = _cles(bornes, granularite)
    comptes = {cle: {"confirmes": 0, "rejetees": 0} for cle in cles}
    for signalement in _signalements(db, user, debut, fin, filtres):
        cle = _cle(signalement.cree_le, granularite)
        if cle not in comptes:
            continue
        if signalement.statut == Statut.CONFIRME:
            comptes[cle]["confirmes"] += 1
        elif signalement.statut == Statut.REJETE:
            comptes[cle]["rejetees"] += 1
    return [{"periode": cle, **comptes[cle]} for cle in cles]


def series_gravite(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    granularite: str = "jour",
    filtres: Filtres | None = None,
) -> list[dict]:
    """Répartition des gravités par période (g1 à g4, plus non qualifié)."""
    bornes = _bornes(debut, fin, granularite)
    cles = _cles(bornes, granularite)
    comptes = {
        cle: {"g1": 0, "g2": 0, "g3": 0, "g4": 0, "non_qualifie": 0} for cle in cles
    }
    for signalement in _signalements(db, user, debut, fin, filtres):
        cle = _cle(signalement.cree_le, granularite)
        if cle not in comptes:
            continue
        gravite = signalement.gravite
        if gravite in (1, 2, 3, 4):
            comptes[cle][f"g{int(gravite)}"] += 1
        else:
            comptes[cle]["non_qualifie"] += 1
    return [{"periode": cle, **comptes[cle]} for cle in cles]


def series_temps_reponse(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    granularite: str = "jour",
    filtres: Filtres | None = None,
) -> list[dict]:
    """Temps de réponse moyen par période (une mesure par signalement pris en charge)."""
    bornes = _bornes(debut, fin, granularite)
    cles = _cles(bornes, granularite)
    signalements = _signalements(db, user, debut, fin, filtres)
    interventions = _interventions(db, user, debut, fin, filtres)
    delais = _delais_par_signalement(signalements, interventions)

    cree_le = {s.id: s.cree_le for s in signalements}
    cumuls: dict[str, float] = {cle: 0.0 for cle in cles}
    nombres: dict[str, int] = {cle: 0 for cle in cles}
    for signalement_id, minutes in delais.items():
        cle = _cle(cree_le[signalement_id], granularite)
        if cle in cumuls:
            cumuls[cle] += minutes
            nombres[cle] += 1

    return [
        {
            "periode": cle,
            "moyenne_minutes": round(cumuls[cle] / nombres[cle], 1) if nombres[cle] else 0.0,
            "nombre": nombres[cle],
        }
        for cle in cles
    ]


def series_mobilisation(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    granularite: str = "jour",
    filtres: Filtres | None = None,
) -> list[dict]:
    """Modules distincts mobilisés par période de déclenchement."""
    filtres = filtres or Filtres()
    bornes = _bornes(debut, fin, granularite)
    cles = _cles(bornes, granularite)

    requete = (
        select(Plan.declenche_le, ModuleMobilise.module_id)
        .select_from(Plan)
        .join(ModuleMobilise, ModuleMobilise.plan_id == Plan.id)
        .where(
            Plan.declenche_le >= debut,
            Plan.declenche_le <= fin,
            *_conditions_plan(db, user, filtres, reels=True),
        )
    )

    modules_par_cle: dict[str, set[int]] = defaultdict(set)
    for declenche_le, module_id in db.execute(requete).all():
        cle = _cle(declenche_le, granularite)
        if cle in cles:
            modules_par_cle[cle].add(module_id)

    return [{"periode": cle, "modules_mobilises": len(modules_par_cle[cle])} for cle in cles]


# ------------------------------------------------------------------ répartitions


def repartition_gravite(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    filtres: Filtres | None = None,
) -> list[dict]:
    """Répartition globale des gravités sur la période."""
    comptes = {gravite: 0 for gravite in ORDRE_GRAVITE}
    for signalement in _signalements(db, user, debut, fin, filtres):
        gravite = signalement.gravite if signalement.gravite in (1, 2, 3, 4) else None
        comptes[gravite] += 1
    total = sum(comptes.values())
    return [
        {
            "gravite": gravite,
            "libelle": LIBELLES_GRAVITE[gravite],
            "total": comptes[gravite],
            "pourcentage": round(comptes[gravite] / total * 100, 1) if total else 0.0,
        }
        for gravite in ORDRE_GRAVITE
    ]


def modules_detail(
    db: Session,
    user,
    debut: datetime,
    fin: datetime,
    filtres: Filtres | None = None,
) -> list[dict]:
    """Détail par module : signalements traités et interventions de la période."""
    filtres = filtres or Filtres()
    noms: dict[int, str] = {}
    for module_id, nom in _modules_mobilises_actifs(db, user, filtres):
        noms[module_id] = nom or f"Module {module_id}"

    par_module_signalements: dict[int, int] = defaultdict(int)
    for signalement in _signalements(db, user, debut, fin, filtres):
        if signalement.module_id is not None:
            par_module_signalements[signalement.module_id] += 1
            noms.setdefault(signalement.module_id, f"Module {signalement.module_id}")

    par_module_interventions: dict[int, int] = defaultdict(int)
    for intervention in _interventions(db, user, debut, fin, filtres):
        if intervention.module_id is not None:
            par_module_interventions[intervention.module_id] += 1
            noms.setdefault(intervention.module_id, f"Module {intervention.module_id}")

    return sorted(
        (
            {
                "module_id": module_id,
                "module_nom": nom,
                "signalements": par_module_signalements.get(module_id, 0),
                "interventions": par_module_interventions.get(module_id, 0),
            }
            for module_id, nom in noms.items()
        ),
        key=lambda module: (-module["signalements"], module["module_nom"]),
    )


# ------------------------------------------------------------------ moyens de secours


def _taux(disponibles: int, total: int) -> float:
    return round((disponibles / total) * 100, 1) if total else 0.0


def _bloc_moyens() -> dict:
    return {
        "total": 0,
        "disponibles": 0,
        "engages": 0,
        "indisponibles": 0,
        "taux_disponibilite": 0.0,
    }


def _ajouter_etat(bloc: dict, etat: str, quantite: int) -> None:
    bloc["total"] += quantite
    if etat == "disponible":
        bloc["disponibles"] += quantite
    elif etat == "engage":
        bloc["engages"] += quantite
    elif etat == "indisponible":
        bloc["indisponibles"] += quantite


def moyens_disponibilite(
    db: Session, user, filtres: Filtres | None = None
) -> dict:
    """Disponibilité actuelle des moyens de secours (véhicules, engins, matériels…).

    C'est un instantané : la période du tableau de bord ne s'applique pas à ce bloc.
    Les filtres commune et type de moyen, eux, s'appliquent.
    """
    filtres = filtres or Filtres()
    conditions = _conditions_moyen(db, user, filtres)

    lignes = db.execute(
        select(Moyen.type, Moyen.etat, func.coalesce(func.sum(Moyen.quantite), 0))
        .where(*conditions)
        .group_by(Moyen.type, Moyen.etat)
    ).all()

    total = _bloc_moyens()
    par_type: dict[str, dict] = {
        type_: {"type": type_, "libelle": TYPES_MOYEN.get(type_, type_.title()), **_bloc_moyens()}
        for type_ in ORDRE_TYPE_MOYEN
    }
    for type_, etat, quantite in lignes:
        valeur = int(quantite or 0)
        bloc = par_type.setdefault(
            type_, {"type": type_, "libelle": TYPES_MOYEN.get(type_, type_.title()), **_bloc_moyens()}
        )
        _ajouter_etat(bloc, etat, valeur)
        _ajouter_etat(total, etat, valeur)

    for bloc in par_type.values():
        bloc["taux_disponibilite"] = _taux(bloc["disponibles"], bloc["total"])
    total["taux_disponibilite"] = _taux(total["disponibles"], total["total"])

    lignes_module = db.execute(
        select(
            Module.id,
            Module.numero,
            Module.nom,
            Organisme.module,
            Moyen.etat,
            func.coalesce(func.sum(Moyen.quantite), 0),
        )
        .select_from(Moyen)
        .join(Organisme, Moyen.organisme_id == Organisme.id)
        .outerjoin(Module, Organisme.module_id == Module.id)
        .where(*conditions)
        .group_by(Module.id, Module.numero, Module.nom, Organisme.module, Moyen.etat)
    ).all()

    blocs_modules: dict[tuple[int, str], dict] = {}
    for module_id, numero, nom, module_libelle, etat, quantite in lignes_module:
        identifiant = module_id or 0
        libelle = nom or module_libelle or "Autres"
        bloc = blocs_modules.setdefault(
            (identifiant, libelle),
            {
                "module_id": identifiant,
                "module_numero": numero or 0,
                "module_nom": libelle,
                **_bloc_moyens(),
            },
        )
        _ajouter_etat(bloc, etat, int(quantite or 0))

    for bloc in blocs_modules.values():
        bloc["taux_disponibilite"] = _taux(bloc["disponibles"], bloc["total"])

    types = [
        par_type[type_]
        for type_ in ORDRE_TYPE_MOYEN
        if par_type[type_]["total"] > 0 or filtres.type_moyen == type_
    ]

    return {
        **total,
        "par_type": types,
        "par_module": sorted(
            blocs_modules.values(),
            key=lambda bloc: (-bloc["total"], bloc["module_numero"], bloc["module_nom"]),
        ),
    }
