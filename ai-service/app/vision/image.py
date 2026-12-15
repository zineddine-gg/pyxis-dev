"""Préparation de l'image avant l'analyse : vérification, réduction et retrait des métadonnées.

L'image reçue est décodée par Pillow, tournée selon son orientation EXIF, réduite (plus grand côté limité) puis
réenregistrée en JPEG neuf. Le fichier rendu ne contient aucune métadonnée : ni position GPS, ni appareil, ni date.
"""

from __future__ import annotations

import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

FORMATS_ACCEPTES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
TYPES_ACCEPTES = frozenset(FORMATS_ACCEPTES.values()) | {"image/jpg", "image/pjpeg"}


class ImageIllisible(ValueError):
    """Image refusée ; `code` dit pourquoi (vide, trop_grande, format, illisible, trop_de_pixels)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def preparer_image(donnees: bytes, *, cote_max: int, taille_max_octets: int, pixels_max: int) -> bytes:
    """Rend un JPEG réduit, sans métadonnées, prêt à être envoyé au modèle."""
    if not donnees:
        raise ImageIllisible("vide")
    if len(donnees) > taille_max_octets:
        raise ImageIllisible("trop_grande")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(donnees)) as essai:
                if essai.format not in FORMATS_ACCEPTES:
                    raise ImageIllisible("format")
                largeur, hauteur = essai.size
                if largeur * hauteur > pixels_max:
                    raise ImageIllisible("trop_de_pixels")
                essai.verify()
            with Image.open(io.BytesIO(donnees)) as image:
                image.load()
                image = ImageOps.exif_transpose(image)
                image = _en_rvb(image)
                image.thumbnail((cote_max, cote_max), Image.Resampling.LANCZOS)
                sortie = io.BytesIO()
                # Pas de paramètre exif, icc_profile ni xmp : le JPEG produit n'a aucune métadonnée.
                image.save(sortie, format="JPEG", quality=85, optimize=True)
                return sortie.getvalue()
        except ImageIllisible:
            raise
        except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ImageIllisible("illisible") from None
        except (OSError, ValueError, SyntaxError, EOFError):
            raise ImageIllisible("illisible") from None


def _en_rvb(image: Image.Image) -> Image.Image:
    """Ramène l'image en couleurs RVB ; la transparence est posée sur un fond blanc."""
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        fond = Image.new("RGB", rgba.size, (255, 255, 255))
        fond.paste(rgba, mask=rgba.getchannel("A"))
        return fond
    return image.convert("RGB")
