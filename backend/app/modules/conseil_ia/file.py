"""Suite 6, tâche 43 : file d'attente des conseils de l'IA.

- Une seule file pour tous les calculs lourds, un seul calcul à la fois, tous processus confondus : la boucle tourne
  dans un seul processus (verrou consultatif de PostgreSQL, comme l'analyse des photos) et la prise d'un calcul est
  une mise à jour conditionnelle (en_attente → en_cours) : deux processus ne calculent jamais le même.
- Ordre : priorité (1 évacuation, 2 plan en cours, 3 le reste), puis l'heure de la demande.
- Une demande identique déjà en attente ou en cours pour le même compte (même cas, même plan, même hypothèse, même
  situation) n'est pas recalculée : on renvoie la première.
- Limite par compte : `CONSEIL_IA_LIMITE_PAR_COMPTE` demandes en attente ou en cours.
- Reprise après un arrêt : un calcul en cours sans signe de vie depuis le délai du conseiller plus une minute revient
  dans la file (`CONSEIL_IA_REPRISES` fois au plus), puis finit en erreur « abandonne ».
- Arrêter : le demandeur arrête son calcul ; un calcul en cours s'arrête à l'étape suivante et sa réponse est jetée.
- Conseiller éteint : la demande est enregistrée et finit tout de suite en erreur « eteint » ; la page garde les faits
  et les règles.

Choix de l'application (aucun texte) : délais, limite et nombre de reprises.
"""

from __future__ import annotations

import logging
import os
import socket
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.core import database
from app.core.config import get_settings
from app.core.database import atomic
from app.core.exceptions import DomainError, NotFoundError
from app.modules.auth.models import User
from app.modules.conseil_ia import client, conseiller
from app.modules.conseil_ia.models import ARRETE, EN_ATTENTE, EN_COURS, ERREUR, FINI, ConseilCalcul
from app.modules.journal.service import journaliser

log = logging.getLogger("cadm.conseils")

PROCESSUS = f"{socket.gethostname()}:{os.getpid()}"[:80]
ACTIFS = (EN_ATTENTE, EN_COURS)


class TropDeDemandesError(DomainError):
    status_code = 429


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(moment: datetime | None) -> datetime | None:
    if moment is not None and moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment


# ------------------------------------------------------------------------------------------ dépôt
def deposer(db: Session, user: User, cas: str, **k) -> ConseilCalcul:
    """Enregistre la demande (droits vérifiés tout de suite) et la met dans la file. Rien n'est calculé ici."""
    def avant(calcul: ConseilCalcul) -> ConseilCalcul | None:
        meme = db.scalar(select(ConseilCalcul).where(
            ConseilCalcul.demande_par_id == user.id, ConseilCalcul.cas == calcul.cas,
            ConseilCalcul.etat.in_(ACTIFS), ConseilCalcul.empreinte == calcul.empreinte,
            ConseilCalcul.langue == calcul.langue, ConseilCalcul.precision == calcul.precision,
            _egal(ConseilCalcul.plan_id, calcul.plan_id), _egal(ConseilCalcul.plan_orsec_id, calcul.plan_orsec_id),
            _egal(ConseilCalcul.hypothese_code, calcul.hypothese_code),
        ).order_by(ConseilCalcul.id).limit(1))
        if meme is not None:  # même demande déjà dans la file : pas de second calcul
            return meme
        en_file = db.scalar(select(func.count()).select_from(ConseilCalcul).where(
            ConseilCalcul.demande_par_id == user.id, ConseilCalcul.etat.in_(ACTIFS)))
        if en_file >= get_settings().conseil_ia_limite_par_compte:
            raise TropDeDemandesError(
                f"Vous avez déjà {en_file} demandes de conseil en cours. Attendez leur fin ou arrêtez-en une.",
                f"لديكم {en_file} طلبات نصيحة جارية. انتظروا انتهاءها أو أوقفوا أحدها.")
        return None

    calcul = conseiller.creer(db, user, cas, avant=avant, **k)
    if calcul.etat == EN_ATTENTE and not client.actif():
        return conseiller._finir(db, calcul, user, ERREUR, erreur="eteint")
    return calcul


def _egal(colonne, valeur):
    return colonne.is_(None) if valeur is None else colonne == valeur


def position(db: Session, calcul: ConseilCalcul) -> int | None:
    """Rang dans la file (1 = le prochain), None si le calcul n'attend plus."""
    if calcul.etat != EN_ATTENTE:
        return None
    devant = db.scalar(select(func.count()).select_from(ConseilCalcul).where(
        ConseilCalcul.etat == EN_ATTENTE,
        or_(ConseilCalcul.priorite < calcul.priorite,
            and_(ConseilCalcul.priorite == calcul.priorite, ConseilCalcul.id < calcul.id))))
    en_cours = db.scalar(select(func.count()).select_from(ConseilCalcul).where(ConseilCalcul.etat == EN_COURS))
    return devant + min(en_cours, 1) + 1


# ------------------------------------------------------------------------------------------ arrêt
def arreter(db: Session, user: User, calcul_id: int) -> ConseilCalcul:
    calcul = conseiller.lire(db, user, calcul_id)  # 404 pour un autre compte
    if calcul.etat not in ACTIFS:
        return calcul
    with atomic(db):
        # Mise à jour conditionnelle : un calcul qui vient de finir reste fini.
        fait = db.execute(update(ConseilCalcul).where(ConseilCalcul.id == calcul.id, ConseilCalcul.etat.in_(ACTIFS))
                          .values(etat=ARRETE, fin_le=_now())).rowcount
        if fait:
            journaliser(db, user, "CONSEIL_ARRETE", "plan" if calcul.plan_id else "plan_orsec",
                        calcul.plan_id or calcul.plan_orsec_id, calcul=calcul.id, cas=calcul.cas,
                        exercice=calcul.exercice)
    db.refresh(calcul)
    return calcul


# ------------------------------------------------------------------------------------------ traitement
def _delai_reprise() -> timedelta:
    return timedelta(seconds=get_settings().conseil_ia_delai_secondes + 60)


def reprendre_bloques(db: Session, maintenant: datetime | None = None) -> int:
    """Calculs en cours sans signe de vie (processus arrêté, coupure) : remis dans la file ou abandonnés."""
    maintenant = maintenant or _now()
    limite = maintenant - _delai_reprise()
    repris = 0
    for calcul in db.scalars(select(ConseilCalcul).where(ConseilCalcul.etat == EN_COURS)).all():
        vu = _aware(calcul.vu_le or calcul.debut_le or calcul.cree_le)
        if vu is not None and vu > limite:
            continue
        with atomic(db):
            if (calcul.tentatives or 0) > get_settings().conseil_ia_reprises:
                calcul.etat, calcul.erreur, calcul.fin_le = ERREUR, "abandonne", maintenant
            else:
                calcul.etat, calcul.etape, calcul.processus = EN_ATTENTE, "", None
        repris += 1
    if repris:
        log.warning("%d calcul(s) de conseil bloqué(s) repris ou abandonné(s).", repris)
    return repris


def prendre(db: Session) -> ConseilCalcul | None:
    """Prend le prochain calcul (priorité puis heure). Rien si un calcul est déjà en cours ailleurs."""
    if db.scalar(select(func.count()).select_from(ConseilCalcul).where(ConseilCalcul.etat == EN_COURS)):
        return None
    for _ in range(5):
        suivant = db.scalar(select(ConseilCalcul.id).where(ConseilCalcul.etat == EN_ATTENTE)
                            .order_by(ConseilCalcul.priorite, ConseilCalcul.id).limit(1))
        if suivant is None:
            return None
        with atomic(db):
            pris = db.execute(
                update(ConseilCalcul).where(ConseilCalcul.id == suivant, ConseilCalcul.etat == EN_ATTENTE)
                .values(etat=EN_COURS, processus=PROCESSUS, vu_le=_now(),
                        tentatives=ConseilCalcul.tentatives + 1)).rowcount
        if pris:
            calcul = db.get(ConseilCalcul, suivant)
            db.refresh(calcul)
            return calcul
    return None


def traiter(db: Session, maximum: int = 1) -> int:
    """Un tour de la file : reprise des calculs bloqués puis `maximum` calculs au plus, l'un après l'autre."""
    reprendre_bloques(db)
    faits = 0
    while faits < maximum:
        calcul = prendre(db)
        if calcul is None:
            break
        try:
            conseiller.executer(db, calcul.id)
        except NotFoundError:
            pass
        except Exception:  # une erreur imprévue ne bloque pas la file
            log.exception("Échec du calcul de conseil %s.", calcul.id)
            db.rollback()
            with atomic(db):
                calcul = db.get(ConseilCalcul, calcul.id)
                if calcul is not None and calcul.etat == EN_COURS:
                    calcul.etat, calcul.erreur, calcul.fin_le = ERREUR, "erreur_serveur", _now()
        faits += 1
    return faits


def traiter_file() -> int:
    """Tâche de fond (boucle de l'API ou worker Celery)."""
    with database.new_session() as db:
        return traiter(db)


# ------------------------------------------------------------------------------------------ lecture
def etat_pour_flux(calcul_id: int, user_id: int) -> dict | None:
    """Ce que le flux envoie (session ouverte et fermée à chaque tour)."""
    with database.new_session() as db:
        calcul = db.get(ConseilCalcul, calcul_id)
        if calcul is None or calcul.demande_par_id != user_id:
            return None
        user = db.get(User, user_id)
        if user is None or not user.actif:
            return None
        return {"id": calcul.id, "etat": calcul.etat, "etape": calcul.etape, "position": position(db, calcul),
                **conseiller.libelles(calcul, calcul.langue)}


def situation_changee(db: Session, user: User, calcul: ConseilCalcul) -> bool | None:
    """La situation a-t-elle changé depuis le calcul ? (proposer de recalculer). None si on ne peut plus la lire."""
    if calcul.etat != FINI:
        return None
    try:
        dossier = conseiller.dossier_pour(db, user, calcul)
    except DomainError:
        return None
    return conseiller._empreinte(dossier) != calcul.empreinte
