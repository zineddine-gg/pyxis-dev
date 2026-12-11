"""Numéros des comptes créés sans rôle par l'administrateur (sprint 6, D9).

- Profil « responsable » (futur directeur ou suppléant, PCO) : un numéro fixe et deux numéros mobiles.
- Profil « agent » : deux numéros mobiles, pas de fixe.
- Fixe : exactement 9 chiffres commençant par l'indicatif de la wilaya (034 pour Béjaïa, réglage
  TELEPHONE_FIXE_INDICATIFS). Mobile : exactement 10 chiffres commençant par 05, 06 ou 07.
- Espaces, points et tirets sont acceptés entre les chiffres ; le numéro est enregistré en chiffres seuls.
- Les deux mobiles sont différents.

Chaque message d'erreur dit quel numéro est faux et pourquoi.
"""

from __future__ import annotations

import re

from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError

# Profil de la personne, choisi par l'administrateur à la création du compte.
PROFILS = {
    "responsable": "Responsable (futur directeur ou suppléant)",
    "agent": "Agent",
}

LONGUEUR_FIXE = 9
LONGUEUR_MOBILE = 10
PREFIXES_MOBILE = ("05", "06", "07")

_CARACTERES_PERMIS = re.compile(r"^[0-9 .\-]+$")
_SEPARATEURS = re.compile(r"[ .\-]")


def indicatifs_fixe() -> list[str]:
    """Indicatifs acceptés pour le fixe, depuis la configuration (par défaut ["034"])."""
    return [i for i in (re.sub(r"\D", "", str(x)) for x in get_settings().telephone_fixe_indicatifs) if i]


def _liste(elements: list[str] | tuple[str, ...]) -> str:
    """« 034 », « 034 ou 044 », « 05, 06 ou 07 »."""
    elements = list(elements)
    if len(elements) <= 1:
        return "".join(elements)
    return f"{', '.join(elements[:-1])} ou {elements[-1]}"


def _chiffres(valeur: object, nom: str) -> str | None:
    """Chiffres seuls du numéro, ou None s'il est vide. Refuse tout autre caractère que les séparateurs permis."""
    if valeur is None:
        return None
    texte = str(valeur).strip()
    if not texte:
        return None
    if not _CARACTERES_PERMIS.match(texte):
        raise BusinessRuleError(
            f"{nom} « {texte} » : seuls les chiffres sont acceptés, séparés au besoin par des espaces, des points ou des tirets."
        )
    return _SEPARATEURS.sub("", texte)


def verifier_fixe(valeur: object) -> str | None:
    chiffres = _chiffres(valeur, "Numéro fixe")
    if chiffres is None:
        return None
    if len(chiffres) != LONGUEUR_FIXE:
        raise BusinessRuleError(
            f"Numéro fixe « {str(valeur).strip()} » : il faut exactement {LONGUEUR_FIXE} chiffres ({len(chiffres)} donnés), "
            "par exemple 034 12 34 56."
        )
    indicatifs = indicatifs_fixe()
    if not any(chiffres.startswith(i) for i in indicatifs):
        raise BusinessRuleError(
            f"Numéro fixe « {str(valeur).strip()} » : il doit commencer par l'indicatif {_liste(indicatifs)} de la wilaya."
        )
    return chiffres


def verifier_mobile(valeur: object, nom: str) -> str | None:
    chiffres = _chiffres(valeur, nom)
    if chiffres is None:
        return None
    if len(chiffres) != LONGUEUR_MOBILE:
        raise BusinessRuleError(
            f"{nom} « {str(valeur).strip()} » : il faut exactement {LONGUEUR_MOBILE} chiffres ({len(chiffres)} donnés), "
            "par exemple 0555 12 34 56."
        )
    if not chiffres.startswith(PREFIXES_MOBILE):
        raise BusinessRuleError(f"{nom} « {str(valeur).strip()} » : un numéro mobile commence par {_liste(PREFIXES_MOBILE)}.")
    return chiffres


def verifier_numeros(profil: object, fixe: object, mobile1: object, mobile2: object) -> tuple[str, str | None, str, str]:
    """Contrôle le profil et les numéros d'un compte sans rôle ; renvoie (profil, fixe, mobile 1, mobile 2) normalisés."""
    profil = str(profil or "").strip()
    if profil not in PROFILS:
        raise BusinessRuleError("Choisissez le profil du compte : responsable (futur directeur ou suppléant) ou agent.")
    if profil == "agent" and _chiffres(fixe, "Numéro fixe") is not None:
        raise BusinessRuleError("Un agent n'a pas de numéro fixe : laissez ce champ vide (ses deux numéros mobiles suffisent).")
    fixe_ok = verifier_fixe(fixe)
    if profil == "responsable" and fixe_ok is None:
        raise BusinessRuleError(
            "Numéro fixe manquant : il est obligatoire pour un responsable (futur directeur ou suppléant), "
            "par exemple 034 12 34 56."
        )
    mobiles = []
    for valeur, nom in ((mobile1, "Mobile 1"), (mobile2, "Mobile 2")):
        mobile = verifier_mobile(valeur, nom)
        if mobile is None:
            raise BusinessRuleError(f"{nom} manquant : deux numéros mobiles sont obligatoires, par exemple 0555 12 34 56.")
        mobiles.append(mobile)
    if mobiles[0] == mobiles[1]:
        raise BusinessRuleError("Les deux numéros mobiles doivent être différents.")
    return profil, fixe_ok, mobiles[0], mobiles[1]
