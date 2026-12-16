"""Suite 6, tâche 46 : vérifier pour de vrai le PDF du plan ORSEC imprimé depuis l'écran.

Sur le PC : ouvrir le plan ORSEC (Consultation du plan), cliquer « Imprimer », choisir « Enregistrer au format PDF »
dans la fenêtre du navigateur, puis lancer depuis la racine du dépôt :

    py tests-ecran\\compter_pages_pdf.py plan_commune.pdf --attendu 190
    py tests-ecran\\compter_pages_pdf.py plan_wilaya.pdf --attendu 194

Le script compte les pages du PDF et cherche les pages blanches (aucun texte, aucune image dessinés). Il ne voit pas
une coupure au bas d'une feuille : celle-ci se vérifie à l'œil (consignes du thème 5) ; l'écran prévient déjà avant
d'imprimer quand une feuille ne tient pas même réduite.

Bibliothèque standard seulement (zlib pour les flux compressés) : rien à installer. Le PDF n'est ni modifié ni envoyé.
"""

from __future__ import annotations

import argparse
import re
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

_OBJET = re.compile(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj", re.S)
_TYPE_PAGE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")
_CONTENUS = re.compile(rb"/Contents\s*(\[(?:[^\]]*)\]|\d+\s+\d+\s+R)")
_REF = re.compile(rb"(\d+)\s+(\d+)\s+R")
_FLUX = re.compile(rb"stream\r?\n(.*?)\r?\n?endstream", re.S)
# Opérateurs qui dessinent : texte (Tj, TJ, ' et "), image ou formulaire (Do), image en ligne (BI), tracé rempli ou
# contouré (f, F, f*, S, s, B, B*, b, b*).
_DESSIN = re.compile(rb"(?:^|[\s\]\)>])(?:Tj|TJ|'|\"|Do|BI|f\*?|F|S|s|B\*?|b\*?)(?=[\s\[\(<]|$)")


@dataclass
class Rapport:
    pages: int
    blanches: list[int]


def _objets(donnees: bytes) -> dict[int, bytes]:
    return {int(m.group(1)): m.group(3) for m in _OBJET.finditer(donnees)}


def _flux(objet: bytes) -> bytes:
    m = _FLUX.search(objet)
    if not m:
        return b""
    brut = m.group(1)
    if b"/FlateDecode" in objet.split(b"stream", 1)[0]:
        try:
            return zlib.decompress(brut)
        except zlib.error:
            try:
                return zlib.decompressobj().decompress(brut)
            except zlib.error:
                return brut
    return brut


def analyser(donnees: bytes) -> Rapport:
    """Pages du PDF, dans l'ordre des objets, et numéros (à partir de 1) de celles qui ne dessinent rien."""
    objets = _objets(donnees)
    if not objets:
        raise ValueError("Ce fichier ne ressemble pas à un PDF lisible (aucun objet trouvé).")
    pages = [n for n, o in sorted(objets.items()) if _TYPE_PAGE.search(o.split(b"stream", 1)[0])]
    if not pages:
        raise ValueError("Aucune page trouvée : PDF compressé d'une façon que ce script ne lit pas.")
    blanches = []
    for rang, numero in enumerate(_ordre(objets, pages), start=1):
        entete = objets[numero].split(b"stream", 1)[0]
        m = _CONTENUS.search(entete)
        contenu = b""
        if m:
            for ref in _REF.finditer(m.group(1)):
                contenu += b"\n" + _flux(objets.get(int(ref.group(1)), b""))
        if not _DESSIN.search(contenu):
            blanches.append(rang)
    return Rapport(len(pages), blanches)


def _ordre(objets: dict[int, bytes], pages: list[int]) -> list[int]:
    """Ordre d'impression : celui des /Kids de l'arbre des pages quand on le trouve, sinon l'ordre des objets."""
    racines = [o for o in objets.values() if re.search(rb"/Type\s*/Pages\b", o) and b"/Parent" not in o]
    if not racines:
        return pages
    ordre: list[int] = []

    def parcourir(objet: bytes, profondeur: int = 0) -> None:
        if profondeur > 50:
            return
        m = re.search(rb"/Kids\s*\[([^\]]*)\]", objet)
        if not m:
            return
        for ref in _REF.finditer(m.group(1)):
            n = int(ref.group(1))
            if n in pages:
                ordre.append(n)
            elif n in objets:
                parcourir(objets[n], profondeur + 1)

    parcourir(racines[0])
    return ordre if sorted(ordre) == sorted(pages) else pages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--attendu", type=int, help="nombre de pages annoncé par le sommaire (190 commune, 194 wilaya)")
    args = parser.parse_args(argv)
    try:
        rapport = analyser(args.pdf.read_bytes())
    except (OSError, ValueError) as exc:
        print(f"ERREUR : {exc}")
        return 2
    print(f"Pages du PDF : {rapport.pages}")
    if rapport.blanches:
        apercu = ", ".join(str(p) for p in rapport.blanches[:20]) + (" …" if len(rapport.blanches) > 20 else "")
        print(f"Pages blanches : {len(rapport.blanches)} ({apercu})")
    else:
        print("Pages blanches : aucune")
    ok = not rapport.blanches and (args.attendu is None or rapport.pages == args.attendu)
    if args.attendu is not None:
        print(f"Attendu : {args.attendu} -> {'OK' if rapport.pages == args.attendu else 'DIFFÉRENT'}")
    print("RÉSULTAT :", "OK" if ok else "À REVOIR")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
