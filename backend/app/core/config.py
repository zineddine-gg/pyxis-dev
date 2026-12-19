"""Configuration de l'application, lue depuis les variables d'environnement ou backend/.env."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


def fils_dictee_par_defaut() -> int:
    """Fils du processeur pour la dictée : la moitié des cœurs logiques (à peu près les cœurs physiques d'un
    processeur à deux fils par cœur), au moins 1. Sous Linux (Docker), seulement les cœurs attribués à l'API."""
    try:
        logiques = len(os.sched_getaffinity(0))
    except AttributeError:  # Windows, macOS
        logiques = os.cpu_count() or 2
    return max(1, logiques // 2)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CADM API"

    # PostgreSQL (pgAdmin) : postgresql+psycopg://utilisateur:mot_de_passe@hote:port/base
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/cadm"
    # Crée la base si elle n'existe pas encore (PostgreSQL uniquement).
    database_auto_create: bool = True
    # Suite 4, tâche 30 (TESTS_DE_CHARGE.md, § 7, point 1) : connexions à PostgreSQL par processus. Choix de
    # l'application : 10 connexions gardées, 10 de plus en pointe, et une attente de 10 s au plus pour en obtenir une
    # (au lieu de 5, 10 et 30 s, les valeurs de SQLAlchemy) ; avec plusieurs processus, nombre de processus x
    # (DB_POOL_SIZE + DB_MAX_OVERFLOW) doit rester sous max_connections de PostgreSQL (100 par défaut).
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout: float = 10.0

    jwt_secret: str = "change-moi-en-production-avec-une-valeur-longue"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 8 * 60
    # Suite 3, tâche 21 : un secret d'exemple ou de moins de 32 caractères empêche le démarrage. Vrai seulement sur un
    # poste de développement (avertissement au démarrage) ; jamais sur un serveur.
    jwt_secret_faible_autorise: bool = False
    # Tâche 21 : limite des tentatives de connexion échouées (choix de l'application), par e-mail et par adresse IP.
    login_max_echecs_email: int = 5
    login_max_echecs_ip: int = 20
    login_fenetre_minutes: int = 15
    # Suite 4, tâche 29 : limite d'usage de la dictée et de la traduction par compte (choix de l'application), en
    # nombre de demandes par fenêtre glissante ; au-delà, 429. 0 : pas de limite. Une dictée en direct envoie un
    # morceau à chaque silence (souvent 5 à 15 par minute de parole).
    dictee_limite_demandes: int = 40
    traduction_limite_demandes: int = 30
    usage_fenetre_minutes: int = 1
    # Tâche 21 : /metrics est réservé à l'administrateur connecté, ou à un collecteur (Prometheus) qui présente ce
    # jeton (« Authorization: Bearer <METRICS_TOKEN> »). Vide : seul l'administrateur y accède.
    metrics_token: str = ""
    # Suite 4, tâche 27 (loi 18-07, art. 9 e) : dossier où écrire le journal d'accès (une ligne par requête, avec
    # l'adresse IP), un fichier par jour ; les fichiers plus anciens que la durée réglée par l'administrateur sont
    # supprimés. Vide : le journal d'accès va seulement sur la sortie standard (voir INSTALLATION.md).
    journal_acces_dossier: Path | None = None
    # Tâche 21 : en-tête Strict-Transport-Security, seulement quand l'API est servie en HTTPS.
    hsts: bool = False
    # Coût du hachage bcrypt (les tests le baissent pour aller plus vite).
    bcrypt_rounds: int = 12

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    upload_dir: Path = BACKEND_DIR / "uploads"
    max_photo_mb: int = 5
    # L5 : taille maximale d'un scan signé du plan ORSEC ou du visa du wali (PDF ou image), choix de l'application.
    max_scan_mb: int = 10
    # Suite 7, tâche 51 : taille maximale d'une image de cachet ou de signature (PNG, JPEG), choix de l'application.
    max_cachet_ko: int = 1024

    # Comptes créés au premier démarrage.
    seed_admin_email: str = "admin@cadm.dz"
    seed_admin_password: str = ""  # SEED_ADMIN_PASSWORD (.env) : sans valeur, aucun admin n'est créé
    seed_demo_data: bool = True
    # Mot de passe des comptes de démonstration (voir .env.example) : sans lui, ils ne sont pas créés.
    demo_password: str = ""

    # Numéro fixe des comptes créés sans rôle (D9) : 9 chiffres commençant par un de ces indicatifs (034 : Béjaïa).
    # Pour en ajouter un sans toucher au code : TELEPHONE_FIXE_INDICATIFS='["034", "044"]' dans .env.
    telephone_fixe_indicatifs: list[str] = ["034"]

    # Tâche périodique de relance des demandes de déclenchement (RG-O08), en secondes.
    taches_periodiques: bool = True
    intervalle_taches_secondes: int = 60
    # Planificateur : « asyncio » (boucle intégrée à l'API, par défaut) ou « celery » (worker + Redis, Docker).
    planificateur: str = "asyncio"
    redis_url: str = "redis://localhost:6379/0"

    # Sprint 6 (OC-10) : horloge de démonstration. Vrai seulement sur un serveur de démonstration (jamais en
    # production) : l'administrateur peut alors « avancer au prochain semestre » ; le serveur applique la vraie règle
    # de bascule. Faux par défaut : la date simulée éventuellement enregistrée est ignorée.
    demo_horloge: bool = False

    # Suite 6 : SMS envoyés par la passerelle SMS Gate (application Android, capcom6/android-sms-gateway) en mode
    # « serveur local » : le téléphone reçoit les demandes sur le réseau local, sans service cloud (l'adresse
    # *.sms-gate.app est refusée). Désactivé par défaut : rien ne change. Voir app/modules/sms/ et INSTALLATION.md.
    sms_gate_actif: bool = False
    # Adresse affichée par l'application (« Local Server »), par exemple http://192.168.1.50:8080.
    sms_gate_url: str = ""
    sms_gate_utilisateur: str = ""
    sms_gate_mot_de_passe: str = ""
    # Début de chaque SMS. Pour une démonstration avec de vrais numéros : « [TEST] CADM : ».
    sms_gate_prefixe: str = Field(default="CADM : ", max_length=80)
    # Texte du SMS de déclenchement par type de plan et par rôle, par exemple {"C4:citoyen": "..."} ; sans texte réglé :
    # celui de la notification. Jamais utilisé pour un exercice.
    sms_gate_textes: dict[str, str] = {}
    # Carte SIM du téléphone (1 à 3) ; vide : celle choisie par l'application.
    sms_gate_sim: int | None = Field(default=None, ge=1, le=3)
    # Les deux cas demandés par l'utilisateur (15/12) : prévenir le PCF qu'un plan ORSEC est déclenché
    # (PLAN_DECLENCHE) et envoyer aux citoyens du territoire les consignes du plan (CONSIGNES). Un SMS ne part que si
    # l'événement ET le rôle du destinataire sont dans ces listes. Pour changer sans toucher au code, dans .env :
    # SMS_GATE_EVENEMENTS='["PLAN_DECLENCHE", "CONSIGNES"]' et SMS_GATE_ROLES='["directeur_module", "citoyen"]'.
    sms_gate_evenements: list[str] = ["PLAN_DECLENCHE", "CONSIGNES"]
    sms_gate_roles: list[str] = ["directeur_module", "citoyen"]
    # Liste blanche des numéros (facultative, conseillée pour une démonstration) : si elle n'est pas vide, seuls ces
    # numéros reçoivent un SMS, par exemple SMS_GATE_NUMEROS='["+213555000000"]'. Les numéros fictifs posés sur les
    # comptes de démonstration ne reçoivent jamais de SMS (ils peuvent appartenir à de vraies personnes).
    sms_gate_numeros: list[str] = []
    # Accusés (parti, reçu, échoué) renvoyés par le téléphone à CADM. Les deux réglages sont requis, sinon rien n'est
    # reçu : la clé de signature affichée par l'application (Webhooks, « Signing key ») et l'adresse de CADM vue depuis
    # le téléphone, par exemple http://192.168.1.20:8000/api/sms/etat. CADM inscrit lui-même cette adresse auprès du
    # téléphone. ZSMS accepte une adresse http du réseau local ; SMS Gate n'accepte que https (ou 127.0.0.1).
    sms_gate_cle_signature: str = ""
    sms_gate_url_retour: str = ""
    # Écart au plus (secondes) entre l'heure de l'accusé et celle du serveur : un accusé rejoué plus tard est refusé.
    sms_gate_ecart_accuse_secondes: int = Field(default=300, ge=30, le=3600)
    # Choix de l'application : attente d'une réponse du téléphone, essais au plus (un par tour des tâches de fond),
    # âge au-delà duquel un SMS n'est plus envoyé, longueur au plus du texte (3 SMS de 160 caractères environ).
    sms_gate_delai_secondes: float = Field(default=10.0, gt=0, le=120)
    sms_gate_essais_max: int = Field(default=5, ge=1, le=100)
    sms_gate_validite_minutes: int = Field(default=60, ge=1, le=1440)
    sms_gate_longueur_max: int = Field(default=459, ge=20, le=1600)

    # Dictée vocale locale : modèles faster-whisper déjà téléchargés dans ces dossiers (aucun accès Internet). Un
    # modèle ne sert que s'il est installé en entier (model.bin présent) et lisible ; sinon le suivant prend le relais.
    # Modèle commun « base » (sprint 3) : dernier repli, si ni turbo ni small ne sont installés.
    dictee_modele_dir: str = "modeles/whisper-base"
    # Modèle « small » : reconnaissance automatique de la langue (« Auto »), aussi exacte qu'avec turbo, 3 à 5 fois plus
    # rapide ; repli de la transcription si turbo manque. L'ancien nom DICTEE_MODELE_AR_DIR (sprint 4 : il désignait ce
    # modèle pour tout) est encore lu ; DICTEE_MODELE_PRECIS_DIR l'emporte si les deux sont donnés.
    dictee_modele_precis_dir: str = Field(
        default="modeles/whisper-small",
        validation_alias=AliasChoices("dictee_modele_precis_dir", "dictee_modele_ar_dir"),
    )
    # Modèle « large-v3-turbo » : transcription du français, de l'arabe et de l'anglais (2 à 3 fois moins d'erreurs
    # que small sur des voix réelles, mais plus lent sur processeur : voir docs/dictee_vocale.md).
    dictee_modele_turbo_dir: str = "modeles/whisper-large-v3-turbo"
    # Durée et taille au plus d'un envoi (la dictée en direct envoie des morceaux de quelques secondes).
    dictee_duree_max_secondes: int = 60
    dictee_taille_max_mo: int = 5
    # Vitesse de la dictée (sprint 6, EQ02-325). Recherche du texte : 1 = le mot le plus probable à chaque pas
    # (recherche simple, la plus rapide) ; 5 = cinq pistes comparées (réglage des sprints 4 et 5, plus lent).
    dictee_beam_size: int = Field(default=1, ge=1, le=10)
    # Fils du processeur pour un calcul de dictée (Whisper et kabyle) ; par défaut la moitié des cœurs logiques ;
    # 0 = choix de la bibliothèque (4 fils pour Whisper).
    dictee_threads: int = Field(default_factory=fils_dictee_par_defaut, ge=0, le=256)
    # Matériel de la dictée Whisper : « auto » = carte graphique NVIDIA si elle marche (bibliothèques CUDA 12 de
    # requirements-dictee-gpu.txt et essai réussi dans un processus à part, voir dictee/gpu.py), sinon processeur ;
    # « cpu » = processeur seulement. Le kabyle reste sur le processeur.
    dictee_materiel: Literal["auto", "cpu"] = "auto"
    # Suite 8, tâche 59 : type de calcul de Whisper sur la carte graphique. « int8_float16 » (défaut, valeur d'avant)
    # = poids en int8, environ 1 Go de mémoire vidéo pour turbo ; « float16 » = poids non réduits, plus de mémoire
    # vidéo (carte de 24 Go du serveur) ; « int8 ». Sans effet sur le processeur (toujours int8).
    dictee_type_calcul_gpu: Literal["int8_float16", "float16", "int8"] = "int8_float16"
    # Durée au plus de l'essai de la carte graphique : au-delà, il est arrêté et la dictée reste sur le processeur.
    dictee_essai_gpu_secondes: float = Field(default=60.0, ge=5, le=600)
    # Dictée en kabyle : modèle NVIDIA stt_kab_conformer_transducer_large (CC-BY-4.0) converti en ONNX,
    # encoder.onnx + decoder_joint.onnx + tokens.txt dans ce dossier.
    dictee_modele_kab_dir: str = "modeles/kabyle-nvidia"
    # Tâche 62 : dictée en darija algérienne, choisie explicitement à l'écran (« DZ »). Modèle Whisper affiné sur la
    # darija (scripts/entrainer_darija.py, sur le serveur de la faculté), au format faster-whisper (model.bin). Absent
    # ou illisible : la darija n'est pas proposée et un envoi en darija est transcrit comme de l'arabe (repli).
    dictee_modele_darija_dir: str = "modeles/whisper-darija"

    # Traduction locale français / arabe / kabyle : modèle NLLB-200 (CTranslate2, int8) déjà téléchargé ici.
    traduction_modele_dir: str = "modeles/nllb-200-600m"
    # Suite 8, tâche 59 : matériel de la traduction. « cpu » (défaut, valeur d'avant) = processeur, int8 ; « cuda » =
    # carte graphique NVIDIA (int8_float16), avec retour sur le processeur si la carte ne se charge pas. Pour les
    # NLLB plus gros (1.3B, 3.3B) préparés par scripts/preparer_modeles_langues.py --nllb.
    traduction_materiel: Literal["cpu", "cuda"] = "cpu"
    # Charge le modèle de traduction au démarrage (en arrière-plan) : la première traduction n'attend pas. Suite,
    # tâche 9 : désactivé par défaut, le modèle se charge à la première traduction.
    traduction_prechauffage: bool = False
    # Suite, tâche 9 : même chose pour les modèles de dictée (small puis turbo), chargés sinon à la première dictée.
    dictee_prechauffage: bool = False
    # Suite, tâche 9 : modèles de dictée, de dictée kabyle et de traduction libérés après ce nombre de minutes sans
    # usage (0 = gardés en mémoire jusqu'à l'arrêt du serveur, comme avant).
    modeles_inactivite_minutes: int = Field(default=15, ge=0, le=1440)

    # Service IA local (RAG + Ollama)
    ai_service_url: str = "http://ai-service:8000"

    # Suite 5, tâche 33 : analyse des photos des signalements par le modèle de vision local (ai-service, route
    # /vision/analyser). Désactivée par défaut : aucun appel, aucun affichage. Les valeurs ci-dessous sont des choix de
    # l'application (aucun texte ne les fixe).
    analyse_photo_active: bool = False
    # Adresse complète de la route d'analyse ; vide : AI_SERVICE_URL + /vision/analyser. Elle doit rester sur nos
    # serveurs : aucune photo ne part vers un service extérieur.
    analyse_photo_url: str = ""
    # Délai d'un appel au service IA, en secondes (le service a lui-même VISION_TIMEOUT = 120 s).
    analyse_photo_timeout_secondes: float = Field(default=150.0, gt=0, le=900)
    # Trois essais au plus ; attente avant le 2e puis le 3e essai, en secondes.
    analyse_photo_essais_max: int = Field(default=3, ge=1, le=10)
    analyse_photo_delais_essais_secondes: list[int] = [60, 300]
    # Rythme de la tâche de fond qui cherche les photos à analyser, en secondes.
    analyse_photo_intervalle_secondes: int = Field(default=15, ge=1, le=3600)
    # Croisement avec l'application (cause probable) : signalements proches et récents du même territoire.
    analyse_photo_cause_delai_heures: float = Field(default=24.0, gt=0, le=720)
    analyse_photo_cause_distance_km: float = Field(default=10.0, gt=0, le=200)

    # Suite 7, tâche 50 : proposition de moyens au PCO (agents, tâches, renforts). Modèle éteint par défaut : la
    # proposition se fait alors par des règles simples, marquée « sans IA ». Choix de l'application (aucun texte).
    proposition_ia_active: bool = False
    # Adresse complète de la route du modèle ; vide : AI_SERVICE_URL + /proposer-moyens (reste sur nos serveurs).
    proposition_ia_url: str = ""
    # Au-delà, le modèle est jugé trop lent et les règles simples répondent à sa place.
    proposition_ia_delai_secondes: float = Field(default=20.0, gt=0, le=300)

    # Suite 6, partie B : le conseiller (anomalies classées par l'IA, conseils). Éteint par défaut : les règles
    # d'anomalies et le dossier de situation marchent sans lui. Choix de l'application (aucun texte).
    conseil_ia_active: bool = False
    # Adresse de base du conseiller ; vide : AI_SERVICE_URL + /conseil (reste sur nos serveurs).
    conseil_ia_url: str = ""
    # Un conseil peut prendre du temps (le modèle réfléchit en étapes) ; au-delà, abandon et message simple.
    conseil_ia_delai_secondes: float = Field(default=300.0, gt=0, le=1800)
    # Seuils des règles d'anomalies (tâche 41), par code de règle ; JSON dans CONSEIL_REGLAGES, ex. {"exercice_ouvert":
    # {"heures": 6}}. Les valeurs absentes gardent celles de conseil_ia/regles.py.
    conseil_reglages: dict = {}
    # Suite 6, tâche 43 : file d'attente des conseils (un calcul lourd à la fois, tous processus confondus). Choix de
    # l'application : tour de la file toutes les 3 secondes, 3 demandes en cours au plus par compte, un calcul bloqué
    # (processus arrêté) repris une fois après le délai du conseiller plus une minute.
    conseil_ia_intervalle_secondes: int = Field(default=3, ge=1, le=600)
    conseil_ia_limite_par_compte: int = Field(default=3, ge=1, le=20)
    conseil_ia_reprises: int = Field(default=1, ge=0, le=5)

    # Suite 10, tâche 70 : zone d'évacuation proposée par l'IA. Éteint par défaut : la proposition se fait alors par
    # les règles (cercle selon le type et le niveau ThinkHazard), marquée « proposée par les règles ». Choix de
    # l'application (OC-15).
    zone_ia_active: bool = False
    # Adresse complète de la route du modèle ; vide : AI_SERVICE_URL + /proposer-zone-evacuation (reste sur nos serveurs).
    zone_ia_url: str = ""
    zone_ia_delai_secondes: float = Field(default=30.0, gt=0, le=300)
    # Dossier des cartes ONS d'El Kseur (GeoJSON) ; vide : frontend/public/cartes/elkseur du dépôt. Sur le serveur
    # Docker, monté en lecture seule (docker-compose.yml).
    cartes_ons_dossier: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
