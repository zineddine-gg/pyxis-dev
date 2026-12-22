"""Suite 8, tâche 57 : plan ORSEC S2 2026 d'El Kseur et de la wilaya de Béjaïa porté jusqu'à « en vigueur ».

Le script `scripts/plan_serveur.py` passe par les vrais services (API en processus), après `donnees_serveur.py`, sur une
base SQLite neuve. Cachets, signatures et scans : images fictives barrées de « SPÉCIMEN » produites par le script.
Le secrétariat du plan de wilaya (directeur du module 1 de la wilaya, après l'approbation du wali) est testé à part,
sur la base de démonstration.
"""

from __future__ import annotations

import importlib.util
import io
import re
import sys
import zlib
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from tests.conftest import auth, register
from tests.lire_pdf import texte_continu
from tests.plan_orsec_l5 import approuver

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
MDP = "Donnees-Serveur-2026"


def _charger(nom: str):
    if nom in sys.modules:
        return sys.modules[nom]
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(nom, SCRIPTS / f"{nom}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[nom] = module
    spec.loader.exec_module(module)
    return module


ds = _charger("donnees_serveur")
ps = _charger("plan_serveur")


@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    """Base neuve : comptes (tâche 56), puis plans en vigueur (tâche 57), deux passages du script de plan."""
    from app.core import database
    from app.core.config import get_settings

    dossier = tmp_path_factory.mktemp("serveur")
    url = f"sqlite:///{dossier / 'cadm.db'}"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url)
        mp.setenv("DONNEES_MOT_DE_PASSE", MDP)
        mp.setenv("SEED_ADMIN_PASSWORD", "Test-Admin-2026!")
        mp.setenv("UPLOAD_DIR", str(dossier / "uploads"))
        get_settings.cache_clear()
        try:
            assert ds.main(["--csv", str(dossier / "hors-depot" / "comptes.csv")]) == 0
            assert ps.main([]) == 0
            premier = _etat(url)
            # Second passage : rien ne change (plans déjà en vigueur, cachets déjà déposés).
            assert ps.main([]) == 0
            yield {"url": url, "dossier": dossier, "premier": premier, "upload": dossier / "uploads"}
        finally:
            get_settings.cache_clear()
            database.configure(get_settings().database_url)


def _session(url: str) -> tuple:
    engine = create_engine(url, poolclass=NullPool)
    return engine, Session(engine)


def _etat(url: str) -> dict:
    from app.modules.cachets.models import CachetActe, ImageAutorite
    from app.modules.journal.models import Journal
    from app.modules.redaction.models import PlanOrsec, ReunionCommission

    engine, s = _session(url)
    try:
        return {
            "plans": [(p.id, p.etat, p.version) for p in s.scalars(select(PlanOrsec).order_by(PlanOrsec.id))],
            "actes": [(c.plan_id, c.acte) for c in s.scalars(select(CachetActe).order_by(CachetActe.id))],
            "images": len(list(s.scalars(select(ImageAutorite)))),
            "reunions": len(list(s.scalars(select(ReunionCommission)))),
            "journal": len(list(s.scalars(select(Journal)))),
        }
    finally:
        s.close()
        engine.dispose()


@pytest.fixture(scope="module")
def client_serveur(serveur):
    from fastapi.testclient import TestClient

    from app.core import database
    from app.core.config import get_settings
    from app.main import create_app

    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", serveur["url"])
        mp.setenv("UPLOAD_DIR", str(serveur["upload"]))
        mp.setenv("SEED_DEMO_DATA", "false")
        mp.setenv("TACHES_PERIODIQUES", "false")
        get_settings.cache_clear()
        database.configure(serveur["url"])
        try:
            with TestClient(create_app()) as client:
                yield client
        finally:
            get_settings.cache_clear()
            database.configure(get_settings().database_url)


def _jeton(client, email: str) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "mot_de_passe": MDP})
    assert res.status_code == 200, res.text
    return auth(res.json()["access_token"])


def _plans(client) -> dict[str, dict]:
    return {
        "elkseur": client.get("/api/plans-orsec", headers=_jeton(client, "sg.elkseur@cadm.dz")).json()[0],
        "wilaya": client.get("/api/plans-orsec", headers=_jeton(client, "sg.wilaya@cadm.dz")).json()[0],
    }


# ---------------------------------------------------------------------- le parcours complet


def test_les_deux_plans_sont_en_vigueur_et_verrouilles(client_serveur):
    plans = _plans(client_serveur)
    for unite, plan in plans.items():
        assert plan["etat"] == "en_vigueur", unite
        assert plan["verrouille"] is True, unite
        assert (plan["periode"]["annee"], plan["periode"]["code"]) == (2026, "S2"), plan["periode"]
        assert plan["arrete_numero"].startswith("SPÉCIMEN") and plan["deliberation_numero"].startswith("SPÉCIMEN")
    assert plans["elkseur"]["niveau"] == "commune" and plans["wilaya"]["niveau"] == "wilaya"


def test_tous_les_controles_sont_au_vert(client_serveur):
    for unite, plan in _plans(client_serveur).items():
        controles = client_serveur.get(f"/api/plans-orsec/{plan['id']}/controles",
                                       headers=_jeton(client_serveur, ps.UNITES[unite]["sg"])).json()
        assert {c["code"] for c in controles} >= {f"CC-{n:02d}" for n in range(1, 13)}
        assert [c["code"] for c in controles if not c["ok"]] == [], unite


def test_les_13_fiches_sont_completes(serveur):
    from app.modules.redaction.models import FichePlan

    engine, s = _session(serveur["url"])
    try:
        fiches = list(s.scalars(select(FichePlan)))
        assert len(fiches) == 26
        for f in fiches:
            n = f.module.numero
            assert f.etat == "validee"
            assert f.responsable.get("compte_id") and f.responsable.get("fonction")
            assert len(f.suppleants) == 2 and len(f.membres) == ds.NB_AGENTS
            # Numéros fictifs seulement (préfixes choisis par le script de la tâche 56).
            for p in [f.responsable, *f.suppleants, *f.membres]:
                assert p["telephone"].startswith(ds.MOBILE1) and p["telephone2"].startswith(ds.MOBILE2), p
            assert f.moyens, n
            # Missions du canevas, gardées telles quelles, rangées par phase.
            assert f.missions_releve == [ps.MISSIONS_RELEVE[n]]
            assert ps.MISSIONS_RELEVE[n] not in f.missions and f.missions
    finally:
        s.close()
        engine.dispose()


def test_commission_13_presents_pv_ecrit_par_le_secretariat_et_clos_par_le_sg(client_serveur, serveur):
    for unite, plan in _plans(client_serveur).items():
        sg = _jeton(client_serveur, ps.UNITES[unite]["sg"])
        commission = client_serveur.get(f"/api/plans-orsec/{plan['id']}/commission", headers=sg).json()
        assert commission["pv_clos"] is True
        reunion = commission["reunions"][-1]
        assert reunion["presents"] == 13 and reunion["absents"] == []
        assert len(reunion["convocations"]) == 13
        assert all(c["lue_le"] and c["present_le"] for c in reunion["convocations"])
        assert len(reunion["remarques"]) == len(ps.REMARQUES)
    from app.modules.journal.models import Journal

    engine, s = _session(serveur["url"])
    try:
        lignes = [(j.action, j.acteur.email if j.acteur else None, j.id)
                  for j in s.scalars(select(Journal).order_by(Journal.id))]
    finally:
        s.close()
        engine.dispose()
    for unite in ("elkseur", "wilaya"):
        secretariat, sg = ds.adresse_pcf(1, unite), ps.UNITES[unite]["sg"]
        redige = next(i for a, qui, i in lignes if a == "COMMISSION_PV_REDIGE" and qui == secretariat)
        clos = next(i for a, qui, i in lignes if a == "COMMISSION_PV_CLOS" and qui == sg)
        soumis = next(i for a, qui, i in lignes if a == "PLAN_ORSEC_SOUMIS" and qui == sg)
        assert redige < clos < soumis, unite
        assert sum(1 for a, qui, _ in lignes if a == "COMMISSION_PRESENCE" and qui and
                   (qui.endswith(f".{unite}@cadm.dz") or (unite == "wilaya" and qui.startswith("directeur.")))) >= 13


def test_actes_signataires_et_ordre(serveur):
    from app.modules.cachets.models import CachetActe, ImageAutorite
    from app.modules.redaction.models import PlanOrsec

    engine, s = _session(serveur["url"])
    try:
        for plan in s.scalars(select(PlanOrsec)):
            actes = list(s.scalars(select(CachetActe).where(CachetActe.plan_id == plan.id).order_by(CachetActe.le)))
            qui = [(a.acte, a.auteur.email) for a in actes]
            if plan.niveau == "commune":
                assert qui == [("approbation", "apc.elkseur@cadm.dz"), ("visa", "wali@cadm.dz"),
                               ("secretariat", "pcf.elkseur@cadm.dz")]
                assert plan.decide_le < plan.vise_le
            else:
                assert qui == [("approbation", "wali@cadm.dz"), ("secretariat", "directeur.m1@cadm.dz")]
            assert plan.soumis_le < plan.decide_le
            # Chaque signataire a déposé cachet et signature AVANT son acte ; la copie figée a les deux.
            for a in actes:
                depots = list(s.scalars(select(ImageAutorite).where(ImageAutorite.user_id == a.auteur_id)))
                assert {d.sorte for d in depots} == {"cachet", "signature"}
                assert all(d.depose_le <= a.le for d in depots)
                assert a.cachet and a.signature
    finally:
        s.close()
        engine.dispose()


def test_equipe_figee_au_service(serveur):
    from app.modules.designations.service import DesignationService
    from app.modules.redaction.models import PlanOrsec

    engine, s = _session(serveur["url"])
    try:
        service = DesignationService(s)
        for plan in s.scalars(select(PlanOrsec)):
            assert service.plan_fige(plan.territoire_id, plan.periode), plan.libelle
    finally:
        s.close()
        engine.dispose()


def test_second_passage_sans_effet(serveur):
    apres = _etat(serveur["url"])
    premier = serveur["premier"]
    assert apres["plans"] == premier["plans"] and apres["actes"] == premier["actes"]
    assert apres["images"] == premier["images"] == 8  # P/APC, wali, deux secrétariats : cachet et signature
    assert apres["reunions"] == premier["reunions"] == 2


def test_rien_n_est_modifiable_apres(client_serveur):
    plans = _plans(client_serveur)
    pcf = _jeton(client_serveur, "pcf.m2.elkseur@cadm.dz")
    fiche = next(f for f in plans["elkseur"]["fiches"] if f["module_numero"] == 2)
    res = client_serveur.patch(f"/api/fiches/{fiche['id']}", headers=pcf, json={"missions": ["Mission ajoutée"]})
    assert res.status_code in (403, 409), res.text
    # Équipe figée pour le semestre dans les deux unités (raison donnée au directeur, refus 409 au service).
    for directeur in ("pcf.m2.elkseur@cadm.dz", "directeur.m2@cadm.dz"):
        equipe = client_serveur.get("/api/designations/mon-equipe", headers=_jeton(client_serveur, directeur)).json()
        assert equipe["plan_fige"], directeur
    # Ni nouvelle approbation, ni second visa, ni second secrétariat.
    for unite, chemin, qui in (("elkseur", "visa", "wali@cadm.dz"), ("elkseur", "visa-secretariat", "pcf.elkseur@cadm.dz"),
                               ("wilaya", "visa-secretariat", "directeur.m1@cadm.dz")):
        res = client_serveur.post(f"/api/plans-orsec/{plans[unite]['id']}/{chemin}", headers=_jeton(client_serveur, qui))
        assert res.status_code == 409, (unite, chemin, res.text)


def _flux(pdf: bytes) -> bytes:
    texte = b""
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        try:
            texte += zlib.decompress(m.group(1))
        except zlib.error:
            texte += m.group(1)
    return texte


def test_le_pdf_contient_cachets_et_signatures(client_serveur):
    for unite, plan in _plans(client_serveur).items():
        res = client_serveur.get(f"/api/plans-orsec/{plan['id']}/export.pdf",
                                 headers=_jeton(client_serveur, ps.UNITES[unite]["sg"]))
        assert res.status_code == 200 and res.content.startswith(b"%PDF")
        contenu = texte_continu(res.content)
        assert "Approbation, visa et secrétariat" in contenu
        assert "Secrétariat du plan (Protection civile)" in contenu
        nb_actes = 3 if unite == "elkseur" else 2
        # Deux images (cachet et signature) par acte, chacune avec son masque de transparence.
        assert res.content.count(b"/Subtype /Image") >= 2 * nb_actes
        assert "aucune image déposée" not in contenu


# ---------------------------------------------------------------------- images fictives


def _rouges(png: bytes) -> float:
    from PIL import Image

    image = Image.open(io.BytesIO(png)).convert("RGBA")
    largeur, hauteur = image.size
    ligne = [image.getpixel((x, hauteur // 2)) for x in range(largeur)]
    return sum(1 for r, g, b, a in ligne if a > 0 and r > 150 and g < 80 and b < 80) / largeur


@pytest.mark.parametrize("fabrique", [lambda: ps.cachet_specimen("WALI"), lambda: ps.signature_specimen(5)])
def test_les_images_portent_specimen_en_travers(fabrique):
    png, info = fabrique()
    assert info["mot"] == "SPÉCIMEN"
    assert info["largeur_mot"] >= 0.8 * info["largeur"]  # bien visible : le mot couvre presque toute la largeur
    assert _rouges(png) > 0.75  # barre rouge d'un bord à l'autre


def test_les_copies_figees_sont_les_images_specimen(serveur):
    """Les images figées aux actes sont celles du script (barrées de SPÉCIMEN), réencodées par l'application."""
    from app.modules.cachets.models import CachetActe
    from app.modules.cachets.service import stockage
    from app.core.config import get_settings

    engine, s = _session(serveur["url"])
    try:
        actes = list(s.scalars(select(CachetActe)))
        assert len(actes) == 5
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(get_settings(), "upload_dir", serveur["upload"])
            for a in actes:
                for nom in (a.cachet, a.signature):
                    png = stockage().path(nom).read_bytes()
                    assert _rouges(png) > 0.75, (a.acte, nom)
    finally:
        s.close()
        engine.dispose()


def test_le_scan_fictif_le_dit():
    pdf = ps.scan_specimen("Plan ORSEC - essai")
    assert pdf.startswith(b"%PDF")
    contenu = _flux(pdf)
    assert b"SPECIMEN" in contenu and b"Document fictif" in contenu


def test_aucun_nom_reel_ni_mot_de_passe_dans_le_script():
    texte = (SCRIPTS / "plan_serveur.py").read_text(encoding="utf-8")
    assert MDP not in texte and "mot_de_passe=" not in texte
    assert "armoiries" not in texte.replace("sans armoiries", "")
    assert ps.ARRETE.startswith("SPÉCIMEN") and ps.DELIBERATION.startswith("SPÉCIMEN")


def test_missions_rangees_sans_texte_invente():
    from app.modules.redaction.referentiel import MISSIONS_TYPE

    for n, mission in ps.MISSIONS_RELEVE.items():
        assert mission in MISSIONS_TYPE[n], n
        urgence, releve = ps.ranger_missions(n, list(MISSIONS_TYPE[n]), [])
        assert releve == [mission] and sorted(urgence + releve) == sorted(MISSIONS_TYPE[n])
    # Missions déjà rangées par le PCF : gardées ; mission absente : rien n'est déplacé.
    assert ps.ranger_missions(1, ["a"], ["b"]) == (["a"], ["b"])
    assert ps.ranger_missions(1, ["Autre mission"], []) == (["Autre mission"], [])


def test_refus_sans_mot_de_passe(monkeypatch, tmp_path):
    monkeypatch.setattr(ds, "BACKEND", tmp_path)
    monkeypatch.delenv("DONNEES_MOT_DE_PASSE", raising=False)
    assert ps.main([]) == 2


# ---------------------------------------------------------------------- secrétariat du plan de wilaya (démo)


@pytest.fixture()
def dossier(tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return tmp_path


def _deposer(client, token, legende="TEST"):
    png_c, _ = ps.cachet_specimen(legende)
    png_s, _ = ps.signature_specimen(1)
    for sorte, png in (("cachet", png_c), ("signature", png_s)):
        res = client.post(f"/api/cachets/moi/{sorte}", headers=auth(token),
                          files={"fichier": (f"{sorte}.png", png, "image/png")})
        assert res.status_code == 200, res.text


def test_secretariat_de_wilaya_apres_l_approbation_du_wali(client, demo, db, dossier):
    from app.modules.cachets.models import CachetActe
    from app.modules.redaction.models import PlanOrsec

    m1 = demo("directeur.m1")
    assert client.get("/api/cachets/moi", headers=auth(m1)).json()["qualite"] == "secretariat"
    _deposer(client, m1, "PROTECTION CIVILE")
    sg = auth(demo("sg.wilaya"))
    plans = [p for p in client.get("/api/plans-orsec", headers=sg).json() if p["etat"] == "en_redaction"]
    pid = plans[0]["id"] if plans else client.post("/api/plans-orsec", headers=sg, json={}).json()["id"]
    url = f"/api/plans-orsec/{pid}/visa-secretariat"
    db.get(PlanOrsec, pid).etat = "soumis"
    db.commit()
    # Avant l'approbation du wali : 409 (message en français et en arabe).
    res = client.post(url, headers={**auth(m1), "Accept-Language": "ar"})
    assert res.status_code == 409 and "الوالي" in res.text
    assert approuver(client, demo("wali"), pid).status_code == 200
    plan = client.get(f"/api/plans-orsec/{pid}", headers=auth(m1)).json()
    assert plan["peut_viser_secretariat"] is True
    # Le directeur du module 1 est prévenu.
    notes = client.get("/api/notifications", headers=auth(m1)).json()
    assert any("secrétariat du plan" in n["message"] and n["objet_id"] == pid for n in notes)
    # Personne d'autre : ni un autre directeur, ni le wali, ni le SG, ni le chef PC d'une commune.
    for compte in ("directeur.m2", "wali", "sg.wilaya", "pcf.elkseur"):
        assert client.post(url, headers=auth(demo(compte))).status_code in (403, 404), compte
    assert client.post(url, headers=auth(register(client, "cit.wilaya@example.com"))).status_code == 403
    res = client.post(url, headers=auth(m1))
    assert res.status_code == 200, res.text
    assert [c["acte"] for c in res.json()["cachets"]] == ["approbation", "secretariat"]
    assert client.post(url, headers=auth(m1)).status_code == 409
    assert db.scalar(select(CachetActe).where(CachetActe.plan_id == pid, CachetActe.acte == "secretariat"))


def test_messages_du_secretariat_traduits():
    from app.core.messages_ar import MESSAGES_AR

    for message in (
        "Seul le chef de la Protection civile (module 1 du territoire du plan) signe le secrétariat du plan.",
        "Le secrétariat signe après le visa du wali, sur le plan approuvé ou en vigueur.",
        "Le secrétariat signe après l'approbation du wali, sur le plan approuvé ou en vigueur.",
    ):
        assert MESSAGES_AR.get(message), message


def test_ecran_case_du_secretariat_de_wilaya():
    """Fiche « التأشيرة » du plan de wilaya : une case pour le secrétariat, en arabe, marquée comme ajout."""
    racine = Path(__file__).resolve().parents[2] / "frontend" / "src"
    cachets = (racine / "domain" / "cachets.ts").read_text(encoding="utf-8")
    assert "CASE_SECRETARIAT_WILAYA_AR" in cachets and "إضافة من التطبيق" in cachets
    feuilles = (racine / "presentation" / "pro" / "pages" / "CanevasFeuilles.tsx").read_text(encoding="utf-8")
    bloc = feuilles[feuilles.index("function ApprobationVisa"):]
    bloc = bloc[:bloc.index("\nfunction ", 10)]
    assert "{CASE_SECRETARIAT_WILAYA_AR}" in bloc and bloc.count('acte="secretariat"') == 2
    textes = (racine / "application" / "i18n" / "suite7.ts").read_text(encoding="utf-8")
    assert "plan de wilaya" in textes and "مخطط الولاية" in textes
