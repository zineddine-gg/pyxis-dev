"""Suite 13, tâche 98 : l'arabe dans les quatre PDF du serveur (rapport de levée, mise en alerte, point au niveau
supérieur, export du plan). Le texte de chaque PDF est relu : aucune lettre arabe ne doit devenir « ? » ni un carré."""

import re

import pytest
from sqlalchemy import select

from app.modules.auth.models import User
from app.modules.plans.alerte_autorite import alerte_pdf
from app.modules.plans.models import AlerteAutorite, PointSuperieur
from app.modules.plans.points_superieurs import point_pdf
from app.modules.rapports.pdf import POLICES, _Pdf, _tableau, de_droite_a_gauche, rapport_pdf
from app.modules.redaction.export import plan_pdf
from app.modules.redaction.models import PlanOrsec
from tests.conftest import auth, evac_decl
from tests.lire_pdf import texte_continu, texte_du_pdf

ARABE = "فيضان وادي الصومام"
MELANGE = "الطريق الوطني رقم 26 مقطوع (RN26)، 3 عائلات"


def _verifier(pdf: bytes, *attendus: str) -> str:
    assert pdf.startswith(b"%PDF")
    texte = texte_continu(pdf)
    assert "?" not in texte and "\ufffd" not in texte, re.findall(r".{0,30}[?\ufffd].{0,30}", texte)
    for attendu in attendus:
        assert attendu in texte, (attendu, texte[:1500])
    return texte


def _page() -> _Pdf:
    pdf = _Pdf(format="A4")
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "", 10)
    return pdf


# ---------------------------------------------------------------------- les quatre documents


def test_rapport_de_levee(client):
    contenu = {
        "reference": "RAP-0001", "destinataire": "Wali de Béjaïa",
        "plan": {"libelle": "Plan ORSEC inondation", "motif": ARABE, "motif_levee": MELANGE},
        "phases": [], "chronologie": [{"date": "2026-12-22T10:00:00", "action": ARABE, "acteur": "رئيس البلدية"}],
        "modules": [{"numero": 1, "nom": "الإنقاذ والإسعاف", "mobilise_le": None, "libere_le": None,
                     "duree_minutes": 5, "appeles": 1, "confirmes": 1}],
    }
    crs = [{"etat": "remis", "phase_libelle": "Phase d'urgence", "module_numero": 1, "module_nom": "الإنقاذ",
            "redacteur": "محمد", "actions": "تم إجلاء السكان"}]
    texte = _verifier(rapport_pdf(contenu, comptes_rendus=crs), ARABE, "الطريق الوطني رقم", "رئيس البلدية",
                      "الإنقاذ والإسعاف", "تم إجلاء السكان", "Durée totale", "RN26")
    assert "26" in texte


def test_mise_en_alerte(client, demo, db):
    wali = demo("wali")
    for compte in db.scalars(select(User).where(User.role_code == "ministre")):
        compte.actif = False
    db.commit()
    res = client.post("/api/alertes-autorite", headers=auth(wali),
                      json={"type_code": "C1", "motif_code": "autre", "precision": MELANGE})
    assert res.status_code == 201, res.text
    alerte = db.get(AlerteAutorite, res.json()["id"])
    _verifier(alerte_pdf(alerte), "الطريق الوطني رقم", "document à transmettre par le wali", "Mise en alerte")


def test_point_au_niveau_superieur(client, demo, db):
    wali = demo("wali")
    res = client.post("/api/plans", headers=auth(wali), json={**evac_decl("C4"), "type_code": "C4", "motif": ARABE})
    assert res.status_code == 201, res.text
    client.post(f"/api/plans/{res.json()['id']}/phase", headers=auth(wali), json={"phase": "rehabilitation"})
    point = db.scalars(select(PointSuperieur)).first()
    contenu = dict(point.contenu)
    contenu["besoins"] = [{"module_numero": 3, "module_nom": "الصحة", "demandeurs": [1], "missions": ["نقل 2 جرحى"]}]
    contenu["derniers_points"] = [{"module_numero": 3, "module_nom": "الصحة", "territoire": "القصر", "cree_le": None}]
    point.origine, point.motif_code, point.precision, point.contenu = "manuel", "autre", MELANGE, contenu
    _verifier(point_pdf(point), "الطريق الوطني رقم", "الصحة", "القصر", "جرحى", "Point de situation")


def test_export_du_plan(client, demo, db):
    plan = db.scalars(select(PlanOrsec)).first()
    fiche = plan.fiches[0]
    fiche.missions = ["إجلاء السكان المهددين", "Fermer la RN26"]
    fiche.moyens = [{"designation": "سيارة إسعاف", "nature": "materiel", "quantite": 2, "localisation": "القصر"}]
    fiche.responsable = {"nom": "بن علي", "prenom": "محمد", "fonction": "مدير", "telephone": "0550000000"}
    _verifier(plan_pdf(plan), "إجلاء السكان المهددين", "سيارة إسعاف", "بن علي", "Fermer la RN26", "Module 13")


# ---------------------------------------------------------------------- mise en page de l'arabe


def test_les_lettres_sont_liees():
    """Mise en forme : « لا » devient un seul dessin, et une même lettre change de dessin selon sa place."""
    pdf = _page()
    pdf.cell(0, 6, "ععع لا")
    codes = {code for code, texte in _dessins(bytes(pdf.output())) if texte == "\u0639"}
    ligature = [texte for _, texte in _dessins(bytes(pdf.output())) if texte == "\u0644\u0627"]
    assert len(codes) == 3 and ligature


def _dessins(pdf: bytes) -> list[tuple[int, str]]:
    from tests.lire_pdf import _flux, _table

    corps = re.findall(rb"\n(\d+ 0 obj\r?\n.*?\r?\nendobj)", pdf, re.S)
    return [paire for c in corps if b"beginbfchar" in _flux(c) for paire in _table(_flux(c)).items()]


def test_un_nombre_dans_l_arabe_est_a_la_bonne_place():
    """Ligne française avec de l'arabe : le nombre qui suit le mot arabe se lit à sa gauche."""
    pdf = _page()
    pdf.multi_cell(0, 6, "Accès par الطريق رقم 26 puis le pont", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, "RN26 : الطريق رقم 26", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, "وصل 12 عونا إلى RN26", new_x="LMARGIN", new_y="NEXT")
    lignes = texte_du_pdf(bytes(pdf.output())).splitlines()[1:]  # sans l'en-tête de page
    # Ordre de gauche à droite, tel qu'il est dessiné.
    assert lignes[0] == "Accès par 26 الطريق رقم puis le pont"
    assert lignes[1] == "RN26 : 26 الطريق رقم"
    assert lignes[2].startswith("RN26") and lignes[2].endswith("وصل")


@pytest.mark.parametrize(("texte", "attendu"), [
    (ARABE, True), ("12 عونا", True), ("Accès : " + ARABE, False), ("Pont", False), ("2026", False), ("", False),
])
def test_sens_du_texte(texte, attendu):
    assert de_droite_a_gauche(texte) is attendu


def _abscisses(pdf: bytes) -> list[float]:
    from tests.lire_pdf import _flux

    flux = b"".join(_flux(c) for c in re.findall(rb"\n(\d+ 0 obj\r?\n.*?\r?\nendobj)", pdf, re.S) if b"/Font" not in c[:200])
    return [float(x) for x in re.findall(rb"BT ([\d.]+) [\d.]+ Td", flux)]


def test_tableau_retour_a_la_ligne_et_alignement():
    pdf = _page()
    long_ar, long_fr = "إجلاء سكان الحي القديم " * 8, "Évacuer les habitants du vieux quartier " * 6
    _tableau(pdf, ["Mission", "المهمة"], [[long_fr, long_ar]], [60, 60])
    sortie = bytes(pdf.output())
    texte = texte_continu(sortie)
    assert "…" not in texte and "..." not in texte  # plus rien n'est coupé
    assert texte.count("vieux") == 6 and texte.count("القديم") == 8
    # Colonne française : toutes les lignes partent du même bord ; colonne arabe : bords gauches différents.
    gauche = {round(x) for x in _abscisses(sortie) if x < 60}
    droite = {round(x) for x in _abscisses(sortie) if x >= 200}
    assert len(gauche) == 1 and len(droite) > 1


def test_case_trop_haute_ne_fait_pas_echouer_le_document():
    pdf = _page()
    _tableau(pdf, ["A", "B"], [["كلمة " * 3000, 1]], [30, 30])
    assert "…" in texte_continu(bytes(pdf.output()))


def test_la_police_et_sa_licence_sont_dans_le_depot():
    assert {p.name for p in POLICES.iterdir()} >= {"DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "LICENCE.txt"}
    from fontTools.ttLib import TTFont

    for nom in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        lettres = TTFont(POLICES / nom).getBestCmap()
        assert all(c in lettres for c in (*range(0x0621, 0x063B), *range(0x0641, 0x0653), *map(ord, "،؛؟«»—’œéÉ°×")))
