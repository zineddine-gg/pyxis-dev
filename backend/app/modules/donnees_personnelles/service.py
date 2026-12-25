"""Suite 4, tâche 27 : « Mes données » (loi 25-11), demandes de rectification ou d'effacement suivies par
l'administrateur de la wilaya dans les dix jours (art. 35), registre des violations (art. 38 et 43)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.auth.models import User
from app.modules.cachets.models import ImageAutorite
from app.modules.donnees_personnelles import referentiel as ref
from app.modules.donnees_personnelles.models import DemandeDroits, ViolationDonnees
from app.modules.donnees_personnelles.purge import _aware, anonymiser_compte
from app.modules.journal.models import Journal
from app.modules.journal.service import journaliser
from app.modules.notifications.models import Notification
from app.modules.notifications.service import Evenement, notifier
from app.modules.postes_commandement.models import AccordGeolocalisation
from app.modules.signalements.groupes import motif_pour_l_auteur
from app.modules.signalements.models import DossierFauxSignalements, Signalement
from app.modules.suivi_gps.models import PositionSuivi
from app.modules.territoires.repository import TerritoireRepository

PRECISION_MIN = 3


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _iso(valeur: datetime | date | None) -> str | None:
    return valeur.isoformat() if valeur is not None else None


def _precision(motif: str, precision: str | None) -> str | None:
    texte = (precision or "").strip() or None
    if motif == "autre" and (texte is None or len(texte) < PRECISION_MIN):
        raise BusinessRuleError(f"Précisez le motif « Autre » ({PRECISION_MIN} caractères au moins).")
    return texte


def wilaya_du_compte(db: Session, user: User) -> int | None:
    if user.territoire is None:
        return None
    wilaya = TerritoireRepository(db).wilaya_of(user.territoire)
    return wilaya.id if wilaya else None


def wilaya_de_l_admin(admin: User) -> int | None:
    if admin.territoire is None or admin.territoire.type != "wilaya":
        return None
    return admin.territoire.id


def admins_de(db: Session, wilaya_id: int | None) -> list[User]:
    stmt = select(User).where(User.role_code == RoleCode.ADMIN, User.actif.is_(True))
    if wilaya_id is not None:
        stmt = stmt.where(User.territoire_id == wilaya_id)
    return list(db.scalars(stmt))


def _analyse_photo(analyse) -> dict | None:
    if analyse is None:
        return None
    return {
        "etat": analyse.etat,
        "resultat": analyse.resultat,
        "modele": analyse.modele,
        "cree_le": _iso(analyse.cree_le),
        "termine_le": _iso(analyse.termine_le),
        "avis_protection_civile": analyse.avis,
        "avis_motif": analyse.avis_motif,
        "avis_le": _iso(analyse.avis_le),
    }


class DonneesService:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------ « Mes données » (art. 34)

    def mes_donnees(self, user: User) -> dict:
        db = self.db
        commune = user.territoire
        signalements = list(db.scalars(
            select(Signalement).where(Signalement.auteur_id == user.id).order_by(Signalement.id)
        ))
        from app.modules.analyse_photo.models import AnalysePhoto

        analyses = {
            a.signalement_id: a
            for a in db.scalars(
                select(AnalysePhoto).where(AnalysePhoto.signalement_id.in_([s.id for s in signalements]))
            )
        }
        notifications = db.scalars(
            select(Notification).where(Notification.destinataire_id == user.id).order_by(Notification.id)
        )
        actions = db.scalars(select(Journal).where(Journal.acteur_id == user.id).order_by(Journal.id))
        demandes = db.scalars(
            select(DemandeDroits).where(DemandeDroits.demandeur_id == user.id).order_by(DemandeDroits.id)
        )
        return {
            "compte": {
                "id": user.id,
                "nom_complet": user.nom_complet,
                "email": user.email,
                "telephone": user.telephone,
                "telephone2": user.telephone2,
                "telephone_fixe": user.telephone_fixe,
                "role": user.role_code,
                "commune": commune.nom if commune else None,
                "cree_le": _iso(user.cree_le),
                "consentement_le": _iso(user.consentement_le),
                "derniere_connexion_le": _iso(user.derniere_connexion_le),
            },
            "signalements": [
                {
                    "id": s.id,
                    "categorie": s.categorie,
                    "type_code": s.type_code,
                    "description": s.description,
                    "wilaya": s.wilaya,
                    "commune": s.commune,
                    "adresse": s.adresse,
                    "latitude": s.latitude,
                    "longitude": s.longitude,
                    "nombre_personnes": s.nombre_personnes,
                    "degats": s.degats,
                    "photo": bool(s.photo_fichier),
                    "statut": s.statut,
                    # Décision de la Protection civile : motif, et erreur de bonne foi ou fausse alerte volontaire.
                    "motif_decision": motif_pour_l_auteur(s),
                    "nature_rejet": s.nature_rejet,
                    "cree_le": _iso(s.cree_le),
                    "anonymise_le": _iso(s.anonymise_le),
                    # Suite 5, tâche 33 : analyse de la photo par l'IA locale et avis de la Protection civile (sans le
                    # compte qui l'a donné ni sa précision écrite).
                    "analyse_photo": _analyse_photo(analyses.get(s.id)),
                }
                for s in signalements
            ],
            # Dossier « fausses alertes volontaires » transmis à l'administrateur de la wilaya, et sa décision.
            "fausses_alertes": [
                {"etat": d.etat, "nombre": d.nombre, "alerte_le": _iso(d.alerte_le), "traite_le": _iso(d.traite_le)}
                for d in db.scalars(
                    select(DossierFauxSignalements).where(DossierFauxSignalements.auteur_id == user.id)
                    .order_by(DossierFauxSignalements.id)
                )
            ],
            "notifications": [
                {"evenement": n.evenement, "message": n.message, "cree_le": _iso(n.cree_le), "lu_le": _iso(n.lu_le)}
                for n in notifications
            ],
            "demandes": [self.demande_dict(d) for d in demandes],
            # Positions GPS (agents et postes de commandement pendant un plan, avec accord ; supprimées 30 jours
            # après la levée) et accords de géolocalisation donnés ou retirés.
            "accords_geolocalisation": [
                {"donne_le": _iso(a.donne_le), "retire_le": _iso(a.retire_le)}
                for a in db.scalars(
                    select(AccordGeolocalisation).where(AccordGeolocalisation.compte_id == user.id)
                    .order_by(AccordGeolocalisation.id)
                )
            ],
            "positions": [
                {"plan_id": p.plan_id, "latitude": p.latitude, "longitude": p.longitude, "source": p.source,
                 "releve_le": _iso(p.releve_le)}
                for p in db.scalars(
                    select(PositionSuivi).where(PositionSuivi.compte_id == user.id).order_by(PositionSuivi.id)
                )
            ],
            # Suite 7, tâche 51 : cachet et signature déposés dans le profil (la date ; l'image se revoit au profil).
            "cachet_signature": [
                {"sorte": i.sorte, "depose_le": _iso(i.depose_le)}
                for i in db.scalars(select(ImageAutorite).where(ImageAutorite.user_id == user.id).order_by(ImageAutorite.id))
            ],
            # Actions faites avec le compte (journal) : l'action, son objet et sa date.
            "actions": [
                {"action": j.action, "objet_type": j.objet_type, "objet_id": j.objet_id, "date": _iso(j.date)}
                for j in actions
            ],
        }

    def consulter(self, user: User, export: bool = False) -> dict:
        with atomic(self.db):
            donnees = self.mes_donnees(user)
            journaliser(self.db, user, "DONNEES_EXPORTEES" if export else "DONNEES_CONSULTEES", "utilisateur", user.id)
        return donnees

    @staticmethod
    def demande_dict(d: DemandeDroits) -> dict:
        return {
            "id": d.id,
            "type": d.type,
            "motif": d.motif,
            "precision": d.precision,
            "etat": d.etat,
            "cree_le": _iso(d.cree_le),
            "echeance": _iso(d.echeance),
            "traitee_le": _iso(d.traitee_le),
            "motif_refus": d.motif_refus,
            "reponse_precision": d.reponse_precision,
        }

    # ------------------------------------------------------------------ demandes (art. 35)

    def demander(self, user: User, type_: str, motif: str, precision: str | None) -> DemandeDroits:
        if type_ not in ref.TYPES_DEMANDE:
            raise BusinessRuleError("Type de demande inconnu.")
        if motif not in ref.MOTIFS_DEMANDE[type_]:
            raise BusinessRuleError("Motif inconnu pour ce type de demande.")
        texte = _precision(motif, precision)
        with atomic(self.db):
            ouverte = self.db.scalar(
                select(DemandeDroits.id).where(
                    DemandeDroits.demandeur_id == user.id, DemandeDroits.type == type_, DemandeDroits.etat == "ouverte"
                )
            )
            if ouverte is not None:
                raise ConflictError("Une demande de ce type est déjà en cours : attendez sa réponse.")
            maintenant = _maintenant()
            demande = DemandeDroits(
                demandeur_id=user.id, wilaya_id=wilaya_du_compte(self.db, user), type=type_, motif=motif,
                precision=texte, etat="ouverte", cree_le=maintenant,
                echeance=maintenant + timedelta(days=ref.DELAI_REPONSE_JOURS),
            )
            self.db.add(demande)
            self.db.flush()
            journaliser(self.db, user, "DEMANDE_DROITS_CREEE", "demande_droits", demande.id, type=type_, motif=motif)
            message = (
                "Demande de rectification des données d'un citoyen : réponse attendue dans les dix jours "
                "(loi 25-11)."
                if type_ == "rectification" else
                "Demande d'effacement des données d'un citoyen : réponse attendue dans les dix jours "
                "(loi 25-11)."
            )
            notifier(
                self.db, admins_de(self.db, demande.wilaya_id), Evenement.DEMANDE_DROITS, message,
                "demande_droits", demande.id,
            )
        return demande

    def mes_demandes(self, user: User) -> list[DemandeDroits]:
        return list(self.db.scalars(
            select(DemandeDroits).where(DemandeDroits.demandeur_id == user.id).order_by(DemandeDroits.id.desc())
        ))

    def _visibles(self, admin: User):
        wilaya = wilaya_de_l_admin(admin)
        if wilaya is None:
            return select(DemandeDroits).where(DemandeDroits.id.is_(None))
        return select(DemandeDroits).where(or_(DemandeDroits.wilaya_id == wilaya, DemandeDroits.wilaya_id.is_(None)))

    def demandes_admin(self, admin: User, etat: str | None = None) -> list[DemandeDroits]:
        stmt = self._visibles(admin)
        if etat:
            stmt = stmt.where(DemandeDroits.etat == etat)
        return list(self.db.scalars(stmt.order_by(DemandeDroits.echeance, DemandeDroits.id)))

    def decider(
        self, admin: User, demande_id: int, decision: str, motif_refus: str | None, precision: str | None
    ) -> tuple[DemandeDroits, int]:
        if decision not in ref.DECISIONS:
            raise BusinessRuleError("Décision inconnue.")
        texte = None
        if decision == "refusee":
            if motif_refus not in ref.MOTIFS_REFUS:
                raise BusinessRuleError("Choisissez le motif du refus.")
            texte = _precision(motif_refus, precision)
        else:
            motif_refus = None
            texte = (precision or "").strip() or None
        gardes = 0
        with atomic(self.db):
            demande = self.db.scalar(self._visibles(admin).where(DemandeDroits.id == demande_id))
            if demande is None:
                raise NotFoundError("Demande introuvable.")
            if demande.etat != "ouverte":
                raise ConflictError("Cette demande a déjà reçu une réponse.")
            if decision == "faite" and demande.type == "effacement" and self._fausses_alertes_a_traiter(demande, admin):
                # Effacer d'abord ferait disparaître le dossier : la personne se réinscrirait aussitôt.
                raise ConflictError(
                    "Ce compte a des fausses alertes volontaires à traiter : décidez d'abord (bannir ou ignorer), dans "
                    "l'historique des signalements."
                )
            maintenant = _maintenant()
            demande.etat = decision
            demande.motif_refus = motif_refus
            demande.reponse_precision = texte
            demande.traitee_le = maintenant
            demande.traitee_par_id = admin.id
            demandeur = demande.demandeur
            journaliser(
                self.db, admin, "DEMANDE_DROITS_TRAITEE", "demande_droits", demande.id, decision=decision,
                motif_refus=motif_refus, en_retard=maintenant > _aware(demande.echeance),
            )
            rectification = demande.type == "rectification"
            if decision == "faite":
                message = (
                    "Votre demande de rectification de vos données a été faite." if rectification else
                    "Votre demande d'effacement de vos données a été faite."
                )
            else:
                message = (
                    "Votre demande de rectification de vos données a été refusée : le motif est dans « Mes données »."
                    if rectification else
                    "Votre demande d'effacement de vos données a été refusée : le motif est dans « Mes données »."
                )
            notifier(self.db, [demandeur], Evenement.DEMANDE_DROITS_TRAITEE, message, "demande_droits", demande.id)
            if decision == "faite" and demande.type == "effacement" and demandeur.anonymise_le is None:
                gardes = anonymiser_compte(self.db, demandeur, maintenant)
                journaliser(self.db, admin, "COMPTE_ANONYMISE", "utilisateur", demandeur.id, cause="demande",
                            demande=demande.id, signalements_gardes=gardes)
        return demande, gardes

    def _fausses_alertes_a_traiter(self, demande: DemandeDroits, admin: User) -> bool:
        from app.modules.signalements.faux_signalements import A_TRAITER, dossier_de

        dossier = dossier_de(self.db, demande.demandeur_id, wilaya_de_l_admin(admin))
        return dossier is not None and dossier.etat == A_TRAITER and demande.demandeur.actif

    def rappeler(self, maintenant: datetime | None = None) -> list[int]:
        """Rappel à l'administrateur deux jours avant l'échéance, puis à l'échéance (une fois chacun)."""
        maintenant = maintenant or _maintenant()
        envoyes: list[int] = []
        with atomic(self.db):
            ouvertes = self.db.scalars(select(DemandeDroits).where(DemandeDroits.etat == "ouverte"))
            for d in ouvertes:
                echeance = _aware(d.echeance)
                rectification = d.type == "rectification"
                quand = echeance.date().strftime("%d/%m/%Y")
                if maintenant >= echeance and d.retard_signale_le is None:
                    d.retard_signale_le = maintenant
                    d.rappel_le = d.rappel_le or maintenant
                    notifier(
                        self.db, admins_de(self.db, d.wilaya_id), Evenement.DEMANDE_DROITS_EN_RETARD,
                        f"Demande de rectification des données d'un citoyen sans réponse : le délai de dix jours "
                        f"(loi 25-11) a pris fin le {quand}."
                        if rectification else
                        f"Demande d'effacement des données d'un citoyen sans réponse : le délai de dix jours "
                        f"(loi 25-11) a pris fin le {quand}.",
                        "demande_droits", d.id,
                    )
                    journaliser(self.db, None, "DEMANDE_DROITS_EN_RETARD", "demande_droits", d.id)
                    envoyes.append(d.id)
                elif (
                    maintenant >= echeance - timedelta(days=ref.RAPPEL_AVANT_JOURS)
                    and maintenant < echeance and d.rappel_le is None
                ):
                    d.rappel_le = maintenant
                    notifier(
                        self.db, admins_de(self.db, d.wilaya_id), Evenement.RAPPEL_DEMANDE_DROITS,
                        f"Rappel : demande de rectification des données d'un citoyen à traiter avant le {quand} "
                        f"(loi 25-11)."
                        if rectification else
                        f"Rappel : demande d'effacement des données d'un citoyen à traiter avant le {quand} "
                        f"(loi 25-11).",
                        "demande_droits", d.id,
                    )
                    journaliser(self.db, None, "DEMANDE_DROITS_RAPPEL", "demande_droits", d.id)
                    envoyes.append(d.id)
        return envoyes


class ViolationService:
    """Registre des violations de données de la wilaya, tenu par son administrateur (art. 38 et 43)."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _wilaya(admin: User) -> int:
        wilaya = wilaya_de_l_admin(admin)
        if wilaya is None:
            raise BusinessRuleError("Votre compte n'est rattaché à aucune wilaya : registre indisponible.")
        return wilaya

    def lister(self, admin: User) -> list[ViolationDonnees]:
        wilaya = self._wilaya(admin)
        return list(self.db.scalars(
            select(ViolationDonnees).where(ViolationDonnees.wilaya_id == wilaya)
            .order_by(ViolationDonnees.date_violation.desc(), ViolationDonnees.id.desc())
        ))

    @staticmethod
    def _verifier(data: dict) -> dict:
        if data["nature"] not in ref.NATURES_VIOLATION:
            raise BusinessRuleError("Nature de la violation inconnue.")
        mesures = list(dict.fromkeys(data.get("mesures") or []))
        if not mesures:
            raise BusinessRuleError("Choisissez au moins une mesure prise.")
        if any(m not in ref.MESURES_VIOLATION for m in mesures):
            raise BusinessRuleError("Mesure inconnue.")
        data["mesures"] = mesures
        data["nature_precision"] = _precision(data["nature"], data.get("nature_precision"))
        data["mesures_precision"] = _precision("autre" if "autre" in mesures else "", data.get("mesures_precision"))
        if data["date_violation"] > date.today():
            raise BusinessRuleError("La date de la violation ne peut pas être dans le futur.")
        if data.get("autorite_prevenue"):
            if data.get("autorite_prevenue_le") is None:
                raise BusinessRuleError("Indiquez la date à laquelle l'autorité nationale a été prévenue.")
        else:
            data["autorite_prevenue"] = False
            data["autorite_prevenue_le"] = None
        return data

    def ajouter(self, admin: User, data: dict) -> ViolationDonnees:
        wilaya = self._wilaya(admin)
        data = self._verifier(data)
        with atomic(self.db):
            violation = ViolationDonnees(wilaya_id=wilaya, declaree_par_id=admin.id, **data)
            self.db.add(violation)
            self.db.flush()
            journaliser(self.db, admin, "VIOLATION_DONNEES_INSCRITE", "violation_donnees", violation.id,
                        nature=violation.nature, personnes_touchees=violation.personnes_touchees,
                        autorite_prevenue=violation.autorite_prevenue)
        return violation

    def modifier(self, admin: User, violation_id: int, data: dict) -> ViolationDonnees:
        wilaya = self._wilaya(admin)
        data = self._verifier(data)
        with atomic(self.db):
            violation = self.db.get(ViolationDonnees, violation_id)
            if violation is None or violation.wilaya_id != wilaya:
                raise NotFoundError("Violation introuvable.")
            for cle, valeur in data.items():
                setattr(violation, cle, valeur)
            journaliser(self.db, admin, "VIOLATION_DONNEES_MODIFIEE", "violation_donnees", violation.id,
                        nature=violation.nature, personnes_touchees=violation.personnes_touchees,
                        autorite_prevenue=violation.autorite_prevenue)
        return violation
