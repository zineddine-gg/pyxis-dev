"""Suite 7, complément de la tâche 51 : dossier d'approbation d'un plan communal.

- le directeur du module 1 de la commune (chef de l'unité de la Protection civile, secrétariat du plan) dépose son
  cachet et sa signature, et signe EN DERNIER, après le visa du wali (copie figée « secretariat ») ;
- tableau « التحيين » rempli d'après les versions approuvées du plan ;
- scans des actes signés joints au plan (délibération, arrêté de désignation, arrêté d'approbation).

Essais avec des images fictives marquées « SPÉCIMEN » uniquement.
"""

import io
import re
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.modules.cachets.models import CachetActe
from app.modules.journal.models import Journal
from app.modules.redaction.models import FichePlan, PlanOrsec
from tests.conftest import auth, register
from tests.plan_orsec_l5 import PDF, approuver, viser


@pytest.fixture(autouse=True)
def dossier(tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return tmp_path


def _specimen(couleur=(30, 60, 160)) -> bytes:
    """Cachet ou signature fictif : fond blanc, mention « SPÉCIMEN »."""
    image = Image.new("RGB", (160, 60), (255, 255, 255))
    ImageDraw.Draw(image).text((10, 20), "SPÉCIMEN", fill=couleur)
    sortie = io.BytesIO()
    image.save(sortie, format="PNG")
    return sortie.getvalue()


def _deposer(client, token, sorte):
    return client.post(f"/api/cachets/moi/{sorte}", headers=auth(token),
                       files={"fichier": (f"{sorte}-specimen.png", _specimen(), "image/png")})


def _plan(client, demo) -> int:
    plans = client.get("/api/plans-orsec", headers=auth(demo("sg.elkseur"))).json()
    return next(p for p in plans if p["etat"] == "en_redaction")["id"]


def _vise(client, demo, db) -> int:
    pid = _plan(client, demo)
    db.get(PlanOrsec, pid).etat = "soumis"
    db.commit()
    assert approuver(client, demo("apc.elkseur"), pid).status_code == 200
    assert viser(client, demo("wali"), pid).status_code == 200
    return pid


def _journal(db, action):
    return list(db.scalars(select(Journal).where(Journal.action == action)))


# ---------------------------------------------------------------------- secrétariat (chef de l'unité PC)


def test_le_directeur_du_module_1_de_la_commune_depose_son_cachet(client, demo):
    pcf1 = demo("pcf.elkseur")
    assert client.get("/api/cachets/moi", headers=auth(pcf1)).json()["qualite"] == "secretariat"
    for sorte in ("cachet", "signature"):
        assert _deposer(client, pcf1, sorte).status_code == 200
    # Autre module de la commune, PCO du module 1, autre module de la wilaya : refusés. Le directeur du module 1 de la
    # wilaya signe le secrétariat du plan de wilaya depuis la suite 8, tâche 57 (test_suite8_plan_serveur).
    for compte in ("pcf.m2.elkseur", "resp.m1.elkseur", "directeur.m2"):
        assert _deposer(client, demo(compte), "cachet").status_code == 403, compte
        assert client.get("/api/cachets/moi", headers=auth(demo(compte))).json()["qualite"] is None


def test_le_secretariat_signe_en_dernier_apres_le_visa(client, demo, db):
    pcf1 = demo("pcf.elkseur")
    for sorte in ("cachet", "signature"):
        _deposer(client, pcf1, sorte)
    pid = _plan(client, demo)
    url = f"/api/plans-orsec/{pid}/visa-secretariat"
    # Avant le visa du wali : 409.
    db.get(PlanOrsec, pid).etat = "soumis"
    db.commit()
    assert client.post(url, headers=auth(pcf1)).status_code == 409
    assert approuver(client, demo("apc.elkseur"), pid).status_code == 200
    plan = client.get(f"/api/plans-orsec/{pid}", headers=auth(pcf1)).json()
    assert plan["peut_viser_secretariat"] is False
    assert client.post(url, headers=auth(pcf1)).status_code == 409
    assert viser(client, demo("wali"), pid).status_code == 200
    assert client.get(f"/api/plans-orsec/{pid}", headers=auth(pcf1)).json()["peut_viser_secretariat"] is True
    # Le secrétariat est prévenu (en français et en arabe) ; pas le PCF d'un autre module.
    notes = client.get("/api/notifications", headers=auth(pcf1)).json()
    note = next(n for n in notes if "secrétariat du plan" in n["message"])
    assert note["objet_id"] == pid and "أمانة المخطط" in (note["message_ar"] or "")
    autres = client.get("/api/notifications", headers=auth(demo("pcf.m2.elkseur"))).json()
    assert not any("secrétariat du plan" in n["message"] for n in autres)
    # Personne d'autre ne signe pour le secrétariat.
    for compte in ("pcf.m2.elkseur", "apc.elkseur", "wali", "sg.elkseur"):
        assert client.post(url, headers=auth(demo(compte))).status_code in (403, 404), compte
    assert client.post(url, headers=auth(register(client, "cit.secretariat@example.com"))).status_code == 403
    res = client.post(url, headers=auth(pcf1))
    assert res.status_code == 200, res.text
    actes = [c["acte"] for c in res.json()["cachets"]]
    assert actes == ["approbation", "visa", "secretariat"]  # le secrétariat en dernier
    secretariat = res.json()["cachets"][-1]
    assert secretariat["role_code"] == "directeur_module" and secretariat["cachet"] and secretariat["signature"]
    assert res.json()["peut_viser_secretariat"] is False
    # Une seule fois par version ; l'état du plan ne change pas.
    assert client.post(url, headers=auth(pcf1)).status_code == 409
    assert db.get(PlanOrsec, pid).etat in ("approuve", "en_vigueur")
    image = client.get(f"/api/cachets/plans/{pid}/secretariat/cachet", headers=auth(demo("apc.elkseur")))
    assert image.status_code == 200 and image.content.startswith(b"\x89PNG")
    assert len(_journal(db, "PLAN_ORSEC_VISA_SECRETARIAT")) == 1


def test_le_secretariat_sans_cachet_ni_signature_est_refuse(client, demo, db):
    pid = _vise(client, demo, db)
    pcf1 = demo("pcf.elkseur")
    res = client.post(f"/api/plans-orsec/{pid}/visa-secretariat", headers=auth(pcf1))
    assert res.status_code == 422
    _deposer(client, pcf1, "cachet")
    assert client.post(f"/api/plans-orsec/{pid}/visa-secretariat", headers=auth(pcf1)).status_code == 422
    assert db.scalar(select(CachetActe).where(CachetActe.acte == "secretariat")) is None


def test_message_arabe_du_secretariat(client, demo, db):
    pid = _vise(client, demo, db)
    res = client.post(f"/api/plans-orsec/{pid}/visa-secretariat",
                      headers={**auth(demo("pcf.elkseur")), "Accept-Language": "ar"})
    assert res.status_code == 422 and "ختمك" in res.text


# ---------------------------------------------------------------------- tableau « التحيين »


def test_tableau_des_mises_a_jour_d_apres_les_versions(client, demo, db):
    pid = _plan(client, demo)
    plan = db.get(PlanOrsec, pid)
    # Le jeu d'essai : v1 en vigueur ; v2 en rédaction. On change les moyens du module 3 dans la v2.
    fiche = next(f for f in plan.fiches if f.module.numero == 3)
    fiche.moyens = [*fiche.moyens, {"designation": "Motopompe (essai)", "quantite": 1}]
    db.commit()
    avant = client.get(f"/api/plans-orsec/{pid}", headers=auth(demo("sg.elkseur"))).json()["mises_a_jour"]
    assert [m["version"] for m in avant] == [1]  # la v2 n'est pas encore approuvée
    assert avant[0]["premiere"] is True and avant[0]["arrete_numero"] == "12/2025"
    _vise(client, demo, db)
    lignes = client.get(f"/api/plans-orsec/{pid}", headers=auth(demo("sg.elkseur"))).json()["mises_a_jour"]
    assert [m["version"] for m in lignes] == [1, 2]
    v2 = lignes[1]
    assert v2["premiere"] is False and v2["arrete_numero"] == "12/2026"
    module3 = next(m for m in v2["modules"] if m["module"] == 3)
    assert "moyens" in module3["champs"]
    # Seuls les modules réellement changés sont listés.
    v1 = {f.module.numero: f for f in db.scalars(select(FichePlan).join(PlanOrsec).where(PlanOrsec.version == 1,
                                                  PlanOrsec.territoire_id == plan.territoire_id))}
    for m in v2["modules"]:
        f2 = next(f for f in db.get(PlanOrsec, pid).fiches if f.module.numero == m["module"])
        assert any((getattr(f2, c) or []) != (getattr(v1[m["module"]], c) or []) for c in m["champs"])


# ---------------------------------------------------------------------- actes signés joints


def _joindre(client, token, pid, quoi):
    return client.post(f"/api/plans-orsec/{pid}/scans-actes/{quoi}", headers=auth(token),
                       files={"fichier": (f"{quoi}.pdf", PDF, "application/pdf")})


def test_actes_signes_joints_par_l_autorite(client, demo, db):
    pid = _plan(client, demo)
    apc = demo("apc.elkseur")
    # Plan en rédaction : 409.
    assert _joindre(client, apc, pid, "deliberation").status_code == 409
    db.get(PlanOrsec, pid).etat = "soumis"
    db.commit()
    for compte in ("sg.elkseur", "pcf.elkseur"):
        assert _joindre(client, demo(compte), pid, "deliberation").status_code == 403, compte
    assert _joindre(client, apc, pid, "inconnu").status_code == 404
    for quoi in ("deliberation", "arrete_designation", "arrete_approbation"):
        res = _joindre(client, apc, pid, quoi)
        assert res.status_code == 200, res.text
    plan = res.json()
    assert set(plan["scans_actes"]) == {"deliberation", "arrete_designation", "arrete_approbation"}
    assert plan["peut_deposer_scan_acte"] is True
    # Remplacé : un seul fichier, le dernier.
    assert _joindre(client, apc, pid, "deliberation").status_code == 200
    # Lecture : mêmes droits que le plan entier.
    url = f"/api/plans-orsec/{pid}/scans-actes/deliberation"
    for compte in ("sg.elkseur", "wali", "apc.elkseur"):
        res = client.get(url, headers=auth(demo(compte)))
        assert res.status_code == 200 and res.content == PDF, compte
    assert client.get(url, headers=auth(demo("apc.bejaia"))).status_code == 404
    assert client.get(url, headers=auth(register(client, "cit.actes@example.com"))).status_code == 403
    assert client.get(f"/api/plans-orsec/{pid}/scans-actes/inconnu", headers=auth(apc)).status_code == 404
    # Après le visa, l'autorité peut encore joindre l'arrêté (plan en vigueur).
    assert approuver(client, apc, pid).status_code == 200
    assert viser(client, demo("wali"), pid).status_code == 200
    assert _joindre(client, apc, pid, "arrete_approbation").status_code == 200
    # Quatre dépôts, celui de la délibération refait par `approuver` (tâche 100 : obligatoire), et le dernier.
    assert len(_journal(db, "PLAN_ORSEC_ACTE_JOINT")) == 6


# ---------------------------------------------------------------------- écran (fiche « التأشيرة », profil)

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _lire(chemin: str) -> str:
    return (FRONT / chemin).read_text(encoding="utf-8")


def test_ecran_fiche_de_visa_et_tableau_des_mises_a_jour():
    canevas = _lire("presentation/pro/pages/CanevasFeuilles.tsx")
    visa = canevas[canevas.index("function ApprobationVisa"):canevas.index("function AnnexesEtude")]
    # Case du wali, puis case du secrétariat EN DERNIER.
    assert visa.index('acte="visa"') < visa.index('acte="secretariat"')
    assert "CASE_SECRETARIAT_AR" in visa and "ligneMiseAJour" in visa and "plan.mises_a_jour" in visa
    assert "أمانة مخطط تنظيم النجدة للبلدية : رئيس وحدة الحماية المدنية" in _lire("domain/cachets.ts")
    # Pas de compte de daïra : la case reste vide.
    assert "تأشيرة رئيس الدائرة على المداولة (الوصاية)\", VIDE" in canevas
    assert "ACTES_SCAN_AR[quoi]" in canevas


def test_ecran_textes_en_francais_et_en_arabe():
    textes = _lire("application/i18n/suite7.ts")
    fr, ar = textes.split("export const S7_AR")
    cles = sorted(set(re.findall(r'"(s7\.da\.[a-z_A-Z]+)"', fr)))
    assert len(cles) >= 12
    for cle in cles:
        assert f'"{cle}"' in ar, cle
    profil = _lire("presentation/pro/MonCachetSignature.tsx")
    assert 'data.qualite === "secretariat"' in profil and "viserSecretariat" in profil
