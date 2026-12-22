"""Point d'entrée de l'API CADM (FastAPI) — chaîne du plan ORSEC (ordre de changement n° 04)."""

import asyncio
import threading
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import database, memoire_modeles
from app.core.config import get_settings
from app.core import metrics, securite_http
from app.core.exceptions import register_exception_handlers
from app.modules.assistant_ia import assistant_router
from app.modules.assistant_ia.base.router import assistant_base_router
from app.modules.conseil_ia.router import conseil_router
from app.modules.auth.router import agents_router, auth_router, roles_router, users_router
from app.modules.designations import horloge as horloge_orsec
from app.modules.coordination_securite.router import router as coordination_securite_router
from app.modules.coordination_securite.router import router_general as coordination_router
from app.modules.designations.bascule import CycleService
from app.modules.designations.router import designations_router, horloge_router, periodes_router
from app.modules.cachets.router import router as cachets_router
from app.modules.proposition_ia.router import router as proposition_moyens_router
# Suite 10, tâche 70 : zone d'évacuation proposée par l'IA (ou les règles), décidée par l'autorité.
from app.modules.zone_evacuation_ia.router import router as zone_evacuation_router
from app.modules.delegations.router import router as delegations_router
from app.modules.postes_commandement.router import plan_postes_router, postes_router
from app.modules.suivi_gps.router import plan_suivi_router, suivi_router
from app.modules.demandes_pcf.router import router as demandes_pcf_router
# Suite 9, tâche 66 : préparation des modules et demandes précises de la Protection civile.
from app.modules.demandes_pc.router import router as demandes_pc_router
from app.modules.requisitions.router import plan_requisitions_router, requisitions_router
from app.modules.dictee import service as dictee_service
from app.modules.dictee.router import router as dictee_router
from app.modules.echanges_information.router import router as echanges_information_router
from app.modules.evacuations.router import evacuations_ia_router, evacuations_router, plan_evacuations_router
from app.modules.evacuations.router import public_router as evacuations_publiques_router
from app.modules.exercices.rapport_router import router as rapports_exercice_router
from app.modules.exercices.router import router as exercices_router
from app.modules.hebergement.router import router as hebergement_router
from app.modules.outils_metier.router import router as outils_metier_router
from app.modules.outils_metier.router_terrain import router as outils_terrain_router
from app.modules.inondation.router import router as inondation_router
from app.modules.releve.router import router as releve_router
from app.modules.interventions.router import affectations_router
from app.modules.interventions.router import router as interventions_router
from app.modules.journal.router import router as journal_router
from app.modules.moyens.router import router as moyens_router
from app.modules.notifications.router import router as notifications_router
from app.modules.sms.router import router as sms_router
from app.modules.organismes.router import admin_router as modules_admin_router
from app.modules.organismes.router import referentiel_router
from app.modules.organismes.router import router as organismes_router
from app.modules.rapports.router import comptes_rendus_router
from app.modules.rapports.router import router as rapports_router
from app.modules.redaction.router import demandes_comptes_router, fiches_router
from app.modules.redaction.router import router as redaction_router
from app.modules.redaction.preparation_router import router as preparation_router
from app.modules.renforts.router import router as renforts_router
from app.modules.risques.router import missions_router as missions_zone_router
from app.modules.risques.router import public_router as zones_interdites_router
from app.modules.risques.router import router as risques_router
from app.modules.plans.alertes_autorite_router import alertes_autorite_router
from app.modules.plans.router import (
    alertes_router,
    demandes_router,
    parametres_router,
    participations_router,
    plans_router,
    points_superieurs_router,
    situation_router,
)
from app.modules.scenarios_exercice import scenarios_exercice_router
from app.modules.signalements.moderation import router as historique_router
from app.modules.signalements.router import module_router
from app.modules.signalements.router import router as signalements_router
# Suite 5, tâche 33 : analyse des photos des signalements (modèle de vision local, désactivée par défaut).
from app.modules.analyse_photo.router import admin_router as analyses_photo_router
from app.modules.analyse_photo.router import router as analyse_photo_router
from app.modules.territoires.router import router as territoires_router
from app.modules.territoires.router import voisinages_router
from app.modules.rag.models import BaseConnaissanceRag  # noqa: F401 - Sprint 4 RAG
from app.modules.traduction import service as traduction_service
from app.modules.traduction.router import router as traduction_router
from app.modules.kpi.router import router as kpi_router
from app.modules.donnees_personnelles.router import admin_router as donnees_admin_router
from app.modules.donnees_personnelles.router import moi_router as donnees_moi_router
from app.modules.donnees_personnelles.router import public_router as confidentialite_router
from app.modules.veille.router import router as veille_router
from app.seed import seed
from app.tasks import boucle_analyses_photo, boucle_conseils, boucle_taches

log = logging.getLogger("cadm")
# Messages de l'application (dictée, tâches…) dans la console du serveur, à côté de ceux d'uvicorn.
if not log.handlers:
    _console = logging.StreamHandler()
    _console.setFormatter(logging.Formatter("%(levelname)s:     %(name)s — %(message)s"))
    log.addHandler(_console)
    log.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    # Tâche 21 : pas de démarrage avec un secret de jetons d'exemple ou trop court.
    securite_http.verifier_secret_jwt(settings.jwt_secret, settings.jwt_secret_faible_autorise)
    if settings.database_auto_create:
        database.ensure_database_exists(settings.database_url)
    # Suite 4, tâche 30 : avec plusieurs processus (WEB_CONCURRENCY), un seul à la fois prépare la base.
    with database.verrou_demarrage():
        database.init_db()
        with database.new_session() as db:
            seed(db)
            # OC-10 : semestre ORSEC appliqué dès le démarrage (même règle que la tâche de fond et le bouton démo).
            CycleService(db).appliquer(demarrage=True)
            if settings.demo_horloge:
                log.warning("Mode démonstration de l'horloge actif : serveur de démonstration seulement.")
            elif horloge_orsec.cycle(db).horloge_avancee:
                log.warning("Base avancée par le mode démonstration : ne pas l'utiliser en production.")
    log.info("Base prête.")
    # Suite, tâche 9 : les modèles de dictée et de traduction se chargent à la première demande et sont libérés après
    # MODELES_INACTIVITE_MINUTES sans usage. Préchargement en arrière-plan seulement si DICTEE_PRECHAUFFAGE ou
    # TRADUCTION_PRECHAUFFAGE le demandent (sans bloquer le démarrage ni les tests).
    if settings.taches_periodiques:
        memoire_modeles.demarrer_surveillance()
    if settings.taches_periodiques and settings.dictee_prechauffage:
        threading.Thread(target=dictee_service.prechauffer, name="dictee-prechauffage", daemon=True).start()
    if settings.taches_periodiques and settings.traduction_prechauffage:
        threading.Thread(target=traduction_service.prechauffer, name="traduction-prechauffage", daemon=True).start()
    # Avec PLANIFICATEUR=celery (Docker), la relance tourne dans le worker Celery, pas dans l'API.
    task = (
        asyncio.create_task(boucle_taches())
        if settings.taches_periodiques and settings.planificateur != "celery"
        else None
    )
    # Suite 5, tâche 33 : analyse des photos, boucle à part (elle ne fait rien tant que ANALYSE_PHOTO_ACTIVE est faux).
    analyses = (
        asyncio.create_task(boucle_analyses_photo())
        if settings.taches_periodiques and settings.planificateur != "celery"
        else None
    )
    # Suite 6, tâche 43 : file d'attente des conseils de l'IA (rien tant que CONSEIL_IA_ACTIVE est faux).
    conseils = (
        asyncio.create_task(boucle_conseils())
        if settings.taches_periodiques and settings.planificateur != "celery"
        else None
    )
    yield
    memoire_modeles.arreter_surveillance()
    for tache in (task, analyses, conseils):
        if tache is not None:
            tache.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tache


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="3.0.0", lifespan=lifespan)
    # Suite 12, tâche 97 : aucun texte avec une balise HTML n'est accepté (posé avant CORS et en-têtes, qui l'entourent).
    securite_http.installer_filtre_balises(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    metrics.installer(app)
    # Tâche 21 : en-têtes de sécurité, limite des connexions (une par instance) et journal d'accès sans GPS en clair.
    securite_http.installer_entetes(app, settings.hsts)
    app.state.limite_connexions = securite_http.LimiteConnexions(
        settings.login_max_echecs_email, settings.login_max_echecs_ip, settings.login_fenetre_minutes * 60
    )
    # Suite 4, tâche 29 : limite d'usage de la dictée et de la traduction par compte (429 au-delà).
    app.state.limite_usage = securite_http.LimiteUsage(
        {"dictee": settings.dictee_limite_demandes, "traduction": settings.traduction_limite_demandes},
        settings.usage_fenetre_minutes * 60,
    )
    securite_http.installer_filtre_journal()

    for router in (
        auth_router,
        users_router,
        roles_router,
        agents_router,
        territoires_router,
        voisinages_router,
        organismes_router,
        referentiel_router,
        modules_admin_router,
        signalements_router,
        module_router,
        # OC-12 C5 (D31) : avant les interventions, dont `/{intervention_id}` prendrait `/coordination` et `/securite`.
        coordination_router,
        coordination_securite_router,
        interventions_router,
        affectations_router,
        renforts_router,
        plans_router,
        # OC-12 C2 (D28) : évacuations proposées, décidées et transmises aux modules.
        plan_evacuations_router,
        evacuations_router,
        evacuations_ia_router,
        demandes_router,
        alertes_router,
        alertes_autorite_router,
        participations_router,
        parametres_router,
        # OC-13 C5 (D41) : points de situation au wali et au ministre.
        points_superieurs_router,
        situation_router,
        notifications_router,
        journal_router,
        historique_router,
        moyens_router,
        rapports_router,
        comptes_rendus_router,
        redaction_router,
        preparation_router,  # suite 13, tâche 100
        fiches_router,
        demandes_comptes_router,
        risques_router,
        zones_interdites_router,
        evacuations_publiques_router,
        missions_zone_router,
        echanges_information_router,
        inondation_router,
        # L5 : suivi des mesures de relèvement d'un plan.
        releve_router,
        dictee_router,
        traduction_router,
        assistant_router,
        # Suite 6, tâche 39 : questions proposées à l'ouverture de l'assistant.
        assistant_base_router,
        conseil_router,
        kpi_router,
        periodes_router,
        designations_router,
        horloge_router,
        # L2 (11/12) : représentant du wali ou du président de l'APC (décret 19-59, art. 29 et 36).
        delegations_router,
        cachets_router,
        proposition_moyens_router,
        # L4 (EQ02-453) : tente du PCO sur le terrain et poste fixe du PCF (décret 19-59, art. 31 et 38).
        plan_postes_router,
        postes_router,
        demandes_pcf_router,
        demandes_pc_router,
        # L4 (tâche C) : registre des réquisitions de l'autorité du plan (décret 19-59, art. 42 ; loi 24-04, art. 70).
        plan_requisitions_router,
        requisitions_router,
        # L6 (EQ02-455) : programme annuel des exercices (art. 47), cellule de veille (art. 21) et sites d'hébergement
        # provisoire du module 7 (art. 16 ; partie à faire passer par un OC : une ligne à retirer ici).
        # Suite 13, tâche 102 : avant `exercices_router` (« /rapports » n'est pas un numéro d'exercice).
        rapports_exercice_router,
        exercices_router,
        scenarios_exercice_router,
        veille_router,
        hebergement_router,
        outils_metier_router,
        outils_terrain_router,
        # Suite, tâche 13 : suivi en direct des PCO, des PCF et des agents pendant un plan déclenché.
        suivi_router,
        plan_suivi_router,
        # Suite 4, tâche 27 (loi 25-11) : notice, « Mes données », demandes et registre des violations.
        confidentialite_router,
        donnees_moi_router,
        donnees_admin_router,
        # Suite 5, tâche 33 : analyse des photos (aide à la vérification, jamais une décision).
        analyse_photo_router,
        analyses_photo_router,
        # Accusés des SMS renvoyés par le téléphone (ZSMS), signés : pas de compte CADM.
        sms_router,
        # Suite 10, tâche 70 : zone d'évacuation proposée (lecture seule ; la décision reste à l'autorité).
        zone_evacuation_router,
    ):
        app.include_router(router)

    @app.get("/api/health", tags=["Système"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
