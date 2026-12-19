"""Worker Celery (déploiement Docker) : la relance des demandes sans réponse (RG-O08) et le rappel de révision
du plan ORSEC (art. 46) tournent dans un worker
avec Redis comme courtier, au lieu de la boucle asyncio de l'API (PLANIFICATEUR=celery).

    celery -A app.worker worker --beat --loglevel=info

Nécessite celery[redis] (requirements-deploy.txt), installé dans l'image Docker.
"""

from celery import Celery

import app.main  # noqa: F401  (enregistre tous les modèles)
from app.core import database
from app.core.config import get_settings
from app.tasks import (
    analyser_photos,
    appliquer_periode,
    envoyer_points_superieurs,
    envoyer_sms,
    injecter_evenements_exercice,
    traiter_conseils,
    purger_donnees,
    rappeler_demandes_droits,
    rappeler_comptes_rendus_et_appels,
    rappeler_controles_moyens,
    rappeler_exercices,
    rappeler_interdictions,
    rappeler_points_situation,
    rappeler_renforts,
    rappeler_revisions,
    relancer_demandes,
    supprimer_traces_suivi,
)

settings = get_settings()
celery_app = Celery("cadm", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    timezone="Africa/Algiers",
    beat_schedule={
        "relancer-demandes": {"task": "cadm.relancer_demandes", "schedule": max(10, settings.intervalle_taches_secondes)},
        # Rappel de révision du plan ORSEC (art. 46) : une fois par heure suffit.
        "rappeler-revisions": {"task": "cadm.rappeler_revisions", "schedule": 3600},
        # OC-10 : bascule semestrielle des désignations, rappels et retards (idempotente).
        "appliquer-periode": {"task": "cadm.appliquer_periode", "schedule": 600},
        # OC-13 C1 (D37) : rappel et retard des points de situation (L1 : délai selon la gravité et la phase, plans/delais.py).
        "rappeler-points-situation": {
            "task": "cadm.rappeler_points_situation", "schedule": max(10, settings.intervalle_taches_secondes),
        },
        # OC-13 C3 (D39) : relance des renforts sans réponse et signalement aux PCF (délais de 5 et 15 min).
        "rappeler-renforts": {"task": "cadm.rappeler_renforts", "schedule": max(10, settings.intervalle_taches_secondes)},
        # OC-12 C4 (D30) : zone interdite non prise en charge par le module 2 (relance, puis retard signalé).
        "rappeler-interdictions": {
            "task": "cadm.rappeler_interdictions", "schedule": max(10, settings.intervalle_taches_secondes),
        },
        # OC-13 C7 (D43) : comptes rendus non remis (rappel au PCF, récapitulatif à l'autorité) et appels sans réponse
        # (rappel à l'agent, liste au PCO de son module).
        "rappeler-comptes-rendus-et-appels": {
            "task": "cadm.rappeler_comptes_rendus_et_appels", "schedule": max(10, settings.intervalle_taches_secondes),
        },
        # OC-13 C5 (D41) : point de situation automatique au wali ou au ministre (intervalle réglable, 6 h par défaut).
        "envoyer-points-superieurs": {
            "task": "cadm.envoyer_points_superieurs", "schedule": max(10, settings.intervalle_taches_secondes),
        },
        # L4 (tâche C) : rappel du contrôle des moyens (délai en mois : une fois par heure suffit).
        "rappeler-controles-moyens": {"task": "cadm.rappeler_controles_moyens", "schedule": 3600},
        # L6 (art. 47) : rappel des exercices programmés (une fois par exercice ; une vérification par heure suffit).
        "rappeler-exercices": {"task": "cadm.rappeler_exercices", "schedule": 3600},
        # Suite 9, tâche 68 : événements prévus par le scénario des exercices démarrés, à l'heure.
        "injecter-evenements-exercice": {
            "task": "cadm.injecter_evenements_exercice", "schedule": max(10, settings.intervalle_taches_secondes),
        },
        # Suite 4, tâche 27 : traces du suivi en direct effacées 30 jours après la levée (manquait au planificateur
        # Celery), rappel des demandes sur les données (art. 35) et purge des durées de conservation (art. 9 e).
        "supprimer-traces-suivi": {"task": "cadm.supprimer_traces_suivi", "schedule": 3600},
        "rappeler-demandes-droits": {"task": "cadm.rappeler_demandes_droits", "schedule": 3600},
        "purger-donnees": {"task": "cadm.purger_donnees", "schedule": 3600},
        # Suite 5, tâche 33 : analyse des photos (rien si ANALYSE_PHOTO_ACTIVE est faux). Plusieurs workers : chaque
        # photo n'est prise qu'une fois (mise à jour conditionnelle en_attente → en_cours).
        "analyser-photos": {"task": "cadm.analyser_photos", "schedule": settings.analyse_photo_intervalle_secondes},
        # Suite 6 : SMS en attente envoyés par la passerelle SMS Gate locale (rien si elle est désactivée).
        "envoyer-sms": {"task": "cadm.envoyer_sms", "schedule": max(10, settings.intervalle_taches_secondes)},
        # Suite 6, tâche 43 : file d'attente des conseils de l'IA (rien si CONSEIL_IA_ACTIVE est faux). Plusieurs
        # workers : un seul calcul à la fois grâce au verrou consultatif pris pendant le tour.
        "traiter-conseils": {"task": "cadm.traiter_conseils", "schedule": settings.conseil_ia_intervalle_secondes},
    },
)


@celery_app.task(name="cadm.relancer_demandes")
def relancer() -> int:
    return relancer_demandes()


@celery_app.task(name="cadm.rappeler_revisions")
def rappeler() -> int:
    return rappeler_revisions()


@celery_app.task(name="cadm.appliquer_periode")
def periode() -> dict:
    return appliquer_periode()


@celery_app.task(name="cadm.rappeler_points_situation")
def points_situation() -> int:
    return rappeler_points_situation()


@celery_app.task(name="cadm.rappeler_renforts")
def renforts() -> int:
    return rappeler_renforts()


@celery_app.task(name="cadm.rappeler_interdictions")
def interdictions() -> int:
    return rappeler_interdictions()


@celery_app.task(name="cadm.rappeler_comptes_rendus_et_appels")
def comptes_rendus_et_appels() -> int:
    return rappeler_comptes_rendus_et_appels()


@celery_app.task(name="cadm.envoyer_points_superieurs")
def points_superieurs() -> int:
    return envoyer_points_superieurs()


@celery_app.task(name="cadm.rappeler_controles_moyens")
def controles_moyens() -> int:
    return rappeler_controles_moyens()
@celery_app.task(name="cadm.rappeler_exercices")
def exercices() -> int:
    return rappeler_exercices()


@celery_app.task(name="cadm.injecter_evenements_exercice")
def evenements_exercice() -> int:
    return injecter_evenements_exercice()


@celery_app.task(name="cadm.supprimer_traces_suivi")
def traces_suivi() -> int:
    return supprimer_traces_suivi()


@celery_app.task(name="cadm.rappeler_demandes_droits")
def demandes_droits() -> int:
    return rappeler_demandes_droits()


@celery_app.task(name="cadm.purger_donnees")
def donnees() -> dict:
    return purger_donnees()


@celery_app.task(name="cadm.analyser_photos")
def photos() -> int:
    return analyser_photos()


@celery_app.task(name="cadm.envoyer_sms")
def sms() -> dict:
    return envoyer_sms()


@celery_app.task(name="cadm.traiter_conseils")
def conseils() -> int:
    verrou = database.VerrouTaches(database.VERROU_CONSEILS)
    if not verrou.tenir():
        return 0
    try:
        return traiter_conseils()
    finally:
        verrou.lacher()
