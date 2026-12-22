"""Routes de la suite 9, tâche 67a : outils métier des modules 4, 7, 12, 2 et 8. Les droits sont contrôlés dans les
services (403 / 404 / 409)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.evacuations.models import Evacuation
from app.modules.outils_metier.models import (
    CONSIGNES_AXE,
    CONSIGNES_PAR_ETAT,
    MODULE_COMMUNICATION,
    MODULE_HEBERGEMENT,
    MODULE_TRANSPORT,
    MODULES_AXES,
    MOTIFS_ANNULATION_ROTATION,
    MOTIFS_REFUS_COMMUNIQUE,
)
from app.modules.outils_metier.schemas import (
    AxeCitoyenOut,
    AxeIn,
    AxeOut,
    AxesPlanOut,
    CommuniqueCitoyenOut,
    CommuniqueIn,
    CommuniqueOut,
    CommuniquesPlanOut,
    DroitOutil,
    DroitsOutilsOut,
    EtatAxeIn,
    LienEvacuationIn,
    LienEvacuationOut,
    MotifIn,
    OutilsCitoyenOut,
    RotationIn,
    RotationOut,
    RotationsPlanOut,
    SiteCitoyenOut,
    modeles,
)
from app.modules.outils_metier.acces import AccesOutils
from app.modules.outils_metier.models_terrain import (
    MODULE_DEGATS,
    MODULE_SANTE,
    MODULES_DISTRIBUTION,
    MODULES_RESEAUX,
)
from app.modules.outils_metier.schemas_terrain import DistributionCitoyenOut, EauCitoyenOut
from app.modules.outils_metier.service import (
    AxeService,
    CommuniqueService,
    EvacuationSiteService,
    OutilsCitoyenService,
    RotationService,
    consigne_axe,
)
from app.modules.plans.destinataires import conduit_plan

router = APIRouter(tags=["Outils métier des modules"])


# ---------------------------------------------------------------- droits (onglets du plan)


@router.get("/api/plans/{plan_id}/outils/droits", response_model=DroitsOutilsOut)
def tools_rights(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DroitsOutilsOut:
    """Onglets des outils métier montrés à ce compte (mêmes règles que les routes de chaque outil)."""
    acces = AccesOutils(db)
    plan = acces.plan(plan_id, user)

    def droit(lecture: tuple[int, ...], ecriture: tuple[int, ...]) -> DroitOutil:
        return DroitOutil(lire=acces.peut_lire(user, plan, lecture), ecrire=acces.peut_ecrire(user, plan, ecriture))

    return DroitsOutilsOut(
        plan_id=plan.id, communiques=droit((MODULE_COMMUNICATION,), (MODULE_COMMUNICATION,)),
        valider_communiques=plan.actif and conduit_plan(user, plan, db), axes=droit(MODULES_AXES, MODULES_AXES),
        rotations=droit((MODULE_TRANSPORT, MODULE_HEBERGEMENT), (MODULE_TRANSPORT,)),
        evacuations_sites=droit((MODULE_HEBERGEMENT, MODULE_TRANSPORT), (MODULE_HEBERGEMENT,)),
        reseaux=droit(MODULES_RESEAUX, MODULES_RESEAUX), distributions=droit(MODULES_DISTRIBUTION, MODULES_DISTRIBUTION),
        sante=droit((MODULE_SANTE,), (MODULE_SANTE,)), degats=droit((MODULE_DEGATS,), (MODULE_DEGATS,)),
    )


# ---------------------------------------------------------------- communiqués (module 4)


@router.get("/api/plans/{plan_id}/communiques", response_model=CommuniquesPlanOut)
def list_communiques(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> CommuniquesPlanOut:
    service = CommuniqueService(db)
    plan, communiques = service.du_plan(plan_id, user)
    return CommuniquesPlanOut(
        plan_id=plan.id, exercice=bool(plan.exercice),
        peut_rediger=plan.actif and service.acces.du_module(user, plan, (MODULE_COMMUNICATION,), actif=True) is not None,
        peut_valider=plan.actif and conduit_plan(user, plan, db), modeles=modeles(),
        motifs_refus=MOTIFS_REFUS_COMMUNIQUE, communiques=[CommuniqueOut.of(c) for c in communiques],
    )


@router.post("/api/plans/{plan_id}/communiques", response_model=CommuniqueOut, status_code=status.HTTP_201_CREATED)
def draft_communique(plan_id: int, data: CommuniqueIn, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)) -> CommuniqueOut:
    return CommuniqueOut.of(CommuniqueService(db).rediger(plan_id, user, data.modele_code, data.champs, data.sms))


@router.post("/api/communiques/{communique_id}/valider", response_model=CommuniqueOut)
def validate_communique(communique_id: int, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)) -> CommuniqueOut:
    return CommuniqueOut.of(CommuniqueService(db).valider(communique_id, user))


@router.post("/api/communiques/{communique_id}/refuser", response_model=CommuniqueOut)
def refuse_communique(communique_id: int, data: MotifIn, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)) -> CommuniqueOut:
    return CommuniqueOut.of(CommuniqueService(db).refuser(communique_id, user, data.motif_code, data.precision))


# ---------------------------------------------------------------- axes (modules 2 et 8)


@router.get("/api/plans/{plan_id}/axes", response_model=AxesPlanOut)
def list_axes(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AxesPlanOut:
    service = AxeService(db)
    plan, axes = service.du_plan(plan_id, user)
    numero = service.acces.du_module(user, plan, MODULES_AXES, actif=True) if plan.actif else None
    return AxesPlanOut(
        plan_id=plan.id, exercice=bool(plan.exercice), peut_ecrire=numero is not None, module_numero=numero,
        consignes=CONSIGNES_AXE, consignes_par_etat={k: list(v) for k, v in CONSIGNES_PAR_ETAT.items()},
        axes=[AxeOut.of(a) for a in axes],
    )


@router.post("/api/plans/{plan_id}/axes", response_model=AxeOut, status_code=status.HTTP_201_CREATED)
def create_axe(plan_id: int, data: AxeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AxeOut:
    return AxeOut.of(AxeService(db).creer(plan_id, user, data.nom, data.points, data.etat, data.deviation,
                                          data.consigne_code))


@router.post("/api/axes/{axe_id}/etat", response_model=AxeOut)
def update_axe(axe_id: int, data: EtatAxeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AxeOut:
    return AxeOut.of(AxeService(db).changer(axe_id, user, data.etat, data.deviation, data.consigne_code))


# ---------------------------------------------------------------- rotations (module 12)


@router.get("/api/plans/{plan_id}/rotations", response_model=RotationsPlanOut)
def list_rotations(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RotationsPlanOut:
    service = RotationService(db)
    plan, rotations = service.du_plan(plan_id, user)
    return RotationsPlanOut(
        plan_id=plan.id, exercice=bool(plan.exercice),
        peut_ecrire=plan.actif and service.acces.du_module(user, plan, (MODULE_TRANSPORT,), actif=True) is not None,
        motifs_annulation=MOTIFS_ANNULATION_ROTATION, rotations=[RotationOut.of(r) for r in rotations],
    )


@router.post("/api/plans/{plan_id}/rotations", response_model=RotationOut, status_code=status.HTTP_201_CREATED)
def create_rotation(plan_id: int, data: RotationIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> RotationOut:
    return RotationOut.of(RotationService(db).creer(plan_id, user, data.site_id, data.evacuation_id, data.depart,
                                                    data.personnes, data.vehicules))


@router.post("/api/rotations/{rotation_id}/partir", response_model=RotationOut)
def start_rotation(rotation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RotationOut:
    return RotationOut.of(RotationService(db).avancer(rotation_id, user, "en_route"))


@router.post("/api/rotations/{rotation_id}/arriver", response_model=RotationOut)
def end_rotation(rotation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RotationOut:
    return RotationOut.of(RotationService(db).avancer(rotation_id, user, "arrivee"))


@router.post("/api/rotations/{rotation_id}/annuler", response_model=RotationOut)
def cancel_rotation(rotation_id: int, data: MotifIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> RotationOut:
    return RotationOut.of(RotationService(db).annuler(rotation_id, user, data.motif_code, data.precision))


# ---------------------------------------------------------------- évacuation → site (module 7)


@router.get("/api/plans/{plan_id}/evacuations-sites", response_model=list[LienEvacuationOut])
def list_links(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[LienEvacuationOut]:
    _plan, liens = EvacuationSiteService(db).du_plan(plan_id, user)
    return [LienEvacuationOut.of(lien, db.get(Evacuation, lien.evacuation_id)) for lien in liens]


@router.post("/api/plans/{plan_id}/hebergement/{site_id}/evacuations", response_model=LienEvacuationOut,
             status_code=status.HTTP_201_CREATED)
def link_evacuation(plan_id: int, site_id: int, data: LienEvacuationIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> LienEvacuationOut:
    lien = EvacuationSiteService(db).lier(plan_id, site_id, user, data.evacuation_id, data.personnes_prevues)
    return LienEvacuationOut.of(lien, db.get(Evacuation, lien.evacuation_id))


@router.post("/api/evacuations-sites/{lien_id}/retirer", status_code=status.HTTP_204_NO_CONTENT)
def unlink_evacuation(lien_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    EvacuationSiteService(db).retirer(lien_id, user)


# ---------------------------------------------------------------- citoyen


@router.get("/api/situation/outils", response_model=OutilsCitoyenOut)
def citizen_tools(commune_id: int | None = None, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)) -> OutilsCitoyenOut:
    """Ce qui concerne le citoyen dans sa commune : communiqués envoyés, sites ouverts, axes fermés ou déviés avec leur
    consigne. Plans réels seulement."""
    communiques, sites, axes, eau, distributions = OutilsCitoyenService(db).pour(user, commune_id)
    return OutilsCitoyenOut(
        communiques=[CommuniqueCitoyenOut(id=c.id, reference=c.reference, texte_fr=c.texte_fr, texte_ar=c.texte_ar,
                                          envoye_le=c.decide_le) for c in communiques],
        sites=[SiteCitoyenOut.of(s, o) for s, o in sites],
        axes=[AxeCitoyenOut(id=a.id, nom=a.nom, points=a.points or [], etat=a.etat, deviation=a.deviation or "",
                            consigne_fr=consigne_axe(a.consigne_code)["fr"],
                            consigne_ar=consigne_axe(a.consigne_code)["ar"]) for a in axes],
        eau=[EauCitoyenOut.of(r) for r in eau], distributions=[DistributionCitoyenOut.of(p) for p in distributions],
    )
