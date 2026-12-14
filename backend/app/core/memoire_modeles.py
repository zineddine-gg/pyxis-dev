"""Suite, tâche 9 : modèles locaux (dictée, kabyle, traduction) chargés à la demande et libérés après un délai
d'inactivité réglable (MODELES_INACTIVITE_MINUTES, 0 = jamais libérés).

Chaque service enregistre son modèle (`enregistrer`) avec la fonction qui le libère. Il entoure chaque usage du modèle
de `utilisation(nom)` : un modèle en cours de calcul n'est jamais libéré, et le délai repart de la fin du dernier
calcul. Une surveillance en arrière-plan (`demarrer_surveillance`, lancée par main.py) libère les modèles restés
inutilisés plus longtemps que le délai ; le calcul suivant recharge le modèle (quelques secondes).

Choix de l'application (rien ne l'impose) : délai de 15 minutes par défaut ; plus de préchargement au démarrage sauf
si DICTEE_PRECHAUFFAGE ou TRADUCTION_PRECHAUFFAGE le demandent.
"""

from __future__ import annotations

import gc
import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from app.core.config import get_settings

log = logging.getLogger("cadm.memoire")


@dataclass
class _Modele:
    liberer: Callable[[], None]
    en_cours: int = 0
    dernier_usage: float = field(default_factory=time.monotonic)
    charge: bool = False


_modeles: dict[str, _Modele] = {}
_verrou = threading.RLock()
_surveillance: threading.Thread | None = None
_arret = threading.Event()


def delai_secondes() -> float:
    """Délai d'inactivité avant de libérer un modèle ; 0 : les modèles restent chargés."""
    return max(0, get_settings().modeles_inactivite_minutes) * 60.0


def enregistrer(nom: str, liberer: Callable[[], None]) -> None:
    with _verrou:
        if nom in _modeles:
            _modeles[nom].liberer = liberer
        else:
            _modeles[nom] = _Modele(liberer=liberer)


@contextmanager
def utilisation(nom: str) -> Iterator[None]:
    """À placer autour du chargement et du calcul : le modèle est marqué chargé et ne peut pas être libéré tant qu'il
    sert ; le délai d'inactivité repart à la fin."""
    with _verrou:
        modele = _modeles[nom]
        modele.en_cours += 1
    try:
        yield
    finally:
        with _verrou:
            # Chargé ou non (refus avant chargement), le libérer ensuite ne coûte rien : on le marque chargé.
            modele.charge = True
            modele.en_cours -= 1
            modele.dernier_usage = time.monotonic()


def marquer_charge(nom: str) -> None:
    """Modèle chargé hors d'un calcul (préchargement) : le délai d'inactivité part de maintenant."""
    with _verrou:
        modele = _modeles[nom]
        modele.charge = True
        modele.dernier_usage = time.monotonic()


def etat() -> dict[str, dict]:
    """Pour l'état du service et les tests : chargé ou non, calculs en cours, secondes depuis le dernier usage."""
    maintenant = time.monotonic()
    with _verrou:
        return {
            nom: {"charge": m.charge, "en_cours": m.en_cours, "inactif_s": round(maintenant - m.dernier_usage, 1)}
            for nom, m in _modeles.items()
        }


def liberer_inactifs(maintenant: float | None = None) -> list[str]:
    """Libère les modèles chargés, sans calcul en cours, inutilisés depuis le délai. Renvoie leurs noms."""
    delai = delai_secondes()
    if delai <= 0:
        return []
    maintenant = time.monotonic() if maintenant is None else maintenant
    liberes = []
    with _verrou:
        for nom, modele in _modeles.items():
            if modele.charge and modele.en_cours == 0 and maintenant - modele.dernier_usage >= delai:
                try:
                    modele.liberer()
                except Exception:  # un échec ne doit pas arrêter la surveillance
                    log.warning("Libération du modèle %s impossible.", nom, exc_info=True)
                    continue
                modele.charge = False
                liberes.append(nom)
    if liberes:
        gc.collect()
        log.info("Modèles libérés après %d min sans usage : %s.", int(delai // 60), ", ".join(liberes))
    return liberes


def _boucle() -> None:
    while not _arret.is_set():
        delai = delai_secondes()
        # Vérifie quatre fois par délai, au plus toutes les minutes ; délai 0 : on revérifie le réglage chaque minute.
        pause = min(60.0, delai / 4) if delai > 0 else 60.0
        if _arret.wait(max(1.0, pause)):
            return
        try:
            liberer_inactifs()
        except Exception:
            log.warning("Surveillance de la mémoire des modèles : erreur.", exc_info=True)


def demarrer_surveillance() -> None:
    global _surveillance
    with _verrou:
        if _surveillance is not None and _surveillance.is_alive():
            return
        _arret.clear()
        _surveillance = threading.Thread(target=_boucle, name="memoire-modeles", daemon=True)
        _surveillance.start()


def arreter_surveillance() -> None:
    _arret.set()


__all__ = ["delai_secondes", "demarrer_surveillance", "enregistrer", "etat", "liberer_inactifs", "marquer_charge",
           "utilisation"]
