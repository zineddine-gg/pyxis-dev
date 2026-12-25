"""Suite 4, tâche 27 (loi 25-11 : données conservées « pendant une durée n'excédant pas celle nécessaire ») :
effacement et anonymisation à la fin des durées de conservation réglées par l'administrateur (`Parametres`).

- Signalements terminés (maîtrisés, clos ou rejetés) depuis plus longtemps que la durée : texte, motif de la décision,
  adresse et photo effacés, position arrondie au centième de degré (environ 1 km), comme les copies exactes de cette
  position (périmètre de sécurité, point de rendez-vous) ; la catégorie, la commune, la date et le nombre de personnes
  restent pour les statistiques. La durée part de la fin de la dernière intervention, sinon de la création. Un
  signalement dont une intervention est encore en cours n'est pas terminé. Compte effacé : ses signalements gardés pour
  un plan ou une intervention sont anonymisés dès que ce plan ou cette intervention est fini, sans attendre la durée ;
  de même celui qui porte une alerte encore ouverte, partagée avec d'autres témoins (il donne le lieu aux secours), au
  plus 72 heures après le dernier témoin.
- Comptes de citoyens sans connexion depuis la durée : anonymisés (nom, adresse électronique, téléphones, commune),
  désactivés, leurs notifications supprimées et leurs signalements anonymisés.
- Journal : lignes plus anciennes que la durée supprimées.
- Journal d'accès du serveur (adresses IP), quand il est écrit dans un dossier (`JOURNAL_ACCES_DOSSIER`) : fichiers
  plus anciens que la durée supprimés.

Jamais effacé tant qu'un plan (crise ou exercice) n'est pas levé : les signalements de son territoire, les lignes du
journal qui le nomment et toutes celles écrites depuis son déclenchement. Les durées par défaut et ces règles sont des
choix de l'application.
"""

from __future__ import annotations

import re
import secrets
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.config import get_settings
from app.core.database import atomic
from app.core.securite_http import FICHIER_ACCES
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.interventions.models import ACTIVES, Intervention
from app.modules.journal.models import Journal, JournalPurge
from app.modules.journal.service import journaliser
from app.modules.notifications.models import Notification
from app.modules.plans.models import Plan
from app.modules.plans.repository import PlanRepository
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import Statut
from app.modules.territoires.models import Territoire

NOM_EFFACE = "Compte effacé"
DOMAINE_EFFACE = "compte-efface.invalid"
# « Maîtrisé » : état d'un vrai signalement à la fin de l'intervention (« clos » ne vient que de la fin d'un exercice).
STATUTS_FINAUX = (Statut.MAITRISE, Statut.CLOS, Statut.REJETE)
MOIS = timedelta(days=30)
LOT = 500


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _aware(valeur: datetime | None) -> datetime | None:
    """SQLite rend des dates sans fuseau : elles sont en UTC."""
    if valeur is not None and valeur.tzinfo is None:
        return valeur.replace(tzinfo=UTC)
    return valeur


def plans_non_leves(db: Session) -> list[Plan]:
    return list(db.scalars(select(Plan).where(Plan.etat != "leve")))


def communes_protegees(db: Session, exercice: bool | None = None) -> set[int]:
    """Communes couvertes par un plan non levé (le plan de la commune, ou celui de sa wilaya). Lot 1 (18/12) :
    `exercice` garde seulement les plans de cette nature (un plan d'exercice ne protège pas les vrais signalements)."""
    communes: set[int] = set()
    for plan in plans_non_leves(db):
        if exercice is not None and bool(plan.exercice) != exercice:
            continue
        territoire = db.get(Territoire, plan.territoire_id)
        if territoire is None:
            continue
        if territoire.type == "commune":
            communes.add(territoire.id)
        else:
            communes |= set(db.scalars(select(Territoire.id).where(Territoire.parent_id == territoire.id)))
    return communes


def _photos() -> Path:
    return get_settings().upload_dir


def _arrondir_copies_position(db: Session, signalement: Signalement) -> None:
    """Le périmètre de sécurité et le point de rendez-vous d'un renfort sont souvent la position même du signalement :
    ces copies exactes sont arrondies avec elle. Un point choisi ailleurs par la Protection civile ne change pas."""
    from app.modules.coordination_securite.models import CoordinationSecurite

    exacte = (signalement.latitude, signalement.longitude)
    if None in exacte:
        return
    arrondie = tuple(round(v, 2) for v in exacte)
    for c in db.scalars(select(CoordinationSecurite).where(CoordinationSecurite.signalement_id == signalement.id)):
        if (c.perimetre_lat, c.perimetre_lng) == exacte:
            c.perimetre_lat, c.perimetre_lng = arrondie
    for intervention in signalement.interventions:
        for appui in intervention.appuis:
            if (appui.rdv_lat, appui.rdv_lng) == exacte:
                appui.rdv_lat, appui.rdv_lng = arrondie


def anonymiser_signalement(db: Session, signalement: Signalement, maintenant: datetime | None = None) -> None:
    if signalement.anonymise_le is not None:
        return
    if signalement.photo_fichier:
        dossier = _photos().resolve()
        chemin = (dossier / signalement.photo_fichier).resolve()
        if chemin.parent == dossier:
            chemin.unlink(missing_ok=True)
    # Suite 5, tâche 33 : l'analyse de la photo et l'avis de la Protection civile partent avec la photo.
    from app.modules.analyse_photo.service import effacer_pour

    effacer_pour(db, signalement.id)
    signalement.photo_fichier = None
    signalement.description = ""
    signalement.motif_decision = None
    # Suite 7, tâche 49 : la précision dictée d'une correction du type peut citer l'auteur ; elle part aussi.
    for correction in signalement.corrections_type:
        correction.precision = ""
    signalement.adresse = None
    _arrondir_copies_position(db, signalement)
    if signalement.latitude is not None:
        signalement.latitude = round(signalement.latitude, 2)
    if signalement.longitude is not None:
        signalement.longitude = round(signalement.longitude, 2)
    signalement.anonymise_le = maintenant or _maintenant()


def _porte_une_carte_ouverte(db: Session, s: Signalement, maintenant: datetime) -> bool:
    """Signalement principal d'une alerte encore ouverte que d'autres personnes ont aussi signalée : sa position et sa
    photo servent aux secours. Il est anonymisé dès la fin de l'alerte, ou quand plus personne ne peut la rejoindre (une
    alerte jamais traitée ne garde pas ses données pour toujours)."""
    from app.modules.signalements.groupes import REGLES

    if s.statut in STATUTS_FINAUX or s.principal_id is not None:
        return False
    dernier = db.scalar(select(func.max(Signalement.cree_le)).where(Signalement.principal_id == s.id))
    return dernier is not None and _aware(dernier) > maintenant - timedelta(hours=max(r.heures for r in REGLES.values()))


def _effacer_nom_des_avis(db: Session, user: User) -> None:
    """Avis « fausses alertes volontaires » reçus par les administrateurs : ils citent la personne."""
    if not user.nom_complet.strip():
        return
    nom = re.compile(rf"(?<!\w){re.escape(user.nom_complet)}(?!\w)")
    for avis in db.scalars(select(Notification).where(
            Notification.evenement == "FAUX_SIGNALEMENTS", Notification.message.contains(user.nom_complet, autoescape=True))):
        avis.message = nom.sub(NOM_EFFACE, avis.message)


def anonymiser_compte(db: Session, user: User, maintenant: datetime | None = None) -> int:
    """Efface les données personnelles du compte et anonymise ses signalements ; renvoie le nombre de signalements
    gardés parce qu'un plan non levé couvre leur commune ou qu'une intervention est en cours (les secours ont besoin du
    lieu). La purge les anonymise dès la levée du plan et la fin de l'intervention."""
    from app.modules.donnees_personnelles.models import DemandeDroits

    maintenant = maintenant or _maintenant()
    protegees = communes_protegees(db)
    gardes = 0
    for signalement in db.scalars(select(Signalement).where(Signalement.auteur_id == user.id)):
        principal = db.get(Signalement, signalement.principal_id) if signalement.principal_id else signalement
        if (
            signalement.commune_id in protegees
            or any(i.active for i in (principal or signalement).interventions)
            or _porte_une_carte_ouverte(db, signalement, maintenant)
        ):
            gardes += 1
        else:
            anonymiser_signalement(db, signalement, maintenant)
    _effacer_nom_des_avis(db, user)
    user.nom_complet = NOM_EFFACE
    user.email = f"compte-{user.id}@{DOMAINE_EFFACE}"
    user.telephone = user.telephone2 = user.telephone_fixe = None
    user.territoire_id = None
    user.mot_de_passe_hash = hash_password(secrets.token_urlsafe(24))
    user.actif = False
    user.anonymise_le = maintenant
    db.execute(delete(Notification).where(Notification.destinataire_id == user.id))
    db.execute(update(DemandeDroits).where(DemandeDroits.demandeur_id == user.id).values(precision=None))
    # Suite 7, tâche 51 : cachet et signature du profil effacés (les copies figées sur un plan approuvé ou visé
    # restent : elles font partie de l'acte).
    from app.modules.cachets.models import ImageAutorite
    from app.modules.cachets.service import stockage

    fichiers = [i.fichier for i in db.scalars(select(ImageAutorite).where(ImageAutorite.user_id == user.id))]
    db.execute(delete(ImageAutorite).where(ImageAutorite.user_id == user.id))
    db.flush()
    for nom in fichiers:
        stockage().delete(nom)
    return gardes


def purger_signalements(db: Session, mois: int, maintenant: datetime) -> int:
    limite = maintenant - mois * MOIS
    # Lot 1 : un signalement est protégé par un plan de même nature que lui (réel ou exercice).
    protegees = {False: communes_protegees(db, exercice=False), True: communes_protegees(db, exercice=True)}
    n = 0
    fin_reelle = select(func.max(Intervention.fin)).where(
        Intervention.signalement_id == func.coalesce(Signalement.principal_id, Signalement.id)
    ).correlate(Signalement).scalar_subquery()
    en_cours = select(Intervention.id).where(
        # Regroupement : l'intervention est sur le signalement principal de la carte.
        Intervention.signalement_id == func.coalesce(Signalement.principal_id, Signalement.id),
        Intervention.etat.in_(ACTIVES)).correlate(Signalement).exists()
    stmt = select(Signalement).where(
        Signalement.anonymise_le.is_(None), ~en_cours,
        or_(
            and_(Signalement.statut.in_(STATUTS_FINAUX), func.coalesce(fin_reelle, Signalement.cree_le) < limite),
            Signalement.auteur_id.in_(select(User.id).where(User.anonymise_le.is_not(None))),
        ),
    )
    # Décision écrite après l'anonymisation (alerte encore ouverte à ce moment) : le motif peut citer une personne.
    for exercice, communes in protegees.items():
        db.execute(
            update(Signalement)
            .where(Signalement.anonymise_le.is_not(None), Signalement.motif_decision.is_not(None), ~en_cours,
                   Signalement.exercice.is_(True) if exercice else Signalement.exercice.is_not(True),
                   Signalement.commune_id.not_in(communes))
            .values(motif_decision=None)
        )
    for signalement in db.scalars(stmt):
        if (signalement.commune_id in protegees[bool(signalement.exercice)]
                or _porte_une_carte_ouverte(db, signalement, maintenant)):
            continue
        anonymiser_signalement(db, signalement, maintenant)
        n += 1
    return n


def purger_comptes(db: Session, mois: int, maintenant: datetime) -> int:
    citoyens = select(User).where(User.role_code == RoleCode.CITOYEN, User.anonymise_le.is_(None))
    # Compte sans date de connexion (créé avant la tâche 27) : la durée part d'aujourd'hui.
    db.execute(
        update(User)
        .where(User.role_code == RoleCode.CITOYEN, User.anonymise_le.is_(None), User.derniere_connexion_le.is_(None))
        .values(derniere_connexion_le=maintenant)
    )
    limite = maintenant - mois * MOIS
    n = 0
    for user in db.scalars(citoyens.where(User.derniere_connexion_le < limite)):
        anonymiser_compte(db, user, maintenant)
        journaliser(db, None, "COMPTE_ANONYMISE", "utilisateur", user.id, cause="inactivite", duree_mois=mois)
        n += 1
    return n


def _lignes_gardees(db: Session) -> tuple[set[int], datetime | None]:
    plans = plans_non_leves(db)
    depuis = min((_aware(p.declenche_le) for p in plans), default=None)
    return {p.id for p in plans}, depuis


def purger_journal(db: Session, mois: int, maintenant: datetime) -> int:
    avant = maintenant - mois * MOIS
    actifs, depuis = _lignes_gardees(db)
    if depuis is not None and depuis < avant:
        avant = depuis
    candidats = db.execute(
        select(Journal.id, Journal.objet_type, Journal.objet_id, Journal.details).where(Journal.date < avant)
    ).all()
    ids = [
        ligne.id for ligne in candidats
        if not (ligne.objet_type == "plan" and ligne.objet_id in actifs)
        and not (isinstance(ligne.details, dict) and ligne.details.get("plan") in actifs)
    ]
    if not ids:
        return 0
    purge = JournalPurge(avant=avant, en_cours=True)
    db.add(purge)
    db.flush()
    for i in range(0, len(ids), LOT):
        lot = ids[i:i + LOT]
        db.execute(delete(Journal).where(Journal.id.in_(lot)).execution_options(synchronize_session=False))
    purge.en_cours = False
    purge.supprimees = len(ids)
    db.flush()
    journaliser(db, None, "JOURNAL_PURGE", "journal", None, supprimees=len(ids), avant=avant.isoformat(),
                duree_mois=mois)
    return len(ids)


def purger_journal_acces(jours: int, maintenant_ts: float | None = None) -> int:
    dossier = get_settings().journal_acces_dossier
    if dossier is None or not Path(dossier).is_dir():
        return 0
    limite = (maintenant_ts or time.time()) - jours * 86400
    n = 0
    for fichier in Path(dossier).glob(f"{FICHIER_ACCES}.*"):
        if fichier.is_file() and fichier.stat().st_mtime < limite:
            fichier.unlink(missing_ok=True)
            n += 1
    return n


def purger(db: Session, maintenant: datetime | None = None) -> dict[str, int]:
    maintenant = maintenant or _maintenant()
    with atomic(db):
        params = PlanRepository(db).parametres()
        resultat = {
            "signalements": purger_signalements(db, params.duree_signalements_mois, maintenant),
            "comptes": purger_comptes(db, params.duree_comptes_inactifs_mois, maintenant),
            "journal": purger_journal(db, params.duree_journal_mois, maintenant),
        }
        # Empreintes des comptes bannis (auth/bannissement.py) : même durée que les comptes inactifs.
        from app.modules.auth.bannissement import purger_identifiants

        purger_identifiants(db, maintenant - params.duree_comptes_inactifs_mois * MOIS)
        jours = params.duree_ip_journal_acces_jours
    resultat["journal_acces"] = purger_journal_acces(jours, maintenant.timestamp())
    return resultat
