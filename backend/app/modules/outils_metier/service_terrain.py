"""Suite 9, tâche 67b : outils métier des modules 6, 9, 11, 5, 3 et 13 (voir models_terrain.py ; tout est un choix de
l'application, à écrire dans un futur OC). Droits dans acces.py : seul le module concerné écrit ; l'autorité, la
Protection civile et les modules concernés lisent. Chaque action est journalisée sur le plan avec le marqueur
d'exercice ; aucune donnée n'est pré-remplie, et le module 3 ne saisit que des nombres.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.fonctions import fonction
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.outils_metier.acces import AccesOutils
from app.modules.outils_metier.models import CHAMP_MAX, PRECISION_MAX
from app.modules.outils_metier.models_terrain import (
    BLESSES_MAX,
    CATEGORIES_DEGATS,
    COUT_MAX,
    ETATS_RESEAU,
    EVAC_ARRIVEE,
    EVAC_EN_ROUTE,
    GRAVITES_DEGATS,
    LITS_MAX,
    MODULE_DEGATS,
    MODULE_SANTE,
    MODULES_DISTRIBUTION,
    MODULES_RESEAUX,
    NATURES_DISTRIBUTION,
    NOMBRE_DEGATS_MAX,
    PERSONNES_SERVIES_MAX,
    QUALITES_EAU,
    RESEAUX,
    Degat,
    EtatReseau,
    EvacuationSanitaire,
    PlacesHopital,
    PointDistribution,
    RapportDegats,
)
from app.modules.plans.destinataires import autorites_crise
from app.modules.plans.models import Plan

LIGNES_MAX = 500  # lignes par outil et par plan (choix de l'application)
FOYERS_MAX = 10_000_000


def _now() -> datetime:
    return datetime.now(UTC)


def _texte(valeur: object, nom: str) -> str:
    texte = str(valeur or "").strip()
    if not 1 <= len(texte) <= CHAMP_MAX:
        raise BusinessRuleError(f"Le champ « {nom} » est obligatoire ({CHAMP_MAX} caractères au plus).")
    return texte


def _nombre(valeur: int | None, nom: str, maximum: int, minimum: int = 0) -> int:
    if valeur is None or not minimum <= int(valeur) <= maximum:
        raise BusinessRuleError(f"« {nom} » doit être un nombre de {minimum} à {maximum}.")
    return int(valeur)


def _position(latitude: float, longitude: float) -> tuple[float, float]:
    try:
        lat, lng = float(latitude), float(longitude)
    except (TypeError, ValueError):
        raise BusinessRuleError("Placez le point sur la carte.") from None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise BusinessRuleError("Placez le point sur la carte.")
    return lat, lng


def _plein(db: Session, modele, plan: Plan) -> None:
    if (db.scalar(select(func.count()).select_from(modele).where(modele.plan_id == plan.id)) or 0) >= LIGNES_MAX:
        raise ConflictError(f"Ce plan compte déjà {LIGNES_MAX} lignes pour cet outil.")


# ====================================================================== réseaux (modules 6, 9, 11)


def _etat_reseau(reseau: str, etat: str, qualite: str | None) -> str | None:
    if reseau not in RESEAUX:
        raise BusinessRuleError("Réseau inconnu.")
    if etat not in ETATS_RESEAU:
        raise BusinessRuleError("État du réseau inconnu.")
    if reseau == "eau":
        if qualite not in QUALITES_EAU:
            raise BusinessRuleError("Indiquez la qualité de l'eau du secteur.")
        return qualite
    if qualite:
        raise BusinessRuleError("La qualité ne concerne que le réseau d'eau.")
    return None


class ReseauService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[EtatReseau]]:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_lecture(user, plan, MODULES_RESEAUX,
                                  "L'état des réseaux est réservé à l'autorité, à la Protection civile et aux modules 6, 9 et 11.")
        return plan, list(self.db.scalars(
            select(EtatReseau).where(EtatReseau.plan_id == plan.id).order_by(EtatReseau.reseau, EtatReseau.secteur)
        ))

    def _ecrire(self, user: User, plan: Plan, reseau: str) -> int:
        if reseau not in RESEAUX:
            raise BusinessRuleError("Réseau inconnu.")
        numero = RESEAUX[reseau]["module"]
        return self.acces.exiger_ecriture(user, plan, (numero,),
                                          "Seul le module de ce réseau en tient l'état (électricité et gaz : module 6 ; eau : module 9 ; télécommunications : module 11).")

    def creer(self, plan_id: int, user: User, reseau: str, secteur: str, etat: str, qualite: str | None,
              foyers: int | None) -> EtatReseau:
        plan = self.acces.plan(plan_id, user)
        numero = self._ecrire(user, plan, reseau)
        secteur = _texte(secteur, "secteur")
        qualite = _etat_reseau(reseau, etat, qualite)
        foyers = None if foyers is None else _nombre(foyers, "foyers touchés", FOYERS_MAX)
        _plein(self.db, EtatReseau, plan)
        existant = self.db.scalar(select(EtatReseau).where(
            EtatReseau.plan_id == plan.id, EtatReseau.reseau == reseau, EtatReseau.secteur == secteur,
        ))
        if existant is not None:
            raise ConflictError("Ce secteur est déjà suivi pour ce réseau : changez son état.")
        try:
            with atomic(self.db):
                r = EtatReseau(plan_id=plan.id, exercice=plan.exercice, module_id=self.acces.module(numero).id,
                               reseau=reseau, secteur=secteur, etat=etat, qualite=qualite, foyers_touches=foyers,
                               maj_par_id=user.id, maj_le=_now(), maj_fonction=fonction(user))
                self.db.add(r)
                self.db.flush()
                journaliser(self.db, user, "RESEAU_ETAT", "plan", plan.id, reseau=reseau, secteur=secteur, etat=etat,
                            qualite=qualite, exercice=plan.exercice)
        except IntegrityError:
            raise ConflictError("Ce secteur est déjà suivi pour ce réseau : changez son état.") from None
        self.db.refresh(r)
        return r

    def changer(self, reseau_id: int, user: User, etat: str, qualite: str | None, foyers: int | None) -> EtatReseau:
        r = self.db.get(EtatReseau, reseau_id)
        if r is None:
            raise NotFoundError("État de réseau introuvable.")
        plan = self.acces.plan(r.plan_id, user)
        self._ecrire(user, plan, r.reseau)
        qualite = _etat_reseau(r.reseau, etat, qualite)
        foyers = None if foyers is None else _nombre(foyers, "foyers touchés", FOYERS_MAX)
        with atomic(self.db):
            r.etat, r.qualite, r.foyers_touches = etat, qualite, foyers
            r.maj_par_id, r.maj_le, r.maj_fonction = user.id, _now(), fonction(user)
            self.db.flush()
            journaliser(self.db, user, "RESEAU_ETAT", "plan", plan.id, reseau=r.reseau, secteur=r.secteur, etat=etat,
                        qualite=qualite, exercice=plan.exercice)
        self.db.refresh(r)
        return r


# ====================================================================== distribution (modules 5 et 9)


class DistributionService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[PointDistribution]]:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_lecture(user, plan, MODULES_DISTRIBUTION,
                                  "Les points de distribution sont réservés à l'autorité, à la Protection civile et aux modules 5 et 9.")
        return plan, list(self.db.scalars(
            select(PointDistribution).where(PointDistribution.plan_id == plan.id).order_by(PointDistribution.id)
        ))

    def creer(self, plan_id: int, user: User, nom: str, nature: str, latitude: float, longitude: float) -> PointDistribution:
        plan = self.acces.plan(plan_id, user)
        numero = self.acces.exiger_ecriture(user, plan, MODULES_DISTRIBUTION,
                                            "Seuls le PCF et le PCO des modules 5 et 9 tiennent les points de distribution.")
        if nature not in NATURES_DISTRIBUTION:
            raise BusinessRuleError("Nature de la distribution inconnue.")
        if numero not in NATURES_DISTRIBUTION[nature]["modules"]:
            raise PermissionDeniedError("Le module 9 ne distribue que de l'eau.")
        nom = _texte(nom, "point de distribution")
        lat, lng = _position(latitude, longitude)
        _plein(self.db, PointDistribution, plan)
        now = _now()
        with atomic(self.db):
            p = PointDistribution(plan_id=plan.id, exercice=plan.exercice, module_id=self.acces.module(numero).id,
                                  nom=nom, nature=nature, latitude=lat, longitude=lng, ouvert=True, personnes_servies=0,
                                  cree_par_id=user.id, cree_le=now, maj_le=now, maj_fonction=fonction(user))
            self.db.add(p)
            self.db.flush()
            journaliser(self.db, user, "DISTRIBUTION_OUVERTE", "plan", plan.id, point=p.id, nom=nom, nature=nature,
                        exercice=plan.exercice)
        self.db.refresh(p)
        return p

    def changer(self, point_id: int, user: User, ouvert: bool, personnes_servies: int) -> PointDistribution:
        p = self.db.get(PointDistribution, point_id)
        if p is None:
            raise NotFoundError("Point de distribution introuvable.")
        plan = self.acces.plan(p.plan_id, user)
        numero = self.acces.exiger_ecriture(user, plan, MODULES_DISTRIBUTION,
                                            "Seuls le PCF et le PCO des modules 5 et 9 tiennent les points de distribution.")
        if self.acces.module(numero).id != p.module_id:
            raise PermissionDeniedError("Seul le module qui a ouvert ce point le tient à jour.")
        servies = _nombre(personnes_servies, "personnes servies", PERSONNES_SERVIES_MAX)
        with atomic(self.db):
            action = "DISTRIBUTION_MAJ" if ouvert == p.ouvert else ("DISTRIBUTION_OUVERTE" if ouvert else "DISTRIBUTION_FERMEE")
            p.ouvert, p.personnes_servies = bool(ouvert), servies
            p.maj_le, p.maj_fonction = _now(), fonction(user)
            self.db.flush()
            journaliser(self.db, user, action, "plan", plan.id, point=p.id, nom=p.nom, personnes=servies,
                        exercice=plan.exercice)
        self.db.refresh(p)
        return p


# ====================================================================== santé (module 3), en chiffres seulement


class SanteService:
    """Places à l'hôpital et évacuations sanitaires : des nombres et des lieux, jamais le nom d'une personne (loi
    25-11). Le module 3 écrit ; l'autorité, la Protection civile et le module 3 lisent."""

    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    def _lire(self, plan_id: int, user: User) -> Plan:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_lecture(user, plan, (MODULE_SANTE,),
                                  "Les places à l'hôpital et les évacuations sanitaires sont réservées à l'autorité, à la Protection civile et au module 3.")
        return plan

    def _ecrire(self, plan: Plan, user: User) -> None:
        self.acces.exiger_ecriture(user, plan, (MODULE_SANTE,),
                                   "Seuls le PCF et le PCO du module 3 tiennent les places à l'hôpital et les évacuations sanitaires.")

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[PlacesHopital], list[EvacuationSanitaire]]:
        plan = self._lire(plan_id, user)
        hopitaux = list(self.db.scalars(select(PlacesHopital).where(PlacesHopital.plan_id == plan.id).order_by(PlacesHopital.id)))
        evacs = list(self.db.scalars(
            select(EvacuationSanitaire).where(EvacuationSanitaire.plan_id == plan.id).order_by(EvacuationSanitaire.id)
        ))
        return plan, hopitaux, evacs

    @staticmethod
    def _lits(total: int, libres: int) -> tuple[int, int]:
        total = _nombre(total, "lits", LITS_MAX)
        libres = _nombre(libres, "lits libres", LITS_MAX)
        if libres > total:
            raise BusinessRuleError("Les lits libres ne peuvent pas dépasser le nombre de lits.")
        return total, libres

    def ajouter_hopital(self, plan_id: int, user: User, etablissement: str, total: int, libres: int) -> PlacesHopital:
        plan = self.acces.plan(plan_id, user)
        self._ecrire(plan, user)
        etablissement = _texte(etablissement, "établissement")
        total, libres = self._lits(total, libres)
        _plein(self.db, PlacesHopital, plan)
        if self.db.scalar(select(PlacesHopital).where(PlacesHopital.plan_id == plan.id,
                                                      PlacesHopital.etablissement == etablissement)):
            raise ConflictError("Cet établissement est déjà suivi : changez ses places.")
        with atomic(self.db):
            h = PlacesHopital(plan_id=plan.id, exercice=plan.exercice, etablissement=etablissement, lits_total=total,
                              lits_libres=libres, maj_par_id=user.id, maj_le=_now(), maj_fonction=fonction(user))
            self.db.add(h)
            self.db.flush()
            journaliser(self.db, user, "PLACES_HOPITAL", "plan", plan.id, etablissement=etablissement, lits=total,
                        libres=libres, exercice=plan.exercice)
        self.db.refresh(h)
        return h

    def places(self, hopital_id: int, user: User, total: int, libres: int) -> PlacesHopital:
        h = self.db.get(PlacesHopital, hopital_id)
        if h is None:
            raise NotFoundError("Établissement introuvable.")
        plan = self.acces.plan(h.plan_id, user)
        self._ecrire(plan, user)
        total, libres = self._lits(total, libres)
        with atomic(self.db):
            h.lits_total, h.lits_libres = total, libres
            h.maj_par_id, h.maj_le, h.maj_fonction = user.id, _now(), fonction(user)
            self.db.flush()
            journaliser(self.db, user, "PLACES_HOPITAL", "plan", plan.id, etablissement=h.etablissement, lits=total,
                        libres=libres, exercice=plan.exercice)
        self.db.refresh(h)
        return h

    def evacuer(self, plan_id: int, user: User, hopital_id: int, depart: str, blesses: int) -> EvacuationSanitaire:
        plan = self.acces.plan(plan_id, user)
        self._ecrire(plan, user)
        h = self.db.get(PlacesHopital, hopital_id)
        if h is None or h.plan_id != plan.id:
            raise NotFoundError("Établissement introuvable.")
        depart = _texte(depart, "lieu de départ")
        blesses = _nombre(blesses, "blessés", BLESSES_MAX, minimum=1)
        _plein(self.db, EvacuationSanitaire, plan)
        with atomic(self.db):
            e = EvacuationSanitaire(plan_id=plan.id, exercice=plan.exercice, hopital_id=h.id, depart=depart,
                                    blesses=blesses, etat=EVAC_EN_ROUTE, cree_par_id=user.id, cree_le=_now())
            self.db.add(e)
            self.db.flush()
            journaliser(self.db, user, "EVACUATION_SANITAIRE", "plan", plan.id, evacuation=e.id,
                        etablissement=h.etablissement, blesses=blesses, exercice=plan.exercice)
        self.db.refresh(e)
        return e

    def arriver(self, evacuation_id: int, user: User) -> EvacuationSanitaire:
        e = self.db.get(EvacuationSanitaire, evacuation_id)
        if e is None:
            raise NotFoundError("Évacuation sanitaire introuvable.")
        plan = self.acces.plan(e.plan_id, user)
        self._ecrire(plan, user)
        if e.etat != EVAC_EN_ROUTE:
            raise ConflictError("Cette évacuation sanitaire est déjà arrivée.")
        with atomic(self.db):
            e.etat, e.arrive_le = EVAC_ARRIVEE, _now()
            self.db.flush()
            journaliser(self.db, user, "EVACUATION_SANITAIRE_ARRIVEE", "plan", plan.id, evacuation=e.id,
                        blesses=e.blesses, exercice=plan.exercice)
        self.db.refresh(e)
        return e


# ====================================================================== dégâts (module 13)


def totaux_degats(lignes: list[Degat]) -> dict:
    """Totaux du recensement : par catégorie (nombre par gravité, coût) et en tout. Le coût total ne compte que les
    lignes chiffrées ; `lignes_sans_cout` dit combien ne le sont pas."""
    par_categorie: dict[str, dict] = {}
    for d in lignes:
        c = par_categorie.setdefault(d.categorie, {"nombre": 0, "cout": 0, "par_gravite": {}})
        c["nombre"] += d.nombre
        c["cout"] += d.cout_estime or 0
        c["par_gravite"][d.gravite] = c["par_gravite"].get(d.gravite, 0) + d.nombre
    return {
        "par_categorie": par_categorie,
        "nombre_total": sum(d.nombre for d in lignes),
        "cout_total": sum(d.cout_estime or 0 for d in lignes),
        "lignes": len(lignes),
        "lignes_sans_cout": sum(1 for d in lignes if d.cout_estime is None),
    }


class DegatsService:
    def __init__(self, db: Session):
        self.db = db
        self.acces = AccesOutils(db)

    def _lire(self, plan_id: int, user: User) -> Plan:
        plan = self.acces.plan(plan_id, user)
        self.acces.exiger_lecture(user, plan, (MODULE_DEGATS,),
                                  "Le recensement des dégâts est réservé à l'autorité, à la Protection civile et au module 13.")
        return plan

    def _ecrire(self, plan: Plan, user: User) -> None:
        self.acces.exiger_ecriture(user, plan, (MODULE_DEGATS,),
                                   "Seuls le PCF et le PCO du module 13 tiennent le recensement des dégâts.")

    def du_plan(self, plan_id: int, user: User) -> tuple[Plan, list[Degat], list[RapportDegats]]:
        plan = self._lire(plan_id, user)
        lignes = list(self.db.scalars(select(Degat).where(Degat.plan_id == plan.id).order_by(Degat.id)))
        rapports = list(self.db.scalars(
            select(RapportDegats).where(RapportDegats.plan_id == plan.id).order_by(RapportDegats.id.desc())
        ))
        return plan, lignes, rapports

    @staticmethod
    def _valeurs(categorie: str, gravite: str, nombre: int, cout: int | None) -> tuple[int, int | None]:
        if categorie not in CATEGORIES_DEGATS:
            raise BusinessRuleError("Catégorie de dégâts inconnue.")
        if gravite not in GRAVITES_DEGATS:
            raise BusinessRuleError("Gravité des dégâts inconnue.")
        nombre = _nombre(nombre, "nombre", NOMBRE_DEGATS_MAX, minimum=1)
        cout = None if cout is None else _nombre(cout, "coût estimé", COUT_MAX)
        return nombre, cout

    def ajouter(self, plan_id: int, user: User, lieu: str, categorie: str, gravite: str, nombre: int,
                cout: int | None) -> Degat:
        plan = self.acces.plan(plan_id, user)
        self._ecrire(plan, user)
        lieu = _texte(lieu, "lieu")
        nombre, cout = self._valeurs(categorie, gravite, nombre, cout)
        _plein(self.db, Degat, plan)
        with atomic(self.db):
            d = Degat(plan_id=plan.id, exercice=plan.exercice, lieu=lieu, categorie=categorie, gravite=gravite,
                      nombre=nombre, cout_estime=cout, cree_par_id=user.id, maj_le=_now(), maj_fonction=fonction(user))
            self.db.add(d)
            self.db.flush()
            journaliser(self.db, user, "DEGATS_RECENSES", "plan", plan.id, ligne=d.id, categorie=categorie,
                        gravite=gravite, nombre=nombre, cout=cout, exercice=plan.exercice)
        self.db.refresh(d)
        return d

    def corriger(self, degat_id: int, user: User, gravite: str, nombre: int, cout: int | None) -> Degat:
        d = self.db.get(Degat, degat_id)
        if d is None:
            raise NotFoundError("Ligne du recensement introuvable.")
        plan = self.acces.plan(d.plan_id, user)
        self._ecrire(plan, user)
        nombre, cout = self._valeurs(d.categorie, gravite, nombre, cout)
        with atomic(self.db):
            d.gravite, d.nombre, d.cout_estime = gravite, nombre, cout
            d.maj_le, d.maj_fonction = _now(), fonction(user)
            self.db.flush()
            journaliser(self.db, user, "DEGATS_CORRIGES", "plan", plan.id, ligne=d.id, gravite=gravite, nombre=nombre,
                        cout=cout, exercice=plan.exercice)
        self.db.refresh(d)
        return d

    def remettre(self, plan_id: int, user: User, observation: str) -> RapportDegats:
        """Rapport du module 13 remis à l'autorité du plan : copie des totaux à cet instant (un rapport par remise)."""
        plan = self.acces.plan(plan_id, user)
        self._ecrire(plan, user)
        observation = (observation or "").strip()
        if len(observation) > PRECISION_MAX:
            raise BusinessRuleError(f"L'observation ne doit pas dépasser {PRECISION_MAX} caractères.")
        lignes = list(self.db.scalars(select(Degat).where(Degat.plan_id == plan.id)))
        if not lignes:
            raise ConflictError("Le recensement est vide : ajoutez au moins une ligne avant de remettre le rapport.")
        totaux = totaux_degats(lignes)
        with atomic(self.db):
            r = RapportDegats(plan_id=plan.id, exercice=plan.exercice, totaux=totaux, observation=observation,
                              remis_par_id=user.id, remis_le=_now(), remis_fonction=fonction(user))
            self.db.add(r)
            self.db.flush()
            journaliser(self.db, user, "DEGATS_RAPPORT_REMIS", "plan", plan.id, rapport=r.id,
                        nombre=totaux["nombre_total"], cout=totaux["cout_total"], exercice=plan.exercice)
            notifier(self.db, autorites_crise(self.db, plan.territoire), Evenement.DEGATS_RAPPORT_REMIS,
                     f"Rapport du module 13 sur les dégâts remis ({r.reference}).", "plan", plan.id,
                     exercice=plan.exercice)
        self.db.refresh(r)
        return r


# ====================================================================== citoyen


def pour_citoyen(db: Session, plan_ids: list[int]) -> tuple[list[EtatReseau], list[PointDistribution]]:
    """Ce qui concerne le citoyen : secteurs où l'eau n'est pas potable (avec la consigne), points de distribution
    ouverts. Les plans passés ici sont déjà des plans réels de sa commune."""
    if not plan_ids:
        return [], []
    eau = list(db.scalars(
        select(EtatReseau).where(EtatReseau.plan_id.in_(plan_ids), EtatReseau.reseau == "eau",
                                 EtatReseau.qualite.in_(("a_bouillir", "non_potable"))).order_by(EtatReseau.secteur)
    ))
    points = list(db.scalars(
        select(PointDistribution).where(PointDistribution.plan_id.in_(plan_ids), PointDistribution.ouvert.is_(True))
        .order_by(PointDistribution.id)
    ))
    return eau, points
