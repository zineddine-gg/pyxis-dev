"""L5 (EQ02-454) : historique des catastrophes du territoire, fiche 01 du plan ORSEC.

Deux sources, dans un seul tableau trié du plus récent au plus ancien :
- les plans levés dans l'application (hors exercices), sur le territoire du plan ou une commune qu'il contient, lus dans
  leur rapport de levée : date du déclenchement, type, gravité, bilan ;
- les événements d'avant l'application, saisis à la main par le secrétaire général du territoire (`EvenementHistorique`).

Bilan d'un plan levé (choix de l'application, OC-…) : les chiffres du dernier point de situation de la Protection civile
(module 1, qui dirige le PCO : décret 19-59, art. 31 et 38) de chaque territoire, additionnés ; sans point de la
Protection civile, le bilan reste vide (rien n'est inventé).

Droits : lecture avec le plan (mêmes droits que la fiche 01) ; saisie et retrait par le secrétaire général du
territoire seulement (403), à tout moment : l'historique appartient au territoire, pas à une version du plan.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.designations import horloge
from app.modules.journal.service import journaliser
from app.modules.organismes.models import TypeCatastrophe
from app.modules.redaction.models import EvenementHistorique, PlanOrsec
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository

CHIFFRES = ("deces", "blesses", "disparus", "sinistres", "heberges")
GRAVITES = ("normale", "critique")
CHIFFRE_MAX = 1_000_000
PRECISION_MAX = 1000
DATE_MIN = date(1900, 1, 1)
PRECISION_MAX = 1000
# Correction L5-2 (CONSIGNES : jamais de texte libre seul) : motifs prédéfinis du retrait d'un événement saisi, plus une
# précision dictée (obligatoire pour « autre »). Liste choisie par l'application.
MOTIFS_RETRAIT = {
    "doublon": "Événement saisi en double",
    "erreur_saisie": "Erreur de saisie (date, type ou bilan)",
    "hors_territoire": "Événement survenu hors du territoire",
    "non_confirme": "Événement non confirmé par une source officielle",
    "autre": "Autre motif",
}
MODULE_SECOURS = 1


def _now() -> datetime:
    return datetime.now(UTC)


def bilan_du_rapport(contenu: dict) -> dict[str, int] | None:
    """Somme, sur chaque territoire, du dernier point de situation de la Protection civile (module 1)."""
    derniers = [d for d in (contenu.get("points_situation") or {}).get("derniers") or []
                if d.get("module_numero") == MODULE_SECOURS]
    if not derniers:
        return None
    return {c: sum(int(d.get(c) or 0) for d in derniers) for c in CHIFFRES}


class HistoriqueService:
    def __init__(self, db: Session):
        self.db = db
        self.territoires = TerritoireRepository(db)

    @staticmethod
    def peut_saisir(user: User, territoire: Territoire) -> bool:
        return user.role_code == RoleCode.SECRETAIRE_GENERAL and user.territoire_id == territoire.id

    def _types(self) -> dict[str, str]:
        return {t.code: t.libelle for t in self.db.scalars(select(TypeCatastrophe))}

    def lignes(self, plan: PlanOrsec) -> list[dict]:
        """Tableau de la fiche 01 : plans levés (rapports de levée) et événements saisis, du plus récent au plus ancien."""
        from app.modules.plans.models import Plan
        from app.modules.rapports.models import RapportLevee

        types = self._types()
        ids = self.territoires.descendant_ids(plan.territoire)
        lignes: list[dict] = []
        rapports = self.db.scalars(
            select(RapportLevee).join(Plan, RapportLevee.plan_id == Plan.id)
            .where(Plan.territoire_id.in_(ids), Plan.exercice.is_(False))
        )
        for r in rapports:
            p = r.plan
            jour = horloge.date_de(p.declenche_le or r.cree_le)
            lignes.append({
                "source": "rapport", "id": r.id, "reference": r.reference, "date": jour,
                "territoire": p.territoire.nom, "type_code": p.type_code, "type_libelle": types.get(p.type_code, p.type_code),
                "gravite": r.contenu.get("plan", {}).get("gravite") or p.gravite or "normale",
                "bilan": bilan_du_rapport(r.contenu or {}), "precision": None, "saisi_par": None, "peut_retirer": False,
            })
        manuels = self.db.scalars(
            select(EvenementHistorique).where(EvenementHistorique.territoire_id.in_(ids), EvenementHistorique.actif.is_(True))
        )
        for e in manuels:
            lignes.append({
                "source": "saisie", "id": e.id, "reference": None, "date": e.date_evenement,
                "territoire": e.territoire.nom, "type_code": e.type_code, "type_libelle": types.get(e.type_code, e.type_code),
                "gravite": e.gravite, "bilan": dict(e.bilan) if e.bilan else None, "precision": e.precision,
                "saisi_par": e.cree_par.nom_complet, "peut_retirer": False, "territoire_id": e.territoire_id,
            })
        return sorted(lignes, key=lambda x: (x["date"], x["source"] == "rapport", x["id"]), reverse=True)

    def _bilan(self, data: dict | None) -> dict[str, int]:
        bilan: dict[str, int] = {}
        for chiffre, valeur in (data or {}).items():
            if chiffre not in CHIFFRES:
                raise BusinessRuleError(f"Bilan : chiffre inconnu « {chiffre} ».")
            if valeur is None:
                continue
            if isinstance(valeur, bool) or not isinstance(valeur, int) or not 0 <= valeur <= CHIFFRE_MAX:
                raise BusinessRuleError(f"Bilan : « {chiffre} » doit être un nombre entier de 0 à {CHIFFRE_MAX}.")
            bilan[chiffre] = valeur
        return bilan

    def ajouter(self, user: User, plan: PlanOrsec, data: dict) -> EvenementHistorique:
        territoire = plan.territoire
        if not self.peut_saisir(user, territoire):
            raise PermissionDeniedError("Seul le secrétaire général du territoire complète l'historique des catastrophes.")
        jour = data.get("date_evenement")
        if not isinstance(jour, date):
            raise BusinessRuleError("Indiquez la date de l'événement.")
        if not DATE_MIN <= jour <= horloge.aujourdhui(self.db):
            raise BusinessRuleError("La date de l'événement doit être passée (après 1900).")
        type_code = str(data.get("type_code") or "")
        if type_code not in self._types():
            raise BusinessRuleError("Type de catastrophe inconnu (C1 à C10).")
        gravite = str(data.get("gravite") or "normale")
        if gravite not in GRAVITES:
            raise BusinessRuleError("Gravité : normale ou critique.")
        precision = " ".join(str(data.get("precision") or "").split()) or None
        if precision and len(precision) > PRECISION_MAX:
            raise BusinessRuleError(f"Précision : {PRECISION_MAX} caractères au plus.")
        bilan = self._bilan(data.get("bilan"))
        doublon = self.db.scalar(select(EvenementHistorique.id).where(
            EvenementHistorique.territoire_id == territoire.id, EvenementHistorique.date_evenement == jour,
            EvenementHistorique.type_code == type_code, EvenementHistorique.actif.is_(True)))
        if doublon is not None:
            raise ConflictError("Cet événement (même date, même type) est déjà dans l'historique.")
        with atomic(self.db):
            evenement = EvenementHistorique(
                territoire_id=territoire.id, date_evenement=jour, type_code=type_code, gravite=gravite, bilan=bilan,
                precision=precision, cree_par_id=user.id,
            )
            self.db.add(evenement)
            self.db.flush()
            # La déclaration « aucune catastrophe connue » ne tient plus (plan en rédaction du territoire et de la
            # wilaya qui le contient) ; un plan soumis ou approuvé garde la sienne, son export suit l'historique.
            for ouvert in self.db.scalars(select(PlanOrsec).where(
                    PlanOrsec.territoire_id.in_([i for i in (territoire.id, territoire.parent_id) if i is not None]),
                    PlanOrsec.etat == "en_redaction", PlanOrsec.aucune_catastrophe_le.is_not(None))):
                ouvert.aucune_catastrophe_le = ouvert.aucune_catastrophe_par_id = None
            journaliser(self.db, user, "HISTORIQUE_CATASTROPHE_AJOUTE", "historique_catastrophe", evenement.id,
                        territoire=territoire.nom, type=type_code, date=jour.isoformat())
        self.db.refresh(evenement)
        return evenement

    def retirer(self, user: User, plan: PlanOrsec, evenement_id: int, motif: str | None,
                precision: str | None = None) -> EvenementHistorique:
        evenement = self.db.get(EvenementHistorique, evenement_id)
        if evenement is None or evenement.territoire_id not in self.territoires.descendant_ids(plan.territoire):
            raise NotFoundError("Événement introuvable.")
        if not self.peut_saisir(user, evenement.territoire):
            raise PermissionDeniedError("Seul le secrétaire général du territoire retire un événement de l'historique.")
        if not evenement.actif:
            raise ConflictError("Cet événement est déjà retiré.")
        if motif not in MOTIFS_RETRAIT:
            raise BusinessRuleError("Choisissez le motif du retrait dans la liste.")
        detail = (precision or "").strip()
        if len(detail) > PRECISION_MAX:
            raise BusinessRuleError(f"La précision ne dépasse pas {PRECISION_MAX} caractères.")
        if motif == "autre":
            detail = exiger_motif(detail)
        texte = MOTIFS_RETRAIT[motif] + (f" : {detail}" if detail else "")
        with atomic(self.db):
            evenement.actif = False
            evenement.motif_retrait = texte
            evenement.retire_par_id = user.id
            evenement.retire_le = _now()
            journaliser(self.db, user, "HISTORIQUE_CATASTROPHE_RETIRE", "historique_catastrophe", evenement.id,
                        motif=motif, motif_libelle=MOTIFS_RETRAIT[motif], precision=detail or None)
        return evenement
