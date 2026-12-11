"""Une seule fonction « aujourd'hui » pour tout le cycle semestriel (OC-10).

- `date_reelle()` : la date du jour en Algérie (UTC+1, pas d'heure d'été). Les tests la remplacent.
- `aujourdhui(db)` : la date réelle, ou, si le serveur est lancé avec DEMO_HORLOGE=true, la date simulée enregistrée
  par l'administrateur (jamais en arrière : la plus grande des deux).
- `periode_en_cours(db)` : le semestre de `aujourdhui(db)`, et jamais avant le dernier semestre basculé.

Les autres fichiers appellent toujours `horloge.date_reelle()` / `horloge.aujourdhui(db)` par le module (pas de
`from … import date_reelle`), pour que le remplacement des tests s'applique partout.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, lazyload

from app.core.config import get_settings
from app.modules.designations import periodes as calc
from app.modules.designations.models import CycleOrsec, Periode

# Heure de l'Algérie (UTC+1 toute l'année) ; pas de zoneinfo (tzdata absent sous Windows).
ALGERIE = timezone(timedelta(hours=1))


def date_reelle() -> date:
    return datetime.now(ALGERIE).date()


def date_de(moment: datetime | None) -> date:
    """Date en Algérie d'un horodatage enregistré (UTC)."""
    if moment is None:
        return date_reelle()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(ALGERIE).date()


def mode_demo() -> bool:
    return bool(get_settings().demo_horloge)


def _inserer_sans_doublon(db: Session, modele, valeurs: dict, colonnes: list[str]) -> int:
    """INSERT … ON CONFLICT DO NOTHING (SQLite et PostgreSQL) : sûr avec plusieurs processus. Renvoie 1 si la ligne
    a été créée, 0 si elle existait déjà."""
    dialecte = db.get_bind().dialect.name
    fabrique = pg_insert if dialecte == "postgresql" else sqlite_insert
    resultat = db.execute(fabrique(modele).values(**valeurs).on_conflict_do_nothing(index_elements=colonnes))
    return resultat.rowcount or 0


def _valider_si_hors_transaction(db: Session) -> None:
    """Dans une unité de travail (`atomic`), la validation se fait à la fin ; ailleurs (lecture), tout de suite."""
    if not db.info.get("atomic_depth"):
        db.commit()


def cycle(db: Session) -> CycleOrsec:
    """La ligne unique du cycle (créée au premier besoin)."""
    ligne = db.get(CycleOrsec, 1)
    if ligne is None:
        _inserer_sans_doublon(db, CycleOrsec, {"id": 1, "horloge_avancee": False}, ["id"])
        _valider_si_hors_transaction(db)
        ligne = db.get(CycleOrsec, 1)
    return ligne


def verrouiller_cycle(db: Session) -> CycleOrsec:
    """Verrouille la ligne du cycle jusqu'à la fin de la transaction : sous PostgreSQL, les écritures de désignation
    et la bascule passent l'une après l'autre (SQLite sérialise déjà les écritures)."""
    cycle(db)
    # Sans jointure sur les périodes, et « FOR UPDATE OF cycle_orsec » : PostgreSQL refuse un FOR UPDATE sur le côté
    # facultatif d'une jointure externe (relations lazy="joined" ; t1-donnees-migration-1).
    stmt = (select(CycleOrsec).where(CycleOrsec.id == 1)
            .options(lazyload(CycleOrsec.periode_appliquee), lazyload(CycleOrsec.periode_initiale))
            .with_for_update(of=CycleOrsec).execution_options(populate_existing=True))
    return db.scalar(stmt)


def periode(db: Session, annee: int, semestre: int) -> Periode:
    """Le semestre (créé à la demande, jamais dans le seed)."""
    trouve = db.scalar(select(Periode).where(Periode.annee == annee, Periode.semestre == semestre))
    if trouve is not None:
        return trouve
    debut, fin = calc.bornes(annee, semestre)
    _inserer_sans_doublon(db, Periode, {"annee": annee, "semestre": semestre, "debut": debut, "fin": fin},
                          ["annee", "semestre"])
    _valider_si_hors_transaction(db)
    return db.scalar(select(Periode).where(Periode.annee == annee, Periode.semestre == semestre))


def periode_de(db: Session, d: date) -> Periode:
    return periode(db, *calc.semestre_de(d))


def aujourdhui(db: Session) -> date:
    reelle = date_reelle()
    if not mode_demo():
        return reelle
    simulee = cycle(db).date_simulee
    return max(reelle, simulee) if simulee else reelle


def periode_en_cours(db: Session) -> Periode:
    """Semestre d'aujourd'hui ; jamais avant le dernier semestre basculé (la bascule ne recule pas)."""
    cle = calc.semestre_de(aujourdhui(db))
    appliquee_id = cycle(db).periode_appliquee_id
    appliquee = db.get(Periode, appliquee_id) if appliquee_id else None
    if appliquee is not None and appliquee.cle > cle:
        return appliquee
    return periode(db, *cle)


def periode_prochaine(db: Session) -> Periode:
    en_cours = periode_en_cours(db)
    return periode(db, *calc.suivant(en_cours.annee, en_cours.semestre))


def fenetre_ouverte(db: Session) -> bool:
    return aujourdhui(db) >= periode_prochaine(db).fenetre_debut


def est_futur(db: Session, periode_id: int | None) -> bool:
    """Vrai pour un semestre qui commence après le semestre en cours (plan ORSEC préparé pour le prochain)."""
    if periode_id is None:
        return False
    p = db.get(Periode, periode_id)
    return p is not None and p.debut > periode_en_cours(db).debut
