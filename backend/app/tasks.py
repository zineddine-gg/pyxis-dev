"""Tâches périodiques : relance des demandes de déclenchement restées sans réponse (RG-O08), rappel de révision du
plan (art. 46) et, depuis le sprint 6 (OC-10), bascule semestrielle des désignations, rappels et retards.

Le serveur les lance en arrière-plan (TACHES_PERIODIQUES=true). Pour un lancement manuel ou par cron :
    python -m app.tasks
"""

import asyncio
import logging
import time

from app.core import database
from app.core.config import get_settings
from app.modules.plans.demandes import DemandeService
from app.modules.redaction.revision import RevisionService

log = logging.getLogger("cadm.taches")


def relancer_demandes() -> int:
    with database.new_session() as db:
        relancees = DemandeService(db).relancer()
    if relancees:
        log.info("%d demande(s) de déclenchement relancée(s).", len(relancees))
    return len(relancees)


def rappeler_revisions() -> int:
    """Rappel de révision du plan ORSEC au secrétaire général (art. 46 du décret 19-59)."""
    with database.new_session() as db:
        plans = RevisionService(db).rappeler()
    if plans:
        log.info("%d rappel(s) de révision de plan envoyé(s).", len(plans))
    return len(plans)


def rappeler_points_situation() -> int:
    """OC-13 C1 (D37) : rappel au PCO de la Protection civile sans point de situation, retard signalé à son PCF."""
    from app.modules.plans.points_situation import PointSituationService

    with database.new_session() as db:
        envoyes = PointSituationService(db).rappeler()
    if envoyes:
        log.info("%d rappel(s) ou retard(s) de point de situation envoyé(s).", len(envoyes))
    return len(envoyes)


def rappeler_renforts() -> int:
    """OC-13 C3 (D39) : renfort sans réponse relancé au PCO demandé, puis signalé au PCF du module et à celui de la
    Protection civile."""
    from app.modules.renforts.relance import RelanceRenfortService

    with database.new_session() as db:
        envoyes = RelanceRenfortService(db).rappeler()
    if envoyes:
        log.info("%d relance(s) ou remontée(s) de renfort sans réponse envoyée(s).", len(envoyes))
    return len(envoyes)


def rappeler_interdictions() -> int:
    """OC-12 C4 (D30) : zone interdite que le module 2 n'a pas prise en charge, relancée à ses PCO puis signalée à son
    PCF, au PCO du module 2 de la wilaya et à la Protection civile."""
    from app.modules.risques.interdiction import InterdictionService

    with database.new_session() as db:
        envoyes = InterdictionService(db).rappeler()
    if envoyes:
        log.info("%d relance(s) ou retard(s) de zone interdite envoyé(s).", len(envoyes))
    return len(envoyes)


def rappeler_comptes_rendus_et_appels() -> int:
    """OC-13 C7 (D43) : compte rendu de module non remis rappelé au PCF (récapitulatif à l'autorité au double du
    délai) ; appel d'un agent resté sans réponse rappelé à l'agent et signalé au PCO de son module."""
    from app.modules.plans.rappels import RappelService

    with database.new_session() as db:
        envoyes = RappelService(db).rappeler()
    if envoyes:
        log.info("%d rappel(s) de compte rendu ou d'appel sans réponse envoyé(s).", len(envoyes))
    return len(envoyes)


def envoyer_points_superieurs() -> int:
    """OC-13 C5 (D41) : point de situation automatique au wali (plan communal) ou au ministre (plan de wilaya), à
    intervalle fixe (6 h par défaut) depuis le dernier envoi ; un seul par période."""
    from app.modules.plans.points_superieurs import PointSuperieurService

    with database.new_session() as db:
        envoyes = PointSuperieurService(db).envoyer_periodiques()
    if envoyes:
        log.info("%d point(s) de situation envoyé(s) au niveau supérieur.", len(envoyes))
    return len(envoyes)


def rappeler_controles_moyens() -> int:
    """L4 (tâche C) : moyens jamais contrôlés ou contrôlés il y a plus de N mois (6 par défaut, réglable), rappelés au
    directeur du module (décret 19-59, art. 46 al. 3) ; un rappel par période."""
    from app.modules.moyens.controle import ControleMoyensService

    with database.new_session() as db:
        envoyes = ControleMoyensService(db).rappeler()
    if envoyes:
        log.info("%d rappel(s) de contrôle des moyens envoyé(s).", len(envoyes))
    return len(envoyes)


def appliquer_periode() -> dict:
    """OC-10 : bascule des désignations à l'échéance du semestre, rappel au SG, plans non remis (idempotent)."""
    from app.modules.designations.bascule import CycleService

    with database.new_session() as db:
        rapport = CycleService(db).appliquer()
    if rapport.get("change"):
        log.info("Semestre %s appliqué : %d entrée(s) en vigueur, %d reconduite(s).", rapport["periode"],
                 len(rapport["entrees_en_vigueur"]), rapport["reconduites"])
    return rapport


def rappeler_exercices() -> int:
    """L6 (décret 19-59, art. 47) : rappel des exercices programmés qui approchent, à l'autorité et au secrétaire
    général (une fois par exercice)."""
    from app.modules.exercices.programme import prevenir_sans_exercice
    from app.modules.exercices.service import ExerciceService

    with database.new_session() as db:
        envoyes = ExerciceService(db).rappeler()
        # Suite 13, tâche 102 (art. 47) : en janvier et en octobre, territoires sans exercice dans l'année.
        sans_exercice = prevenir_sans_exercice(db)
    if sans_exercice:
        log.info("%d territoire(s) prévenu(s) qu'aucun exercice n'est programmé cette année.", len(sans_exercice))
    if envoyes:
        log.info("%d rappel(s) d'exercice programmé envoyé(s).", len(envoyes))
    return len(envoyes)


def injecter_evenements_exercice() -> int:
    """Suite 9, tâche 68 : événements prévus par le scénario des exercices démarrés, injectés à l'heure (règles, jamais
    de conseil)."""
    from app.modules.exercices.scenario import injecter_dues

    with database.new_session() as db:
        faites = injecter_dues(db)
    if faites:
        log.info("%d événement(s) d'exercice injecté(s).", len(faites))
    return len(faites)


def supprimer_traces_suivi() -> int:
    """Suite, tâche 13 : positions du suivi en direct supprimées 30 jours après la levée du plan (choix de
    l'application, loi 25-11)."""
    from app.modules.suivi_gps.service import SuiviService

    with database.new_session() as db:
        plans = SuiviService(db).supprimer_expirees()
    if plans:
        log.info("Traces du suivi supprimées pour %d plan(s).", len(plans))
    return len(plans)


def rappeler_demandes_droits() -> int:
    """Suite 4, tâche 27 (loi 25-11) : demande d'un citoyen sur ses données rappelée à l'administrateur deux
    jours avant la fin du délai de dix jours, puis signalée à l'échéance."""
    from app.modules.donnees_personnelles.service import DonneesService

    with database.new_session() as db:
        envoyes = DonneesService(db).rappeler()
    if envoyes:
        log.info("%d rappel(s) de demande sur les données envoyé(s).", len(envoyes))
    return len(envoyes)


def purger_donnees() -> dict:
    """Suite 4, tâche 27 (loi 25-11) : effacement et anonymisation à la fin des durées de conservation."""
    from app.modules.donnees_personnelles.purge import purger

    with database.new_session() as db:
        resultat = purger(db)
    if any(resultat.values()):
        log.info("Durées de conservation : %s.", resultat)
    return resultat


def analyser_photos() -> int:
    """Suite 5, tâche 33 : analyse des photos des signalements par le modèle de vision local (aide à la vérification,
    jamais une décision). Rien si ANALYSE_PHOTO_ACTIVE est faux."""
    from app.modules.analyse_photo.service import analyser_en_attente
    from app.modules.signalements.storage import PhotoStorage

    settings = get_settings()
    if not settings.analyse_photo_active:
        return 0
    with database.new_session() as db:
        traitees = analyser_en_attente(db, PhotoStorage(settings.upload_dir, settings.max_photo_mb))
    if traitees:
        log.info("%d photo(s) de signalement analysée(s) ou réessayée(s).", traitees)
    return traitees


async def boucle_analyses_photo() -> None:
    """Suite 5, tâche 33 : boucle à part (une analyse peut durer deux minutes et ne doit pas retarder les relances),
    dans un seul processus à la fois (verrou de PostgreSQL à part, même méthode que `boucle_taches`)."""
    verrou = database.VerrouTaches(database.VERROU_ANALYSES_PHOTO)
    try:
        while True:
            await asyncio.sleep(max(1, get_settings().analyse_photo_intervalle_secondes))
            if not get_settings().analyse_photo_active or not await asyncio.to_thread(verrou.tenir):
                continue
            try:
                await asyncio.to_thread(analyser_photos)
            except Exception:
                log.exception("Échec de l'analyse des photos des signalements.")
    finally:
        verrou.lacher()


def traiter_conseils() -> int:
    """Suite 6, tâche 43 : un tour de la file d'attente des conseils de l'IA (rien si CONSEIL_IA_ACTIVE est faux ; un
    calcul à la fois, tous processus confondus)."""
    from app.modules.conseil_ia.file import traiter_file

    if not get_settings().conseil_ia_active:
        return 0
    return traiter_file()


async def boucle_conseils() -> None:
    """Suite 6, tâche 43 : boucle à part (un conseil peut durer plusieurs minutes), dans un seul processus à la fois."""
    verrou = database.VerrouTaches(database.VERROU_CONSEILS)
    try:
        while True:
            await asyncio.sleep(max(1, get_settings().conseil_ia_intervalle_secondes))
            if not get_settings().conseil_ia_active or not await asyncio.to_thread(verrou.tenir):
                continue
            try:
                await asyncio.to_thread(traiter_conseils)
            except Exception:
                log.exception("Échec du traitement de la file des conseils.")
    finally:
        verrou.lacher()


def envoyer_sms() -> dict:
    """Suite 6 : SMS en attente envoyés par la passerelle SMS Gate en mode serveur local (rien si elle est désactivée)."""
    from app.modules.sms.service import envoyer_en_attente, inscrire_accuses

    # Accusés (ZSMS) : adresse de retour de CADM inscrite auprès du téléphone, une fois (rien si non réglé).
    inscrire_accuses()
    with database.new_session() as db:
        compte = envoyer_en_attente(db)
    if any(compte.values()):
        log.info("SMS : %s.", compte)
    return compte


# Suite 4, tâche 27 : la purge des données suffit une fois par heure.
INTERVALLE_PURGE_SECONDES = 3600
# Heure (horloge monotone) du dernier passage de la purge ; 0 au démarrage, donc une purge au premier tour.
_PURGE = {"derniere": 0.0}


async def boucle_taches() -> None:
    intervalle = max(10, get_settings().intervalle_taches_secondes)
    # Suite 4, tâche 30 : avec plusieurs processus `uvicorn`, un seul fait les tâches de fond (verrou de PostgreSQL).
    verrou = database.VerrouTaches()
    try:
        while True:
            await asyncio.sleep(intervalle)
            if not await asyncio.to_thread(verrou.tenir):
                continue
            await _un_tour_de_taches()
    finally:
        verrou.lacher()


async def _un_tour_de_taches() -> None:
    """Un tour des tâches de fond ; une erreur ponctuelle n'arrête pas les suivantes."""
    try:
        await asyncio.to_thread(relancer_demandes)
    except Exception:  # la boucle ne doit pas s'arrêter sur une erreur ponctuelle
        log.exception("Échec de la relance des demandes.")
    try:
        await asyncio.to_thread(rappeler_revisions)
    except Exception:
        log.exception("Échec du rappel de révision des plans.")
    try:
        await asyncio.to_thread(appliquer_periode)
    except Exception:
        log.exception("Échec de la bascule semestrielle des désignations.")
    try:
        await asyncio.to_thread(rappeler_points_situation)
    except Exception:
        log.exception("Échec du rappel des points de situation.")
    try:
        await asyncio.to_thread(rappeler_renforts)
    except Exception:
        log.exception("Échec de la relance des renforts sans réponse.")
    try:
        await asyncio.to_thread(rappeler_interdictions)
    except Exception:
        log.exception("Échec de la relance des zones interdites non prises en charge.")
    try:
        await asyncio.to_thread(rappeler_comptes_rendus_et_appels)
    except Exception:
        log.exception("Échec des rappels des comptes rendus et des appels sans réponse.")
    try:
        await asyncio.to_thread(envoyer_points_superieurs)
    except Exception:
        log.exception("Échec de l'envoi des points de situation au niveau supérieur.")
    try:
        await asyncio.to_thread(rappeler_controles_moyens)
    except Exception:
        log.exception("Échec du rappel de contrôle des moyens.")
    try:
        await asyncio.to_thread(rappeler_exercices)
    except Exception:
        log.exception("Échec du rappel des exercices programmés.")
    try:
        await asyncio.to_thread(injecter_evenements_exercice)
    except Exception:
        log.exception("Échec de l'injection des événements d'exercice.")
    try:
        await asyncio.to_thread(supprimer_traces_suivi)
    except Exception:
        log.exception("Échec de la suppression des traces du suivi en direct.")
    try:
        await asyncio.to_thread(rappeler_demandes_droits)
    except Exception:
        log.exception("Échec du rappel des demandes sur les données.")
    # Suite 6 : en fin de tour, pour que les rappels de ce tour partent aussi par SMS.
    try:
        await asyncio.to_thread(envoyer_sms)
    except Exception:
        log.exception("Échec de l'envoi des SMS.")
    # Suite 4, tâche 27 : la purge, au plus une fois par heure (heure du dernier passage gardée pour le processus).
    if time.monotonic() - _PURGE["derniere"] >= INTERVALLE_PURGE_SECONDES:
        _PURGE["derniere"] = time.monotonic()
        try:
            await asyncio.to_thread(purger_donnees)
        except Exception:
            log.exception("Échec de la purge des données (durées de conservation).")


if __name__ == "__main__":
    import app.main  # noqa: F401  (enregistre tous les modèles)

    logging.basicConfig(level=logging.INFO)
    print(f"{relancer_demandes()} demande(s) relancée(s).")
    print(f"{rappeler_revisions()} rappel(s) de révision envoyé(s).")
    print(f"Semestre appliqué : {appliquer_periode()['periode']}.")
    print(f"{rappeler_points_situation()} rappel(s) ou retard(s) de point de situation envoyé(s).")
    print(f"{rappeler_renforts()} relance(s) ou remontée(s) de renfort envoyée(s).")
    print(f"{rappeler_interdictions()} relance(s) ou retard(s) de zone interdite envoyé(s).")
    print(f"{rappeler_comptes_rendus_et_appels()} rappel(s) de compte rendu ou d'appel sans réponse envoyé(s).")
    print(f"{envoyer_points_superieurs()} point(s) de situation envoyé(s) au niveau supérieur.")
    print(f"{rappeler_controles_moyens()} rappel(s) de contrôle des moyens envoyé(s).")
    print(f"{rappeler_exercices()} rappel(s) d'exercice programmé envoyé(s).")
    print(f"Traces du suivi supprimées pour {supprimer_traces_suivi()} plan(s).")
    print(f"{rappeler_demandes_droits()} rappel(s) de demande sur les données envoyé(s).")
    print(f"SMS : {envoyer_sms()}.")
    print(f"Durées de conservation appliquées : {purger_donnees()}.")
    print(f"{analyser_photos()} photo(s) de signalement analysée(s).")
