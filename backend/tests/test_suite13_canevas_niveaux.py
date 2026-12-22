"""Suite 13, tâche 99 : le plan de wilaya imprimé n'a plus de texte de commune, et inversement. Les feuilles sont rendues
en HTML par React, sans navigateur (tests/rendre_feuilles.mjs), pour chaque niveau."""

import html
import json
import re
import subprocess
from pathlib import Path

import pytest

from tests.test_suite3_canevas import CANEVAS, FRONT, NREF, _norm, _outils_node

COMMUNE_SEULEMENT = ("رئيس وحدة الحماية المدنية", "على مستوى إقليم البلدية", "يعلم السيد الوالي على الفور", "المخطط البلدي لتنظيم النجدة")
WILAYA_SEULEMENT = ("مدير الحماية المدنية", "إحتمال إعلان المخطط الوطني", "يعلم الوزير المكلف بالداخلية", "المخطط الولائي لتنظيم النجدة")


@pytest.fixture(scope="module")
def feuilles():
    node, _ = _outils_node()
    rendu = {}
    for niveau in ("commune", "wilaya"):
        sortie = subprocess.run([node, str(Path(__file__).with_name("rendre_feuilles.mjs")), str(FRONT)],
                                input=json.dumps({"niveau": niveau}), capture_output=True, text=True, timeout=120)
        assert sortie.returncode == 0, sortie.stderr[-2000:]
        rendu[niveau] = json.loads(sortie.stdout)
    return rendu


def _texte(feuilles, *sections) -> str:
    morceaux = [f["html"] for f in feuilles if not sections or f["section"] in sections]
    assert morceaux and all(morceaux)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", " ".join(morceaux))))


@pytest.mark.parametrize(("niveau", "attendus", "interdits"), [
    ("commune", COMMUNE_SEULEMENT, WILAYA_SEULEMENT),
    ("wilaya", WILAYA_SEULEMENT, COMMUNE_SEULEMENT),
])
def test_fiches_04_et_06_au_bon_niveau(feuilles, niveau, attendus, interdits):
    texte = _texte(feuilles[niveau], "04", "06")
    for t in attendus:
        assert t in texte, t
    for t in interdits:
        assert t not in texte, t
    # Tout le texte du canevas de ce niveau est imprimé : alerte, déclenchement, levée.
    f4 = CANEVAS["fiche04"]
    for bloc in (f4["b1"]["cas"], f4["b1"]["informer"], f4["b1"]["actions"], f4["b2"]["cas"], f4["b2"]["actions"],
                 f4["c"]["paragraphes"]):
        for ligne in bloc[niveau]:
            assert ligne in texte, ligne
    # Le PCO : trois endroits (organigramme de la fiche 04, texte et tableau de la fiche 06).
    chef = "مدير الحماية المدنية للولاية" if niveau == "wilaya" else "رئيس وحدة الحماية المدنية"
    assert _texte([f for f in feuilles[niveau] if f["type"] == "f04-structure"]).count(chef) == 1
    assert _texte([f for f in feuilles[niveau] if f["type"] == "f06-pco"]).count(chef) == 2


def test_cas_de_declenchement_du_decret(feuilles):
    """Décret 19-59 : art. 28 (wilaya, cinq cas) et art. 35 (commune, trois cas). Le canevas communal en ajoute deux
    (commune voisine, plan particulier d'intervention) : non repris, seuls ceux du décret sont imprimés (22/12)."""
    cas = CANEVAS["fiche04"]["b2"]["cas"]
    assert len(cas["wilaya"]) == 5
    assert len(cas["commune"]) == 3
    for mots, c in zip(("وقوع كارثة", "مخطط تدخل داخلي لموقع حساس", "وسائل إضافية خاصة"), cas["commune"], strict=True):
        assert mots in c, mots
    for mots in ("وقوع كارثة", "للبلدية أو الموقع الحساس", "وسائل إضافية خاصة", "مخطط تدخل خاص", "لولاية مجاورة"):
        assert any(mots in c for c in cas["wilaya"]), mots


def test_organismes_du_pcf_de_wilaya(feuilles):
    organismes = CANEVAS["fiche06"]["organismes"]["wilaya"]
    assert sorted(map(int, organismes)) == list(range(1, 14))
    texte = _texte(feuilles["wilaya"], "06")
    for liste in organismes.values():
        for o in liste:
            assert o in texte, o
    # Organismes de l'ancienne liste absents du canevas.
    for absent in ("سونطراك", "الهلال الأحمر الجزائري", "قيادة الدرك الوطني للولاية", "الجزائرية للمياه"):
        assert absent not in texte and _norm(absent) not in _norm(" ".join(sum(organismes.values(), [])))
    assert "فرقة الدرك الوطني لقطاع التدخل" in _texte(feuilles["commune"], "06")
    assert _norm("رئيس ديوان الوالي") in NREF["wilaya"]


@pytest.mark.parametrize("niveau", ["commune", "wilaya"])
def test_references_legales(feuilles, niveau):
    texte = _texte([f for f in feuilles[niveau] if f["type"] == "presentation"])
    assert "القانون رقم 24/04 المؤرخ في 26/02/2024" in texte
    assert "04/20" not in texte  # loi abrogée (loi 24-04, art. 91)
    assert "المرسوم التنفيذي رقم 59/19 المؤرخ في 02/02/2019" in texte


@pytest.mark.parametrize("niveau", ["commune", "wilaya"])
def test_fiche_04_tient_sur_ses_feuilles(feuilles, niveau):
    """Texte complet du canevas : deux feuilles, pour ne pas dépasser le format A4. Mesuré avec un moteur de mise en
    page le 22/12 : 69 % et 85 % de la hauteur au plus ; les bornes ci-dessous gardent cette marge."""
    pages = [f for f in feuilles[niveau] if f["type"] == "f04-activation"]
    assert [p["partie"] for p in pages] == ["alerte", "declenchement"]
    for p in pages:
        lignes = sum(1 + len(re.sub(r"<[^>]+>", "", bloc)) // 95 for bloc in re.findall(r"<(?:li|p|h3|h4)[ >].*?</(?:li|p|h3|h4)>", p["html"]))
        assert lignes <= 32, (p["partie"], lignes)
