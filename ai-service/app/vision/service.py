"""Service d'analyse : une seule analyse à la fois, contrôle de la réponse, mesure du temps."""

from __future__ import annotations

import logging
import threading
import time

from pydantic import ValidationError

from .client import ClientVision
from .config import ReglagesVision
from .image import preparer_image
from .schema import AnalyseVision, ReponseAnalyse

journal = logging.getLogger("ai-service.vision")


class ServiceOccupe(Exception):
    """Une autre analyse occupe le modèle depuis plus de VISION_ATTENTE secondes."""


class ReponseNonConforme(Exception):
    """La réponse du modèle ne respecte pas le schéma ou les règles : elle est refusée, jamais devinée."""


class ServiceVision:
    def __init__(self, reglages: ReglagesVision, client: ClientVision):
        self.reglages = reglages
        self.client = client
        # Une seule analyse à la fois dans ce processus : la carte graphique (6 Go sur le PC de test) est partagée avec
        # le modèle de texte. Lancer le service avec un seul processus (voir docs-projet/ANALYSE_PHOTO.md).
        self._verrou = threading.Lock()

    def analyser(self, donnees: bytes) -> ReponseAnalyse:
        """Prépare l'image, interroge le modèle et contrôle sa réponse. Lève ImageIllisible, ServiceOccupe,
        ModeleIndisponible, ModeleTropLent ou ReponseNonConforme."""
        image = preparer_image(
            donnees,
            cote_max=self.reglages.cote_max,
            taille_max_octets=self.reglages.taille_max_octets,
            pixels_max=self.reglages.pixels_max,
        )
        if not self._verrou.acquire(timeout=self.reglages.attente_s):
            raise ServiceOccupe()
        try:
            debut = time.monotonic()
            brut = self.client.decrire(image)
            duree_ms = int((time.monotonic() - debut) * 1000)
        finally:
            self._verrou.release()
        try:
            analyse = AnalyseVision.model_validate_json(brut)
        except ValidationError as exc:
            # Seuls les types d'erreurs sont journalisés, jamais le texte du modèle (il pourrait décrire une personne).
            journal.warning("réponse du modèle refusée : %s", sorted({e["type"] for e in exc.errors()}))
            raise ReponseNonConforme() from None
        return ReponseAnalyse(analyse=analyse, modele=self.client.modele, duree_ms=duree_ms)
