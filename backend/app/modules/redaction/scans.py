"""L5 (EQ02-454) : scans signés et cachetés du plan ORSEC (plan approuvé après délibération, visa du wali).

Un scan est un PDF ou une image (JPEG, PNG) : le type annoncé par le navigateur ET la signature du fichier (premiers
octets) doivent concorder, pour refuser un fichier renommé. Taille limitée (MAX_SCAN_MB, 10 Mo par défaut, choix de
l'application). Suite 13, tâche 101 : une image (souvent prise au téléphone) est réécrite sans position GPS ni modèle
d'appareil ; un PDF est gardé tel quel. Les fichiers sont rangés sous `upload_dir/plans_orsec`, sous un nom tiré au hasard ; le nom d'origine
n'est pas gardé. La lecture passe toujours par les droits de lecture du plan (router).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import BinaryIO

from app.core.exceptions import BusinessRuleError
from app.core.photos import nettoyer

# Type annoncé -> (extension, signatures acceptées).
TYPES_SCAN: dict[str, tuple[str, tuple[bytes, ...]]] = {
    "application/pdf": (".pdf", (b"%PDF-",)),
    "image/jpeg": (".jpg", (b"\xff\xd8\xff",)),
    "image/png": (".png", (b"\x89PNG\r\n\x1a\n",)),
}
MEDIA_TYPES = {ext: media for media, (ext, _sig) in TYPES_SCAN.items()}
_SIGNATURE = 8


class ScanStorage:
    def __init__(self, directory: Path, max_mb: int):
        self.directory = directory / "plans_orsec"
        self.max_bytes = max_mb * 1024 * 1024
        self.max_mb = max_mb

    def save(self, stream: BinaryIO, content_type: str | None) -> str:
        attendu = TYPES_SCAN.get((content_type or "").split(";")[0].strip().lower())
        if attendu is None:
            raise BusinessRuleError("Format non accepté : le scan doit être un PDF ou une image (JPEG, PNG).")
        extension, signatures = attendu
        debut = stream.read(_SIGNATURE)
        if not debut:
            raise BusinessRuleError("Le fichier est vide.")
        if not any(debut.startswith(sig) for sig in signatures):
            raise BusinessRuleError("Le contenu du fichier ne correspond pas à son format (PDF, JPEG ou PNG).")
        contenu = debut + stream.read(self.max_bytes + 1 - len(debut))
        if len(contenu) > self.max_bytes:
            raise BusinessRuleError(f"Scan trop lourd (maximum {self.max_mb} Mo).")
        if extension != ".pdf":
            contenu = nettoyer(contenu, extension)

        self.directory.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{extension}"
        target = self.directory / name
        try:
            target.write_bytes(contenu)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return name

    def path(self, name: str | None) -> Path | None:
        if not name:
            return None
        # Le nom vient de la base, mais on refuse tout chemin qui sortirait du dossier.
        candidate = (self.directory / name).resolve()
        if candidate.parent != self.directory.resolve() or not candidate.is_file():
            return None
        return candidate

    def delete(self, name: str | None) -> None:
        found = self.path(name)
        if found:
            found.unlink(missing_ok=True)

    @staticmethod
    def media_type(name: str) -> str:
        return MEDIA_TYPES.get(Path(name).suffix, "application/octet-stream")
