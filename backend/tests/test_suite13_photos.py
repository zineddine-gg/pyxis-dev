"""Suite 13, tâche 101 (loi 25-11) : la position GPS et le modèle du téléphone cachés dans une photo ne sont pas gardés,
et la photo reste à l'endroit."""

import io

import pytest
from PIL import Image, ImageCms, PngImagePlugin

from app.core import photos
from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError
from app.modules.redaction.scans import ScanStorage
from app.modules.signalements.storage import PhotoStorage
from scripts import nettoyer_photos
from scripts.nettoyer_photos import deja_propre, parcourir
from tests.conftest import PNG, auth, create_signalement, register

MARQUES = (b"Exif", b"SecretPhone", b"GPS", b"ns.adobe.com/xap", b"VignetteCachee", b"commentaire secret", b"ICC_PROFILE")
ROUGE, BLEU = (220, 20, 20), (20, 20, 220)


def _photo(fmt: str = "JPEG", orientation: int = 1, suite: bytes = b"") -> bytes:
    """Photo de téléphone : moitié gauche rouge, moitié droite bleue, avec position GPS, modèle, XMP et profil."""
    image = Image.new("RGB", (80, 40), ROUGE)
    image.paste(BLEU, (40, 0, 80, 40))
    exif = Image.Exif()
    exif[0x010F], exif[0x0110], exif[0x0112] = "SecretPhone", "SecretPhone 12", orientation
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (36.0, 45.0, 3.0), "E", (5.0, 4.0, 1.0)
    options = {"exif": exif, "icc_profile": ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()}
    if fmt == "PNG":
        infos = PngImagePlugin.PngInfo()
        infos.add_text("Comment", "commentaire secret")
        options["pnginfo"] = infos
    if fmt == "JPEG":
        options |= {"quality": 95, "comment": b"commentaire secret",
                    "xmp": b"http://ns.adobe.com/xap/1.0/ GPSLatitude VignetteCachee"}
    if fmt == "WEBP":
        options |= {"quality": 95, "xmp": b"http://ns.adobe.com/xap/1.0/ GPSLatitude"}
    sortie = io.BytesIO()
    image.save(sortie, format=fmt, **options)
    return sortie.getvalue() + suite


def _proche(pixel, couleur) -> bool:
    return all(abs(a - b) < 30 for a, b in zip(pixel[:3], couleur, strict=True))


@pytest.mark.parametrize(("fmt", "extension", "media"), [
    ("JPEG", ".jpg", "image/jpeg"), ("PNG", ".png", "image/png"), ("WEBP", ".webp", "image/webp")])
def test_rien_de_cache_ne_reste_dans_le_fichier_range(tmp_path, fmt, extension, media):
    brute = _photo(fmt)
    assert b"SecretPhone" in brute
    storage = PhotoStorage(tmp_path, 5)
    nom = storage.save(io.BytesIO(brute), media)
    ecrit = (tmp_path / nom).read_bytes()
    assert nom.endswith(extension) and not [m for m in MARQUES if m in ecrit]
    with Image.open(io.BytesIO(ecrit)) as image:
        assert image.format == fmt and image.size == (80, 40) and not image.getexif()
        assert "icc_profile" not in image.info
        propre = image.convert("RGB")
        assert _proche(propre.getpixel((10, 20)), ROUGE) and _proche(propre.getpixel((70, 20)), BLEU)


@pytest.mark.parametrize(("orientation", "taille", "rouge", "bleu"), [
    (3, (80, 40), (70, 20), (10, 20)),   # tournée d'un demi-tour
    (6, (40, 80), (20, 10), (20, 70)),   # téléphone tenu debout
    (8, (40, 80), (20, 70), (20, 10)),   # debout, dans l'autre sens
])
def test_la_photo_reste_a_l_endroit(orientation, taille, rouge, bleu):
    with Image.open(io.BytesIO(photos.nettoyer(_photo(orientation=orientation), ".jpg"))) as image:
        assert image.size == taille and not image.getexif()
        propre = image.convert("RGB")
        assert _proche(propre.getpixel(rouge), ROUGE) and _proche(propre.getpixel(bleu), BLEU)


def test_ce_qui_suit_l_image_est_retire():
    """Certains téléphones ajoutent une seconde image (ou une vidéo) après la première, avec sa propre position."""
    propre = photos.nettoyer(_photo(suite=_photo() + b"VignetteCachee"), ".jpg")
    assert b"VignetteCachee" not in propre and propre.count(b"\xff\xd8\xff") == 1


def test_png_transparent_et_petite_image_gardes():
    image = Image.new("RGBA", (10, 10), (255, 0, 0, 0))
    sortie = io.BytesIO()
    image.save(sortie, format="PNG")
    with Image.open(io.BytesIO(photos.nettoyer(sortie.getvalue(), ".png"))) as propre:
        assert propre.mode == "RGBA" and propre.getpixel((5, 5))[3] == 0
    assert photos.nettoyer(PNG, ".png").startswith(b"\x89PNG")


def test_photo_illisible_ou_demesuree_refusee_et_rien_n_est_ecrit(tmp_path, monkeypatch):
    storage = PhotoStorage(tmp_path / "photos", 5)
    for abimee in (b"\xff\xd8\xff" + b"\x00" * 200, _photo()[:300]):
        with pytest.raises(BusinessRuleError, match="illisible"):
            storage.save(io.BytesIO(abimee), "image/jpeg")
    monkeypatch.setattr(photos, "PIXELS_MAX", 1000)
    with pytest.raises(BusinessRuleError, match="trop grande"):
        storage.save(io.BytesIO(_photo()), "image/jpeg")
    assert not (tmp_path / "photos").exists() or not list((tmp_path / "photos").iterdir())


def test_signalement_du_citoyen_sans_position_ni_modele(client):
    """Par l'API, comme un citoyen : la photo relue ne dit plus rien du téléphone."""
    citoyen = register(client, "photo.gps@example.com")
    recu = create_signalement(client, citoyen, files={"photo": ("p.jpg", _photo(orientation=6), "image/jpeg")}).json()
    lue = client.get(f"/api/signalements/{recu['id']}/photo", headers=auth(citoyen))
    assert lue.status_code == 200 and not [m for m in MARQUES if m in lue.content]
    with Image.open(io.BytesIO(lue.content)) as image:
        assert image.size == (40, 80)
    # Sur le disque non plus.
    for fichier in get_settings().upload_dir.glob("*.jpg"):
        assert b"SecretPhone" not in fichier.read_bytes()


def test_scan_pris_au_telephone_nettoye_et_pdf_garde(tmp_path):
    scans = ScanStorage(tmp_path, 5)
    nom = scans.save(io.BytesIO(_photo()), "image/jpeg")
    assert not [m for m in MARQUES if m in scans.path(nom).read_bytes()]
    pdf = b"%PDF-1.4\ncontenu tel quel\n%%EOF\n"
    assert scans.path(scans.save(io.BytesIO(pdf), "application/pdf")).read_bytes() == pdf


def test_scan_gris_16_bits_reste_lisible():
    """Un scanner peut produire un PNG gris sur 16 bits : le trait reste foncé et le fond clair (pas de page blanche)."""
    page = Image.new("I;16", (40, 40), 60000)
    page.paste(9000, (10, 10, 30, 30))
    tampon = io.BytesIO()
    page.save(tampon, format="PNG")
    with Image.open(io.BytesIO(photos.nettoyer(tampon.getvalue(), ".png"))) as rendue:
        assert rendue.getpixel((2, 2))[0] > 220 and rendue.getpixel((20, 20))[0] < 50


def test_exif_abime_ne_fait_pas_perdre_la_photo(monkeypatch, tmp_path):
    """L'EXIF est seulement lu : incohérent, il est ignoré. Une photo qui échoue n'arrête pas le nettoyage des autres."""
    tampon = io.BytesIO()
    Image.new("RGB", (30, 20), "red").save(tampon, format="JPEG", comment=b"secret")
    with monkeypatch.context() as m:
        m.setattr(Image.Image, "getexif", lambda self: (_ for _ in ()).throw(TypeError("EXIF abîmé")))
        with Image.open(io.BytesIO(photos.nettoyer(tampon.getvalue(), ".jpg"))) as rendue:
            assert rendue.size == (30, 20)
    for nom in ("a.jpg", "b.jpg", "c.jpg"):
        (tmp_path / nom).write_bytes(tampon.getvalue())
    vrai, vues = nettoyer_photos.nettoyer, []

    def une_sur_trois(contenu, extension):
        vues.append(1)
        if len(vues) == 2:
            raise TypeError("imprévu")
        return vrai(contenu, extension)
    monkeypatch.setattr(nettoyer_photos, "nettoyer", une_sur_trois)
    bilan = nettoyer_photos.parcourir(tmp_path, True)
    assert bilan["illisibles"] == ["b.jpg"] and bilan["nettoyees"] == ["a.jpg", "c.jpg"]


def test_les_anciennes_photos_sont_nettoyees_une_fois(tmp_path):
    """Script lancé une fois sur le serveur : sans `appliquer` il compte seulement ; une photo illisible reste là."""
    (tmp_path / "plans_orsec").mkdir()
    (tmp_path / "cachets").mkdir()
    brutes = {"a.jpg": _photo("JPEG", suite=b"VignetteCachee"), "b.png": _photo("PNG"), "c.webp": _photo("WEBP"),
              "plans_orsec/d.jpg": _photo("JPEG"), "cachets/e.png": _photo("PNG"), "plans_orsec/f.pdf": b"%PDF-1.4",
              "g.jpg": b"\xff\xd8\xffillisible"}
    for nom, contenu in brutes.items():
        (tmp_path / nom).write_bytes(contenu)
    a_faire = parcourir(tmp_path, appliquer=False)
    assert a_faire["nettoyees"] == ["a.jpg", "b.png", "c.webp", "d.jpg"] and a_faire["illisibles"] == ["g.jpg"]
    assert all((tmp_path / nom).read_bytes() == contenu for nom, contenu in brutes.items())
    parcourir(tmp_path, appliquer=True)
    for nom in ("a.jpg", "b.png", "c.webp", "plans_orsec/d.jpg"):
        ecrit = (tmp_path / nom).read_bytes()
        assert not [m for m in MARQUES if m in ecrit] and Image.open(io.BytesIO(ecrit)).size == (80, 40)
    for nom in ("cachets/e.png", "plans_orsec/f.pdf", "g.jpg"):
        assert (tmp_path / nom).read_bytes() == brutes[nom]
    # Relancé : rien n'est réécrit (la photo ne perd pas de qualité à chaque passage).
    encore = parcourir(tmp_path, appliquer=True)
    assert len(encore["propres"]) == 4 and not encore["nettoyees"]
    assert not list(tmp_path.rglob("*.tmp"))


@pytest.mark.parametrize(("fmt", "extension"), [("JPEG", ".jpg"), ("PNG", ".png"), ("WEBP", ".webp")])
def test_une_photo_nettoyee_est_reconnue_propre(fmt, extension):
    brute = _photo(fmt)
    assert not deja_propre(brute, extension) and deja_propre(photos.nettoyer(brute, extension), extension)
    transparente = io.BytesIO()
    Image.new("RGBA", (30, 30), (1, 2, 3, 90)).save(transparente, format="PNG" if fmt == "JPEG" else fmt)
    ext = ".png" if fmt == "JPEG" else extension
    assert deja_propre(photos.nettoyer(transparente.getvalue(), ext), ext)
