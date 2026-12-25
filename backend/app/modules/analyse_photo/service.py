"""Programmation, tâche de fond, lecture, relance et avis de l'analyse des photos (suite 5, tâche 33).

- Programmée juste après l'enregistrement du signalement, dans une transaction à part : une erreur ici ne touche
  jamais le signalement, qui est déjà parti.
- Tâche de fond : 3 essais au plus, espacés (1 min, puis 5 min ; réglables). Une photo n'est analysée qu'une fois,
  même avec plusieurs processus : la tâche ne tourne que dans le processus qui tient un verrou de PostgreSQL (même
  méthode que les autres tâches de fond, `VerrouTaches`) et chaque analyse est prise par une mise à jour conditionnelle
  (`en_attente` → `en_cours`) qu'un seul processus peut réussir. Une analyse restée `en_cours` après un arrêt du
  serveur (plus longue que le délai d'un appel et une marge) est reprise.
- Droits : l'analyse est lue par les comptes qui lisent déjà la photo (les PCO à qui le signalement a été envoyé),
  sauf le citoyen ; 404 pour les autres, comme un signalement inexistant. L'avis et la relance sont réservés au PCO
  de la Protection civile (module 1).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.config import get_settings
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.analyse_photo import referentiels as ref
from app.modules.analyse_photo.client import EchecAnalyse, analyser_fichier
from app.modules.analyse_photo.croisement import accord_avec_type, croiser
from app.modules.analyse_photo.models import AnalysePhoto, EtatAnalyse
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.signalements.models import Signalement
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.signalements.service import SignalementService
from app.modules.signalements.storage import PhotoStorage

log = logging.getLogger("cadm.analyse_photo")

# Marge ajoutée au délai d'un appel avant de considérer qu'une analyse `en_cours` a été interrompue.
MARGE_REPRISE_S = 60


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(valeur: datetime | None) -> datetime | None:
    if valeur is None:
        return None
    return valeur if valeur.tzinfo else valeur.replace(tzinfo=UTC)


def active() -> bool:
    return bool(get_settings().analyse_photo_active)


def programmer(db: Session, signalement: Signalement) -> AnalysePhoto | None:
    """Crée l'analyse `en_attente` d'un signalement avec photo (rien si l'analyse est désactivée)."""
    if not active() or not signalement.photo_fichier:
        return None
    # Lot 1 : jamais d'analyse de la photo d'un signalement d'exercice (l'IA d'aide est muette pendant un exercice).
    if signalement.exercice:
        return None
    with atomic(db):
        existante = db.scalar(select(AnalysePhoto).where(AnalysePhoto.signalement_id == signalement.id))
        if existante is not None:
            return existante
        analyse = AnalysePhoto(signalement_id=signalement.id, etat=EtatAnalyse.EN_ATTENTE)
        db.add(analyse)
        db.flush()
    return analyse


def programmer_sans_risque(db: Session, signalement: Signalement) -> None:
    """Appelée après la création du signalement : une erreur est journalisée, jamais remontée au citoyen."""
    try:
        programmer(db, signalement)
    except Exception:
        db.rollback()
        log.exception("Analyse de la photo non programmée (le signalement %s est bien enregistré).", signalement.id)


def effacer_pour(db: Session, signalement_id: int) -> int:
    """Loi 25-11 : l'analyse et l'avis sont effacés en même temps que la photo. Rend le nombre de lignes effacées."""
    lignes = list(db.scalars(select(AnalysePhoto).where(AnalysePhoto.signalement_id == signalement_id)))
    for ligne in lignes:
        db.delete(ligne)
    return len(lignes)


# ---------------------------------------------------------------------------------------------- tâche de fond


def _delai_essai(essais: int) -> timedelta:
    delais = get_settings().analyse_photo_delais_essais_secondes or [60]
    return timedelta(seconds=delais[min(essais, len(delais)) - 1])


def reprendre_interrompues(db: Session) -> int:
    """Remet `en_attente` les analyses restées `en_cours` trop longtemps (serveur arrêté pendant l'analyse)."""
    settings = get_settings()
    limite = _now() - timedelta(seconds=settings.analyse_photo_timeout_secondes + MARGE_REPRISE_S)
    reprises = 0
    for analyse in list(
        db.scalars(select(AnalysePhoto).where(AnalysePhoto.etat == EtatAnalyse.EN_COURS, AnalysePhoto.debut_le < limite))
    ):
        definitive = analyse.essais >= settings.analyse_photo_essais_max
        resultat = db.execute(
            update(AnalysePhoto)
            .where(
                AnalysePhoto.id == analyse.id,
                AnalysePhoto.etat == EtatAnalyse.EN_COURS,
                AnalysePhoto.essais == analyse.essais,
            )
            .values(
                etat=EtatAnalyse.ECHEC if definitive else EtatAnalyse.EN_ATTENTE,
                erreur="interrompue",
                prochain_essai_le=None,
                termine_le=_now() if definitive else None,
                maj_le=_now(),
            )
        )
        if resultat.rowcount == 1:
            reprises += 1
            if definitive:
                journaliser(
                    db, None, "ANALYSE_PHOTO_ECHEC", "signalement", analyse.signalement_id,
                    erreur="interrompue", essais=analyse.essais,
                )
    db.commit()
    return reprises


def prendre_suivante(db: Session) -> tuple[int, int] | None:
    """Prend une analyse en attente (mise à jour conditionnelle : un seul processus réussit). Rend (id, essai)."""
    maintenant = _now()
    candidats = db.scalars(
        select(AnalysePhoto.id)
        .where(
            AnalysePhoto.etat == EtatAnalyse.EN_ATTENTE,
            (AnalysePhoto.prochain_essai_le.is_(None)) | (AnalysePhoto.prochain_essai_le <= maintenant),
        )
        .order_by(AnalysePhoto.id)
        .limit(20)
    ).all()
    for analyse_id in candidats:
        resultat = db.execute(
            update(AnalysePhoto)
            .where(AnalysePhoto.id == analyse_id, AnalysePhoto.etat == EtatAnalyse.EN_ATTENTE)
            .values(
                etat=EtatAnalyse.EN_COURS,
                essais=AnalysePhoto.essais + 1,
                debut_le=maintenant,
                maj_le=maintenant,
                prochain_essai_le=None,
            )
        )
        db.commit()
        if resultat.rowcount == 1:
            essai = db.scalar(select(AnalysePhoto.essais).where(AnalysePhoto.id == analyse_id))
            return analyse_id, int(essai or 1)
    return None


def traiter(db: Session, analyse_id: int, essai: int, storage: PhotoStorage) -> str:
    """Analyse la photo prise par `prendre_suivante`. Rend l'état final de cet essai."""
    analyse = db.get(AnalysePhoto, analyse_id)
    signalement = db.get(Signalement, analyse.signalement_id) if analyse else None
    if analyse is None or signalement is None:
        return "effacee"
    chemin = storage.path(signalement.photo_fichier) if signalement.photo_fichier else None
    db.commit()  # rien n'est tenu ouvert pendant l'appel au modèle (jusqu'à plusieurs minutes)
    condition = (
        AnalysePhoto.id == analyse_id,
        AnalysePhoto.etat == EtatAnalyse.EN_COURS,
        AnalysePhoto.essais == essai,
    )
    try:
        resultat = analyser_fichier(chemin)
    except EchecAnalyse as echec:
        settings = get_settings()
        definitif = echec.definitif or essai >= settings.analyse_photo_essais_max
        valeurs = {"erreur": echec.code, "maj_le": _now()}
        if definitif:
            valeurs |= {"etat": EtatAnalyse.ECHEC, "termine_le": _now()}
        else:
            valeurs |= {"etat": EtatAnalyse.EN_ATTENTE, "prochain_essai_le": _now() + _delai_essai(essai)}
        ecrit = db.execute(update(AnalysePhoto).where(*condition).values(**valeurs)).rowcount == 1
        if ecrit and definitif:
            journaliser(db, None, "ANALYSE_PHOTO_ECHEC", "signalement", signalement.id, erreur=echec.code, essais=essai)
        db.commit()
        log.info("Analyse de la photo du signalement %s : %s (essai %d).", signalement.id, echec.code, essai)
        return EtatAnalyse.ECHEC if definitif else EtatAnalyse.EN_ATTENTE
    ecrit = (
        db.execute(
            update(AnalysePhoto)
            .where(*condition)
            .values(
                etat=EtatAnalyse.TERMINEE,
                resultat=resultat.analyse,
                modele=resultat.modele,
                duree_ms=resultat.duree_ms,
                erreur=None,
                termine_le=_now(),
                maj_le=_now(),
            )
        ).rowcount
        == 1
    )
    if ecrit:
        journaliser(
            db, None, "ANALYSE_PHOTO_FAITE", "signalement", signalement.id,
            modele=resultat.modele, duree_ms=resultat.duree_ms, essais=essai,
        )
    db.commit()
    return EtatAnalyse.TERMINEE


def analyser_en_attente(db: Session, storage: PhotoStorage, maximum: int = 20) -> int:
    """Un passage de la tâche de fond : reprend les analyses interrompues puis traite jusqu'à `maximum` photos."""
    if not active():
        return 0
    reprendre_interrompues(db)
    traitees = 0
    while traitees < maximum:
        prise = prendre_suivante(db)
        if prise is None:
            break
        traiter(db, *prise, storage)
        traitees += 1
    return traitees


# ------------------------------------------------------------------------------------------- lecture et avis


class AnalysePhotoService:
    def __init__(self, db: Session):
        self.db = db
        self.signalements = SignalementService(db)

    def _lisible(self, signalement_id: int, user: User) -> tuple[Signalement, AnalysePhoto]:
        """Signalement et analyse si le compte lit déjà la photo, sauf le citoyen. 404 sinon (fonction désactivée,
        pas d'analyse, autre territoire ou autre module)."""
        if not active() or user.role_code == RoleCode.CITOYEN:
            raise NotFoundError("Analyse introuvable.")
        signalement = self.signalements.repo.get(signalement_id)
        if (
            signalement is None
            or signalement.auteur_id == user.id
            or not signalement.photo_fichier
            or not self.signalements.peut_lire(signalement, user)
        ):
            raise NotFoundError("Analyse introuvable.")
        # Lot 1 : signalement d'exercice : l'IA d'aide est muette (409).
        from app.modules.exercices.ia_muette import refuser_pendant_exercice

        refuser_pendant_exercice(signalement.exercice)
        analyse = self.db.scalar(select(AnalysePhoto).where(AnalysePhoto.signalement_id == signalement_id))
        if analyse is None:
            raise NotFoundError("Analyse introuvable.")
        return signalement, analyse

    def _pco_secours(self, user: User) -> None:
        if user.role_code != RoleCode.RESPONSABLE_MODULE or user.module is None or user.module.numero != MODULE_SECOURS:
            raise PermissionDeniedError("Réservé au PCO de la Protection civile (module 1).")

    def lire(self, signalement_id: int, user: User) -> dict:
        signalement, analyse = self._lisible(signalement_id, user)
        return self.vue(signalement, analyse, user)

    def vue(self, signalement: Signalement, analyse: AnalysePhoto, user: User) -> dict:
        termine = analyse.etat == EtatAnalyse.TERMINEE and analyse.resultat is not None
        pco = (
            user.role_code == RoleCode.RESPONSABLE_MODULE
            and user.module is not None
            and user.module.numero == MODULE_SECOURS
        )
        return {
            "signalement_id": signalement.id,
            "etat": analyse.etat,
            "resultat": analyse.resultat if termine else None,
            "croisement": croiser(self.db, signalement, analyse.resultat) if termine else None,
            "modele": analyse.modele,
            "duree_ms": analyse.duree_ms,
            "essais": analyse.essais,
            "erreur": analyse.erreur,
            "cree_le": analyse.cree_le,
            "termine_le": analyse.termine_le,
            "avis": (
                {
                    "avis": analyse.avis,
                    "motif": analyse.avis_motif,
                    "precision": analyse.avis_precision,
                    "le": analyse.avis_le,
                }
                if analyse.avis
                else None
            ),
            "peut_relancer": pco and analyse.etat == EtatAnalyse.ECHEC,
            "peut_donner_avis": pco and termine,
            # Suite 7, tâche 49 : écart avec le type déclaré → bouton « Corriger le type » pour le PCO seulement.
            **self._correction(signalement, analyse.resultat if termine else None, user),
        }

    def _correction(self, signalement: Signalement, resultat: dict | None, user: User) -> dict:
        peut = self.signalements.peut_corriger_type(signalement, user)
        types: list[str] = []
        if peut and resultat is not None:
            accord = accord_avec_type(signalement.categorie, resultat)
            if accord["accord"] == "ecart":
                for element in accord["elements_autres"]:
                    code = ref.TYPE_PROPOSE.get(element)
                    if code and code != signalement.categorie and code not in types:
                        types.append(code)
        return {"peut_corriger_type": peut, "types_proposes": types}

    def relancer(self, signalement_id: int, user: User) -> dict:
        signalement, analyse = self._lisible(signalement_id, user)
        self._pco_secours(user)
        if analyse.etat != EtatAnalyse.ECHEC:
            raise ConflictError("Seule une analyse impossible peut être relancée.")
        with atomic(self.db):
            analyse.etat = EtatAnalyse.EN_ATTENTE
            analyse.essais = 0
            analyse.erreur = None
            analyse.prochain_essai_le = None
            analyse.termine_le = None
            analyse.maj_le = _now()
            journaliser(self.db, user, "ANALYSE_PHOTO_RELANCEE", "signalement", signalement.id)
        return self.vue(signalement, analyse, user)

    def donner_avis(
        self, signalement_id: int, user: User, avis: str, motif: str | None, precision: str | None
    ) -> dict:
        signalement, analyse = self._lisible(signalement_id, user)
        self._pco_secours(user)
        if analyse.etat != EtatAnalyse.TERMINEE:
            raise ConflictError("L'avis se donne sur une analyse terminée.")
        if avis not in ref.AVIS:
            raise BusinessRuleError("Avis inconnu.")
        motif = motif or None
        precision = " ".join((precision or "").split()) or None
        if motif is not None and motif not in ref.MOTIFS_AVIS:
            raise BusinessRuleError("Motif inconnu.")
        if avis != "juste" and motif is None:
            raise BusinessRuleError("Choisissez un motif dans la liste.")
        if motif == "autre" and precision is None:
            raise BusinessRuleError("Précisez le motif « Autre ».")
        if precision is not None and len(precision) > ref.PRECISION_MAX:
            raise BusinessRuleError(f"Précision trop longue ({ref.PRECISION_MAX} caractères au plus).")
        with atomic(self.db):
            analyse.avis = avis
            analyse.avis_motif = motif
            analyse.avis_precision = precision
            analyse.avis_par_id = user.id
            analyse.avis_le = _now()
            analyse.maj_le = _now()
            journaliser(
                self.db, user, "ANALYSE_PHOTO_AVIS", "signalement", signalement.id,
                avis=avis, motif=motif, modele=analyse.modele,
            )
        return self.vue(signalement, analyse, user)

    def statistiques(self) -> dict:
        """Pour mesurer l'IA (administrateur) : comptes par état, par modèle et par avis. Aucune donnée personnelle."""
        par_etat = dict(self.db.execute(select(AnalysePhoto.etat, func.count()).group_by(AnalysePhoto.etat)).all())
        lignes = self.db.execute(
            select(AnalysePhoto.modele, AnalysePhoto.avis, AnalysePhoto.avis_motif, func.count())
            .where(AnalysePhoto.etat == EtatAnalyse.TERMINEE)
            .group_by(AnalysePhoto.modele, AnalysePhoto.avis, AnalysePhoto.avis_motif)
        ).all()
        modeles: dict[str, dict] = {}
        for modele, avis, motif, nombre in lignes:
            m = modeles.setdefault(modele or "inconnu", {"analyses": 0, "avis": {}, "motifs": {}})
            m["analyses"] += nombre
            cle = avis or "sans_avis"
            m["avis"][cle] = m["avis"].get(cle, 0) + nombre
            if motif:
                m["motifs"][motif] = m["motifs"].get(motif, 0) + nombre
        duree = self.db.scalar(
            select(func.avg(AnalysePhoto.duree_ms)).where(AnalysePhoto.etat == EtatAnalyse.TERMINEE)
        )
        return {
            "par_etat": {e: int(par_etat.get(e, 0)) for e in EtatAnalyse.TOUS},
            "par_modele": modeles,
            "duree_moyenne_ms": int(duree) if duree is not None else None,
        }
