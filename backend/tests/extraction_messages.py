"""Extraction des textes français produits par le serveur (suite 2, tâche 15).

Parcourt le code de `app/` et relève :
- le message des erreurs métier levées (`raise ConflictError("...")`, …) et des `ValueError` des schémas ;
- le `detail` des `HTTPException` ;
- le message des notifications (`notifier(db, …, evenement, "...")`).
Une f-string devient un modèle où chaque valeur insérée est notée {0}, {1}… Un message rangé d'abord dans une variable
est retrouvé dans la même fonction. Sert au test qui vérifie que chaque texte a sa version arabe
(`app/core/messages_ar.py`) et à dresser la liste des textes à traduire.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
ERREURS = {
    "DomainError", "AuthenticationError", "PermissionDeniedError", "NotFoundError", "ConflictError",
    "BusinessRuleError", "MotifRequisError", "ValueError",
}


def _modeles(noeud: ast.AST | None, variables: dict[str, list[ast.AST]], profondeur: int = 0) -> list[str]:
    """Modèles possibles d'une expression de texte ; liste vide si le texte n'est pas connu ici."""
    if noeud is None or profondeur > 4:
        return []
    if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
        return [noeud.value]
    if isinstance(noeud, ast.JoinedStr):
        texte, n = "", 0
        for v in noeud.values:
            if isinstance(v, ast.Constant):
                texte += str(v.value).replace("{", "{{").replace("}", "}}")
            else:
                texte += "{" + str(n) + "}"
                n += 1
        return [texte]
    if isinstance(noeud, ast.IfExp):
        return _modeles(noeud.body, variables, profondeur + 1) + _modeles(noeud.orelse, variables, profondeur + 1)
    if isinstance(noeud, ast.BoolOp):
        return [m for v in noeud.values for m in _modeles(v, variables, profondeur + 1)]
    if isinstance(noeud, ast.BinOp) and isinstance(noeud.op, ast.Add):
        gauche = _modeles(noeud.left, variables, profondeur + 1) or ["{x}"]
        droite = _modeles(noeud.right, variables, profondeur + 1) or ["{x}"]
        return [_renumeroter(g + d) for g in gauche for d in droite]
    if isinstance(noeud, ast.Name):
        valeurs = variables.get(noeud.id) or _constantes().get(noeud.id, [])
        return [m for v in valeurs for m in _modeles(v, variables, profondeur + 1)]
    if isinstance(noeud, ast.Call):
        f = noeud.func
        # « MESSAGE.format(nom=…) » : les champs nommés deviennent {0}, {1}…
        if isinstance(f, ast.Attribute) and f.attr == "format":
            return [_renumeroter(m) for m in _modeles(f.value, variables, profondeur + 1)]
        # Appel d'une fonction qui rend le texte : ses « return » (même fichier, ou module nommé « module.fonction »).
        nom = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
        return [m for r in _retours(nom, variables) for m in _modeles(r, variables, profondeur + 1)]
    return []


_FONCTIONS: dict[str, list[ast.FunctionDef]] = {}
_CONSTANTES: dict[str, list[ast.AST]] = {}


def _constantes() -> dict[str, list[ast.AST]]:
    """Constantes de texte en MAJUSCULES des modules (« MESSAGE_SANS_ROLE = "…" »), importées d'un autre fichier."""
    if not _CONSTANTES:
        for fichier in sorted(APP.rglob("*.py")):
            for nom, valeurs in _variables_module(ast.parse(fichier.read_text(encoding="utf-8-sig"))).items():
                if nom.isupper() or nom.lstrip("_").isupper():
                    _CONSTANTES.setdefault(nom, []).extend(valeurs)
    return _CONSTANTES


def _toutes_fonctions() -> dict[str, list[ast.FunctionDef]]:
    if not _FONCTIONS:
        for fichier in sorted(APP.rglob("*.py")):
            for n in ast.walk(ast.parse(fichier.read_text(encoding="utf-8-sig"))):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _FONCTIONS.setdefault(n.name, []).append(n)
    return _FONCTIONS


def _retours(nom: str, variables: dict[str, list[ast.AST]]) -> list[ast.AST]:
    """Valeurs rendues par les fonctions de ce nom qui fabriquent un texte (« _message… », « message »…)."""
    if not nom or not re.search(r"message|refus|raison|texte|motif|fige|blocage", nom):
        return []
    sortie = []
    for fn in _toutes_fonctions().get(nom, []):
        locales = {**variables, **_variables(fn)}
        for n in ast.walk(fn):
            if isinstance(n, ast.Return) and n.value is not None:
                sortie.append(n.value)
        if sortie:
            variables.update(locales)
    return sortie


def _renumeroter(modele: str) -> str:
    """Après concaténation, les valeurs sont renumérotées 0, 1, 2…"""
    sortie, n, i = "", 0, 0
    while i < len(modele):
        if modele.startswith("{{", i) or modele.startswith("}}", i):
            sortie += modele[i:i + 2]
            i += 2
            continue
        if modele[i] == "{":
            fin = modele.index("}", i)
            sortie += "{" + str(n) + "}"
            n += 1
            i = fin + 1
            continue
        sortie += modele[i]
        i += 1
    return sortie


def _nom_appel(appel: ast.Call) -> str:
    f = appel.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def _variables(fonction: ast.AST) -> dict[str, list[ast.AST]]:
    vus: dict[str, list[ast.AST]] = {}
    for n in ast.walk(fonction):
        if isinstance(n, ast.Assign):
            for cible in n.targets:
                if isinstance(cible, ast.Name):
                    vus.setdefault(cible.id, []).append(n.value)
        elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and isinstance(n.op, ast.Add):
            # « texte += "…" » : on ne garde que le début (assez pour reconnaître le message).
            pass
    return vus


def _variables_module(arbre: ast.Module) -> dict[str, list[ast.AST]]:
    vus: dict[str, list[ast.AST]] = {}
    for n in arbre.body:
        if isinstance(n, ast.Assign):
            for cible in n.targets:
                if isinstance(cible, ast.Name):
                    vus.setdefault(cible.id, []).append(n.value)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
            vus.setdefault(n.target.id, []).append(n.value)
    return vus


PARAMETRES_TEXTE = {"message", "texte", "texte_message", "refus"}


def _arguments_texte(appel: ast.Call, nom: str) -> list[ast.AST]:
    """Arguments d'un appel qui remplissent un paramètre de texte (message, texte…) de la fonction appelée."""
    if nom in ERREURS or nom in ("notifier", "HTTPException"):
        return []
    sortie = [k.value for k in appel.keywords if k.arg in PARAMETRES_TEXTE]
    for fn in _toutes_fonctions().get(nom, []):
        params = [a.arg for a in fn.args.args]
        if params and params[0] in ("self", "cls"):
            params = params[1:] if isinstance(appel.func, ast.Attribute) else params
        for i, arg in enumerate(appel.args):
            if i < len(params) and params[i] in PARAMETRES_TEXTE:
                sortie.append(arg)
    return sortie


def textes_serveur() -> dict[str, set[str]]:
    """{modèle français: {fichiers}} pour les erreurs et notifications ; les modèles faits d'une seule valeur sont
    ignorés (rien à traduire)."""
    trouves: dict[str, set[str]] = {}
    for fichier in sorted(APP.rglob("*.py")):
        arbre = ast.parse(fichier.read_text(encoding="utf-8-sig"))
        globales = {k: v for k, v in _variables_module(arbre).items()}
        portees = [arbre, *[n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]]
        for portee in portees:
            variables = {**globales, **_variables(portee)}
            for n in ast.walk(portee):
                if not isinstance(n, ast.Call):
                    continue
                nom = _nom_appel(n)
                cible = None
                if nom in ERREURS and n.args:
                    cible = n.args[0]
                elif nom == "HTTPException":
                    cible = next((k.value for k in n.keywords if k.arg == "detail"), None)
                elif nom == "notifier":
                    cible = n.args[3] if len(n.args) > 3 else next((k.value for k in n.keywords if k.arg == "message"), None)
                cibles = [cible]
                # Texte passé à une fonction qui le notifie (« _prevenir_pcf(…, message) », « envoyer(…, texte) »…).
                cibles += _arguments_texte(n, nom)
                for m in (x for c in cibles for x in _modeles(c, variables)):
                    if m.replace("{x}", "").strip() and m.strip() not in {"{0}", "{0}{1}"}:
                        trouves.setdefault(m, set()).add(str(fichier.relative_to(APP.parent)))
    return trouves
