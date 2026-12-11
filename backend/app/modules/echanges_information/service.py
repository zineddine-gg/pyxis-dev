"""Échanges d'information (D16) : l'autorité du territoire et le PCF du module 4 « Communication et information ».

Le président de l'APC (plan communal) ou le wali (plan de wilaya) indique au PCF du module 4 de son territoire ce
qu'il faut annoncer à la population ; le PCF lui répond. Jusqu'au sprint 5, c'était le secrétaire général (OC-09, C5) :
ses anciens messages restent lisibles dans le fil, avec son rôle, mais il ne peut plus écrire.

Règles (toutes vérifiées par le serveur) :
- seuls deux côtés prennent part à la conversation d'un territoire : l'autorité de ce territoire (président de l'APC
  pour une commune, wali pour une wilaya) et le ou les PCF (directeurs) du module 4 de ce même territoire ; tout autre
  rôle (secrétaire général, ministre…), tout autre module et tout autre territoire sont refusés ;
- chacun ne voit que la conversation de son propre territoire : le président de l'APC ne voit pas celle de la
  wilaya, le wali ne voit pas celles des communes ;
- message de 1 à 2 000 caractères ; plan facultatif, mais alors un plan actif (déclenché) du même territoire ;
- sans compte de l'autre côté, l'envoi est refusé avec un message clair (le compte se crée dans l'administration) ;
- chaque message prévient l'autre côté (notification) et est journalisé, sans son texte.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import AUTORITE_DU_NIVEAU, Perm, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.echanges_information.models import COTE_AUTORITE, COTES_AUTORITE, MessageInformation
from app.modules.journal.service import journaliser
from app.modules.notifications.models import Notification
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.autorites import titre_autorite
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan
from app.modules.territoires.models import Territoire

MODULE_COMMUNICATION = 4
TEXTE_MAX = 2000
LIMITE_DEFAUT, LIMITE_MAX = 50, 200
OBJET = "echange_information"
NIVEAUX = {"commune", "wilaya"}
# Nom de l'autorité de chaque côté, dans les messages (« le président de l'APC de la commune de … »).
_AUTORITE_DU_COTE = {"apc": "président de l'APC", "wali": "wali"}


def nom_du_territoire(territoire: Territoire) -> str:
    return f"la {'commune' if territoire.type == 'commune' else 'wilaya'} de {territoire.nom}"


def titre_officiel(user: User) -> str | None:
    """Titre officiel affiché pour un participant (ou l'auteur d'un ancien message).

    Président de l'APC : « Président de l'APC de … » ; wali : « Wali de la wilaya de … » ; ancien message d'un
    secrétaire général : « Secrétaire général de la commune de … » ou « … de la wilaya de … ». PCF du module 4 :
    l'autorité du référentiel officiel selon le niveau du territoire, « Cabinet de wilaya » ou « Cabinet du président
    de l'APC ». Sans titre, l'écran affiche le nom du compte.
    """
    territoire = user.territoire
    if territoire is None:
        return None
    if user.role_code == RoleCode.PRESIDENT_APC and territoire.type == "commune":
        return f"Président de l'APC de {territoire.nom}"
    if user.role_code == RoleCode.WALI and territoire.type == "wilaya":
        return f"Wali de la wilaya de {territoire.nom}"
    if user.role_code == RoleCode.SECRETAIRE_GENERAL:
        return f"Secrétaire général de {nom_du_territoire(territoire)}"
    if user.role_code == RoleCode.DIRECTEUR_MODULE and user.module is not None and user.module.numero == MODULE_COMMUNICATION:
        return titre_autorite(MODULE_COMMUNICATION, territoire.type) or None
    return None


def _texte(value: object) -> str:
    # Les retours à la ligne sont gardés (consignes en plusieurs points) ; les blancs en bout de ligne retirés.
    lignes = [ligne.rstrip() for ligne in str(value or "").replace("\r\n", "\n").split("\n")]
    texte = "\n".join(lignes).strip()
    if not texte:
        raise BusinessRuleError("Le message est vide.")
    if len(texte) > TEXTE_MAX:
        raise BusinessRuleError(f"Le message ne doit pas dépasser {TEXTE_MAX} caractères ({len(texte)} actuellement).")
    return texte


class EchangeInformationService:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------ participants

    def cote(self, user: User) -> str:
        """« apc » (président de l'APC), « wali » ou « pcf » ; refuse tout compte qui ne prend pas part à la
        conversation de son territoire."""
        territoire = user.territoire
        if not user.has_permission(Perm.INFORMATION_ECHANGER) or territoire is None or territoire.type not in NIVEAUX:
            raise PermissionDeniedError("Accès refusé : ces échanges sont réservés au président de l'APC (commune) ou au "
                                        "wali (wilaya) et au PCF du module 4 « Communication et information » de leur "
                                        "territoire.")
        # L'autorité ne parle que pour le territoire de son niveau : le président de l'APC pour sa commune, le wali
        # pour sa wilaya.
        if AUTORITE_DU_NIVEAU.get(territoire.type) == user.role_code:
            return COTE_AUTORITE[territoire.type]
        if user.role_code == RoleCode.DIRECTEUR_MODULE and user.module is not None and user.module.numero == MODULE_COMMUNICATION:
            return "pcf"
        raise PermissionDeniedError("Accès refusé : seul le PCF du module 4 « Communication et information » échange "
                                    "avec le président de l'APC ou le wali.")

    def comptes(self, territoire: Territoire, cote: str) -> list[User]:
        """Comptes actifs d'un côté de la conversation sur un territoire : l'autorité de son niveau, ou le PCF."""
        stmt = select(User).where(User.actif.is_(True), User.territoire_id == territoire.id)
        if cote in COTES_AUTORITE:
            stmt = stmt.where(User.role_code == AUTORITE_DU_NIVEAU[territoire.type])
        else:
            stmt = stmt.join(Module, User.module_id == Module.id).where(
                User.role_code == RoleCode.DIRECTEUR_MODULE, Module.numero == MODULE_COMMUNICATION)
        return list(self.db.scalars(stmt.order_by(User.nom_complet)).unique())

    @staticmethod
    def cote_en_face(cote: str, territoire: Territoire) -> str:
        return "pcf" if cote in COTES_AUTORITE else COTE_AUTORITE[territoire.type]

    def interlocuteurs(self, user: User) -> list[User]:
        cote = self.cote(user)
        return self.comptes(user.territoire, self.cote_en_face(cote, user.territoire))

    def plans_actifs(self, user: User) -> list[Plan]:
        """Plans déclenchés du territoire du compte : les seuls qu'un message peut citer."""
        self.cote(user)
        stmt = select(Plan).where(Plan.territoire_id == user.territoire_id, Plan.etat == "declenche")
        return list(self.db.scalars(stmt.order_by(Plan.declenche_le.desc())).unique())

    @staticmethod
    def _recus(cote: str):
        """Messages adressés à ce côté : ceux du PCF pour l'autorité ; ceux de l'autorité (et les anciens messages du
        secrétaire général) pour le PCF."""
        if cote in COTES_AUTORITE:
            return MessageInformation.cote == "pcf"
        return MessageInformation.cote != "pcf"

    # ------------------------------------------------------------------ lecture

    def conversation(self, user: User, limit: int = LIMITE_DEFAUT, avant: int | None = None) -> tuple[list[MessageInformation], bool]:
        """Derniers messages du territoire, du plus ancien au plus récent ; vrai s'il en reste de plus anciens.
        Les anciens messages du secrétaire général (avant le sprint 6) en font partie."""
        self.cote(user)
        limit = max(1, min(int(limit or LIMITE_DEFAUT), LIMITE_MAX))
        stmt = select(MessageInformation).where(MessageInformation.territoire_id == user.territoire_id)
        if avant:
            stmt = stmt.where(MessageInformation.id < avant)
        rows = list(self.db.scalars(stmt.order_by(MessageInformation.id.desc()).limit(limit + 1)).unique())
        return list(reversed(rows[:limit])), len(rows) > limit

    def non_lus(self, user: User) -> int:
        cote = self.cote(user)
        return self.db.scalar(
            select(func.count()).select_from(MessageInformation).where(
                MessageInformation.territoire_id == user.territoire_id, self._recus(cote),
                MessageInformation.lu_le.is_(None))
        ) or 0

    # ------------------------------------------------------------------ écriture

    def envoyer(self, user: User, texte: object, plan_id: int | None = None) -> MessageInformation:
        cote = self.cote(user)
        propre = _texte(texte)
        territoire = user.territoire
        plan = None
        if plan_id:
            plan = self.db.get(Plan, plan_id)
            if plan is None or plan.territoire_id != territoire.id or plan.etat != "declenche":
                raise BusinessRuleError(f"Choisissez un plan actif de {nom_du_territoire(territoire)}, ou aucun plan.")
        en_face = self.cote_en_face(cote, territoire)
        destinataires = self.comptes(territoire, en_face)
        if not destinataires:
            if cote in COTES_AUTORITE:
                raise BusinessRuleError(
                    f"Aucun compte de PCF du module 4 « Communication et information » sur {nom_du_territoire(territoire)} : "
                    "l'administrateur de la wilaya doit le créer (comptes de la wilaya).")
            raise BusinessRuleError(
                f"Aucun compte de {_AUTORITE_DU_COTE[en_face]} sur {nom_du_territoire(territoire)} : "
                "l'administrateur de la wilaya doit le créer (comptes de la wilaya).")
        with atomic(self.db):
            message = MessageInformation(territoire_id=territoire.id, auteur_id=user.id, cote=cote, texte=propre,
                                         plan_id=plan.id if plan else None)
            self.db.add(message)
            self.db.flush()
            if cote in COTES_AUTORITE:
                annonce = (f"Le {_AUTORITE_DU_COTE[cote]} de {nom_du_territoire(territoire)} vous indique les "
                           "informations à donner à la population.")
            else:
                # Le titre officiel du référentiel : « Cabinet de wilaya » ou « Cabinet du président de l'APC ».
                titre = titre_autorite(MODULE_COMMUNICATION, territoire.type) or "PCF du module 4"
                annonce = (f"{titre} (PCF du module 4 « Communication et information » de {nom_du_territoire(territoire)}) "
                           "vous répond.")
            if plan is not None:
                annonce += f" ({plan.reference})"
            notifier(self.db, destinataires, Evenement.ECHANGE_INFORMATION, annonce, OBJET, message.id,
                     exercice=bool(plan and plan.exercice))
            # Le journal garde le fait, jamais le texte du message.
            journaliser(self.db, user, "MESSAGE_INFORMATION_ENVOYE", OBJET, message.id, territoire=territoire.nom,
                        niveau=territoire.type, cote=cote, plan=plan.reference if plan else None, longueur=len(propre))
        self.db.refresh(message)
        return message

    def marquer_lus(self, user: User) -> int:
        """Pose la date de lecture des messages reçus de l'autre côté, et lit les notifications qui les annonçaient."""
        cote = self.cote(user)
        maintenant = datetime.now(UTC)
        with atomic(self.db):
            resultat = self.db.execute(
                update(MessageInformation)
                .where(MessageInformation.territoire_id == user.territoire_id, self._recus(cote),
                       MessageInformation.lu_le.is_(None))
                .values(lu_le=maintenant, lu_par_id=user.id)
            )
            self.db.execute(
                update(Notification)
                .where(Notification.destinataire_id == user.id, Notification.objet_type == OBJET,
                       Notification.lu_le.is_(None))
                .values(lu_le=maintenant)
            )
        return resultat.rowcount or 0
