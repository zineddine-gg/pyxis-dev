"""Une seule fois, après la mise à jour de la suite 13 : enlève la position GPS et le modèle de téléphone des photos
DÉJÀ rangées sur le serveur (loi 25-11, minimisation). Les nouvelles photos sont nettoyées à leur arrivée.

Dossiers lus : UPLOAD_DIR (photos des signalements) et UPLOAD_DIR/plans_orsec (scans pris au téléphone). Les PDF, les
cachets et les signatures ne sont pas touchés. Une photo illisible est laissée telle quelle et son nom est affiché.
Relancer le script est sans effet : une photo déjà propre n'est pas réécrite. Les noms des fichiers ne changent pas.

    python scripts/nettoyer_photos.py               # compte seulement, n'écrit rien
    python scripts/nettoyer_photos.py --appliquer   # réécrit les photos

L'original est remplacé, sans copie (une copie garderait la position). Les sauvegardes déjà faites gardent les anciennes
photos jusqu'à leur suppression.
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.photos import FORMATS, nettoyer  # noqa: E402

# Seuls blocs qu'écrit notre propre nettoyage : tout autre bloc peut porter une donnée cachée.
_PNG = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}
_WEBP = {b"VP8X", b"VP8 ", b"VP8L", b"ALPH"}


def _jpeg_propre(c: bytes) -> bool:
    i = 2
    while i + 4 <= len(c) and c[i] == 0xFF:
        marque = c[i + 1]
        if marque == 0xFE or 0xE1 <= marque <= 0xEF:  # commentaire, EXIF, XMP, profil…
            return False
        i += 2 + struct.unpack(">H", c[i + 2:i + 4])[0]
        if marque == 0xDA:  # début de l'image : rien ne doit suivre sa fin
            return c.find(b"\xff\xd9", i) == len(c) - 2
    return False


def _png_propre(c: bytes) -> bool:
    i = 8
    while i + 12 <= len(c):
        taille, nom = struct.unpack(">I4s", c[i:i + 8])
        if nom not in _PNG:
            return False
        i += 12 + taille
        if nom == b"IEND":
            return i == len(c)
    return False


def _webp_propre(c: bytes) -> bool:
    i = 12
    while i + 8 <= len(c):
        nom, taille = struct.unpack("<4sI", c[i:i + 8])
        if nom not in _WEBP:
            return False
        i += 8 + taille + taille % 2
    return i == len(c)


def deja_propre(contenu: bytes, extension: str) -> bool:
    return {".jpg": _jpeg_propre, ".png": _png_propre, ".webp": _webp_propre}[extension](contenu)


def parcourir(dossier: Path, appliquer: bool) -> dict[str, list[str]]:
    bilan: dict[str, list[str]] = {"propres": [], "nettoyees": [], "illisibles": []}
    for sous in (dossier, dossier / "plans_orsec"):
        for f in sorted(sous.iterdir()) if sous.is_dir() else ():
            if not f.is_file() or f.suffix not in FORMATS:
                continue
            contenu = f.read_bytes()
            if deja_propre(contenu, f.suffix):
                bilan["propres"].append(f.name)
                continue
            try:
                propre = nettoyer(contenu, f.suffix)
            except Exception:  # noqa: BLE001 - une photo abîmée n'arrête pas le nettoyage des suivantes
                bilan["illisibles"].append(f.name)
                continue
            if appliquer:
                # Écrite à côté puis mise à la place : une coupure ne laisse jamais une photo à moitié écrite.
                temporaire = f.with_name(f.name + ".tmp")
                temporaire.write_bytes(propre)
                temporaire.chmod(f.stat().st_mode)
                os.replace(temporaire, f)
            bilan["nettoyees"].append(f.name)
    return bilan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--appliquer", action="store_true", help="réécrire les photos (sinon : compter seulement)")
    args = parser.parse_args()
    dossier = Path(get_settings().upload_dir)
    if not dossier.is_dir():
        print(f"Aucun dossier de photos : {dossier}")
        return 0
    bilan = parcourir(dossier, args.appliquer)
    print(f"Dossier : {dossier}")
    print(f"Déjà propres : {len(bilan['propres'])}")
    print(f"{'Nettoyées' if args.appliquer else 'À nettoyer'} : {len(bilan['nettoyees'])}")
    print(f"Illisibles, laissées telles quelles : {len(bilan['illisibles'])}")
    for nom in bilan["illisibles"]:
        print(f"  - {nom}")
    if bilan["nettoyees"] and not args.appliquer:
        print("Rien n'a été écrit. Pour nettoyer : python scripts/nettoyer_photos.py --appliquer")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
