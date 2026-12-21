"""Écriture et lecture du journal. Chaque opération métier y inscrit sa décision."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.envoi_courant import ENVOI_COURANT
from app.modules.auth.models import User
from app.modules.journal.fonctions import fonction_a_recopier
from app.modules.journal.models import Journal


def _plan_exercice(db: Session, objet_type: str, objet_id: int | None, plan_id: object) -> bool:
    from app.modules.plans.models import Plan

    if objet_type in ("signalement", "intervention", "affectation", "renfort", "mission", "demande") \
            and not isinstance(plan_id, int):
        # Lot 1 (18/12) : nature du signalement d'origine (ou de la demande), posée à sa création (plans/perimetre.py).
        from app.modules.plans.perimetre import marqueur_exercice_objet

        return marqueur_exercice_objet(db, objet_type, objet_id)
    pid = objet_id if objet_type == "plan" else plan_id
    if not isinstance(pid, int):
        return False
    plan = db.get(Plan, pid)
    return bool(plan is not None and plan.exercice)


# Suite 4, tâche 26 (loi 25-11 : données adéquates, pertinentes et limitées) : aucune adresse électronique dans
# le journal, quelle que soit l'action ; le compte est désigné par son identifiant (objet_id). Les clés qui nomment une
# adresse sont retirées et toute adresse restée dans une valeur (changements, motifs…) est remplacée.
ADRESSE = re.compile(r"[^\s@<>()\[\],;:\"']+@[^\s@<>()\[\],;:\"']+\.[A-Za-z]{2,}")
ADRESSE_RETIREE = "[adresse retirée]"
_CLES_ADRESSE = ("email", "e_mail", "courriel", "mail")


def _cle_adresse(cle: object) -> bool:
    return isinstance(cle, str) and any(mot in cle.lower() for mot in _CLES_ADRESSE)


def sans_adresse(valeur: object) -> object:
    """Copie de `valeur` sans adresse électronique (dictionnaires, listes et textes, à toute profondeur)."""
    if isinstance(valeur, dict):
        return {k: sans_adresse(v) for k, v in valeur.items() if not _cle_adresse(k)}
    if isinstance(valeur, (list, tuple)):
        return [sans_adresse(v) for v in valeur]
    if isinstance(valeur, str):
        return ADRESSE.sub(ADRESSE_RETIREE, valeur)
    return valeur


def journaliser(
    db: Session,
    acteur: User | None,
    action: str,
    objet_type: str,
    objet_id: int | None,
    **details: object,
) -> Journal:
    # OC-13 C4 (D40) : fonction de l'auteur au moment de l'action, pour la main courante du plan.
    if "fonction" not in details:
        details["fonction"] = fonction_a_recopier(action, acteur)
    # Suite 2 (relecture) : CONSIGNES.md veut que chaque action porte le marqueur d'exercice du plan quand il y en a un ;
    # une vingtaine d'actions sur un plan (évacuations, points de situation, relèvement, rappels…) l'oubliaient. Il est
    # posé ici pour toute action dont l'objet est un plan, ou qui nomme son plan (`plan=`), si l'appel ne l'a pas mis.
    if "exercice" not in details and _plan_exercice(db, objet_type, objet_id, details.get("plan")):
        details["exercice"] = True
    # Lot 1 (18/12) : journal horodaté de chaque exercice (il servira à la note du lot 4) : toute ligne d'exercice porte
    # l'exercice du programme annuel quand il est connu (signalement d'exercice, plan issu d'un exercice programmé).
    if details.get("exercice") and "exercice_id" not in details:
        from app.modules.plans.perimetre import exercice_id_objet

        exercice_id = exercice_id_objet(db, objet_type, objet_id, details.get("plan"))
        if exercice_id is not None:
            details["exercice_id"] = exercice_id
    # Suite 12, tâche 95 : action faite sans réseau (tout compte) : heure réelle et identifiant de l'action.
    envoi = ENVOI_COURANT.get()
    if envoi:
        for cle, valeur in envoi.items():
            details.setdefault(cle, valeur)
    entry = Journal(
        acteur_id=acteur.id if acteur else None,
        action=action,
        objet_type=objet_type,
        objet_id=objet_id,
        details=sans_adresse({k: v for k, v in details.items() if v is not None}),
    )
    db.add(entry)
    db.flush()
    return entry


class JournalService:
    def __init__(self, db: Session):
        self.db = db

    def list(
        self, action: str | None = None, objet_type: str | None = None, limit: int = 200, offset: int = 0
    ) -> list[Journal]:
        stmt = select(Journal)
        if action:
            stmt = stmt.where(Journal.action == action)
        if objet_type:
            stmt = stmt.where(Journal.objet_type == objet_type)
        return list(self.db.scalars(stmt.order_by(Journal.id.desc()).limit(limit).offset(offset)))
