"""Recherche sans IA dans les textes officiels (17/12) : bons articles, texte mot pour mot, droits, vitesse."""
import time

import pytest

from app.modules.assistant_ia import textes_officiels as to
from tests.conftest import auth

ATTENDUS = [
    ("doit on avertir les citoyen lors d'une catastrophe", ("Loi 24-04", "art. 21")),
    ("Qui désigne les responsables des modules d'intervention de la commune ?", ("Décret 19-59", "art. 43")),
    ("Combien y a-t-il de modules d'intervention dans un plan ORSEC communal ?", ("Décret 19-59", "art. 43")),
    ("Selon la loi 24-04, quelles sont les phases des plans ORSEC ?", ("Loi 24-04", "art. 69")),
    ("qui déclenche le plan ORSEC de la commune ?", ("Décret 19-59", "art. 35")),
    ("tous les combien on révise le plan ORSEC communal ?", ("Décret 19-59", "art. 46")),
    ("qui approuve le plan ORSEC communal", ("Décret 19-59", "art. 10")),
    ("combien de temps garder les données personnelles", ("Loi 25-11", "art. 9")),
    ("violation des données personnelles notification autorité nationale délai", ("Loi 25-11", "art. 45 bis 8")),
]


def test_les_trois_textes_sont_complets():
    refs = {}
    for a in to.articles():
        refs.setdefault(a.reference, set()).add(a.article)
    assert len(refs["Loi 24-04"]) == 92 and "art. 1er" in refs["Loi 24-04"]
    assert len(refs["Décret 19-59"]) == 51
    # Suite 10 : texte consolidé par la loi 25-11 : 76 articles, moins les art. 10 et 11 abrogés, plus 27 bis,
    # 41 bis à 41 bis 3 et 45 bis à 45 bis 14.
    assert len(refs["Loi 25-11"]) == 94
    assert not {"art. 10", "art. 11"} & refs["Loi 25-11"]
    assert {"art. 27 bis", "art. 41 bis", "art. 41 bis 3", "art. 45 bis 8"} <= refs["Loi 25-11"]


@pytest.mark.parametrize("question,attendu", ATTENDUS)
def test_le_bon_article_est_dans_les_resultats(question, attendu):
    trouves = [(a["reference"], a["article"]) for a in to.chercher(question)]
    assert attendu in trouves, trouves


def test_article_demande_par_son_numero():
    r = to.chercher("que dit l'article 43 du décret 19-59")
    assert [(a["reference"], a["article"]) for a in r] == [("Décret 19-59", "art. 43")]
    assert "désignés par le wali ou le président de l'assemblée populaire communale" in r[0]["texte"]


def test_texte_mot_pour_mot_et_au_plus_trois_articles():
    r = to.chercher("Selon la loi 24-04, quelles sont les phases des plans ORSEC ?")
    assert 1 <= len(r) <= 3
    assert r[0]["texte"].startswith("Art. 69. — Les plans ORSEC sont organisés et planifiés sur les deux phases suivantes")
    assert "la phase d'évaluation et de contrôle" in r[0]["texte"]


def test_rien_quand_la_question_ne_correspond_a_rien():
    assert to.chercher("bonjour") == []
    assert to.chercher("   ") == []


def test_reponse_immediate():
    to.chercher("phases")
    debut = time.perf_counter()
    for question, _ in ATTENDUS:
        to.chercher(question)
    assert time.perf_counter() - debut < 0.5


def test_route_reservee_aux_comptes_qui_interrogent_l_assistant(client, admin_token):
    assert client.get("/api/assistant/textes-officiels", params={"q": "phases ORSEC"}).status_code == 401
    r = client.get("/api/assistant/textes-officiels", params={"q": "phases des plans ORSEC loi 24-04"}, headers=auth(admin_token))
    assert r.status_code in (200, 403)
    if r.status_code == 200:
        assert any(a["article"] == "art. 69" for a in r.json()["articles"])


def test_supprimer_une_conversation_ne_casse_pas_la_suivante(client, admin_token):
    """SQLite reprend les numéros libérés : la mémoire du dialogue doit partir avec la conversation."""
    h = auth(admin_token)
    for _ in range(2):
        r = client.post("/api/assistant/ask", json={"question": "c'est qui les directeurs des modules", "langue": "fr"}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["origine"] == "base"
        assert client.delete(f"/api/assistant/conversations/{r.json()['conversation_id']}", headers=h).status_code == 200


# Texte arabe du Journal officiel (22/12) : une question en arabe lit la version arabe.
ATTENDUS_AR = [
    ("هل يجب تحذير المواطنين عند وقوع كارثة؟", ("القانون 24-04", "المادة 21")),
    ("من يعيّن مسؤولي مقاييس التدخل في البلدية؟", ("المرسوم 19-59", "المادة 43")),
    ("كم عدد مقاييس التدخل في مخطط تنظيم النجدة للبلدية؟", ("المرسوم 19-59", "المادة 43")),
    ("حسب القانون 24-04، ما هي مراحل مخططات تنظيم النجدة؟", ("القانون 24-04", "المادة 69")),
    ("من يطلق مخطط تنظيم النجدة للبلدية؟", ("المرسوم 19-59", "المادة 35")),
    ("من يفعّل مخطط ORSEC للبلدية؟", ("المرسوم 19-59", "المادة 35")),
    ("كل كم سنة يراجع مخطط تنظيم النجدة للبلدية؟", ("المرسوم 19-59", "المادة 46")),
    ("من يصادق على مخطط تنظيم النجدة للبلدية؟", ("المرسوم 19-59", "المادة 10")),
    ("من يدير مركز القيادة العملياتي في البلدية؟", ("المرسوم 19-59", "المادة 38")),
    ("هل يمكن للوالي تسخير الأشخاص والوسائل؟", ("المرسوم 19-59", "المادة 42")),
    ("التقرير بعد رفع المخطط", ("المرسوم 19-59", "المادة 48")),
    ("ما هي الاحتياطات الاستراتيجية للدولة؟", ("القانون 24-04", "المادة 78")),
    ("الدعم النفسي للضحايا", ("القانون 24-04", "المادة 80")),
]


def _numeros(langue, reference):
    trouves = [a.article.split()[-1] for a in to.articles(langue) if a.reference == reference]
    return [1 if n in ("1er", "الأولى") else int(n) for n in trouves]


def test_textes_arabes_complets_et_dans_l_ordre():
    """Mêmes articles que le français : 51 pour le décret, 92 pour la loi, sans trou ni inversion."""
    assert _numeros("ar", "المرسوم 19-59") == list(range(1, 52)) == _numeros("fr", "Décret 19-59")
    assert _numeros("ar", "القانون 24-04") == list(range(1, 93)) == _numeros("fr", "Loi 24-04")


def test_texte_arabe_les_13_modules_de_l_article_43():
    a = next(a for a in to.articles("ar") if (a.reference, a.article) == ("المرسوم 19-59", "المادة 43"))
    assert sum(ligne.startswith("–") for ligne in a.texte.split("\n")) == 13
    assert "الوالي أو رئيس المجلس الشعبي البلدي مسؤولي مقاييس التدخل" in a.texte


@pytest.mark.parametrize("question,attendu", ATTENDUS_AR)
def test_question_en_arabe_article_arabe(question, attendu):
    trouves = to.chercher(question)
    assert attendu in [(a["reference"], a["article"]) for a in trouves]
    assert {a["langue"] for a in trouves} == {"ar"}


@pytest.mark.parametrize("question", ["ماذا تقول المادة 43 من المرسوم 19-59؟", "المادة ٤٣ من المرسوم ١٩-٥٩"])
def test_article_arabe_demande_par_son_numero(question):
    r = to.chercher(question)
    assert [(a["reference"], a["article"]) for a in r] == [("المرسوم 19-59", "المادة 43")]
    assert r[0]["complet"]


def test_question_en_francais_jamais_de_texte_arabe():
    for question, _ in ATTENDUS:
        assert {a["langue"] for a in to.chercher(question)} == {"fr"}


def test_arabe_rien_quand_rien_ne_correspond():
    assert to.chercher("مرحبا") == []
    # Loi 25-11 : pas encore de texte arabe. Mieux vaut rien qu'un article sans rapport.
    assert to.chercher("كم مدة حفظ المعطيات ذات الطابع الشخصي؟") == []


def test_le_service_ia_lit_les_memes_textes():
    """Seulement en français : essai du 22/12, qwen2.5:7b répond moins bien quand il lit les textes arabes."""
    corpus = to.DOSSIER.parents[4] / "ai-service" / "corpus"
    if not corpus.exists():
        pytest.skip("service IA absent de cette copie")
    for fichier in to.DOSSIER.glob("*.txt"):
        if fichier.name.endswith("_ar.txt"):
            continue
        assert (corpus / fichier.name).read_text(encoding="utf-8") == fichier.read_text(encoding="utf-8"), fichier.name


def test_le_nom_arabe_du_plan_orsec_n_est_pas_un_appel_a_l_aide():
    """« مخطط تنظيم النجدة » contient « au secours » : l'assistant répondait « En danger ? » à toute question sur le plan."""
    from app.modules.assistant_ia.base import secours

    assert secours.detecter("من يصادق على مخطط تنظيم النجدة للبلدية؟") is None
    assert secours.detecter("ما هي مراحل مخططات تنظيم النجدة") is None
    assert secours.detecter("النجدة النجدة").detresse
    assert secours.detecter("النجدة! هناك حريق ومخطط تنظيم النجدة لم يطلق").detresse


@pytest.mark.parametrize("francais,arabe", [
    ("qui déclenche le plan ORSEC de la commune ?", "من يطلق مخطط تنظيم النجدة للبلدية؟"),
    ("qui approuve le plan ORSEC communal ?", "من يصادق على مخطط تنظيم النجدة للبلدية؟"),
    ("qui vise le plan communal ?", "من يؤشر على المخطط البلدي؟"),
    ("tous les combien on révise le plan ORSEC ?", "كل كم سنة يراجع مخطط تنظيم النجدة؟"),
    ("quelles sont les phases du plan ORSEC ?", "ما هي مراحل مخطط تنظيم النجدة؟"),
    ("qui préside la commission du plan ?", "من يرأس لجنة إعداد المخطط؟"),
])
def test_question_de_droit_meme_chemin_en_francais_et_en_arabe(demo, db, francais, arabe):
    """Ces questions partent vers les textes, pas vers « aucun plan en cours »."""
    from sqlalchemy import select

    from app.modules.assistant_ia.base import repondre_depuis_base
    from app.modules.assistant_ia.schemas import DemandeAssistantIn
    from app.modules.auth.models import User

    maire = db.scalar(select(User).where(User.email == "apc.elkseur@cadm.dz"))
    for question, langue in ((francais, "fr"), (arabe, "ar")):
        assert repondre_depuis_base(db, maire, DemandeAssistantIn(question=question, langue=langue)) is None, question
