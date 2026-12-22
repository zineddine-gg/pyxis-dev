"""Zones interdites : carte publique et module 2 chargé de faire respecter l'interdiction (OC-12 C4, D30, BF44, RG-O45).

Aucun texte ne prévoit d'interdiction d'accès pendant une catastrophe (la loi 24-04 ne parle que des zones non
constructibles, art. 23 et 24) : tout ce circuit est un choix de l'OC-12, soumis à l'approbation du Product Owner
(point à confirmer n° 4 : « le module 2 ; avertissement seulement si le citoyen partage sa position »).

- Carte publique : `zones_publiques` donne les zones en service à l'état « interdite », sans aucune donnée
  personnelle : ni auteur, ni précision dictée (texte libre qui pourrait citer quelqu'un), seulement l'emprise, le
  type, le territoire, le motif prédéfini et l'heure. Une zone sans emprise (toute une commune ou toute une wilaya)
  donne les communes qu'elle couvre, avec leur centre : le navigateur du citoyen y repère sa commune.
- Avertissement du citoyen : fait DANS SON NAVIGATEUR, seulement s'il accepte de partager sa position ; la position
  n'est jamais envoyée au serveur (loi 25-11). Rien ici ne la reçoit.
- Qui fait quoi (retour du test du 06/12) : la Protection civile ne ferme pas l'accès, elle le DEMANDE (`demander`,
  zone surveillée, motif prédéfini) ; la zone reste « surveillée ». Une charge « Fermer l'accès » est créée pour le
  module 2 de chaque territoire concerné (celui de la zone et les communes concernées, `communes_de_la_zone`) ; ses
  PCO reçoivent une notification propre. Le PCO du module 2 du territoire de la charge, ou celui de la wilaya qui le
  contient, ferme l'accès en déclarant ses mesures (prédéfinies, avec une précision dictée) : la zone devient
  « interdite » à ce moment (`prendre`), la Protection civile qui a demandé en est prévenue. Relecture L1 : un module 2
  mobilisé « en attente » sur un plan réel du territoire ne ferme pas l'accès (ni par `prendre`, ni de lui-même) tant
  que son PCF ne l'a pas engagé (`EngagementService.exiger_engage`, 409) ; la relance prévient ce PCF au double du
  délai. Le module 2 peut aussi
  interdire de lui-même (`SurveillanceZoneService.changer_etat`, avec ses mesures : `prise_directe`). Il envoie ses
  agents avec la mission « Interdire l'accès » (`missions.py`).
- Relance : une demande que personne n'a prise après `relance_interdiction_minutes` (réglage, 10 min par défaut) est
  rappelée aux PCO du module 2 du territoire ; au double du délai, le PCF du module 2 (commune, sinon wilaya), le PCO
  du module 2 de la wilaya et le PCO de la Protection civile qui a demandé sont prévenus. Une fois chacun.
- Levée : la Protection civile peut la DEMANDER (`demander_levee`) ; le module 2 lève (zone surveillée ou normale) :
  les charges ouvertes sont levées et les PCO du module 2 prévenus (les missions « Interdire l'accès » sont annulées
  par `surveillance.py`). Une demande encore en attente est annulée si la Protection civile remet la zone à l'état
  normal.
- Citoyens : à l'interdiction et à la levée, tous les citoyens des communes concernées (communes de la zone, toutes
  celles de la wilaya pour une zone de wilaya sans tracé) reçoivent une notification, sans donnée personnelle.
- Lecture des charges : PCO et PCF des modules 1 et 2 dont le territoire couvre celui de la charge, et le compte de
  la Protection civile qui a interdit la zone (prévenu de la prise en charge et du retard de chacune).
- Zone de wilaya sans tracé : une seule charge, celle du module 2 de la wilaya (pas une par commune).

Pas d'exercice : les zones n'en portent pas. Lot 1 (18/12, choix de l'application) : une zone du référentiel est
réelle (carte publique, citoyens prévenus) ; pendant un exercice, la fermeture d'un lieu se joue par le périmètre de
sécurité de la coordination du signalement d'exercice (marqué « EXERCICE »), pas par une interdiction de zone.
Relecture des lots 0-1 : pendant un exercice lancé sur un territoire qui recoupe celui de la zone, la demande
d'interdiction et la fermeture directe par le module 2 exigent la confirmation « fermeture réelle » (409 sinon,
`exercice_zone.py`). Tout est journalisé.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import AUTORITES, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.risques.models import (
    CHARGE_A_PRENDRE,
    CHARGE_LEVEE,
    CHARGE_PRISE,
    CHARGES_OUVERTES,
    ETAT_INTERDITE,
    ETAT_NORMALE,
    ETAT_SURVEILLEE,
    ETATS_MISSION_OUVERTS,
    ETATS_SURVEILLANCE,
    MESURES_INTERDICTION,
    PRECISION_CHARGE_MAX,
    ChargeInterdiction,
    MissionZone,
    ZoneRisque,
)
from app.modules.risques.surveillance import SurveillanceZoneService, _a_une_emprise, motif_etat
from app.modules.territoires.models import Territoire

LIMITE_CHARGES = 200
# Motifs d'une demande de levée : ceux d'une zone rouverte (surveillée ou normale), avec l'état visé.
MOTIFS_ETAT_ZONE_LEVEE = {"danger_reduit": ETAT_SURVEILLEE, "danger_ecarte": ETAT_NORMALE,
                          "fin_vigilance": ETAT_NORMALE, "evaluation_favorable": ETAT_NORMALE,
                          "autre": ETAT_SURVEILLEE}
# Délai de relance par défaut (réglage `relance_interdiction_minutes`), en minutes.
DELAI_RELANCE = 10


def _aware(value: datetime) -> datetime:
    """SQLite renvoie des dates sans fuseau : on les considère en UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _uniques(users: list[User], sauf: set[int] = frozenset()) -> list[User]:
    vus: set[int] = set(sauf)
    out = []
    for u in users:
        if u is not None and u.id not in vus:
            vus.add(u.id)
            out.append(u)
    return out


def mesures_texte(codes: list[str] | None, precision: str | None = None) -> str:
    libelles = [MESURES_INTERDICTION.get(c, c) for c in codes or []]
    texte = ", ".join(libelles)
    return f"{texte}. {precision}" if precision else texte


def valider_mesures(mesures: list[str] | None, precision: str | None) -> tuple[list[str], str | None]:
    """Mesures prédéfinies du module 2 (au moins une) et précision dictée (1 000 caractères au plus)."""
    codes = list(dict.fromkeys(mesures or []))
    if not codes:
        raise BusinessRuleError("Choisissez au moins une mesure pour fermer l'accès.")
    if any(c not in MESURES_INTERDICTION for c in codes):
        raise BusinessRuleError("Mesure inconnue : choisissez-la dans la liste.")
    texte = (precision or "").strip() or None
    if texte is not None and len(texte) > PRECISION_CHARGE_MAX:
        raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_CHARGE_MAX} caractères.")
    return codes, texte


class InterdictionService:
    def __init__(self, db: Session, surveillance: SurveillanceZoneService | None = None):
        self.db = db
        self.surveillance = surveillance or SurveillanceZoneService(db)
        self.users = UserRepository(db)

    @property
    def securite(self):
        return self.surveillance.securite

    # ------------------------------------------------------------------ territoires et destinataires

    def territoires_charges(self, zone: ZoneRisque) -> set[int]:
        """Territoires dont le module 2 reçoit la charge : celui de la zone et les communes concernées.

        Exception (choix de l'application) : une zone de wilaya sans tracé couvre toutes les communes de la wilaya ;
        une charge par commune ferait des dizaines de charges et autant de relances identiques. Le module 2 de la
        wilaya en reçoit une seule et y envoie ses agents."""
        if zone.territoire.type == "wilaya" and not _a_une_emprise(zone):
            return {zone.territoire_id}
        return {zone.territoire_id} | self.surveillance.communes_de_la_zone(zone)

    def _pco_securite(self, territoires: set[int]) -> list[User]:
        if self.securite is None or not territoires:
            return []
        return self.users.active({RoleCode.RESPONSABLE_MODULE}, {self.securite.id}, territoires)

    def pco_prevenus(self, zone: ZoneRisque, ancien: str, nouveau: str) -> list[User]:
        """PCO du module 2 qui reçoivent la notification propre à l'interdiction (et pas celle du changement d'état) :
        ceux des territoires qui reçoivent une charge, ou dont la charge est levée."""
        if nouveau == ETAT_INTERDITE:
            return self._pco_securite(self.territoires_charges(zone))
        if ancien == ETAT_INTERDITE:
            return self._pco_securite({c.territoire_id for c in self._ouvertes(zone)})
        return []

    def _ouvertes(self, zone: ZoneRisque) -> list[ChargeInterdiction]:
        return list(self.db.scalars(
            select(ChargeInterdiction).where(ChargeInterdiction.zone_id == zone.id,
                                             ChargeInterdiction.etat.in_(CHARGES_OUVERTES))
            .order_by(ChargeInterdiction.id).execution_options(populate_existing=True)
        ))

    def _pcf_securite(self, territoire: Territoire) -> list[User]:
        """PCF du module 2 du territoire, sinon de sa wilaya."""
        if self.securite is None:
            return []
        for tid in [territoire.id] + ([territoire.parent_id] if territoire.parent_id else []):
            pcf = self.users.active({RoleCode.DIRECTEUR_MODULE}, {self.securite.id}, {tid})
            if pcf:
                return pcf
        return []

    # ------------------------------------------------------------------ changement d'état (appelé par surveillance.py)

    def apres_changement(
        self, zone: ZoneRisque, ancien: str, nouveau: str, auteur: User, changement_id: int | None, maintenant: datetime
    ) -> list[ChargeInterdiction]:
        """Dans la transaction du changement d'état : charges créées quand la zone devient interdite, levées quand
        elle cesse de l'être."""
        if nouveau == ETAT_INTERDITE and ancien != ETAT_INTERDITE:
            charges = self._confier(zone, auteur, changement_id, maintenant)
            self._prevenir_citoyens(zone, True, nouveau)
            return charges
        if ancien == ETAT_INTERDITE and nouveau != ETAT_INTERDITE:
            levees = self._lever(zone, nouveau, auteur, maintenant)
            self._prevenir_citoyens(zone, False, nouveau)
            return levees
        if nouveau == ETAT_NORMALE:
            # Demande d'interdiction encore en attente : la Protection civile remet la zone à l'état normal.
            return self._lever(zone, nouveau, auteur, maintenant, demande_annulee=True)
        return []

    def territoires_citoyens(self, zone: ZoneRisque) -> set[int]:
        """Territoires dont les habitants sont prévenus : la commune de la zone et celles qu'elle cite ; pour une zone de
        wilaya avec un tracé, seulement les communes qu'elle concerne (`communes_de_la_zone`), pas toute la wilaya ;
        sans tracé, toutes les communes de la wilaya."""
        communes = self.surveillance.communes_de_la_zone(zone)
        if zone.territoire.type == "wilaya" and _a_une_emprise(zone) and communes:
            return set(communes)
        return self.surveillance._descendants_de(zone.territoire) | communes | {zone.territoire_id}

    def citoyens_concernes(self, zone: ZoneRisque) -> list[User]:
        return self.users.active({RoleCode.CITOYEN}, None, self.territoires_citoyens(zone))

    def _prevenir_citoyens(self, zone: ZoneRisque, interdite: bool, nouveau: str) -> None:
        citoyens = self.citoyens_concernes(zone)
        if not citoyens:
            return
        if interdite:
            texte = (f"Accès interdit : zone « {zone.libelle} » ({zone.territoire.nom}). N'y entrez pas et suivez les "
                     "consignes des forces de l'ordre et de la Protection civile.")
        else:
            texte = (f"Accès rouvert : zone « {zone.libelle} » ({zone.territoire.nom}), maintenant "
                     f"« {ETATS_SURVEILLANCE[nouveau].lower()} ». Restez prudents.")
        notifier(self.db, citoyens, Evenement.ZONE_INTERDITE_CITOYENS, texte, None, None)
        journaliser(self.db, None, "ZONE_INTERDITE_CITOYENS", "zone_risque", zone.id,
                    interdite=interdite, citoyens=len(citoyens))

    def _confier(self, zone: ZoneRisque, auteur: User, changement_id: int | None, maintenant: datetime) -> list[ChargeInterdiction]:
        if self.securite is None:
            return []
        return self._creer_charges(zone, auteur, changement_id, maintenant, None, None)

    def _creer_charges(
        self, zone: ZoneRisque, auteur: User, changement_id: int | None, maintenant: datetime,
        motif_code: str | None, motif: str | None,
    ) -> list[ChargeInterdiction]:
        """Une charge par territoire concerné qui n'en a pas déjà une ouverte. `motif` : demande de la Protection
        civile (la zone reste surveillée) ; sinon, la zone vient d'être interdite par le module 2."""
        deja = {c.territoire_id for c in self._ouvertes(zone)}
        territoires = {t.id: t for t in self.db.scalars(
            select(Territoire).where(Territoire.id.in_(self.territoires_charges(zone) - deja))
        )}
        charges = []
        for tid in sorted(territoires):
            charge = ChargeInterdiction(
                zone_id=zone.id, territoire_id=tid, module_id=self.securite.id, etat=CHARGE_A_PRENDRE,
                changement_id=changement_id, confiee_par_id=auteur.id, cree_le=maintenant, mesures=[],
                motif_code=motif_code, motif=motif,
            )
            self.db.add(charge)
            charges.append(charge)
        self.db.flush()
        for charge in charges:
            pco = [u for u in self._pco_securite({charge.territoire_id}) if u.id != auteur.id]
            lieu = territoires[charge.territoire_id].nom
            if motif is not None:
                texte = (f"La Protection civile ({auteur.nom_complet}) demande l'interdiction d'accès de la zone "
                         f"« {zone.libelle} » ({zone.territoire.nom}). Motif : {motif}. Fermez l'accès ({lieu}) en "
                         "déclarant vos mesures : la zone deviendra interdite. Envoyez ensuite vos agents.")
            else:
                texte = (f"Zone « {zone.libelle} » ({zone.territoire.nom}) interdite d'accès par le module 2 "
                         f"({auteur.nom_complet}). Fermez l'accès sur votre territoire ({lieu}) : déclarez vos mesures "
                         "et envoyez vos agents.")
            notifier(self.db, pco, Evenement.INTERDICTION_A_FAIRE_RESPECTER, texte, "charge_interdiction", charge.id)
        journaliser(
            self.db, auteur, "INTERDICTION_DEMANDEE" if motif is not None else "INTERDICTION_CONFIEE", "zone_risque",
            zone.id, libelle=zone.libelle, charges=[c.id for c in charges], territoires=sorted(territoires),
        )
        return charges

    def _lever(
        self, zone: ZoneRisque, nouveau: str, auteur: User, maintenant: datetime, demande_annulee: bool = False
    ) -> list[ChargeInterdiction]:
        levees = []
        table = ChargeInterdiction.__table__
        for charge in self._ouvertes(zone):
            fait = self.db.execute(
                update(table).where(table.c.id == charge.id, table.c.etat.in_(CHARGES_OUVERTES))
                .values(etat=CHARGE_LEVEE, levee_le=maintenant, levee_par_id=auteur.id, levee_etat=nouveau)
            ).rowcount
            self.db.refresh(charge)
            if not fait:
                continue
            levees.append(charge)
            dest = self._pco_securite({charge.territoire_id})
            if charge.prise_par is not None:
                dest.append(charge.prise_par)
            if demande_annulee:
                texte = (f"Demande d'interdiction annulée : la Protection civile a remis la zone « {zone.libelle} » "
                         f"({zone.territoire.nom}) à l'état normal.")
            else:
                texte = (f"Interdiction levée : la zone « {zone.libelle} » ({zone.territoire.nom}) est maintenant "
                         f"« {ETATS_SURVEILLANCE[nouveau].lower()} ». Vos agents qui en interdisaient l'accès sont "
                         "libérés.")
                dest.append(charge.confiee_par)
                if charge.levee_demandee_par_id:
                    dest.append(self.db.get(User, charge.levee_demandee_par_id))
            notifier(
                self.db, _uniques(dest, {auteur.id}), Evenement.INTERDICTION_LEVEE, texte,
                "charge_interdiction", charge.id,
            )
        if levees:
            journaliser(
                self.db, auteur, "INTERDICTION_LEVEE", "zone_risque", zone.id,
                libelle=zone.libelle, charges=[c.id for c in levees], etat=nouveau,
            )
        return levees

    # ------------------------------------------------------------------ droits

    def _du_module(self, user: User) -> bool:
        return user.module_id is not None and user.module_id in {
            m.id for m in (self.surveillance.secours, self.securite) if m is not None
        }

    def peut_lire(self, user: User, charge: ChargeInterdiction) -> bool:
        """PCO et PCF des modules 1 et 2 dont le territoire couvre celui de la charge, et le compte de la Protection
        civile qui a interdit la zone (il est prévenu de la prise en charge et du retard, y compris pour la charge d'une
        commune voisine citée par la zone : il doit pouvoir l'ouvrir)."""
        return (
            user.role_code in {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
            and self._du_module(user)
            and (charge.territoire_id in self.surveillance._couverts_par(user) or charge.confiee_par_id == user.id)
        )

    def peut_prendre(self, user: User, charge: ChargeInterdiction) -> bool:
        """Le PCO du module 2 du territoire de la charge, ou de la wilaya qui le contient ; charge ouverte, zone encore
        surveillée (demande en attente) ou interdite, en service."""
        return (
            charge.ouverte
            and charge.zone.actif
            and charge.zone.etat_surveillance in {ETAT_SURVEILLEE, ETAT_INTERDITE}
            and user.role_code == RoleCode.RESPONSABLE_MODULE
            and self.securite is not None
            and user.module_id == self.securite.id
            and charge.territoire_id in self.surveillance._couverts_par(user)
        )

    def charge_lisible(self, charge_id: int, user: User) -> ChargeInterdiction:
        charge = self.db.get(ChargeInterdiction, charge_id)
        if charge is None:
            raise NotFoundError("Zone interdite introuvable.")
        if not self.peut_lire(user, charge):
            raise PermissionDeniedError(
                "Les zones interdites confiées au module 2 se lisent par les modules 1 et 2 de leur territoire."
            )
        return charge

    # ------------------------------------------------------------------ lecture

    def liste(self, user: User, ouvertes: bool = True) -> list[ChargeInterdiction]:
        if user.role_code not in {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE} or not self._du_module(user):
            raise PermissionDeniedError(
                "Les zones interdites confiées au module 2 se lisent par les PCO et PCF des modules 1 et 2."
            )
        stmt = select(ChargeInterdiction).where(
            ChargeInterdiction.territoire_id.in_(self.surveillance._couverts_par(user))
            | (ChargeInterdiction.confiee_par_id == user.id)
        )
        if ouvertes:
            stmt = stmt.where(ChargeInterdiction.etat.in_(CHARGES_OUVERTES))
        rows = list(self.db.scalars(stmt.order_by(ChargeInterdiction.id.desc()).limit(LIMITE_CHARGES)))
        ordre = {CHARGE_A_PRENDRE: 0, CHARGE_PRISE: 1, CHARGE_LEVEE: 2}
        return sorted(rows, key=lambda c: ordre.get(c.etat, 3))

    def missions_ouvertes(self, charge: ChargeInterdiction) -> int:
        """Missions encore ouvertes du module 2 sur la zone (ses agents qui en interdisent l'accès ou la surveillent)."""
        return len(list(self.db.scalars(
            select(MissionZone.id).where(MissionZone.zone_id == charge.zone_id, MissionZone.module_id == charge.module_id,
                                         MissionZone.etat.in_(ETATS_MISSION_OUVERTS))
        )))

    # ------------------------------------------------------------------ prise en charge

    def prendre(self, charge_id: int, user: User, mesures: list[str], precision: str | None) -> ChargeInterdiction:
        """Le PCO du module 2 prend la charge (première fois) ou met à jour ses mesures (ensuite)."""
        charge = self.db.get(ChargeInterdiction, charge_id)
        if charge is None:
            raise NotFoundError("Zone interdite introuvable.")
        if not self.peut_lire(user, charge) and not self.peut_prendre(user, charge):
            raise PermissionDeniedError("Seul le PCO du module 2 du territoire prend en charge cette interdiction.")
        if not charge.ouverte:
            raise ConflictError("Refusé : l'interdiction de cette zone est levée.")
        if not self.peut_prendre(user, charge):
            raise PermissionDeniedError("Seul le PCO du module 2 du territoire prend en charge cette interdiction.")
        codes, texte = valider_mesures(mesures, precision)
        maintenant = datetime.now(UTC)
        premiere = charge.etat == CHARGE_A_PRENDRE
        zone = charge.zone
        # Relecture L1 : fermer l'accès, c'est mettre le module 2 sur le terrain. Mobilisé « en attente » sur un plan
        # réel du territoire (plan du type de la zone d'abord), il ne déclare pas la zone interdite tant que son PCF
        # ne l'a pas engagé : sinon la zone serait annoncée fermée aux citoyens sans agent pour la tenir.
        from app.modules.plans.engagement import EngagementService

        EngagementService(self.db).exiger_engage(user.module_id, charge.territoire, zone.type_code)
        table = ChargeInterdiction.__table__
        with atomic(self.db):
            # Mise à jour conditionnelle : une charge levée entre-temps (zone rouverte) n'est pas reprise ; deux PCO qui
            # la prennent en même temps : le premier la prend, le second met à jour les mesures.
            valeurs = dict(etat=CHARGE_PRISE, mesures=codes, precision=texte, mesures_le=maintenant)
            fait = self.db.execute(
                update(table).where(table.c.id == charge.id, table.c.etat.in_(CHARGES_OUVERTES)).values(**valeurs)
            ).rowcount
            if not fait:
                raise ConflictError("Refusé : l'interdiction de cette zone vient d'être levée. Rechargez.")
            if premiere:
                premiere = bool(self.db.execute(
                    update(table).where(table.c.id == charge.id, table.c.prise_par_id.is_(None))
                    .values(prise_par_id=user.id, prise_le=maintenant)
                ).rowcount)
            self.db.refresh(charge)
            ancien = zone.etat_surveillance or ETAT_NORMALE
            if ancien != ETAT_INTERDITE:
                # Le module 2 ferme l'accès : la zone devient interdite à ce moment (motif de la demande).
                self.surveillance.appliquer(
                    zone, user, ancien, ETAT_INTERDITE,
                    charge.motif or "Interdiction demandée par la Protection civile", charge.motif_code, None,
                    maintenant, self,
                )
            dest = [charge.confiee_par]
            if premiere:
                dest += self._pcf_securite(charge.territoire)
            debut = "Accès fermé" if premiere else "Mesures mises à jour"
            notifier(
                self.db, _uniques(dest, {user.id}), Evenement.INTERDICTION_PRISE_EN_CHARGE,
                f"{debut} — zone interdite « {zone.libelle} » ({charge.territoire.nom}) par le module 2 "
                f"({user.nom_complet}) : {mesures_texte(codes, texte[:160] if texte else None)}",
                "charge_interdiction", charge.id,
            )
            journaliser(
                self.db, user, "INTERDICTION_PRISE" if premiere else "INTERDICTION_MESURES", "charge_interdiction",
                charge.id, zone=zone.id, mesures=codes, precision=bool(texte),
            )
        self.db.refresh(charge)
        return charge

    # ------------------------------------------------------------------ demandes de la Protection civile

    def demander(
        self, zone_id: int, user: User, motif_code: str, precision: str | None, etat_actuel: str,
        fermeture_reelle: bool = False,
    ) -> list[ChargeInterdiction]:
        """La Protection civile demande l'interdiction d'accès d'une zone surveillée : la zone reste surveillée, le
        module 2 de chaque territoire concerné reçoit une charge « Fermer l'accès »."""
        zone = self.surveillance.zones.get_for(zone_id, user)
        if not self.surveillance.peut_modifier(user, zone):
            raise PermissionDeniedError(
                "Seul le PCO de la Protection civile du territoire de la zone demande son interdiction d'accès."
            )
        if self.securite is None:
            raise BusinessRuleError("Module 2 (sécurité et ordre public) introuvable.")
        texte, _ = motif_etat(ETAT_INTERDITE, motif_code, precision)
        ancien = zone.etat_surveillance or ETAT_NORMALE
        if etat_actuel != ancien:
            raise ConflictError(
                f"L'état de la zone a changé entre-temps : elle est « {ETATS_SURVEILLANCE.get(ancien, ancien)} ». "
                "Rechargez avant de décider."
            )
        if ancien == ETAT_INTERDITE:
            raise ConflictError("La zone est déjà interdite d'accès.")
        if ancien != ETAT_SURVEILLEE:
            raise BusinessRuleError(
                "Placez d'abord la zone sous surveillance : l'interdiction se demande pour une zone surveillée."
            )
        if self._ouvertes(zone):
            raise ConflictError("L'interdiction de cette zone est déjà demandée au module 2.")
        # Relecture des lots 0-1 : pendant un exercice, une vraie zone ne se ferme que si la fermeture est confirmée
        # réelle (risques/exercice_zone.py) ; le jeu passe par le périmètre de la coordination.
        from app.modules.risques.exercice_zone import exiger_fermeture_reelle

        exiger_fermeture_reelle(self.db, zone, fermeture_reelle)
        maintenant = datetime.now(UTC)
        zones = ZoneRisque.__table__
        with atomic(self.db):
            # Verrou de la zone (UPDATE conditionnel sur l'état lu) : deux demandes simultanées passent l'une après
            # l'autre et la seconde voit la première.
            verrou = self.db.execute(
                update(zones).where(zones.c.id == zone.id, zones.c.actif.is_(True),
                                    zones.c.etat_surveillance == ancien)
                .values(etat_surveillance=zones.c.etat_surveillance, modifie_le=zones.c.modifie_le)
            )
            if verrou.rowcount != 1 or self._ouvertes(zone):
                raise ConflictError("La zone vient de changer ou l'interdiction est déjà demandée : rechargez.")
            charges = self._creer_charges(zone, user, None, maintenant, motif_code, texte)
        for c in charges:
            self.db.refresh(c)
        return charges

    def demander_levee(
        self, zone_id: int, user: User, motif_code: str, precision: str | None
    ) -> list[ChargeInterdiction]:
        """La Protection civile demande au module 2 de lever l'interdiction (motif prédéfini d'une zone rouverte)."""
        zone = self.surveillance.zones.get_for(zone_id, user)
        if not self.surveillance.peut_modifier(user, zone):
            raise PermissionDeniedError("Seul le PCO de la Protection civile du territoire de la zone demande la levée.")
        if zone.etat_surveillance != ETAT_INTERDITE:
            raise ConflictError("La zone n'est pas interdite d'accès.")
        entree = MOTIFS_ETAT_ZONE_LEVEE.get(motif_code)
        if entree is None:
            raise BusinessRuleError("Motif inconnu : choisissez-le dans la liste.")
        texte, _ = motif_etat(entree, motif_code, precision)
        ouvertes = self._ouvertes(zone)
        if not ouvertes:
            raise ConflictError("Aucune charge ouverte : rechargez.")
        maintenant = datetime.now(UTC)
        with atomic(self.db):
            dest: list[User] = []
            for charge in ouvertes:
                charge.levee_demandee_le = maintenant
                charge.levee_demandee_par_id = user.id
                charge.levee_demandee_motif = texte
                dest += self._pco_securite({charge.territoire_id}) + self._pcf_securite(charge.territoire)
            notifier(
                self.db, _uniques(dest, {user.id}), Evenement.LEVEE_INTERDICTION_DEMANDEE,
                f"La Protection civile ({user.nom_complet}) demande la levée de l'interdiction de la zone "
                f"« {zone.libelle} » ({zone.territoire.nom}). Motif : {texte}. Levez-la si la situation le permet.",
                "charge_interdiction", ouvertes[0].id,
            )
            journaliser(self.db, user, "LEVEE_INTERDICTION_DEMANDEE", "zone_risque", zone.id,
                        charges=[c.id for c in ouvertes], motif=texte)
        for c in ouvertes:
            self.db.refresh(c)
        return ouvertes

    def prise_directe(
        self, zone: ZoneRisque, user: User, codes: list[str], texte: str | None, maintenant: datetime
    ) -> None:
        """Le module 2 a interdit la zone de lui-même : ses charges (territoires qu'il couvre) sont prises avec ses
        mesures, dans la même transaction."""
        couverts = self.surveillance._couverts_par(user)
        table = ChargeInterdiction.__table__
        for charge in self._ouvertes(zone):
            if charge.territoire_id not in couverts or charge.etat != CHARGE_A_PRENDRE:
                continue
            self.db.execute(
                update(table).where(table.c.id == charge.id, table.c.etat == CHARGE_A_PRENDRE).values(
                    etat=CHARGE_PRISE, mesures=codes, precision=texte, mesures_le=maintenant,
                    prise_par_id=user.id, prise_le=maintenant,
                )
            )
            self.db.refresh(charge)
            if charge.confiee_par_id != user.id:
                notifier(
                    self.db, [charge.confiee_par], Evenement.INTERDICTION_PRISE_EN_CHARGE,
                    f"Accès fermé — zone « {zone.libelle} » ({charge.territoire.nom}) interdite par le module 2 "
                    f"({user.nom_complet}) : {mesures_texte(codes, texte[:160] if texte else None)}",
                    "charge_interdiction", charge.id,
                )
            journaliser(self.db, user, "INTERDICTION_PRISE", "charge_interdiction", charge.id, zone=zone.id,
                        mesures=codes, precision=bool(texte))

    # ------------------------------------------------------------------ relance (tâche périodique)

    def delai(self) -> int:
        from app.modules.plans.repository import PlanRepository

        params = PlanRepository(self.db).parametres()
        return params.relance_interdiction_minutes or DELAI_RELANCE

    def rappeler(self, maintenant: datetime | None = None) -> list[str]:
        """Charges encore à prendre : relance aux PCO du module 2 du territoire après le délai, puis retard signalé au
        PCF du module 2, au PCO du module 2 de la wilaya et au PCO de la Protection civile qui a interdit la zone, au
        double du délai. Une fois chacun ; rien n'est marqué si personne n'a été joint (on réessaie)."""
        maintenant = maintenant or datetime.now(UTC)
        delai = timedelta(minutes=self.delai())
        envoyes: list[str] = []
        table = ChargeInterdiction.__table__
        charges = list(self.db.scalars(
            select(ChargeInterdiction).where(ChargeInterdiction.etat == CHARGE_A_PRENDRE)
            .where((ChargeInterdiction.relance_le.is_(None)) | (ChargeInterdiction.retard_le.is_(None)))
        ))
        for charge in charges:
            age = maintenant - _aware(charge.cree_le)
            zone = charge.zone
            if charge.relance_le is None and age >= delai:
                dest = [u for u in self._pco_securite({charge.territoire_id}) if u.role_code not in AUTORITES]
                if dest:
                    with atomic(self.db):
                        fait = self.db.execute(
                            update(table).where(table.c.id == charge.id, table.c.etat == CHARGE_A_PRENDRE,
                                                table.c.relance_le.is_(None)).values(relance_le=maintenant)
                        ).rowcount
                        if fait:
                            notifier(
                                self.db, dest, Evenement.RELANCE_INTERDICTION,
                                f"Rappel : l'interdiction d'accès de la zone « {zone.libelle} » "
                                f"({charge.territoire.nom}) est demandée depuis {int(age.total_seconds() // 60)} min "
                                "et personne n'a encore fermé l'accès.",
                                "charge_interdiction", charge.id,
                            )
                            journaliser(self.db, None, "INTERDICTION_RELANCE", "charge_interdiction", charge.id,
                                        zone=zone.id, destinataires=[u.id for u in dest])
                            envoyes.append(f"relance:{charge.id}")
            if charge.retard_le is None and age >= 2 * delai:
                territoire = charge.territoire
                dest = self._pcf_securite(territoire)
                if territoire.parent_id is not None and territoire.type == "commune":
                    dest += self._pco_securite({territoire.parent_id})
                dest.append(charge.confiee_par)
                dest = [u for u in _uniques(dest) if u.actif and u.role_code not in AUTORITES]
                if dest:
                    with atomic(self.db):
                        fait = self.db.execute(
                            update(table).where(table.c.id == charge.id, table.c.etat == CHARGE_A_PRENDRE,
                                                table.c.retard_le.is_(None)).values(retard_le=maintenant)
                        ).rowcount
                        if fait:
                            notifier(
                                self.db, dest, Evenement.INTERDICTION_SANS_REPONSE,
                                f"Zone « {zone.libelle} » ({territoire.nom}) : le module 2 n'a pas fermé l'accès "
                                f"demandé depuis {int(age.total_seconds() // 60)} min.",
                                "charge_interdiction", charge.id,
                            )
                            journaliser(self.db, None, "INTERDICTION_SANS_REPONSE", "charge_interdiction", charge.id,
                                        zone=zone.id, destinataires=[u.id for u in dest])
                            envoyes.append(f"retard:{charge.id}")
        return envoyes


# ---------------------------------------------------------------------- route publique


def zones_publiques(db: Session) -> list[dict]:
    """Zones interdites en service, pour la carte du citoyen : rien de personnel (ni auteur, ni précision dictée)."""
    service = SurveillanceZoneService(db)
    zones = list(db.scalars(
        select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.etat_surveillance == ETAT_INTERDITE)
        .order_by(ZoneRisque.id)
    ))
    out = []
    for z in zones:
        communes: list[dict] = []
        emprise = z.rayon_m is not None and z.latitude is not None and z.longitude is not None
        if not emprise:
            ids = service._communes_couvertes(z)
            communes = [
                {"id": t.id, "nom": t.nom, "latitude": t.latitude, "longitude": t.longitude}
                for t in db.scalars(select(Territoire).where(Territoire.id.in_(ids), Territoire.type == "commune")
                                    .order_by(Territoire.nom))
            ]
        out.append({
            "id": z.id, "libelle": z.libelle, "type_code": z.type_code, "territoire": z.territoire.nom,
            "territoire_type": z.territoire.type, "latitude": z.latitude if emprise else None,
            "longitude": z.longitude if emprise else None, "rayon_m": z.rayon_m if emprise else None,
            "territoire_latitude": z.territoire.latitude, "territoire_longitude": z.territoire.longitude,
            "communes": communes, "motif_code": z.etat_motif_code, "depuis": z.etat_modifie_le,
        })
    return out
