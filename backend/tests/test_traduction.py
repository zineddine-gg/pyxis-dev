"""Traduction locale français / arabe / kabyle avec un moteur simulé (aucun modèle ni Internet nécessaire)."""

import importlib.util
import logging

import pytest

from app.modules.traduction import service as traduction
from tests.conftest import auth, register

# Suite 4 (CI) : `traduction.etat()` vérifie d'abord que ctranslate2 et tokenizers sont installés. Sans eux (poste de
# développement sans traduction), le test qui en dépend est sauté au lieu d'échouer ; la CI les installe.
avec_bibliotheques = pytest.mark.skipif(
    importlib.util.find_spec("ctranslate2") is None or importlib.util.find_spec("tokenizers") is None,
    reason="bibliothèques ctranslate2 et tokenizers non installées",
)


class _MoteurSimule:
    """Imite NLLB : un jeton par mot ; la « traduction » recopie les mots en majuscules après le code cible."""

    def __init__(self):
        self.sources = []
        self.prefixes = []

    def jetons(self, texte):
        return texte.split()

    def traduire(self, sources, prefixes):
        self.sources += sources
        self.prefixes += prefixes
        return [[p[0], *(j.upper() for j in s[1:-1])] for s, p in zip(sources, prefixes)]

    def texte(self, jetons):
        return " ".join(jetons)


@pytest.fixture
def moteur(monkeypatch):
    m = _MoteurSimule()
    traduction.vider_caches()
    monkeypatch.setattr(traduction, "_moteur", lambda: m)
    yield m
    traduction.vider_caches()


def _traduire(client, token, **json):
    return client.post("/api/traduction", headers=auth(token), json=json)


def test_translation_follows_the_nllb_recipe_and_keeps_lines(client, moteur):
    token = register(client, "citoyen@test.dz")  # tout compte connecté, citoyen compris
    res = _traduire(client, token, texte="Le feu avance. Évacuez le village !\n\nRestez calmes.", source="fr", cible="ar")
    assert res.status_code == 200, res.text
    assert res.json() == {"texte": "LE FEU AVANCE. ÉVACUEZ LE VILLAGE !\n\nRESTEZ CALMES.", "source": "fr", "cible": "ar"}
    # Une phrase par morceau : [code source] + jetons + </s>, préfixe [code cible].
    assert moteur.sources == [
        ["fra_Latn", "Le", "feu", "avance.", "</s>"],
        ["fra_Latn", "Évacuez", "le", "village", "!", "</s>"],
        ["fra_Latn", "Restez", "calmes.", "</s>"],
    ]
    assert moteur.prefixes == [["arb_Arab"]] * 3
    # Kabyle demandé explicitement.
    assert _traduire(client, token, texte="Azul", source="kab", cible="fr").json()["source"] == "kab"
    assert moteur.sources[-1][0] == "kab_Latn" and moteur.prefixes[-1] == ["fra_Latn"]
    # Même texte, mêmes langues : traduit une seule fois (cache en mémoire).
    avant = len(moteur.sources)
    _traduire(client, token, texte="Azul", source="kab", cible="fr")
    assert len(moteur.sources) == avant


def test_automatic_language_detection(client, moteur):
    assert traduction.detecter_langue("الحماية المدنية تطلب الإخلاء") == "ar"
    assert traduction.detecter_langue("Times tella deg taddart") == "kab"
    assert traduction.detecter_langue("Lḥerq yewwet lɣaba") == "kab"
    assert traduction.detecter_langue("Azul") == "kab"
    assert traduction.detecter_langue("Le feu de forêt menace les habitations.") == "fr"
    assert traduction.detecter_langue("Rapport PCO 12 : RAS") == "fr"
    assert traduction.detecter_langue("The forest fire is near the houses, we need help.") == "en"
    assert traduction.detecter_langue("Le feu est dans la forêt de Tizi") == "fr"
    token = register(client, "c2@test.dz")
    res = _traduire(client, token, texte="Ass-a, times tella deg taddart.", cible="ar")
    assert res.status_code == 200 and res.json()["source"] == "kab"
    assert moteur.sources[-1][0] == "kab_Latn" and moteur.prefixes[-1] == ["arb_Arab"]


def test_kabyle_written_with_greek_letters(client, moteur):
    """Le kabyle s'écrit souvent avec ε et γ grecs (plus faciles à taper) à la place de ɛ et ɣ : il est reconnu, et
    une traduction vers le kabyle (NLLB en produit aussi) revient à l'écriture latine usuelle, comme la dictée."""
    assert traduction.detecter_langue("tεedda tγuri") == "kab"
    assert traduction._traduire_morceaux(moteur, ["ur tεeddi aγrum"], "fr", "kab") == ["UR TƐEDDI AƔRUM"]
    # Vers une autre langue, la sortie n'est pas retouchée.
    assert traduction._traduire_morceaux(moteur, ["ε γ"], "kab", "fr") == ["Ε Γ"]


def test_same_language_returns_the_text_without_engine(client, monkeypatch):
    def interdit():
        raise AssertionError("le moteur ne doit pas servir")

    monkeypatch.setattr(traduction, "_moteur", interdit)
    token = register(client, "c3@test.dz")
    res = _traduire(client, token, texte="  Restez chez vous.  ", cible="fr")
    assert res.status_code == 200 and res.json() == {"texte": "Restez chez vous.", "source": "fr", "cible": "fr"}
    assert _traduire(client, token, texte="ابقوا في منازلكم", source="ar", cible="ar").json()["texte"] == "ابقوا في منازلكم"


def test_long_sentences_are_cut_into_chunks_of_at_most_200_tokens(moteur):
    phrase = ", ".join(" ".join(f"m{i}_{j}" for j in range(60)) for i in range(5)) + "."  # 300 mots, une seule phrase
    sans_virgule = " ".join(f"x{i}" for i in range(450))
    resultat = traduction.traduire(f"{phrase}\n{sans_virgule}", "fr", "kab")
    assert all(len(s) - 2 <= traduction.JETONS_MAX for s in moteur.sources)
    assert len(moteur.sources) >= 2 + 3
    # Rien n'est perdu : tous les mots se retrouvent dans la traduction, dans l'ordre, ligne par ligne.
    lignes = resultat["texte"].split("\n")
    assert lignes[0].split() == phrase.upper().split() and lignes[1].split() == sans_virgule.upper().split()


def test_validation_and_access(client, moteur):
    token = register(client, "c4@test.dz")
    assert _traduire(client, token, texte="", cible="ar").status_code == 422
    assert _traduire(client, token, texte="   ", cible="ar").status_code == 422
    trop = _traduire(client, token, texte="a" * 4001, cible="ar")
    assert trop.status_code == 422
    assert _traduire(client, token, texte="a" * 4000, source="fr", cible="ar").status_code == 200
    assert _traduire(client, token, texte="Bonjour", cible="de").status_code == 422
    assert _traduire(client, token, texte="Bonjour", source="fr", cible="en").status_code == 200
    assert _traduire(client, token, texte="Bonjour", source="es", cible="ar").status_code == 422
    # Sans connexion : refusé.
    assert client.post("/api/traduction", json={"texte": "Bonjour", "cible": "ar"}).status_code == 401
    assert client.get("/api/traduction/etat").status_code == 401


def test_unavailable_without_model(client, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "traduction_modele_dir", str(tmp_path / "absent"))
    traduction.vider_caches()
    token = register(client, "c5@test.dz")
    etat = client.get("/api/traduction/etat", headers=auth(token)).json()
    assert etat["disponible"] is False and "indisponible" in etat["message"] and etat["langues"] == ["fr", "ar", "kab", "en"]
    res = _traduire(client, token, texte="Le feu avance.", source="fr", cible="ar")
    assert res.status_code == 503 and "indisponible" in res.json()["detail"]
    # Même langue : pas besoin du modèle.
    assert _traduire(client, token, texte="Le feu avance.", source="fr", cible="fr").status_code == 200
    traduction.vider_caches()


def test_engine_failure_is_503_and_nothing_is_logged(client, moteur, caplog):
    token = register(client, "c6@test.dz")
    secret = "Le blessé s'appelle Monsieur Untel"
    with caplog.at_level(logging.INFO, logger="cadm.traduction"):
        assert _traduire(client, token, texte=secret, source="fr", cible="ar").status_code == 200
        moteur.traduire = lambda *a: (_ for _ in ()).throw(RuntimeError("panne"))
        res = _traduire(client, token, texte=secret + " bis", source="fr", cible="kab")
    assert res.status_code == 503 and "indisponible" in res.json()["detail"]
    journal = caplog.text
    assert "fr → ar" in journal and "Untel" not in journal and "UNTEL" not in journal


@avec_bibliotheques
def test_model_folder_is_detected(tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "traduction_modele_dir", str(tmp_path))
    assert traduction.etat()[0] is False
    (tmp_path / "model.bin").write_bytes(b"0")
    (tmp_path / "tokenizer.json").write_text("{}", encoding="utf-8")
    assert traduction.etat() == (True, "Traduction disponible (modèle local, sans Internet).")



def test_real_model_keeps_the_end_of_a_safety_instruction():
    """Avec le vrai modèle NLLB (s'il est installé) : la consigne après la virgule n'est pas perdue, et le kabyle se
    traduit."""
    if not traduction.etat()[0]:
        pytest.skip("modèle de traduction non installé")
    traduction.vider_caches()
    try:
        arabe = traduction.traduire("Un feu de forêt menace les maisons près d'El Kseur, évacuez immédiatement.", "fr", "ar")
        assert arabe["texte"] and "فور" in arabe["texte"]
        francais = traduction.traduire("Llan sin yemjerḥen deg uxxam", "auto", "fr")
        assert francais["source"] == "kab" and "blessés" in francais["texte"]
    finally:
        traduction.vider_caches()
