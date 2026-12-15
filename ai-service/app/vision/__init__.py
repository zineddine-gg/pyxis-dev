"""Analyse des photos des signalements par un modèle de vision local (Ollama).

Suite 5, tâche 32. Ce module décrit seulement ce qui est visible sur une photo. Il ne confirme, ne rejette, ne classe
et ne route aucun signalement : seule la Protection civile (PCO du module 1) décide. Aucune photo ne quitte nos
serveurs : le modèle tourne dans Ollama, sur la machine indiquée par OLLAMA_HOST.

Fichiers :
- config.py : réglages lus dans l'environnement ;
- schema.py : la réponse imposée au modèle et son contrôle côté serveur ;
- image.py : lecture, réduction et retrait des métadonnées (EXIF) de l'image ;
- consignes.py : les consignes données au modèle ;
- client.py : l'appel à Ollama et la traduction de ses erreurs ;
- service.py : une seule analyse à la fois, mesure du temps, contrôle de la réponse.
"""

from .config import ReglagesVision, lire_reglages
from .schema import AnalyseVision, ElementVu, ReponseAnalyse
from .service import ServiceVision

__all__ = ["AnalyseVision", "ElementVu", "ReglagesVision", "ReponseAnalyse", "ServiceVision", "lire_reglages"]
