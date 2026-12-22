"""Routes de la chaîne ORSEC : plans, demandes, territoires en alerte, appels des agents, paramètres."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.pagination import Page
from app.core.piece_jointe import piece_jointe
from app.modules.auth.models import User
from app.modules.interventions.schemas import EnvoiAgent, RenfortOut
from app.modules.organismes.autorites import titre_autorite
from app.modules.plans.demandes import DemandeService
from app.modules.plans.engagement import EngagementService
from app.modules.plans.main_courante import MainCouranteService
from app.modules.plans.points_situation import PointSituationService
from app.modules.plans.points_superieurs import ECART_MINUTES, PointSuperieurService, destinataire_libelle, point_pdf
from app.modules.plans.rappels import RappelService
from app.modules.plans.alerte_autorite import AlerteAutoriteService
from app.modules.plans.schemas import (
    AlerteCitoyenOut,
    AlerteRaison,
    AgentSansReponseOut,
    AgentsSansReponseOut,
    AlerteTerritoireOut,
    AppelOut,
    BilanOut,
    CategorieMainCourante,
    CompteRenduRetardOut,
    ComptesRendusRetardOut,
    DemandeIn,
    DemandeOut,
    EffectifModuleOut,
    EffectifsOut,
    EntreeMainCouranteOut,
    MainCouranteOut,
    EngagementIn,
    GraviteIn,
    MiseEnAttenteIn,
    MissionProposeeOut,
    ModuleBesoinOptionOut,
    MotifIn,
    MoyenRecenseOut,
    OccupationHebergementOut,
    OptionsPointOut,
    ParametresIn,
    ParametresOut,
    ParticipantOut,
    PhaseIn,
    PlanIn,
    PlanCitoyenOut,
    PlanOut,
    PlanPublicOut,
    PlanRef,
    SituationAgentOut,
    SituationCompteRenduOut,
    SituationInterventionOut,
    SituationModuleOut,
    PointSituationIn,
    PointSituationOut,
    PointSuperieurIn,
    PointSuperieurOut,
    PointsSuperieursPlanOut,
    RelanceAgentsIn,
    RelanceAgentsOut,
    SituationOut,
    SituationPubliqueOut,
    TableauSituationOut,
    TraitementIn,
    TraitementOut,
)
from app.modules.plans.destinataires import par_autorite_englobante
from app.modules.plans.service import ParametresService, PlanService
from app.modules.rapports.service import PHASES_LIBELLE, RapportService
from app.modules.signalements.referentiels import CATEGORIES
from app.modules.territoires.schemas import TerritoireRef

plans_router = APIRouter(prefix="/api/plans", tags=["Plans ORSEC"])
demandes_router = APIRouter(prefix="/api/demandes", tags=["Demandes de déclenchement"])
alertes_router = APIRouter(prefix="/api/alertes-territoires", tags=["Plans ORSEC"])
participations_router = APIRouter(tags=["Appels des agents"])
parametres_router = APIRouter(prefix="/api/admin/parametres", tags=["Administration"])
situation_router = APIRouter(prefix="/api/situation", tags=["Citoyen"])
# OC-13 C5 (D41) : points de situation reçus par le wali ou le ministre, ou envoyés au nom de l'autorité du plan.
points_superieurs_router = APIRouter(prefix="/api/points-superieurs", tags=["Plans ORSEC"])

_lecture = require_permission(Perm.PLAN_LIRE)
_autorite = require_permission(Perm.PLAN_DECLENCHER)


class _ServicesDeListe:
    """Suite 4, tâche 30 (TESTS_DE_CHARGE.md, § 7, point 5) : services et réglages lus une fois pour toute une liste
    de plans (au lieu d'une fois par plan). Les règles de lecture ne changent pas : ce sont les mêmes contrôles,
    faits avec les mêmes services, partagés le temps de la requête."""

    def __init__(self, service: PlanService) -> None:
        from app.modules.demandes_pcf.decisions import DecisionPcfService
        from app.modules.demandes_pcf.messages import MessagePcfService

        self.rapports = RapportService(service.db)
        self.params = service.repo.parametres()
        self.messages = MessagePcfService(service.db)
        self.decisions = DecisionPcfService(service.db)
        self.decisions.points = self.messages.points  # territoires du compte calculés une fois
        self.engagement = EngagementService(service.db)
        # Suite 9, tâche 66
        from app.modules.demandes_pc.service import DemandePcService, PreparationService

        self.preparation = PreparationService(service.db)
        self.demandes_pc = DemandePcService(service.db)
        self.preparation.acces.points = self.demandes_pc.acces.points = self.messages.points


def _plan_out(service: PlanService, user: User, plan, liste: _ServicesDeListe | None = None) -> PlanOut:
    from app.modules.demandes_pcf.decisions import DecisionPcfService
    from app.modules.demandes_pcf.messages import MessagePcfService

    if liste is not None:
        rapports, params, messages, decisions, engagement = (
            liste.rapports, liste.params, liste.messages, liste.decisions, liste.engagement
        )
    else:
        rapports, params = RapportService(service.db), service.repo.parametres()
        messages, decisions, engagement = (
            MessagePcfService(service.db), DecisionPcfService(service.db), EngagementService(service.db)
        )
    out = PlanOut.of(
        plan, service.peut_gerer(user, plan), rapports.suivi_levee(plan),
        pilotables=engagement.modules_pilotables(user, plan),
        # L1 : délais des points de situation de ce plan (rythme : gravité et phase).
        params=params,
        # L4 : l'onglet « Messages des PCF » n'est montré qu'à ceux que le serveur laisse lire le fil.
        peut_lire_messages_pcf=messages.peut_lire(user, plan),
        # Suite 3 : le wali décide sur un plan communal rattaché à son plan de wilaya, sans le lever.
        peut_lever=service.peut_lever(user, plan),
        par_autorite_englobante=par_autorite_englobante(user, plan, service.db) is not None,
        # Suite, tâche 8 : l'onglet « Décisions des PCF », de même.
        peut_lire_decisions_pcf=decisions.peut_lire(user, plan),
    )
    # Suite 9, tâche 66 : onglets « Préparation des modules » et « Demandes de la Protection civile ».
    if liste is not None:
        preparation, demandes_pc = liste.preparation, liste.demandes_pc
    else:
        from app.modules.demandes_pc.service import DemandePcService, PreparationService

        preparation, demandes_pc = PreparationService(service.db), DemandePcService(service.db)
    out.peut_lire_preparation = preparation.peut_lire(user, plan)
    out.peut_lire_demandes_pc = demandes_pc.peut_lire(user, plan)
    return out


# ---------------------------------------------------------------------- plans


@plans_router.get("", response_model=list[PlanOut])
def list_plans(
    etat: str | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> list[PlanOut]:
    service = PlanService(db)
    liste = _ServicesDeListe(service)
    return [_plan_out(service, user, p, liste) for p in service.list(user, etat, page.limit, page.offset)]


@plans_router.get("/actifs", response_model=list[PlanOut])
def active_plans(db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[PlanOut]:
    service = PlanService(db)
    liste = _ServicesDeListe(service)
    return [_plan_out(service, user, p, liste) for p in service.actifs(user)]


@plans_router.post("", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
def trigger(data: PlanIn, db: Session = Depends(get_db), user: User = Depends(_autorite)) -> PlanOut:
    """L'autorité déclenche le plan de son niveau sur son territoire. L1 : un plan par type de catastrophe ; un plan
    actif du même type sur le territoire : 409."""
    service = PlanService(db)
    evacuation = data.evacuation.model_dump() if data.evacuation is not None else None
    return _plan_out(service, user, service.declencher(user, data.type_code, data.motif, data.exercice,
                                                      gravite=data.gravite, evacuation=evacuation,
                                                      evacuation_exigee=True))


@plans_router.get("/{plan_id}", response_model=PlanOut)
def plan_detail(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> PlanOut:
    service = PlanService(db)
    return _plan_out(service, user, service.get_for(plan_id, user))


@plans_router.post("/{plan_id}/phase", response_model=PlanOut)
def change_phase(plan_id: int, data: PhaseIn, db: Session = Depends(get_db), user: User = Depends(_autorite)) -> PlanOut:
    service = PlanService(db)
    return _plan_out(service, user, service.changer_phase(plan_id, data.phase, user))


# L1 (11/12) : la route du module supplémentaire (OC-13 C6, D42 : POST /{plan_id}/modules) est retirée.


@plans_router.post("/{plan_id}/gravite", response_model=PlanOut)
def change_severity(plan_id: int, data: GraviteIn, db: Session = Depends(get_db), user: User = Depends(_autorite)) -> PlanOut:
    """L1 : l'autorité du plan (ou son représentant) le passe en gravité critique ou normale, avec un motif prédéfini.
    Le rythme des points de situation suit (plans/delais.py)."""
    service = PlanService(db)
    return _plan_out(service, user, service.changer_gravite(plan_id, data.gravite, user, data.motif_code, data.precision))


@plans_router.post("/{plan_id}/modules/{numero}/engager", response_model=PlanOut)
def engage_module(
    plan_id: int, numero: int, data: EngagementIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> PlanOut:
    """L1 : le PCF du module (territoire du plan) l'engage sur le terrain, avec un motif prédéfini."""
    plan = EngagementService(db).engager(plan_id, numero, user, data.motif_code, data.precision)
    return _plan_out(PlanService(db), user, plan)


@plans_router.post("/{plan_id}/modules/{numero}/attente", response_model=PlanOut)
def standby_module(
    plan_id: int, numero: int, data: MiseEnAttenteIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> PlanOut:
    """L1 : le PCF remet son module en attente (aucun agent encore sur le terrain), avec un motif prédéfini."""
    plan = EngagementService(db).mettre_en_attente(plan_id, numero, user, data.motif_code, data.precision)
    return _plan_out(PlanService(db), user, plan)


@plans_router.post("/{plan_id}/lever", response_model=PlanOut)
def lift(plan_id: int, data: MotifIn, db: Session = Depends(get_db), user: User = Depends(_autorite)) -> PlanOut:
    service = PlanService(db)
    return _plan_out(service, user, service.lever(plan_id, user, data.motif))


@plans_router.get("/{plan_id}/effectifs", response_model=EffectifsOut)
def staffing(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.EFFECTIFS_LIRE)),
) -> EffectifsOut:
    plan, modules = PlanService(db).effectifs(plan_id, user)
    out = []
    for entry in modules:
        agents = entry["agents"]
        out.append(
            EffectifModuleOut(
                numero=entry["module"].numero,
                nom=entry["module"].nom,
                autorite=titre_autorite(entry["module"].numero, plan.niveau),
                mobilise=entry["mobilise"],
                etat=entry.get("etat"),
                appeles=sum(1 for p in agents if p.etat == "appele"),
                confirmes=sum(1 for p in agents if p.etat == "confirme"),
                indisponibles=sum(1 for p in agents if p.etat == "indisponible"),
                liberes=sum(1 for p in agents if p.etat == "libere"),
                agents=[
                    ParticipantOut(
                        participation_id=p.id,
                        agent=p.agent.nom_complet,
                        telephone=p.agent.telephone,
                        commune=p.agent.territoire.nom if p.agent.territoire else None,
                        etat=p.etat,
                        appele_le=p.appele_le,
                        confirme_le=p.confirme_le,
                    )
                    for p in sorted(agents, key=lambda p: p.agent.nom_complet)
                ],
            )
        )
    return EffectifsOut(
        plan=PlanRef.of(plan),
        total_appeles=sum(len(m.agents) for m in out),
        total_confirmes=sum(m.confirmes for m in out),
        modules=out,
    )


@plans_router.get("/{plan_id}/tableau-situation", response_model=TableauSituationOut)
def situation_tableau(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> TableauSituationOut:
    """Tableau de situation du PCF (D38) : par module mobilisé, interventions, agents, renforts, missions,
    comptes rendus et dernier bilan. L'autorité y accède aussi ; le PCF ne voit que si son module est mobilisé."""
    plan, modules = PlanService(db).tableau_situation(plan_id, user)
    # Suite 11, tâche 88 : modules dont le point de situation est en retard (tri par urgence à l'écran).
    en_retard = PointSituationService(db).modules_en_retard(plan)
    return TableauSituationOut(
        plan=PlanRef.of(plan),
        libelle=plan.libelle,
        phase=plan.phase,
        etat=plan.etat,
        exercice=plan.exercice,
        declenche_le=plan.declenche_le,
        modules=[
            SituationModuleOut(
                numero=entry["module"].numero,
                nom=entry["module"].nom,
                autorite=titre_autorite(entry["module"].numero, plan.niveau),
                mobilise=entry["mobilise"],
                etat=entry["etat"],
                engage_le=entry["engage_le"],
                mobilise_le=entry["mobilise_le"],
                libere_le=entry["libere_le"],
                appeles=sum(1 for p in entry["agents"] if p.etat == "appele"),
                confirmes=sum(1 for p in entry["agents"] if p.etat == "confirme"),
                agents=[
                    SituationAgentOut(
                        id=p.id,
                        nom=p.agent.nom_complet,
                        telephone=p.agent.telephone,
                        commune=p.agent.territoire.nom if p.agent.territoire else None,
                        etat=p.etat,
                    )
                    for p in entry["agents"]
                ],
                interventions=[
                    SituationInterventionOut(
                        id=i.id,
                        reference=i.reference,
                        etat=i.etat,
                        debut=i.debut,
                        commune=i.signalement.commune,
                        categorie=CATEGORIES.get(i.signalement.categorie, i.signalement.categorie),
                        gravite=i.signalement.gravite,
                    )
                    for i in entry["interventions"]
                ],
                renforts=[RenfortOut.of(a) for a in entry["renforts"]],
                comptes_rendus=[
                    SituationCompteRenduOut(
                        id=c.id,
                        phase=c.phase,
                        etat=c.etat,
                        remis_le=c.remis_le,
                        actions=c.actions,
                        ressources_humaines=c.ressources_humaines,
                        moyens_materiels=c.moyens_materiels,
                        bilan=c.bilan,
                        difficultes=c.difficultes,
                    )
                    for c in entry["comptes_rendus"]
                ],
                dernier_bilan=entry["dernier_bilan"].bilan if entry["dernier_bilan"] else None,
                dernier_bilan_le=(
                    (entry["dernier_bilan"].remis_le or entry["dernier_bilan"].maj_le)
                    if entry["dernier_bilan"]
                    else None
                ),
                point_en_retard=entry["module"].id in en_retard,
            )
            for entry in modules
        ],
        genere_le=datetime.now(UTC),
    )


# ---------------------------------------------------------------------- points de situation (OC-13 C1, D37)


@plans_router.post("/{plan_id}/points-situation", response_model=PointSituationOut, status_code=status.HTTP_201_CREATED)
def send_situation_point(
    plan_id: int, data: PointSituationIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> PointSituationOut:
    """Le PCO d'un module mobilisé (pour la Protection civile : son directeur ou son suppléant) rend compte au PCF de
    l'évolution de la situation (décret 19-59, art. 32 et 39)."""
    return PointSituationOut.of(PointSituationService(db).envoyer(plan_id, user, data.model_dump()))


@plans_router.get("/{plan_id}/points-situation/options", response_model=OptionsPointOut)
def situation_point_options(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> OptionsPointOut:
    """Formulaire du PCO : moyens recensés de son module, autres modules et leurs missions prédéfinies."""
    options = PointSituationService(db).options(plan_id, user)
    return OptionsPointOut(
        type_code=options["type_code"],
        hebergement=OccupationHebergementOut(**options["hebergement"]) if options["hebergement"] else None,
        moyens=[
            MoyenRecenseOut(id=m.id, designation=m.designation, type=m.type, etat=m.etat, quantite=m.quantite or 1,
                            commune=m.commune or "")
            for m in options["moyens"]
        ],
        modules=[
            ModuleBesoinOptionOut(
                numero=o["module"].numero, nom=o["module"].nom, nom_arabe=o["module"].nom_arabe or "",
                mobilise=o["mobilise"],
                missions=[MissionProposeeOut(code=s.code, texte=s.texte, origine=s.origine, reference=s.reference)
                          for s in o["missions"]],
            )
            for o in options["modules"]
        ],
    )


@plans_router.get("/{plan_id}/points-situation", response_model=list[PointSituationOut])
def list_situation_points(
    plan_id: int, page: Page = Depends(), db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> list[PointSituationOut]:
    """Autorité et PCF des modules mobilisés : tous les points ; PCO : ceux de son module."""
    return [PointSituationOut.of(p) for p in PointSituationService(db).lister(plan_id, user, page.limit, page.offset)]


@plans_router.get("/{plan_id}/bilan", response_model=BilanOut)
def plan_assessment(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> BilanOut:
    """Dernier point de chaque module et retard de la Protection civile (tableau de situation du PCF, D38)."""
    bilan = PointSituationService(db).bilan(plan_id, user)
    secours = bilan["protection_civile"]
    return BilanOut(
        plan=PlanRef.of(bilan["plan"]),
        phase=bilan["phase"],
        gravite=bilan["gravite"],
        regime=bilan["regime"],
        intervalle_minutes=bilan["intervalle_minutes"],
        protection_civile=PointSituationOut.of(secours) if secours else None,
        derniers_points=[PointSituationOut.of(p) for p in bilan["derniers_points"]],
        retard_minutes=bilan["retard_minutes"],
        hebergement=OccupationHebergementOut(**bilan["hebergement"]) if bilan["hebergement"] else None,
    )


# ---------------------------------------------------------------------- niveau supérieur (OC-13 C5, D41)


@plans_router.get("/{plan_id}/points-superieurs", response_model=PointsSuperieursPlanOut)
def upper_level_points(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> PointsSuperieursPlanOut:
    """Autorité du plan (envoyés en son nom) ou autorité destinataire (reçus) : points envoyés au wali ou au ministre,
    prochain envoi automatique."""
    service = PointSuperieurService(db)
    data = service.du_plan(plan_id, user)
    dest = data["destination"]
    return PointsSuperieursPlanOut(
        plan=PlanRef.of(data["plan"]),
        destinataire_niveau=dest[0] if dest else None,
        destinataire=destinataire_libelle(dest[0], dest[1]) if dest else None,
        destinataire_territoire=dest[1].nom if dest and dest[1] is not None else None,
        comptes_destinataires=data["comptes_destinataires"],
        intervalle_minutes=data["intervalle_minutes"],
        gravite=data["gravite"],
        regime=data["regime"],
        dernier_le=data["dernier_le"],
        prochain_le=data["prochain_le"],
        peut_envoyer=data["peut_envoyer"],
        ecart_minutes=ECART_MINUTES,
        sens=data["sens"],
        points=[PointSuperieurOut.of(p, service.sens(p, user) or data["sens"]) for p in data["points"]],
    )


@plans_router.post("/{plan_id}/points-superieurs", response_model=PointSuperieurOut, status_code=status.HTTP_201_CREATED)
def send_upper_level_point(
    plan_id: int, data: PointSuperieurIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> PointSuperieurOut:
    """L'autorité du plan envoie un point de plus au niveau supérieur : motif prédéfini, précision dictée."""
    point = PointSuperieurService(db).envoyer_maintenant(plan_id, user, data.motif_code, data.precision)
    return PointSuperieurOut.of(point, "envoye")


@points_superieurs_router.get("", response_model=list[PointSuperieurOut])
def list_upper_level_points(
    sens: Literal["recus", "envoyes", "tous"] = "tous",
    plan_id: int | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> list[PointSuperieurOut]:
    """Autorité : points reçus (wali, ministre), envoyés en son nom, ou les deux ; du plus récent au plus ancien."""
    service = PointSuperieurService(db)
    points = service.lister(user, sens, plan_id, page.limit, page.offset)
    return [PointSuperieurOut.of(p, service.sens(p, user) or "recu") for p in points]


@points_superieurs_router.get("/{point_id}", response_model=PointSuperieurOut)
def upper_level_point(point_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> PointSuperieurOut:
    service = PointSuperieurService(db)
    point = service.detail(point_id, user)
    return PointSuperieurOut.of(point, service.sens(point, user) or "recu")


@points_superieurs_router.get("/{point_id}/pdf")
def upper_level_point_pdf(point_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> Response:
    """Document du point (à transmettre par l'autorité du plan quand le destinataire n'a pas de compte)."""
    point = PointSuperieurService(db).detail(point_id, user)
    return Response(
        content=point_pdf(point),
        media_type="application/pdf",
        headers=piece_jointe(f"{point.reference}.pdf"),
    )


# ---------------------------------------------------------------------- rappels (OC-13 C7, D43)


@plans_router.get("/{plan_id}/comptes-rendus-retard", response_model=ComptesRendusRetardOut)
def late_reports(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> ComptesRendusRetardOut:
    """Autorité et PCF des modules mobilisés : comptes rendus demandés et non remis, ancienneté et rappels."""
    data = RappelService(db).comptes_rendus(plan_id, user)
    plan = data["plan"]
    return ComptesRendusRetardOut(
        plan=PlanRef.of(plan),
        delai_minutes=data["delai_minutes"],
        dernier_recapitulatif_le=data["dernier_recapitulatif_le"],
        comptes_rendus=[
            CompteRenduRetardOut(
                compte_rendu_id=l["compte_rendu"].id,
                phase=l["compte_rendu"].phase,
                phase_libelle=PHASES_LIBELLE.get(l["compte_rendu"].phase, l["compte_rendu"].phase),
                module_numero=l["compte_rendu"].module.numero,
                module_nom=l["compte_rendu"].module.nom,
                module_nom_arabe=l["compte_rendu"].module.nom_arabe or "",
                autorite=titre_autorite(l["compte_rendu"].module.numero, plan.niveau),
                pcf=l["pcf"],
                demande_le=l["compte_rendu"].demande_le,
                minutes=l["minutes"],
                en_retard=l["en_retard"],
                signale_autorite=l["signale_autorite"],
                au_fil_de_la_phase=l["au_fil_de_la_phase"],
                rappels=l["compte_rendu"].rappels or 0,
                dernier_rappel_le=l["compte_rendu"].rappel_le,
            )
            for l in data["comptes_rendus"]
        ],
    )


@plans_router.get("/{plan_id}/agents-sans-reponse", response_model=AgentsSansReponseOut)
def unanswered_calls(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> AgentsSansReponseOut:
    """PCO : ses agents appelés encore sans réponse ; PCF : tous ceux de son module sur le plan (lecture)."""
    data = RappelService(db).agents(plan_id, user)
    return AgentsSansReponseOut(
        plan=PlanRef.of(data["plan"]),
        delai_minutes=data["delai_minutes"],
        relance_minutes=data["relance_minutes"],
        peut_relancer=data["peut_relancer"],
        agents=[
            AgentSansReponseOut(
                participation_id=l["participation"].id,
                agent=l["participation"].agent.nom_complet,
                telephone=l["participation"].agent.telephone,
                commune=l["participation"].agent.territoire.nom if l["participation"].agent.territoire else None,
                module_numero=l["participation"].module.numero,
                module_nom=l["participation"].module.nom,
                appele_le=l["participation"].appele_le,
                minutes=l["minutes"],
                en_retard=l["en_retard"],
                rappel_agent_le=l["participation"].rappel_agent_le,
                pco_prevenu_le=l["participation"].pco_prevenu_le,
                relance_pco_le=l["participation"].relance_pco_le,
                relances_pco=l["participation"].relances_pco or 0,
            )
            for l in data["agents"]
        ],
    )


@plans_router.post("/{plan_id}/agents-sans-reponse/relance", response_model=RelanceAgentsOut)
def remind_agents(
    plan_id: int, data: RelanceAgentsIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> RelanceAgentsOut:
    """Le PCO relance ses agents sans réponse : message prédéfini et précision dictée."""
    return RelanceAgentsOut(**RappelService(db).relancer(
        plan_id, user, data.participation_ids, data.message_code, data.precision
    ))


# ---------------------------------------------------------------------- main courante (OC-13 C4, D40)


@plans_router.get("/{plan_id}/main-courante", response_model=MainCouranteOut)
def plan_log(
    plan_id: int,
    categorie: CategorieMainCourante | None = None,
    ordre: Literal["chronologique", "recent"] = "chronologique",
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> MainCouranteOut:
    """Chronologie horodatée du plan depuis son déclenchement, en lecture seule : autorité du territoire (ou d'un niveau
    supérieur), PCF et PCO des modules mobilisés. Filtre facultatif par catégorie."""
    plan, total, entrees = MainCouranteService(db).lire(
        plan_id, user, categorie, page.limit, page.offset, recent_d_abord=ordre == "recent"
    )
    return MainCouranteOut(
        plan=PlanRef.of(plan),
        exercice=plan.exercice,
        declenche_le=plan.declenche_le,
        leve_le=plan.leve_le,
        total=total,
        limit=page.limit,
        offset=page.offset,
        entrees=[EntreeMainCouranteOut.of(e) for e in entrees],
    )


# ---------------------------------------------------------------------- territoires en alerte


@alertes_router.get("", response_model=list[AlerteTerritoireOut])
def territories_on_alert(db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[AlerteTerritoireOut]:
    grouped: dict[int, AlerteTerritoireOut] = {}
    for alerte in PlanService(db).alertes(user):
        t = alerte.territoire
        entry = grouped.setdefault(
            t.id, AlerteTerritoireOut(territoire=TerritoireRef.of(t), latitude=t.latitude, longitude=t.longitude, raisons=[])
        )
        entry.raisons.append(AlerteRaison(raison=alerte.raison, debut=alerte.debut, plan_source=PlanRef.of(alerte.plan_source)))
    return list(grouped.values())


# ---------------------------------------------------------------------- demandes


def _demande_out(service: DemandeService, user: User, demande) -> DemandeOut:
    return DemandeOut.of(demande, service.peut_traiter(user, demande))


@demandes_router.get("", response_model=list[DemandeOut])
def list_demandes(
    etat: str | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.DEMANDE_TRAITER)),
) -> list[DemandeOut]:
    service = DemandeService(db)
    return [_demande_out(service, user, d) for d in service.list_for(user, etat, page.limit, page.offset)]


@demandes_router.post("", response_model=DemandeOut, status_code=status.HTTP_201_CREATED)
def request_upper_plan(
    data: DemandeIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.DEMANDE_TRAITER)),
) -> DemandeOut:
    """Le président de l'APC demande le plan de wilaya ; le wali demande le plan national."""
    service = DemandeService(db)
    return _demande_out(service, user, service.demander_niveau_superieur(user, data.motif, data.type_code))


@demandes_router.get("/{demande_id}", response_model=DemandeOut)
def demande_detail(
    demande_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.DEMANDE_TRAITER)),
) -> DemandeOut:
    service = DemandeService(db)
    return _demande_out(service, user, service.get_for(demande_id, user))


@demandes_router.post("/{demande_id}/traiter", response_model=TraitementOut)
def process_demande(
    demande_id: int,
    data: TraitementIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.DEMANDE_TRAITER)),
) -> TraitementOut:
    service = DemandeService(db)
    demande, plan = service.traiter(
        demande_id, user, data.accepter, data.motif, data.type_code, gravite=data.gravite,
        evacuation=data.evacuation.model_dump() if data.evacuation is not None else None, evacuation_exigee=True,
    )
    return TraitementOut(
        demande=_demande_out(service, user, demande),
        plan=_plan_out(service.plans, user, plan) if plan else None,
    )


# ---------------------------------------------------------------------- appels des agents (RG-O11)


@participations_router.get("/api/agents/moi/appels", response_model=list[AppelOut])
def my_calls(
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.AGENT_TACHES)),
) -> list[AppelOut]:
    return [AppelOut.of(p) for p in PlanService(db).appels(user, page.limit, page.offset)]


@participations_router.post("/api/participations/{participation_id}/confirmer", response_model=AppelOut)
def confirm_participation(
    participation_id: int,
    data: EnvoiAgent | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.AGENT_TACHES)),
) -> AppelOut:
    return AppelOut.of(PlanService(db).repondre(participation_id, user, True, data.envoi() if data else None))


@participations_router.post("/api/participations/{participation_id}/indisponible", response_model=AppelOut)
def decline_participation(
    participation_id: int,
    data: EnvoiAgent | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.AGENT_TACHES)),
) -> AppelOut:
    return AppelOut.of(PlanService(db).repondre(participation_id, user, False, data.envoi() if data else None))


# ---------------------------------------------------------------------- paramètres (administrateur)


@parametres_router.get("", response_model=ParametresOut)
def get_parametres(db: Session = Depends(get_db), _: User = Depends(require_permission(Perm.REFERENTIEL_GERER))) -> ParametresOut:
    return ParametresOut.model_validate(ParametresService(db).get(), from_attributes=True)


@parametres_router.patch("", response_model=ParametresOut)
def update_parametres(
    data: ParametresIn, db: Session = Depends(get_db), user: User = Depends(require_permission(Perm.REFERENTIEL_GERER))
) -> ParametresOut:
    params = ParametresService(db).update(data.model_dump(exclude_unset=True, exclude_none=True), user)
    return ParametresOut.model_validate(params, from_attributes=True)


# ---------------------------------------------------------------------- situation du citoyen


@situation_router.get("/publique", response_model=SituationPubliqueOut)
def public_situation(db: Session = Depends(get_db)) -> SituationPubliqueOut:
    """Information de la population (route publique) : plans déclenchés et territoires en alerte, hors exercices."""
    plans, alertes = PlanService(db).situation_publique()
    grouped: dict[int, AlerteTerritoireOut] = {}
    for alerte in alertes:
        t = alerte.territoire
        entry = grouped.setdefault(
            t.id, AlerteTerritoireOut(territoire=TerritoireRef.of(t), latitude=t.latitude, longitude=t.longitude, raisons=[])
        )
        entry.raisons.append(AlerteRaison(raison=alerte.raison, debut=alerte.debut, plan_source=PlanRef.of(alerte.plan_source)))
    return SituationPubliqueOut(
        plans=[
            PlanPublicOut(
                plan=PlanRef.of(p),
                type=p.type_ref.libelle,
                type_code=p.type_ref.code,
                consignes=p.type_ref.consignes,
                phase=p.phase,
                autorite=p.declenche_par.role.libelle,
                declenche_le=p.declenche_le,
                latitude=p.territoire.latitude,
                longitude=p.territoire.longitude,
            )
            for p in plans
        ],
        alertes=list(grouped.values()),
        alertes_autorite=[AlerteCitoyenOut.of(a) for a in AlerteAutoriteService(db).actives(exercice=False)],
    )


@situation_router.get("", response_model=SituationOut)
def situation(commune_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> SituationOut:
    service = PlanService(db)
    commune, plan, alerte = service.situation(user, commune_id)
    # L1 : tous les plans qui couvrent la commune (plusieurs types de catastrophe en même temps).
    plans = [p for p in service.plans_de_commune(commune) if not p.exercice] if commune is not None else []
    return SituationOut(
        commune=TerritoireRef.of(commune) if commune else None,
        plan=PlanRef.of(plan) if plan else None,
        type=plan.type_ref.libelle if plan else (alerte.plan_source.type_ref.libelle if alerte else None),
        type_code=plan.type_ref.code if plan else (alerte.plan_source.type_ref.code if alerte else None),
        consignes=(plan or (alerte.plan_source if alerte else None)).type_ref.consignes if (plan or alerte) else None,
        en_alerte=alerte is not None,
        alerte_source=PlanRef.of(alerte.plan_source) if alerte else None,
        plans=[PlanCitoyenOut(plan=PlanRef.of(p), type=p.type_ref.libelle, type_code=p.type_ref.code,
                              consignes=p.type_ref.consignes) for p in plans],
        alertes_autorite=[AlerteCitoyenOut.of(a) for a in AlerteAutoriteService(db).de_commune(commune)]
        if commune is not None else [],
    )
