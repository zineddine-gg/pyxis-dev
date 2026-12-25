"""Surveillance des zones dangereuses par la Protection civile (OC-12 C3, D29, BF43).

Choix de l'application : ni le décret n° 19-59 ni la loi n° 24-04 ne décrivent un état « surveillée » ou « interdite »
d'une zone, ni qui le pose. Ce circuit est donc un choix de l'OC-12, à justifier comme tel :

- les zones sont celles du référentiel déjà en base (`zones_risque`, tenues à jour par le secrétaire général à partir
  des documents des autorités) : aucune zone n'est créée ici ;
- chaque zone porte un état de surveillance : « normale » (par défaut), « surveillée » ou « interdite » ;
- le PCO de la Protection civile (module 1) du territoire de la zone passe la zone de « normale » à « surveillée » et
  retour : celui d'une commune pour les zones de sa commune, celui d'une wilaya pour toutes les zones de sa wilaya.
  Il ne ferme pas l'accès : il DEMANDE l'interdiction au module 2 (`interdiction.py`), puis sa levée. Le PCO du module
  2 « Sécurité et ordre public » du territoire de la zone pose l'état « interdite » (avec ses mesures) et le lève
  (retour du test du 06/12) ; motif obligatoire choisi
  dans une liste prédéfinie (`MOTIFS_ETAT_ZONE`, selon le nouvel état), avec une précision dictée de 1 000 caractères
  au plus (obligatoire pour « autre », 5 caractères au moins) ; l'écran envoie l'état qu'il affichait (`etat_actuel`,
  obligatoire) ; zone retirée : introuvable ;
  même état ou état changé entre-temps par un autre PCO : 409 ;
- chaque changement est gardé (historique jamais modifié), journalisé et notifié : PCO et PCF de la Protection civile
  du territoire de la zone et de sa wilaya ; PCO et PCF du module 2 « Sécurité et ordre public » quand la zone devient
  interdite ou cesse de l'être (D30 lui confie l'interdiction, voir `interdiction.py`) ; l'autorité (et son
  représentant en cours) du territoire de la zone, des communes concernées et des plans réels déclenchés qui la couvrent,
  seulement quand l'accès est fermé ou rouvert (`_prevenir_autorites`).
  Une zone prévient aussi les communes concernées (voir `communes_de_la_zone`) : pour une zone de wilaya, celles où
  elle se trouve ; pour une zone de commune, les autres communes de la wilaya qu'elle cite (`communes`) ;
- tant qu'une zone n'est pas « normale », le secrétaire général ne la retire pas et ne change ni son territoire, ni
  son emprise, ni ses communes (service des zones) ; le référentiel ne la retire pas non plus au démarrage ;
- l'état se lit par les comptes des modules (PCO, PCF, agents) et les autorités dont le territoire concerne la zone :
  le leur, ce qu'il contient, ce qui le contient et les communes concernées par la zone (un compte d'El Kseur lit les
  zones d'El Kseur, celles de toute la wilaya et celles d'une autre commune qui citent El Kseur, pas les autres) ;
- les signalements reçus dans une zone (zone en cercle : position à moins du rayon ; zone sans emprise : commune
  comprise dans le territoire de la zone ou concernée par elle) sont listés pour la Protection civile seule (PCO et PCF
  du module 1), sans rien du citoyen : ni nom, ni description, ni photo, ni adresse, ni position (seulement la
  distance au centre).
  Chacun n'y voit que les signalements qu'il voit déjà ailleurs : ceux qui lui ont été routés ou routés à la
  Protection civile de son territoire (une zone dont le cercle déborde sur la commune voisine ne montre pas les
  alertes de cette commune) ;
- une alerte confirmée par la Protection civile qui tombe dans une zone surveillée ou interdite prévient le PCO de la
  Protection civile qui voit cette alerte (celui de sa commune, de sa wilaya, celui qui l'a confirmée) et seulement
  pour les zones dont il lit la surveillance ;
- le PCO de la Protection civile ou du module 2 dont le territoire concerne une zone surveillée ou interdite y envoie
  des agents disponibles de son module et de son territoire, avec une mission prédéfinie (voir `missions.py`) ; quand
  la zone revient à l'état normal, les missions encore ouvertes sont annulées et leurs agents prévenus ;
- les zones interdites se lisent par la liste (`GET /api/zones-risque/surveillance?etat=interdite`) ; D30
  (`interdiction.py`) les montre sur la carte publique et confie au module 2 de faire respecter l'interdiction : ses
  PCO des territoires concernés reçoivent alors la notification propre à cette charge, et non celle du changement
  d'état.

Pas d'exercice pour les zones : elles appartiennent au référentiel réel (carte publique). Lot 1 (18/12) : un
signalement d'exercice porte son marqueur (`Signalement.exercice`) ; l'alerte « zone surveillée » qu'il déclenche est
marquée « [EXERCICE] » comme lui.
Ce fichier n'importe pas le service des signalements : il est importé par lui (confirmation).
"""

from __future__ import annotations

import math
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import AUTORITES, ROLES_MODULE, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.risques.models import (
    ETAT_INTERDITE,
    ETAT_MISSION_ANNULEE,
    ETAT_NORMALE,
    ETAT_SURVEILLEE,
    ETATS_ACTIFS,
    ETATS_MISSION_OUVERTS,
    ETATS_SURVEILLANCE,
    MISSIONS_ZONE,
    MOTIFS_ETAT_ZONE,
    PRECISION_ETAT_MAX,
    ChangementEtatZone,
    MissionZone,
    ZoneRisque,
)
from app.modules.risques.service import ZoneRisqueService, distance_km
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import CATEGORIES, Statut
from app.modules.signalements.repository import SignalementRepository
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes, territoires_couverts

# Numéros des modules dans le référentiel (fiche 06) : Protection civile et sécurité et ordre public.
MODULE_SECOURS, MODULE_SECURITE = 1, 2
# États qui demandent une attention (`ETATS_ACTIFS`, models.py) : une alerte confirmée qui y tombe prévient la
# Protection civile ; des agents peuvent y être envoyés.
# Alertes confirmées par la Protection civile (quel que soit le stade de l'intervention).
STATUTS_CONFIRMES = {Statut.CONFIRME, Statut.EN_INTERVENTION, Statut.HORS_CONTROLE, Statut.MAITRISE, Statut.CLOS}
LIMITE_MAX = 200
EXTRAIT_MAX = 160
METRES_PAR_DEGRE = 111_320.0


def _extrait(texte: str) -> str:
    ligne = " ".join(texte.split())
    return ligne if len(ligne) <= EXTRAIT_MAX else ligne[: EXTRAIT_MAX - 1].rstrip() + "…"


def _nom(texte: object) -> str:
    """Nom de commune comparable : blancs réduits, sans casse (les noms cités par une zone et ceux des territoires)."""
    return " ".join(str(texte).split()).casefold()


def motif_etat(etat: str, motif_code: str, precision: str | None) -> tuple[str, str | None]:
    """Texte complet du motif d'un changement d'état : libellé du motif prédéfini, suivi de la précision dictée
    (obligatoire pour « autre », 5 caractères au moins). Code inconnu ou non permis pour ce nouvel état : refusé."""
    entree = MOTIFS_ETAT_ZONE.get(motif_code)
    if entree is None:
        raise BusinessRuleError("Motif inconnu : choisissez-le dans la liste.")
    libelle, etats = entree
    if etat not in etats:
        raise BusinessRuleError(f"Le motif « {libelle} » ne convient pas pour l'état « {ETATS_SURVEILLANCE[etat]} ».")
    detail = (precision or "").strip()
    if len(detail) > PRECISION_ETAT_MAX:
        raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_ETAT_MAX} caractères.")
    if motif_code == "autre":
        detail = exiger_motif(detail)
    return (f"{libelle} : {detail}" if detail else libelle), detail or None


def _a_une_emprise(zone: ZoneRisque) -> bool:
    return zone.rayon_m is not None and zone.latitude is not None and zone.longitude is not None


def distance_m(zone: ZoneRisque, signalement: Signalement) -> int | None:
    """Distance du signalement au centre d'une zone en cercle (None si l'un des deux n'a pas de position)."""
    if not _a_une_emprise(zone) or signalement.latitude is None or signalement.longitude is None:
        return None
    return round(distance_km(zone.latitude, zone.longitude, signalement.latitude, signalement.longitude) * 1000)


class SurveillanceZoneService:
    def __init__(self, db: Session):
        self.db = db
        self.zones = ZoneRisqueService(db)
        self.territoires = TerritoireRepository(db)
        self.users = UserRepository(db)
        modules = ModuleRepository(db)
        self.secours: Module | None = modules.by_numero(MODULE_SECOURS)
        self.securite: Module | None = modules.by_numero(MODULE_SECURITE)
        # Territoires d'un compte, calculés une fois par requête (la liste des zones en demande un par zone).
        self._concernes: dict[int, set[int]] = {}
        self._couverts: dict[int, set[int]] = {}
        self._descendants: dict[int, set[int]] = {}
        self._visibles: dict[int, set[int]] = {}
        # Communes concernées par une zone, et communes d'une wilaya (une requête par wilaya).
        self._communes_zone: dict[int, set[int]] = {}
        self._communes_wilaya: dict[int, list[Territoire]] = {}

    # ------------------------------------------------------------------ territoires

    def _concernes_par(self, user: User) -> set[int]:
        if user.id not in self._concernes:
            self._concernes[user.id] = territoires_concernes(self.db, user)
        return self._concernes[user.id]

    def _couverts_par(self, user: User) -> set[int]:
        if user.id not in self._couverts:
            self._couverts[user.id] = territoires_couverts(self.db, user)
        return self._couverts[user.id]

    def _descendants_de(self, territoire: Territoire) -> set[int]:
        if territoire.id not in self._descendants:
            self._descendants[territoire.id] = self.territoires.descendant_ids(territoire)
        return self._descendants[territoire.id]

    def _territoire_et_wilaya(self, territoire: Territoire) -> set[int]:
        """Le territoire de la zone et ceux qui le contiennent, sans le niveau national (aucun module n'y est)."""
        return {territoire.id} | {t.id for t in self.territoires.ancestors(territoire) if t.type != "national"}

    def _communes_de_la_wilaya(self, wilaya_id: int) -> list[Territoire]:
        if wilaya_id not in self._communes_wilaya:
            self._communes_wilaya[wilaya_id] = self.territoires.list("commune", parent_id=wilaya_id)
        return self._communes_wilaya[wilaya_id]

    def communes_de_la_zone(self, zone: ZoneRisque) -> set[int]:
        """Communes concernées par une zone, en plus de son territoire (choix de l'application : leurs modules sont
        prévenus des changements d'état, lisent l'état et, pour une zone sans emprise, leurs alertes y sont comptées) :

        - zone de commune : les autres communes de la même wilaya qu'elle cite (`communes`, comparées par nom) ;
        - zone de wilaya sans emprise : elle couvre toute la wilaya, donc toutes ses communes ;
        - zone de wilaya en cercle : les communes qu'elle cite, celles dont le centre est dans le cercle et celle dont
          le centre est le plus proche du centre de la zone (la zone est au moins dans celle-là).

        Une commune d'une autre wilaya, ou citée sous un nom qui n'est pas celui d'une commune en service, n'est jamais
        ajoutée."""
        if zone.id not in self._communes_zone:
            self._communes_zone[zone.id] = self._calculer_communes(zone)
        return self._communes_zone[zone.id]

    def _calculer_communes(self, zone: ZoneRisque) -> set[int]:
        territoire = zone.territoire
        noms = {_nom(n) for n in zone.communes or []}
        if territoire.type == "commune":
            if territoire.parent_id is None:
                return set()
            communes = self._communes_de_la_wilaya(territoire.parent_id)
            return {c.id for c in communes if _nom(c.nom) in noms} - {territoire.id}
        if territoire.type != "wilaya":
            return set()
        communes = self._communes_de_la_wilaya(territoire.id)
        if not _a_une_emprise(zone):
            return {c.id for c in communes}
        ids = {c.id for c in communes if _nom(c.nom) in noms}
        situees = [c for c in communes if c.latitude is not None and c.longitude is not None]
        ecarts = {c.id: distance_km(zone.latitude, zone.longitude, c.latitude, c.longitude) * 1000 for c in situees}
        ids |= {cid for cid, ecart in ecarts.items() if ecart <= zone.rayon_m}
        if ecarts:
            ids.add(min(ecarts, key=ecarts.get))
        return ids

    def _communes_couvertes(self, zone: ZoneRisque) -> set[int]:
        """Territoire de la zone, ce qu'il contient et communes concernées : là où une zone sans emprise s'étend."""
        return self._descendants_de(zone.territoire) | self.communes_de_la_zone(zone)

    def territoires_prevenus(self, zone: ZoneRisque) -> set[int]:
        """Territoires dont les modules sont prévenus d'un changement d'état : celui de la zone, sa wilaya et les
        communes concernées (`communes_de_la_zone`)."""
        return self._territoire_et_wilaya(zone.territoire) | self.communes_de_la_zone(zone)

    def visibles(self, user: User) -> set[int]:
        """Signalements que le compte voit déjà ailleurs : ceux qui lui ont été routés, ou routés à la Protection civile
        dans son territoire (même règle que `SignalementService` pour le PCO ; le PCF, qui n'a pas d'écran des alertes,
        est limité de la même façon à son territoire)."""
        if user.id not in self._visibles:
            if self.secours is None:
                self._visibles[user.id] = set()
            else:
                self._visibles[user.id] = SignalementRepository(self.db).visible_ids(
                    user.id, self.secours.id, self._couverts_par(user)
                )
        return self._visibles[user.id]

    # ------------------------------------------------------------------ droits

    def _de_la_protection_civile(self, user: User) -> bool:
        return self.secours is not None and user.module_id == self.secours.id

    def _concerne(self, user: User, zone: ZoneRisque) -> bool:
        """Le territoire du compte concerne la zone : celui de la zone, ce qu'il contient, ce qui le contient, ou une
        commune concernée par la zone (`communes_de_la_zone`) couverte par le compte."""
        if zone.territoire_id in self._concernes_par(user):
            return True
        return bool(self.communes_de_la_zone(zone) & self._couverts_par(user))

    def peut_lire(self, user: User, zone: ZoneRisque) -> bool:
        """Comptes des modules et autorités dont le territoire concerne la zone."""
        if user.role_code not in ROLES_MODULE and user.role_code not in AUTORITES:
            return False
        return self._concerne(user, zone)

    def peut_modifier(self, user: User, zone: ZoneRisque) -> bool:
        """Le PCO de la Protection civile dont le territoire couvre celui de la zone, sur une zone en service."""
        return (
            zone.actif
            and user.role_code == RoleCode.RESPONSABLE_MODULE
            and self._de_la_protection_civile(user)
            and zone.territoire_id in self._couverts_par(user)
        )

    def peut_interdire(self, user: User, zone: ZoneRisque) -> bool:
        """Le PCO du module 2 dont le territoire couvre celui de la zone : il ferme l'accès (zone « interdite ») et le
        rouvre. Le module 2 d'une commune seulement citée par la zone ferme l'accès chez lui par sa charge."""
        return (
            zone.actif
            and user.role_code == RoleCode.RESPONSABLE_MODULE
            and self.securite is not None
            and user.module_id == self.securite.id
            and zone.territoire_id in self._couverts_par(user)
        )

    def etat_charges(self, zone: ZoneRisque) -> tuple[bool, bool]:
        """(interdiction demandée au module 2 et pas encore posée, levée demandée par la Protection civile)."""
        from app.modules.risques.models import CHARGES_OUVERTES, ChargeInterdiction

        rows = list(self.db.execute(
            select(ChargeInterdiction.etat, ChargeInterdiction.levee_demandee_le).where(
                ChargeInterdiction.zone_id == zone.id, ChargeInterdiction.etat.in_(CHARGES_OUVERTES))
        ))
        demandee = bool(rows) and zone.etat_surveillance != ETAT_INTERDITE
        levee = zone.etat_surveillance == ETAT_INTERDITE and any(r[1] is not None for r in rows)
        return demandee, levee

    def _module_de_terrain(self, user: User) -> bool:
        """Protection civile (module 1) ou sécurité et ordre public (module 2) : les modules qui envoient des agents
        surveiller ou boucler une zone."""
        return user.module_id is not None and user.module_id in {
            m.id for m in (self.secours, self.securite) if m is not None
        }

    def _sur_la_zone(self, user: User, zone: ZoneRisque) -> bool:
        """La zone est dans le territoire du compte (ou en dessous), ou sa commune est concernée par la zone : un PCO de
        commune n'agit pas sur une zone de wilaya qui ne touche pas sa commune."""
        return zone.territoire_id in self._couverts_par(user) or (
            user.territoire_id is not None and user.territoire_id in self.communes_de_la_zone(zone)
        )

    def peut_envoyer_agents(self, user: User, zone: ZoneRisque) -> bool:
        """PCO de la Protection civile ou du module 2 dont le territoire porte la zone, sur une zone en service
        surveillée ou interdite."""
        return (
            zone.actif
            and zone.etat_surveillance in ETATS_ACTIFS
            and user.role_code == RoleCode.RESPONSABLE_MODULE
            and self._module_de_terrain(user)
            and self._sur_la_zone(user, zone)
        )

    def peut_suivre_missions(self, user: User, zone: ZoneRisque) -> bool:
        """PCO et PCF de la Protection civile et du module 2 dont le territoire concerne la zone (chacun ne voit que les
        missions de son module, voir `missions.py`)."""
        return (
            user.role_code in {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
            and self._module_de_terrain(user)
            and self._concerne(user, zone)
        )

    def peut_voir_signalements(self, user: User, zone: ZoneRisque) -> bool:
        """PCO et PCF de la Protection civile dont le territoire concerne la zone (chacun n'y voit que les signalements
        qu'il voit déjà ailleurs, voir `signalements`)."""
        return (
            user.role_code in {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
            and self._de_la_protection_civile(user)
            and self._concerne(user, zone)
        )

    def zone_lisible(self, zone_id: int, user: User) -> ZoneRisque:
        """La zone (404 hors de la wilaya ou retirée), puis 403 si le compte ne lit pas sa surveillance."""
        zone = self.zones.get_for(zone_id, user)
        if not zone.actif:
            # Le secrétaire général voit ses zones retirées ; leur surveillance n'a plus cours.
            raise PermissionDeniedError("Cette zone est retirée : elle n'est plus surveillée.")
        if not self.peut_lire(user, zone):
            raise PermissionDeniedError(
                "La surveillance des zones se lit par les modules et les autorités du territoire de la zone."
            )
        return zone

    # ------------------------------------------------------------------ lecture

    def liste(self, user: User, etat: str | None = None, territoire_id: int | None = None) -> list[ZoneRisque]:
        """Zones en service que le compte lit, d'un état donné (par défaut : surveillées et interdites)."""
        if user.role_code not in ROLES_MODULE and user.role_code not in AUTORITES:
            raise PermissionDeniedError(
                "La surveillance des zones se lit par les modules et les autorités du territoire de la zone."
            )
        if etat is not None and etat not in ETATS_SURVEILLANCE:
            raise BusinessRuleError("État inconnu : normale, surveillee ou interdite.")
        etats = {etat} if etat else ETATS_ACTIFS
        stmt = select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.etat_surveillance.in_(etats))
        if territoire_id:
            stmt = stmt.where(ZoneRisque.territoire_id == territoire_id)
        # Même règle que le détail (`peut_lire`) : une zone d'une autre commune qui cite la sienne est comprise.
        zones = [z for z in self.db.scalars(stmt) if self._concerne(user, z)]
        ordre = {ETAT_INTERDITE: 0, ETAT_SURVEILLEE: 1, ETAT_NORMALE: 2}
        return sorted(zones, key=lambda z: (ordre.get(z.etat_surveillance, 3), z.territoire.nom, z.libelle))

    def historique(self, zone: ZoneRisque) -> list[ChangementEtatZone]:
        return list(self.db.scalars(
            select(ChangementEtatZone).where(ChangementEtatZone.zone_id == zone.id)
            .order_by(ChangementEtatZone.id.desc())
        ))

    def _candidats(self, zone: ZoneRisque):
        """Requête des signalements qui peuvent être dans la zone (filtre grossier, affiné par `contient`)."""
        stmt = select(Signalement)
        if _a_une_emprise(zone):
            dlat = zone.rayon_m / METRES_PAR_DEGRE
            dlng = zone.rayon_m / (METRES_PAR_DEGRE * max(math.cos(math.radians(zone.latitude)), 0.01))
            return stmt.where(
                Signalement.latitude.between(zone.latitude - dlat, zone.latitude + dlat),
                Signalement.longitude.between(zone.longitude - dlng, zone.longitude + dlng),
            )
        return stmt.where(Signalement.commune_id.in_(self._communes_couvertes(zone)))

    def contient(self, zone: ZoneRisque, signalement: Signalement) -> bool:
        """Zone en cercle : position à moins du rayon. Zone sans emprise : commune comprise dans son territoire ou
        concernée par elle (`communes_de_la_zone`)."""
        if _a_une_emprise(zone):
            distance = distance_m(zone, signalement)
            return distance is not None and distance <= zone.rayon_m
        return signalement.commune_id is not None and signalement.commune_id in self._communes_couvertes(zone)

    def signalements(self, zone: ZoneRisque, user: User, statut: str | None = None) -> list[Signalement]:
        """Signalements reçus dans la zone, du plus récent au plus ancien, parmi ceux que le compte voit déjà
        (`visibles`), que la zone soit dans son territoire ou non : un cercle qui déborde sur une autre commune ne
        montre pas ses alertes."""
        visibles = self.visibles(user)
        if not visibles:
            return []
        # Relecture des lots 0-1 (choix de l'application) : une zone du référentiel est réelle (carte publique, citoyens
        # prévenus) ; les signalements d'exercice ne comptent ni dans sa liste ni dans ses nombres, pour qu'une alerte
        # simulée ne fasse jamais passer une vraie zone « en alerte ».
        # Regroupement (25/12) : un signalement réuni avec d'autres se voit par la carte de son principal ; chacun compte
        # à SA position.
        stmt = self._candidats(zone).where(
            func.coalesce(Signalement.principal_id, Signalement.id).in_(visibles), Signalement.exercice.is_not(True))
        if statut:
            stmt = stmt.where(Signalement.statut == statut)
        rows = self.db.scalars(stmt.order_by(Signalement.cree_le.desc(), Signalement.id.desc()))
        return [s for s in rows if self.contient(zone, s)]

    def signalements_pour(
        self, zone_id: int, user: User, statut: str | None = None, limit: int = 100, offset: int = 0
    ) -> tuple[ZoneRisque, list[Signalement], int]:
        zone = self.zone_lisible(zone_id, user)
        if not self.peut_voir_signalements(user, zone):
            raise PermissionDeniedError("Les signalements d'une zone se lisent par la Protection civile seule.")
        if statut is not None and statut not in {s.value for s in Statut}:
            raise BusinessRuleError("Statut de signalement inconnu.")
        rows = self.signalements(zone, user, statut)
        limit = max(1, min(limit, LIMITE_MAX))
        return zone, rows[max(offset, 0): max(offset, 0) + limit], len(rows)

    # ------------------------------------------------------------------ changement d'état

    def changer_etat(
        self, zone_id: int, user: User, etat: str, motif_code: str, precision: str | None, etat_actuel: str,
        mesures: list[str] | None = None, mesures_precision: str | None = None, fermeture_reelle: bool = False,
    ) -> ZoneRisque:
        """`motif_code` : motif prédéfini permis pour le nouvel état ; `precision` : précision dictée (obligatoire pour
        « autre »). `etat_actuel` : l'état que l'écran affichait, obligatoire (409 s'il a changé entre-temps) : un écran
        périmé ne lève pas une interdiction posée par un autre PCO sans l'avoir vue.

        Protection civile : normale ↔ surveillée seulement (elle demande l'interdiction et sa levée au module 2).
        Module 2 : pose « interdite » (avec ses mesures, `mesures`) et la lève (vers surveillée ou normale)."""
        zone = self.zones.get_for(zone_id, user)
        pc = self.peut_modifier(user, zone)
        m2 = self.peut_interdire(user, zone)
        if not pc and not m2:
            raise PermissionDeniedError(
                "Seul le PCO de la Protection civile (surveillance) ou du module 2 (interdiction d'accès) du territoire "
                "de la zone change son état."
            )
        if etat not in ETATS_SURVEILLANCE:
            raise BusinessRuleError("État inconnu : normale, surveillee ou interdite.")
        texte, detail = motif_etat(etat, motif_code, precision)
        if etat_actuel not in ETATS_SURVEILLANCE:
            raise BusinessRuleError("État affiché inconnu : normale, surveillee ou interdite.")
        ancien = zone.etat_surveillance or ETAT_NORMALE
        if etat_actuel != ancien:
            raise ConflictError(
                f"L'état de la zone a changé entre-temps : elle est « {ETATS_SURVEILLANCE.get(ancien, ancien)} ». "
                "Rechargez avant de décider."
            )
        if etat == ancien:
            raise ConflictError(f"La zone est déjà « {ETATS_SURVEILLANCE[etat]} ».")
        if etat == ETAT_INTERDITE:
            # Relecture des lots 0-1 : pendant un exercice, fermeture d'une vraie zone confirmée réelle (409 sinon).
            from app.modules.risques.exercice_zone import exiger_fermeture_reelle

            exiger_fermeture_reelle(self.db, zone, fermeture_reelle)
        if not m2:
            if etat == ETAT_INTERDITE:
                raise BusinessRuleError(
                    "La Protection civile ne ferme pas l'accès : elle demande l'interdiction au module 2 (« Demander "
                    "l'interdiction »), qui ferme l'accès avec ses mesures."
                )
            if ancien == ETAT_INTERDITE:
                raise PermissionDeniedError("Seul le module 2 lève l'interdiction : demandez-lui la levée.")
        if not pc and ETAT_INTERDITE not in {ancien, etat}:
            raise PermissionDeniedError(
                "Le module 2 ferme l'accès ou lève l'interdiction ; la surveillance revient à la Protection civile."
            )
        from app.modules.risques.interdiction import InterdictionService, valider_mesures

        codes, texte_mesures = valider_mesures(mesures, mesures_precision) if etat == ETAT_INTERDITE else ([], None)
        if etat == ETAT_INTERDITE:
            # Relecture L1 : le module 2 « en attente » sur un plan réel du territoire ne ferme pas l'accès de lui-même
            # (la levée reste toujours possible).
            from app.modules.plans.engagement import EngagementService

            EngagementService(self.db).exiger_engage(user.module_id, zone.territoire, zone.type_code)
        maintenant = datetime.now(UTC)
        interdiction = InterdictionService(self.db, self)
        with atomic(self.db):
            self.appliquer(zone, user, ancien, etat, texte, motif_code, detail, maintenant, interdiction)
            if etat == ETAT_INTERDITE:
                interdiction.prise_directe(zone, user, codes, texte_mesures, maintenant)
        self.db.refresh(zone)
        return zone

    def appliquer(
        self, zone: ZoneRisque, user: User, ancien: str, etat: str, texte: str, motif_code: str | None,
        detail: str | None, maintenant: datetime, interdiction=None, par: str | None = None,
    ) -> ChangementEtatZone:
        """Écrit le changement d'état dans la transaction en cours (droits déjà vérifiés) : état, historique,
        notifications, missions annulées, charges du module 2 et citoyens prévenus (`interdiction.py`)."""
        if interdiction is None:
            from app.modules.risques.interdiction import InterdictionService

            interdiction = InterdictionService(self.db, self)
        with atomic(self.db):
            # Mise à jour conditionnelle : deux PCO qui décident en même temps ne s'écrasent pas (le second reçoit 409).
            fait = self.db.execute(
                update(ZoneRisque)
                # Même territoire qu'au contrôle des droits : une zone déplacée entre-temps n'est pas changée.
                .where(ZoneRisque.id == zone.id, ZoneRisque.actif.is_(True), ZoneRisque.etat_surveillance == ancien,
                       ZoneRisque.territoire_id == zone.territoire_id)
                .values(
                    etat_surveillance=etat, etat_motif=texte, etat_modifie_le=maintenant, etat_modifie_par_id=user.id,
                    etat_motif_code=motif_code, etat_precision=detail,
                    # La date de la zone reste celle de sa dernière modification par le secrétaire général.
                    modifie_le=ZoneRisque.modifie_le,
                )
                .execution_options(synchronize_session=False)
            ).rowcount
            if not fait:
                raise ConflictError("La zone vient d'être changée par un autre compte (état, territoire ou retrait) : rechargez.")
            changement = ChangementEtatZone(
                zone_id=zone.id, ancien_etat=ancien, nouvel_etat=etat, motif=texte, auteur_id=user.id, cree_le=maintenant,
                motif_code=motif_code, precision=detail,
            )
            self.db.add(changement)
            self.db.flush()
            destinataires = self._destinataires_changement(zone, ancien, etat, user)
            # Les PCO du module 2 chargés de l'interdiction (ou dont la charge est levée) reçoivent la notification
            # propre à la charge, pas celle-ci en double.
            charges = {u.id for u in interdiction.pco_prevenus(zone, ancien, etat)}
            destinataires = [u for u in destinataires if u.id not in charges]
            territoire = zone.territoire
            # L6 : `par` donné par l'appelant (bulletin de la cellule de veille de la wilaya).
            par = par or ("le module 2 (sécurité et ordre public)" if ETAT_INTERDITE in {ancien, etat} else "la Protection civile")
            notifier(
                self.db, destinataires, Evenement.ZONE_ETAT_CHANGE,
                f"Zone « {zone.libelle} » ({territoire.nom}) : {ETATS_SURVEILLANCE[ancien].lower()} → "
                f"{ETATS_SURVEILLANCE[etat].lower()}, décidé par {par}. Motif : {_extrait(texte)}",
                "zone_risque", zone.id,
            )
            if ETAT_INTERDITE in {ancien, etat}:
                self._prevenir_autorites(zone, etat, texte, par, {user.id} | charges | {u.id for u in destinataires})
            journaliser(
                self.db, user, "ZONE_ETAT_MODIFIE", "zone_risque", zone.id,
                libelle=zone.libelle, ancien=ancien, nouveau=etat, motif=texte, motif_code=motif_code,
                destinataires=sorted({u.id for u in destinataires}),
            )
            self._annuler_missions(zone, etat, user, maintenant)
            interdiction.apres_changement(zone, ancien, etat, user, changement.id, maintenant)
        self.db.refresh(zone)
        return changement

    def _annuler_missions(self, zone: ZoneRisque, etat: str, auteur: User, maintenant: datetime) -> list[MissionZone]:
        """Les missions encore ouvertes qui ne conviennent plus au nouvel état sont annulées, leurs agents prévenus :
        toutes quand la zone revient à l'état normal ; « Interdire l'accès » quand une zone interdite redevient
        seulement surveillée."""
        ouvertes = [
            m for m in self.db.scalars(
                select(MissionZone).where(MissionZone.zone_id == zone.id, MissionZone.etat.in_(ETATS_MISSION_OUVERTS))
                .execution_options(populate_existing=True)
            )
            if etat not in MISSIONS_ZONE.get(m.code, ("", frozenset()))[1]
        ]
        raison = (
            "la zone est revenue à l'état normal" if etat == ETAT_NORMALE
            else f"la zone est maintenant « {ETATS_SURVEILLANCE[etat].lower()} »"
        )
        annulees = []
        table = MissionZone.__table__
        for mission in ouvertes:
            # UPDATE conditionnel : une mission terminée entre-temps par son agent reste « faite ».
            fait = self.db.execute(
                update(table).where(table.c.id == mission.id, table.c.etat.in_(ETATS_MISSION_OUVERTS))
                .values(etat=ETAT_MISSION_ANNULEE, etat_le=maintenant)
            ).rowcount
            self.db.refresh(mission, ["etat", "etat_le"])
            if not fait:
                continue
            annulees.append(mission)
            notifier(
                self.db, [mission.agent], Evenement.MISSION_ZONE_ANNULEE,
                f"Mission « {MISSIONS_ZONE.get(mission.code, (mission.code,))[0]} » sur la zone « {zone.libelle} » "
                f"annulée : {raison}.",
                "mission_zone", mission.id,
            )
        if annulees:
            self.db.flush()
            journaliser(
                self.db, auteur, "MISSIONS_ZONE_ANNULEES", "zone_risque", zone.id,
                missions=[m.id for m in annulees], agents=sorted({m.agent_id for m in annulees}),
            )
        return annulees

    def _comptes(self, roles: set[str], module: Module | None, territoires: set[int]) -> list[User]:
        if module is None or not territoires:
            return []
        return self.users.active(roles, {module.id}, territoires)

    def _destinataires_changement(self, zone: ZoneRisque, ancien: str, nouveau: str, auteur: User) -> list[User]:
        """PCO et PCF de la Protection civile des territoires prévenus (celui de la zone, sa wilaya et les communes
        concernées) ; ceux du module 2 si l'interdiction commence ou finit. Sans l'auteur, chacun une seule fois (les
        autorités : `_prevenir_autorites`)."""
        territoires = self.territoires_prevenus(zone)
        pco_pcf = {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
        dest = self._comptes(pco_pcf, self.secours, territoires)
        if ETAT_INTERDITE in {ancien, nouveau}:
            dest += self._comptes(pco_pcf, self.securite, territoires)
        vus: set[int] = set()
        uniques = []
        for u in dest:
            if u.id != auteur.id and u.id not in vus:
                vus.add(u.id)
                uniques.append(u)
        return uniques

    def _prevenir_autorites(self, zone: ZoneRisque, etat: str, texte: str, par: str, deja: set[int]) -> None:
        """Accès fermé ou rouvert : autorités (et représentants en cours) des plans réels déclenchés qui couvrent la
        zone, avec le lien vers leur plan ; puis celles du territoire de la zone et des communes concernées, avec le lien
        vers la zone. Un seul avis par personne, jamais à l'auteur ni à qui est déjà prévenu ; aucune autre wilaya,
        aucune commune hors de la zone. Un exercice ne ferme pas de zone : seuls les plans réels comptent."""
        from app.modules.plans.destinataires import autorites_crise
        from app.modules.plans.repository import PlanRepository

        territoires = {zone.territoire_id} | self.communes_de_la_zone(zone)
        envois: dict[int, tuple[User, int | None]] = {}
        for plan in PlanRepository(self.db).actives(exercice=False):
            if self.territoires.descendant_ids(plan.territoire) & territoires:
                for u in autorites_crise(self.db, plan.territoire):
                    envois.setdefault(u.id, (u, plan.id))
        for territoire in self.db.scalars(select(Territoire).where(Territoire.id.in_(territoires)).order_by(Territoire.id)):
            for u in autorites_crise(self.db, territoire):
                envois.setdefault(u.id, (u, None))
        if etat == ETAT_INTERDITE:
            message = f"Accès fermé : zone « {zone.libelle} » ({zone.territoire.nom}), par {par}. Motif : {_extrait(texte)}"
        else:
            message = f"Accès rouvert : zone « {zone.libelle} » ({zone.territoire.nom}), par {par}. Motif : {_extrait(texte)}"
        par_plan: dict[int | None, list[User]] = {}
        for u, plan_id in envois.values():
            if u.id not in deja:
                par_plan.setdefault(plan_id, []).append(u)
        for plan_id, comptes in par_plan.items():
            if plan_id is not None:
                notifier(self.db, comptes, Evenement.ZONE_ETAT_CHANGE, message, "plan", plan_id)
                continue
            # Le représentant (SG) n'a pas l'écran des zones : sans plan, son avis est sans lien.
            for lecteur in (True, False):
                groupe = [u for u in comptes if self.peut_lire(u, zone) is lecteur]
                notifier(self.db, groupe, Evenement.ZONE_ETAT_CHANGE, message, "zone_risque" if lecteur else None,
                         zone.id if lecteur else None)


def alerter_si_zone_surveillee(db: Session, signalement: Signalement) -> list[ZoneRisque]:
    """Alerte confirmée (appelée par `SignalementService.confirmer`, dans sa transaction) : si elle tombe dans une zone
    surveillée ou interdite, le PCO de la Protection civile est prévenu. Destinataires : les PCO de la Protection civile
    de la commune de l'alerte et de sa wilaya, et celui qui l'a confirmée, à condition qu'ils voient cette alerte
    (`visibles`) ; chacun n'apprend que les zones dont il lit la surveillance. Une seule notification par compte, qui
    cite ses zones."""
    if signalement.statut not in STATUTS_CONFIRMES:
        return []
    service = SurveillanceZoneService(db)
    if service.secours is None:
        return []
    candidates = db.scalars(
        select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.etat_surveillance.in_(ETATS_ACTIFS))
    )
    # Regroupement (25/12) : un seul des signalements réunis dans la zone suffit (le premier a pu être vu de loin).
    reunis = [signalement, *db.scalars(select(Signalement).where(Signalement.principal_id == signalement.id))]
    zones = sorted((z for z in candidates if any(service.contient(z, s) for s in reunis)),
                   key=lambda z: (z.etat_surveillance != ETAT_INTERDITE, z.libelle))
    if not zones:
        return []
    candidats: list[User] = []
    commune = db.get(Territoire, signalement.commune_id) if signalement.commune_id is not None else None
    if commune is not None:
        candidats = service._comptes(
            {RoleCode.RESPONSABLE_MODULE}, service.secours, service._territoire_et_wilaya(commune)
        )
    decideur = db.get(User, signalement.decide_par_id) if signalement.decide_par_id is not None else None
    if decideur is not None and decideur.role_code == RoleCode.RESPONSABLE_MODULE and decideur.module_id == service.secours.id:
        candidats.append(decideur)
    # Par compte : seulement s'il voit l'alerte, et seulement les zones dont il lit la surveillance.
    par_zones: dict[tuple[int, ...], list[User]] = {}
    vus: set[int] = set()
    for user in candidats:
        if user.id in vus or not user.actif or signalement.id not in service.visibles(user):
            continue
        vus.add(user.id)
        siennes = tuple(z.id for z in zones if service.peut_lire(user, z))
        if siennes:
            par_zones.setdefault(siennes, []).append(user)
    libelle = CATEGORIES.get(signalement.categorie, signalement.categorie)
    par_id = {z.id: z for z in zones}
    for ids, dest in par_zones.items():
        siennes = [par_id[i] for i in ids]
        noms = ", ".join(f"« {z.libelle} » ({z.territoire.nom}, {ETATS_SURVEILLANCE[z.etat_surveillance].lower()})"
                         for z in siennes)
        pluriel = "les zones" if len(siennes) > 1 else "la zone"
        notifier(
            db, dest, Evenement.ALERTE_DANS_ZONE,
            f"Alerte {signalement.reference} confirmée ({libelle.lower()} à {signalement.commune}) dans {pluriel} {noms}.",
            "signalement", signalement.id,
        )
    journaliser(
        db, None, "ALERTE_DANS_ZONE", "signalement", signalement.id,
        zones=[z.id for z in zones], etats=[z.etat_surveillance for z in zones],
        destinataires=sorted(u.id for dest in par_zones.values() for u in dest),
    )
    return zones
