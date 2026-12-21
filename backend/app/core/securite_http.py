"""Suite 3, tâche 21 : protections transversales de l'API (audit de sécurité, docs-projet/AUDIT_SECURITE.md).

- secret des jetons : le serveur refuse de démarrer avec un secret d'exemple ou trop court ;
- limite des tentatives de connexion par adresse e-mail et par adresse IP (choix de l'application) ;
- en-têtes de sécurité sur chaque réponse ;
- journal d'accès d'uvicorn : valeurs sensibles des paramètres d'adresse (GPS, recherche, e-mail…) masquées.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from starlette.responses import JSONResponse

from app.core.exceptions import DomainError, corps_erreur

# Secrets d'exemple écrits dans le code, les fichiers .env.example ou la documentation : jamais acceptés.
SECRETS_EXEMPLES = {
    "change-moi-en-production-avec-une-valeur-longue",
    "change-moi-en-production",
    "remplacer-par-une-cle-openssl-rand-hex-32",
    "secret",
    "changeme",
}
# HS256 : une clé d'au moins 256 bits (32 octets) est recommandée par la RFC 7518, section 3.2.
SECRET_LONGUEUR_MIN = 32


class SecretFaibleError(RuntimeError):
    pass


def verifier_secret_jwt(secret: str, autoriser_faible: bool = False) -> None:
    """Refuse un secret d'exemple ou de moins de 32 caractères, sauf autorisation explicite (poste de développement)."""
    faible = secret.strip() in SECRETS_EXEMPLES or len(secret) < SECRET_LONGUEUR_MIN
    if not faible:
        return
    message = (
        "JWT_SECRET est une valeur d'exemple ou fait moins de 32 caractères. Générez-en un, par exemple avec "
        "« python -c \"import secrets; print(secrets.token_hex(32))\" », et mettez-le dans backend/.env."
    )
    if autoriser_faible:
        logging.getLogger("cadm").warning("%s (JWT_SECRET_FAIBLE_AUTORISE : poste de développement seulement)", message)
        return
    raise SecretFaibleError(message)


# ---------------------------------------------------------------------- tentatives de connexion


class TropDeTentativesError(DomainError):
    status_code = 429

    def __init__(self, secondes: int):
        minutes = max(1, -(-secondes // 60))
        super().__init__(
            f"Trop de tentatives de connexion échouées. Réessayez dans {minutes} minute(s).",
            f"محاولات دخول فاشلة كثيرة. أعد المحاولة بعد {minutes} دقيقة.",
        )
        self.secondes = secondes


class LimiteConnexions:
    """Échecs récents par adresse e-mail et par adresse IP, en mémoire du processus (choix de l'application : 5 échecs
    par e-mail et 20 par IP sur 15 minutes). Une connexion réussie efface les échecs de son adresse e-mail."""

    def __init__(self, max_email: int, max_ip: int, fenetre_s: int, horloge=time.monotonic):
        self.max_email = max_email
        self.max_ip = max_ip
        self.fenetre_s = fenetre_s
        self._horloge = horloge
        self._lock = threading.Lock()
        self._echecs: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _recents(self, cle: tuple[str, str], maintenant: float) -> deque[float]:
        echecs = self._echecs[cle]
        while echecs and echecs[0] <= maintenant - self.fenetre_s:
            echecs.popleft()
        return echecs

    def verifier(self, email: str, ip: str) -> None:
        maintenant = self._horloge()
        with self._lock:
            for cle, maximum in ((("email", email.strip().lower()), self.max_email), (("ip", ip), self.max_ip)):
                echecs = self._recents(cle, maintenant)
                if len(echecs) >= maximum:
                    raise TropDeTentativesError(int(echecs[0] + self.fenetre_s - maintenant) + 1)

    def echec(self, email: str, ip: str) -> None:
        maintenant = self._horloge()
        with self._lock:
            self._echecs[("email", email.strip().lower())].append(maintenant)
            self._echecs[("ip", ip)].append(maintenant)

    def reussite(self, email: str) -> None:
        with self._lock:
            self._echecs.pop(("email", email.strip().lower()), None)


# ---------------------------------------------------------------------- limite d'usage par compte (suite 4, tâche 29)


class TropDeDemandesError(DomainError):
    status_code = 429

    def __init__(self, secondes: int):
        super().__init__(
            f"Trop de demandes en peu de temps. Réessayez dans {secondes} seconde(s).",
            f"طلبات كثيرة في وقت قصير. أعد المحاولة بعد {secondes} ثانية.",
        )
        self.secondes = secondes


class LimiteUsage:
    """Demandes récentes par compte et par usage (« dictee », « traduction »), en mémoire du processus, sur une fenêtre
    glissante. Les maximums sont réglables (DICTEE_LIMITE_DEMANDES, TRADUCTION_LIMITE_DEMANDES, USAGE_FENETRE_MINUTES) ;
    0 : pas de limite pour cet usage."""

    def __init__(self, maximums: dict[str, int], fenetre_s: int, horloge=time.monotonic):
        self.maximums = maximums
        self.fenetre_s = fenetre_s
        self._horloge = horloge
        self._lock = threading.Lock()
        self._demandes: dict[tuple[str, int], deque[float]] = defaultdict(deque)

    def compter(self, usage: str, user_id: int) -> None:
        """Compte une demande, ou lève TropDeDemandesError (429) si le maximum de la fenêtre est atteint."""
        maximum = self.maximums.get(usage, 0)
        if maximum <= 0:
            return
        maintenant = self._horloge()
        with self._lock:
            demandes = self._demandes[(usage, user_id)]
            while demandes and demandes[0] <= maintenant - self.fenetre_s:
                demandes.popleft()
            if len(demandes) >= maximum:
                raise TropDeDemandesError(int(demandes[0] + self.fenetre_s - maintenant) + 1)
            demandes.append(maintenant)


def compter_usage(request: Request, usage: str, user_id: int) -> None:
    """À appeler dans la route, une fois le compte connu (429 au-delà de la limite de ce compte)."""
    request.app.state.limite_usage.compter(usage, user_id)


def adresse_client(request: Request) -> str:
    return request.client.host if request.client else "inconnue"


# ---------------------------------------------------------------------- en-têtes de sécurité

ENTETES_SECURITE = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
# L'API ne sert que des données (JSON, fichiers) : aucune ressource à charger, aucune page à encadrer.
CSP_API = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# Pages de documentation de FastAPI (Swagger, ReDoc) : elles chargent leurs scripts depuis un CDN, CSP laissée à part.
PAGES_DOCUMENTATION = ("/docs", "/redoc")


def installer_entetes(app: FastAPI, hsts: bool) -> None:
    @app.middleware("http")
    async def _entetes(request: Request, call_next):
        response = await call_next(request)
        for nom, valeur in ENTETES_SECURITE.items():
            response.headers.setdefault(nom, valeur)
        if not request.url.path.startswith(PAGES_DOCUMENTATION):
            response.headers.setdefault("Content-Security-Policy", CSP_API)
        if hsts:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


# ---------------------------------------------------------------------- journal d'accès

# Paramètres d'adresse dont la valeur ne doit pas apparaître en clair dans les journaux.
PARAMETRES_MASQUES = {
    "latitude", "longitude", "lat", "lon", "lng", "q", "email", "telephone", "token", "access_token", "mot_de_passe",
}
MASQUE = "***"


def masquer_chemin(chemin: str) -> str:
    """« /api/x?latitude=36.7&limit=5 » -> « /api/x?latitude=***&limit=5 »."""
    if "?" not in chemin:
        return chemin
    base, requete = chemin.split("?", 1)
    morceaux = []
    for morceau in requete.split("&"):
        nom, egal, _valeur = morceau.partition("=")
        morceaux.append(f"{nom}={MASQUE}" if egal and nom.lower() in PARAMETRES_MASQUES else morceau)
    return f"{base}?{'&'.join(morceaux)}"


class FiltreJournalAcces(logging.Filter):
    """Filtre du journal « uvicorn.access » : ses arguments sont (client, méthode, chemin, version HTTP, statut)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], masquer_chemin(args[2]), *args[3:])
        return True


FICHIER_ACCES = "cadm-acces.log"


def installer_filtre_journal() -> None:
    journal = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, FiltreJournalAcces) for f in journal.filters):
        journal.addFilter(FiltreJournalAcces())
    installer_fichier_journal_acces(journal)


def installer_fichier_journal_acces(journal: logging.Logger) -> None:
    """Suite 4, tâche 27 : avec JOURNAL_ACCES_DOSSIER, le journal d'accès est aussi écrit dans ce dossier, un fichier par
    jour (cadm-acces.log, puis cadm-acces.log.AAAA-MM-JJ) ; la tâche de purge supprime les fichiers trop anciens."""
    from logging.handlers import TimedRotatingFileHandler

    from app.core.config import get_settings

    dossier = get_settings().journal_acces_dossier
    if dossier is None or any(getattr(h, "cadm_acces", False) for h in journal.handlers):
        return
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = TimedRotatingFileHandler(dossier / FICHIER_ACCES, when="midnight", utc=True, encoding="utf-8")
    fichier.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    fichier.cadm_acces = True  # type: ignore[attr-defined]
    journal.addHandler(fichier)


# ---------------------------------------------------------------------- balises HTML dans les textes (suite 12, tâche 97)

# Choix de l'application (tâche 97, audit XSS) : aucun texte envoyé à l'API ne peut contenir une balise HTML
# (« <script », « <img », « </ », « <!-- »…) ni une adresse qui exécute du code (« javascript: », « vbscript: »,
# « data:text/html »). Les écrans affichent déjà tout texte comme du texte (React) ; ce filtre empêche en plus
# d'enregistrer du code actif qui serait relu ailleurs (PDF, CSV, SMS, autre logiciel, future page).
# Un « < » suivi d'un chiffre, d'une espace ou d'un signe (« < 5 km », « <3 », « <- ») reste accepté.
# « niveau < seuil » aussi : un navigateur ne lit jamais « < » suivi d'une espace comme une balise. Par prudence, les
# balises qui exécutent ou chargent du code restent refusées même écrites avec une espace (« < script> »).
BALISE = re.compile(
    r"<[a-zA-Z!/?]|<\s+(?:[!/?]|(?:script|img|svg|iframe|object|embed|video|audio|body|html|meta|link|style|form)\b)"
    r"|\b(?:java|vb)script\s*:|data\s*:\s*text/html",
    re.IGNORECASE,
)
# Champs jamais contrôlés : un mot de passe peut contenir n'importe quel caractère, il n'est jamais affiché.
CHAMPS_LIBRES = {"mot_de_passe", "password", "actuel", "nouveau", "mot_de_passe_initial"}
TYPES_FORMULAIRE = ("multipart/form-data", "application/x-www-form-urlencoded")
MOTIF_BALISE = (
    "Texte refusé : il contient du code (balise HTML ou adresse « javascript: »). Écrivez le texte sans « < » "
    "suivi d'une lettre."
)
MOTIF_BALISE_AR = "نص مرفوض: يحتوي على شفرة (وسم HTML أو عنوان « javascript: »). اكتبوا النص دون « < » متبوعة بحرف."


def contient_balise(valeur: object, cle: str | None = None) -> bool:
    """Vrai si une chaîne de la valeur (dictionnaire, liste, texte) contient une balise ou une adresse active."""
    if cle is not None and cle.lower() in CHAMPS_LIBRES:
        return False
    if isinstance(valeur, str):
        return BALISE.search(valeur) is not None
    if isinstance(valeur, dict):
        return any(contient_balise(v, str(k)) or (isinstance(k, str) and BALISE.search(k)) for k, v in valeur.items())
    if isinstance(valeur, list):
        return any(contient_balise(v, cle) for v in valeur)
    return False


def installer_filtre_balises(app: FastAPI) -> None:
    @app.middleware("http")
    async def _balises(request: Request, call_next):
        if request.method not in ("POST", "PUT", "PATCH") or not request.url.path.startswith("/api/"):
            return await call_next(request)
        type_ = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
        refus = False
        if type_ == "application/json" or type_.endswith("+json"):
            corps = await request.body()
            if corps:
                try:
                    refus = contient_balise(json.loads(corps))
                except ValueError:
                    refus = False  # JSON illisible : la route répond elle-même (422)
        elif type_ in TYPES_FORMULAIRE:
            corps = await request.body()

            async def rejouer():
                return {"type": "http.request", "body": corps, "more_body": False}

            try:
                async with Request(request.scope, rejouer).form() as formulaire:
                    refus = any(
                        isinstance(v, str) and contient_balise(v, k) for k, v in formulaire.multi_items()
                    )
            except Exception:  # formulaire illisible : la route répond elle-même
                refus = False
        if refus:
            return JSONResponse(corps_erreur(MOTIF_BALISE, MOTIF_BALISE_AR), status_code=422)
        return await call_next(request)
