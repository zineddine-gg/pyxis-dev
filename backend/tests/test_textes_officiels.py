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
