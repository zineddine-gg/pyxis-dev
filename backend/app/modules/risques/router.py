"""Routes des zones à risque : lecture pour tous les comptes, gestion par le secrétaire général.

OC-12 C3 (D29) : surveillance des zones par la Protection civile (état, historique, signalements reçus dans la zone),
sous le même chemin ; les droits fins sont vérifiés par `SurveillanceZoneService`. Missions de surveillance confiées
aux agents (`MissionZoneService`) : envoi et suivi sous la zone, « Mes tâches » de l'agent sous `/api/agents/moi`.

OC-12 C4 (D30) : zones interdites confiées au module 2 (`InterdictionService`) sous `/api/zones-risque/interdictions`,
et carte publique des zones interdites, sans compte et sans donnée personnelle, sous `/api/public/zones-interdites`.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.organismes.models import TypeCatastrophe
from app.modules.risques.commune import risques_de_la_commune
from app.modules.risques.exercice_zone import exercice_en_cours_sur_zone
from app.modules.risques.interdiction import InterdictionService, zones_publiques
from app.modules.risques.missions import LIMITE_MISSIONS, MissionZoneService, libelle_mission
from app.modules.risques.models import (
    AGENTS_PAR_ENVOI_MAX,
    COMPTE_RENDU_MISSION_MAX,
    CONSIGNE_MISSION_MAX,
    CONSTATS_MISSION_ZONE,
    ETATS_CHARGE,
    ETATS_SURVEILLANCE,
    LIBELLE_CHARGE,
    MESURES_INTERDICTION,
    MISSIONS_ZONE,
    MOTIFS_ETAT_ZONE,
    NIVEAUX_RISQUE,
    PRECISION_CHARGE_MAX,
    PRECISION_ETAT_MAX,
    ChangementEtatZone,
    ChargeInterdiction,
    MissionZone,
    ZoneRisque,
)
from app.modules.risques.service import ZoneRisqueService
from app.modules.risques.surveillance import LIMITE_MAX, STATUTS_CONFIRMES, SurveillanceZoneService, distance_m
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import CATEGORIES

router = APIRouter(prefix="/api/zones-risque", tags=["Zones à risque"])

missions_router = APIRouter(tags=["Missions de surveillance des zones"])

# OC-12 C4 (D30) : carte publique des zones interdites (sans compte).
public_router = APIRouter(prefix="/api/public", tags=["Information de la population"])

_lecture = require_permission(Perm.ZONE_RISQUE_LIRE)
_agent = require_permission(Perm.AGENT_TACHES)
_gestion = require_permission(Perm.ZONE_RISQUE_GERER)


class Source(BaseModel):
    titre: str = Field(default="", max_length=300)
    url: str = Field(default="", max_length=600)


class ZoneOut(BaseModel):
    id: int
    territoire_id: int
    territoire: str
    territoire_type: str
    type_code: str
    type_libelle: str
    niveau: str
    niveau_libelle: str
    libelle: str
    description: str
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    communes: list[str]
    sources: list[Source]
    reference: bool
    actif: bool
    motif_retrait: str | None
    cree_par: str | None
    modifie_le: datetime
    peut_gerer: bool
    # OC-12 C3 (D29) : état de surveillance, donné seulement aux comptes qui le lisent (modules et autorités du
    # territoire) ; None pour les autres.
    etat_surveillance: str | None = None

    @classmethod
    def of(cls, z: ZoneRisque, user: User, service: ZoneRisqueService, types: dict[str, str],
           surveillance: SurveillanceZoneService | None = None) -> "ZoneOut":
        return cls(
            id=z.id, territoire_id=z.territoire_id, territoire=z.territoire.nom, territoire_type=z.territoire.type,
            type_code=z.type_code, type_libelle=types.get(z.type_code, z.type_code), niveau=z.niveau,
            niveau_libelle=NIVEAUX_RISQUE.get(z.niveau, z.niveau), libelle=z.libelle, description=z.description,
            latitude=z.latitude, longitude=z.longitude, rayon_m=z.rayon_m, communes=list(z.communes or []),
            sources=[Source(**s) for s in z.sources or []], reference=z.reference, actif=z.actif,
            motif_retrait=z.motif_retrait, cree_par=z.cree_par.nom_complet if z.cree_par else None,
            modifie_le=z.modifie_le, peut_gerer=z.actif and service.peut_gerer(user, z),
            etat_surveillance=z.etat_surveillance if surveillance is not None and surveillance.peut_lire(user, z) else None,
        )


class ZoneIn(BaseModel):
    territoire_id: int
    type_code: str = Field(max_length=4)
    niveau: str = Field(max_length=8)
    libelle: str = Field(max_length=200)
    description: str = Field(max_length=2000)
    latitude: float | None = None
    longitude: float | None = None
    rayon_m: int | None = None
    communes: list[str] = Field(default_factory=list, max_length=30)
    sources: list[Source] = Field(default_factory=list, max_length=10)


class ZonePatch(BaseModel):
    territoire_id: int | None = None
    type_code: str | None = Field(default=None, max_length=4)
    niveau: str | None = Field(default=None, max_length=8)
    libelle: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    latitude: float | None = None
    longitude: float | None = None
    rayon_m: int | None = None
    communes: list[str] | None = Field(default=None, max_length=30)
    sources: list[Source] | None = Field(default=None, max_length=10)


class RetraitIn(BaseModel):
    motif: str | None = Field(default=None, max_length=1000)


class TerritoireGere(BaseModel):
    id: int
    nom: str
    type: str
    latitude: float | None
    longitude: float | None


def _out(zones: list[ZoneRisque], user: User, service: ZoneRisqueService) -> list[ZoneOut]:
    types = service.types()
    surveillance = SurveillanceZoneService(service.db)
    return [ZoneOut.of(z, user, service, types, surveillance) for z in zones]


# ---------------------------------------------------------------------- surveillance (OC-12 C3, D29)

EtatSurveillance = Literal["normale", "surveillee", "interdite"]
MotifEtatCode = Literal[tuple(MOTIFS_ETAT_ZONE)]  # type: ignore[valid-type]
MissionCode = Literal[tuple(MISSIONS_ZONE)]  # type: ignore[valid-type]
ConstatCode = Literal[tuple(CONSTATS_MISSION_ZONE)]  # type: ignore[valid-type]


class EtatIn(BaseModel):
    """Nouvel état, motif prédéfini permis pour cet état (`MOTIFS_ETAT_ZONE`) et précision dictée (obligatoire pour
    « autre », 1 000 caractères au plus) ; `etat_actuel` obligatoire : l'état que l'écran affichait (409 s'il a changé
    entre-temps). Sans lui, un écran périmé lèverait une interdiction posée entre-temps par un autre PCO sans l'avoir
    jamais vue."""

    etat: EtatSurveillance
    motif_code: MotifEtatCode
    precision: str = Field(default="", max_length=PRECISION_ETAT_MAX)
    etat_actuel: EtatSurveillance
    # Module 2 qui ferme l'accès de lui-même (état « interdite ») : ses mesures, obligatoires.
    mesures: list[str] = Field(default_factory=list, max_length=12)
    mesures_precision: str = Field(default="", max_length=PRECISION_CHARGE_MAX)
    # Relecture des lots 0-1 : pendant un exercice, fermeture (« interdite ») confirmée réelle.
    fermeture_reelle: bool = False


class DemandeInterdictionIn(BaseModel):
    """La Protection civile demande l'interdiction d'accès d'une zone surveillée (motif d'interdiction prédéfini)."""

    motif_code: MotifEtatCode
    precision: str = Field(default="", max_length=PRECISION_ETAT_MAX)
    etat_actuel: EtatSurveillance
    # Relecture des lots 0-1 : pendant un exercice, demande confirmée réelle.
    fermeture_reelle: bool = False


class DemandeLeveeIn(BaseModel):
    """La Protection civile demande au module 2 de lever l'interdiction (motif d'une zone rouverte)."""

    motif_code: MotifEtatCode
    precision: str = Field(default="", max_length=PRECISION_ETAT_MAX)


class ChangementEtatOut(BaseModel):
    id: int
    ancien_etat: str
    ancien_libelle: str
    nouvel_etat: str
    nouvel_libelle: str
    motif: str
    # Motif prédéfini et précision dictée (vides pour un changement d'avant les motifs prédéfinis : `motif` seul).
    motif_code: str | None
    precision: str | None
    auteur: str
    cree_le: datetime

    @classmethod
    def of(cls, c: ChangementEtatZone) -> "ChangementEtatOut":
        return cls(
            id=c.id, ancien_etat=c.ancien_etat, ancien_libelle=ETATS_SURVEILLANCE.get(c.ancien_etat, c.ancien_etat),
            nouvel_etat=c.nouvel_etat, nouvel_libelle=ETATS_SURVEILLANCE.get(c.nouvel_etat, c.nouvel_etat),
            motif=c.motif, motif_code=c.motif_code, precision=c.precision, auteur=c.auteur.nom_complet,
            cree_le=c.cree_le,
        )


class SurveillanceOut(BaseModel):
    """État de surveillance d'une zone, avec son emprise (la carte de D30 s'en servira)."""

    zone_id: int
    libelle: str
    territoire_id: int
    territoire: str
    territoire_type: str
    type_code: str
    type_libelle: str
    niveau: str
    niveau_libelle: str
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    # Centre du territoire de la zone (carte d'une zone sans emprise : toute la commune ou toute la wilaya).
    territoire_latitude: float | None
    territoire_longitude: float | None
    etat: str
    etat_libelle: str
    motif: str | None
    motif_code: str | None
    precision: str | None
    modifie_le: datetime | None
    modifie_par: str | None
    peut_modifier: bool
    peut_voir_signalements: bool
    # Missions de surveillance : envoyer des agents (PCO des modules 1 et 2 du territoire, zone surveillée ou
    # interdite) ; suivre les missions de son module (PCO et PCF des modules 1 et 2).
    peut_envoyer_agents: bool
    peut_suivre_missions: bool
    # D30 revu (test du 06/12) : la Protection civile demande l'interdiction et la levée ; le module 2 ferme et lève.
    peut_interdire: bool
    interdiction_demandee: bool
    levee_demandee: bool
    # Relecture des lots 0-1 : un exercice est en cours sur un territoire qui recoupe celui de la zone (l'écran demande
    # alors de confirmer qu'une fermeture est réelle).
    exercice_en_cours: bool = False

    @classmethod
    def champs(cls, z: ZoneRisque, user: User, surveillance: SurveillanceZoneService, types: dict[str, str]) -> dict:
        demandee, levee = surveillance.etat_charges(z)
        return dict(
            zone_id=z.id, libelle=z.libelle, territoire_id=z.territoire_id, territoire=z.territoire.nom,
            territoire_type=z.territoire.type, type_code=z.type_code, type_libelle=types.get(z.type_code, z.type_code),
            niveau=z.niveau, niveau_libelle=NIVEAUX_RISQUE.get(z.niveau, z.niveau), latitude=z.latitude,
            longitude=z.longitude, rayon_m=z.rayon_m, territoire_latitude=z.territoire.latitude,
            territoire_longitude=z.territoire.longitude, etat=z.etat_surveillance,
            etat_libelle=ETATS_SURVEILLANCE.get(z.etat_surveillance, z.etat_surveillance), motif=z.etat_motif,
            motif_code=z.etat_motif_code, precision=z.etat_precision,
            modifie_le=z.etat_modifie_le, modifie_par=z.etat_modifie_par.nom_complet if z.etat_modifie_par else None,
            peut_modifier=surveillance.peut_modifier(user, z), peut_voir_signalements=surveillance.peut_voir_signalements(user, z),
            peut_envoyer_agents=surveillance.peut_envoyer_agents(user, z),
            peut_suivre_missions=surveillance.peut_suivre_missions(user, z),
            peut_interdire=surveillance.peut_interdire(user, z),
            interdiction_demandee=demandee, levee_demandee=levee,
            exercice_en_cours=exercice_en_cours_sur_zone(surveillance.db, z),
        )

    @classmethod
    def of(cls, z: ZoneRisque, user: User, surveillance: SurveillanceZoneService, types: dict[str, str]) -> "SurveillanceOut":
        return cls(**cls.champs(z, user, surveillance, types))


class SurveillanceDetailOut(SurveillanceOut):
    """Détail : historique des changements (du plus récent au plus ancien) et, pour la Protection civile seule, le
    nombre de signalements reçus dans la zone (None pour les autres comptes)."""

    historique: list[ChangementEtatOut]
    signalements: int | None
    signalements_confirmes: int | None


class SignalementZoneOut(BaseModel):
    """Un signalement reçu dans la zone, sans rien du citoyen (ni nom, ni description, ni photo, ni adresse, ni
    position) : la distance au centre suffit à le situer dans une zone en cercle."""

    id: int
    reference: str
    categorie: str
    type_libelle: str
    type_code: str | None
    statut: str
    gravite: int | None
    commune: str
    cree_le: datetime
    decide_le: datetime | None
    distance_m: int | None

    @classmethod
    def of(cls, s: Signalement, z: ZoneRisque) -> "SignalementZoneOut":
        return cls(
            id=s.id, reference=s.reference, categorie=s.categorie, type_libelle=CATEGORIES.get(s.categorie, s.categorie),
            type_code=s.type_code, statut=s.statut, gravite=s.gravite, commune=s.commune, cree_le=s.cree_le,
            decide_le=s.decide_le, distance_m=distance_m(z, s),
        )


class SignalementsZoneOut(BaseModel):
    zone_id: int
    total: int
    items: list[SignalementZoneOut]


class PersonneOut(BaseModel):
    id: int
    nom_complet: str
    telephone: str | None


class MissionZoneOut(BaseModel):
    """Une mission de surveillance confiée à un agent, avec la zone (et son emprise, pour la carte de l'agent)."""

    id: int
    code: str
    libelle: str
    consigne: str | None
    etat: str
    cree_le: datetime
    etat_le: datetime | None
    constat: str | None
    compte_rendu: str | None
    compte_rendu_le: datetime | None
    agent: PersonneOut
    emetteur: PersonneOut
    zone_id: int
    zone_libelle: str
    zone_territoire: str
    zone_territoire_type: str
    zone_type_code: str
    zone_etat: str
    zone_actif: bool
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    territoire_latitude: float | None
    territoire_longitude: float | None

    @classmethod
    def of(cls, m: MissionZone) -> "MissionZoneOut":
        z = m.zone
        return cls(
            id=m.id, code=m.code, libelle=libelle_mission(m.code), consigne=m.consigne, etat=m.etat, cree_le=m.cree_le,
            etat_le=m.etat_le, constat=m.constat, compte_rendu=m.compte_rendu, compte_rendu_le=m.compte_rendu_le,
            agent=PersonneOut(id=m.agent.id, nom_complet=m.agent.nom_complet, telephone=m.agent.telephone),
            emetteur=PersonneOut(id=m.emetteur.id, nom_complet=m.emetteur.nom_complet, telephone=m.emetteur.telephone),
            zone_id=z.id, zone_libelle=z.libelle, zone_territoire=z.territoire.nom, zone_territoire_type=z.territoire.type,
            zone_type_code=z.type_code, zone_etat=z.etat_surveillance, zone_actif=z.actif, latitude=z.latitude,
            longitude=z.longitude, rayon_m=z.rayon_m, territoire_latitude=z.territoire.latitude,
            territoire_longitude=z.territoire.longitude,
        )


class AgentMissionOut(BaseModel):
    """Agent du module et du territoire du PCO : disponible, et déjà en mission sur cette zone ou non."""

    id: int
    nom_complet: str
    telephone: str | None
    disponible: bool
    en_mission: bool


class MissionIn(BaseModel):
    code: MissionCode
    agents: list[int] = Field(min_length=1, max_length=AGENTS_PAR_ENVOI_MAX)
    consigne: str = Field(default="", max_length=CONSIGNE_MISSION_MAX)


class MissionMajIn(BaseModel):
    """L'agent avance sa mission (en cours, faite) et/ou envoie un compte rendu : constat prédéfini et précision."""

    etat: Literal["en_cours", "faite"] | None = None
    constat: ConstatCode | None = None
    precision: str = Field(default="", max_length=COMPTE_RENDU_MISSION_MAX)


def _detail(zone: ZoneRisque, user: User, surveillance: SurveillanceZoneService) -> SurveillanceDetailOut:
    types = surveillance.zones.types()
    compte = None, None
    if surveillance.peut_voir_signalements(user, zone):
        rows = surveillance.signalements(zone, user)
        compte = len(rows), sum(1 for s in rows if s.statut in STATUTS_CONFIRMES)
    return SurveillanceDetailOut(
        **SurveillanceOut.champs(zone, user, surveillance, types),
        historique=[ChangementEtatOut.of(c) for c in surveillance.historique(zone)],
        signalements=compte[0], signalements_confirmes=compte[1],
    )


@router.get("", response_model=list[ZoneOut])
def list_zones(
    type_code: str | None = None,
    niveau: str | None = None,
    territoire_id: int | None = None,
    retirees: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> list[ZoneOut]:
    service = ZoneRisqueService(db)
    return _out(service.list(user, type_code, niveau, territoire_id, retirees), user, service)


@router.get("/territoires", response_model=list[TerritoireGere])
def managed_territories(db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[TerritoireGere]:
    """Territoires où l'utilisateur peut placer une zone (vide pour les rôles qui ne gèrent pas les zones)."""
    return [TerritoireGere(id=t.id, nom=t.nom, type=t.type, latitude=t.latitude, longitude=t.longitude)
            for t in ZoneRisqueService(db).territoires_geres(user)]


@router.get("/surveillance", response_model=list[SurveillanceOut])
def list_surveillance(
    etat: EtatSurveillance | None = None,
    territoire_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> list[SurveillanceOut]:
    """Zones surveillées et interdites (ou d'un état donné) que le compte lit : modules et autorités du territoire.
    Déclarée avant `/{zone_id}`."""
    surveillance = SurveillanceZoneService(db)
    types = surveillance.zones.types()
    return [SurveillanceOut.of(z, user, surveillance, types) for z in surveillance.liste(user, etat, territoire_id)]


# ---------------------------------------------------------------------- zones interdites (OC-12 C4, D30)

MesureCode = Literal[tuple(MESURES_INTERDICTION)]  # type: ignore[valid-type]


class CommunePublique(BaseModel):
    id: int
    nom: str
    latitude: float | None
    longitude: float | None


class ZoneInterditePublique(BaseModel):
    """Zone interdite pour la carte du citoyen : emprise, type, territoire, motif prédéfini et heure ; rien de
    personnel (ni auteur, ni précision dictée). Zone sans emprise : les communes qu'elle couvre, avec leur centre."""

    id: int
    libelle: str
    type_code: str
    territoire: str
    territoire_type: str
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    territoire_latitude: float | None
    territoire_longitude: float | None
    communes: list[CommunePublique]
    motif_code: str | None
    depuis: datetime | None


class ChargeOut(BaseModel):
    """Zone interdite confiée au module 2 d'un territoire : la zone (emprise pour la carte), la charge et ses mesures."""

    id: int
    libelle_charge: str
    etat: str
    etat_libelle: str
    territoire_id: int
    territoire: str
    zone_id: int
    zone_libelle: str
    zone_type_code: str
    zone_territoire: str
    zone_territoire_type: str
    zone_etat: str
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    territoire_latitude: float | None
    territoire_longitude: float | None
    motif_code: str | None
    motif: str | None
    confiee_par: str
    cree_le: datetime
    prise_par: str | None
    prise_le: datetime | None
    mesures: list[str]
    precision: str | None
    mesures_le: datetime | None
    relance_le: datetime | None
    retard_le: datetime | None
    levee_le: datetime | None
    levee_etat: str | None
    levee_demandee_le: datetime | None
    levee_demandee_motif: str | None
    missions_ouvertes: int
    peut_prendre: bool
    # Le module 2 lève l'interdiction (zone interdite, PCO du module 2 sur la zone).
    peut_lever: bool

    @classmethod
    def of(cls, c: ChargeInterdiction, user: User, service: InterdictionService) -> "ChargeOut":
        z = c.zone
        return cls(
            id=c.id, libelle_charge=LIBELLE_CHARGE, etat=c.etat, etat_libelle=ETATS_CHARGE.get(c.etat, c.etat),
            territoire_id=c.territoire_id, territoire=c.territoire.nom, zone_id=z.id, zone_libelle=z.libelle,
            zone_type_code=z.type_code, zone_territoire=z.territoire.nom, zone_territoire_type=z.territoire.type,
            zone_etat=z.etat_surveillance, latitude=z.latitude, longitude=z.longitude, rayon_m=z.rayon_m,
            territoire_latitude=z.territoire.latitude, territoire_longitude=z.territoire.longitude,
            motif_code=(c.motif_code or z.etat_motif_code) if c.ouverte else None,
            motif=(c.motif or z.etat_motif) if c.ouverte else None,
            confiee_par=c.confiee_par.nom_complet, cree_le=c.cree_le,
            prise_par=c.prise_par.nom_complet if c.prise_par else None, prise_le=c.prise_le, mesures=list(c.mesures or []),
            precision=c.precision, mesures_le=c.mesures_le, relance_le=c.relance_le, retard_le=c.retard_le,
            levee_le=c.levee_le, levee_etat=c.levee_etat, missions_ouvertes=service.missions_ouvertes(c),
            levee_demandee_le=c.levee_demandee_le, levee_demandee_motif=c.levee_demandee_motif,
            peut_prendre=service.peut_prendre(user, c),
            peut_lever=c.ouverte and z.etat_surveillance == "interdite" and service.surveillance.peut_interdire(user, z),
        )


class PriseIn(BaseModel):
    """Le PCO du module 2 prend en charge l'interdiction (ou met à jour ses mesures) : mesures prédéfinies (1 à 6) et
    précision dictée."""

    mesures: list[MesureCode] = Field(min_length=1, max_length=len(MESURES_INTERDICTION))
    precision: str = Field(default="", max_length=PRECISION_CHARGE_MAX)


class SourcePublique(BaseModel):
    titre: str
    url: str


class ZoneCommuneOut(BaseModel):
    id: int
    libelle: str
    type_code: str
    type_libelle: str
    niveau: str
    niveau_libelle: str
    description: str
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    territoire: str
    portee: Literal["commune", "wilaya", "partagee", "cercle"]
    sources: list[SourcePublique]


class TypeConsignesOut(BaseModel):
    code: str
    libelle: str
    consignes: str


class CommunePubliqueOut(BaseModel):
    id: int
    nom: str
    wilaya: str | None
    latitude: float | None
    longitude: float | None


class RisquesCommuneOut(BaseModel):
    commune: CommunePubliqueOut
    zones: list[ZoneCommuneOut]
    types: list[TypeConsignesOut]


@public_router.get("/risques-commune/{commune_id}", response_model=RisquesCommuneOut)
def public_commune_risks(commune_id: int, db: Session = Depends(get_db)) -> RisquesCommuneOut:
    """L5 : « Risques de ma commune » (route publique, lecture seule) : zones à risque actives qui concernent la
    commune et consignes réelles de chaque type, saisies par l'administrateur. Aucune donnée personnelle."""
    return RisquesCommuneOut(**risques_de_la_commune(db, commune_id))


@public_router.get("/consignes", response_model=list[TypeConsignesOut])
def public_instructions(db: Session = Depends(get_db)) -> list[TypeConsignesOut]:
    """Suite 11, tâche 85 (décision du chef de projet, point 5) : consignes par type de risque, sans compte et sans
    commune choisie. Seulement les consignes déjà saisies dans l'application (table des types de catastrophe) ; un type
    sans consigne n'est pas renvoyé. Rien n'est inventé."""
    types = db.scalars(select(TypeCatastrophe))
    lignes = [TypeConsignesOut(code=t.code, libelle=t.libelle, consignes=(t.consignes or "").strip()) for t in types]
    return sorted([ligne for ligne in lignes if ligne.consignes], key=lambda ligne: int(ligne.code[1:]))


@public_router.get("/zones-interdites", response_model=list[ZoneInterditePublique])
def public_forbidden_zones(db: Session = Depends(get_db)) -> list[ZoneInterditePublique]:
    """Zones interdites d'accès (route publique, lecture seule) : la carte du citoyen. La position du citoyen n'est
    jamais envoyée : le calcul « dans ou près d'une zone interdite » se fait dans son navigateur."""
    return [ZoneInterditePublique(**z) for z in zones_publiques(db)]


@router.get("/interdictions", response_model=list[ChargeOut])
def list_forbidden_charges(
    ouvertes: bool = True, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> list[ChargeOut]:
    """Zones interdites confiées au module 2 : PCO et PCF des modules 1 et 2 du territoire. Déclarée avant
    `/{zone_id}`."""
    service = InterdictionService(db)
    return [ChargeOut.of(c, user, service) for c in service.liste(user, ouvertes)]


@router.get("/interdictions/{charge_id}", response_model=ChargeOut)
def get_forbidden_charge(charge_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> ChargeOut:
    service = InterdictionService(db)
    return ChargeOut.of(service.charge_lisible(charge_id, user), user, service)


@router.post("/interdictions/{charge_id}/prise", response_model=ChargeOut)
def take_forbidden_charge(
    charge_id: int, data: PriseIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> ChargeOut:
    """Le PCO du module 2 du territoire prend en charge l'interdiction, ou met à jour ses mesures."""
    service = InterdictionService(db)
    charge = service.prendre(charge_id, user, list(data.mesures), data.precision or None)
    return ChargeOut.of(charge, user, InterdictionService(db))


@router.get("/{zone_id}", response_model=ZoneOut)
def get_zone(zone_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> ZoneOut:
    service = ZoneRisqueService(db)
    return _out([service.get_for(zone_id, user)], user, service)[0]


@router.post("", response_model=ZoneOut, status_code=status.HTTP_201_CREATED)
def create_zone(data: ZoneIn, db: Session = Depends(get_db), user: User = Depends(_gestion)) -> ZoneOut:
    service = ZoneRisqueService(db)
    payload = data.model_dump()
    payload["sources"] = [s.model_dump() for s in data.sources]
    return _out([service.creer(user, payload)], user, service)[0]


@router.patch("/{zone_id}", response_model=ZoneOut)
def update_zone(zone_id: int, data: ZonePatch, db: Session = Depends(get_db), user: User = Depends(_gestion)) -> ZoneOut:
    service = ZoneRisqueService(db)
    changes = data.model_dump(exclude_unset=True)
    if data.sources is not None:
        changes["sources"] = [s.model_dump() for s in data.sources]
    return _out([service.modifier(user, zone_id, changes)], user, service)[0]


@router.post("/{zone_id}/retirer", response_model=ZoneOut)
def withdraw_zone(zone_id: int, data: RetraitIn, db: Session = Depends(get_db), user: User = Depends(_gestion)) -> ZoneOut:
    service = ZoneRisqueService(db)
    return _out([service.retirer(user, zone_id, data.motif)], user, service)[0]


@router.get("/{zone_id}/surveillance", response_model=SurveillanceDetailOut)
def get_surveillance(zone_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> SurveillanceDetailOut:
    surveillance = SurveillanceZoneService(db)
    return _detail(surveillance.zone_lisible(zone_id, user), user, surveillance)


@router.post("/{zone_id}/surveillance", response_model=SurveillanceDetailOut)
def change_surveillance(
    zone_id: int, data: EtatIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> SurveillanceDetailOut:
    """Protection civile : normale ↔ surveillée. Module 2 : ferme l'accès (interdite, avec ses mesures) et le rouvre."""
    surveillance = SurveillanceZoneService(db)
    zone = surveillance.changer_etat(zone_id, user, data.etat, data.motif_code, data.precision, data.etat_actuel,
                                     list(data.mesures), data.mesures_precision or None, data.fermeture_reelle)
    return _detail(zone, user, SurveillanceZoneService(db))


@router.post("/{zone_id}/demande-interdiction", response_model=SurveillanceDetailOut)
def ask_forbidden(
    zone_id: int, data: DemandeInterdictionIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> SurveillanceDetailOut:
    """La Protection civile demande l'interdiction d'accès : la zone reste surveillée, le module 2 ferme l'accès."""
    InterdictionService(db).demander(zone_id, user, data.motif_code, data.precision or None, data.etat_actuel,
                                     data.fermeture_reelle)
    surveillance = SurveillanceZoneService(db)
    return _detail(surveillance.zone_lisible(zone_id, user), user, surveillance)


@router.post("/{zone_id}/demande-levee", response_model=SurveillanceDetailOut)
def ask_lift(
    zone_id: int, data: DemandeLeveeIn, db: Session = Depends(get_db), user: User = Depends(_lecture)
) -> SurveillanceDetailOut:
    """La Protection civile demande au module 2 de lever l'interdiction."""
    InterdictionService(db).demander_levee(zone_id, user, data.motif_code, data.precision or None)
    surveillance = SurveillanceZoneService(db)
    return _detail(surveillance.zone_lisible(zone_id, user), user, surveillance)


@router.get("/{zone_id}/signalements", response_model=SignalementsZoneOut)
def zone_signalements(
    zone_id: int,
    statut: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=100, ge=1, le=LIMITE_MAX),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> SignalementsZoneOut:
    """Signalements reçus dans la zone, du plus récent au plus ancien : Protection civile (PCO et PCF) seule."""
    zone, rows, total = SurveillanceZoneService(db).signalements_pour(zone_id, user, statut, limit, offset)
    return SignalementsZoneOut(zone_id=zone.id, total=total, items=[SignalementZoneOut.of(s, zone) for s in rows])


@router.get("/{zone_id}/missions", response_model=list[MissionZoneOut])
def zone_missions(zone_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[MissionZoneOut]:
    """Missions de surveillance de la zone : PCO et PCF des modules 1 et 2 du territoire (celles de leur module)."""
    return [MissionZoneOut.of(m) for m in MissionZoneService(db).de_la_zone(zone_id, user)]


@router.get("/{zone_id}/missions/agents", response_model=list[AgentMissionOut])
def zone_mission_agents(zone_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[AgentMissionOut]:
    """Agents que le PCO peut envoyer : son module, son territoire ; disponibles ou non, déjà en mission ou non."""
    return [
        AgentMissionOut(id=a.id, nom_complet=a.nom_complet, telephone=a.telephone, disponible=bool(a.disponible),
                        en_mission=occupe)
        for a, occupe in MissionZoneService(db).agents(zone_id, user)
    ]


@router.post("/{zone_id}/missions", response_model=list[MissionZoneOut], status_code=status.HTTP_201_CREATED)
def send_agents(zone_id: int, data: MissionIn, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[MissionZoneOut]:
    """Le PCO de la Protection civile ou du module 2 envoie des agents disponibles sur une zone surveillée ou interdite,
    avec une mission prédéfinie et une consigne."""
    missions = MissionZoneService(db).envoyer(zone_id, user, data.code, data.agents, data.consigne)
    return [MissionZoneOut.of(m) for m in missions]


@missions_router.get("/api/agents/moi/missions-zone", response_model=list[MissionZoneOut])
def my_zone_missions(
    limit: int = Query(default=100, ge=1, le=LIMITE_MISSIONS),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(_agent),
) -> list[MissionZoneOut]:
    """Missions de surveillance de l'agent (« Mes tâches ») : ouvertes d'abord."""
    return [MissionZoneOut.of(m) for m in MissionZoneService(db).miennes(user, limit, offset)]


@missions_router.patch("/api/missions-zone/{mission_id}", response_model=MissionZoneOut)
def update_zone_mission(
    mission_id: int, data: MissionMajIn, db: Session = Depends(get_db), user: User = Depends(_agent)
) -> MissionZoneOut:
    """L'agent passe sa mission en cours ou faite et envoie son compte rendu (constat prédéfini, précision dictée)."""
    return MissionZoneOut.of(
        MissionZoneService(db).maj(mission_id, user, data.etat, data.constat, data.precision or None)
    )
