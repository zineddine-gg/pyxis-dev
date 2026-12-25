"""Textes de l'assistant : lois, guide et consignes (25/12). Sans Ollama : un faux sens, fait des mots du texte."""
import hashlib
import re
import time
from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import TEXTES_BUDGET, TEXTES_DIR
from app.llm import client, generator
from app.rag import mots, store, textes_cadm
from app.rag.textes_cadm import Index, Vecteurs, avec_compte, charger, limiter, reunir
from app.schemas.scenario import DemandeQuestion


def faux_sens(texte: str) -> list[float]:
    v = np.zeros(1024)
    for mot in mots.mots_ar(texte) + mots.mots_fr(texte):
        v[int(hashlib.sha1(mot.encode()).hexdigest(), 16) % 1024] += 1
    return v.tolist()


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(textes_cadm, "embed_many", lambda textes: [faux_sens(t) for t in textes])
        yield Index(TEXTES_DIR, Vecteurs(tmp_path_factory.mktemp("index") / "v.npz"))


@pytest.fixture
def pret(index, monkeypatch):
    monkeypatch.setattr(textes_cadm, "embed", faux_sens)
    monkeypatch.setattr(textes_cadm, "_index", index)
    monkeypatch.setattr(generator, "a_des_depots", lambda session, role: False)
    monkeypatch.setattr(generator, "_retrieve", lambda *a, **k: pytest.fail("ancienne recherche"))
    return index


def etiquettes(index, question, role=None, module=None, representant=False, sens=None):
    trouves = index.chercher(question, 8, role, module, representant, faux_sens(question) if sens is None else sens)
    return [t["etiquette"] for t in trouves]


# --- Les textes ---------------------------------------------------------------------------------------------------
def test_les_textes_sont_complets_dans_les_deux_langues():
    textes = charger(TEXTES_DIR)
    par = {l: {t.etiquette for t in ts} for l, ts in textes.items()}
    lois = [e for e in par["fr"] if e.startswith("Loi 24-04")]
    decret = [e for e in par["fr"] if e.startswith("Décret 19-59")]
    assert len(lois) == 92 and len(decret) == 51
    # Mêmes articles et mêmes étapes en arabe ; seule la loi 25-11 n'a pas encore son texte arabe.
    assert {e for e in par["fr"] - par["ar"]} == {e for e in par["fr"] if e.startswith("Loi 25-11")}
    assert par["ar"] <= par["fr"]


def test_chaque_module_a_ses_trois_fiches():
    par = {t.etiquette for t in charger(TEXTES_DIR)["fr"]}
    for n in range(1, 14):
        for compte in ("Agent", "PCO", "PCF"):
            assert f"Guide CADM, module {n}, {compte}, mission" in par


# --- La recherche -------------------------------------------------------------------------------------------------
def test_un_article_demande_par_son_numero_passe_devant_et_est_entier(index):
    premier = index.chercher("Que dit l'article 43 du décret 19-59 ?", 8, "wali", None, False, faux_sens("article 43"))[0]
    assert premier["etiquette"] == "Décret 19-59, art. 43"
    assert "hébergement provisoire" in premier["content"] and premier["nom"] == "Décret 19-59"
    assert etiquettes(index, "ماذا تقول المادة 43 من المرسوم 19-59 ؟")[0] == "Décret 19-59, art. 43"


def test_une_question_en_arabe_lit_les_textes_arabes(index):
    question = "من يطلق مخطط تنظيم النجدة البلدي ؟"
    trouves = index.chercher(question, 8, "citoyen", None, False, faux_sens(question))
    assert trouves and all(t["source"].endswith("_ar.txt") for t in trouves)
    assert all(re.search("[\u0600-\u06ff]", t["nom"]) for t in trouves)


NEUTRE = np.zeros(1024)  # seuls les mots et le compte départagent les textes


def test_le_module_du_compte_passe_avant_les_autres(index):
    question = "Comment j'envoie mes agents ?"
    for module in (5, 9):
        guide = [e for e in etiquettes(index, question, "responsable_module", module, sens=NEUTRE) if "module" in e]
        assert guide and guide[0].startswith(f"Guide CADM, module {module}, PCO")


def test_chaque_autorite_lit_sa_propre_fiche(index):
    question = "Que puis-je faire quand une alerte arrive ?"
    for role, nom in (("president_apc", "Président de l'APC"), ("wali", "Wali"), ("secretaire_general", "Secrétaire général")):
        guide = [e for e in etiquettes(index, question, role, sens=NEUTRE) if e.startswith("Guide CADM")]
        assert guide and nom in guide[0], (role, guide)
    guide = etiquettes(index, question, "directeur_module", 1, representant=True, sens=NEUTRE)
    assert any("Représentant de l'autorité" in e for e in guide)
    assert not any("Représentant de l'autorité" in e for e in etiquettes(index, question, "directeur_module", 1, sens=NEUTRE))


def test_un_compte_sans_fiche_ou_inconnu_est_accepte(index):
    for role in ("admin", "veille", "sans_role", None, "autre"):
        assert etiquettes(index, "Quels sont les numéros d'urgence ?", role)


def test_la_limite_de_texte_et_le_nombre_sont_tenus(index):
    for question in ("Quelles sont les sanctions prévues par la loi ?", "ما هي العقوبات ؟", "plan ORSEC", "module 7"):
        trouves = index.chercher(question, 8, "wali", None, False, faux_sens(question))
        assert len(trouves) <= 8 and sum(len(t["content"]) for t in trouves) <= TEXTES_BUDGET
        assert len({(t["source"], t["chunk_index"]) for t in trouves}) == len(trouves)


# --- Les vecteurs gardés ------------------------------------------------------------------------------------------
def test_un_texte_trop_long_garde_les_etapes_qui_repondent(index):
    """Le maire a neuf étapes pendant le plan : trop pour un seul texte. Les dernières ne sont pas perdues."""
    for question, etape in (
        ("Comment lever l'évacuation ?", "Lever l'évacuation : "),
        ("Comment informer le wali avec un point de situation ?", "Informer le wali : "),
        ("Comment informer la population avec un communiqué ?", "Informer la population : "),
    ):
        trouves = index.chercher(question, 8, "president_apc", None, False, faux_sens(question))
        [plan] = [x["content"] for x in trouves if x["etiquette"] == "Guide CADM, Président de l'APC, Pendant le plan ORSEC"]
        assert etape in plan and len(plan) <= textes_cadm.MAX_TEXTE
        assert all(ligne.startswith("[Guide CADM") for ligne in plan.split("\n"))  # étapes entières
        # Dans l'ordre du guide.
        [entier] = [x for x in index.langues["fr"].textes if x.etiquette == "Guide CADM, Président de l'APC, Pendant le plan ORSEC"]
        rangs = [next(i for i, x in enumerate(entier.lignes) if ligne.endswith(x)) for ligne in plan.split("\n")]
        assert rangs == sorted(rangs) and len(rangs) < len(entier.lignes)


def test_les_vecteurs_sont_calcules_une_seule_fois(tmp_path, monkeypatch):
    calcules = []
    monkeypatch.setattr(textes_cadm, "embed_many", lambda ts: calcules.extend(ts) or [faux_sens(t) for t in ts])
    fichier = tmp_path / "dossier" / "v.npz"
    v = Vecteurs(fichier)
    v.lire(["un", "deux", "un"])
    v.garder(["un", "deux"])
    assert calcules == ["un", "deux"] and fichier.exists()
    v = Vecteurs(fichier)
    v.lire(["deux", "trois"])
    assert calcules == ["un", "deux", "trois"]  # seul le texte nouveau
    v.garder(["deux", "trois"])
    assert len(Vecteurs(fichier).connus) == 2  # « un » n'existe plus dans les textes
    monkeypatch.setattr(textes_cadm, "EMBED_MODEL", "autre-modele")
    Vecteurs(fichier).lire(["deux"])
    assert calcules[-1] == "deux"  # autre modèle : tout est refait


def test_un_fichier_de_vecteurs_abime_est_recalcule(tmp_path, monkeypatch):
    monkeypatch.setattr(textes_cadm, "embed_many", lambda ts: [faux_sens(t) for t in ts])
    fichier = tmp_path / "v.npz"
    fichier.write_bytes(b"coupe au milieu")
    assert Vecteurs(fichier).lire(["un"]).shape == (1, 1024)


def test_ollama_absent_au_lancement_puis_present(tmp_path, monkeypatch):
    essais = []

    def embed_many(textes):
        essais.append(1)
        if len(essais) < 3:
            raise ConnectionError("Ollama pas encore lancé")
        return [faux_sens(t) for t in textes]

    monkeypatch.setattr(textes_cadm, "_index", None)
    monkeypatch.setattr(textes_cadm, "INDEX_DIR", tmp_path)
    monkeypatch.setattr(textes_cadm, "embed_many", embed_many)
    assert textes_cadm.etat() == "en préparation"
    assert textes_cadm.chercher("Qui déclenche le plan ?", 8) is None  # l'ancienne recherche prend le relais
    fil = textes_cadm.demarrer(attente=0.01)
    fil.join(timeout=60)
    assert textes_cadm.etat() == "prêt"
    monkeypatch.setattr(textes_cadm, "TEXTES_RECHERCHE", False)
    assert textes_cadm.etat() == "coupé" and textes_cadm.demarrer() is None
    assert textes_cadm.chercher("Qui déclenche le plan ?", 8) is None


# --- Les documents déposés ----------------------------------------------------------------------------------------
def _depot(n, distance, taille=100):
    return {"source": "note.pdf", "chunk_index": n, "section": None, "content": "d" * taille, "distance": distance}


def _texte(n, taille=1000):
    return {"source": "Loi_24-04.txt", "chunk_index": n, "section": None, "content": "t" * taille, "distance": 0.3}


def test_un_document_depose_qui_repond_passe_devant():
    reunis = reunir([_texte(i) for i in range(8)], [_depot(0, 0.3), _depot(1, 0.9)], 8)
    assert [r["source"] for r in reunis][:2] == ["note.pdf", "Loi_24-04.txt"]
    assert sum(r["source"] == "note.pdf" for r in reunis) == 1  # l'autre n'a pas de rapport
    assert sum(len(r["content"]) for r in reunis) <= TEXTES_BUDGET


def test_un_document_depose_peu_proche_vient_en_dernier():
    reunis = reunir([_texte(i) for i in range(8)], [_depot(0, 0.9), _depot(1, 0.95)], 8)
    assert [i for i, r in enumerate(reunis) if r["source"] == "note.pdf"] == [len(reunis) - 1]
    assert len(reunis) > 1 and sum(len(r["content"]) for r in reunis) <= TEXTES_BUDGET


def test_la_limite_garde_au_moins_un_texte():
    assert len(limiter([_texte(0, TEXTES_BUDGET * 2), _texte(1)])) == 1
    assert limiter([]) == []


def _session(resultat=None, erreur=None):
    annule = []

    def execute(_requete):
        if erreur:
            raise erreur
        return resultat

    return SimpleNamespace(execute=execute, rollback=lambda: annule.append(1), annule=annule)


def test_la_recherche_dans_les_depots_ne_lit_que_les_depots(monkeypatch):
    requetes = []
    monkeypatch.setattr(store, "embed", lambda texte: [0.0] * 8)
    session = SimpleNamespace(execute=lambda requete: requetes.append(str(requete)) or [])
    store.search(session, "note de service", owner_role="wali", depots_seuls=True)
    assert len(requetes) == 3 and all("origin = " in r and "owner_role = " in r for r in requetes)
    requetes.clear()
    store.search(session, "note de service", owner_role="wali")
    avec = [r.count("origin = ") for r in requetes]
    requetes.clear()
    store.search(session, "note de service", owner_role="wali", depots_seuls=True)
    assert [r.count("origin = ") for r in requetes] == [n + 1 for n in avec]


def test_base_arretee_l_assistant_repond_quand_meme(pret, monkeypatch):
    session = _session(erreur=OperationalError("SELECT", {}, Exception("base arrêtée")))
    monkeypatch.setattr(generator, "a_des_depots", store.a_des_depots)
    demande = DemandeQuestion(question="Qui déclenche le plan communal ?", owner_role="president_apc")
    assert generator._rechercher(session, demande, demande.question)
    assert session.annule


def test_sans_document_coche_la_base_n_est_pas_lue(pret, monkeypatch):
    monkeypatch.setattr(generator, "a_des_depots", lambda *a: pytest.fail("base lue"))
    demande = DemandeQuestion(question="Qui déclenche le plan communal ?", owner_role="wali", sources=[])
    assert generator._rechercher(None, demande, demande.question)


# --- Dans l'assistant ---------------------------------------------------------------------------------------------
def _repondre(monkeypatch, texte="Le président de l'APC déclenche le plan communal."):
    prompts = []
    monkeypatch.setattr(generator, "generate", lambda prompt, **k: prompts.append((prompt, k)) or texte)
    monkeypatch.setattr(generator, "generate_stream", lambda prompt, **k: prompts.append((prompt, k)) or iter([texte]))
    return prompts


def test_la_question_dit_qui_la_pose_et_les_sources_sont_lisibles(pret, monkeypatch):
    prompts = _repondre(monkeypatch)
    demande = DemandeQuestion(question="Qui déclenche le plan communal ?", owner_role="responsable_module", module=5)
    entier = generator.repondre_question(None, demande)
    fin = [e for e in generator.repondre_question_stream(None, demande) if e["type"] == "done"][0]
    assert prompts[0] == prompts[1]  # même question, mêmes textes, avec ou sans l'affichage au fur et à mesure
    assert "Qui déclenche le plan communal ?\n(Question posée par : PCO du module 5)" in prompts[0][0]
    assert entier.sources == fin["sources"] and "Décret 19-59" in entier.sources
    assert not [s for s in entier.sources if "§" in s or ".txt" in s]
    assert entier.passages[0].texte.startswith("[")


def test_index_pas_pret_ancienne_recherche(monkeypatch):
    monkeypatch.setattr(textes_cadm, "_index", None)
    vus = []
    extrait = {"source": "loi.txt", "chunk_index": 3, "section": None, "content": "Le plan communal.", "distance": 0.2}
    monkeypatch.setattr(generator, "_retrieve", lambda *a, **k: vus.append(k) or [extrait])
    _repondre(monkeypatch)
    reponse = generator.repondre_question(None, DemandeQuestion(question="Qui déclenche ?", owner_role="wali"))
    assert vus == [{"sources": None, "allow_empty": True, "owner_role": "wali"}]
    assert reponse.sources == ["loi.txt §3"]


def test_question_de_suivi_deux_recherches_dans_la_limite(pret, monkeypatch):
    monkeypatch.setattr(generator, "_reformuler", lambda question, history: "Qui approuve le plan de wilaya ?")
    demande = DemandeQuestion(question="Et la wilaya ?", owner_role="wali")
    extraits = generator._extraits(None, demande, [{"role": "user", "content": "Qui approuve le plan communal ?"}])
    assert 1 <= len(extraits) <= 8 and sum(len(e["content"]) for e in extraits) <= TEXTES_BUDGET


@pytest.mark.parametrize("role, module, representant, attendu", [
    ("citoyen", None, False, "Citoyen"),
    ("president_apc", None, False, "Président de l'APC (maire)"),
    ("agent_module", 12, False, "Agent du module 12"),
    ("directeur_module", 1, True, "Représentant de l'autorité"),
])
def test_qui_pose_la_question(role, module, representant, attendu):
    assert avec_compte("Que faire ?", role, module, representant) == f"Que faire ?\n(Question posée par : {attendu})"
    assert "صاحب السؤال" in avec_compte("ماذا أفعل ؟", role, module, representant)


def test_un_compte_sans_titre_n_ajoute_rien():
    for role, module in (("admin", None), (None, None), ("agent_module", None)):
        assert avec_compte("Que faire ?", role, module) == "Que faire ?"


@pytest.mark.parametrize("reponse, refus", [
    ("لا يمكنك رفع المخطط: الوالي وحده يرفع مخطط الولاية.", False),
    ("لا يمكن تقديم المخطط دون محضر اللجنة.", False),
    ("لا يمكن الإجابة على هذا السؤال.", True),
    ("لا يمكنني الإجابة.", True),
    ("REFUS", True),
    ("رفض", True),
])
def test_une_vraie_reponse_en_arabe_n_est_plus_effacee(reponse, refus):
    fini = generator._finaliser_reponse(reponse, [_texte(0)], [], "هل يمكنني رفع المخطط ؟")
    assert (fini.reponse == generator.MESSAGE_REFUS_DOCUMENTS_AR) is refus
    assert refus or fini.reponse == reponse


def test_la_meme_fenetre_pour_toutes_les_fonctions(monkeypatch):
    """Sinon Ollama recharge le modèle (plusieurs secondes) à chaque passage d'une fonction à l'autre."""
    vues = []

    class Faux:
        def generate(self, options=None, stream=False, **k):
            vues.append(options["num_ctx"])
            return iter([{"response": "a"}]) if stream else {"response": "a"}

        def chat(self, options=None, stream=False, **k):
            vues.append(options["num_ctx"])
            return iter([{"message": {"content": "a"}}]) if stream else {"message": {"content": "a"}}

    monkeypatch.setattr(client, "_client", Faux())
    monkeypatch.setattr(client, "LLM_NUM_CTX", 8192)
    client.generate("x", num_ctx=3072)
    client.chat([{"role": "user", "content": "x"}])
    list(client.generate_stream("x"))
    list(client.chat_stream([{"role": "user", "content": "x"}]))
    client.generate("x", num_ctx=16384)
    assert vues == [8192, 8192, 8192, 8192, 16384]


def test_la_recherche_est_rapide(index):
    question = "Comment demander un renfort à un autre module ?"
    vecteur = faux_sens(question)
    debut = time.perf_counter()
    for _ in range(5):
        index.chercher(question, 8, "responsable_module", 5, False, vecteur)
    assert (time.perf_counter() - debut) / 5 < 0.5
