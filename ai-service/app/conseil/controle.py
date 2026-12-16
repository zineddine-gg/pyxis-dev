"""Contrôle de chaque élément rendu par le modèle, contre ce que le serveur a remis. Ce qui ne passe pas est retiré et
compté par motif ; rien n'est corrigé ni deviné. Le serveur de l'application refait ces contrôles et y ajoute les règles
de l'application (bon décideur, module mobilisé) avant d'afficher quoi que ce soit."""

from __future__ import annotations

import re

_CHIFFRES_ARABES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_NOMBRE = re.compile(r"\d+")
# Suite de chiffres qui ressemble à un numéro de téléphone (8 chiffres ou plus, avec séparateurs).
_TELEPHONE = re.compile(r"(?<!\d)(?:\+?\d[\s.\-]?){8,14}\d(?!\d)")


def nombres(texte: str) -> set[int]:
    return {int(n) for n in _NOMBRE.findall((texte or "").translate(_CHIFFRES_ARABES))}


def a_un_telephone(texte: str) -> bool:
    return bool(_TELEPHONE.search((texte or "").translate(_CHIFFRES_ARABES)))


class Compteur(dict):
    def retirer(self, motif: str) -> None:
        self[motif] = self.get(motif, 0) + 1


def nombres_permis(nombres_dossier: set[int], articles: set[str]) -> set[int]:
    permis = set(nombres_dossier) | set(range(0, 14))  # 0 à 13 : numéros de module et petits comptes
    for a in articles:  # « decret_19-59:12 » : les nombres de la référence elle-même
        permis |= nombres(a)
    return permis


def controler_conseil(c: dict, *, faits: set[str], actions: dict, articles: set[str], permis: set[int],
                      compteur: Compteur) -> bool:
    """Vrai si le conseil passe. `actions` : code → ActionAutorisee."""
    if c.get("action") not in actions:
        compteur.retirer("action_inconnue")
        return False
    if any(f not in faits for f in c.get("faits") or []):
        compteur.retirer("fait_inconnu")
        return False
    action = actions[c["action"]]
    if c.get("qui") not in action.qui:
        compteur.retirer("mauvais_decideur")
        return False
    if action.module == "obligatoire" and c.get("module") is None:
        compteur.retirer("module_manquant")
        return False
    if action.module == "interdit" and c.get("module") is not None:
        compteur.retirer("module_en_trop")
        return False
    if c.get("texte_officiel") is not None and c["texte_officiel"] not in articles:
        compteur.retirer("article_inconnu")
        return False
    texte = f"{c.get('raison', '')} {c.get('a_verifier', '')}"
    if a_un_telephone(texte):
        compteur.retirer("telephone")
        return False
    if not nombres(texte) <= permis:
        compteur.retirer("chiffre_absent")
        return False
    return True


def controler_constat(c: dict, *, faits: set[str], articles: set[str], permis: set[int], compteur: Compteur) -> bool:
    if any(f not in faits for f in c.get("faits") or []):
        compteur.retirer("fait_inconnu")
        return False
    if c.get("texte_officiel") is not None and c["texte_officiel"] not in articles:
        compteur.retirer("article_inconnu")
        return False
    if a_un_telephone(c.get("texte", "")):
        compteur.retirer("telephone")
        return False
    if not nombres(c.get("texte", "")) <= permis:
        compteur.retirer("chiffre_absent")
        return False
    return True
