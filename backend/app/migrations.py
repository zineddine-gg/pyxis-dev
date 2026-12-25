"""Migration des données vers l'ordre de changement n° 04, sans perte de données et idempotente.

- Comptes : les rôles retirés sont rattachés à un des huit rôles (tableau CORRESPONDANCE).
  Un compte de module sans commune est placé dans la commune chef-lieu de sa wilaya et signalé
  « à vérifier » dans le journal (action MIGRATION_OC04).
- Prévisionniste et exploitant de site : rôles gelés, comptes désactivés (pas supprimés).
- Signalements existants : catégorie C1 à C10 et commune déduites des anciens champs.
- Organismes existants : rattachés au module correspondant à leur ancien libellé.
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import AncienRole, RoleCode
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.organismes.models import Organisme
from app.modules.organismes.repository import ModuleRepository
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import type_of
from app.modules.territoires.repository import TerritoireRepository

log = logging.getLogger("cadm.migration")

# ancien rôle -> (nouveau rôle, numéro de module ; None = module de l'organisme du compte, sinon le 1)
CORRESPONDANCE: dict[str, tuple[RoleCode, int | None]] = {
    AncienRole.AGRICULTEUR: (RoleCode.CITOYEN, None),
    # Le gestionnaire traitait les signalements comme le compte générique « organisme » du sprint 1.
    AncienRole.GESTIONNAIRE: (RoleCode.RESPONSABLE_MODULE, 1),
    AncienRole.RESPONSABLE_PC: (RoleCode.RESPONSABLE_MODULE, 1),
    AncienRole.AGENT_PC: (RoleCode.AGENT_MODULE, 1),
    AncienRole.CHEF_ENGIN: (RoleCode.AGENT_MODULE, 1),
    AncienRole.RESPONSABLE_EVACUATIONS: (RoleCode.AGENT_MODULE, 1),
    AncienRole.POLICE: (RoleCode.AGENT_MODULE, 2),
    AncienRole.GENDARMERIE: (RoleCode.AGENT_MODULE, 2),
    AncienRole.RESPONSABLE_MEDICAL: (RoleCode.RESPONSABLE_MODULE, 3),
    AncienRole.MEDECIN_URGENTISTE: (RoleCode.AGENT_MODULE, 3),
    AncienRole.AGENT_FORESTIER: (RoleCode.AGENT_MODULE, 10),
    AncienRole.AGENT_ORGANISME: (RoleCode.AGENT_MODULE, None),
}
GELES = {AncienRole.PREVISIONNISTE, AncienRole.EXPLOITANT_SITE}

# Anciens libellés de module des organismes (sprint 2) -> numéro de module (fiche 06).
ANCIENS_MODULES = {
    "Secours, sauvetage et évacuation": 1,
    "Sécurité et ordre public": 2,
    "Prise en charge hospitalière et psychologique": 3,
    "Communication": 4,
    "Solidarité": 5,
    "Énergie": 6,
    "Hébergement": 7,
    "Travaux publics": 8,
    "Eau potable": 9,
    "Matériels et équipements": 10,
    "Veille et prévision": 10,
    "Liaisons et télécommunications": 11,
    "Transports": 12,
    "Expertises": 13,
    "Autorité et coordination": 4,
}


def migrer(db: Session) -> list[dict]:
    """Renvoie la liste des comptes migrés (pour le rapport)."""
    _organismes(db)
    rapport = _comptes(db)
    _signalements(db)
    _propositions_retirees(db)
    _periodes(db)
    _alertes_sans_protection_civile(db)
    db.commit()
    return rapport


def _alertes_sans_protection_civile(db: Session) -> None:
    """OC-11 : seule la Protection civile confirme ou rejette. Un signalement encore « non vérifié », envoyé avant à un
    autre module seulement (santé, par exemple), lui est transmis pour ne pas rester bloqué. Idempotent."""
    from app.modules.signalements.referentiels import Statut
    from app.modules.signalements.routage import MODULE_SECOURS, router_signalement

    transmis = 0
    for signalement in db.scalars(select(Signalement).where(
            Signalement.statut == Statut.NON_VERIFIE, Signalement.principal_id.is_(None))):
        if not any(r.module.numero == MODULE_SECOURS for r in signalement.routages):
            transmis += bool(router_signalement(db, signalement))
    if transmis:
        log.info("OC-11 : %s signalement(s) à vérifier transmis à la Protection civile.", transmis)
    db.flush()


def _periodes(db: Session) -> None:
    """OC-10 : rattache à leur semestre ORSEC les plans existants (idempotent : seulement periode_id vide).
    Plan rédigé en rédaction, soumis ou en vigueur → semestre en cours ; archivé → semestre de son ouverture ;
    plan déclenché → semestre de son déclenchement."""
    from app.modules.designations import horloge
    from app.modules.plans.models import Plan
    from app.modules.redaction.models import PlanOrsec

    sans = list(db.scalars(select(PlanOrsec).where(PlanOrsec.periode_id.is_(None))))
    declenches = list(db.scalars(select(Plan).where(Plan.periode_id.is_(None))))
    if not sans and not declenches:
        return
    en_cours = horloge.periode_en_cours(db)
    for plan in sans:
        if plan.etat == "archive":
            plan.periode_id = horloge.periode_de(db, horloge.date_de(plan.ouvert_le)).id
        else:
            plan.periode_id = en_cours.id
    for plan in declenches:
        plan.periode_id = horloge.periode_de(db, horloge.date_de(plan.declenche_le)).id
    db.flush()
    log.info("OC-10 : %d plan(s) ORSEC et %d plan(s) déclenché(s) rattachés à leur semestre.", len(sans), len(declenches))


def _propositions_retirees(db: Session) -> None:
    """Sprint 3 (EQ02-144) : plus de proposition automatique. Celles encore en attente sont annulées
    (gardées en base, journalisées) ; l'autorité reste libre de déclencher elle-même."""
    from app.modules.plans.models import DemandeDeclenchement

    for demande in db.scalars(
        select(DemandeDeclenchement).where(
            DemandeDeclenchement.origine == "proposition_auto", DemandeDeclenchement.etat == "en_attente"
        )
    ):
        demande.etat = "annulee"
        journaliser(db, None, "DEMANDE_ANNULEE", "demande", demande.id, raison="proposition automatique retirée")
    db.flush()


def _organismes(db: Session) -> None:
    modules = ModuleRepository(db)
    for organisme in db.scalars(select(Organisme).where(Organisme.module_id.is_(None))):
        numero = ANCIENS_MODULES.get(organisme.module)
        module = modules.by_numero(numero) if numero else None
        if module is not None:
            organisme.module_id = module.id
    db.flush()


def _comptes(db: Session) -> list[dict]:
    territoires = TerritoireRepository(db)
    modules = ModuleRepository(db)
    anciens = {r.value for r in AncienRole}
    rapport = []
    for user in db.scalars(select(User).where(User.role_code.in_(anciens))):
        ancien = user.role_code
        if ancien in GELES:
            if user.actif:
                user.actif = False
                rapport.append({"email": user.email, "ancien": ancien, "nouveau": "gelé (désactivé)", "a_verifier": False})
                journaliser(db, None, "MIGRATION_OC04", "utilisateur", user.id, ancien_role=ancien, gele=True)
            continue

        nouveau, numero = CORRESPONDANCE[AncienRole(ancien)]
        entry = {"email": user.email, "compte_id": user.id, "ancien": ancien, "nouveau": nouveau.value,
                 "a_verifier": False}
        if nouveau == RoleCode.CITOYEN:
            user.role_code = nouveau
        else:
            if numero is None:
                numero = user.organisme.module_ref.numero if user.organisme and user.organisme.module_ref else 1
            module = modules.by_numero(numero)
            commune = user.territoire if user.territoire and user.territoire.type == "commune" else None
            if commune is None:
                # Pas de commune : chef-lieu de la wilaya du compte (ou de son organisme), à vérifier.
                base = user.territoire or (user.organisme.territoire if user.organisme else None)
                wilaya = territoires.wilaya_of(base) if base else _wilaya_par_defaut(territoires)
                commune = territoires.chef_lieu(wilaya) if wilaya else None
                entry["a_verifier"] = True
            user.role_code = nouveau
            user.module_id = module.id if module else None
            user.territoire_id = commune.id if commune else None
            user.disponible = False
            entry.update(module=numero, commune=commune.nom if commune else None)
        rapport.append(entry)
        journaliser(db, None, "MIGRATION_OC04", "utilisateur", user.id, **{k: v for k, v in entry.items() if k != "email"})
    db.flush()
    # Suite 3, tâche 21 : pas d'adresse e-mail dans le journal du serveur (le rapport renvoyé la garde pour l'admin).
    for entry in rapport:
        log.warning("Migration OC-04 : %s", {k: v for k, v in entry.items() if k != "email"})
    return rapport


def _wilaya_par_defaut(territoires: TerritoireRepository):
    """La wilaya de la plateforme (Béjaïa, code 06), sinon la première wilaya qui a des communes."""
    bejaia = territoires.by_code("06", "wilaya")
    if bejaia is not None:
        return bejaia
    return next((w for w in territoires.list("wilaya") if territoires.chef_lieu(w)), None)


def _signalements(db: Session) -> None:
    territoires = TerritoireRepository(db)
    modules = ModuleRepository(db)
    for signalement in db.scalars(select(Signalement).where(Signalement.type_code.is_(None))):
        code = type_of(signalement.categorie)
        if code and modules.get_type(code):
            signalement.type_code = code
    for signalement in db.scalars(select(Signalement).where(Signalement.commune_id.is_(None))):
        commune = territoires.find(signalement.commune, "commune")
        if commune is None and signalement.latitude is not None and signalement.longitude is not None:
            commune = territoires.nearest_commune(signalement.latitude, signalement.longitude)
        if commune is not None:
            signalement.commune_id = commune.id
    db.flush()
