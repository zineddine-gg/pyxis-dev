"""L4 (EQ02-454) : registre des réquisitions d'un plan déclenché (décret 19-59, art. 42 ; loi 24-04, art. 70 ; la forme
du registre est un choix de l'application, voir models.py).

Droits (contrôlés ici) :
- tenir le registre (enregistrer, restituer) : l'autorité du territoire du plan (P/APC pour un plan communal, wali pour
  un plan de wilaya) ou son représentant en cours (`conduit_crise`). L'autorité d'un niveau supérieur lit sans écrire
  (choix de l'application : la réquisition est prise par l'autorité qui conduit le plan) ;
- lire : l'autorité du territoire du plan ou d'un niveau supérieur (et son représentant), et le PCF d'un module
  mobilisé (ou qui l'a été) sur le plan, de son territoire, de la wilaya pour un plan communal ou d'une commune pour un
  plan de wilaya ; un PCO, un agent, un citoyen : 403 ; hors du territoire : 404.
Enregistrer : plan déclenché seulement (409 après la levée). Restituer : même après la levée (le bien est rendu après la
crise) ; la section « réquisitions » du rapport de levée est alors mise à jour. Une restitution ne se refait pas (409).
Dates (choix de l'application) : début au plus tôt au déclenchement du plan, au plus tard 7 jours après aujourd'hui ;
fin prévue après le début, au plus un an plus tard ; restitution entre le début et maintenant.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.plans.destinataires import au_nom_de, conduit_crise, informer_autorite_representee, represente
from app.modules.plans.engagement import texte_motif
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.requisitions.models import (
    CATEGORIES_MOYEN,
    CATEGORIES_PERSONNE,
    DUREE_MAX_JOURS,
    ETATS_A_PRECISER,
    ETATS_RETOUR_MOYEN,
    ETATS_RETOUR_PERSONNE,
    MOTIFS_REQUISITION,
    PERSONNE,
    Requisition,
)

TOLERANCE = timedelta(minutes=5)
DEBUT_AVANCE_MAX = timedelta(days=7)
PRECISION_ETAT_MIN = 5


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    """Heure sans fuseau : heure d'Algérie (UTC+1), comme les autres saisies de l'application ; SQLite rend des dates
    sans fuseau : elles sont en UTC."""
    if value.tzinfo is None:
        from app.modules.designations.horloge import ALGERIE

        return value.replace(tzinfo=ALGERIE).astimezone(UTC)
    return value.astimezone(UTC)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _date_courte(value: datetime) -> str:
    from app.modules.designations.horloge import ALGERIE

    return _utc(value).astimezone(ALGERIE).strftime("%d/%m/%Y")


def ligne_rapport(r: Requisition) -> dict:
    """Une réquisition dans le rapport de levée (écran et PDF)."""
    return {
        "id": r.id,
        "nature": r.nature,
        "categorie": r.categorie,
        "categorie_libelle": r.categorie_libelle,
        "designation": r.designation,
        "quantite": r.quantite,
        "proprietaire": r.proprietaire,
        "motif_code": r.motif_code,
        "motif": texte_motif(MOTIFS_REQUISITION, r.motif_code, r.motif_precision or "")
        if r.motif_code in MOTIFS_REQUISITION else r.motif_code,
        "reference_arrete": r.reference_arrete,
        "debut": _utc(r.debut).isoformat(),
        "fin_prevue": _utc(r.fin_prevue).isoformat(),
        "restitue_le": _utc(r.restitue_le).isoformat() if r.restitue_le else None,
        "etat_retour_code": r.etat_retour_code,
        "etat_retour": r.etat_retour_libelle,
        "etat_retour_precision": r.etat_retour_precision or "",
    }


class RequisitionService:
    def __init__(self, db: Session):
        self.db = db
        self.points = PointSituationService(db)

    # ------------------------------------------------------------------ droits

    def peut_gerer(self, user: User, plan: Plan) -> bool:
        return conduit_crise(user, plan.territoire, self.db)

    def _lecteur(self, user: User, plan: Plan) -> None:
        if self.points._est_autorite(user, plan):
            return
        if (
            user.role_code == RoleCode.DIRECTEUR_MODULE
            and user.module_id is not None
            and user.territoire_id in self.points._territoires_module(plan)
            and self.points._mobilise(plan, user.module_id, actif_seulement=False)
        ):
            return
        raise PermissionDeniedError(
            "Le registre des réquisitions de ce plan est réservé à l'autorité et aux PCF des modules mobilisés."
        )

    def plan_lisible(self, plan_id: int, user: User) -> Plan:
        plan = self.points._plan_lisible(plan_id, user)
        self._lecteur(user, plan)
        return plan

    def _gerant(self, plan: Plan, user: User) -> None:
        if not self.peut_gerer(user, plan):
            raise PermissionDeniedError(
                "Le registre des réquisitions est tenu par l'autorité qui conduit le plan (président de l'APC ou wali, "
                "ou son représentant)."
            )

    # ------------------------------------------------------------------ lecture

    def du_plan(self, plan: Plan) -> list[Requisition]:
        self.db.flush()
        return list(self.db.scalars(
            select(Requisition).where(Requisition.plan_id == plan.id).order_by(Requisition.debut, Requisition.id)
        ))

    def lire(self, plan_id: int, user: User) -> tuple[Plan, list[Requisition], bool]:
        plan = self.plan_lisible(plan_id, user)
        return plan, self.du_plan(plan), self.peut_gerer(user, plan)

    # ------------------------------------------------------------------ enregistrer

    def enregistrer(self, plan_id: int, user: User, donnees: dict) -> Requisition:
        plan = self.plan_lisible(plan_id, user)
        self._gerant(plan, user)
        if not plan.actif:
            raise ConflictError("Ce plan est levé : aucune nouvelle réquisition ne peut y être enregistrée.")
        nature = donnees["nature"]
        categories = CATEGORIES_PERSONNE if nature == PERSONNE else CATEGORIES_MOYEN
        if donnees["categorie"] not in categories:
            raise BusinessRuleError("Catégorie inconnue : choisissez-la dans la liste.")
        precision = (donnees.get("motif_precision") or "").strip()
        motif = texte_motif(MOTIFS_REQUISITION, donnees["motif_code"], precision)
        maintenant = _now()
        debut, fin = _aware(donnees["debut"]), _aware(donnees["fin_prevue"])
        if debut < _utc(plan.declenche_le) - TOLERANCE:
            raise BusinessRuleError("La réquisition ne peut pas commencer avant le déclenchement du plan.")
        if debut > maintenant + DEBUT_AVANCE_MAX:
            raise BusinessRuleError("Le début de la réquisition est trop éloigné (7 jours au plus à partir d'aujourd'hui).")
        if fin <= debut:
            raise BusinessRuleError("La fin prévue doit suivre le début de la réquisition.")
        if fin - debut > timedelta(days=DUREE_MAX_JOURS):
            raise BusinessRuleError(f"Durée de réquisition trop longue ({DUREE_MAX_JOURS} jours au plus).")
        representant = au_nom_de(user, plan.territoire, self.db)
        autorite = represente(user, plan.territoire, self.db)
        with atomic(self.db):
            r = Requisition(
                plan_id=plan.id, territoire_id=plan.territoire_id, nature=nature, categorie=donnees["categorie"],
                designation=" ".join(donnees["designation"].split()), quantite=donnees["quantite"],
                proprietaire=" ".join(donnees["proprietaire"].split()), motif_code=donnees["motif_code"],
                motif_precision=precision, reference_arrete=" ".join(donnees["reference_arrete"].split()),
                debut=debut, fin_prevue=fin, exercice=bool(plan.exercice), cree_par_id=user.id,
                au_nom_de_id=autorite.id if autorite is not None and autorite.id != user.id else None, cree_le=maintenant,
            )
            self.db.add(r)
            self.db.flush()
            journaliser(self.db, user, "REQUISITION_ENREGISTREE", "plan", plan.id, requisition=r.id, nature=nature,
                        categorie=r.categorie, quantite=r.quantite, motif_code=r.motif_code,
                        fin_prevue=_utc(fin).isoformat(), exercice=plan.exercice or None, **representant)
            informer_autorite_representee(
                self.db, user, plan.territoire,
                f"{plan.libelle} : réquisition enregistrée ({r.quantite} × {r.categorie_libelle.lower()}, "
                f"arrêté {r.reference_arrete}, motif : {motif})", "plan", plan.id, exercice=plan.exercice,
            )
        self.db.refresh(r)
        return r

    # ------------------------------------------------------------------ restituer

    def _requisition(self, requisition_id: int, user: User) -> tuple[Requisition, Plan]:
        r = self.db.get(Requisition, requisition_id)
        if r is None:
            raise NotFoundError("Réquisition introuvable.")
        try:
            plan = self.plan_lisible(r.plan_id, user)
        except NotFoundError:
            raise NotFoundError("Réquisition introuvable.") from None
        return r, plan

    def restituer(self, requisition_id: int, user: User, donnees: dict) -> Requisition:
        r, plan = self._requisition(requisition_id, user)
        self._gerant(plan, user)
        if r.restituee:
            raise ConflictError("Cette réquisition est déjà restituée.")
        etats = ETATS_RETOUR_PERSONNE if r.nature == PERSONNE else ETATS_RETOUR_MOYEN
        code = donnees["etat_retour"]
        if code not in etats:
            raise BusinessRuleError("État au retour inconnu : choisissez-le dans la liste.")
        precision = (donnees.get("precision") or "").strip()
        if code in ETATS_A_PRECISER and len(precision) < PRECISION_ETAT_MIN:
            raise BusinessRuleError(
                f"Précisez l'état au retour ({PRECISION_ETAT_MIN} caractères au moins) : dommage, perte ou autre cas."
            )
        maintenant = _now()
        le = _aware(donnees["restitue_le"]) if donnees.get("restitue_le") else maintenant
        if le > maintenant + TOLERANCE:
            raise BusinessRuleError("La restitution ne peut pas être datée dans le futur.")
        if le < _utc(r.debut):
            raise BusinessRuleError("La restitution ne peut pas précéder le début de la réquisition.")
        with atomic(self.db):
            # Suite 2 (relecture L4) : restitution prise par une mise à jour conditionnelle (encore non restituée) ;
            # deux restitutions en même temps n'écrivent plus deux fois le journal ni l'avis à l'autorité.
            resultat = self.db.execute(
                update(Requisition).where(Requisition.id == r.id, Requisition.restitue_le.is_(None))
                .values(restitue_le=le, restitue_par_id=user.id, etat_retour_code=code,
                        etat_retour_precision=precision or None)
                .execution_options(synchronize_session=False)
            )
            if resultat.rowcount != 1:
                self.db.expire(r)
                raise ConflictError("Cette réquisition est déjà restituée.")
            self.db.expire(r)
            journaliser(self.db, user, "REQUISITION_RESTITUEE", "plan", plan.id, requisition=r.id, nature=r.nature,
                        categorie=r.categorie, quantite=r.quantite, etat_retour=code,
                        apres_levee=True if not plan.actif else None, exercice=plan.exercice or None,
                        **au_nom_de(user, plan.territoire, self.db))
            informer_autorite_representee(
                self.db, user, plan.territoire,
                f"{plan.libelle} : réquisition restituée ({r.quantite} × {r.categorie_libelle.lower()}, arrêté "
                f"{r.reference_arrete}, {r.etat_retour_libelle.lower() if r.etat_retour_libelle else code})",
                "plan", plan.id, exercice=plan.exercice,
            )
            self._mettre_a_jour_rapport(plan)
        self.db.refresh(r)
        return r

    def _mettre_a_jour_rapport(self, plan: Plan) -> None:
        """Plan levé : la section « réquisitions » du rapport de levée suit la restitution (choix de l'application)."""
        if plan.actif:
            return
        from app.modules.rapports.models import RapportLevee

        rapport = self.db.scalar(select(RapportLevee).where(RapportLevee.plan_id == plan.id))
        if rapport is None:
            return
        rapport.contenu = {**(rapport.contenu or {}), "requisitions": self.section_rapport(plan)}

    def section_rapport(self, plan: Plan) -> list[dict]:
        return [ligne_rapport(r) for r in self.du_plan(plan)]


def libelle_main_courante(action: str, d: dict) -> str:
    """Phrase de la main courante : catégorie, quantité, motif ou état choisis dans les listes ; jamais la désignation,
    le propriétaire, l'arrêté ni la précision dictée (texte libre, données personnelles)."""
    nature = d.get("nature")
    categories = CATEGORIES_PERSONNE if nature == PERSONNE else CATEGORIES_MOYEN
    categorie = categories.get(str(d.get("categorie")), "")
    quantite = d.get("quantite") if isinstance(d.get("quantite"), int) else None
    quoi = (f"{quantite} × " if quantite else "") + (categorie[:1].lower() + categorie[1:] if categorie else
                                                    ("personne" if nature == PERSONNE else "moyen"))
    if action == "REQUISITION_ENREGISTREE":
        motif = MOTIFS_REQUISITION.get(str(d.get("motif_code")), "")
        fin = ""
        if isinstance(d.get("fin_prevue"), str):
            try:
                fin = f", jusqu'au {_date_courte(datetime.fromisoformat(d['fin_prevue']))}"
            except ValueError:
                fin = ""
        return f"Réquisition enregistrée : {quoi}" + (f", motif « {motif} »" if motif else "") + f"{fin}."
    etats = ETATS_RETOUR_PERSONNE if nature == PERSONNE else ETATS_RETOUR_MOYEN
    etat = etats.get(str(d.get("etat_retour")), "")
    return f"Réquisition restituée : {quoi}" + (f" ({etat[:1].lower() + etat[1:]})" if etat else "") + "."
