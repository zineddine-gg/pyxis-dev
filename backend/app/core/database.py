"""Accès à la base : moteur SQLAlchemy, sessions, transactions et classe de base des modèles."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy import DateTime, Engine, create_engine, event, inspect, text
from sqlalchemy.types import Text, TypeDecorator, UserDefinedType
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, attributes, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


class SafeGeometry(TypeDecorator):
    """Supporte PostGIS Geometry sous PostgreSQL et bascule en TEXT sous SQLite pour les tests."""

    impl = Text
    cache_ok = True

    def __init__(self, geometry_type: str = "GEOMETRY", srid: int = 4326):
        super().__init__()
        self.geometry_type = geometry_type
        self.srid = srid

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            try:
                from geoalchemy2 import Geometry

                return dialect.type_descriptor(Geometry(geometry_type=self.geometry_type, srid=self.srid))
            except ImportError:
                return dialect.type_descriptor(Text())
        return dialect.type_descriptor(Text())


class VectorType(UserDefinedType):
    """Stocke des vecteurs embeddings comme TEXT pour la compatibilité multi-BDD.
    pgvector n'est installé que dans le container ai-db, pas dans db.
    Ce type bascule systématiquement en TEXT pour éviter les erreurs de type manquants.
    """

    cache_ok = True

    def __init__(self, dim: int = 384):
        self.dim = dim

    def get_col_spec(self, **kw):
        # Retourne toujours TEXT car pgvector n'est pas dans le container db
        return "TEXT"

    def bind_processor(self, dialect):
        def process(value):
            if value is None:
                return None
            if isinstance(value, (list, tuple)):
                return f"[{','.join(str(x) for x in value)}]"
            return str(value)

        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                cleaned = value.strip("[]")
                return [float(x) for x in cleaned.split(",")] if cleaned else []
            return value

        return process

def _dates_en_utc(target: Base, *_: object) -> None:
    """SQLite oublie le fuseau des dates : toutes sont enregistrées en UTC, on le leur rend à la lecture.

    Sans cela, l'API renvoie « 08:06 » au lieu de « 08:06Z » et le navigateur l'affiche comme une heure locale
    (une heure de décalage en Algérie). PostgreSQL rend déjà des dates avec fuseau : rien ne change.
    """
    for colonne in target.__table__.columns:
        if isinstance(colonne.type, DateTime) and colonne.type.timezone:
            valeur = target.__dict__.get(colonne.key)
            if isinstance(valeur, datetime) and valeur.tzinfo is None:
                attributes.set_committed_value(target, colonne.key, valeur.replace(tzinfo=UTC))


event.listen(Base, "load", _dates_en_utc, propagate=True)
event.listen(Base, "refresh", _dates_en_utc, propagate=True)


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def configure(url: str) -> Engine:
    """Crée le moteur. Les tests l'appellent avec une base SQLite en mémoire."""
    global _engine, _session_factory
    settings = get_settings()
    # Suite 4, tâche 30 : taille et attente du réservoir de connexions réglables (DB_POOL_SIZE, DB_MAX_OVERFLOW,
    # DB_POOL_TIMEOUT).
    options: dict = {
        "pool_pre_ping": True,
        "pool_size": settings.db_pool_size,
        "max_overflow": settings.db_max_overflow,
        "pool_timeout": settings.db_pool_timeout,
    }
    if url.startswith("sqlite"):
        options = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url:
            options["poolclass"] = StaticPool
    _engine = create_engine(url, **options)
    _session_factory = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        configure(get_settings().database_url)
    assert _engine is not None
    return _engine


def new_session() -> Session:
    get_engine()
    assert _session_factory is not None
    return _session_factory()


def get_db() -> Iterator[Session]:
    session = new_session()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def atomic(db: Session) -> Iterator[None]:
    """Unité de travail : tout est validé à la fin du bloc le plus externe, ou tout est annulé.

    Les services métier s'appellent entre eux (traiter une demande déclenche un plan, qui évalue
    l'escalade…) : seuls les blocs externes valident, les blocs imbriqués s'y joignent.
    """
    depth = db.info.get("atomic_depth", 0)
    db.info["atomic_depth"] = depth + 1
    try:
        yield
        if depth == 0:
            db.commit()
    except BaseException:
        if depth == 0:
            db.rollback()
        raise
    finally:
        db.info["atomic_depth"] = depth


def ensure_database_exists(url: str) -> None:
    """Sur PostgreSQL, crée la base cible si elle est absente (évite une étape dans pgAdmin)."""
    parsed = make_url(url)
    if not parsed.drivername.startswith("postgresql") or not parsed.database:
        return
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": parsed.database}
            ).scalar()
            if not exists:
                try:
                    conn.execute(text(f'CREATE DATABASE "{parsed.database}"'))
                except Exception:
                    # Suite 4, tâche 30 : plusieurs processus démarrent ensemble ; un autre l'a peut-être créée.
                    if not conn.execute(
                        text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": parsed.database}
                    ).scalar():
                        raise
    finally:
        admin.dispose()


# Suite 4, tâche 30 : numéros des verrous consultatifs de PostgreSQL (choix de l'application, propres à CADM).
VERROU_DEMARRAGE = 4_341_301
VERROU_TACHES = 4_341_302
# Suite 5, tâche 33 : verrou à part pour la tâche de fond de l'analyse des photos (elle peut durer plusieurs minutes et
# ne doit pas retarder les relances et rappels) ; même méthode que VERROU_TACHES.
VERROU_ANALYSES_PHOTO = 4_341_305
# Suite 6, tâche 43 : file d'attente des conseils de l'IA, un seul processus la traite à la fois (même méthode).
VERROU_CONSEILS = 4_341_306


@contextmanager
def verrou_demarrage() -> Iterator[None]:
    """Suite 4, tâche 30 : avec plusieurs processus `uvicorn`, un seul à la fois prépare la base au démarrage
    (tables, colonnes ajoutées, données de référence). Verrou consultatif de PostgreSQL, attendu ; rien ailleurs."""
    engine = get_engine()
    if engine.dialect.name != "postgresql":
        yield
        return
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:cle)"), {"cle": VERROU_DEMARRAGE})
        conn.commit()
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:cle)"), {"cle": VERROU_DEMARRAGE})
            conn.commit()


class VerrouTaches:
    """Suite 4, tâche 30 : les tâches de fond (relances, rappels, bascule) tournent dans un seul des processus
    `uvicorn`. Le processus qui obtient le verrou consultatif le garde sur une connexion à lui (hors du réservoir) ;
    les autres réessaient à chaque tour, et l'un d'eux reprend si ce processus s'arrête. Sans PostgreSQL (SQLite, un
    seul processus) : toujours tenu."""

    def __init__(self, cle: int = VERROU_TACHES) -> None:
        self._cle = cle
        self._moteur: Engine | None = None
        self._connexion = None

    def tenir(self) -> bool:
        engine = get_engine()
        if engine.dialect.name != "postgresql":
            return True
        if self._connexion is not None:
            try:
                self._connexion.execute(text("SELECT 1"))
                self._connexion.commit()
                return True
            except Exception:
                self.lacher()
        try:
            if self._moteur is None:
                from sqlalchemy.pool import NullPool

                self._moteur = create_engine(engine.url, poolclass=NullPool)
            connexion = self._moteur.connect()
            obtenu = connexion.execute(text("SELECT pg_try_advisory_lock(:cle)"), {"cle": self._cle}).scalar()
            connexion.commit()
        except Exception:
            return False
        if obtenu:
            self._connexion = connexion
            return True
        connexion.close()
        return False

    def lacher(self) -> None:
        if self._connexion is not None:
            try:
                self._connexion.close()
            except Exception:
                pass
            self._connexion = None


# Colonnes ajoutées après la première version : ajoutées aux tables existantes au démarrage,
# pour qu'une base déjà créée continue de fonctionner sans perte de données (pas d'Alembic dans le MVP).
_ADDED_COLUMNS = {
    "roles": {"groupe": "VARCHAR(60) NOT NULL DEFAULT ''"},
    # Accusés des SMS renvoyés par le téléphone (ZSMS).
    "sms_envois": {
        "remise": "VARCHAR(16)",
        "remise_le": "TIMESTAMP WITH TIME ZONE",
        "remise_motif": "VARCHAR(200)",
    },
    "utilisateurs": {
        "organisme_id": "INTEGER",
        "territoire_id": "INTEGER",
        # OC-04
        "module_id": "INTEGER",
        "disponible": "BOOLEAN NOT NULL DEFAULT FALSE",
        # Sprint 3 : second numéro d'urgence
        "telephone2": "VARCHAR(20)",
        # Sprint 6 (D9) : numéro fixe et profil des comptes créés sans rôle
        "telephone_fixe": "VARCHAR(20)",
        "profil": "VARCHAR(16)",
        # Suite 4, tâche 27 (loi 25-11) : accord à l'inscription, dernière connexion, compte anonymisé
        "consentement_le": "TIMESTAMP WITH TIME ZONE",
        "derniere_connexion_le": "TIMESTAMP WITH TIME ZONE",
        "anonymise_le": "TIMESTAMP WITH TIME ZONE",
        # Suite 4, tâche 29 : version des jetons du compte (changement de mot de passe, réinitialisation, bannissement)
        "version_jeton": "INTEGER NOT NULL DEFAULT 0",
    },
    # OC-04
    "territoires": {
        "code": "VARCHAR(10)",
        "demo": "BOOLEAN NOT NULL DEFAULT FALSE",
        "actif": "BOOLEAN NOT NULL DEFAULT TRUE",
    },
    "organismes": {"module_id": "INTEGER"},
    "signalements": {
        "commune_id": "INTEGER",
        "type_code": "VARCHAR(4)",
        "gravite": "INTEGER",
        "module_id": "INTEGER",
        # Suite 4, tâche 27 (loi 25-11) : signalement anonymisé
        "anonymise_le": "TIMESTAMP WITH TIME ZONE",
        # Lot 1 (18/12) : signalement d'exercice, exercice du programme, origine (liste fermée)
        "exercice": "BOOLEAN NOT NULL DEFAULT FALSE",
        "exercice_id": "INTEGER",
        "source": "VARCHAR(12) NOT NULL DEFAULT 'citoyen'",
        # Suite 11, tâche 86 : signalement envoyé au retour du réseau (sans doublon, heure réelle)
        "cle_envoi": "VARCHAR(36)",
        "signale_le": "TIMESTAMP WITH TIME ZONE",
        # Regroupement des signalements d'une même catastrophe et nature du rejet (25/12)
        "principal_id": "INTEGER",
        "categorie_declaree": "VARCHAR(32)",
        "detache_de_id": "INTEGER",
        "nature_rejet": "VARCHAR(12)",
    },
    # Chaîne agent → PCO → PCF
    "interventions": {
        "pcf_saisi_le": "TIMESTAMP WITH TIME ZONE", "retour_commentaire": "TEXT",
        # Test du 15/12 : escalade vers le plan de wilaya demandée par le PCF
        "escalade_le": "TIMESTAMP WITH TIME ZONE",
    },
    # OC-11 : renforts de la Protection civile (missions, urgence, périmètre, rendez-vous, réponse du module)
    "demandes_appui": {
        "urgence": "VARCHAR(20) NOT NULL DEFAULT 'des_que_possible'",
        "message": "TEXT",
        "perimetre_rayon_m": "INTEGER",
        "rdv_lat": "FLOAT",
        "rdv_lng": "FLOAT",
        "rdv_texte": "VARCHAR(200)",
        "suggestions_proposees": "JSON",
        "motif_refus": "TEXT",
        "repondu_le": "TIMESTAMP WITH TIME ZONE",
        "repondu_par_id": "INTEGER",
        "intervention_renfort_id": "INTEGER",
        # OC-13 C3 (D39) : relances du PCO demandé et renfort sans réponse signalé aux PCF
        "relances": "INTEGER NOT NULL DEFAULT 0",
        "derniere_relance_le": "TIMESTAMP WITH TIME ZONE",
        "remontee_le": "TIMESTAMP WITH TIME ZONE",
        # L1 : validation par le PCF du module demandeur (décret 19-59, art. 32 et 39) avant la transmission
        "transmise_le": "TIMESTAMP WITH TIME ZONE",
        "validation": "VARCHAR(12)",
        "valide_par_id": "INTEGER",
        "valide_le": "TIMESTAMP WITH TIME ZONE",
        "rejet_code": "VARCHAR(30)",
        "motif_rejet": "TEXT",
        "relances_pcf": "INTEGER NOT NULL DEFAULT 0",
        "derniere_relance_pcf_le": "TIMESTAMP WITH TIME ZONE",
        # L4 : renfort décidé par le PCF du module demandé (circuit « pcf ») et son refus motivé
        "circuit": "VARCHAR(8)",
        "refus_code": "VARCHAR(30)",
    },
    "affectations": {
        "alerte_niveau": "VARCHAR(16)",
        "alerte_message": "TEXT",
        "alerte_le": "TIMESTAMP WITH TIME ZONE",
        # Sprint 4 (hors ligne) : heure réelle du dernier changement d'état
        "etat_le": "TIMESTAMP WITH TIME ZONE",
    },
    # Moyens matériels rattachés à une commune
    # L4 (tâche C) : date du dernier contrôle (décret 19-59, art. 46 al. 3), son auteur, dernier rappel envoyé
    "moyens": {"territoire_id": "INTEGER", "quantite": "INTEGER NOT NULL DEFAULT 1", "controle_le": "DATE",
               "controle_par_id": "INTEGER", "controle_rappel_le": "TIMESTAMP WITH TIME ZONE"},
    # Agents d'un import sans compte (demande de création à l'administrateur)
    "imports_csv": {"a_creer": "JSON"},
    # L6 (correction du 11/12) : zones mises sous surveillance par un bulletin de veille.
    "bulletins_veille": {"zones_surveillance": "JSON"},
    # Suite 9, tâche 68 : scénario généré pour un exercice du programme
    "scenarios_exercice": {"exercice_id": "INTEGER", "type_code": "VARCHAR(4)"},
    # L6 (correction du 11/12, art. 47) : avis de la Protection civile et arrêt de l'exercice par l'autorité.
    "exercices_programmes": {
        "avis_pc": "VARCHAR(12)",
        "avis_precision": "VARCHAR(300) NOT NULL DEFAULT ''",
        "avis_par_id": "INTEGER",
        "avis_le": "TIMESTAMP",
        "arrete_le": "TIMESTAMP",
        "arrete_par_id": "INTEGER",
        # Lot 1 (18/12) : pilote qui lance l'exercice, fin de l'exercice. Relecture : la clé « exercices_programmes »
        # était écrite deux fois dans ce dictionnaire (la seconde effaçait la première) ; tout est réuni ici.
        "lance_par_id": "INTEGER",
        "termine_le": "TIMESTAMP WITH TIME ZONE",
        "termine_par_id": "INTEGER",
        "fin": "VARCHAR(12)",
        # Suite 9, tâche 68 : scénario de l'exercice et heure de son démarrage
        "scenario_id": "INTEGER",
        "demarre_le": "TIMESTAMP WITH TIME ZONE",
        "ouvert_rappel_le": "TIMESTAMP WITH TIME ZONE",
        # Suite 13, tâche 102 : motif de l'interruption et précision (rapport de l'exercice)
        "motif_fin": "VARCHAR(20)",
        "precision_fin": "VARCHAR(300) NOT NULL DEFAULT ''",
    },
    # Sprint 4 : rappel de révision (art. 46) et rapports rattachés au plan en vigueur (art. 48)
    # Sprint 6 (OC-10) : semestre ORSEC (S1, S2) du plan rédigé et du plan déclenché. Pas d'index sur ces colonnes
    # ajoutées : une base reprise et une base neuve restent identiques.
    # Décret 19-59, art. 10 (09/12) : visa du wali sur le plan communal approuvé par le P/APC.
    "plans_orsec_redaction": {"rappel_revision_le": "TIMESTAMP WITH TIME ZONE", "periode_id": "INTEGER",
                              # Suite 13, tâche 100 : synthèse des risques et « aucune catastrophe connue »
                              "synthese_risques": "TEXT", "synthese_fichier": "VARCHAR(80)",
                              "synthese_le": "TIMESTAMP WITH TIME ZONE", "synthese_par_id": "INTEGER",
                              "aucune_catastrophe_le": "TIMESTAMP WITH TIME ZONE", "aucune_catastrophe_par_id": "INTEGER",
                              "vise_par_id": "INTEGER", "vise_le": "TIMESTAMP WITH TIME ZONE",
                              # L5 : délibération de l'APC / APW et scans signés du plan et du visa
                              "deliberation_numero": "VARCHAR(40)", "deliberation_date": "DATE",
                              "scan_plan": "VARCHAR(80)", "scan_plan_le": "TIMESTAMP WITH TIME ZONE",
                              "scan_visa": "VARCHAR(80)", "scan_visa_le": "TIMESTAMP WITH TIME ZONE",
                              # Suite 7, complément de la tâche 51 : scans des actes signés du dossier d'approbation
                              "scans_actes": "JSON",
                              # Suite 4, tâche 26 : copie du document figée à l'approbation définitive
                              "document_fige": "JSON", "document_fige_le": "TIMESTAMP WITH TIME ZONE"},
    # L5 : missions de la phase de relèvement d'une fiche du plan
    "fiches_plan": {"missions_releve": "JSON"},
    # Suite 13, tâche 103 : rapport sans destinataire dans l'application, transmis par l'autorité elle-même.
    "rapports_levee": {"plan_orsec_id": "INTEGER", "destinataires_prevenus": "INTEGER",
                       "transmis_le": "DATE", "transmis_par_id": "INTEGER"},
    "plans": {
        "periode_id": "INTEGER",
        # OC-13 C1 (D37) : dernier rappel des points de situation de la Protection civile et début de la période
        # sans point dont le retard a été signalé
        "point_rappel_le": "TIMESTAMP WITH TIME ZONE",
        "point_retard_le": "TIMESTAMP WITH TIME ZONE",
        # OC-13 C7 (D43) : dernier récapitulatif des comptes rendus en retard envoyé à l'autorité
        "cr_recap_le": "TIMESTAMP WITH TIME ZONE",
        # OC-13 C5 (D41) : dernier point de situation envoyé au niveau supérieur (wali ou ministre)
        "point_superieur_le": "TIMESTAMP WITH TIME ZONE",
        # L1 (11/12) : gravité du plan (normale | critique), qui règle le rythme des points de situation
        "gravite": "VARCHAR(10) NOT NULL DEFAULT 'normale'",
        "gravite_le": "TIMESTAMP WITH TIME ZONE",
        # Suite, tâche 13 : traces du suivi en direct supprimées 30 jours après la levée
        "traces_suivi_supprimees_le": "TIMESTAMP WITH TIME ZONE",
        # Lot 0 (18/12) : modules prévus pour le type, figés au déclenchement (urgence et relèvement)
        "modules_prevus": "JSON",
        # Lot 1 (18/12) : exercice du programme dont le plan d'exercice est issu
        "exercice_id": "INTEGER",
    },
    # OC-13 C1 (D37) : intervalle des points de situation en phase d'urgence
    # OC-13 C3 (D39) : délais de relance d'un renfort sans réponse (« immédiat », puis les autres)
    "parametres": {
        "point_situation_minutes": "INTEGER NOT NULL DEFAULT 30",
        "relance_renfort_immediat_minutes": "INTEGER NOT NULL DEFAULT 5",
        "relance_renfort_minutes": "INTEGER NOT NULL DEFAULT 15",
        # OC-12 C4 (D30) : relance d'une zone interdite que le module 2 n'a pas prise en charge
        "relance_interdiction_minutes": "INTEGER NOT NULL DEFAULT 10",
        # OC-13 C7 (D43) : rappel d'un compte rendu non remis, appel d'un agent resté sans réponse
        "rappel_compte_rendu_minutes": "INTEGER NOT NULL DEFAULT 360",
        "appel_sans_reponse_minutes": "INTEGER NOT NULL DEFAULT 15",
        # OC-13 C5 (D41) : intervalle des points de situation envoyés au niveau supérieur (6 h par défaut)
        "point_superieur_minutes": "INTEGER NOT NULL DEFAULT 360",
        # L1 (11/12) : délais selon la gravité et la phase (les deux colonnes ci-dessus = urgence « normale »)
        "point_situation_critique_minutes": "INTEGER NOT NULL DEFAULT 15",
        "point_situation_releve_minutes": "INTEGER NOT NULL DEFAULT 120",
        "point_superieur_critique_minutes": "INTEGER NOT NULL DEFAULT 120",
        "point_superieur_releve_minutes": "INTEGER NOT NULL DEFAULT 1440",
        # L4 (tâche C) : délai entre deux contrôles d'un moyen (6 mois par défaut, choix de l'application)
        "controle_moyens_mois": "INTEGER NOT NULL DEFAULT 6",
        # Suite 9, tâche 64 : délais indicatifs des actions attendues (choix de l'application)
        "delai_confirmation_minutes": "INTEGER NOT NULL DEFAULT 10",
        "delai_intervention_minutes": "INTEGER NOT NULL DEFAULT 10",
        "delai_sur_place_minutes": "INTEGER NOT NULL DEFAULT 30",
        "delai_hors_controle_minutes": "INTEGER NOT NULL DEFAULT 15",
        "delai_engagement_minutes": "INTEGER NOT NULL DEFAULT 30",
        "delai_accuse_evacuation_minutes": "INTEGER NOT NULL DEFAULT 15",
        "delai_demande_pc_minutes": "INTEGER NOT NULL DEFAULT 30",
        # Suite 9, tâche 65 : poids de la note d'un exercice (choix de l'application)
        "note_poids_chaine": "INTEGER NOT NULL DEFAULT 40",
        "note_poids_modules": "INTEGER NOT NULL DEFAULT 40",
        "note_poids_autorite": "INTEGER NOT NULL DEFAULT 20",
        "note_poids_reactivite": "INTEGER NOT NULL DEFAULT 6",
        "note_poids_etapes": "INTEGER NOT NULL DEFAULT 6",
        "note_poids_comptes_rendus": "INTEGER NOT NULL DEFAULT 4",
        "note_poids_coordination": "INTEGER NOT NULL DEFAULT 2",
        "note_poids_conformite": "INTEGER NOT NULL DEFAULT 2",
        # Suite 4, tâche 27 (loi 25-11) : responsable du traitement, contact et durées de conservation
        "responsable_traitement": "VARCHAR(200)",
        "contact_donnees": "VARCHAR(200)",
        "duree_signalements_mois": "INTEGER NOT NULL DEFAULT 24",
        "duree_comptes_inactifs_mois": "INTEGER NOT NULL DEFAULT 36",
        "duree_journal_mois": "INTEGER NOT NULL DEFAULT 60",
        "duree_ip_journal_acces_jours": "INTEGER NOT NULL DEFAULT 30",
        # Lot 1 (18/12) : qui pilote un exercice (secrétaire général par défaut)
        "pilote_exercice": "VARCHAR(20) NOT NULL DEFAULT 'secretaire_general'",
        # Pages légales (tâche 61) : éditeur, directeur de la publication, hébergeur, numéro de déclaration
        "editeur_application": "VARCHAR(200)",
        "responsable_publication": "VARCHAR(200)",
        "hebergeur": "VARCHAR(200)",
        "numero_declaration_anpdp": "VARCHAR(100)",
        # Suite 11, tâche 82 : rayons de base de la zone proposée par les règles (choix de l'application)
        "zone_rayon_c1_m": "INTEGER NOT NULL DEFAULT 1000",
        "zone_rayon_c2_m": "INTEGER NOT NULL DEFAULT 800",
        "zone_rayon_c3_m": "INTEGER NOT NULL DEFAULT 1000",
        "zone_rayon_c4_m": "INTEGER NOT NULL DEFAULT 2000",
        "zone_rayon_c5_m": "INTEGER NOT NULL DEFAULT 1600",
        "zone_rayon_c6_m": "INTEGER NOT NULL DEFAULT 10000",
        "zone_rayon_c7_m": "INTEGER NOT NULL DEFAULT 600",
        "zone_rayon_c8_m": "INTEGER NOT NULL DEFAULT 600",
        "zone_rayon_c9_m": "INTEGER NOT NULL DEFAULT 1200",
        "zone_rayon_c10_m": "INTEGER NOT NULL DEFAULT 600",
        "zone_rayon_defaut_m": "INTEGER NOT NULL DEFAULT 1000",
        # Regroupement et faux signalements (25/12, choix de l'application)
        "regroupement_actif": "BOOLEAN NOT NULL DEFAULT TRUE",
        "regroupement_rayons": "JSON",
        "signalements_max_par_heure": "INTEGER NOT NULL DEFAULT 10",
        "seuil_fausses_alertes": "INTEGER NOT NULL DEFAULT 2",
    },
    # OC-13 C7 (D43) : appel sans réponse rappelé à l'agent, signalé au PCO, relancé par le PCO
    "participations": {
        "rappel_agent_le": "TIMESTAMP WITH TIME ZONE",
        "pco_prevenu_le": "TIMESTAMP WITH TIME ZONE",
        "relance_pco_le": "TIMESTAMP WITH TIME ZONE",
        "relances_pco": "INTEGER NOT NULL DEFAULT 0",
    },
    # OC-13 C7 (D43) : rappels d'un compte rendu non remis au PCF
    "comptes_rendus_phase": {
        "rappel_le": "TIMESTAMP WITH TIME ZONE",
        "rappels": "INTEGER NOT NULL DEFAULT 0",
    },
    # OC-13 C6 (D42) : module supplémentaire mobilisé par l'autorité, avec son motif
    "modules_mobilises": {
        "supplementaire": "BOOLEAN NOT NULL DEFAULT FALSE",
        "motif": "TEXT",
        "mobilise_par_id": "INTEGER",
        "motif_code": "VARCHAR(30)",
        # L1 : module en attente puis engagé par son PCF ; anciennes lignes engagées
        "etat": "VARCHAR(10) NOT NULL DEFAULT 'engage'",
        "engage_le": "TIMESTAMP WITH TIME ZONE",
        "engage_par_id": "INTEGER",
        "etat_le": "TIMESTAMP WITH TIME ZONE",
        "etat_motif_code": "VARCHAR(30)",
        "etat_motif": "TEXT",
        # L1 (11/12) : rappel et retard du point de situation de chaque module en relèvement
        "point_rappel_le": "TIMESTAMP WITH TIME ZONE",
        "point_retard_le": "TIMESTAMP WITH TIME ZONE",
    },
    # OC-12 C3 (D29) : état de surveillance d'une zone à risque par la Protection civile
    "zones_risque": {
        "etat_surveillance": "VARCHAR(12) NOT NULL DEFAULT 'normale'",
        "etat_motif": "TEXT",
        "etat_modifie_le": "TIMESTAMP WITH TIME ZONE",
        "etat_modifie_par_id": "INTEGER",
        # Motif prédéfini du dernier changement et sa précision dictée
        "etat_motif_code": "VARCHAR(30)",
        "etat_precision": "TEXT",
    },
    # L2 (11/12) : autorité au nom de laquelle une demande du niveau supérieur est faite (représentant du P/APC, du wali)
    "demandes_declenchement": {"au_nom_de_id": "INTEGER"},
    # D30 revu (test du 06/12) : demande d'interdiction par la Protection civile, levée demandée
    "charges_interdiction": {
        "motif_code": "VARCHAR(30)",
        "motif": "TEXT",
        "levee_demandee_le": "TIMESTAMP WITH TIME ZONE",
        "levee_demandee_par_id": "INTEGER",
        "levee_demandee_motif": "TEXT",
    },
    # OC-12 C3 (D29) : motif prédéfini et précision de chaque changement d'état
    "changements_etat_zone": {
        "motif_code": "VARCHAR(30)",
        "precision": "TEXT",
    },
    # OC-12 C5 (D31) élargi : module de l'auteur, type prédéfini et modules visés d'un message de la coordination
    "messages_securite": {
        "module_id": "INTEGER",
        "categorie": "VARCHAR(30)",
        "destinataires": "JSON",
    },
    # OC-12 C1 (D27) refait : points prédéfinis et précision de l'ordre du jour, texte du PV rédigé par le SG
    "reunions_commission": {
        "points_odj": "JSON",
        "precision_odj": "TEXT",
        "texte_pv": "TEXT",
    },
    # L3 (11/12) : évacuation décidée par l'autorité au déclenchement du plan
    # Suite 10, tâche 70 : origine de la zone d'évacuation (IA, règles, à la main) et raison de la proposition.
    "evacuations": {
        "au_declenchement": "BOOLEAN NOT NULL DEFAULT FALSE",
        "zone_origine": "VARCHAR(20) NOT NULL DEFAULT ''",
        "zone_raison": "TEXT NOT NULL DEFAULT ''",
    },
    # Suite 6, tâche 43 : file d'attente des conseils (reprise d'un calcul bloqué, dernier signe de vie).
    "conseil_calculs": {"tentatives": "INTEGER NOT NULL DEFAULT 0", "vu_le": "TIMESTAMP WITH TIME ZONE"},
    # Suite 6, tâche 47 : portée de la lecture de l'IA sur une anomalie (pas de fuite d'une portée à l'autre).
    "conseil_anomalies": {"ia_portee": "VARCHAR(20)"},
    # Suite 9, tâche 67a : position d'un site d'hébergement sur la carte, placée par le PCF du module 7.
    "sites_hebergement": {"latitude": "FLOAT", "longitude": "FLOAT"},
}


# Suite 3, tâche 22 : colonnes élargies après coup (sans Alembic). SQLite ne contrôle pas la longueur des VARCHAR ;
# PostgreSQL refusait l'installation (libellé de permission de 210 caractères dans une colonne de 160).
_WIDENED_COLUMNS: dict[str, dict[str, int]] = {
    "permissions": {"libelle": 255},
}


def _widen_columns(engine: Engine, colonnes: dict[str, dict[str, int]] | None = None) -> None:
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table, longueurs in (colonnes or _WIDENED_COLUMNS).items():
            for name, longueur in longueurs.items():
                actuelle = conn.execute(
                    text("SELECT character_maximum_length FROM information_schema.columns "
                         "WHERE table_schema = current_schema() AND table_name = :t AND column_name = :c"),
                    {"t": table, "c": name},
                ).scalar()
                if actuelle is not None and actuelle < longueur:
                    conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {name} TYPE VARCHAR({int(longueur)})"))


def _upgrade_schema(engine: Engine) -> None:
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


# Le journal est en ajout seul (RG-O20) : la base refuse elle aussi toute modification ou suppression. Suite 4, tâche 27
# (loi 25-11) : seule exception, la suppression d'une ligne pendant une purge enregistrée dans
# `journal_purges` (`en_cours`, posée et retirée dans la même transaction par `donnees_personnelles/purge.py`).
_JOURNAL_TRIGGERS = {
    "sqlite": [
        "CREATE TRIGGER IF NOT EXISTS journal_sans_modification BEFORE UPDATE ON journal "
        "BEGIN SELECT RAISE(ABORT, 'Le journal est en ajout seul.'); END",
        "DROP TRIGGER IF EXISTS journal_sans_suppression",
        "CREATE TRIGGER journal_sans_suppression BEFORE DELETE ON journal "
        "WHEN NOT EXISTS (SELECT 1 FROM journal_purges WHERE en_cours) "
        "BEGIN SELECT RAISE(ABORT, 'Le journal est en ajout seul.'); END",
    ],
    "postgresql": [
        "CREATE OR REPLACE FUNCTION journal_ajout_seul() RETURNS trigger AS $$ "
        "BEGIN IF TG_OP = 'DELETE' AND EXISTS (SELECT 1 FROM journal_purges WHERE en_cours) THEN RETURN OLD; END IF; "
        "RAISE EXCEPTION 'Le journal est en ajout seul.'; END; $$ LANGUAGE plpgsql",
        "DROP TRIGGER IF EXISTS journal_ajout_seul ON journal",
        "CREATE TRIGGER journal_ajout_seul BEFORE UPDATE OR DELETE ON journal "
        "FOR EACH ROW EXECUTE FUNCTION journal_ajout_seul()",
    ],
}


def _protect_journal(engine: Engine) -> None:
    statements = _JOURNAL_TRIGGERS.get(engine.dialect.name, [])
    if not statements or not inspect(engine).has_table("journal"):
        return
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def _corriger_missions_decalees(engine: Engine) -> None:
    """Fiches des modules 9, 10 et 11 ouvertes avec les missions types décalées (avant le 09/12) : seules celles
    restées identiques au modèle sont remplacées ; une fiche adaptée par son PCF n'est jamais touchée."""
    import json

    from app.modules.redaction.referentiel import MISSIONS_DECALEES, MISSIONS_TYPE

    inspector = inspect(engine)
    if not (inspector.has_table("fiches_plan") and inspector.has_table("modules")):
        return
    with engine.begin() as conn:
        lignes = conn.execute(text(
            "SELECT f.id, f.missions, m.numero FROM fiches_plan f JOIN modules m ON m.id = f.module_id "
            "WHERE m.numero IN (9, 10, 11)")).all()
        for fid, missions, numero in lignes:
            valeur = json.loads(missions) if isinstance(missions, str) else missions
            if valeur == MISSIONS_DECALEES[numero]:
                conn.execute(text("UPDATE fiches_plan SET missions = :m WHERE id = :id"),
                             {"m": json.dumps(MISSIONS_TYPE[numero], ensure_ascii=False), "id": fid})


def _plusieurs_plans_par_territoire(engine: Engine) -> None:
    """L1 (11/12) : plusieurs plans actifs peuvent coexister sur un territoire (un par type de catastrophe). L'ancien
    index unique « un seul plan actif par territoire » est retiré des bases existantes et remplacé par l'index « un seul
    plan actif par territoire et par type » (create_all ne crée pas d'index sur une table qui existe déjà). Les données
    ne changent pas : l'ancienne règle était plus stricte que la nouvelle."""
    inspector = inspect(engine)
    if not inspector.has_table("plans"):
        return
    index = {i["name"]: i.get("column_names") or [] for i in inspector.get_indexes("plans")}
    with engine.begin() as conn:
        if "uq_plan_actif" in index:
            conn.execute(text("DROP INDEX uq_plan_actif"))
        # Suite 2, tâche 14 : l'index porte aussi sur la nature (réel ou exercice) ; l'ancien, sans elle, est remplacé.
        # Les données ne changent pas : l'ancienne règle était plus stricte que la nouvelle.
        if "uq_plan_actif_type" in index and "exercice" not in index["uq_plan_actif_type"]:
            conn.execute(text("DROP INDEX uq_plan_actif_type"))
            del index["uq_plan_actif_type"]
        if "uq_plan_actif_type" not in index:
            conn.execute(text(
                "CREATE UNIQUE INDEX uq_plan_actif_type ON plans (territoire_id, type_code, exercice) "
                "WHERE etat = 'declenche'"
            ))


def _alerte_autorite_par_nature(engine: Engine) -> None:
    """L3 (relecture du 12/12) : une alerte de l'autorité en cours par territoire, par type et par NATURE (réelle ou
    exercice). L'ancien index unique sans la nature est retiré des bases existantes et remplacé (create_all ne crée pas
    d'index sur une table qui existe déjà). Les données ne changent pas : l'ancienne règle était plus stricte."""
    inspector = inspect(engine)
    if not inspector.has_table("alertes_autorite"):
        return
    index = {i["name"] for i in inspector.get_indexes("alertes_autorite")}
    with engine.begin() as conn:
        if "uq_alerte_autorite_active" in index:
            conn.execute(text("DROP INDEX uq_alerte_autorite_active"))
        if "uq_alerte_autorite_active_nature" not in index:
            conn.execute(text(
                "CREATE UNIQUE INDEX uq_alerte_autorite_active_nature ON alertes_autorite "
                "(territoire_id, type_code, exercice) WHERE levee_le IS NULL"
            ))


def init_db() -> None:
    """Crée les tables manquantes. Les modèles doivent être importés avant l'appel."""
    engine = get_engine()
    _upgrade_schema(engine)
    _widen_columns(engine)
    Base.metadata.create_all(engine)
    _plusieurs_plans_par_territoire(engine)
    _alerte_autorite_par_nature(engine)
    _protect_journal(engine)
    _corriger_missions_decalees(engine)
