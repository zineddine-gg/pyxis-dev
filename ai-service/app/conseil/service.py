"""Service du conseiller : un seul calcul à la fois dans ce processus, réflexion par étapes, contrôle, mesure du temps.

Étapes d'un conseil (journalisées avec leur durée) :
1. « proposer » : un appel au modèle, qui remplit d'abord « lecture » (les faits qui comptent) puis propose ;
2. « controler » : le serveur retire ce qui cite un fait, une action, un module ou un article inconnu, un chiffre
   absent du dossier, un mauvais décideur, un doublon ;
3. « relire » (si CONSEIL_RELECTURE=1) : le modèle relit ses conseils contre le dossier et dit lesquels garder ;
4. « garder » : ce qui reste est rendu ; rien de valide → liste vide et « manque ».
La tâche 45 mesure si l'étape 3 aide (eval/conseil, avec et sans relecture).
"""

from __future__ import annotations

import logging
import threading
import time

from pydantic import BaseModel, ValidationError

from . import consignes
from .client import ClientConseil
from .config import ReglagesConseil
from .controle import Compteur, controler_conseil, controler_constat, nombres_permis
from .schema import (
    DemandeAnomalies,
    DemandeApresExercice,
    DemandeConseil,
    Etape,
    ReponseConseils,
    ReponseModeleAnomalies,
    ReponseModeleApresExercice,
    ReponseModeleConseils,
    ReponseModeleEtSi,
    ReponseModeleRelecture,
    schema_pour_ollama,
)

journal = logging.getLogger("ai-service.conseil")


class ServiceOccupe(Exception):
    """Un autre calcul occupe le modèle depuis plus de CONSEIL_ATTENTE secondes."""


class ReponseNonConforme(Exception):
    """Réponse du modèle hors schéma : refusée, jamais devinée."""


class ServiceConseil:
    def __init__(self, reglages: ReglagesConseil, client: ClientConseil):
        self.reglages = reglages
        self.client = client
        self._verrou = threading.Lock()

    # ------------------------------------------------------------------------------------------ outils
    def _appel(self, messages: list[dict], modele: type[BaseModel], etapes: list[Etape], nom: str) -> BaseModel:
        debut = time.monotonic()
        brut = self.client.repondre(messages, schema_pour_ollama(modele))
        etapes.append(Etape(nom=nom, duree_ms=int((time.monotonic() - debut) * 1000)))
        try:
            return modele.model_validate_json(brut)
        except ValidationError as exc:
            # Seuls les types d'erreurs sont journalisés, jamais le texte du modèle.
            journal.warning("réponse du modèle refusée (%s) : %s", nom, sorted({e["type"] for e in exc.errors()}))
            raise ReponseNonConforme() from None

    def _prendre(self) -> None:
        if not self._verrou.acquire(timeout=self.reglages.attente_s):
            raise ServiceOccupe()

    # ------------------------------------------------------------------------------------------ conseils
    def conseiller(self, demande: DemandeConseil) -> ReponseConseils:
        """Lève ServiceOccupe, ModeleIndisponible, ModeleTropLent ou ReponseNonConforme."""
        self._prendre()
        try:
            return self._conseiller(demande)
        finally:
            self._verrou.release()

    def _conseiller(self, demande: DemandeConseil) -> ReponseConseils:
        debut = time.monotonic()
        etapes: list[Etape] = []
        compteur = Compteur()
        et_si = demande.cas == "et_si"
        modele = ReponseModeleEtSi if et_si else ReponseModeleConseils
        brut = self._appel(consignes.messages_conseil(demande), modele, etapes, "proposer")

        t = time.monotonic()
        faits = set(demande.faits)
        actions = {a.code: a for a in demande.actions}
        articles = set(demande.articles)
        permis = nombres_permis(set(demande.nombres), articles)

        def filtrer(conseils: list) -> list[dict]:
            gardes, vus = [], set()
            for c in conseils:
                d = c.model_dump()
                if not controler_conseil(d, faits=faits, actions=actions, articles=articles, permis=permis,
                                         compteur=compteur):
                    continue
                cle = (d["action"], d["module"])
                if cle in vus:
                    compteur.retirer("doublon")
                    continue
                vus.add(cle)
                gardes.append(d)
            return gardes

        if et_si:
            options = []
            for o in brut.options:
                conseils = filtrer(o.conseils)
                if any(n not in permis for n in _nombres_texte(o.titre + " " + o.hypothese)):
                    compteur.retirer("chiffre_absent")
                    continue
                if conseils:
                    options.append({"titre": o.titre, "hypothese": o.hypothese, "conseils": conseils})
                else:
                    compteur.retirer("option_vide")
            conseils_plats = [c for o in options for c in o["conseils"]]
        else:
            options, conseils_plats = [], filtrer(brut.conseils)
        etapes.append(Etape(nom="controler", duree_ms=int((time.monotonic() - t) * 1000)))

        relire = self.reglages.relecture if demande.relecture is None else demande.relecture
        if relire and conseils_plats:
            verdicts = self._appel(consignes.messages_relecture(demande, conseils_plats), ReponseModeleRelecture,
                                   etapes, "relire")
            retires = {v.numero for v in verdicts.verdicts if not v.garder}
            for v in verdicts.verdicts:
                if not v.garder:
                    compteur.retirer(f"relecture_{v.motif}")
            garde = {id(c) for i, c in enumerate(conseils_plats, 1) if i not in retires}
            if et_si:
                for o in options:
                    o["conseils"] = [c for c in o["conseils"] if id(c) in garde]
                options = [o for o in options if o["conseils"]]
            else:
                conseils_plats = [c for c in conseils_plats if id(c) in garde]
        etapes.append(Etape(nom="garder", duree_ms=0))
        conseils = [] if et_si else conseils_plats
        manque = list(brut.manque)
        if not conseils and not options and not manque:
            manque = ["pas_assez_d_elements"]
        return ReponseConseils(conseils=conseils, options=options, manque=manque, retires=dict(compteur),
                               etapes=etapes, modele=self.client.modele,
                               duree_ms=int((time.monotonic() - debut) * 1000))

    # ------------------------------------------------------------------------------------------ anomalies
    def anomalies(self, demande: DemandeAnomalies) -> dict:
        self._prendre()
        try:
            debut = time.monotonic()
            etapes: list[Etape] = []
            r = self._appel(consignes.messages_anomalies(demande), ReponseModeleAnomalies, etapes, "classer")
            # Le serveur de l'application fait les contrôles (clés, faits, chiffres) et les compte dans son journal.
            return {**r.model_dump(), "modele": self.client.modele, "etapes": [e.model_dump() for e in etapes],
                    "duree_ms": int((time.monotonic() - debut) * 1000)}
        finally:
            self._verrou.release()

    # ------------------------------------------------------------------------------------------ après exercice
    def apres_exercice(self, demande: DemandeApresExercice) -> dict:
        self._prendre()
        try:
            debut = time.monotonic()
            etapes: list[Etape] = []
            r = self._appel(consignes.messages_apres_exercice(demande), ReponseModeleApresExercice, etapes, "juger")
            compteur = Compteur()
            faits, articles = set(demande.faits), set(demande.articles)
            permis = nombres_permis(set(demande.nombres), articles)
            constats = [c.model_dump() for c in r.constats]
            constats = [c for c in constats if controler_constat(c, faits=faits, articles=articles, permis=permis,
                                                                compteur=compteur)]
            manque = list(r.manque) or ([] if constats else ["pas_assez_d_elements"])
            return {"constats": constats, "manque": manque, "retires": dict(compteur), "modele": self.client.modele,
                    "etapes": [e.model_dump() for e in etapes], "duree_ms": int((time.monotonic() - debut) * 1000)}
        finally:
            self._verrou.release()


def _nombres_texte(texte: str) -> set[int]:
    from .controle import nombres

    return nombres(texte)
