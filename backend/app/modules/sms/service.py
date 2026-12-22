"""Notifications doublées d'un SMS envoyé par la passerelle SMS Gate en mode serveur local (suite 6).

Désactivé par défaut (SMS_GATE_ACTIF=false) : rien ne change alors, aucune ligne n'est écrite et aucun appel réseau
n'est fait. Activé (adresse, identifiant et mot de passe réglés dans l'environnement, jamais dans le code) :
- `preparer` (appelé par `notifier`) met en file d'attente, dans la même transaction, un SMS pour chaque notification
  d'un événement de SMS_GATE_EVENEMENTS dont le destinataire a un rôle de SMS_GATE_ROLES et un numéro autorisé. Par
  défaut, les deux cas demandés : le PCF apprend qu'un plan ORSEC est déclenché, les citoyens reçoivent les consignes ;
  l'évacuation annoncée aux habitants (EVACUATION_CITOYENS, EVACUATION_CITOYENS_LEVEE) s'ajoute par ce réglage ;
- `envoyer_en_attente` (tâche de fond, à chaque tour) les envoie, un essai par tour, jusqu'à SMS_GATE_ESSAIS_MAX essais ;
  un SMS plus vieux que SMS_GATE_VALIDITE_MINUTES n'est plus envoyé (une alerte en retard d'une heure trompe plus
  qu'elle n'aide). Chaque fin (envoyé, échec, abandon) est journalisée avec l'identifiant du compte, jamais le numéro.

Choix de l'application (aucun texte ne parle de SMS, D32 à confirmer) : quels événements partent par SMS, le texte
« CADM : » + le message de la notification coupé à SMS_GATE_LONGUEUR_MAX caractères, les délais et le nombre d'essais.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import time
import unicodedata
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.notifications.models import Notification
from app.modules.sms import passerelle
from app.modules.sms.models import SmsEnvoi

log = logging.getLogger("cadm.sms")

A_ENVOYER, ENVOYE, ECHEC, ABANDONNE = "a_envoyer", "envoye", "echec", "abandonne"
PREFIXE = "CADM : "
# Alphabet SMS standard (GSM 03.38) : 153 caractères par partie. Un seul caractère hors de cette liste fait passer tout le
# message en Unicode (67 par partie).
_GSM = set("@£$¥èéùìòÇØøÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿"
           "abcdefghijklmnopqrstuvwxyzäöñüà^{}\\[~]|€")
_REMPLACEMENTS = {"—": "-", "–": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...",
                  "œ": "oe", "Œ": "OE", "°": "o", "•": "-", "≤": "<=", "≥": ">="}
# Avertissements déjà écrits par ce processus (réglage refusé, événement inconnu) : une seule fois chacun.
_DEJA_DIT: set[str] = set()


def _avertir_une_fois(avis: str) -> None:
    # Avis pour l'exploitant (journal du serveur), pas un texte montré aux utilisateurs.
    if avis not in _DEJA_DIT:
        _DEJA_DIT.add(avis)
        log.warning(avis)


def sms_actif() -> bool:
    """Vrai si l'envoi est activé ET réglé (adresse acceptée, identifiant et mot de passe)."""
    s = get_settings()
    if not s.sms_gate_actif:
        return False
    if not (s.sms_gate_url.strip() and s.sms_gate_utilisateur and s.sms_gate_mot_de_passe):
        _avertir_une_fois("SMS désactivés : SMS_GATE_URL, SMS_GATE_UTILISATEUR et SMS_GATE_MOT_DE_PASSE sont requis.")
        return False
    if (raison := passerelle.adresse_refusee(s.sms_gate_url)) is not None:
        _avertir_une_fois(f"SMS désactivés : {raison}.")
        return False
    return True


def evenements_sms() -> set[str]:
    """Événements doublés d'un SMS ; un nom inconnu est signalé dans le journal du serveur et ignoré."""
    from app.modules.notifications.service import Evenement

    connus = {e.value for e in Evenement}
    retenus = set()
    for nom in get_settings().sms_gate_evenements:
        nom = nom.strip().upper()
        if nom in connus:
            retenus.add(nom)
        elif nom:
            _avertir_une_fois(f"SMS_GATE_EVENEMENTS : événement inconnu ignoré : {nom}.")
    return retenus


def roles_sms() -> set[str]:
    """Rôles des destinataires qui reçoivent un SMS (par défaut le PCF et le citoyen)."""
    return {r.strip().lower() for r in get_settings().sms_gate_roles if r.strip()}


def numeros_autorises() -> set[str]:
    """Liste blanche (SMS_GATE_NUMEROS) au format +213… ; vide : pas de liste blanche."""
    autorises = set()
    for brut in get_settings().sms_gate_numeros:
        chiffres = "".join(c for c in str(brut) if c.isdigit())
        if (numero := passerelle.numero_e164(chiffres)) is not None:
            autorises.add(numero)
        elif chiffres:
            _avertir_une_fois("SMS_GATE_NUMEROS : un numéro n'est pas un mobile algérien valide, il est ignoré.")
    if get_settings().sms_gate_numeros and not autorises:
        # Liste blanche réglée mais sans aucun numéro valide : personne ne reçoit de SMS (jamais tout le monde).
        autorises.add("")
    return autorises


def _numero_du(user: User | None) -> str | None:
    """Numéro +213… où envoyer le SMS de ce compte, ou None (compte désactivé, numéro absent, fictif ou hors liste)."""
    if user is None or not user.actif:
        return None
    numero = passerelle.numero_e164(user.telephone)
    if numero is None:
        return None
    from app.seed import telephones_fictifs

    # Numéros fictifs des comptes de démonstration (0555… / 0661…) : jamais de SMS, ils peuvent être attribués.
    if user.email and user.telephone in telephones_fictifs(user.email):
        return None
    autorises = numeros_autorises()
    if autorises and numero not in autorises:
        return None
    return numero


def preparer(db: Session, evenement: str, envois: Iterable[tuple[Notification, User]]) -> list[SmsEnvoi]:
    """Met en file un SMS par notification (déjà écrite, avec son id) dont le destinataire a le bon rôle et un
    numéro autorisé. Un exercice n'est jamais envoyé à un citoyen."""
    if not sms_actif() or str(evenement) not in evenements_sms():
        return []
    from app.modules.notifications.service import PREFIXE_EXERCICE

    roles = roles_sms()
    crees = []
    deja: set[tuple[str, str]] = set()
    for notification, user in envois:
        if str(user.role_code) not in roles or (numero := _numero_du(user)) is None:
            continue
        if user.role_code == "citoyen" and notification.message.startswith(PREFIXE_EXERCICE):
            continue
        # Même numéro sur deux comptes : un seul SMS pour un même texte.
        if (numero, notification.message) in deja:
            continue
        deja.add((numero, notification.message))
        envoi = SmsEnvoi(notification_id=notification.id, reference=f"cadm-{uuid.uuid4().hex[:24]}")
        db.add(envoi)
        crees.append(envoi)
    if crees:
        db.flush()
    return crees


def _alphabet_sms(texte: str) -> str:
    """Remplace les caractères hors de l'alphabet SMS (« — », « ï », « ê »…) par leur équivalent simple, pour envoyer
    moins de parties. Un texte qui n'y entre pas en entier (arabe) est gardé tel quel."""
    simple = ""
    for c in re.sub(r"«\s*|\s*»", '"', texte):
        if c not in _GSM:
            c = _REMPLACEMENTS.get(c) or "".join(
                x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x)
            )
        simple += c
    return simple if set(simple) <= _GSM else texte


def _corps_sms(contenu: str) -> str:
    longueur = max(20, get_settings().sms_gate_longueur_max)
    corps = get_settings().sms_gate_prefixe.rstrip() + " " + " ".join(contenu.split())
    corps = _alphabet_sms(corps)
    suite = "..." if set(corps) <= _GSM else "…"
    return corps if len(corps) <= longueur else corps[: longueur - len(suite)].rstrip() + suite


def _texte_du(db: Session, notification: Notification, user: User | None) -> str:
    """Texte réglé dans SMS_GATE_TEXTES pour ce type de plan et ce rôle, sinon le message de la notification."""
    from app.modules.notifications.service import PREFIXE_EXERCICE
    from app.modules.plans.models import Plan

    textes = get_settings().sms_gate_textes
    if not textes or user is None or notification.objet_type != "plan" or notification.message.startswith(PREFIXE_EXERCICE):
        return notification.message
    plan = db.get(Plan, notification.objet_id)
    if plan is None or plan.exercice:
        return notification.message
    return textes.get(f"{plan.type_code}:{user.role_code}") or notification.message


def _utc(moment: datetime) -> datetime:
    # SQLite rend les dates sans fuseau : elles sont écrites en UTC.
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _finir(db: Session, envoi: SmsEnvoi, notification: Notification, etat: str, erreur: str | None = None) -> None:
    from app.modules.notifications.service import PREFIXE_EXERCICE

    envoi.etat, envoi.erreur, envoi.traite_le = etat, erreur, datetime.now(UTC)
    action = {ENVOYE: "SMS_ENVOYE", ECHEC: "SMS_ECHEC", ABANDONNE: "SMS_ABANDONNE"}[etat]
    # Journal (CONSIGNES.md) : le compte destinataire et l'événement, jamais le numéro ni le texte (loi 25-11).
    journaliser(
        db, None, action, "notification", notification.id,
        destinataire=notification.destinataire_id, evenement=notification.evenement, tentatives=envoi.tentatives,
        motif=erreur, exercice=True if notification.message.startswith(PREFIXE_EXERCICE) else None,
    )


def envoyer_en_attente(db: Session, limite: int = 50) -> dict[str, int]:
    """Un essai pour chaque SMS en attente (les plus anciens d'abord) ; enregistré après chaque SMS."""
    compte = {ENVOYE: 0, ECHEC: 0, ABANDONNE: 0, A_ENVOYER: 0}
    if not sms_actif():
        return compte
    s = get_settings()
    limite_age = datetime.now(UTC) - timedelta(minutes=max(1, s.sms_gate_validite_minutes))
    ids = list(db.scalars(select(SmsEnvoi.id).where(SmsEnvoi.etat == A_ENVOYER).order_by(SmsEnvoi.id).limit(limite)))
    for envoi_id in ids:
        envoi = db.get(SmsEnvoi, envoi_id)
        if envoi is None or envoi.etat != A_ENVOYER:
            continue
        notification = db.get(Notification, envoi.notification_id)
        if notification is None:  # notification effacée (durées de conservation) : plus rien à envoyer
            db.delete(envoi)
            db.commit()
            continue
        destinataire = db.get(User, notification.destinataire_id)
        numero = _numero_du(destinataire)
        if numero is None:
            _finir(db, envoi, notification, ABANDONNE, "compte désactivé ou sans numéro de mobile autorisé")
        elif _utc(envoi.cree_le) < limite_age:
            _finir(db, envoi, notification, ABANDONNE, "message trop ancien, plus envoyé")
        else:
            envoi.tentatives += 1
            resultat = passerelle.envoyer(numero, _corps_sms(_texte_du(db, notification, destinataire)), envoi.reference)
            if resultat.envoye:
                _finir(db, envoi, notification, ENVOYE)
            elif resultat.definitif or envoi.tentatives >= max(1, s.sms_gate_essais_max):
                _finir(db, envoi, notification, ECHEC, resultat.erreur)
                log.warning("SMS non envoyé (notification %s) : %s.", notification.id, resultat.erreur)
            else:
                envoi.erreur = resultat.erreur
        compte[envoi.etat] += 1
        db.commit()
    return compte


# ---------------------------------------------------------------------- accusés renvoyés par le téléphone (ZSMS)

# Événement du téléphone -> état de remise gardé par CADM et action du journal.
ACCUSES = {
    "sms:sent": ("parti", "SMS_PARTI"),
    "sms:delivered": ("recu", "SMS_RECU"),
    "sms:failed": ("echoue", "SMS_ECHOUE"),
}
# Un accusé ne fait jamais reculer l'état : « reçu » reste « reçu » si un « parti » arrive après lui.
_ORDRE_REMISE = {None: 0, "parti": 1, "echoue": 2, "recu": 2}
_ACCUSES_INSCRITS = False


def accuses_actifs() -> bool:
    s = get_settings()
    return sms_actif() and bool(s.sms_gate_cle_signature) and bool(s.sms_gate_url_retour.strip())


def inscrire_accuses() -> None:
    """Une fois par processus (et de nouveau tant que ça échoue) : demande au téléphone d'envoyer les accusés à CADM."""
    global _ACCUSES_INSCRITS
    if _ACCUSES_INSCRITS or not accuses_actifs():
        return
    raison = passerelle.inscrire_accuses(get_settings().sms_gate_url_retour.strip())
    if raison is None:
        _ACCUSES_INSCRITS = True
        log.info("Accusés des SMS : adresse de retour inscrite auprès du téléphone.")
    else:
        _avertir_une_fois(f"Accusés des SMS non inscrits : {raison}.")


def signature_valide(corps: bytes, signature: str | None, horodatage: str | None) -> bool:
    """Signature du téléphone : HMAC-SHA256 (clé de signature de l'application) du corps suivi de l'horodatage."""
    s = get_settings()
    if not (s.sms_gate_cle_signature and signature and horodatage and horodatage.isdigit()):
        return False
    if abs(time.time() - int(horodatage)) > s.sms_gate_ecart_accuse_secondes:
        return False
    attendu = hmac.new(s.sms_gate_cle_signature.encode(), corps + horodatage.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, signature.strip().lower())


def recevoir_accuse(db: Session, corps: bytes) -> str:
    """Enregistre un accusé déjà vérifié. Rend « enregistre », « ignore » (événement ou SMS inconnu) ou « illisible »."""
    try:
        donnees = json.loads(corps)
        evenement = str(donnees["event"])
        detail = donnees.get("payload") or {}
        reference = str(detail["messageId"])
    except (ValueError, KeyError, TypeError):
        return "illisible"
    if evenement not in ACCUSES:
        return "ignore"
    envoi = db.scalar(select(SmsEnvoi).where(SmsEnvoi.reference == reference))
    if envoi is None:
        return "ignore"
    remise, action = ACCUSES[evenement]
    if _ORDRE_REMISE[remise] < _ORDRE_REMISE[envoi.remise] or envoi.remise == remise:
        return "ignore"
    # Seule la raison d'un échec est gardée, coupée ; jamais le numéro ni le texte (loi 25-11).
    motif = (str(detail.get("reason") or "")[:200] or None) if remise == "echoue" else None
    envoi.remise, envoi.remise_le, envoi.remise_motif = remise, datetime.now(UTC), motif
    notification = db.get(Notification, envoi.notification_id)
    journaliser(
        db, None, action, "notification", envoi.notification_id,
        destinataire=notification.destinataire_id if notification else None,
        evenement=notification.evenement if notification else None, motif=motif,
    )
    db.commit()
    return "enregistre"
