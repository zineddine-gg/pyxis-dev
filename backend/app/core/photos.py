"""Suite 13, tâche 101 (loi 25-11, minimisation) : une photo reçue ne garde que ses pixels.

Un téléphone écrit dans ses photos la position GPS, l'heure, sa marque et son modèle (EXIF, XMP), parfois une vignette de
l'image d'origine ou une seconde image après la première. La photo est donc réécrite par le serveur avant d'être rangée :
- l'orientation notée dans l'EXIF est d'abord appliquée aux pixels (la photo reste à l'endroit) ;
- un profil de couleur est appliqué (sRVB) puis retiré, car il peut nommer l'appareil ;
- seule la première image est gardée, sans commentaire, sans vignette ni donnée ajoutée après elle.

Une photo illisible ne peut pas être nettoyée : elle est refusée, avec un message clair (le signalement peut partir sans).
Choix de l'application : 60 millions de pixels au plus (une image « bombe » est refusée avant d'être décodée).
"""

from __future__ import annotations

import io
import warnings

from PIL import Image, ImageCms, UnidentifiedImageError

from app.core.exceptions import BusinessRuleError

FORMATS = {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
PIXELS_MAX = 60_000_000
QUALITE = 92
ORIENTATION = 0x0112
# Valeur d'orientation de l'EXIF -> transformation qui remet la photo à l'endroit.
REDRESSER = {
    2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def _a_l_endroit(image: Image.Image) -> Image.Image:
    """Orientation de l'EXIF appliquée aux pixels. L'EXIF est seulement lu, jamais réécrit : un EXIF abîmé ne doit pas
    faire perdre une photo lisible."""
    try:
        sens = image.getexif().get(ORIENTATION)
        operation = REDRESSER.get(sens)
    except Exception:  # noqa: BLE001 - EXIF incohérent : Pillow lève des erreurs très diverses
        operation = None
    return image.transpose(operation) if operation is not None else image.copy()


def _huit_bits(image: Image.Image) -> Image.Image:
    """Gris sur 16 bits (certains scanners) ramené à 8 bits ; sans cela la conversion coupe à 255 : page blanche."""
    if image.mode.startswith("I;16") or image.mode == "I":
        return image.convert("I").point(lambda v: v * (1 / 257)).convert("L")
    return image


def _srvb(image: Image.Image, profil: bytes | None) -> Image.Image:
    """Couleurs converties en sRVB quand la photo porte un profil ; profil illisible : pixels gardés tels quels."""
    if not profil or image.mode not in ("RGB", "RGBA"):
        return image
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(profil))
        convertie = ImageCms.profileToProfile(image, source, ImageCms.createProfile("sRGB"), outputMode=image.mode)
    except (ImageCms.PyCMSError, OSError, ValueError, TypeError):
        return image
    return convertie or image


def nettoyer(contenu: bytes, extension: str) -> bytes:
    """Réécrit la photo sans aucune donnée cachée, à l'endroit, dans le même format."""
    fmt = FORMATS[extension]
    try:
        with warnings.catch_warnings():
            # Notre propre limite (PIXELS_MAX) est lue avant le décodage.
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(contenu), formats=[fmt]) as image:
                if image.width * image.height > PIXELS_MAX:
                    raise BusinessRuleError(f"Photo trop grande ({PIXELS_MAX // 1_000_000} millions de pixels au plus).")
                image.load()
                profil = image.info.get("icc_profile")
                propre = _huit_bits(_a_l_endroit(image))
    except BusinessRuleError:
        raise
    except Image.DecompressionBombError as exc:
        raise BusinessRuleError(f"Photo trop grande ({PIXELS_MAX // 1_000_000} millions de pixels au plus).") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError) as exc:
        raise BusinessRuleError("Photo illisible ou abîmée : reprenez-la, ou envoyez sans photo.") from exc

    transparente = fmt != "JPEG" and (propre.mode in ("RGBA", "LA", "PA") or "transparency" in propre.info)
    propre = _srvb(propre.convert("RGBA" if transparente else "RGB"), profil)
    # Pillow réécrit sinon ce qu'il a lu (EXIF, XMP, commentaire, profil, textes PNG).
    propre.info.clear()
    sortie = io.BytesIO()
    if fmt == "PNG":
        propre.save(sortie, format="PNG")
    elif fmt == "WEBP":
        propre.save(sortie, format="WEBP", quality=QUALITE, exif=b"", xmp=b"")
    else:
        propre.save(sortie, format="JPEG", quality=QUALITE, exif=b"")
    return sortie.getvalue()
