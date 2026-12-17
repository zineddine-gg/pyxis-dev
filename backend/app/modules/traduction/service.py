"""Traduction locale français / arabe / kabyle / anglais, sans service Internet (confidentialité des comptes rendus).

Le moteur est NLLB-200 (facebook/nllb-200-distilled-600M) converti une fois en CTranslate2 (int8) dans
TRADUCTION_MODELE_DIR, avec son tokenizer.json (voir docs/dictee_vocale.md). Il tourne sur le processeur du serveur.
Si la bibliothèque ou le modèle manquent, la traduction répond 503 avec une explication : le reste de la plateforme
fonctionne normalement.

Le texte est découpé en lignes puis en phrases (200 jetons au plus par morceau), traduit morceau par morceau et
recomposé (les retours à la ligne sont conservés). Ni le texte d'origine ni la traduction ne sont écrits sur le disque
ou dans les journaux : seulement les langues, la longueur et la durée.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from functools import lru_cache
from pathlib import Path

from app.core import memoire_modeles
from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, DomainError
from app.modules.dictee.kabyle import normaliser_texte as normaliser_kabyle

log = logging.getLogger("cadm.traduction")

# Codes de langue du modèle NLLB-200.
CODES = {"fr": "fra_Latn", "ar": "arb_Arab", "kab": "kab_Latn", "en": "eng_Latn"}
LANGUES = tuple(CODES)
TAILLE_MAX = 4000  # caractères par demande
JETONS_MAX = 200  # jetons par morceau traduit
FIN = "</s>"

# Lettres propres à l'écriture latine du kabyle (absentes du français), y compris ε et γ grecs, souvent tapés à la
# place de ɛ et ɣ.
LETTRES_KABYLES = set("ɛɣḍṭẓṛṣḥčǧţƐƔḌṬẒṚṢḤČǦŢεγΕΓ")
# Mots kabyles fréquents qui n'existent pas en français (écrits aussi sans lettres spéciales).
MOTS_KABYLES = {
    "ad", "ur", "deg", "seg", "yer", "ger", "gar", "akken", "akka", "acu", "amek", "anwa", "anida", "ansi", "melmi",
    "maca", "ihi", "ula", "yella", "tella", "llan", "nekk", "kecc", "kemm", "netta", "nettat", "nekkni", "kunwi",
    "nutni", "yiwen", "yiwet", "azul", "tanemmirt", "ttxil", "tura", "assa", "azekka", "idelli", "aman", "axxam",
    "tamurt", "taddart", "tamdint", "abrid", "times", "imdanen", "argaz", "tamettut", "aqcic", "taqcict", "dagi",
    "dinna", "ayen", "zdat", "deffir", "ddaw", "nnig", "imi", "macci", "werjin", "iwakken", "ugar", "ttwali",
    "yegguma", "ihaz", "ixxamen", "tiddar", "lehreq", "lḥerq",
}
# Mots outils fréquents : un texte latin qui n'est pas kabyle est anglais s'il en a plus d'anglais que de français.
MOTS_ANGLAIS = {
    "the", "and", "is", "are", "was", "were", "of", "to", "in", "with", "for", "from", "at", "by", "this", "that",
    "there", "we", "they", "have", "has", "had", "not", "near", "please", "help", "people", "injured", "fire",
    "flood", "house", "houses", "road", "water", "village", "need", "our", "my", "it", "be", "been", "will", "can",
}
MOTS_FRANCAIS = {
    "le", "la", "les", "de", "des", "du", "et", "est", "sont", "un", "une", "dans", "sur", "avec", "pour", "pas",
    "nous", "vous", "il", "elle", "ils", "au", "aux", "ce", "cette", "qui", "que", "feu", "maison", "maisons",
    "près", "route", "eau", "blessés", "secours", "par", "en", "ne", "se", "son", "sa", "ses",
}
_ARABE = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")
_MOTS = re.compile(r"[^\W\d_]+", re.UNICODE)
_FIN_DE_PHRASE = re.compile(r"(?<=[.!?؟…])\s+")
_PAUSE = re.compile(r"(?<=[,;:،؛])\s+")

_verrou = threading.Lock()


class TraductionIndisponible(DomainError):
    """503 : moteur de traduction absent ou en panne."""

    status_code = 503


def dossier() -> Path:
    chemin = Path(get_settings().traduction_modele_dir)
    if not chemin.is_absolute():
        chemin = Path(__file__).resolve().parents[3] / chemin
    return chemin


def etat() -> tuple[bool, str]:
    try:
        import ctranslate2  # noqa: F401
        import tokenizers  # noqa: F401
    except Exception:  # bibliothèques absentes ou incomplètes
        return False, "Traduction indisponible : les bibliothèques ctranslate2 et tokenizers ne sont pas installées sur le serveur."
    d = dossier()
    if not (d / "model.bin").is_file() or not (d / "tokenizer.json").is_file():
        return False, f"Traduction indisponible : le modèle n'est pas installé ({d.name}). Voir docs/dictee_vocale.md."
    return True, "Traduction disponible (modèle local, sans Internet)."


class Moteur:
    """Modèle NLLB-200 (CTranslate2) et son tokenizer. Processeur en int8 par défaut ; suite 8, tâche 59 : carte
    graphique NVIDIA (int8_float16) avec TRADUCTION_MATERIEL=cuda, et retour sur le processeur si elle échoue."""

    def __init__(self, chemin: Path):
        import ctranslate2
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(chemin / "tokenizer.json"))
        self.materiel = "processeur"
        if get_settings().traduction_materiel == "cuda":
            try:
                self.traducteur = ctranslate2.Translator(str(chemin), device="cuda", compute_type="int8_float16")
                self.materiel = "carte graphique"
                return
            except Exception:
                log.warning("Modèle de traduction %s : carte graphique impossible, processeur.", chemin.name,
                            exc_info=True)
        self.traducteur = ctranslate2.Translator(str(chemin), device="cpu", compute_type="int8")

    def jetons(self, texte: str) -> list[str]:
        return self.tokenizer.encode(texte, add_special_tokens=False).tokens

    def traduire(self, sources: list[list[str]], prefixes: list[list[str]]) -> list[list[str]]:
        resultats = self.traducteur.translate_batch(
            sources,
            target_prefix=prefixes,
            beam_size=4,
            max_decoding_length=256,
            max_batch_size=8,
            # Sans cette légère prime à la longueur, NLLB laisse parfois tomber la fin d'une phrase après une virgule
            # (« …près d'El Kseur, évacuez immédiatement. » perdait « évacuez » ; « …, ne traversez pas les zones
            # inondées » disparaissait) : une consigne de sécurité ne doit jamais être omise.
            length_penalty=1.2,
        )
        return [r.hypotheses[0] for r in resultats]

    def texte(self, jetons: list[str]) -> str:
        ids = [i for i in (self.tokenizer.token_to_id(j) for j in jetons) if i is not None]
        return self.tokenizer.decode(ids, skip_special_tokens=True)


@lru_cache(maxsize=1)
def _charger(chemin: str) -> Moteur:
    log.info("Chargement du modèle de traduction %s", Path(chemin).name)
    return Moteur(Path(chemin))


def _moteur() -> Moteur:
    ok, raison = etat()
    if not ok:
        raise TraductionIndisponible(raison)
    # Un seul chargement même si deux traductions arrivent en même temps.
    with _verrou:
        return _charger(str(dossier()))


def prechauffer() -> None:
    """Charge le modèle au démarrage du serveur (en arrière-plan) : la première traduction n'attend pas."""
    if not etat()[0]:
        return
    try:
        with memoire_modeles.utilisation(MEMOIRE):
            _moteur()
        log.info("Modèle de traduction chargé : %s.", dossier().name)
    except Exception:  # la traduction se chargera à la première demande
        log.warning("Préchargement du modèle de traduction impossible.")


MEMOIRE = "traduction"


def liberer_modele() -> None:
    """Suite, tâche 9 : libère le moteur (surveillance de la mémoire, jamais pendant une traduction). Les traductions
    déjà faites restent en cache ; la traduction suivante d'un nouveau texte recharge le moteur."""
    with _verrou:
        _charger.cache_clear()


memoire_modeles.enregistrer(MEMOIRE, liberer_modele)


def vider_caches() -> None:
    """Oublie le moteur chargé et les traductions gardées en mémoire (tests, changement de modèle)."""
    _charger.cache_clear()
    _traduire_texte.cache_clear()


# ---------------------------------------------------------------------- langue et découpage


def detecter_langue(texte: str) -> str:
    """Reconnaissance locale et simple : écriture arabe → ar ; lettres ou mots kabyles → kab ; mots outils anglais
    plus nombreux que les français → en ; sinon fr."""
    arabe = len(_ARABE.findall(texte))
    lettres = sum(1 for c in texte if c.isalpha())
    if arabe and arabe >= lettres - arabe:
        return "ar"
    if any(c in LETTRES_KABYLES for c in texte):
        return "kab"
    mots = [m.lower() for m in _MOTS.findall(texte)]
    kabyles = sum(1 for m in mots if m in MOTS_KABYLES)
    if kabyles >= 2 or (kabyles == 1 and len(mots) <= 4):
        return "kab"
    anglais = sum(1 for m in mots if m in MOTS_ANGLAIS)
    return "en" if anglais > sum(1 for m in mots if m in MOTS_FRANCAIS) else "fr"


def _paquets(morceaux: list[str], separateur: str, moteur) -> list[str]:
    """Regroupe des morceaux consécutifs tant qu'ils tiennent dans JETONS_MAX jetons."""
    paquets: list[str] = []
    courant, taille = "", 0
    for morceau in morceaux:
        n = len(moteur.jetons(morceau))
        if courant and taille + n > JETONS_MAX:
            paquets.append(courant)
            courant, taille = "", 0
        courant = f"{courant}{separateur}{morceau}" if courant else morceau
        taille += n
    if courant:
        paquets.append(courant)
    return paquets


def _couper_phrase(phrase: str, moteur) -> list[str]:
    """Une phrase trop longue est coupée aux virgules, puis entre les mots si nécessaire."""
    if len(moteur.jetons(phrase)) <= JETONS_MAX:
        return [phrase]
    resultat: list[str] = []
    for partie in _PAUSE.split(phrase):
        if len(moteur.jetons(partie)) <= JETONS_MAX:
            resultat.append(partie)
        else:
            resultat += _paquets(partie.split(), " ", moteur)
    return _paquets(resultat, " ", moteur)


def decouper(texte: str, moteur) -> list[list[str]]:
    """Lignes → morceaux à traduire (phrases de 200 jetons au plus) ; une ligne vide reste une liste vide."""
    lignes = []
    for ligne in texte.split("\n"):
        phrases = [p for p in _FIN_DE_PHRASE.split(ligne.strip()) if p]
        lignes.append([m for p in phrases for m in _couper_phrase(p, moteur)])
    return lignes


# ---------------------------------------------------------------------- traduction


def _traduire_morceaux(moteur, morceaux: list[str], source: str, cible: str) -> list[str]:
    """Recette NLLB : [code source] + jetons + </s> ; préfixe [code cible] ; le code est retiré de la sortie."""
    sources = [[CODES[source], *moteur.jetons(m), FIN] for m in morceaux]
    hypotheses = moteur.traduire(sources, [[CODES[cible]] for _ in morceaux])
    traduits = [moteur.texte(h[1:] if h and h[0] == CODES[cible] else h).strip() for h in hypotheses]
    # NLLB écrit parfois le kabyle avec ε et γ grecs : ramené à l'écriture latine usuelle (ɛ, ɣ), comme la dictée.
    return [normaliser_kabyle(t) for t in traduits] if cible == "kab" else traduits


@lru_cache(maxsize=256)
def _traduire_texte(texte: str, source: str, cible: str) -> str:
    """Même texte, mêmes langues : traduit une seule fois (les consignes sont lues par beaucoup de citoyens).
    Le cache reste en mémoire, jamais sur le disque."""
    moteur = _moteur()
    lignes = decouper(texte, moteur)
    morceaux = [m for ligne in lignes for m in ligne]
    traduits = iter(_traduire_morceaux(moteur, morceaux, source, cible) if morceaux else [])
    return "\n".join(" ".join(next(traduits) for _ in ligne) for ligne in lignes).strip()


def traduire(texte: str, source: str = "auto", cible: str = "fr") -> dict:
    texte = (texte or "").strip()
    if not texte:
        raise BusinessRuleError("Texte vide : rien à traduire.")
    if len(texte) > TAILLE_MAX:
        raise BusinessRuleError(f"Texte trop long : {TAILLE_MAX} caractères au plus.")
    if cible not in CODES:
        raise BusinessRuleError("Langue cible inconnue (fr, ar, kab ou en).")
    if source == "auto":
        source = detecter_langue(texte)
    if source not in CODES:
        raise BusinessRuleError("Langue source inconnue (auto, fr, ar, kab ou en).")
    if source == cible:
        return {"texte": texte, "source": source, "cible": cible}
    debut = time.perf_counter()
    try:
        with memoire_modeles.utilisation(MEMOIRE):
            traduction = _traduire_texte(texte, source, cible)
    except DomainError:
        raise
    except Exception as exc:  # panne du moteur : le texte d'origine reste lisible
        log.error("Échec de la traduction %s → %s (%s).", source, cible, type(exc).__name__)
        raise TraductionIndisponible("Traduction indisponible pour le moment : le texte d'origine reste affiché.") from exc
    # Diagnostic sans le contenu (ni le texte ni sa traduction ne sont écrits dans les journaux).
    log.info("Traduction %s → %s : %d caractères en %.1f s.", source, cible, len(texte), time.perf_counter() - debut)
    return {"texte": traduction, "source": source, "cible": cible}
