"""Cellule de veille de la wilaya (L6, EQ02-455 ; décret 19-59, art. 21) : émission, levée et lecture des bulletins.

Choix de l'application (L6, à valider) :
- la cellule de veille est un compte du rôle « veille » rattaché à la wilaya ; elle émet et lève les bulletins de sa
  wilaya, rien d'autre ;
- un bulletin prévient les autorités concernées (le wali et, pour chaque commune concernée, son président de l'APC, et
  leur représentant en cours), les secrétaires généraux de ces territoires et la Protection civile (PCO et PCF du
  module 1) de ces territoires ;
- un bulletin peut citer des zones à risque du référentiel : il ne change pas leur état. La mise sous surveillance
  reste au PCO de la Protection civile (`risques/surveillance.py`, OC-12 C3) : il est prévenu et décide ;
- la mise en alerte du territoire par l'autorité (L3, branche lot-L3) peut suivre un bulletin : lien à faire quand L3
  sera fusionné (rien ici n'en dépend).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import autorites_crise, roles_modules
from app.modules.risques.models import ZoneRisque
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.veille.models import (
    DUREES_HEURES, MOTIFS_LEVEE, NIVEAUX_VEILLE, PRECISION_MAX, SOURCES_VEILLE, BulletinVeille, _aware,
)

# Marge sur le début : un bulletin « tout de suite » envoyé quelques secondes plus tard reste accepté.
_MARGE_DEBUT = timedelta(minutes=5)
# Choix de l'application : un bulletin peut être émis d'avance, 72 heures au plus.
_AVANCE_MAX = timedelta(hours=72)


def _now() -> datetime:
    return datetime.now(UTC)


def _date(value: datetime) -> str:
    return _aware(value).strftime("%d/%m/%Y %H:%M")


def _precision(code: str, precision: str | None, choix: dict[str, str]) -> str:
    if code not in choix:
        raise BusinessRuleError("Choix inconnu.")
    texte = (precision or "").strip()
    if len(texte) > PRECISION_MAX:
        raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
    if code == "autre" and len(texte) < 5:
        raise BusinessRuleError("Précisez (5 caractères au moins).")
    return texte


class VeilleService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.territoires = TerritoireRepository(db)
        self.modules = ModuleRepository(db)

    # ------------------------------------------------------------------ droits

    @staticmethod
    def wilaya_de_la_cellule(user: User) -> Territoire:
        territoire = user.territoire
        if user.role_code != RoleCode.VEILLE or territoire is None or territoire.type != "wilaya":
            raise PermissionDeniedError("Seule la cellule de veille de la wilaya émet et lève les bulletins.")
        return territoire

    def _wilaya_du_compte(self, user: User) -> Territoire | None:
        territoire = user.territoire
        if territoire is None:
            return None
        return territoire if territoire.type == "wilaya" else self.territoires.wilaya_of(territoire)

    def peut_lire(self, user: User, bulletin: BulletinVeille) -> bool:
        if user.role_code == RoleCode.MINISTRE:
            return True
        territoire = user.territoire
        if territoire is None or self._wilaya_du_compte(user) is None:
            return False
        if self._wilaya_du_compte(user).id != bulletin.wilaya_id:
            return False
        # Comptes de la wilaya : tous ses bulletins ; comptes d'une commune : ceux de toute la wilaya ou qui la citent.
        return territoire.type == "wilaya" or not bulletin.commune_ids or territoire.id in bulletin.commune_ids

    # ------------------------------------------------------------------ destinataires

    def _territoires_concernes(self, bulletin: BulletinVeille) -> list[Territoire]:
        communes = (
            [self.territoires.get(i) for i in bulletin.commune_ids] if bulletin.commune_ids
            else self.territoires.children(bulletin.wilaya_id)
        )
        return [bulletin.wilaya, *(c for c in communes if c is not None)]

    def _destinataires(self, bulletin: BulletinVeille, auteur: User) -> list[User]:
        territoires = self._territoires_concernes(bulletin)
        ids = {t.id for t in territoires}
        dest: list[User] = []
        for territoire in territoires:
            dest += autorites_crise(self.db, territoire)
        dest += self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids=ids)
        secours = self.modules.by_numero(MODULE_SECOURS)
        if secours is not None:
            dest += roles_modules(self.db, {secours.id}, ids)
        return [u for u in dest if u.id != auteur.id]

    # ------------------------------------------------------------------ émission

    def emettre(
        self, user: User, type_code: str, niveau: str, source: str, precision: str | None, commune_ids: list[int],
        zone_ids: list[int], duree_heures: int, debut: datetime | None = None, now: datetime | None = None,
    ) -> BulletinVeille:
        now = _aware(now or _now()).astimezone(UTC)
        wilaya = self.wilaya_de_la_cellule(user)
        type_ = self.modules.get_type(type_code or "")
        if type_ is None:
            raise NotFoundError("Type de catastrophe inconnu.")
        if niveau not in NIVEAUX_VEILLE:
            raise BusinessRuleError("Niveau inconnu.")
        texte = _precision(source, precision, SOURCES_VEILLE)
        if duree_heures not in DUREES_HEURES:
            raise BusinessRuleError("Durée inconnue.")
        communes_wilaya = {c.id for c in self.territoires.children(wilaya.id)}
        communes = sorted(set(commune_ids or []))
        if any(c not in communes_wilaya for c in communes):
            raise BusinessRuleError("Les communes du bulletin doivent être de votre wilaya.")
        zones = sorted(set(zone_ids or []))
        if zones:
            trouvees = list(self.db.scalars(select(ZoneRisque).where(ZoneRisque.id.in_(zones), ZoneRisque.actif.is_(True))))
            if len(trouvees) != len(zones) or any(z.territoire_id not in communes_wilaya | {wilaya.id} for z in trouvees):
                raise BusinessRuleError("Les zones citées doivent être des zones à risque de votre wilaya.")
        debut = _aware(debut).astimezone(UTC) if debut is not None else now
        if debut < now - _MARGE_DEBUT:
            raise BusinessRuleError("Le début du bulletin ne peut pas être dans le passé.")
        if debut > now + _AVANCE_MAX:
            raise BusinessRuleError("Un bulletin s'émet 72 heures d'avance au plus.")
        debut = max(debut, now)
        fin = debut + timedelta(hours=duree_heures)
        with atomic(self.db):
            bulletin = BulletinVeille(
                wilaya_id=wilaya.id, auteur_id=user.id, type_code=type_.code, niveau=niveau, source=source,
                precision=texte, commune_ids=communes, zone_ids=zones, debut=debut, fin=fin, cree_le=now,
            )
            self.db.add(bulletin)
            self.db.flush()
            self.db.refresh(bulletin)
            ou = "toute la wilaya" if not communes else ", ".join(
                t.nom for t in self._territoires_concernes(bulletin)[1:]
            )
            message = (
                f"Bulletin de veille {bulletin.reference} ({wilaya.nom}) : {type_.libelle.lower()}, niveau "
                f"« {NIVEAUX_VEILLE[niveau]} », {ou}, du {_date(debut)} au {_date(fin)}. Source : "
                f"{SOURCES_VEILLE[source]}{' — ' + texte if texte else ''}."
            )
            if zones:
                message += (
                    f" {len(zones)} zone(s) à risque citée(s) : la Protection civile décide de leur mise sous "
                    "surveillance."
                )
            notifier(self.db, self._destinataires(bulletin, user), Evenement.BULLETIN_VEILLE, message,
                     "bulletin_veille", bulletin.id)
            journaliser(
                self.db, user, "BULLETIN_VEILLE_EMIS", "bulletin_veille", bulletin.id, wilaya=wilaya.nom,
                type=type_.code, niveau=niveau, source=source, precision=texte or None, communes=communes,
                zones=zones, debut=debut.isoformat(), fin=fin.isoformat(),
            )
        self.db.refresh(bulletin)
        return bulletin

    # ------------------------------------------------------------------ levée

    def lever(self, bulletin_id: int, user: User, motif: str, precision: str | None = None,
              now: datetime | None = None) -> BulletinVeille:
        now = now or _now()
        wilaya = self.wilaya_de_la_cellule(user)
        bulletin = self.db.get(BulletinVeille, bulletin_id)
        if bulletin is None or bulletin.wilaya_id != wilaya.id:
            raise NotFoundError("Bulletin introuvable.")
        texte = _precision(motif, precision, MOTIFS_LEVEE)
        if bulletin.leve_le is not None:
            raise ConflictError("Ce bulletin est déjà levé.")
        if _aware(bulletin.fin) <= now:
            raise ConflictError("Ce bulletin est déjà terminé.")
        with atomic(self.db):
            bulletin.leve_le = now
            bulletin.leve_par_id = user.id
            bulletin.motif_levee = motif
            self.db.flush()
            notifier(
                self.db, self._destinataires(bulletin, user), Evenement.BULLETIN_VEILLE_LEVE,
                f"Bulletin de veille {bulletin.reference} ({bulletin.type_ref.libelle.lower()}) levé. Motif : "
                f"{MOTIFS_LEVEE[motif]}{' — ' + texte if texte else ''}.",
                "bulletin_veille", bulletin.id,
            )
            journaliser(self.db, user, "BULLETIN_VEILLE_LEVE", "bulletin_veille", bulletin.id, wilaya=wilaya.nom,
                        motif=motif, precision=texte or None)
        self.db.refresh(bulletin)
        return bulletin

    # ------------------------------------------------------------------ lecture

    def lister(self, user: User, en_cours: bool = False) -> list[BulletinVeille]:
        stmt = select(BulletinVeille)
        if user.role_code != RoleCode.MINISTRE:
            wilaya = self._wilaya_du_compte(user)
            if wilaya is None:
                return []
            stmt = stmt.where(BulletinVeille.wilaya_id == wilaya.id)
        rows = self.db.scalars(stmt.order_by(BulletinVeille.debut.desc(), BulletinVeille.id.desc()).limit(200))
        now = _now()
        return [b for b in rows if self.peut_lire(user, b) and (not en_cours or b.etat(now) in ("en_cours", "a_venir"))]

    def get_for(self, bulletin_id: int, user: User) -> BulletinVeille:
        bulletin = self.db.get(BulletinVeille, bulletin_id)
        if bulletin is None or not self.peut_lire(user, bulletin):
            raise NotFoundError("Bulletin introuvable.")
        return bulletin

    def zones_citees(self, bulletin: BulletinVeille) -> list[ZoneRisque]:
        if not bulletin.zone_ids:
            return []
        return list(self.db.scalars(select(ZoneRisque).where(ZoneRisque.id.in_(bulletin.zone_ids)).order_by(ZoneRisque.libelle)))

    def choix(self, user: User) -> dict:
        """Ce que la cellule peut citer : communes et zones à risque actives de sa wilaya (pas de saisie libre)."""
        wilaya = self.wilaya_de_la_cellule(user)
        communes = self.territoires.children(wilaya.id)
        ids = {c.id for c in communes} | {wilaya.id}
        zones = self.db.scalars(
            select(ZoneRisque).where(ZoneRisque.actif.is_(True), ZoneRisque.territoire_id.in_(ids)).order_by(ZoneRisque.libelle)
        )
        return {
            "wilaya": {"id": wilaya.id, "nom": wilaya.nom},
            "communes": [{"id": c.id, "nom": c.nom} for c in sorted(communes, key=lambda c: c.nom)],
            "zones": [{"id": z.id, "libelle": z.libelle, "type_code": z.type_code, "territoire_id": z.territoire_id} for z in zones],
            "durees_heures": list(DUREES_HEURES),
        }
