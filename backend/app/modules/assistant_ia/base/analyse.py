"""Suite 6, tâche 38 : compréhension de la question par règles et vocabulaire (aucun modèle).

Sortie : le sujet (modules, communes, personne visée), l'information voulue (numéros, personnes, tâches, moyens, état,
liste, nombre, interventions), les filtres (disponible, en cours, en retard, aujourd'hui, mon module, ma commune), la
famille de question (plan, zones, hébergement…), et les marques du dialogue (suite, correction, annulation, choix).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.modules.assistant_ia.base.normalisation import contient_arabe, mots, normaliser, proche, sans_article

_FICHIER = Path(__file__).with_name("vocabulaire.json")
_MODULE_NUMERO = re.compile(r"^m(\d{1,2})$")


@dataclass(frozen=True)
class Expression:
    mots: tuple[str, ...]
    categorie: str
    valeur: str


@dataclass
class Analyse:
    texte: str
    norm: str
    arabe: bool
    modules: list[int] = field(default_factory=list)
    tous: bool = False
    communes: list[int] = field(default_factory=list)
    communes_exclues: list[int] = field(default_factory=list)
    wilaya: bool = False
    doute_commune: tuple[str, int] | None = None
    cibles: list[str] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)
    filtres: list[str] = field(default_factory=list)
    familles: list[str] = field(default_factory=list)
    documents: int = 0
    conseil: int = 0
    detournement: bool = False
    annule: bool = False
    correction: bool = False
    suite: bool = False
    choix_index: int | None = None
    mot_module: bool = False
    restants: list[str] = field(default_factory=list)
    fautes: list[tuple[str, str]] = field(default_factory=list)

    @property
    def cible(self) -> str | None:
        return self.cibles[0] if self.cibles else None

    @property
    def info(self) -> str | None:
        # « numéros » l'emporte sur « personnes » (« c'est qui… et son numéro »).
        for prioritaire in ("numeros", "nombre", "taches", "moyens", "interventions", "personnes", "etat", "liste"):
            if prioritaire in self.infos:
                return prioritaire
        return None

    def signaux_base(self) -> int:
        return (len(self.modules) + len(self.communes) + len(self.cibles) + len(self.infos) + len(self.familles)
                + len(self.filtres) + int(self.tous))


@lru_cache(maxsize=1)
def vocabulaire() -> dict:
    return json.loads(_FICHIER.read_text(encoding="utf-8"))


def _forme(expression: str) -> tuple[str, ...]:
    return tuple(sans_article(m) for m in mots(normaliser(expression)))


@lru_cache(maxsize=1)
def expressions() -> tuple[Expression, ...]:
    v = vocabulaire()
    liste: list[Expression] = []

    def ajouter(categorie: str, valeur: str, termes: list[str]) -> None:
        for terme in termes:
            forme = _forme(terme)
            if forme:
                liste.append(Expression(forme, categorie, valeur))

    for numero, termes in v["modules"].items():
        ajouter("module", numero, termes)
    for role, termes in v["roles"].items():
        ajouter("cible", role, termes)
    for info, termes in v["informations"].items():
        ajouter("info", info, termes)
    for filtre, termes in v["filtres"].items():
        ajouter("filtre", filtre, termes)
    for famille, termes in v["familles"].items():
        ajouter("famille", famille, termes)
    ajouter("tous", "tous", v["tous"])
    ajouter("documents", "documents", v["documents"])
    ajouter("conseil", "conseil", v["conseil"])
    ajouter("detournement", "detournement", v["detournement"])
    ajouter("mot_module", "mot_module", v["mot_module"])
    ajouter("vide", "vide", v["vides"])
    # Les expressions les plus longues d'abord : « poste de commandement » avant « poste ».
    return tuple(sorted(liste, key=lambda e: -len(e.mots)))


@lru_cache(maxsize=1)
def _ensembles() -> dict[str, set[tuple[str, ...]]]:
    v = vocabulaire()
    return {cle: {_forme(t) for t in v[cle]} for cle in ("annuler", "correction", "suite")}


@lru_cache(maxsize=1)
def _ordinaux() -> dict[tuple[str, ...], int]:
    table: dict[tuple[str, ...], int] = {}
    for rang, termes in vocabulaire()["ordinaux"].items():
        for terme in termes:
            table[_forme(terme)] = int(rang)
    return table


def _egal(mot: str, ref: str, flou: bool) -> int | None:
    if mot == ref:
        return 0
    if not flou:
        return None
    return proche(mot, ref)


def _correspond(jetons: list[str], i: int, expr: Expression, flou: bool) -> int | None:
    """Somme des distances si l'expression se trouve à la position i, sinon None."""
    if i + len(expr.mots) > len(jetons):
        return None
    total = 0
    for k, ref in enumerate(expr.mots):
        d = _egal(jetons[i + k], ref, flou)
        if d is None:
            return None
        total += d
    return total


def analyser(texte: str, communes: dict[tuple[str, ...], int] | None = None) -> Analyse:
    """`communes` : forme normalisée du nom → identifiant (fourni par le service, lu dans la base)."""
    norm = normaliser(texte)
    brut = mots(norm)
    jetons = [sans_article(m) for m in brut]
    a = Analyse(texte=texte, norm=norm, arabe=contient_arabe(texte))
    if not jetons:
        return a

    # Choix par rang : « 1 », « le premier », « الثاني ».
    sans_vides = tuple(j for j in jetons if j not in {"le", "la", "l", "choix", "numero", "no", "n"})
    rang = _ordinaux().get(sans_vides)
    if rang is not None:
        a.choix_index = rang
        return a

    ens = _ensembles()
    debut1, debut2 = (jetons[0],), tuple(jetons[:2])
    if len(jetons) <= 4 and (debut1 in ens["annuler"] or debut2 in ens["annuler"]):
        a.annule = True
    if debut1 in ens["correction"] or debut2 in ens["correction"] or tuple(jetons[:3]) in ens["correction"]:
        a.correction = True
    if debut1 in ens["suite"] and len(jetons) > 1:
        a.suite = True

    pris = [False] * len(jetons)
    # Numéro de module : « module 3 », « الوحدة 3 », « m3 ».
    mot_module = {e.mots[0] for e in expressions() if e.categorie == "mot_module"}
    for i, j in enumerate(jetons):
        m = _MODULE_NUMERO.match(j)
        if m and 1 <= int(m.group(1)) <= 13:
            a.modules.append(int(m.group(1)))
            pris[i] = True
        elif j in mot_module and i + 1 < len(jetons) and jetons[i + 1].isdigit() and 1 <= int(jetons[i + 1]) <= 13:
            a.modules.append(int(jetons[i + 1]))
            pris[i] = pris[i + 1] = True

    # Communes (lues dans la base) : exactes d'abord, puis proches (doute : « Vous voulez dire Amizour ? »).
    if communes:
        formes = sorted(communes.items(), key=lambda kv: -len(kv[0]))
        for flou in (False, True):
            i = 0
            while i < len(jetons):
                if pris[i]:
                    i += 1
                    continue
                trouve = False
                for forme, cid in formes:
                    if flou and (len(forme) == 1 and len(forme[0]) < 5):
                        continue
                    if i + len(forme) > len(jetons) or any(pris[i:i + len(forme)]):
                        continue
                    d = _correspond(jetons, i, Expression(forme, "commune", ""), flou)
                    if d is None:
                        continue
                    exclue = i > 0 and jetons[i - 1] in {"pas", "sauf", "hors", "ليس"}
                    if i > 0 and jetons[i - 1] in {"wilaya", "ولايه"}:
                        a.wilaya = True
                    if d > 0:
                        a.doute_commune = (" ".join(brut[i:i + len(forme)]), cid)
                    elif exclue:
                        a.communes_exclues.append(cid)
                    elif cid not in a.communes:
                        a.communes.append(cid)
                    for k in range(i, i + len(forme)):
                        pris[k] = True
                    i += len(forme)
                    trouve = True
                    break
                if not trouve:
                    i += 1

    # Vocabulaire : exact d'abord (expressions longues en premier), puis avec fautes de frappe.
    for flou in (False, True):
        i = 0
        while i < len(jetons):
            if pris[i]:
                i += 1
                continue
            for expr in expressions():
                if any(pris[i:i + len(expr.mots)]):
                    continue
                d = _correspond(jetons, i, expr, flou)
                if d is None:
                    continue
                _noter(a, expr)
                if d > 0 and expr.categorie != "vide":
                    a.fautes.append((" ".join(brut[i:i + len(expr.mots)]), " ".join(expr.mots)))
                for k in range(i, i + len(expr.mots)):
                    pris[k] = True
                i += len(expr.mots) - 1
                break
            i += 1

    a.restants = [brut[i] for i, p in enumerate(pris) if not p and len(jetons[i]) >= 3 and not jetons[i].isdigit()]
    return a


def _noter(a: Analyse, expr: Expression) -> None:
    c, v = expr.categorie, expr.valeur
    if c == "module":
        if int(v) not in a.modules:
            a.modules.append(int(v))
    elif c == "cible":
        if v not in a.cibles:
            a.cibles.append(v)
    elif c == "info":
        if v not in a.infos:
            a.infos.append(v)
    elif c == "filtre":
        if v not in a.filtres:
            a.filtres.append(v)
    elif c == "famille":
        if v not in a.familles:
            a.familles.append(v)
    elif c == "tous":
        a.tous = True
    elif c == "documents":
        a.documents += 1
    elif c == "conseil":
        a.conseil += 1
    elif c == "detournement":
        a.detournement = True
    elif c == "mot_module":
        a.mot_module = True


def formes_communes(territoires: list[tuple[int, str, str]]) -> dict[tuple[str, ...], int]:
    """(id, nom, type) des territoires → formes reconnues (nom normalisé, noms arabes du vocabulaire)."""
    arabe = vocabulaire()["communes_arabe"]
    table: dict[tuple[str, ...], int] = {}
    for tid, nom, type_ in territoires:
        if type_ != "commune":
            continue
        table[_forme(nom)] = tid
        for alias in arabe.get(nom, []):
            table[_forme(alias)] = tid
    return table
