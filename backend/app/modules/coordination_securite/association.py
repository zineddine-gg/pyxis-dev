"""Association automatique du module 2 « Sécurité et ordre public » à une alerte confirmée (OC-12 C5, D31).

Appelée par la confirmation de la Protection civile (`SignalementService.confirmer`), dans la même transaction. Choix
de l'application (aucun texte ne le prévoit) :

- le module 2 de la commune de l'incident est associé à chaque alerte confirmée, qu'il soit ou non dans la case
  « Intervention » du type de catastrophe ; la table « type → modules » (OC-11) n'est pas modifiée ;
- s'il est déjà dans cette case, il a déjà reçu « préparez-vous » : rien de plus (ni second routage ni seconde
  notification) ;
- sinon, son PCO reçoit l'alerte (routage « securite ») et une notification. Repli si la commune n'a pas de PCO du
  module 2 : celui de la commune la plus proche dans la wilaya (même règle que le routage, RG-O03). Sans PCO du
  module 2 dans la wilaya, la coordination est créée quand même (la Protection civile peut poser le périmètre) et
  le manque est journalisé ;
- le module 2 ne part pas pour autant sur le terrain : il part quand la Protection civile lui demande un renfort
  (circuit de l'OC-11 inchangé).

Ce fichier n'importe pas les services des signalements ni des interventions : il est importé par eux.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.coordination_securite.models import MODULE_SECURITE, CoordinationSecurite
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement
from app.modules.organismes.repository import ModuleRepository
from app.modules.signalements.models import Routage, Signalement
from app.modules.signalements.routage import alerter_module

# Motif du routage quand le module 2 est associé hors de la case « Intervention » du type.
MOTIF_ROUTAGE = "securite"


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _ligne(db: Session, signalement: Signalement) -> CoordinationSecurite | None:
    return db.scalar(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == signalement.id))


def _porte_sur(coordination: CoordinationSecurite, signalement: Signalement) -> bool:
    """Vrai si la coordination est bien celle de cette alerte. Une coordination associée avant la création de l'alerte
    est le reste d'une alerte supprimée dont l'identifiant a été repris (remise à zéro de la démonstration qui
    n'aurait pas vidé les tables de la coordination, SQLite ne vérifiant pas les clés étrangères)."""
    if coordination.signalement_id != signalement.id:
        return False
    if coordination.associe_le is None or signalement.cree_le is None:
        return True
    return _utc(coordination.associe_le) >= _utc(signalement.cree_le)


def coordination_de(db: Session, signalement: Signalement) -> CoordinationSecurite | None:
    """La coordination de l'alerte ; jamais celle d'une alerte supprimée qui portait le même identifiant."""
    coordination = _ligne(db, signalement)
    return coordination if coordination is not None and _porte_sur(coordination, signalement) else None


def associer_module_securite(db: Session, signalement: Signalement) -> CoordinationSecurite | None:
    """Associe le module 2 à l'alerte confirmée ; sans effet si c'est déjà fait (pas de doublon)."""
    deja = _ligne(db, signalement)
    retiree = None
    if deja is not None:
        if _porte_sur(deja, signalement):
            return deja
        # Reste d'une alerte supprimée : retiré avec son fil, qui ne doit pas apparaître sur cette alerte.
        retiree = deja.id
        db.delete(deja)
        db.flush()
    module = ModuleRepository(db).by_numero(MODULE_SECURITE)
    if module is None or signalement.commune_ref is None:
        return None
    # Jamais datée d'avant la création de l'alerte (horloge du serveur reculée) : elle passerait pour un reste.
    associe_le = datetime.now(UTC)
    if signalement.cree_le is not None:
        associe_le = max(associe_le, _utc(signalement.cree_le))
    coordination = CoordinationSecurite(signalement_id=signalement.id, module_id=module.id, associe_le=associe_le)
    db.add(coordination)
    db.flush()
    # Routages déjà faits vers le module 2 (case « Intervention » du type) : lus en base, la liste chargée avec le
    # signalement peut dater d'avant la confirmation.
    alertes = list(db.scalars(
        select(Routage).where(Routage.signalement_id == signalement.id, Routage.module_id == module.id)
    ))
    if alertes:
        destinataires, deja_alerte = sorted({r.destinataire_id for r in alertes}), True
    else:
        libelle = signalement.type_ref.libelle if signalement.type_ref else signalement.categorie
        dest = alerter_module(
            db, signalement, module, MOTIF_ROUTAGE,
            f"Alerte confirmée par la Protection civile : {libelle.lower()} à {signalement.commune} "
            f"({signalement.reference}). Votre module est associé pour la sécurité : périmètre partagé et échanges "
            "avec le PCO de la Protection civile.",
            Evenement.MODULE_SECURITE_ASSOCIE,
        )
        destinataires, deja_alerte = sorted({u.id for u in dest}), False
    journaliser(
        db, None, "MODULE_SECURITE_ASSOCIE", "signalement", signalement.id,
        coordination=coordination.id, destinataires=destinataires, deja_alerte=deja_alerte,
        sans_responsable=not destinataires, **({"coordination_retiree": retiree} if retiree is not None else {}),
    )
    return coordination
