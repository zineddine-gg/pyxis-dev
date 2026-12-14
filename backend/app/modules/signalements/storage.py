"""Stockage des photos jointes aux signalements (dossier backend/uploads)."""

import uuid
from pathlib import Path
from typing import BinaryIO

from app.core.exceptions import BusinessRuleError

ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
_CHUNK = 64 * 1024
_SIGNATURE = 12


def signature_concorde(extension: str, debut: bytes) -> bool:
    """Suite 3, tâche 21 : les premiers octets doivent correspondre au type annoncé (fichier renommé refusé)."""
    if extension == ".jpg":
        return debut.startswith(b"\xff\xd8\xff")
    if extension == ".png":
        return debut.startswith(b"\x89PNG\r\n\x1a\n")
    return debut[:4] == b"RIFF" and debut[8:12] == b"WEBP"


class PhotoStorage:
    def __init__(self, directory: Path, max_mb: int):
        self.directory = directory
        self.max_bytes = max_mb * 1024 * 1024

    def save(self, stream: BinaryIO, content_type: str | None) -> str:
        extension = ALLOWED_TYPES.get((content_type or "").lower())
        if extension is None:
            raise BusinessRuleError("Format de photo non accepté (JPEG, PNG ou WebP).")

        debut = stream.read(_SIGNATURE)
        if not signature_concorde(extension, debut):
            raise BusinessRuleError("Le contenu de la photo ne correspond pas à son format (JPEG, PNG ou WebP).")

        self.directory.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{extension}"
        target = self.directory / name
        written = len(debut)
        try:
            with target.open("wb") as out:
                out.write(debut)
                while chunk := stream.read(_CHUNK):
                    written += len(chunk)
                    if written > self.max_bytes:
                        raise BusinessRuleError(f"Photo trop lourde (maximum {self.max_bytes // (1024 * 1024)} Mo).")
                    out.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return name

    def path(self, name: str) -> Path | None:
        # Le nom vient de la base, mais on refuse tout chemin qui sortirait du dossier.
        candidate = (self.directory / name).resolve()
        if candidate.parent != self.directory.resolve() or not candidate.is_file():
            return None
        return candidate

    def delete(self, name: str) -> None:
        found = self.path(name)
        if found:
            found.unlink(missing_ok=True)
