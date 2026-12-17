"""Cachet et signature scannés de l'autorité (suite 7, tâche 51).

Droits (contrôlés ici, jamais à l'écran seulement) :
- déposer, remplacer : le président de l'APC (commune) et le wali (wilaya), titulaires de leur territoire, le
  représentant qu'ils ont désigné, pendant sa délégation (module `delegations/`), et (complément de la tâche 51) le
  directeur du module 1 d'une commune, chef de l'unité de la Protection civile qui tient le secrétariat du plan ;
- retirer, revoir sa propre image : le compte qui l'a déposée (même si sa délégation est finie) ;
- lire la copie figée sur un plan : les comptes qui lisent déjà le plan entier (mêmes droits que les scans de la
  fiche 10), jamais le citoyen.

La copie figée est faite au moment de l'acte (approbation, visa), dans la même transaction que l'acte : changer ou
retirer son image plus tard ne modifie pas un plan déjà approuvé ou visé.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.cachets.models import ACTES, SORTES, CachetActe, ImageAutorite
from app.modules.cachets.stockage import CachetStorage
from app.modules.journal.service import journaliser
from app.modules.plans.destinataires import delegation_de, est_autorite

LIBELLES_SORTE = {"cachet": "cachet", "signature": "signature"}


def _now() -> datetime:
    return datetime.now(UTC)


def stockage() -> CachetStorage:
    from app.core.config import get_settings

    settings = get_settings()
    return CachetStorage(settings.upload_dir, settings.max_cachet_ko)


def est_secretariat_communal(user: User) -> bool:
    """Directeur (PCF) du module 1 d'une commune : chef de l'unité de la Protection civile, qui tient le secrétariat du
    plan communal (« أمانة مخطط تنظيم النجدة للبلدية : رئيس وحدة الحماية المدنية », fiche de visa du dossier réel)."""
    territoire = user.territoire
    return (user.role_code == RoleCode.DIRECTEUR_MODULE and user.module is not None and user.module.numero == 1
            and territoire is not None and territoire.type == "commune")


def est_secretariat_plan(user: User) -> bool:
    """Suite 8, tâche 57 : directeur (PCF) du module 1 d'une commune ou de la wilaya, qui tient le secrétariat du plan
    de son territoire. Au niveau de la wilaya (directeur de la Protection civile), choix de l'application à la demande
    du chef de projet (« wilaya : approbation du wali, puis le secrétariat ») : le dossier réel ne montre que la case
    communale."""
    territoire = user.territoire
    return (user.role_code == RoleCode.DIRECTEUR_MODULE and user.module is not None and user.module.numero == 1
            and territoire is not None and territoire.type in ("commune", "wilaya"))


def _sorte(sorte: str) -> str:
    if sorte not in SORTES:
        raise BusinessRuleError("Choisissez le cachet ou la signature.")
    return sorte


class CachetService:
    def __init__(self, db: Session, fichiers: CachetStorage | None = None):
        self.db = db
        self._fichiers = fichiers

    @property
    def fichiers(self) -> CachetStorage:
        if self._fichiers is None:
            self._fichiers = stockage()
        return self._fichiers

    # ------------------------------------------------------------------ droits

    def qualite_depot(self, user: User) -> str | None:
        """« autorite » (P/APC, wali titulaires), « representant » (délégation en cours), « secretariat » (directeur du
        module 1 d'une commune ou de la wilaya, suite 8), sinon None."""
        territoire = user.territoire
        if (user.role_code in (RoleCode.PRESIDENT_APC, RoleCode.WALI) and territoire is not None
                and est_autorite(user, territoire)):
            return "autorite"
        if delegation_de(self.db, user) is not None:
            return "representant"
        if est_secretariat_plan(user):
            return "secretariat"
        return None

    def _exiger_depot(self, user: User) -> str:
        qualite = self.qualite_depot(user)
        if qualite is None:
            raise PermissionDeniedError(
                "Seuls le président de l'APC, le wali, leur représentant désigné et le chef de la Protection civile "
                "(module 1 de la commune ou de la wilaya) déposent un cachet et une signature."
            )
        return qualite

    # ------------------------------------------------------------------ profil

    def _images(self, user_id: int) -> dict[str, ImageAutorite]:
        rows = self.db.scalars(select(ImageAutorite).where(ImageAutorite.user_id == user_id))
        return {r.sorte: r for r in rows}

    def etat(self, user: User) -> dict:
        images = self._images(user.id)
        return {
            "qualite": self.qualite_depot(user),
            "cachet": images["cachet"].depose_le if "cachet" in images else None,
            "signature": images["signature"].depose_le if "signature" in images else None,
        }

    def deposer(self, user: User, sorte: str, flux: BinaryIO | None, content_type: str | None) -> dict:
        sorte = _sorte(sorte)
        qualite = self._exiger_depot(user)  # droits d'abord : un compte non autorisé reçoit 403, fichier ou pas
        if flux is None:
            raise BusinessRuleError("Aucun fichier joint.")
        contenu, extension = self.fichiers.reencoder(flux, content_type)
        nom = self.fichiers.enregistrer(contenu, extension)
        ancien: str | None = None
        try:
            with atomic(self.db):
                ligne = self._images(user.id).get(sorte)
                if ligne is None:
                    self.db.add(ImageAutorite(user_id=user.id, sorte=sorte, fichier=nom, depose_le=_now()))
                else:
                    ancien, ligne.fichier, ligne.depose_le = ligne.fichier, nom, _now()
                journaliser(self.db, user, "CACHET_SIGNATURE_DEPOSE", "utilisateur", user.id, sorte=sorte,
                            remplace=ancien is not None, qualite=qualite)
        except BaseException:
            self.fichiers.delete(nom)
            raise
        self.fichiers.delete(ancien)
        return self.etat(user)

    def retirer(self, user: User, sorte: str) -> dict:
        sorte = _sorte(sorte)
        ligne = self._images(user.id).get(sorte)
        if ligne is None:
            raise NotFoundError("Aucune image déposée.")
        nom = ligne.fichier
        with atomic(self.db):
            self.db.delete(ligne)
            journaliser(self.db, user, "CACHET_SIGNATURE_RETIRE", "utilisateur", user.id, sorte=sorte)
        self.fichiers.delete(nom)
        return self.etat(user)

    def image_du_compte(self, user: User, sorte: str):
        ligne = self._images(user.id).get(_sorte(sorte))
        chemin = self.fichiers.path(ligne.fichier if ligne else None)
        if chemin is None:
            raise NotFoundError("Aucune image déposée.")
        return chemin, self.fichiers.media_type(chemin.name)

    # ------------------------------------------------------------------ copie figée à l'acte

    def preparer_copie(self, auteur: User) -> dict[str, str]:
        """Avant la transaction de l'acte : recopie les images actuelles de l'auteur (nouveaux fichiers)."""
        copies: dict[str, str] = {}
        for sorte, ligne in self._images(auteur.id).items():
            copie = self.fichiers.copier(ligne.fichier)
            if copie:
                copies[sorte] = copie
        return copies

    def annuler_copie(self, copies: dict[str, str]) -> None:
        for nom in copies.values():
            self.fichiers.delete(nom)

    def attacher(self, plan, acte: str, auteur: User, copies: dict[str, str]) -> list[str]:
        """Dans la transaction de l'acte (plan déjà verrouillé) : attache la copie figée au plan. Renvoie les fichiers
        d'une copie précédente du même acte (nouvelle approbation après renvoi), à supprimer après la transaction."""
        if acte not in ACTES:
            raise ValueError(acte)
        ancien = self.db.scalar(select(CachetActe).where(CachetActe.plan_id == plan.id, CachetActe.acte == acte))
        a_supprimer: list[str] = []
        if ancien is not None:
            a_supprimer = [n for n in (ancien.cachet, ancien.signature) if n]
            self.db.delete(ancien)
            self.db.flush()
        territoire = auteur.territoire
        self.db.add(CachetActe(
            plan_id=plan.id, acte=acte, auteur_id=auteur.id, nom=auteur.nom_complet, role_code=auteur.role_code,
            territoire=territoire.nom if territoire is not None else "", le=_now(),
            cachet=copies.get("cachet"), signature=copies.get("signature"),
        ))
        journaliser(self.db, auteur, "PLAN_ORSEC_CACHET_FIGE", "plan_orsec", plan.id, acte=acte,
                    cachet="cachet" in copies, signature="signature" in copies)
        return a_supprimer

    def nettoyer(self, noms: list[str]) -> None:
        for nom in noms:
            self.fichiers.delete(nom)

    # ------------------------------------------------------------------ lecture sur le plan

    def du_plan(self, plan_id: int) -> list[CachetActe]:
        return list(self.db.scalars(
            select(CachetActe).where(CachetActe.plan_id == plan_id).order_by(CachetActe.le, CachetActe.id)
        ))

    def image_du_plan(self, user: User, plan_id: int, acte: str, sorte: str):
        """Mêmes droits que la lecture du plan entier (scans de la fiche 10) ; jamais le citoyen."""
        from app.modules.redaction.service import RedactionService

        sorte = _sorte(sorte)
        if user.role_code == RoleCode.CITOYEN:
            raise PermissionDeniedError("Le cachet et la signature de l'autorité ne sont pas publiés.")
        RedactionService(self.db).get_entier_for(plan_id, user)
        ligne = self.db.scalar(select(CachetActe).where(CachetActe.plan_id == plan_id, CachetActe.acte == acte))
        nom = getattr(ligne, sorte) if ligne is not None else None
        chemin = self.fichiers.path(nom)
        if chemin is None:
            raise NotFoundError("Aucune image pour cet acte.")
        return chemin, self.fichiers.media_type(chemin.name)
