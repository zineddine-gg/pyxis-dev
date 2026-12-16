"""Suite 7, tâche 51 : cachet et signature scannés de l'autorité sur le plan ORSEC (fiche 10).

Droits du dépôt (P/APC, wali, représentant désigné), droits de lecture (autre commune et citoyen refusés), fichier
piégé refusé, image ré-encodée, copie figée au moment de l'acte (approbation, visa), plan sans image, journal.
"""

import io
import os
import re
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select

from app.modules.auth.models import User
from app.modules.cachets.models import CachetActe, ImageAutorite
from app.modules.journal.models import Journal
from app.modules.redaction.models import PlanOrsec
from tests.conftest import auth, register
from tests.plan_orsec_l5 import approuver, viser

URL = "/api/cachets/moi"


@pytest.fixture(autouse=True)
def dossier(tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return tmp_path / "cachets"


def _image(fmt: str = "PNG", couleur=(200, 0, 0, 0), taille=(40, 20), **save) -> bytes:
    mode = "RGBA" if fmt == "PNG" else "RGB"
    image = Image.new(mode, taille, couleur if mode == "RGBA" else couleur[:3])
    if fmt == "PNG":
        image.putpixel((0, 0), (0, 0, 255, 255))
    sortie = io.BytesIO()
    image.save(sortie, format=fmt, **save)
    return sortie.getvalue()


def _deposer(client, token, sorte="cachet", contenu=None, media="image/png", nom="cachet.png"):
    contenu = _image() if contenu is None else contenu
    return client.post(f"{URL}/{sorte}", headers=auth(token), files={"fichier": (nom, contenu, media)})


def _plan_elkseur(client, demo) -> int:
    plans = client.get("/api/plans-orsec", headers=auth(demo("sg.elkseur"))).json()
    return next(p for p in plans if p["etat"] == "en_redaction")["id"]


def _soumis(db, pid: int) -> None:
    db.get(PlanOrsec, pid).etat = "soumis"
    db.commit()


def _journal(db, action: str) -> list[Journal]:
    return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


# ---------------------------------------------------------------------- droits du dépôt


def test_seuls_le_p_apc_et_le_wali_deposent(client, demo, db):
    # pcf.elkseur (module 1) dépose aussi depuis le complément de la tâche 51 (secrétariat) : voir
    # test_suite7_dossier_approbation.py. Le PCF d'un autre module reste refusé.
    for compte in ("sg.elkseur", "pcf.m2.elkseur", "resp.m1.elkseur", "agent.m1.elkseur"):
        assert _deposer(client, demo(compte)).status_code == 403, compte
        assert client.get(URL, headers=auth(demo(compte))).json()["qualite"] is None
    citoyen = register(client, "cit.cachet@example.com")
    assert _deposer(client, citoyen).status_code == 403
    for compte in ("apc.elkseur", "wali"):
        res = _deposer(client, demo(compte))
        assert res.status_code == 200, res.text
        assert res.json()["qualite"] == "autorite" and res.json()["cachet"] and res.json()["signature"] is None
    journal = _journal(db, "CACHET_SIGNATURE_DEPOSE")
    assert len(journal) == 2 and journal[0].details["sorte"] == "cachet" and journal[0].details["remplace"] is False


def test_le_representant_designe_depose_pendant_sa_delegation(client, demo, db):
    sg = demo("sg.elkseur")
    assert _deposer(client, sg).status_code == 403
    sg_id = db.scalar(select(User.id).where(User.email == "sg.elkseur@cadm.dz"))
    fin = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    res = client.post("/api/delegations", headers=auth(demo("apc.elkseur")),
                      json={"delegue_id": sg_id, "fin": fin, "motif": "deplacement"})
    assert res.status_code == 201, res.text
    assert client.get(URL, headers=auth(sg)).json()["qualite"] == "representant"
    assert _deposer(client, sg, "signature").status_code == 200
    # Délégation révoquée : plus de dépôt, mais il peut encore retirer son image.
    assert client.post(f"/api/delegations/{res.json()['id']}/revoquer", headers=auth(demo("apc.elkseur"))).status_code == 200
    assert _deposer(client, sg, "signature").status_code == 403
    assert client.delete(f"{URL}/signature", headers=auth(sg)).status_code == 200


def test_remplacer_et_retirer_sont_journalises(client, demo, db, dossier):
    apc = demo("apc.elkseur")
    assert _deposer(client, apc, "signature").status_code == 200
    premier = set(dossier.iterdir())
    assert _deposer(client, apc, "signature", _image("JPEG"), "image/jpeg", "sig.jpg").status_code == 200
    # L'ancien fichier est supprimé, le nouveau est un JPEG.
    fichiers = set(dossier.iterdir())
    assert len(fichiers) == 1 and fichiers.isdisjoint(premier) and next(iter(fichiers)).suffix == ".jpg"
    lu = client.get(f"{URL}/signature/image", headers=auth(apc))
    assert lu.status_code == 200 and lu.headers["content-type"] == "image/jpeg"
    res = client.delete(f"{URL}/signature", headers=auth(apc))
    assert res.status_code == 200 and res.json()["signature"] is None
    assert list(dossier.iterdir()) == []
    assert client.delete(f"{URL}/signature", headers=auth(apc)).status_code == 404
    assert client.get(f"{URL}/signature/image", headers=auth(apc)).status_code == 404
    assert [j.details["remplace"] for j in _journal(db, "CACHET_SIGNATURE_DEPOSE")] == [False, True]
    assert len(_journal(db, "CACHET_SIGNATURE_RETIRE")) == 1
    assert client.post(f"{URL}/tampon", headers=auth(apc), files={"fichier": ("a.png", _image(), "image/png")}).status_code == 404


# ---------------------------------------------------------------------- fichiers piégés


def test_fichier_piege_ou_mauvais_format_refuse(client, demo, db, dossier):
    apc = demo("apc.elkseur")
    # Mauvais type annoncé, fichier renommé, faux PNG, JPEG annoncé PNG, vide, PDF, GIF.
    assert _deposer(client, apc, media="image/gif", nom="a.gif").status_code == 422
    assert _deposer(client, apc, contenu=b"<svg onload=alert(1)>", media="image/png").status_code == 422
    assert _deposer(client, apc, contenu=b"\x89PNG\r\n\x1a\n" + b"pas une image" * 10).status_code == 422
    assert _deposer(client, apc, contenu=_image("JPEG"), media="image/png").status_code == 422
    assert _deposer(client, apc, contenu=b"").status_code == 422
    assert _deposer(client, apc, contenu=b"%PDF-1.4\n", media="application/pdf", nom="a.pdf").status_code == 422
    assert db.scalar(select(ImageAutorite)) is None
    assert not dossier.exists() or list(dossier.iterdir()) == []


def test_fichier_trop_lourd_ou_trop_grand_refuse(client, demo, monkeypatch):
    from app.core.config import get_settings

    apc = demo("apc.elkseur")
    monkeypatch.setattr(get_settings(), "max_cachet_ko", 1)
    lourd = _image(taille=(400, 400), couleur=(1, 2, 3, 4))
    bruit = Image.frombytes("RGB", (200, 200), os.urandom(200 * 200 * 3))  # bruit : ne se compresse pas
    sortie = io.BytesIO()
    bruit.save(sortie, format="PNG")
    res = _deposer(client, apc, contenu=sortie.getvalue())
    assert res.status_code == 422 and "trop lourde" in res.json()["detail"]
    monkeypatch.setattr(get_settings(), "max_cachet_ko", 1024)
    res = _deposer(client, apc, contenu=_image(taille=(4001, 2)))
    assert res.status_code == 422 and "trop grande" in res.json()["detail"]
    assert lourd  # image unie : petite, acceptée sous 1 Mo
    assert _deposer(client, apc, contenu=lourd).status_code == 200


def test_image_reencodee_sans_donnees_cachees_et_transparence_gardee(client, demo, dossier):
    apc = demo("apc.elkseur")
    cache = b"DONNEES-CACHEES" * 4
    piege = _image() + cache  # octets ajoutés après la fin du PNG
    assert _deposer(client, apc, contenu=piege).status_code == 200
    lu = client.get(f"{URL}/cachet/image", headers=auth(apc)).content
    assert cache not in lu and lu.startswith(b"\x89PNG")
    image = Image.open(io.BytesIO(lu))
    assert image.mode == "RGBA" and image.getpixel((5, 5))[3] == 0 and image.getpixel((0, 0)) == (0, 0, 255, 255)
    # JPEG : métadonnées (commentaire) retirées.
    exif = Image.Exif()
    exif[0x010E] = "secret-exif"  # ImageDescription
    jpeg = _image("JPEG", comment=b"secret-commentaire", exif=exif)
    assert b"secret-commentaire" in jpeg and b"secret-exif" in jpeg
    assert _deposer(client, apc, "signature", jpeg, "image/jpeg", "s.jpg").status_code == 200
    lu = client.get(f"{URL}/signature/image", headers=auth(apc)).content
    assert b"secret-commentaire" not in lu and b"secret-exif" not in lu and Image.open(io.BytesIO(lu)).format == "JPEG"
    # Rangé hors de tout dossier public, sous un nom tiré au hasard.
    assert all(len(f.stem) == 32 for f in dossier.iterdir())


# ---------------------------------------------------------------------- copie figée à l'acte


def test_copie_figee_a_l_approbation_et_au_visa(client, demo, db):
    pid = _plan_elkseur(client, demo)
    apc, wali = demo("apc.elkseur"), demo("wali")
    _deposer(client, apc, "cachet")
    _deposer(client, apc, "signature", _image("JPEG"), "image/jpeg", "s.jpg")
    _deposer(client, wali, "signature")
    _soumis(db, pid)
    assert approuver(client, apc, pid).status_code == 200
    plan = client.get(f"/api/plans-orsec/{pid}", headers=auth(demo("sg.elkseur"))).json()
    (approbation,) = plan["cachets"]
    assert approbation["acte"] == "approbation" and approbation["role_code"] == "president_apc"
    assert approbation["cachet"] is True and approbation["signature"] is True and approbation["le"]
    figee = client.get(f"/api/cachets/plans/{pid}/approbation/cachet", headers=auth(demo("sg.elkseur")))
    assert figee.status_code == 200 and figee.content.startswith(b"\x89PNG")
    # Le P/APC change puis retire son cachet : le plan approuvé garde la copie de l'acte.
    _deposer(client, apc, "cachet", _image(couleur=(0, 200, 0, 255)))
    client.delete(f"{URL}/cachet", headers=auth(apc))
    assert client.get(f"/api/cachets/plans/{pid}/approbation/cachet", headers=auth(apc)).content == figee.content
    assert viser(client, wali, pid).status_code == 200
    plan = client.get(f"/api/plans-orsec/{pid}", headers=auth(apc)).json()
    visa = next(c for c in plan["cachets"] if c["acte"] == "visa")
    # Le wali n'a déposé que sa signature : pas de cachet inventé.
    assert visa["role_code"] == "wali" and visa["signature"] is True and visa["cachet"] is False
    assert client.get(f"/api/cachets/plans/{pid}/visa/cachet", headers=auth(apc)).status_code == 404
    assert client.get(f"/api/cachets/plans/{pid}/visa/signature", headers=auth(apc)).status_code == 200
    # Le document figé du plan contient aussi les deux actes.
    doc = client.get(f"/api/plans-orsec/{pid}/document", headers=auth(apc))
    assert doc.status_code == 200, doc.text
    assert {c["acte"] for c in doc.json()["plan"]["cachets"]} == {"approbation", "visa"}
    assert [j.details["acte"] for j in _journal(db, "PLAN_ORSEC_CACHET_FIGE")] == ["approbation", "visa"]


def test_plan_sans_image_la_case_reste_vide(client, demo, db):
    pid = _plan_elkseur(client, demo)
    _soumis(db, pid)
    assert approuver(client, demo("apc.elkseur"), pid).status_code == 200
    (approbation,) = client.get(f"/api/plans-orsec/{pid}", headers=auth(demo("sg.elkseur"))).json()["cachets"]
    assert approbation["cachet"] is False and approbation["signature"] is False
    for sorte in ("cachet", "signature"):
        assert client.get(f"/api/cachets/plans/{pid}/approbation/{sorte}",
                          headers=auth(demo("sg.elkseur"))).status_code == 404


def test_acte_refuse_ne_laisse_aucune_copie(client, demo, db, dossier):
    pid = _plan_elkseur(client, demo)
    apc = demo("apc.elkseur")
    _deposer(client, apc, "cachet")
    _soumis(db, pid)
    # Approbation refusée (pas de délibération) : aucune copie figée, aucun fichier en trop.
    res = client.post(f"/api/plans-orsec/{pid}/decision", headers=auth(apc), json={"approuver": True, "arrete_numero": "1"})
    assert res.status_code == 422
    assert db.scalar(select(CachetActe)) is None and len(list(dossier.iterdir())) == 1
    # Renvoi : pas d'acte d'approbation, donc pas de copie.
    res = client.post(f"/api/plans-orsec/{pid}/decision", headers=auth(apc),
                      json={"approuver": False, "motif": "Fiches incomplètes à reprendre"})
    assert res.status_code == 200, res.text
    assert db.scalar(select(CachetActe)) is None


# ---------------------------------------------------------------------- droits de lecture


def test_lecture_refusee_a_l_autre_commune_et_au_citoyen(client, demo, db):
    pid = _plan_elkseur(client, demo)
    apc = demo("apc.elkseur")
    _deposer(client, apc, "cachet")
    _soumis(db, pid)
    assert approuver(client, apc, pid).status_code == 200
    url = f"/api/cachets/plans/{pid}/approbation/cachet"
    assert client.get(url, headers=auth(demo("wali"))).status_code == 200  # le wali suit les plans de sa wilaya
    assert client.get(url, headers=auth(demo("apc.bejaia"))).status_code == 404
    assert client.get(url, headers=auth(demo("resp.m1.elkseur"))).status_code == 404
    assert client.get(url, headers=auth(register(client, "cit.lecture@example.com"))).status_code == 403
    assert client.get(url).status_code == 401
    # L'image du profil ne se lit que par son propriétaire.
    assert client.get(f"{URL}/cachet/image", headers=auth(demo("wali"))).status_code == 404


def test_aucune_route_ne_modifie_une_copie_figee(client):
    routes = [(sorted(r.methods), r.path) for r in client.app.routes if getattr(r, "path", "").startswith("/api/cachets")]
    ecritures = [(m, p) for m, p in routes if set(m) & {"POST", "PUT", "PATCH", "DELETE"}]
    assert all(p.startswith("/api/cachets/moi/") for _m, p in ecritures)


def test_compte_efface_efface_ses_images_pas_les_copies_figees(client, demo, db, dossier):
    from app.modules.donnees_personnelles.purge import anonymiser_compte

    pid = _plan_elkseur(client, demo)
    apc = demo("apc.elkseur")
    _deposer(client, apc, "cachet")
    _soumis(db, pid)
    assert approuver(client, apc, pid).status_code == 200
    assert len(list(dossier.iterdir())) == 2  # profil + copie figée
    user = db.scalar(select(User).where(User.email == "apc.elkseur@cadm.dz"))
    anonymiser_compte(db, user)
    db.commit()
    assert db.scalar(select(ImageAutorite)) is None and len(list(dossier.iterdir())) == 1
    assert db.scalar(select(CachetActe)).cachet is not None


# ---------------------------------------------------------------------- écrans (lecture des fichiers du front)


def test_ecrans_profil_et_fiche_10():
    from pathlib import Path

    front = Path(__file__).resolve().parents[2] / "frontend" / "src"
    profil = (front / "presentation/pro/pages/ProfilPage.tsx").read_text(encoding="utf-8")
    assert "<MonCachetSignature />" in profil
    section = (front / "presentation/pro/MonCachetSignature.tsx").read_text(encoding="utf-8")
    # Le serveur décide qui dépose ; PNG ou JPEG proposés ; remplacer et retirer.
    assert "if (!data?.qualite) return null;" in section
    assert "TYPES_IMAGE_ACCEPTES" in section and "cachetActions.retirer" in section
    domaine = (front / "domain/cachets.ts").read_text(encoding="utf-8")
    assert '["image/png", "image/jpeg"]' in domaine and "TAILLE_MAX_KO = 1024" in domaine
    # Images lues avec le jeton (requestBlob), jamais par une adresse publique.
    api = (front / "data/cachetsApi.ts").read_text(encoding="utf-8")
    assert api.count("requestBlob(") == 2 and "/api/cachets/plans/" in api
    canevas = (front / "presentation/pro/pages/CanevasFeuilles.tsx").read_text(encoding="utf-8")
    assert 'acte="approbation"' in canevas and 'acte="visa"' in canevas
    assert "if (!copie) return <>{secours || VIDE}</>;" in canevas
    # Textes en français et en arabe.
    i18n = (front / "application/i18n/suite7.ts").read_text(encoding="utf-8")
    fr, ar = i18n.split("export const S7_AR")
    cles = lambda texte: set(re.findall(r'"(s7\.cs\.[\w.]+)"', texte))
    assert cles(fr) == cles(ar) and len(cles(fr)) >= 15


def test_valeur_inconnue_dans_le_chemin_donne_404(client, demo):
    # Une sorte ou un acte inconnu répond comme une image absente, sans décrire les valeurs admises.
    jeton = demo("apc.elkseur")
    assert client.get("/api/cachets/moi/tampon/image", headers=auth(jeton)).status_code == 404
    assert client.delete("/api/cachets/moi/tampon", headers=auth(jeton)).status_code == 404
    assert _deposer(client, jeton, sorte="tampon").status_code == 404
    assert client.get("/api/cachets/plans/1/promulgation/cachet", headers=auth(jeton)).status_code == 404


def test_sans_fichier_les_droits_passent_avant(client, demo):
    # Le citoyen est refusé avant toute lecture du formulaire ; l'autorité sans fichier reçoit 422.
    assert client.post(f"{URL}/cachet", headers=auth(demo("citoyen.a"))).status_code == 403
    assert client.post(f"{URL}/cachet", headers=auth(demo("apc.elkseur"))).status_code == 422
