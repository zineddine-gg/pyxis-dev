"""Routage des signalements (RG-O02, RG-O03, RG-O18 ; chaîne revue par l'OC-11).

1. Le signalement part à la Protection civile seule (PCO du module 1, dans la commune de l'incident) : elle dit si
   l'alerte est vraie ou fausse.
2. Vraie : tous les autres modules de la case « Intervention » du type sont alertés et se préparent. Fausse : personne
   d'autre n'est dérangé.
3. Ils ne partent que si la Protection civile leur demande un renfort (module renforts).

Repli si la commune n'a pas de PCO pour un module : le PCO de ce module le plus proche dans la wilaya. Le président de
l'APC, le wali et le ministre ne reçoivent rien à ce stade, et le PCF ne traite pas les alertes des citoyens.
"""

from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.signalements.models import Routage, Signalement
from app.modules.signalements.repository import SignalementRepository
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository, distance_km

MODULE_SECOURS = 1  # « Secours, sauvetage et évacuation » : dernier recours du routage


def _plus_proches(commune: Territoire, candidats: list[User]) -> list[User]:
    """Les PCO de la commune la plus proche de celle de l'incident."""
    candidats = [u for u in candidats if u.territoire is not None]
    if not candidats:
        return []
    proche = min(distance_km(commune, u.territoire) for u in candidats)
    return [u for u in candidats if distance_km(commune, u.territoire) == proche]


def destinataires_module(db: Session, module: Module, commune: Territoire) -> list[User]:
    """PCO du module dans la commune, sinon le repli de la règle RG-O03 (PCO le plus proche)."""
    users = UserRepository(db)
    dest = users.active({RoleCode.RESPONSABLE_MODULE}, {module.id}, {commune.id})
    if dest:
        return dest
    territoires = TerritoireRepository(db)
    wilaya = territoires.wilaya_of(commune)
    if wilaya is None:
        return []
    communes = territoires.descendant_ids(wilaya)
    dest = _plus_proches(commune, users.active({RoleCode.RESPONSABLE_MODULE}, {module.id}, communes))
    if dest:
        return dest
    secours = ModuleRepository(db).by_numero(MODULE_SECOURS)
    if secours is None or secours.id == module.id:
        return []
    return _plus_proches(commune, users.active({RoleCode.RESPONSABLE_MODULE}, {secours.id}, communes))


def pco_du_module(db: Session, module: Module, commune: Territoire | None) -> list[User]:
    """PCO du module demandé (commune, sinon le plus proche), sans le repli sur la Protection civile."""
    if commune is None:
        return []
    return [u for u in destinataires_module(db, module, commune) if u.module_id == module.id]


def alerter_module(
    db: Session, signalement: Signalement, module: Module, motif: str, message: str, evenement: Evenement
) -> list[User]:
    """Crée les routages et les notifications d'une alerte de module (motif : premier_envoi, confirmation ou appui)."""
    commune = signalement.commune_ref
    if commune is None:
        return []
    repo = SignalementRepository(db)
    dest = destinataires_module(db, module, commune) if motif == "premier_envoi" else pco_du_module(db, module, commune)
    for user in dest:
        repo.add_routage(Routage(signalement_id=signalement.id, module_id=module.id, destinataire_id=user.id, motif=motif))
    notifier(
        db,
        dest,
        evenement,
        message,
        "signalement",
        signalement.id,
    )
    return dest


def router_signalement(db: Session, signalement: Signalement) -> list[User]:
    """Premier envoi : la Protection civile seule, quel que soit le type de catastrophe."""
    secours = ModuleRepository(db).by_numero(MODULE_SECOURS)
    if secours is None:
        return []
    libelle = signalement.type_ref.libelle if signalement.type_ref else signalement.categorie
    message = f"Nouveau signalement {signalement.reference} : {libelle.lower()} à {signalement.commune}. Vraie ou fausse alerte ?"
    notified = alerter_module(db, signalement, secours, "premier_envoi", message, Evenement.NOUVEAU_SIGNALEMENT)
    journaliser(
        db, None, "SIGNALEMENT_ROUTE", "signalement", signalement.id,
        modules=[secours.numero], destinataires=sorted({u.id for u in notified}),
    )
    return notified


def alerter_modules_intervention(db: Session, signalement: Signalement) -> list[Module]:
    """Alerte confirmée : tous les autres modules de la case « Intervention » du type se préparent."""
    modules = ModuleRepository(db).modules_for(signalement.type_code, "urgence") if signalement.type_code else []
    libelle = signalement.type_ref.libelle if signalement.type_ref else signalement.categorie
    prevenus, sans_pco = [], []
    for module in modules:
        if module.numero == MODULE_SECOURS:
            continue
        dest = alerter_module(
            db, signalement, module, "confirmation",
            f"Alerte confirmée par la Protection civile : {libelle.lower()} à {signalement.commune} "
            f"({signalement.reference}). Préparez vos équipes : vous partez si elle vous demande un renfort.",
            Evenement.ALERTE_CONFIRMEE,
        )
        (prevenus if dest else sans_pco).append(module)
    journaliser(
        db, None, "MODULES_ALERTES", "signalement", signalement.id,
        modules=[m.numero for m in prevenus], sans_responsable=[m.numero for m in sans_pco],
    )
    return prevenus
