"""Appel de la passerelle SMS Gate (application Android open source « SMS Gateway for Android », capcom6) en mode
« serveur local » : le téléphone reçoit la demande directement sur le réseau local et envoie le SMS avec sa carte SIM.

Documentation lue le 15/12/2026 (https://docs.sms-gate.app/getting-started/local-server/) : POST http://<ip>:8080/message,
authentification Basic (identifiant et mot de passe affichés par l'application), corps JSON
{"textMessage": {"text": ...}, "phoneNumbers": ["+213…"]}, numéros au format E.164 ; « id » facultatif (un id déjà
reçu est refusé : conflit) ; « simNumber » pour choisir la carte SIM (1 à 3).

Confidentialité (demande de l'utilisateur, 15/12) : aucun message ne passe par un service cloud.
- L'adresse du service cloud de SMS Gate (*.sms-gate.app) est refusée : l'envoi reste désactivé.
- Aucun proxy des variables d'environnement n'est utilisé (trust_env=False) et aucune redirection n'est suivie : la
  demande va droit à l'adresse réglée.
Le SMS passe ensuite par l'opérateur mobile de la carte SIM (accepté par l'utilisateur).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings

log = logging.getLogger("cadm.sms")

# Domaine du service cloud de SMS Gate (api.sms-gate.app) : jamais utilisé par CADM.
DOMAINE_CLOUD = "sms-gate.app"
# Numéro mobile algérien tel qu'il est gardé sur le compte (auth/schemas.py) : 0 + 5/6/7 + 8 chiffres.
_MOBILE_DZ = re.compile(r"^0([567]\d{8})$")
# Transport HTTP remplacé par les tests (faux serveur SMS Gate) ; None : réseau réel.
_TRANSPORT: httpx.BaseTransport | None = None


def adresse_refusee(url: str) -> str | None:
    """Raison du refus de l'adresse de la passerelle, ou None si elle est acceptée."""
    morceaux = urlsplit(url.strip())
    if morceaux.scheme not in ("http", "https") or not morceaux.hostname:
        return "adresse de la passerelle invalide (attendu : http://<adresse du téléphone>:8080)"
    hote = morceaux.hostname.lower().rstrip(".")
    if hote == DOMAINE_CLOUD or hote.endswith("." + DOMAINE_CLOUD):
        return "adresse du service cloud de SMS Gate refusée : seul le mode serveur local (ou privé) est accepté"
    return None


def numero_e164(telephone: str | None) -> str | None:
    """Numéro du compte au format international (+213…), ou None s'il n'est pas un mobile algérien valide."""
    if not telephone:
        return None
    chiffres = re.sub(r"\D", "", telephone)
    if (m := _MOBILE_DZ.match(chiffres)) is not None:
        return f"+213{m.group(1)}"
    if chiffres.startswith("213") and _MOBILE_DZ.match("0" + chiffres[3:]):
        return f"+{chiffres}"
    return None


@dataclass
class Resultat:
    envoye: bool
    # Erreur qui ne changera pas en réessayant (numéro ou message refusé par la passerelle).
    definitif: bool = False
    erreur: str | None = None


def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(
        transport=_TRANSPORT,
        auth=(s.sms_gate_utilisateur, s.sms_gate_mot_de_passe),
        timeout=s.sms_gate_delai_secondes,
        trust_env=False,
        follow_redirects=False,
    )


def envoyer(numero: str, contenu: str, reference: str) -> Resultat:
    """Demande l'envoi d'un SMS au téléphone passerelle. Ne lève pas d'exception : le résultat dit quoi faire."""
    s = get_settings()
    corps: dict = {"id": reference, "textMessage": {"text": contenu}, "phoneNumbers": [numero]}
    if s.sms_gate_sim:
        corps["simNumber"] = s.sms_gate_sim
    url = s.sms_gate_url.strip().rstrip("/") + "/message"
    try:
        with _client() as client:
            reponse = client.post(url, json=corps)
    except httpx.HTTPError as exc:
        # Téléphone éteint, hors du réseau, application arrêtée : on réessaiera.
        return Resultat(False, erreur=f"passerelle injoignable ({type(exc).__name__})")
    code = reponse.status_code
    if 200 <= code < 300:
        return Resultat(True)
    if code == 409:
        # Même identifiant déjà reçu : le message a été accepté lors d'un essai précédent.
        return Resultat(True)
    if code in (401, 403):
        return Resultat(False, erreur=f"identifiant ou mot de passe de la passerelle refusé ({code})")
    if code in (400, 422):
        return Resultat(False, definitif=True, erreur=f"message refusé par la passerelle ({code})")
    if 300 <= code < 400:
        return Resultat(False, erreur=f"redirection refusée ({code})")
    return Resultat(False, erreur=f"erreur de la passerelle ({code})")


# Accusés : événements que le téléphone renvoie à CADM, avec l'identifiant fixe de chaque inscription (une nouvelle
# inscription sous le même identifiant remplace l'ancienne : pas de doublon si CADM redémarre).
EVENEMENTS_ACCUSES = {"sms:sent": "cadm-sms-parti", "sms:delivered": "cadm-sms-recu", "sms:failed": "cadm-sms-echoue"}


def inscrire_accuses(url_retour: str) -> str | None:
    """Demande au téléphone d'envoyer les accusés à `url_retour`. Rend None si c'est fait, sinon la raison."""
    url = get_settings().sms_gate_url.strip().rstrip("/") + "/webhooks"
    try:
        with _client() as client:
            for evenement, ident in EVENEMENTS_ACCUSES.items():
                reponse = client.post(url, json={"id": ident, "url": url_retour, "event": evenement})
                if not 200 <= reponse.status_code < 300:
                    # SMS Gate refuse une adresse http du réseau local (https ou 127.0.0.1 seulement) : ZSMS l'accepte.
                    return f"inscription des accusés refusée par le téléphone ({reponse.status_code})"
    except httpx.HTTPError as exc:
        return f"passerelle injoignable ({type(exc).__name__})"
    return None
