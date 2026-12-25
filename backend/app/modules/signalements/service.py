"""Règles métier des signalements : création et routage, consultation, confirmation et rejet (RG-O02 à RG-O04)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.hors_ligne.service import Envoi, heure_corrigee
from app.modules.coordination_securite.association import associer_module_securite
from app.modules.journal.service import journaliser
from app.modules.notifications.models import Notification
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.repository import PlanRepository
from app.modules.risques.surveillance import alerter_si_zone_surveillee
from app.modules.signalements import exceptions as err
from app.modules.signalements import faux_signalements, groupes
from app.modules.signalements.models import CorrectionType, Routage, Signalement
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
    pco_du_module,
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
        if exercice_id is None:
            faux_signalements.verifier_debit(
                self.db, auteur, PlanRepository(self.db).parametres().signalements_max_par_heure)
        signale_le = heure_signalement(envoi)
        commune = self._commune(data)
        wilaya = self.territoires.wilaya_of(commune)
        type_code = type_of(data.categorie)
        fichier = self.storage.save(photo, photo_type) if photo is not None and self.storage else None
        try:
            with atomic(self.db):
                # Regroupement (signalements/groupes.py) : la même catastrophe n'arrive qu'une fois chez le PCO. Un
                # signalement d'exercice n'est jamais regroupé.
                principal = None if exercice_id is not None else groupes.chercher_principal(
                    self.db, commune.id, data.categorie, data.latitude, data.longitude,
                    signale_le or datetime.now(UTC),
                )
                signalement = (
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
                        categorie_declaree=data.categorie,
                        **data.model_dump(exclude={"commune_id"}),
                    )
                )
                avant = groupes.resumes(self.db, [principal])[principal.id] if principal is not None else None
                deja_auteur = principal is not None and self._a_deja_signale(principal, auteur)
                if principal is not None:
                    groupes.suivre(signalement, principal)
                self.repo.add(signalement)
                self.db.refresh(signalement)
                journaliser(
                    self.db, auteur, "SIGNALEMENT_CREE", "signalement", signalement.id, commune=commune.nom,
                    **({"exercice": True, "exercice_id": exercice_id, "source": "exercice"}
                       if exercice_id is not None else {}),
                )
                if principal is None:
                    router_signalement(self.db, signalement)
                else:
                    self._joindre(signalement, principal, avant, deja_auteur)
        except BaseException:
            if fichier and self.storage:
                self.storage.delete(fichier)
            raise
        return signalement

    def _a_deja_signale(self, principal: Signalement, auteur: User) -> bool:
        return self.db.scalar(select(Signalement.id).where(
            or_(Signalement.id == principal.id, Signalement.principal_id == principal.id),
            Signalement.auteur_id == auteur.id).limit(1)) is not None

    def _joindre(self, signalement: Signalement, principal: Signalement, avant: groupes.ResumeGroupe,
                 deja_auteur: bool) -> None:
        """Nouveau signalement d'une catastrophe déjà connue : pas de nouvelle carte ni de nouvelle alerte. La
        Protection civile n'est re-prévenue que s'il annonce plus de personnes touchées que tous les autres, ou, une
        fois par heure au plus, s'il rejoint une alerte qu'elle a déjà traitée (elle ne la regarde plus)."""
        distance = groupes.distance_m(signalement, principal)
        distance = round(distance) if distance is not None else None
        journaliser(self.db, None, "SIGNALEMENT_REGROUPE", "signalement", signalement.id, principal=principal.id,
                    distance_m=distance)
        pco = self._pco_en_poste(principal)
        type_ = CATEGORIES.get(principal.categorie, principal.categorie).lower()
        if signalement.nombre_personnes > avant.personnes_max:
            notifier(
                self.db, pco, Evenement.SIGNALEMENT_AGGRAVE,
                f"{principal.reference} ({type_} à {principal.commune}) : un nouveau signalement annonce "
                f"{signalement.nombre_personnes} personne(s) touchée(s), {avant.personnes_max} avant. "
                f"{avant.total + 1} signalements pour cette catastrophe.",
                "signalement", principal.id,
            )
        elif principal.statut != Statut.NON_VERIFIE and not self._deja_avise(principal):
            notifier(
                self.db, pco, Evenement.SIGNALEMENT_REJOINT,
                f"{principal.reference} ({type_} à {principal.commune}) : un nouveau signalement a rejoint cette "
                f"alerte, à {distance} m du premier. Vérifiez que c'est la même catastrophe."
                if distance is not None else
                f"{principal.reference} ({type_} à {principal.commune}) : un nouveau signalement a rejoint cette "
                "alerte. Vérifiez que c'est la même catastrophe.",
                "signalement", principal.id,
            )
        if not deja_auteur:
            self._nouvelle_a_l_auteur(signalement)

    def _pco_en_poste(self, principal: Signalement) -> list[User]:
        """PCO de la Protection civile d'aujourd'hui. S'il n'est pas celui du premier envoi (compte désactivé, autre
        PCO désigné, poste vide ce jour-là), il reçoit maintenant la carte."""
        secours = self.modules.by_numero(MODULE_SECOURS)
        pco = pco_du_module(self.db, secours, principal.commune_ref) if secours is not None else []
        destinataires = {r.destinataire_id for r in principal.routages if r.module_id == secours.id} if pco else set()
        if pco and not destinataires & {u.id for u in pco}:
            if principal.statut == Statut.NON_VERIFIE:
                router_signalement(self.db, principal)
            else:
                for user in pco:
                    self.repo.add_routage(Routage(signalement_id=principal.id, module_id=secours.id,
                                                  destinataire_id=user.id, motif="premier_envoi"))
        return pco

    def _deja_avise(self, principal: Signalement) -> bool:
        return self.db.scalar(select(Notification.id).where(
            Notification.evenement == Evenement.SIGNALEMENT_REJOINT.value, Notification.objet_type == "signalement",
            Notification.objet_id == principal.id, Notification.cree_le > datetime.now(UTC) - timedelta(hours=1),
        ).limit(1)) is not None

    def _nouvelle_a_l_auteur(self, signalement: Signalement) -> None:
        """Signalement joint à une alerte déjà confirmée : son auteur l'apprend tout de suite, sans lui faire croire que
        quelqu'un a déjà lu le sien."""
        if signalement.statut == Statut.CONFIRME:
            texte = (f"Votre signalement {signalement.reference} rejoint une alerte déjà confirmée : les secours sont "
                     "informés.")
        elif signalement.statut in (Statut.EN_INTERVENTION, Statut.HORS_CONTROLE):
            texte = (f"Votre signalement {signalement.reference} rejoint une alerte déjà prise en charge : une équipe "
                     "est sur place ou en route.")
        else:
            return
        notifier(self.db, [signalement.auteur], Evenement.SIGNALEMENT_SUIVI, texte, "signalement", signalement.id)

    def photo_a_analyser(self, signalement: Signalement) -> bool:
        """L'analyse d'une photo prend plusieurs secondes : sur une même carte, seules les premières photos passent
        dans la file, pour ne pas retarder celles des autres catastrophes (choix de l'application)."""
        if signalement.principal_id is None:
            return True
        return groupes.resumes(self.db, [self.get(signalement.principal_id)])[signalement.principal_id].photos <= 3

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

    def peut_lire(self, signalement: Signalement, user: User) -> bool:
        """Lecture seule d'un signalement regroupé : quand le compte voit sa carte. Les décisions, elles, se prennent
        sur la carte (`get_for`)."""
        return (signalement.principal_id or signalement.id) in self._visible_ids(user)

    def lire(self, signalement_id: int, user: User) -> Signalement:
        """L'auteur lit son signalement ; un rôle de module, ceux de ses cartes. 404 sinon."""
        signalement = self.repo.get(signalement_id)
        if signalement is not None and (signalement.auteur_id == user.id or self.peut_lire(signalement, user)):
            return signalement
        raise err.SignalementNotFound()

    # ------------------------------------------------------------------ regroupement (signalements/groupes.py)

    @staticmethod
    def _est_pco_secours(user: User) -> bool:
        return user.role_code in ROLES_DECISION and user.module is not None and user.module.numero == MODULE_SECOURS

    def resumes(self, signalements: list[Signalement], user: User) -> dict[int, groupes.ResumeGroupe]:
        """Nombres de chaque carte ; pour le PCO de la Protection civile, les cartes qui semblent être la même
        catastrophe."""
        cartes = [s for s in signalements if s.principal_id is None]
        resultat = groupes.resumes(self.db, cartes)
        if self._est_pco_secours(user):
            groupes.ajouter_propositions(self.db, cartes, self._visible_ids(user), resultat)
        return resultat

    def groupe(self, signalement_id: int, user: User) -> tuple[Signalement, list[Signalement]]:
        """Carte et ses autres signalements ; ouverte depuis l'un d'eux, c'est la carte entière qui est rendue."""
        signalement = self.repo.get(signalement_id)
        if signalement is None or not self.peut_lire(signalement, user):
            raise err.SignalementNotFound()
        principal = self.get(signalement.principal_id) if signalement.principal_id else signalement
        return principal, groupes.membres(self.db, principal)

    def _carte_a_corriger(self, signalement_id: int, user: User) -> Signalement:
        if user.role_code not in ROLES_DECISION:
            raise PermissionDeniedError("Seul le responsable de module (PCO) décide d'un signalement.")
        signalement = self.repo.get(signalement_id)
        if signalement is None or not self.peut_lire(signalement, user):
            raise err.SignalementNotFound()
        if not self._est_pco_secours(user):
            raise PermissionDeniedError("Seule la Protection civile regroupe ou sépare les signalements.")
        if signalement.exercice:
            raise ConflictError("Un signalement d'exercice n'est jamais regroupé.")
        return signalement

    def rattacher(self, signalement_id: int, principal_id: int, user: User) -> Signalement:
        """Le PCO de la Protection civile joint une carte à vérifier à une autre carte ouverte : même catastrophe."""
        source = self._carte_a_corriger(signalement_id, user)
        cible = self._carte_a_corriger(principal_id, user)
        with atomic(self.db):
            groupes.verrouiller_commune(self.db, cible.commune_id)
            for s in (source, cible):
                groupes.relire_verrouille(self.db, s)
            if source.id == cible.id:
                raise ConflictError("Choisissez une autre carte : c'est le même signalement.")
            if source.principal_id is not None or cible.principal_id is not None:
                raise ConflictError("Ce signalement est déjà regroupé avec un autre : rechargez la page.")
            if source.commune_id != cible.commune_id:
                raise ConflictError("Les deux signalements ne sont pas dans la même commune : chacune garde sa carte.")
            if source.statut != Statut.NON_VERIFIE:
                raise ConflictError("Seul un signalement encore à vérifier peut rejoindre une autre carte.")
            if cible.statut not in groupes.STATUTS_OUVERTS:
                raise ConflictError("Cette alerte est terminée : un nouveau signalement ne peut plus la rejoindre.")
            deja = {s.auteur_id for s in [cible, *groupes.membres(self.db, cible)]}
            deplaces = [source, *groupes.membres(self.db, source)]
            for s in deplaces:
                groupes.suivre(s, cible)
            source.detache_de_id = None
            self.db.flush()
            for s in deplaces:
                if s.auteur_id not in deja:
                    deja.add(s.auteur_id)
                    self._nouvelle_a_l_auteur(s)
            journaliser(self.db, user, "SIGNALEMENT_RATTACHE", "signalement", source.id, principal=cible.id,
                        signalements=len(deplaces))
        self.db.refresh(cible)
        return cible

    def detacher(self, signalement_id: int, user: User) -> Signalement:
        """Le PCO de la Protection civile sort un signalement d'une carte : il a de nouveau la sienne, à vérifier."""
        signalement = self._carte_a_corriger(signalement_id, user)
        with atomic(self.db):
            groupes.verrouiller_commune(self.db, signalement.commune_id)
            self.db.refresh(signalement)
            # Le principal d'abord, comme tout changement d'état de la carte : pas d'attente croisée sur PostgreSQL.
            principal = (
                groupes.relire_verrouille(self.db, self.get(signalement.principal_id))
                if signalement.principal_id is not None else None
            )
            groupes.relire_verrouille(self.db, signalement)
            if principal is None:
                self._detacher_principal(signalement)
            else:
                if principal.statut not in groupes.STATUTS_OUVERTS:
                    raise ConflictError("Cette alerte est terminée : ses signalements ne se séparent plus.")
                signalement.principal_id = None
                signalement.detache_de_id = principal.id
                # Son type : celui que la Protection civile avait corrigé pour lui, sinon celui du citoyen.
                corrections = signalement.corrections_type
                signalement.categorie = (
                    corrections[-1].nouvelle_categorie if corrections
                    else signalement.categorie_declaree or signalement.categorie
                )
                code = type_of(signalement.categorie)
                signalement.type_code = code if self.modules.get_type(code or "") else None
                signalement.statut = Statut.NON_VERIFIE
                signalement.gravite = signalement.module_id = signalement.motif_decision = None
                signalement.decide_par_id = signalement.decide_le = None
                self.db.flush()
                self.db.refresh(signalement)
                if not any(r.module.numero == MODULE_SECOURS for r in signalement.routages):
                    router_signalement(self.db, signalement, sauf=user)
            journaliser(self.db, user, "SIGNALEMENT_DETACHE", "signalement", signalement.id,
                        principal=signalement.detache_de_id)
        self.db.refresh(signalement)
        return signalement

    def _detacher_principal(self, principal: Signalement) -> None:
        """Sortir le premier signalement d'une carte à vérifier : le plus ancien des autres porte la carte à sa place.
        Après la confirmation, les interventions sont liées au principal : ce sont les autres qui se sortent."""
        autres = groupes.membres(self.db, principal)
        if not autres:
            raise ConflictError("Ce signalement est seul sur sa carte.")
        if principal.statut != Statut.NON_VERIFIE:
            raise ConflictError("C'est le signalement principal de l'alerte : sortez plutôt les autres.")
        nouveau, *reste = autres
        nouveau.principal_id = None
        for s in reste:
            s.principal_id = nouveau.id
        deja = {(r.module_id, r.destinataire_id) for r in nouveau.routages}
        for r in principal.routages:
            if (r.module_id, r.destinataire_id) not in deja:
                self.db.add(Routage(signalement_id=nouveau.id, module_id=r.module_id, destinataire_id=r.destinataire_id,
                                    motif=r.motif))
        principal.detache_de_id = nouveau.id
        self.db.flush()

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
        signalement = self.lire(signalement_id, user)
        path = self.storage.path(signalement.photo_fichier) if signalement.photo_fichier and self.storage else None
        if path is None:
            raise err.PhotoNotFound()
        return path

    # ------------------------------------------------------------------ décision (RG-O04)

    def _exiger_carte(self, signalement_id: int, user: User) -> None:
        """Un signalement regroupé ne se décide pas seul (409 clair pour qui voit la carte, 404 pour les autres)."""
        signalement = self.repo.get(signalement_id)
        if signalement is not None and signalement.principal_id is not None and self.peut_lire(signalement, user):
            raise ConflictError(
                f"Ce signalement fait partie de l'alerte SIG-{signalement.principal_id:05d} : décidez sur cette alerte, "
                "ou sortez-le d'abord."
            )

    def _decidable(self, signalement_id: int, user: User) -> Signalement:
        if user.role_code not in ROLES_DECISION:
            raise PermissionDeniedError("Seul le responsable de module (PCO) décide d'un signalement.")
        self._exiger_carte(signalement_id, user)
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
            groupes.prevenir_auteurs(
                self.db, signalement,
                lambda s: f"Votre signalement {s.reference} a été confirmé : les secours sont informés.",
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

    def _volontaires(self, signalement: Signalement, nature: str | None, choisis: list[int] | None) -> set[int]:
        """Signalements de la carte classés « fausse alerte volontaire » ; les autres sont des erreurs de bonne foi."""
        if nature not in faux_signalements.NATURES_REJET:
            raise BusinessRuleError("Dites si c'est une erreur de bonne foi ou une fausse alerte volontaire.")
        if nature == faux_signalements.BONNE_FOI:
            return set()
        carte = {signalement.id, *(s.id for s in groupes.membres(self.db, signalement))}
        retenus = set(choisis or [])
        if len(carte) == 1 and retenus <= carte:
            return carte
        # Plusieurs personnes ont signalé : une erreur partagée ne fait pas de tout le monde des fraudeurs.
        if not retenus or not retenus <= carte:
            raise BusinessRuleError("Cochez les signalements qui sont de fausses alertes volontaires.")
        return retenus

    def rejeter(
        self, signalement_id: int, user: User, motif: str, nature: str | None = None,
        volontaires: list[int] | None = None, version: str | None = None,
    ) -> Signalement:
        """Fausse alerte : rejet de toute la carte. `nature` (réel seulement) : erreur de bonne foi, ou fausse alerte
        volontaire ; seule la seconde compte contre son auteur (signalements/faux_signalements.py). `version` : la carte
        que le PCO a lue ; si un signalement l'a rejointe depuis, rien n'est rejeté (il décrit peut-être un vrai feu)."""
        texte = exiger_motif(motif)
        signalement = self._decidable(signalement_id, user)
        with atomic(self.db):
            groupes.relire_verrouille(self.db, signalement)
            if signalement.statut != Statut.NON_VERIFIE or signalement.principal_id is not None:
                raise err.AlreadyDecided()
            lue = groupes.resumes(self.db, [signalement])[signalement.id]
            if (version or "") != lue.version and (version is not None or lue.total > 1):
                raise ConflictError(
                    "Les signalements de cette alerte ont changé pendant votre décision : lisez-les avant de la rejeter."
                )
            fautifs = set() if signalement.exercice else self._volontaires(signalement, nature, volontaires)
            signalement.statut = Statut.REJETE
            signalement.module_id = user.module_id
            signalement.motif_decision = texte
            signalement.decide_par_id = user.id
            signalement.decide_le = datetime.now(UTC)
            carte = [signalement, *groupes.membres(self.db, signalement)]
            if not signalement.exercice:
                for s in carte:
                    s.nature_rejet = (
                        faux_signalements.VOLONTAIRE if s.id in fautifs else faux_signalements.BONNE_FOI
                    )
            journaliser(self.db, user, "SIGNALEMENT_REJETE", "signalement", signalement.id, motif=texte,
                        **({"nature": nature, "volontaires": sorted(fautifs)} if not signalement.exercice else {}))
            auteurs_fautifs = {s.auteur_id: s for s in reversed(carte) if s.id in fautifs}
            for s in auteurs_fautifs.values():
                notifier(
                    self.db, [s.auteur], Evenement.SIGNALEMENT_SUIVI,
                    f"Votre signalement {s.reference} est classé « fausse alerte volontaire » : {texte} Une fausse "
                    "alerte retarde les secours ; votre compte peut être banni.",
                    "signalement", s.id,
                )
            groupes.prevenir_auteurs(
                self.db, signalement, lambda s: f"Votre signalement {s.reference} n'a pas été retenu : {texte}",
                sauf=set(auteurs_fautifs),
            )
            if auteurs_fautifs:
                faux_signalements.signaler_a_l_admin(
                    self.db, signalement.commune_ref, [s.auteur for s in auteurs_fautifs.values()],
                    PlanRepository(self.db).parametres().seuil_fausses_alertes,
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

