"""Suite 6, tâche 44 : avis Utile / Pas utile sur un conseil.

- Seul le demandeur du calcul donne son avis (404 sinon), sur un conseil qui existe dans le résultat (404 sinon).
- Pas utile : motif choisi dans une liste (422 sans motif), précision facultative (dictée), numéros masqués.
- Un avis par conseil ; un nouvel avis remplace le précédent.
- Anonyme dans les statistiques et dans le journal : ni compte, ni plan, ni calcul ; seulement le cas, l'action,
  l'avis, le motif et la mention d'exercice. Exercice et réel sont comptés à part.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import Perm, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.conseil_ia import actions as catalogue
from app.modules.conseil_ia import conseiller
from app.modules.conseil_ia.models import FINI, MOTIFS_PAS_UTILE, ConseilAvis, ConseilCalcul
from app.modules.journal.service import journaliser

PRECISION_MAX = 200


def _conseil(calcul: ConseilCalcul, numero: str) -> dict | None:
    r = calcul.resultat or {}
    for n, c in enumerate(r.get("conseils") or [], 1):
        if numero == f"C{n}":
            return c
    for k, o in enumerate(r.get("options") or [], 1):
        for n, c in enumerate(o.get("conseils") or [], 1):
            if numero == f"O{k}C{n}":
                return c
    return None


def donner(db: Session, user: User, calcul_id: int, numero: str, utile: bool, motif_code: str | None,
           precision: str = "") -> ConseilAvis:
    calcul = conseiller.lire(db, user, calcul_id)  # 404 pour un autre compte
    conseil = _conseil(calcul, numero) if calcul.etat == FINI else None
    if conseil is None:
        raise NotFoundError("Conseil introuvable.")
    if utile:
        motif_code, precision = None, ""
    elif motif_code not in MOTIFS_PAS_UTILE:
        raise BusinessRuleError("Choisissez pourquoi ce conseil n'est pas utile.")
    from app.modules.assistant_ia.base.normalisation import masquer_telephones

    precision = masquer_telephones((precision or "").strip())[:PRECISION_MAX]
    with atomic(db):
        avis = db.scalar(select(ConseilAvis).where(ConseilAvis.calcul_id == calcul.id, ConseilAvis.numero == numero))
        if avis is None:
            avis = ConseilAvis(calcul_id=calcul.id, numero=numero, cas=calcul.cas, action=conseil["action"],
                               exercice=calcul.exercice, utile=utile)
            db.add(avis)
        avis.utile, avis.motif_code, avis.precision = utile, motif_code, precision
        db.flush()
        # Journal anonyme : aucun acteur, aucun plan, aucun calcul.
        journaliser(db, None, "CONSEIL_AVIS", "conseil_avis", None, cas=calcul.cas, conseil=conseil["action"],
                    utile=utile, motif=motif_code, exercice=calcul.exercice)
    return avis


def du_calcul(db: Session, calcul: ConseilCalcul) -> dict:
    lignes = db.scalars(select(ConseilAvis).where(ConseilAvis.calcul_id == calcul.id)).all()
    return {a.numero: {"utile": a.utile, "motif_code": a.motif_code} for a in lignes}


def motifs(langue: str) -> list[dict]:
    i = 1 if langue == "ar" else 0
    return [{"code": k, "libelle": v[i]} for k, v in MOTIFS_PAS_UTILE.items()]


def statistiques(db: Session, user: User, langue: str = "fr") -> dict:
    """Comptes seulement (aucun compte, plan ni territoire) : pour améliorer les conseils. Administrateur et autorités
    qui lisent le tableau de bord."""
    if user.role_code != RoleCode.ADMIN and not user.has_permission(Perm.KPI_LIRE):
        raise PermissionDeniedError("Statistiques des avis réservées à l'administrateur et aux autorités.")
    i = 1 if langue == "ar" else 0
    resultat: dict = {}
    for mode, exercice in (("reel", False), ("exercice", True)):
        par_action: dict[str, dict] = {}
        for a in db.scalars(select(ConseilAvis).where(ConseilAvis.exercice.is_(exercice))).all():
            ligne = par_action.setdefault(a.action, {"action": a.action, "libelle": catalogue.libelle(a.action, langue),
                                                    "utiles": 0, "pas_utiles": 0, "motifs": {}})
            if a.utile:
                ligne["utiles"] += 1
            else:
                ligne["pas_utiles"] += 1
                motif = MOTIFS_PAS_UTILE.get(a.motif_code or "", (a.motif_code, a.motif_code))[i]
                ligne["motifs"][motif] = ligne["motifs"].get(motif, 0) + 1
        lignes = sorted(par_action.values(), key=lambda x: (-(x["utiles"] + x["pas_utiles"]), x["action"]))
        resultat[mode] = {"total": sum(x["utiles"] + x["pas_utiles"] for x in lignes),
                          "utiles": sum(x["utiles"] for x in lignes), "par_action": lignes}
    return resultat
