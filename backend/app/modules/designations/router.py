"""Routes de l'OC-10 : semestres, désignations (SG → directeur → suppléants et agents), historique, avis, horloge de
démonstration (administrateur, seulement si le serveur est lancé avec DEMO_HORLOGE=true)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, get_own_account, require_permission, require_permission_ou_preparation
from app.core.access.permissions import Perm, RoleCode
from app.core.database import atomic, get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.auth.models import User
from app.modules.designations import historique, horloge
from app.modules.designations.bascule import CycleService
from app.modules.designations.models import AvisPeriode, Periode
from app.modules.designations.schemas import (
    AvancerIn,
    AvisOut,
    BasculeIn,
    BasculeOut,
    CandidatOut,
    DesignationOut,
    DesignerIn,
    EtatOut,
    HorlogeActionOut,
    HorlogeOut,
    MonEquipeOut,
    PeriodeCode,
    PeriodeHistoriqueOut,
    PeriodeOut,
    PlanDeclencheOut,
    PlanOrsecPeriodeOut,
    PreparationOut,
    ReprendreIn,
    ReprendreOut,
    NonReprise,
    RetirerIn,
    RoleDesigne,
    UniteOut,
)
from app.modules.designations.service import DesignationService, de
from app.modules.journal.service import journaliser
from app.modules.territoires.models import Territoire

periodes_router = APIRouter(prefix="/api/periodes", tags=["Semestres ORSEC"])
designations_router = APIRouter(prefix="/api/designations", tags=["Désignations"])
horloge_router = APIRouter(prefix="/api/admin/horloge", tags=["Semestres ORSEC"])

_historique = require_permission(Perm.HISTORIQUE_LIRE)
_designation = require_permission_ou_preparation(Perm.DESIGNATION_DIRECTEUR, Perm.DESIGNATION_EQUIPE)
_equipe = require_permission_ou_preparation(Perm.DESIGNATION_EQUIPE)
_sg = require_permission(Perm.DESIGNATION_DIRECTEUR)
_horloge = require_permission(Perm.HORLOGE_DEMO)


# ---------------------------------------------------------------------- semestres


@periodes_router.get("/etat", response_model=EtatOut)
def etat(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> EtatOut:
    """Semestre en cours, prochain semestre, fenêtre de préparation (bandeau du SG) et mode démonstration."""
    from app.modules.redaction.models import PlanOrsec

    cycle = horloge.cycle(db)
    en_cours, prochaine = horloge.periode_en_cours(db), horloge.periode_prochaine(db)
    ouverte = horloge.fenetre_ouverte(db)
    preparation = None
    if ouverte:
        plan_etat = None
        if user.role_code in (RoleCode.SECRETAIRE_GENERAL, RoleCode.PRESIDENT_APC, RoleCode.WALI) and user.territoire_id is not None:
            plan_etat = db.scalar(select(PlanOrsec.etat).where(
                PlanOrsec.territoire_id == user.territoire_id, PlanOrsec.periode_id == prochaine.id)
                .order_by(PlanOrsec.version.desc()).limit(1))
        preparation = PreparationOut(ouverte=True, periode=PeriodeOut.of(prochaine), echeance=prochaine.debut,
                                     plan_etat=plan_etat)
    return EtatOut(aujourdhui=horloge.aujourdhui(db), mode_demo=horloge.mode_demo(), horloge_avancee=bool(cycle.horloge_avancee),
                   en_cours=PeriodeOut.of(en_cours), prochaine=PeriodeOut.of(prochaine), fenetre_ouverte=ouverte,
                   preparation=preparation)


@periodes_router.get("", response_model=list[PeriodeHistoriqueOut])
def list_periodes(territoire_id: int | None = None, db: Session = Depends(get_db),
                  user: User = Depends(_historique)) -> list[PeriodeHistoriqueOut]:
    """Semestres connus (récent d'abord) avec le plan ORSEC et les plans déclenchés du territoire du lecteur (ou d'un
    territoire de son périmètre). Le contenu des plans se lit par les routes existantes, avec leurs droits."""
    from app.modules.plans.models import Plan
    from app.modules.rapports.models import RapportLevee
    from app.modules.redaction.models import ETATS_PLAN, PlanOrsec

    horloge.periode_prochaine(db)
    cible = territoire_id if territoire_id is not None else user.territoire_id
    if cible not in historique.perimetre(db, user):
        cible = None
    territoire = db.get(Territoire, cible) if cible else None
    lignes = []
    for p in db.scalars(select(Periode).order_by(Periode.debut.desc())):
        plan_orsec, declenches = None, []
        if cible is not None:
            plan = db.scalar(select(PlanOrsec).where(PlanOrsec.territoire_id == cible, PlanOrsec.periode_id == p.id)
                             .order_by(PlanOrsec.version.desc()).limit(1))
            if plan is not None:
                plan_orsec = PlanOrsecPeriodeOut(id=plan.id, version=plan.version, etat=plan.etat,
                                                 etat_libelle=ETATS_PLAN.get(plan.etat, plan.etat), arrete_numero=plan.arrete_numero)
            for plan in db.scalars(select(Plan).where(Plan.territoire_id == cible, Plan.periode_id == p.id).order_by(Plan.id)):
                rapport_id = db.scalar(select(RapportLevee.id).where(RapportLevee.plan_id == plan.id))
                declenches.append(PlanDeclencheOut(id=plan.id, reference=plan.reference, libelle=plan.libelle,
                                                   exercice=plan.exercice, declenche_le=plan.declenche_le,
                                                   leve_le=plan.leve_le, rapport_id=rapport_id))
        lignes.append(PeriodeHistoriqueOut(periode=PeriodeOut.of(p), territoire_id=cible,
                                           territoire_nom=territoire.nom if territoire else None,
                                           plan_orsec=plan_orsec, plans_declenches=declenches))
    return lignes


@periodes_router.get("/avis", response_model=list[AvisOut])
def list_avis(type: str | None = None, periode_id: int | None = None, territoire_id: int | None = None,
              db: Session = Depends(get_db), user: User = Depends(_historique)) -> list[AvisOut]:
    """Rappels et signalements du périmètre du lecteur : plans non remis, reconductions, bascules reportées."""
    territoires = historique.perimetre(db, user)
    if territoire_id is not None:
        territoires &= {territoire_id}
    if not territoires:
        return []
    stmt = select(AvisPeriode).where(AvisPeriode.territoire_id.in_(territoires))
    if type:
        stmt = stmt.where(AvisPeriode.type == type)
    if periode_id is not None:
        stmt = stmt.where(AvisPeriode.periode_id == periode_id)
    return [AvisOut.of(a) for a in db.scalars(stmt.order_by(AvisPeriode.cree_le.desc(), AvisPeriode.id.desc()).limit(500))]


# ---------------------------------------------------------------------- désignations


@designations_router.get("/unites", response_model=list[UniteOut])
def unites(periode: PeriodeCode = "en_cours", db: Session = Depends(get_db), user: User = Depends(_sg)) -> list[UniteOut]:
    """Les 13 modules du territoire du SG pour ce semestre."""
    _, lignes = DesignationService(db).unites(user, periode)
    return [UniteOut.of(l) for l in lignes]


@designations_router.get("/candidats", response_model=list[CandidatOut])
def candidats(role: RoleDesigne, periode: PeriodeCode = "en_cours", module_id: int | None = None, q: str | None = None,
              db: Session = Depends(get_db), user: User = Depends(_designation)) -> list[CandidatOut]:
    """Comptes que l'on peut désigner à ce rôle (exactement ceux que la désignation accepterait)."""
    return [CandidatOut.of(u) for u in DesignationService(db).candidats(user, role, periode, module_id, q)]


@designations_router.post("", response_model=DesignationOut, status_code=status.HTTP_201_CREATED)
def designer(data: DesignerIn, db: Session = Depends(get_db), user: User = Depends(_designation)) -> DesignationOut:
    d = DesignationService(db).designer(user, data.compte_id, data.role_code, data.periode, data.module_id, data.territoire_id)
    return DesignationOut.of(d)


@designations_router.post("/reprendre", response_model=ReprendreOut)
def reprendre(data: ReprendreIn, db: Session = Depends(get_db), user: User = Depends(_designation)) -> ReprendreOut:
    """Un clic : reprendre pour le prochain semestre les directeurs actuels (SG) ou l'équipe actuelle (directeur)."""
    creees, non = DesignationService(db).reprendre_equipe(user, data.periode)
    return ReprendreOut(creees=[DesignationOut.of(d) for d in creees], non_reprises=[NonReprise(**n) for n in non])


@designations_router.post("/{designation_id}/retirer", response_model=DesignationOut)
def retirer(designation_id: int, data: RetirerIn, db: Session = Depends(get_db),
            user: User = Depends(_designation)) -> DesignationOut:
    return DesignationOut.of(DesignationService(db).retirer(user, designation_id, data.motif))


@designations_router.post("/{designation_id}/bascule-suppleant", response_model=BasculeOut)
def bascule_suppleant(designation_id: int, data: BasculeIn, db: Session = Depends(get_db),
                      user: User = Depends(_sg)) -> BasculeOut:
    """Le directeur ne peut plus exercer (décès, cessation de fonctions…) : le wali ou le P/APC du territoire passe le
    commandement à son suppléant n° 1. Seule exception à l'équipe figée du semestre."""
    service = DesignationService(db)
    b = service.basculer_suppleant(user, designation_id, data.motif, data.precision)
    return BasculeOut.of(b, service.get(b.nouvelle_id))


@designations_router.get("/mon-equipe", response_model=MonEquipeOut)
def mon_equipe(periode: PeriodeCode | None = None, db: Session = Depends(get_db), user: User = Depends(_equipe)) -> MonEquipeOut:
    return MonEquipeOut.of(DesignationService(db).mon_equipe(user, periode))


@designations_router.get("/moi", response_model=list[DesignationOut])
def mes_designations(db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> list[DesignationOut]:
    """Chacun lit ses désignations (récent d'abord), même un compte sans rôle."""
    return [DesignationOut.of(d) for d in historique.designations_de(db, user.id)]


@designations_router.get("/historique", response_model=list[DesignationOut])
def historique_designations(periode_id: int | None = None, module_id: int | None = None, q: str | None = None,
                            territoire_id: int | None = None, compte_id: int | None = None,
                            db: Session = Depends(get_db),
                            user: User = Depends(_historique)) -> list[DesignationOut]:
    return [DesignationOut.of(d) for d in historique.du_perimetre(db, user, periode_id, module_id, q, territoire_id,
                                                                    compte_id)]


# ---------------------------------------------------------------------- horloge de démonstration


def _etat_horloge(db: Session) -> HorlogeOut:
    cycle = horloge.cycle(db)
    en_cours, prochaine = horloge.periode_en_cours(db), horloge.periode_prochaine(db)
    aujourdhui = horloge.aujourdhui(db)
    return HorlogeOut(
        active=horloge.mode_demo(), date_reelle=horloge.date_reelle(), date_simulee=cycle.date_simulee,
        aujourdhui=aujourdhui, en_cours=PeriodeOut.of(en_cours), prochaine=PeriodeOut.of(prochaine),
        fenetre_ouverte=horloge.fenetre_ouverte(db), horloge_avancee=bool(cycle.horloge_avancee),
        preparation_date=prochaine.fenetre_debut if prochaine.fenetre_debut > aujourdhui else None,
    )


def _exiger_mode_demo() -> None:
    # Vérifié dans la route, après la permission : un compte non administrateur reçoit toujours 403.
    if not horloge.mode_demo():
        raise NotFoundError("Mode démonstration de l'horloge désactivé sur ce serveur.")


def _exiger_prochaine(db: Session, data: AvancerIn):
    prochaine = horloge.periode_prochaine(db)
    if (data.vers.annee, data.vers.semestre) != prochaine.cle:
        raise ConflictError(f"L'horloge est déjà en {horloge.periode_en_cours(db).libelle} : rechargez la page.")
    return prochaine


@horloge_router.get("", response_model=HorlogeOut)
def get_horloge(db: Session = Depends(get_db), _: User = Depends(_horloge)) -> HorlogeOut:
    """Toujours 200 ; « active » faux quand le mode démonstration est désactivé (le front cache la carte)."""
    return _etat_horloge(db)


@horloge_router.post("/avancer", response_model=HorlogeActionOut)
def avancer(data: AvancerIn, db: Session = Depends(get_db), admin: User = Depends(_horloge)) -> HorlogeActionOut:
    """Avance au premier jour du prochain semestre et applique la vraie règle de bascule (la même que la tâche)."""
    _exiger_mode_demo()
    with atomic(db):
        cycle = horloge.verrouiller_cycle(db)
        prochaine = _exiger_prochaine(db, data)
        cycle.date_simulee = prochaine.debut
        cycle.horloge_avancee = True
        journaliser(db, admin, "HORLOGE_DEMO", "periode", prochaine.id, operation="avancer", date=prochaine.debut.isoformat())
    rapport = CycleService(db).appliquer()
    return HorlogeActionOut(horloge=_etat_horloge(db), rapport=rapport,
                            message=f"Horloge avancée au {prochaine.debut.strftime('%d/%m/%Y')} : {prochaine.libelle} "
                                    f"a basculé (même règle que la bascule automatique).")


@horloge_router.post("/preparation", response_model=HorlogeActionOut)
def preparation(data: AvancerIn, db: Session = Depends(get_db), admin: User = Depends(_horloge)) -> HorlogeActionOut:
    """Facultatif : avance au début de la préparation du prochain semestre (montre le rappel au SG)."""
    _exiger_mode_demo()
    with atomic(db):
        cycle = horloge.verrouiller_cycle(db)
        prochaine = _exiger_prochaine(db, data)
        cible = prochaine.fenetre_debut
        if cible <= horloge.aujourdhui(db):
            raise ConflictError(f"La préparation {de(prochaine.libelle)} est déjà ouverte.")
        cycle.date_simulee = cible
        cycle.horloge_avancee = True
        journaliser(db, admin, "HORLOGE_DEMO", "periode", prochaine.id, operation="preparation", date=cible.isoformat())
    rapport = CycleService(db).appliquer()
    return HorlogeActionOut(horloge=_etat_horloge(db), rapport=rapport,
                            message=f"Horloge avancée au {cible.strftime('%d/%m/%Y')} : la préparation "
                                    f"{de(prochaine.libelle)} est ouverte.")


@horloge_router.post("/reelle", response_model=HorlogeActionOut)
def reelle(db: Session = Depends(get_db), admin: User = Depends(_horloge)) -> HorlogeActionOut:
    """Rétablit l'horloge réelle. Ce qui a basculé reste (la règle ne revient jamais en arrière)."""
    _exiger_mode_demo()
    with atomic(db):
        cycle = horloge.verrouiller_cycle(db)
        cycle.date_simulee = None
        journaliser(db, admin, "HORLOGE_DEMO", "periode", None, operation="reelle", date=horloge.date_reelle().isoformat())
    return HorlogeActionOut(horloge=_etat_horloge(db),
                            message="Horloge réelle rétablie. Les désignations déjà basculées restent ; pour rejouer la "
                                    "démonstration, repartez d'une copie de la base.")
