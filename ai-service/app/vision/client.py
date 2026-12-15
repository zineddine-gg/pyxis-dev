"""Appel au modèle de vision par Ollama, et traduction de ses erreurs.

Le modèle tourne dans Ollama, sur nos serveurs (OLLAMA_HOST). Aucune autre adresse n'est jamais appelée.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

import httpx

from .config import ReglagesVision
from .consignes import CONSIGNES_SYSTEME, DEMANDE
from .schema import schema_pour_ollama


class ModeleIndisponible(Exception):
    """Ollama injoignable, ou modèle absent d'Ollama (`code` : injoignable, modele_absent, erreur_modele)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class ModeleTropLent(Exception):
    """Le modèle n'a pas répondu dans le délai VISION_TIMEOUT."""


class ClientVision(Protocol):
    """Ce dont le service a besoin : envoyer une image JPEG, recevoir le texte JSON rendu par le modèle."""

    modele: str

    def decrire(self, image_jpeg: bytes) -> str: ...


def messages_pour(image_jpeg: bytes) -> list[dict[str, Any]]:
    """Les messages envoyés au modèle : les consignes fixes, une demande fixe et l'image. Rien d'autre."""
    return [
        {"role": "system", "content": CONSIGNES_SYSTEME},
        {"role": "user", "content": DEMANDE, "images": [image_jpeg]},
    ]


class ClientOllama:
    """Client réel : le paquet Python `ollama`, avec le délai et la durée de maintien en mémoire réglés."""

    def __init__(self, reglages: ReglagesVision, fabrique: Callable[..., Any] | None = None):
        if fabrique is None:
            import ollama

            fabrique = ollama.Client
        self.modele = reglages.modele
        self._keep_alive = reglages.keep_alive
        self._client = fabrique(host=reglages.ollama_host, timeout=reglages.timeout_s)

    def decrire(self, image_jpeg: bytes) -> str:
        import ollama

        try:
            reponse = self._client.chat(
                model=self.modele,
                messages=messages_pour(image_jpeg),
                format=schema_pour_ollama(),
                options={"temperature": 0},
                keep_alive=self._keep_alive,
            )
        except httpx.TimeoutException:
            raise ModeleTropLent() from None
        except ConnectionError:
            raise ModeleIndisponible("injoignable") from None
        except httpx.TransportError:
            raise ModeleIndisponible("injoignable") from None
        except ollama.ResponseError as exc:
            if exc.status_code == 404:
                raise ModeleIndisponible("modele_absent") from None
            raise ModeleIndisponible("erreur_modele") from None
        message = reponse["message"] if isinstance(reponse, dict) else reponse.message
        contenu = message["content"] if isinstance(message, dict) else message.content
        return contenu or ""
