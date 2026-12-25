"""Demande du 25/12 : un citoyen en danger reçoit toujours les numéros d'urgence, quel que soit le danger, en français,
en arabe ou en darija ; et aucune réponse de l'assistant à un citoyen ne sort sans le 14 et le 10 21."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pytest

from app.modules.assistant_ia.base import urgences
from app.modules.assistant_ia.base.secours import detecter, pour_tout_compte
from tests.conftest import auth
from tests.test_suite6_recherche import demander

CIT = "citoyen.elkseur"
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _appels(r) -> list[str]:
    return [a["valeur"] for b in r.blocs if b["type"] == "fiche" for a in b["actions"] if a["type"] == "appeler"]


@pytest.mark.parametrize("phrase", [
    # Les cas vus le 25/12
    "mon bébé ne respire plus", "quelqu'un se noie", "ça sent le gaz chez moi", "la terre tremble là, je fais quoi ??",
    "je suis coincé sous les décombres", "l'eau rentre dans la maison", "on est sur le toit, l'eau est partout",
    "il saigne beaucoup", "un câble électrique est tombé par terre", "mon enfant a bu de la javel",
    "j'ai envie de mourir", "le 14 ne répond pas", "c'est quoi le numéro des pompiers ?",
    # Fautes de frappe
    "mon bebe respir plus", "ca sent le gazz dans l imeuble, odeur de gaz", "il est inconscien",
    # Arabe et darija
    "ابني لا يتنفس", "تسرب غاز في البيت", "شخص يغرق في البحر", "البيبي راه يختنق", "الما دخل للدار", "ريحة الغاز قوية",
    "ri7t el gaz fel dar", "el ard rahi terjef", "weldi ma yetneffesch", "khouya drabou dhaw", "3awnouni", "7ri9a",
    "hri9a fel ghaba", "tfol rah yeghre9",
])
def test_un_danger_donne_toujours_les_numeros(demo, db, phrase):
    r = demander(db, CIT, phrase)
    assert r is not None, f"{phrase} : partie vers les textes de loi"
    assert "Pas accessible" not in r.reponse and "غير متاح" not in r.reponse
    assert {"tel:14", "tel:1021"} <= set(_appels(r)), phrase


def test_le_gaz_on_sort_d_abord_et_sonelgaz(demo, db):
    r = demander(db, CIT, "ça sent le gaz chez moi")
    assert r.reponse.startswith("Sortez d'abord, puis appelez de dehors.")
    assert "tel:3303" in _appels(r) and "N'allumez ni ne coupez aucun interrupteur" in r.reponse
    assert "Sites d'hébergement" not in r.reponse  # pas d'abris à qui a une fuite de gaz devant lui


def test_urgence_medicale_sans_geste_invente(demo, db):
    r = demander(db, CIT, "mon bébé ne respire plus")
    assert r.reponse.startswith("Urgence médicale : appelez tout de suite")
    assert not re.search(r"mass(ez|age)|poitrine|garrot|bouche", r.reponse)  # attend l'avis de la Protection civile
    assert "Sites d'hébergement" not in r.reponse


def test_seisme_pendant_la_secousse_puis_apres(demo, db):
    texte = demander(db, CIT, "la terre tremble").reponse
    assert texte.index("abritez-vous sous une table solide") < texte.index("Après les secousses")
    assert "Stade communal" in texte


def test_violences_le_bon_numero_en_premier(demo, db):
    assert _appels(demander(db, CIT, "mon mari me frappe"))[0] == "tel:1026"
    assert _appels(demander(db, CIT, "un enfant est maltraité chez les voisins"))[0] == "tel:1111"
    assert _appels(demander(db, CIT, "il y a des voleurs dans la maison"))[0] == "tel:17"


def test_feu_dans_un_immeuble_consignes_incendie_et_brulure_sans_incendie(demo, db):
    r = demander(db, CIT, "mon appartement brûle")
    assert "Fermez les portes derrière vous" in r.reponse and "N'utilisez jamais l'ascenseur" in r.reponse
    brulure = demander(db, CIT, "ma fille s'est brûlée avec l'eau bouillante")
    assert "tel:1070" not in _appels(brulure) and "Feux de forêts" not in brulure.reponse


def test_en_arabe_tout_est_en_arabe(demo, db):
    r = demander(db, CIT, "ريحة الغاز قوية في الكوزينة")
    assert r.reponse.startswith("اخرجوا أولا") and "Que faire" not in r.reponse and "Sortez" not in r.reponse


@pytest.mark.parametrize("phrase", ["mon bébé ne respire plus", "quelqu'un se noie", "ça sent le gaz chez moi",
                                    "on est coincés sous les décombres"])
def test_une_vie_menacee_passe_avant_tout_pour_tous_les_comptes(demo, db, phrase):
    for compte in ("pcf.elkseur", "apc.elkseur", "admin@test.dz"):
        r = demander(db, compte, phrase)
        assert r is not None and "tel:14" in _appels(r), (compte, phrase)


@pytest.mark.parametrize("phrase", [
    "que dit la loi sur les inondations ?", "Quelles sont les priorités des secours ?", "bonjour", "qui est le maire ?",
    "mon compte est bloqué", "mon signalement a été rejeté", "je peux refuser de viser le plan d'une commune ?",
    "le maire signe tout seul ?", "l'eau potable et l'électricité, ça fait partie des priorités des secours ?",
    "un logiciel décide qui a droit à l'aide, c'est permis ?", "من يدير عمليات النجدة في الولاية ومن أين يعمل؟",
    "wach y9oul el 9anoun 3la fayadanat ?",
])
def test_pas_d_alarme_pour_une_question_ordinaire(phrase):
    d = detecter(phrase)
    assert d is None or d.questions_de_textes(), phrase
    assert d is None or not pour_tout_compte(d), phrase


def test_question_vague_d_un_citoyen(demo, db):
    for phrase in ("je fais quoi ?", "واش ندير؟", "kayen mochkil"):
        assert "tel:14" in _appels(demander(db, CIT, phrase)), phrase
    d = detecter("je fais quoi ?")
    assert not pour_tout_compte(d)  # un compte professionnel qui dit « je fais quoi ? » garde son chemin


def test_un_refus_de_la_base_rappelle_les_numeros_au_citoyen_seulement(demo, db):
    refus = demander(db, CIT, "numéro du PCF du module 6").reponse
    assert refus.startswith("Pas accessible avec ce compte.") and "14 ou 10 21" in refus
    assert "14 ou 10 21" not in demander(db, "admin@test.dz", "plans en cours").reponse


def test_afficher_a_nouveau_garde_le_danger(demo, db):
    from app.modules.assistant_ia.base import repondre_depuis_base
    from app.modules.assistant_ia.schemas import DemandeAssistantIn
    from tests.test_suite6_recherche import _user

    r = demander(db, CIT, "ça sent le gaz chez moi")
    rejoue = repondre_depuis_base(db, _user(db, CIT), DemandeAssistantIn(question="x", reafficher=r.message_id))
    assert "tel:3303" in _appels(rejoue) and "Sortez d'abord" in rejoue.reponse


class _Reponse:
    status_code = 200
    text = ""

    def __init__(self, texte: str):
        self.texte = texte

    def json(self):
        return {"reponse": self.texte, "sources": [], "passages": []}

    def iter_lines(self):
        yield f"data: {json.dumps({'type': 'done', 'reponse': self.texte, 'sources': []})}"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _service_ia(monkeypatch, texte: str | None):
    """Service d'IA simulé : `texte` = sa réponse, None = éteint."""
    from app.modules.assistant_ia import service

    class Client:
        def __init__(self, *args, **kwargs):
            if texte is None:
                raise service.httpx.ConnectError("éteint")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            return _Reponse(texte)

        def stream(self, *args, **kwargs):
            return _Reponse(texte)

    monkeypatch.setattr(service.httpx, "Client", Client)


def test_toute_reponse_de_l_ia_a_un_citoyen_finit_par_les_numeros(client, demo, monkeypatch):
    refus = "Désolé, aucun élément des documents ne permet de répondre à cette question."
    question = {"question": "que prévoit la loi pour les communes voisines d'une autre wilaya ?"}
    cit, pro = demo(CIT), demo("pcf.elkseur")
    _service_ia(monkeypatch, refus)
    for chemin in ("/api/assistant/ask", "/api/assistant/ask/stream"):
        assert "14 ou 10 21" in client.post(chemin, headers=auth(cit), json=question).text, chemin
        assert "14 ou 10 21" not in client.post(chemin, headers=auth(pro), json=question).text, chemin


def test_en_panne_l_ecran_donne_aussi_les_numeros():
    textes = (FRONT / "application" / "i18n" / "index.ts").read_text(encoding="utf-8")
    pannes = re.findall(r'"assistant.error":\s*"([^"]+)"', textes)
    assert len(pannes) == 2 and all(re.search(r"\b14\b.*\b(10 21|1021)\b", p) for p in pannes)


def test_consignes_mot_pour_mot_celles_de_la_page_consignes():
    page = (FRONT / "data" / "mock" / "consigne.ts").read_text(encoding="utf-8")
    arabe = (FRONT / "application" / "i18n" / "content.ts").read_text(encoding="utf-8")
    for cle, ((titre, titre_ar), lignes) in urgences.CONSIGNES.items():
        for fr, ar in lignes:
            assert f'"{fr}"' in page, (cle, fr)
            assert f'"{fr}": "{ar}"' in arabe, (cle, fr)
        if cle != "electricite":
            assert f'"{titre}"' in page and f'"{titre}": "{titre_ar}"' in arabe, cle


def test_mots_bien_formes_et_reponse_immediate():
    familles = urgences.lexique()["familles"]
    assert len({f.cle for f in familles}) == len(familles)
    for f in familles:
        assert all(forme and all(forme) for groupe in (f.fr, f.ar, f.dz) for forme in groupe), f.cle
        assert set(f.consignes) <= set(urgences.CONSIGNES), f.cle
    debut = time.perf_counter()
    for _ in range(20):
        detecter("bonjour je voudrais savoir comment la commune prépare le plan et qui dirige les opérations cette année")
    assert (time.perf_counter() - debut) / 20 < 0.25
