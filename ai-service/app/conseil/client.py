"""Appel au modèle de texte par Ollama (sur nos serveurs), et faux modèle pour les tests et l'évaluation en CI."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from .config import ReglagesConseil


class ModeleIndisponible(Exception):
    """Ollama injoignable, ou modèle absent (`code` : injoignable, modele_absent, erreur_modele)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class ModeleTropLent(Exception):
    """Le modèle n'a pas répondu dans le délai CONSEIL_TIMEOUT."""


class ClientConseil(Protocol):
    modele: str

    def repondre(self, messages: list[dict], schema: dict) -> str: ...


class ClientOllama:
    def __init__(self, reglages: ReglagesConseil, fabrique: Callable[..., Any] | None = None):
        if fabrique is None:
            import ollama

            fabrique = ollama.Client
        self.modele = reglages.modele
        self._keep_alive = reglages.keep_alive
        self._num_ctx = reglages.num_ctx
        self._client = fabrique(host=reglages.ollama_host, timeout=reglages.timeout_s)

    def repondre(self, messages: list[dict], schema: dict) -> str:
        import ollama

        try:
            reponse = self._client.chat(model=self.modele, messages=messages, format=schema,
                                        options={"temperature": 0, "num_ctx": self._num_ctx},
                                        keep_alive=self._keep_alive)
        except httpx.TimeoutException:
            raise ModeleTropLent() from None
        except (ConnectionError, httpx.TransportError):
            raise ModeleIndisponible("injoignable") from None
        except ollama.ResponseError as exc:
            raise ModeleIndisponible("modele_absent" if exc.status_code == 404 else "erreur_modele") from None
        message = reponse["message"] if isinstance(reponse, dict) else reponse.message
        contenu = message["content"] if isinstance(message, dict) else message.content
        return contenu or ""


class FauxModele:
    """Faux modèle : rend des réponses préparées, dans l'ordre (ou par une fonction des messages). Sert aux tests et à
    l'évaluation en CI (aucune carte graphique). Garde les messages reçus pour vérifier ce qui part au modèle."""

    modele = "faux-modele"

    def __init__(self, reponses: list | Callable[[list[dict], dict], Any]):
        self._reponses = reponses
        self.recus: list[list[dict]] = []

    def repondre(self, messages: list[dict], schema: dict) -> str:
        self.recus.append(messages)
        if callable(self._reponses):
            r = self._reponses(messages, schema)
        else:
            r = self._reponses.pop(0) if self._reponses else {}
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
