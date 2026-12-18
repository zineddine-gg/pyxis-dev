"""Routes de la suite 9, tâche 67b : réseaux (modules 6, 9, 11), distribution (modules 5 et 9), santé en chiffres
(module 3), dégâts (module 13). Les droits sont contrôlés dans les services (403 / 404 / 409)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.outils_metier.models_terrain import (
    CONSIGNES_EAU,
    EVAC_EN_ROUTE,
    MODULE_DEGATS,
    MODULE_SANTE,
    MODULES_DISTRIBUTION,
    MODULES_RESEAUX,
    NATURES_DISTRIBUTION,
)
from app.modules.outils_metier.schemas_terrain import (
    CorrectionDegatIn,
    DegatIn,
    DegatOut,
    DegatsPlanOut,
    DistributionIn,
    DistributionOut,
    DistributionsPlanOut,
    EtatDistributionIn,
    EtatReseauIn,
    EvacuationSanitaireIn,
    EvacuationSanitaireOut,
    HopitalIn,
    HopitalOut,
    PlacesIn,
    RapportDegatsIn,
    RapportDegatsOut,
    ReseauIn,
    ReseauOut,
    ReseauxPlanOut,
    SantePlanOut,
    reseaux_du_module,
)
from app.modules.outils_metier.service_terrain import (
    DegatsService,
    DistributionService,
    ReseauService,
    SanteService,
    totaux_degats,
)

router = APIRouter(tags=["Outils métier des modules (67b)"])


# ---------------------------------------------------------------- réseaux (modules 6, 9, 11)


@router.get("/api/plans/{plan_id}/reseaux", response_model=ReseauxPlanOut)
def list_networks(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ReseauxPlanOut:
    service = ReseauService(db)
    plan, reseaux = service.du_plan(plan_id, user)
    numero = service.acces.du_module(user, plan, MODULES_RESEAUX, actif=True) if plan.actif else None
    return ReseauxPlanOut(plan_id=plan.id, exercice=bool(plan.exercice), reseaux_ecriture=reseaux_du_module(numero),
                          consignes_eau=CONSIGNES_EAU, reseaux=[ReseauOut.of(r) for r in reseaux])


@router.post("/api/plans/{plan_id}/reseaux", response_model=ReseauOut, status_code=status.HTTP_201_CREATED)
def create_network_state(plan_id: int, data: ReseauIn, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)) -> ReseauOut:
    return ReseauOut.of(ReseauService(db).creer(plan_id, user, data.reseau, data.secteur, data.etat, data.qualite,
                                                data.foyers_touches))


@router.post("/api/reseaux/{reseau_id}/etat", response_model=ReseauOut)
def update_network_state(reseau_id: int, data: EtatReseauIn, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)) -> ReseauOut:
    return ReseauOut.of(ReseauService(db).changer(reseau_id, user, data.etat, data.qualite, data.foyers_touches))


# ---------------------------------------------------------------- distribution (modules 5 et 9)


@router.get("/api/plans/{plan_id}/distributions", response_model=DistributionsPlanOut)
def list_distributions(plan_id: int, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)) -> DistributionsPlanOut:
    service = DistributionService(db)
    plan, points = service.du_plan(plan_id, user)
    numero = service.acces.du_module(user, plan, MODULES_DISTRIBUTION, actif=True) if plan.actif else None
    natures = [code for code, n in NATURES_DISTRIBUTION.items() if numero in n["modules"]]
    return DistributionsPlanOut(plan_id=plan.id, exercice=bool(plan.exercice), module_numero=numero,
                                natures_ecriture=natures, points=[DistributionOut.of(p) for p in points])


@router.post("/api/plans/{plan_id}/distributions", response_model=DistributionOut, status_code=status.HTTP_201_CREATED)
def create_distribution(plan_id: int, data: DistributionIn, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)) -> DistributionOut:
    return DistributionOut.of(DistributionService(db).creer(plan_id, user, data.nom, data.nature, data.latitude,
                                                            data.longitude))


@router.post("/api/distributions/{point_id}/etat", response_model=DistributionOut)
def update_distribution(point_id: int, data: EtatDistributionIn, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)) -> DistributionOut:
    return DistributionOut.of(DistributionService(db).changer(point_id, user, data.ouvert, data.personnes_servies))


# ---------------------------------------------------------------- santé (module 3), en chiffres


@router.get("/api/plans/{plan_id}/sante", response_model=SantePlanOut)
def health_overview(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> SantePlanOut:
    service = SanteService(db)
    plan, hopitaux, evacs = service.du_plan(plan_id, user)
    return SantePlanOut(
        plan_id=plan.id, exercice=bool(plan.exercice),
        peut_ecrire=service.acces.peut_ecrire(user, plan, (MODULE_SANTE,)),
        lits_total=sum(h.lits_total for h in hopitaux), lits_libres=sum(h.lits_libres for h in hopitaux),
        blesses_en_route=sum(e.blesses for e in evacs if e.etat == EVAC_EN_ROUTE),
        hopitaux=[HopitalOut.of(h) for h in hopitaux], evacuations=[EvacuationSanitaireOut.of(e) for e in evacs],
    )


@router.post("/api/plans/{plan_id}/sante/hopitaux", response_model=HopitalOut, status_code=status.HTTP_201_CREATED)
def add_hospital(plan_id: int, data: HopitalIn, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)) -> HopitalOut:
    return HopitalOut.of(SanteService(db).ajouter_hopital(plan_id, user, data.etablissement, data.lits_total,
                                                          data.lits_libres))


@router.post("/api/sante/hopitaux/{hopital_id}/places", response_model=HopitalOut)
def update_beds(hopital_id: int, data: PlacesIn, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)) -> HopitalOut:
    return HopitalOut.of(SanteService(db).places(hopital_id, user, data.lits_total, data.lits_libres))


@router.post("/api/plans/{plan_id}/sante/evacuations", response_model=EvacuationSanitaireOut,
             status_code=status.HTTP_201_CREATED)
def medical_evacuation(plan_id: int, data: EvacuationSanitaireIn, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)) -> EvacuationSanitaireOut:
    return EvacuationSanitaireOut.of(SanteService(db).evacuer(plan_id, user, data.hopital_id, data.depart, data.blesses))


@router.post("/api/sante/evacuations/{evacuation_id}/arriver", response_model=EvacuationSanitaireOut)
def medical_evacuation_arrived(evacuation_id: int, db: Session = Depends(get_db),
                               user: User = Depends(get_current_user)) -> EvacuationSanitaireOut:
    return EvacuationSanitaireOut.of(SanteService(db).arriver(evacuation_id, user))


# ---------------------------------------------------------------- dégâts (module 13)


@router.get("/api/plans/{plan_id}/degats", response_model=DegatsPlanOut)
def list_damage(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DegatsPlanOut:
    service = DegatsService(db)
    plan, lignes, rapports = service.du_plan(plan_id, user)
    return DegatsPlanOut(
        plan_id=plan.id, exercice=bool(plan.exercice),
        peut_ecrire=service.acces.peut_ecrire(user, plan, (MODULE_DEGATS,)), totaux=totaux_degats(lignes),
        lignes=[DegatOut.of(d) for d in lignes], rapports=[RapportDegatsOut.of(r) for r in rapports],
    )


@router.post("/api/plans/{plan_id}/degats", response_model=DegatOut, status_code=status.HTTP_201_CREATED)
def add_damage(plan_id: int, data: DegatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DegatOut:
    return DegatOut.of(DegatsService(db).ajouter(plan_id, user, data.lieu, data.categorie, data.gravite, data.nombre,
                                                 data.cout_estime))


@router.post("/api/degats/{degat_id}", response_model=DegatOut)
def correct_damage(degat_id: int, data: CorrectionDegatIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)) -> DegatOut:
    return DegatOut.of(DegatsService(db).corriger(degat_id, user, data.gravite, data.nombre, data.cout_estime))


@router.post("/api/plans/{plan_id}/degats/rapport", response_model=RapportDegatsOut, status_code=status.HTTP_201_CREATED)
def submit_damage_report(plan_id: int, data: RapportDegatsIn, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)) -> RapportDegatsOut:
    return RapportDegatsOut.of(DegatsService(db).remettre(plan_id, user, data.observation))
