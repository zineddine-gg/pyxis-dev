"""Routes du programme annuel des exercices (L6, décret 19-59, art. 47) : l'autorité programme, lance (plan déclenché
en exercice) ou annule ; le secrétaire général lit. Correction du 11/12 (art. 47, « en concertation avec la protection
civile ») : le PCF du module 1 du territoire donne son avis, puis l'autorité arrête l'exercice avant de le lancer.
Droits et territoire contrôlés par le service."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.modules.auth.models import User
from app.modules.exercices import attendus as referentiel
from app.modules.exercices.schemas import (
    AnnulationIn,
    AttenduOut,
    AvisIn,
    DerouleOut,
    EtapeExerciceOut,
    ExerciceIn,
    ExerciceOut,
    InterruptionIn,
    LancementIn,
    SignalementExerciceOut,
)
from app.modules.exercices.bilan import BilanService
from app.modules.exercices.schemas import BilanOut, ConstatIn, ConstatOut, NoteModuleOut
from app.modules.signalements.schemas import SignalementIn
from app.modules.exercices.scenario import NATURES, ScenarioService, heure_prevue, plan_de_l_exercice
from app.modules.exercices.schemas import InjectionOut, ScenarioGenererIn, ScenarioOut, ScenarioValiderIn
from app.modules.exercices.service import ExerciceService
from app.modules.plans.service import ParametresService

router = APIRouter(prefix="/api/exercices", tags=["exercices"])

# Le PCF du module 1 lit aussi le programme de son territoire (le service refuse les autres directeurs de module).
_lecture = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_AVIS)
_programmer = require_permission(Perm.EXERCICE_PROGRAMMER)
_avis = require_permission(Perm.EXERCICE_AVIS)
# Lot 1 : le pilote est le secrétaire général (lecture) ou l'autorité (programmation), selon le réglage ; le service
# vérifie qu'il est bien le pilote de cet exercice.
_pilotage = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_PROGRAMMER)
# Suite 9, tâche 64 : le référentiel des actions attendues se lit par l'autorité et le secrétaire général (programme des
# exercices), par tous les PCF (directeurs de module) et par l'administrateur, qui règle les délais. Lecture seule : ce
# ne sont pas des données d'un territoire.
_attendus = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_AVIS, Perm.REFERENTIEL_GERER)


@router.get("", response_model=list[ExerciceOut])
def list_exercices(annee: int | None = None, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[ExerciceOut]:
    return [ExerciceOut.of(e, user) for e in ExerciceService(db).lister(user, annee)]


@router.post("", response_model=ExerciceOut, status_code=status.HTTP_201_CREATED)
def create_exercice(data: ExerciceIn, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).programmer(user, data.date_prevue, data.type_code), user)


def _minutes(db: Session) -> dict[str, int]:
    params = ParametresService(db).get()
    noms = list(referentiel.DELAIS_NOUVEAUX) + list(referentiel.DELAIS_EXISTANTS)
    return {nom: getattr(params, nom) for nom in noms if getattr(params, nom, None) is not None}


def _type_connu(type_code: str) -> str:
    if type_code not in referentiel.table_des_types():
        raise NotFoundError("Type de catastrophe inconnu.")
    return type_code


# Déclarées avant « /{exercice_id} » : sinon « attendus » serait lu comme un numéro d'exercice.
@router.get("/attendus", response_model=list[AttenduOut])
def list_expected_actions(
    type_code: str | None = None,
    module: int | None = Query(default=None, ge=1, le=13),
    phase: str | None = Query(default=None, pattern="^(urgence|rehabilitation)$"),
    db: Session = Depends(get_db),
    _: User = Depends(_attendus),
) -> list[AttenduOut]:
    """Actions attendues pendant un plan, par type, module et phase (décret 19-59, canevas ORSEC 2022, fiche 07د)."""
    if type_code is not None:
        _type_connu(type_code)
    minutes = _minutes(db)
    return [AttenduOut.of(a, minutes) for a in referentiel.attendus(type_code, module, phase)]


@router.get("/attendus/deroule/{type_code}", response_model=DerouleOut)
def expected_scenario(type_code: str, db: Session = Depends(get_db), _: User = Depends(_attendus)) -> DerouleOut:
    """Déroulé type du signalement à la levée : complet pour C1, C2 et C4, plus court pour les autres types."""
    _type_connu(type_code)
    minutes = _minutes(db)
    etapes = [AttenduOut.of(referentiel.par_code(e.code), minutes) for e in referentiel.deroule(type_code)]
    return DerouleOut(
        type_code=type_code,
        complet=type_code in referentiel.TYPES_DEROULE_COMPLET,
        modules_urgence=referentiel.modules_du_type(type_code, referentiel.URGENCE),
        modules_releve=referentiel.modules_du_type(type_code, referentiel.RELEVEMENT),
        etapes=etapes,
    )


@router.get("/notes/miennes", response_model=list[NoteModuleOut])
def my_module_notes(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[NoteModuleOut]:
    """Suite 9, tâche 65 : le PCF ou le PCO d'un module lit la note de son module dans chaque exercice terminé de son
    territoire (403 pour un autre compte)."""
    return [NoteModuleOut(**n) for n in BilanService(db).mes_notes(user)]


@router.get("/{exercice_id}", response_model=ExerciceOut)
def exercice_detail(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).get_for(exercice_id, user), user)


@router.post("/{exercice_id}/annuler", response_model=ExerciceOut)
def cancel_exercice(exercice_id: int, data: AnnulationIn, db: Session = Depends(get_db),
                    user: User = Depends(_programmer)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).annuler(exercice_id, user, data.motif, data.precision), user)


@router.post("/{exercice_id}/avis", response_model=ExerciceOut)
def give_opinion(exercice_id: int, data: AvisIn, db: Session = Depends(get_db), user: User = Depends(_avis)) -> ExerciceOut:
    """PCF de la Protection civile (module 1) du territoire de l'exercice : avis favorable, ou avec réserves précisées."""
    return ExerciceOut.of(ExerciceService(db).donner_avis(exercice_id, user, data.avis, data.precision), user)


@router.post("/{exercice_id}/avis/relancer", response_model=ExerciceOut)
def ask_opinion_again(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    """L'autorité redemande l'avis du PCF de la Protection civile tant qu'il manque (choix de l'application : exercices
    programmés avant la correction, ou PCF désigné après la programmation)."""
    return ExerciceOut.of(ExerciceService(db).relancer_avis(exercice_id, user), user)


@router.post("/{exercice_id}/arreter", response_model=ExerciceOut)
def adopt_exercice(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    """L'autorité arrête l'exercice au programme, après l'avis de la Protection civile ; seul un exercice arrêté se lance."""
    return ExerciceOut.of(ExerciceService(db).arreter(exercice_id, user), user)


@router.post("/{exercice_id}/lancer", response_model=ExerciceOut)
def launch_exercice(exercice_id: int, data: LancementIn, db: Session = Depends(get_db),
                    user: User = Depends(_pilotage)) -> ExerciceOut:
    """Lot 1 (18/12) : le pilote (secrétaire général par défaut, réglage de l'administrateur) lance l'exercice, sans
    plan ; le plan d'exercice viendra du vrai circuit, à partir du signalement de départ."""
    return ExerciceOut.of(ExerciceService(db).lancer(exercice_id, user, data.gravite), user)


@router.post("/{exercice_id}/signalements", response_model=SignalementExerciceOut,
             status_code=status.HTTP_201_CREATED)
def exercise_report(exercice_id: int, data: SignalementIn, db: Session = Depends(get_db),
                    user: User = Depends(_pilotage)) -> SignalementExerciceOut:
    """Lot 1 : le pilote envoie un signalement d'exercice (marqué exercice), routé à la Protection civile comme un vrai
    signalement."""
    return SignalementExerciceOut.of(ExerciceService(db).creer_signalement(exercice_id, user, data))


@router.get("/{exercice_id}/signalements", response_model=list[SignalementExerciceOut])
def exercise_reports(exercice_id: int, db: Session = Depends(get_db),
                     user: User = Depends(_pilotage)) -> list[SignalementExerciceOut]:
    """Lot 1 : le pilote suit les signalements qu'il a envoyés (état, sans le détail du jeu des joueurs)."""
    return [SignalementExerciceOut.of(s) for s in ExerciceService(db).signalements(exercice_id, user)]


@router.get("/{exercice_id}/chronologie", response_model=list[EtapeExerciceOut])
def exercise_timeline(exercice_id: int, db: Session = Depends(get_db),
                      user: User = Depends(_pilotage)) -> list[EtapeExerciceOut]:
    """Lot 1 : journal horodaté de l'exercice, pour le pilote (base de la note du lot 4 ; aucune note ici)."""
    return [EtapeExerciceOut.of(j) for j in ExerciceService(db).chronologie(exercice_id, user)]


@router.post("/{exercice_id}/terminer", response_model=ExerciceOut)
def end_exercice(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_pilotage)) -> ExerciceOut:
    """Lot 1 : le pilote termine l'exercice (après la levée de son plan d'exercice, s'il a été déclenché)."""
    return ExerciceOut.of(ExerciceService(db).terminer(exercice_id, user), user)


@router.post("/{exercice_id}/interrompre", response_model=ExerciceOut)
def interrupt_exercice(exercice_id: int, data: InterruptionIn = InterruptionIn(), db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ExerciceOut:
    """Relecture des lots 0-1 (règle du 14/12, choix de l'application) : l'autorité du territoire de l'exercice (ou son
    représentant en cours), invitée à l'arrêter parce que le réel passe d'abord, l'interrompt. Le service vérifie le
    droit (autorité du territoire) et l'état (plan d'exercice levé d'abord). Suite 13, tâche 102 : motif choisi dans la
    liste (sans corps de requête : le réel passe d'abord)."""
    return ExerciceOut.of(ExerciceService(db).interrompre(exercice_id, user, data.motif, data.precision), user)


# ---------------------------------------------------------------------- suite 9, tâche 65 : bilan et note


@router.get("/{exercice_id}/bilan", response_model=BilanOut)
def exercise_assessment(exercice_id: int, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)) -> BilanOut:
    """Bilan d'un exercice terminé : note calculée par des règles. L'autorité, le secrétaire général et le pilote lisent
    tout ; le PCF et le PCO d'un module ne lisent que la note de leur module (le service vérifie : 403/404/409)."""
    return BilanOut.model_validate(BilanService(db).bilan(exercice_id, user))


@router.post("/{exercice_id}/bilan/recalculer", response_model=BilanOut)
def recompute_assessment(exercice_id: int, db: Session = Depends(get_db),
                         user: User = Depends(_pilotage)) -> BilanOut:
    """Le pilote recalcule la note (après un constat, ou après un changement des poids par l'administrateur)."""
    return BilanOut.model_validate(BilanService(db).recalculer(exercice_id, user))


@router.get("/{exercice_id}/constats", response_model=list[ConstatOut])
def manual_checks(exercice_id: int, db: Session = Depends(get_db),
                  user: User = Depends(_pilotage)) -> list[ConstatOut]:
    """Actions que la machine ne voit pas dans les tables : le pilote constate si elles sont faites."""
    return [ConstatOut(**c) for c in BilanService(db).lister_constats(exercice_id, user)]


@router.post("/{exercice_id}/constats", response_model=list[ConstatOut])
def record_manual_check(exercice_id: int, data: ConstatIn, db: Session = Depends(get_db),
                        user: User = Depends(_pilotage)) -> list[ConstatOut]:
    return [ConstatOut(**c) for c in BilanService(db).constater(exercice_id, user, data.code, data.fait)]


# ---------------------------------------------------------------------- suite 9, tâche 68 : scénario de l'exercice


def _scenario_out(db: Session, exercice, scenario) -> ScenarioOut:
    from app.modules.exercices.scenario import _passage_releve

    contenu = scenario.contenu or {}
    service = ScenarioService(db)
    injections = service.injections(exercice) if scenario.statut == "valide" else []
    passage = _passage_releve(db, plan_de_l_exercice(db, exercice)) if injections else None
    if injections:
        evenements = [InjectionOut(id=i.id, ordre=i.ordre, phase=i.phase, nature=i.nature, nature_fr=NATURES[i.nature][0],
                                   nature_ar=NATURES[i.nature][1], minutes=i.minutes, parametres=i.parametres or {},
                                   statut=i.statut, raison=i.raison or "",
                                   heure_prevue=heure_prevue(i, exercice, passage), injectee_le=i.injectee_le)
                      for i in injections]
    else:
        evenements = [InjectionOut(ordre=n, phase=e["phase"], nature=e["nature"], nature_fr=NATURES[e["nature"]][0],
                                   nature_ar=NATURES[e["nature"]][1], minutes=e["minutes"],
                                   parametres={k: v for k, v in e.items() if k in ("reseau", "motif")},
                                   statut="prevue" if scenario.statut != "rejete" else "annulee")
                      for n, e in enumerate(contenu.get("evenements") or [], start=1)]
    return ScenarioOut(
        exercice_id=exercice.id, scenario_id=scenario.id, statut=scenario.statut, source=contenu.get("source", "regles"),
        type_code=exercice.type_code, modules_cibles=contenu.get("modules_cibles") or {},
        modules_retires=contenu.get("modules_retires") or [], etapes_ecartees=contenu.get("etapes_ecartees") or 0,
        signalement_depart=contenu.get("signalement_depart") or {}, resume_ia=contenu.get("resume_ia") or {},
        evenements=evenements, demarre_le=exercice.demarre_le, cree_le=scenario.cree_le, valide_le=scenario.valide_le,
    )


@router.post("/{exercice_id}/scenario", response_model=ScenarioOut, status_code=status.HTTP_201_CREATED)
def generate_scenario(exercice_id: int, data: ScenarioGenererIn, db: Session = Depends(get_db),
                      user: User = Depends(_pilotage)) -> ScenarioOut:
    """Le pilote fait générer le scénario de cet exercice (type, territoire et modules du programme). Sans réponse du
    service d'IA, le serveur écrit un scénario par règles."""
    exercice, scenario = ScenarioService(db).generer(exercice_id, user, data.langue)
    return _scenario_out(db, exercice, scenario)


@router.get("/{exercice_id}/scenario", response_model=ScenarioOut)
def read_scenario(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_pilotage)) -> ScenarioOut:
    """Le pilote relit le scénario et suit ses événements (les joueurs ne le voient jamais)."""
    exercice, scenario = ScenarioService(db).lire(exercice_id, user)
    return _scenario_out(db, exercice, scenario)


@router.post("/{exercice_id}/scenario/valider", response_model=ScenarioOut)
def validate_scenario(exercice_id: int, data: ScenarioValiderIn, db: Session = Depends(get_db),
                      user: User = Depends(_pilotage)) -> ScenarioOut:
    exercice, scenario = ScenarioService(db).valider(exercice_id, user, data.approuver, data.commune_id)
    return _scenario_out(db, exercice, scenario)


@router.post("/{exercice_id}/demarrer", response_model=ScenarioOut)
def start_scenario(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_pilotage)) -> ScenarioOut:
    """« Démarrer » : signalement de départ d'exercice (route du lot 1), puis événements prévus à l'heure."""
    exercice, scenario = ScenarioService(db).demarrer(exercice_id, user)
    return _scenario_out(db, exercice, scenario)
