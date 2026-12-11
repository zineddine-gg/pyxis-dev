"""Dictée en kabyle : modèle NVIDIA Conformer-Transducer (ONNX) simulé, décodage RNN-T glouton sur un faux
encodeur / décodeur-joint, mels numpy, découpage, 503 sans modèle, et essai réel si le modèle est installé."""

import logging
from pathlib import Path

import pytest

from app.modules.dictee import kabyle
from app.modules.dictee import service as dictee
from tests.conftest import auth
from tests.test_dictee_metrics import _envoyer, _wav

np = pytest.importorskip("numpy")

# Petit vocabulaire SentencePiece de test (« ▁ » = début de mot) ; le blanc du transducteur est le dernier.
JETONS = {0: "<unk>", 1: "▁a", 2: "z", 3: "ul", 4: "▁", 5: "a", 6: "γ", 7: "e", 8: "<blk>"}
BLANC = 8


class _FauxEncodeur:
    """Remplace la session encoder.onnx : 512 canaux, T/4 trames ; le canal 0 porte le numéro de la trame."""

    def __init__(self):
        self.entrees = []

    def run(self, sorties, entrees):
        assert sorties == ["outputs", "encoded_lengths"]
        self.entrees.append(entrees)
        n = max(1, int(entrees["length"][0]) // 4)
        sortie = np.zeros((1, 512, n), dtype=np.float32)
        sortie[0, 0] = np.arange(n)
        return sortie, np.array([n], dtype=np.int64)


class _FauxDecodeurJoint:
    """Remplace la session decoder_joint.onnx comme un vrai transducteur : l'état du décodeur (h) compte les jetons
    déjà acceptés ; à la trame f, le joint propose le jeton suivant du plan s'il est prévu à cette trame, sinon le
    blanc. Le plan est une liste de (trame, jeton) dans l'ordre d'émission."""

    def __init__(self, plan):
        self.plan = plan
        self.appels = []

    def run(self, sorties, entrees):
        assert sorties == ["outputs", "prednet_lengths", "output_states_1", "output_states_2"]
        trames = entrees["encoder_outputs"][0, 0].astype(int).tolist()
        h, c = entrees["input_states_1"], entrees["input_states_2"]
        compte = int(h.flat[0])
        self.appels.append((trames, int(entrees["targets"][0, 0]), compte))
        logits = np.full((1, len(trames), 1, len(JETONS)), -5.0, dtype=np.float32)
        for j, f in enumerate(trames):
            suivant = self.plan[compte] if compte < len(self.plan) else None
            logits[0, j, 0, suivant[1] if suivant and suivant[0] == f else BLANC] = 3.0
        return logits, np.array([1], dtype=np.int32), h + 1, c


def _moteur_simule(plan) -> kabyle.MoteurKabyle:
    """Moteur sans fichier : faux encodeur et faux décodeur/joint, mêmes attributs qu'un moteur chargé."""
    moteur = object.__new__(kabyle.MoteurKabyle)
    moteur.encodeur = _FauxEncodeur()
    moteur.decodeur = _FauxDecodeurJoint(plan)
    moteur.jetons = dict(JETONS)
    moteur.blanc = BLANC
    moteur.forme_etat = (1, 1, 4)
    moteur.type_cible = np.int32
    moteur.type_longueur = np.int32
    return moteur


def test_kabyle_uses_the_dictation_threads(tmp_path, monkeypatch):
    """Sprint 6 (EQ02-325) : DICTEE_THREADS vaut aussi pour le kabyle (fils d'onnxruntime, encodeur et décodeur) ;
    0 laisse le choix à onnxruntime."""
    import sys
    from types import SimpleNamespace

    from app.core.config import get_settings

    fils = []

    class _Options:
        intra_op_num_threads = 0  # 0 : choix d'onnxruntime
        graph_optimization_level = None

    class _Session:
        def __init__(self, chemin, options, providers):
            fils.append((Path(chemin).name, options.intra_op_num_threads))

        def get_inputs(self):
            return [
                SimpleNamespace(name="input_states_1", shape=[1, 1, 640], type="tensor(float)"),
                SimpleNamespace(name="targets", shape=[1, 1], type="tensor(int32)"),
                SimpleNamespace(name="target_length", shape=[1], type="tensor(int32)"),
            ]

    faux = SimpleNamespace(
        SessionOptions=_Options, GraphOptimizationLevel=SimpleNamespace(ORT_ENABLE_ALL=99), InferenceSession=_Session
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", faux)
    (tmp_path / "tokens.txt").write_text("▁a 0\n<blk> 1\n", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "dictee_threads", 3)
    assert kabyle.MoteurKabyle(tmp_path).blanc == 1
    monkeypatch.setattr(get_settings(), "dictee_threads", 0)
    kabyle.MoteurKabyle(tmp_path)
    assert fils == [("encoder.onnx", 3), ("decoder_joint.onnx", 3), ("encoder.onnx", 0), ("decoder_joint.onnx", 0)]


def _encodage(n: int):
    e = np.zeros((512, n), dtype=np.float32)
    e[0] = np.arange(n)
    return e


def test_rnnt_greedy_decoding():
    # Trame 0 : « ▁a » puis « z » ; trame 3 : « ul » ; trame 20 (hors de la première fenêtre de 16) : « ▁ », « a », « γ ».
    plan = [(0, 1), (0, 2), (3, 3), (20, 4), (20, 5), (20, 6)]
    moteur = _moteur_simule(plan)
    ids = moteur.decoder_glouton(_encodage(40))
    assert ids == [1, 2, 3, 4, 5, 6]
    assert kabyle.normaliser_texte(moteur.texte(ids)) == "azul aɣ"
    # Le décodeur reçoit toujours le dernier jeton émis (le blanc au départ) ; son état ne change que sur un jeton.
    cibles = [cible for _, cible, _ in moteur.decodeur.appels]
    assert cibles[0] == BLANC and cibles[1:4] == [1, 2, 2]
    # Sans jeton à émettre, le joint est évalué sur des fenêtres de 16 trames : peu d'appels pour 40 trames.
    assert len(moteur.decodeur.appels) < 20
    # Rien à dire : aucun jeton.
    assert _moteur_simule([]).decoder_glouton(_encodage(40)) == []


def test_at_most_30_tokens_per_frame():
    """Comme NeMo (max_symbols = 30) : au-delà de 30 jetons sur une même trame, on passe à la trame suivante."""
    moteur = _moteur_simule([(2, 7)] * 35)
    assert moteur.decoder_glouton(_encodage(10)) == [7] * kabyle.MAX_SYMBOLES


def test_special_tokens_are_not_copied():
    assert _moteur_simule([]).texte([0, 1, 8, 2, 3]) == " azul"


def test_mels_shape_and_normalisation():
    rng = np.random.default_rng(0)
    x = (np.sin(np.arange(16000) / 7) * 0.3 + rng.normal(0, 0.05, 16000)).astype(np.float32)
    m = kabyle.mels(x)
    # 80 bandes, une trame valide toutes les 10 ms ; chaque bande à moyenne nulle et écart type 1.
    assert m.shape == (80, 100) and m.dtype == np.float32 and m.flags["C_CONTIGUOUS"]
    assert np.abs(m.mean(axis=1)).max() < 1e-4
    assert np.abs(m.std(axis=1, ddof=1) - 1).max() < 1e-3
    # Échelle mel « slaney » : linéaire sous 1 kHz (1000 Hz = 15 mels), aller-retour exact.
    assert float(kabyle._hz_vers_mel(1000.0)) == pytest.approx(15.0)
    assert float(kabyle._mel_vers_hz(kabyle._hz_vers_mel(4321.0))) == pytest.approx(4321.0)
    banc = kabyle.banc_mel()
    assert banc.shape == (80, 257) and banc.min() >= 0 and (banc.sum(axis=1) > 0).all()
    # Audio très court ou muet : une trame, sans valeur invalide.
    court = kabyle.mels(np.zeros(100, dtype=np.float32))
    assert court.shape == (80, 1) and np.isfinite(court).all()


def test_audio_is_cut_into_30_second_chunks():
    # 70 s de son avec un silence à 27 s : première coupure sur le silence, morceaux de 30 s au plus, rien de perdu.
    son = np.random.default_rng(0).normal(0, 0.3, 70 * 16000).astype(np.float32)
    son[27 * 16000 : 27 * 16000 + 3200] = 0
    morceaux = kabyle.decouper(son)
    assert sum(len(m) for m in morceaux) == len(son) and all(len(m) <= 30 * 16000 for m in morceaux)
    assert 27 * 16000 <= len(morceaux[0]) <= 27 * 16000 + 3200
    assert len(kabyle.decouper(son[: 10 * 16000])) == 1


def test_letter_variants_are_brought_back_to_kabyle_latin_script():
    """Variantes du vocabulaire Common Voice (ε grec, ԑ cyrillique, γ grec, point souscrit combinant) → lettres kabyles."""
    assert kabyle.normaliser_texte("tεeddi  tԑeddi aγrum teẓgi ğ") == "tɛeddi tɛeddi aɣrum teẓgi ǧ"


def test_kabyle_dictation_uses_the_local_model(client, demo, monkeypatch, caplog):
    # L'état du décodeur repart de zéro à chaque morceau : le plan est rejoué pour chaque morceau de 30 s.
    moteur = _moteur_simule([(0, 1), (0, 2), (1, 3), (5, 4), (5, 5), (5, 6), (6, 7)])
    monkeypatch.setattr(kabyle, "_moteur", lambda: moteur)
    monkeypatch.setattr(dictee, "_moteur", lambda langue="fr": pytest.fail("Whisper ne sert pas au kabyle"))
    token = demo("agent.m1.elkseur")
    with caplog.at_level(logging.INFO, logger="cadm.dictee"):
        res = _envoyer(client, token, _wav(3), duree="3", langue="kab")
    assert res.status_code == 200, res.text
    assert res.json() == {"texte": "azul aɣe", "langue": "kab", "duree": 3.0}
    # L'encodeur reçoit les mels de l'audio, en mémoire : 80 bandes, 300 trames pour 3 s.
    entree = moteur.encodeur.entrees[0]
    assert entree["audio_signal"].shape == (1, 80, 300) and entree["audio_signal"].dtype == np.float32
    assert int(entree["length"][0]) == 300
    # Le texte dicté n'est pas écrit dans les journaux (seulement langue, durée, nombre de caractères).
    assert "langue kab" in caplog.text and "azul" not in caplog.text and "aɣe" not in caplog.text
    # Plus de 30 s : plusieurs morceaux, textes mis bout à bout.
    long = _envoyer(client, token, _wav(45), duree="45", langue="kab")
    assert long.status_code == 200 and long.json()["texte"] == "azul aɣe azul aɣe"


def test_kabyle_unavailable_without_model(client, demo, tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "dictee_modele_kab_dir", str(tmp_path / "absent"))
    kabyle._moteur.cache_clear()
    token = demo("resp.m1.elkseur")
    etat = client.get("/api/dictee/etat", headers=auth(token)).json()
    assert etat["kabyle"] is False and "kab" not in etat["langues"]
    res = _envoyer(client, token, _wav(1), duree="1", langue="kab")
    assert res.status_code == 503 and "kabyle" in res.json()["detail"]


def test_folder_of_the_former_model_is_not_used(client, demo, tmp_path, monkeypatch):
    """Réglage resté sur l'ancien modèle wav2vec2 (model.onnx + vocab.json) : kabyle indisponible, 503 expliqué."""
    from app.core.config import get_settings

    pytest.importorskip("onnxruntime")
    (tmp_path / "model.onnx").write_bytes(b"0")
    (tmp_path / "vocab.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "dictee_modele_kab_dir", str(tmp_path))
    kabyle._moteur.cache_clear()
    token = demo("resp.m1.elkseur")
    assert client.get("/api/dictee/etat", headers=auth(token)).json()["kabyle"] is False
    res = _envoyer(client, token, _wav(1), duree="1", langue="kab")
    assert res.status_code == 503 and "ancien modèle" in res.json()["detail"]


def test_kabyle_is_announced_when_the_model_is_installed(client, demo, tmp_path, monkeypatch):
    from app.core.config import get_settings

    pytest.importorskip("onnxruntime")
    for nom in kabyle.FICHIERS:
        (tmp_path / nom).write_bytes(b"0")
    monkeypatch.setattr(get_settings(), "dictee_modele_kab_dir", str(tmp_path))
    monkeypatch.setattr(dictee, "etat", lambda: (False, "Dictée indisponible : modèle absent."))
    etat = client.get("/api/dictee/etat", headers=auth(demo("resp.m1.elkseur"))).json()
    assert etat["kabyle"] is True and etat["langues"] == ["ar", "en", "fr", "kab"]
    assert etat["disponible"] is False and "kabyle seulement" in etat["message"]


def test_unreadable_kabyle_model_gives_a_clean_503(client, demo, tmp_path, monkeypatch):
    """Modèle présent mais illisible (copie interrompue, fichier abîmé) : 503 avec une explication, pas une erreur 500 ;
    rien n'est gardé en mémoire (un modèle réparé est relu à la dictée suivante)."""
    from app.core.config import get_settings

    pytest.importorskip("onnxruntime")
    (tmp_path / "encoder.onnx").write_bytes(b"pas un modele onnx")
    (tmp_path / "decoder_joint.onnx").write_bytes(b"pas un modele onnx")
    (tmp_path / "tokens.txt").write_text("a 0\n<blk> 1\n", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "dictee_modele_kab_dir", str(tmp_path))
    kabyle._moteur.cache_clear()
    token = demo("agent.m1.elkseur")
    res = _envoyer(client, token, _wav(1), duree="1", langue="kab")
    assert res.status_code == 503 and "illisible" in res.json()["detail"]
    assert kabyle._charger.cache_info().currsize == 0


def test_engine_failure_is_reported_as_unavailable(client, demo, monkeypatch):
    moteur = _moteur_simule([])

    def _panne(_):
        raise RuntimeError("panne")

    moteur.encoder = _panne
    monkeypatch.setattr(kabyle, "_moteur", lambda: moteur)
    res = _envoyer(client, demo("apc.elkseur"), _wav(1), duree="1", langue="kab")
    assert res.status_code == 503 and "clavier" in res.json()["detail"]


def test_real_kabyle_model_on_silence():
    """Avec le vrai modèle (s'il est installé sur le poste) : une seconde de silence ne produit pas de phrase."""
    if not kabyle.etat()[0]:
        pytest.skip("modèle kabyle non installé")
    kabyle._moteur.cache_clear()
    texte = kabyle.transcrire(np.zeros(16000, dtype=np.float32))
    assert isinstance(texte, str) and len(texte) < 5


def test_real_kabyle_model_on_a_recorded_sentence(client, demo, caplog):
    """Avec le vrai modèle (s'il est installé) : l'enregistrement d'essai « Times teṭṭef deg teẓgi n El Kseur » (voix
    de synthèse, 16 kHz) passe par l'API de dictée et donne une phrase kabyle reconnaissable ; le texte n'est pas
    écrit dans les journaux."""
    fichier = Path(__file__).parent / "donnees" / "kabyle_essai.wav"
    if not kabyle.etat()[0] or not fichier.is_file():
        pytest.skip("modèle kabyle ou enregistrement d'essai absent")
    kabyle._moteur.cache_clear()
    with caplog.at_level(logging.INFO, logger="cadm.dictee"):
        res = _envoyer(client, demo("apc.elkseur"), fichier.read_bytes(), duree="4", langue="kab")
    assert res.status_code == 200, res.text
    mots = res.json()["texte"].split()
    assert mots[0] == "times" and "deg" in mots and "teẓgi" in mots
    assert "teẓgi" not in caplog.text and "times" not in caplog.text
