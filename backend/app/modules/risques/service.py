"""Zones à risque : consultation par tous les comptes de la wilaya, tenue à jour par le secrétaire général.

Règles (toutes vérifiées par le serveur) :
- seul le secrétaire général gère les zones : celui d'une commune les zones de sa commune, celui d'une wilaya
  celles de la wilaya et de toutes ses communes ;
- type parmi les catégories C1 à C10 (fiche 02), niveau faible / moyen / élevé ;
- libellé de 5 à 120 caractères, description de 10 à 1 000, unique par territoire et par type ;
- emprise : centre et rayon ensemble (100 m à 20 km), ou rien (tout le territoire) ; le centre est à moins de
  20 km du centre de la commune (100 km pour une wilaya) ;
- communes concernées : 10 au plus, sans doublon ; au moins une source (titre, adresse http(s) facultative) ;
- une zone n'est jamais supprimée : elle est retirée avec un motif, journalisé ;
- OC-12 C3 (D29) : une zone surveillée ou interdite par la Protection civile n'est ni retirée, ni déplacée (territoire),
  ni redessinée (centre, rayon, communes concernées) tant que la Protection civile ne l'a pas remise à l'état normal :
  sinon la surveillance s'arrêterait ou changerait de lieu sans qu'elle le sache (choix de l'application). Le contrôle
  est refait en base dans la transaction (`_garder_normale`) : un changement d'état simultané n'est pas perdu.
"""

from __future__ import annotations

import math
import re

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import Perm, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.organismes.models import TypeCatastrophe
from app.modules.risques.models import ETAT_NORMALE, ETATS_SURVEILLANCE, NIVEAUX_RISQUE, ZoneRisque
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository

RAYON_MIN, RAYON_MAX = 100, 20_000
DISTANCE_MAX_KM = {"commune": 20.0, "wilaya": 100.0}
COMMUNES_MAX, SOURCES_MAX = 10, 5
# OC-12 C3 (D29) : champs qui situent la zone ; figés tant que la Protection civile la surveille ou l'interdit.
CHAMPS_EMPRISE = {"territoire_id", "latitude", "longitude", "rayon_m", "communes"}
RETIRER = "elle ne peut pas être retirée"
MODIFIER_EMPRISE = "son territoire, son centre, son rayon et ses communes ne changent pas"
_NOM_COMMUNE = re.compile(r"^[A-Za-zÀ-ÿ' \-’]{2,60}$")
_URL = re.compile(r"^https?://[^\s]{3,490}$")


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _texte(value: object, champ: str, minimum: int, maximum: int) -> str:
    texte = " ".join(str(value or "").split())
    if len(texte) < minimum:
        raise BusinessRuleError(f"{champ} : {minimum} caractères au moins.")
    if len(texte) > maximum:
        raise BusinessRuleError(f"{champ} : {maximum} caractères au plus.")
    return texte


class ZoneRisqueService:
    def __init__(self, db: Session):
        self.db = db
        self.territoires = TerritoireRepository(db)

    # ------------------------------------------------------------------ périmètres

    def _wilaya(self, territoire: Territoire | None) -> Territoire | None:
        if territoire is None:
            return None
        if territoire.type == "commune":
            return territoire.parent
        return territoire if territoire.type == "wilaya" else None

    def perimetre(self, user: User) -> set[int] | None:
        """Territoires dont l'utilisateur voit les zones : toute sa wilaya (None = tout, pour le niveau national
        ou un citoyen sans commune : ces informations de prévention sont publiques)."""
        territoire = user.territoire
        if territoire is None or territoire.type == "national":
            return None
        wilaya = self._wilaya(territoire)
        return self.territoires.descendant_ids(wilaya) if wilaya is not None else {territoire.id}

    def territoires_geres(self, user: User) -> list[Territoire]:
        """Territoires où le secrétaire général peut placer une zone : sa commune, ou sa wilaya et ses communes."""
        if user.role_code != RoleCode.SECRETAIRE_GENERAL or not user.has_permission(Perm.ZONE_RISQUE_GERER):
            return []
        territoire = user.territoire
        if territoire is None:
            return []
        if territoire.type == "commune":
            return [territoire]
        communes = self.db.scalars(
            select(Territoire).where(Territoire.parent_id == territoire.id, Territoire.actif.is_(True)).order_by(Territoire.nom)
        )
        return [territoire, *communes]

    def peut_gerer(self, user: User, zone: ZoneRisque) -> bool:
        return zone.territoire_id in {t.id for t in self.territoires_geres(user)}

    # ------------------------------------------------------------------ lecture

    def list(self, user: User, type_code: str | None = None, niveau: str | None = None,
             territoire_id: int | None = None, retirees: bool = False) -> list[ZoneRisque]:
        stmt = select(ZoneRisque)
        perimetre = self.perimetre(user)
        if perimetre is not None:
            stmt = stmt.where(ZoneRisque.territoire_id.in_(perimetre))
        # Les zones retirées ne sont montrées qu'au secrétaire général (historique).
        if not (retirees and self.territoires_geres(user)):
            stmt = stmt.where(ZoneRisque.actif.is_(True))
        if type_code:
            stmt = stmt.where(ZoneRisque.type_code == type_code)
        if niveau:
            stmt = stmt.where(ZoneRisque.niveau == niveau)
        if territoire_id:
            stmt = stmt.where(ZoneRisque.territoire_id == territoire_id)
        zones = list(self.db.scalars(stmt))
        ordre = {"eleve": 0, "moyen": 1, "faible": 2}
        return sorted(zones, key=lambda z: (not z.actif, ordre.get(z.niveau, 3), z.type_code, z.libelle))

    def get_for(self, zone_id: int, user: User) -> ZoneRisque:
        zone = self.db.get(ZoneRisque, zone_id)
        perimetre = self.perimetre(user)
        if zone is None or (perimetre is not None and zone.territoire_id not in perimetre):
            raise NotFoundError("Zone introuvable.")
        if not zone.actif and not self.peut_gerer(user, zone):
            raise NotFoundError("Zone introuvable.")
        return zone

    def types(self) -> dict[str, str]:
        return {t.code: t.libelle for t in self.db.scalars(select(TypeCatastrophe))}

    # ------------------------------------------------------------------ contrôles

    def _territoire_gere(self, user: User, territoire_id: int) -> Territoire:
        geres = {t.id: t for t in self.territoires_geres(user)}
        if not geres:
            raise PermissionDeniedError("Seul le secrétaire général tient à jour les zones à risque.")
        territoire = geres.get(territoire_id)
        if territoire is None:
            raise PermissionDeniedError("Ce territoire n'est pas le vôtre : choisissez votre commune (ou une commune de votre wilaya).")
        return territoire

    def _valider(self, data: dict, territoire: Territoire) -> dict:
        propre: dict = {}
        type_code = str(data.get("type_code") or "").strip().upper()
        if type_code not in self.types():
            raise BusinessRuleError("Type de risque inconnu (catégories C1 à C10).")
        propre["type_code"] = type_code
        niveau = str(data.get("niveau") or "").strip()
        if niveau not in NIVEAUX_RISQUE:
            raise BusinessRuleError("Niveau de risque : faible, moyen ou élevé.")
        propre["niveau"] = niveau
        propre["libelle"] = _texte(data.get("libelle"), "Libellé", 5, 120)
        propre["description"] = _texte(data.get("description"), "Description", 10, 1000)

        lat, lon, rayon = data.get("latitude"), data.get("longitude"), data.get("rayon_m")
        donnes = [v is not None and v != "" for v in (lat, lon, rayon)]
        if any(donnes) and not all(donnes):
            raise BusinessRuleError("Emprise : indiquez le centre (latitude, longitude) et le rayon, ou rien pour tout le territoire.")
        if all(donnes):
            try:
                lat, lon, rayon = float(lat), float(lon), int(rayon)
            except (TypeError, ValueError):
                raise BusinessRuleError("Emprise : coordonnées ou rayon invalides.") from None
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise BusinessRuleError("Coordonnées hors limites.")
            if not RAYON_MIN <= rayon <= RAYON_MAX:
                raise BusinessRuleError(f"Rayon de {RAYON_MIN} m à {RAYON_MAX // 1000} km.")
            limite = DISTANCE_MAX_KM.get(territoire.type)
            if limite is not None and territoire.latitude is not None and territoire.longitude is not None:
                ecart = distance_km(lat, lon, territoire.latitude, territoire.longitude)
                if ecart > limite:
                    raise BusinessRuleError(
                        f"Le centre de la zone est à {ecart:.0f} km de {territoire.nom} : il doit être à moins de "
                        f"{limite:.0f} km. Vérifiez les coordonnées ou rattachez la zone au bon territoire."
                    )
            propre.update(latitude=round(lat, 6), longitude=round(lon, 6), rayon_m=rayon)
        else:
            propre.update(latitude=None, longitude=None, rayon_m=None)

        communes, vues = [], set()
        for brut in data.get("communes") or []:
            nom = " ".join(str(brut or "").split())
            if not nom:
                continue
            if not _NOM_COMMUNE.match(nom):
                raise BusinessRuleError(f"Nom de commune invalide : « {nom[:40]} ».")
            if nom.lower() not in vues:
                vues.add(nom.lower())
                communes.append(nom)
        if len(communes) > COMMUNES_MAX:
            raise BusinessRuleError(f"{COMMUNES_MAX} communes concernées au plus.")
        propre["communes"] = communes

        sources = []
        for brut in data.get("sources") or []:
            brut = brut if isinstance(brut, dict) else {}
            titre = " ".join(str(brut.get("titre") or "").split())
            url = str(brut.get("url") or "").strip()
            if not titre and not url:
                continue
            if len(titre) < 3 or len(titre) > 200:
                raise BusinessRuleError("Chaque source a un titre (3 à 200 caractères).")
            if url and not _URL.match(url):
                raise BusinessRuleError(f"Adresse de source invalide (http:// ou https://) : {url[:60]}")
            sources.append({"titre": titre, "url": url})
        if not sources:
            raise BusinessRuleError("Indiquez au moins une source (étude, service technique, article…).")
        if len(sources) > SOURCES_MAX:
            raise BusinessRuleError(f"{SOURCES_MAX} sources au plus.")
        propre["sources"] = sources
        return propre

    def _doublon(self, territoire_id: int, type_code: str, libelle: str, sauf: int | None = None) -> None:
        stmt = select(ZoneRisque.id).where(
            ZoneRisque.territoire_id == territoire_id, ZoneRisque.type_code == type_code,
            func.lower(ZoneRisque.libelle) == libelle.lower(), ZoneRisque.actif.is_(True),
        )
        if sauf is not None:
            stmt = stmt.where(ZoneRisque.id != sauf)
        if self.db.scalar(stmt.limit(1)) is not None:
            raise ConflictError("Une zone de ce type porte déjà ce libellé sur ce territoire.")

    # ------------------------------------------------------------------ écriture (secrétaire général)

    def creer(self, user: User, data: dict) -> ZoneRisque:
        territoire = self._territoire_gere(user, int(data.get("territoire_id") or 0))
        propre = self._valider(data, territoire)
        self._doublon(territoire.id, propre["type_code"], propre["libelle"])
        with atomic(self.db):
            zone = ZoneRisque(territoire_id=territoire.id, cree_par_id=user.id, **propre)
            self.db.add(zone)
            self.db.flush()
            journaliser(self.db, user, "ZONE_RISQUE_CREEE", "zone_risque", zone.id, territoire=territoire.nom,
                        type=propre["type_code"], niveau=propre["niveau"], libelle=propre["libelle"])
        self.db.refresh(zone)
        return zone

    def modifier(self, user: User, zone_id: int, changes: dict) -> ZoneRisque:
        zone = self.get_for(zone_id, user)
        if not self.peut_gerer(user, zone):
            raise PermissionDeniedError("Seul le secrétaire général du territoire modifie cette zone.")
        if not zone.actif:
            raise ConflictError("Cette zone est retirée.")
        actuel = {
            "type_code": zone.type_code, "niveau": zone.niveau, "libelle": zone.libelle, "description": zone.description,
            "latitude": zone.latitude, "longitude": zone.longitude, "rayon_m": zone.rayon_m,
            "communes": list(zone.communes or []), "sources": list(zone.sources or []),
        }
        territoire = zone.territoire
        if "territoire_id" in changes and changes["territoire_id"] != zone.territoire_id:
            territoire = self._territoire_gere(user, int(changes["territoire_id"] or 0))
        propre = self._valider({**actuel, **{k: v for k, v in changes.items() if k != "territoire_id"}}, territoire)
        self._doublon(territoire.id, propre["type_code"], propre["libelle"], sauf=zone.id)
        modifies = sorted(k for k, v in propre.items() if actuel.get(k) != v) + (
            ["territoire_id"] if territoire.id != zone.territoire_id else [])
        if not modifies:
            return zone
        emprise = CHAMPS_EMPRISE & set(modifies)
        if emprise:
            self._exiger_normale(zone, MODIFIER_EMPRISE)
        with atomic(self.db):
            if emprise:
                self._garder_normale(zone, MODIFIER_EMPRISE)
            for key, value in propre.items():
                setattr(zone, key, value)
            zone.territoire_id = territoire.id
            journaliser(self.db, user, "ZONE_RISQUE_MODIFIEE", "zone_risque", zone.id, champs=modifies)
        self.db.refresh(zone)
        return zone

    def retirer(self, user: User, zone_id: int, motif: str | None) -> ZoneRisque:
        zone = self.get_for(zone_id, user)
        if not self.peut_gerer(user, zone):
            raise PermissionDeniedError("Seul le secrétaire général du territoire retire cette zone.")
        if not zone.actif:
            raise ConflictError("Cette zone est déjà retirée.")
        self._exiger_normale(zone, RETIRER)
        texte = exiger_motif(motif)
        with atomic(self.db):
            self._garder_normale(zone, RETIRER)
            zone.actif = False
            zone.motif_retrait = texte
            journaliser(self.db, user, "ZONE_RISQUE_RETIREE", "zone_risque", zone.id, motif=texte, libelle=zone.libelle)
        self.db.refresh(zone)
        return zone

    # ------------------------------------------------------------------ surveillance (OC-12 C3, D29)

    @staticmethod
    def _refus_surveillance(etat: str | None, refus: str) -> ConflictError:
        libelle = ETATS_SURVEILLANCE.get(etat or "", etat or "").lower()
        return ConflictError(
            f"La Protection civile a déclaré cette zone « {libelle} » : {refus} tant qu'elle ne l'a pas remise à "
            "l'état normal."
        )

    def _exiger_normale(self, zone: ZoneRisque, refus: str) -> None:
        if (zone.etat_surveillance or ETAT_NORMALE) != ETAT_NORMALE:
            raise self._refus_surveillance(zone.etat_surveillance, refus)

    def _garder_normale(self, zone: ZoneRisque, refus: str) -> None:
        """Contrôle refait en base, dans la transaction : mise à jour neutre conditionnée à l'état normal. Elle prend
        le verrou d'écriture, donc un changement d'état simultané attend la fin de cette transaction ; si l'état a déjà
        changé, 409 et rien n'est écrit."""
        fait = self.db.execute(
            update(ZoneRisque)
            .where(ZoneRisque.id == zone.id,
                   or_(ZoneRisque.etat_surveillance == ETAT_NORMALE, ZoneRisque.etat_surveillance.is_(None)))
            .values(modifie_le=ZoneRisque.modifie_le)
            .execution_options(synchronize_session=False)
        ).rowcount
        if not fait:
            etat = self.db.scalar(select(ZoneRisque.etat_surveillance).where(ZoneRisque.id == zone.id))
            raise self._refus_surveillance(etat, refus)
