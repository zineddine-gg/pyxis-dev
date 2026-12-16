"""Fichiers des cachets et signatures (suite 7, tâche 51).

Un dépôt n'est accepté que si :
- le type annoncé est PNG ou JPEG, et les premiers octets du fichier sont bien ceux de ce format (un fichier renommé
  est refusé) ;
- le fichier pèse 1 Mo au plus (choix de l'application, réglable par MAX_CACHET_KO) ;
- Pillow l'ouvre comme une image du même format, de 4 000 × 4 000 pixels au plus (une image « bombe » est refusée).

L'image est ensuite ré-encodée côté serveur (nouveau fichier écrit par Pillow) : les métadonnées (EXIF, commentaires)
et tout ce qui suit l'image dans le fichier d'origine ne sont pas gardés. Un PNG garde sa transparence (RGBA), un
JPEG est réécrit en RGB. Le fichier est rangé sous `upload_dir/cachets`, hors de tout dossier servi au public, sous un
nom tiré au hasard ; il n'est lu que par les routes avec droits (router.py).
"""

from __future__ import annotations

import io
import shutil
import uuid
import warnings
from pathlib import Path
from typing import BinaryIO

from PIL import Image, UnidentifiedImageError

from app.core.exceptions import BusinessRuleError

# Type annoncé -> (format Pillow, extension, signature des premiers octets).
TYPES_IMAGE: dict[str, tuple[str, str, bytes]] = {
    "image/png": ("PNG", ".png", b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": ("JPEG", ".jpg", b"\xff\xd8\xff"),
}
MEDIA_TYPES = {ext: media for media, (_fmt, ext, _sig) in TYPES_IMAGE.items()}
COTE_MAX = 4000


class CachetStorage:
    def __init__(self, directory: Path, max_ko: int = 1024):
        self.directory = directory / "cachets"
        self.max_bytes = max_ko * 1024
        self.max_ko = max_ko

    def _lire(self, stream: BinaryIO) -> bytes:
        data = stream.read(self.max_bytes + 1)
        if not data:
            raise BusinessRuleError("Le fichier est vide.")
        if len(data) > self.max_bytes:
            taille = f"{self.max_ko // 1024} Mo" if self.max_ko % 1024 == 0 else f"{self.max_ko} Ko"
            raise BusinessRuleError(f"Image trop lourde (maximum {taille}).")
        return data

    def reencoder(self, stream: BinaryIO, content_type: str | None) -> tuple[bytes, str]:
        """Contrôle le fichier et renvoie l'image ré-encodée et son extension (rien n'est écrit)."""
        attendu = TYPES_IMAGE.get((content_type or "").split(";")[0].strip().lower())
        if attendu is None:
            raise BusinessRuleError("Format non accepté : l'image doit être un PNG ou un JPEG.")
        fmt, extension, signature = attendu
        data = self._lire(stream)
        if not data.startswith(signature):
            raise BusinessRuleError("Le contenu du fichier ne correspond pas à son format (PNG ou JPEG).")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as probe:
                    if probe.format != fmt:
                        raise BusinessRuleError("Le contenu du fichier ne correspond pas à son format (PNG ou JPEG).")
                    if probe.width > COTE_MAX or probe.height > COTE_MAX:
                        raise BusinessRuleError(f"Image trop grande ({COTE_MAX} × {COTE_MAX} pixels au plus).")
                    probe.verify()
                # verify() rend l'image inutilisable : on la rouvre pour la décoder entièrement.
                with Image.open(io.BytesIO(data)) as image:
                    image.load()
                    if fmt == "PNG":
                        transparente = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
                        propre = image.convert("RGBA" if transparente else "RGB")
                    else:
                        propre = image.convert("RGB")
        except BusinessRuleError:
            raise
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError,
                Image.DecompressionBombWarning) as exc:
            raise BusinessRuleError("Image illisible ou abîmée : déposez un PNG ou un JPEG.") from exc
        # Pillow réécrit sinon les métadonnées lues (EXIF, commentaire, profil de couleur) : on les retire toutes.
        propre.info.clear()
        sortie = io.BytesIO()
        if fmt == "PNG":
            propre.save(sortie, format="PNG", optimize=True)
        else:
            propre.save(sortie, format="JPEG", quality=90)
        return sortie.getvalue(), extension

    def enregistrer(self, contenu: bytes, extension: str) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        nom = f"{uuid.uuid4().hex}{extension}"
        (self.directory / nom).write_bytes(contenu)
        return nom

    def copier(self, nom: str | None) -> str | None:
        """Copie figée d'un fichier (nouveau nom) ; None si l'original n'existe plus."""
        source = self.path(nom)
        if source is None:
            return None
        copie = f"{uuid.uuid4().hex}{source.suffix}"
        shutil.copyfile(source, self.directory / copie)
        return copie

    def path(self, nom: str | None) -> Path | None:
        if not nom:
            return None
        # Le nom vient de la base, mais on refuse tout chemin qui sortirait du dossier.
        candidat = (self.directory / nom).resolve()
        if candidat.parent != self.directory.resolve() or not candidat.is_file():
            return None
        return candidat

    def delete(self, nom: str | None) -> None:
        trouve = self.path(nom)
        if trouve:
            trouve.unlink(missing_ok=True)

    @staticmethod
    def media_type(nom: str) -> str:
        return MEDIA_TYPES.get(Path(nom).suffix, "application/octet-stream")
