"""Règles métier des signalements : création et routage, consultation, confirmation et rejet (RG-O02 à RG-O04)."""

from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.hors_ligne.service import Envoi, heure_corrigee
from app.modules.coordination_securite.association import associer_module_securite
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.risques.surveillance import alerter_si_zone_surveillee
from app.modules.signalements import exceptions as err
from app.modules.signalements.models import CorrectionType, Signalement
from app.modules.signalements.referentiels import (
    CATEGORIES,
    DEGATS_AGRICOLES,
    EVENEMENTS,
    GRAVITES,
    MOTIFS_CORRECTION_TYPE,
    PRECISION_CORRECTION_MAX,
    STATUTS_SANS_CORRECTION,
    Statut,
    type_of,
)
from app.modules.signalements.repository import SignalementRepository
from app.modules.signalements.routage import (
    MODULE_SECOURS,
    alerter_modules_intervention,
    reorienter_apres_correction,
    router_signalement,
)
from app.modules.signalements.schemas import ActionsIaOut, MesureIaOut, SignalementIn, SuggestionIn, SuggestionOut
from app.modules.signalements.storage import PhotoStorage
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_couverts

# Les alertes des citoyens sont traitées par le PCO ; le PCF n'intervient qu'à partir du « hors de contrôle ».
ROLES_DECISION = {RoleCode.RESPONSABLE_MODULE}


def heure_signalement(envoi: Envoi | None) -> datetime | None:
    """Suite 11, tâche 86 : heure réelle d'un signalement fait hors ligne (heure du téléphone corrigée du décalage de
    son horloge, jamais après la réception). Vide quand il part tout de suite. Une horloge fausse ne fait jamais
    refuser un signalement (choix de l'application)."""
    if envoi is None or envoi.fait_le is None:
        return None
    return min(heure_corrigee(envoi), datetime.now(UTC))


class SignalementService:
    def __init__(self, db: Session, storage: PhotoStorage | None = None):
        self.db = db
        self.repo = SignalementRepository(db)
        self.territoires = TerritoireRepository(db)
        self.modules = ModuleRepository(db)
        self.storage = storage

    # ------------------------------------------------------------------ création

    def create(
        self,
        auteur: User,
        data: SignalementIn,
        photo: BinaryIO | None = None,
        photo_type: str | None = None,
        exercice_id: int | None = None,
        envoi: "Envoi | None" = None,
    ) -> Signalement:
        """Lot 1 (18/12) : `exercice_id` est donné seulement par le pilote d'un exercice lancé
        (`ExerciceService.creer_signalement`) : le signalement est alors marqué exercice (source « exercice »). La route
        des citoyens ne le donne jamais : un signalement de citoyen est toujours réel."""
        # Suite 11, tâche 86 : un signalement renvoyé avec la même clé (réseau revenu, réponse perdue) n'est pas
        # créé deux fois : le premier est rendu tel quel.
        if envoi is not None and envoi.action_id:
            deja = self.db.scalar(select(Signalement).where(
                Signalement.cle_envoi == envoi.action_id, Signalement.auteur_id == auteur.id))
            if deja is not None:
                return deja
        signale_le = heure_signalement(envoi)
        commune = self._commune(data)
        wilaya = self.territoires.wilaya_of(commune)
        type_code = type_of(data.categorie)
        fichier = self.storage.save(photo, photo_type) if photo is not None and self.storage else None
        try:
            with atomic(self.db):
                signalement = self.repo.add(
                    Signalement(
                        auteur_id=auteur.id,
                        statut=Statut.NON_VERIFIE,
                        photo_fichier=fichier,
                        commune_id=commune.id,
                        commune=commune.nom,
                        wilaya=wilaya.nom if wilaya else "",
                        type_code=type_code if self.modules.get_type(type_code or "") else None,
                        exercice=exercice_id is not None,
                        exercice_id=exercice_id,
                        source="exercice" if exercice_id is not None else "citoyen",
                        cle_envoi=envoi.action_id if envoi is not None else None,
                        signale_le=signale_le,
                        **data.model_dump(exclude={"commune_id"}),
                    )
                )
                self.db.refresh(signalement)
                journaliser(
                    self.db, auteur, "SIGNALEMENT_CREE", "signalement", signalement.id, commune=commune.nom,
                    **({"exercice": True, "exercice_id": exercice_id, "source": "exercice"}
                       if exercice_id is not None else {}),
                )
                router_signalement(self.db, signalement)
        except BaseException:
            if fichier and self.storage:
                self.storage.delete(fichier)
            raise
        return signalement

    def _commune(self, data: SignalementIn):
        """Commune choisie par le citoyen, sinon déduite de la position (commune la plus proche)."""
        if data.commune_id is not None:
            commune = self.territoires.get(data.commune_id)
            if commune is None or commune.type != "commune":
                raise NotFoundError("Commune introuvable.")
            return commune
        commune = self.territoires.nearest_commune(data.latitude, data.longitude)
        if commune is None:
            raise BusinessRuleError("Impossible de déterminer la commune : choisissez-la dans la liste.")
        return commune

    # ------------------------------------------------------------------ consultation

    def mine(self, auteur: User, statut: str | None = None, limit: int | None = None, offset: int = 0) -> list[Signalement]:
        return self.repo.list(auteur_id=auteur.id, statut=statut, limit=limit, offset=offset)

    def _visible_ids(self, user: User) -> set[int]:
        if user.role_code not in ROLES_DECISION:
            return set()
        return self.repo.visible_ids(user.id, user.module_id, territoires_couverts(self.db, user))

    def alertes_module(
        self, user: User, statut: str | None = None, limit: int | None = None, offset: int = 0
    ) -> list[Signalement]:
        """Alertes de son module sur son territoire (un responsable du module 2 ne voit pas le module 1)."""
        return self.repo.by_ids(self._visible_ids(user), statut, limit=limit, offset=offset)

    def get(self, signalement_id: int) -> Signalement:
        signalement = self.repo.get(signalement_id)
        if signalement is None:
            raise err.SignalementNotFound()
        return signalement

    def get_for(self, signalement_id: int, user: User) -> Signalement:
        """L'auteur voit son signalement ; un rôle de module, ceux qui lui ont été routés."""
        signalement = self.repo.get(signalement_id)
        if signalement is not None and (signalement.auteur_id == user.id or signalement.id in self._visible_ids(user)):
            return signalement
        # Même réponse qu'un identifiant inexistant : on ne révèle pas les signalements des autres.
        raise err.SignalementNotFound()

    def can_see(self, signalement: Signalement, user: User) -> bool:
        return signalement.id in self._visible_ids(user)

    def actions_ia(
        self,
        signalement_id: int,
        user: User,
        categorie: str | None = None,
        gravite: int | None = None,
    ) -> ActionsIaOut:
        """Propose des mesures ORSEC sourcées pour un signalement accessible à l'utilisateur (EQ02-385).

        La lecture du signalement passe par les mêmes contrôles que le détail : aucun
        rôle non autorisé ne peut obtenir son contenu par cette route.
        """
        signalement = self.get_for(signalement_id, user)
        # Lot 1 : l'IA d'aide est muette pendant un exercice (409).
        from app.modules.exercices.ia_muette import refuser_pendant_exercice

        refuser_pendant_exercice(signalement.exercice)
        code = categorie or signalement.categorie
        # Le front peut envoyer le type d'événement (« inondation ») ou, à défaut, la catégorie C1-C10.
        libelle = CATEGORIES.get(code) or next(
            (nom for nom, cat in EVENEMENTS.values() if cat == code), None
        )
        lieu = ", ".join(part for part in (signalement.commune, signalement.adresse) if part)
        payload = {
            "type_catastrophe": (libelle or code)[:200],
            "gravite": gravite or signalement.gravite or 1,
            "description": (signalement.description or "non renseignée")[:2000],
            "degats": [DEGATS_AGRICOLES.get(d, d) for d in (signalement.degats or [])],
            "nombre_personnes": signalement.nombre_personnes,
            "lieu": lieu[:300] or None,
        }
        # Import local : le module assistant ne dépend pas des signalements.
        from app.modules.assistant_ia.service import AssistantIAService

        data = AssistantIAService().proposer_actions(payload)
        mesures = [MesureIaOut(**mesure) for mesure in data.get("mesures", [])]
        return ActionsIaOut(
            mesures=mesures,
            sources=list(data.get("sources", [])),
            abstention=bool(data.get("abstention")) or not mesures,
        )

    def photo_path(self, signalement_id: int, user: User) -> Path:
        signalement = self.get_for(signalement_id, user)
        path = self.storage.path(signalement.photo_fichier) if signalement.photo_fichier and self.storage else None
        if path is None:
            raise err.PhotoNotFound()
        return path

    # ------------------------------------------------------------------ décision (RG-O04)

    def _decidable(self, signalement_id: int, user: User) -> Signalement:
        if user.role_code not in ROLES_DECISION:
            raise PermissionDeniedError("Seul le responsable de module (PCO) décide d'un signalement.")
        signalement = self.get_for(signalement_id, user)
        if user.module is None or user.module.numero != MODULE_SECOURS:
            raise PermissionDeniedError("Seule la Protection civile dit si une alerte est vraie ou fausse.")
        if signalement.statut != Statut.NON_VERIFIE:
            # Le premier PCO qui confirme (ou rejette) prend en charge.
            raise err.AlreadyDecided()
        return signalement

    def confirmer(
        self, signalement_id: int, user: User, gravite: int, motif: str | None = None, categorie: str | None = None
    ) -> Signalement:
        """Vraie alerte : la Protection civile la prend en charge, puis les autres modules de l'intervention sont
        alertés. Elle peut corriger le type choisi par le citoyen : c'est lui qui décide des modules (OC-11)."""
        if gravite not in GRAVITES:
            raise BusinessRuleError("Gravité inconnue (1 à 4).")
        if categorie is not None and categorie not in EVENEMENTS:
            raise BusinessRuleError("Type de catastrophe inconnu.")
        signalement = self._decidable(signalement_id, user)
        self._exiger_type_exercice(signalement, categorie)
        with atomic(self.db):
            ancienne = signalement.categorie
            if categorie is not None and categorie != ancienne:
                signalement.categorie = categorie
                signalement.type_code = type_of(categorie)
                self.db.flush()
                self.db.refresh(signalement, ["type_ref"])
            signalement.statut = Statut.CONFIRME
            signalement.gravite = gravite
            signalement.module_id = user.module_id
            signalement.motif_decision = (motif or "").strip() or None
            signalement.decide_par_id = user.id
            signalement.decide_le = datetime.now(UTC)
            journaliser(
                self.db, user, "SIGNALEMENT_CONFIRME", "signalement", signalement.id,
                gravite=gravite, module=user.module.numero if user.module else None,
                **({"type_choisi": CATEGORIES.get(ancienne, ancienne), "type_corrige": CATEGORIES[categorie]}
                   if categorie is not None and categorie != ancienne else {}),
            )
            alerter_modules_intervention(self.db, signalement)
            # OC-12 C5 (D31) : le module 2 « Sécurité et ordre public » est associé à chaque alerte confirmée.
            associer_module_securite(self.db, signalement)
            # OC-12 C3 (D29) : alerte au PCO de la Protection civile si l'alerte tombe dans une zone surveillée ou interdite.
            alerter_si_zone_surveillee(self.db, signalement)
            # Lot 1 (règle du 14/12 : le réel passe avant l'exercice) : un vrai signalement confirmé pendant un
            # exercice du même type suit son circuit ; l'autorité de l'exercice est invitée à l'arrêter.
            from app.modules.exercices.service import inviter_a_arreter_pour_signalement

            inviter_a_arreter_pour_signalement(self.db, signalement, user)
            notifier(
                self.db, [signalement.auteur], Evenement.SIGNALEMENT_SUIVI,
                f"Votre signalement {signalement.reference} a été confirmé : les secours sont informés.",
                "signalement", signalement.id,
            )
        self.db.refresh(signalement)
        return signalement

    @staticmethod
    def _exiger_type_exercice(signalement: Signalement, categorie: str | None) -> None:
        """Relecture des lots 0-1 (choix de l'application) : un signalement d'exercice garde le type de catastrophe de
        l'exercice programmé (contrôlé à sa création par le pilote). La Protection civile peut préciser l'événement
        dans ce type, pas en changer : le plan d'exercice, le programme (art. 47) et le rapport (art. 48) portent sur
        le type de l'exercice."""
        if signalement.exercice and categorie is not None and type_of(categorie) != signalement.type_code:
            raise ConflictError(
                "Signalement d'exercice : son type de catastrophe est celui de l'exercice programmé, il ne change pas."
            )

    # ------------------------------------------------------------------ correction du type (suite 7, tâche 49)

    def peut_corriger_type(self, signalement: Signalement, user: User) -> bool:
        """Le PCO de la Protection civile (celui qui confirme ou rejette), s'il voit le signalement, tant qu'il n'est
        ni rejeté ni clos."""
        return (
            user.role_code in ROLES_DECISION
            and user.module is not None
            and user.module.numero == MODULE_SECOURS
            and signalement.statut not in STATUTS_SANS_CORRECTION
            and self.can_see(signalement, user)
        )

    def corriger_type(
        self, signalement_id: int, user: User, categorie: str, motif: str, precision: str = ""
    ) -> Signalement:
        """Le PCO de la Protection civile corrige le type choisi par le citoyen (souvent d'après la photo). Rien ne
        change sans cette action : l'analyse de la photo ne corrige jamais seule.

        Gardé : ancien et nouveau type, auteur, heure, motif (historique du signalement et journal). Le citoyen voit le
        nouveau type. Alerte déjà confirmée : les modules du nouveau type sont prévenus, ceux de l'ancien qui ne sont
        plus concernés en sont informés (`reorienter_apres_correction`). Rien d'autre n'est déclenché. Le marqueur
        d'exercice ne dépend pas du type (plans/perimetre.py) : un signalement d'exercice le reste.
        """
        if user.role_code not in ROLES_DECISION:
            raise PermissionDeniedError("Seul le responsable de module (PCO) décide d'un signalement.")
        signalement = self.get_for(signalement_id, user)
        if user.module is None or user.module.numero != MODULE_SECOURS:
            raise PermissionDeniedError("Seule la Protection civile corrige le type d'un signalement.")
        if signalement.statut in STATUTS_SANS_CORRECTION:
            raise ConflictError("Signalement rejeté ou clos : son type ne se corrige plus.")
        if categorie not in EVENEMENTS:
            raise BusinessRuleError("Type de catastrophe inconnu.")
        if categorie == signalement.categorie:
            raise ConflictError("Le signalement a déjà ce type.")
        self._exiger_type_exercice(signalement, categorie)
        if motif not in MOTIFS_CORRECTION_TYPE:
            raise BusinessRuleError("Choisissez le motif de la correction.")
        precision = (precision or "").strip()
        if len(precision) > PRECISION_CORRECTION_MAX:
            raise BusinessRuleError(f"Précision trop longue ({PRECISION_CORRECTION_MAX} caractères au plus).")
        with atomic(self.db):
            ancienne = signalement.categorie
            ancien_type = signalement.type_code
            signalement.categorie = categorie
            signalement.type_code = type_of(categorie)
            self.db.add(
                CorrectionType(
                    signalement_id=signalement.id, ancienne_categorie=ancienne, nouvelle_categorie=categorie,
                    auteur_id=user.id, motif=motif, precision=precision,
                )
            )
            self.db.flush()
            self.db.refresh(signalement, ["type_ref", "corrections_type"])
            journaliser(
                self.db, user, "SIGNALEMENT_TYPE_CORRIGE", "signalement", signalement.id,
                ancien_type=CATEGORIES.get(ancienne, ancienne), nouveau_type=CATEGORIES[categorie],
                ancienne_categorie=ancien_type, nouvelle_categorie=signalement.type_code, motif=motif,
                statut=signalement.statut,
            )
            # Avant la confirmation, seule la Protection civile a reçu l'alerte : le nouveau type servira à la
            # confirmation. Après, les modules suivent le type (OC-11), sans rien déclencher d'autre.
            if signalement.statut != Statut.NON_VERIFIE and signalement.type_code != ancien_type:
                reorienter_apres_correction(
                    self.db, signalement, CATEGORIES.get(ancienne, ancienne), CATEGORIES[categorie]
                )
        self.db.refresh(signalement)
        return signalement

    def rejeter(self, signalement_id: int, user: User, motif: str) -> Signalement:
        texte = exiger_motif(motif)
        signalement = self._decidable(signalement_id, user)
        with atomic(self.db):
            signalement.statut = Statut.REJETE
            signalement.module_id = user.module_id
            signalement.motif_decision = texte
            signalement.decide_par_id = user.id
            signalement.decide_le = datetime.now(UTC)
            journaliser(self.db, user, "SIGNALEMENT_REJETE", "signalement", signalement.id, motif=texte)
            notifier(
                self.db, [signalement.auteur], Evenement.SIGNALEMENT_SUIVI,
                f"Votre signalement {signalement.reference} n'a pas été retenu : {texte}",
                "signalement", signalement.id,
            )
        self.db.refresh(signalement)
        return signalement

    def marquer_lu(self, signalement: Signalement, user: User) -> None:
        changed = False
        for routage in signalement.routages:
            if routage.destinataire_id == user.id and routage.lu_le is None:
                routage.lu_le = datetime.now(UTC)
                changed = True
        if changed:
            self.db.commit()

    def suggerer(self, data: SuggestionIn) -> SuggestionOut:
        import json
        import urllib.request
        from app.core.config import get_settings

        settings = get_settings()
        ai_url = getattr(settings, "ai_service_url", "http://ai-service:8000").rstrip("/")
        try:
            req = urllib.request.Request(
                f"{ai_url}/suggest",
                data=json.dumps({
                    "description": data.description,
                    "degats": data.degats,
                    "nombre_personnes": data.nombre_personnes,
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return SuggestionOut(**result)
        except Exception:
            from app.modules.signalements.classifier import classifier_texte
            result = classifier_texte(data.description, data.degats, data.nombre_personnes)
            return SuggestionOut(**result)

