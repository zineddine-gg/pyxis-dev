"""Tâche 62 : dictée en darija algérienne (modèle Whisper affiné, repli sur l'arabe) et script d'entraînement.

Aucun enregistrement réel : des sinusoïdes et des phrases écrites pour le test (aucune vraie personne)."""

import csv
import importlib.util
import io
import math
import re
import struct
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.modules.dictee import service as dictee
from tests.conftest import auth

np = pytest.importorskip("numpy")
avec_faster_whisper = pytest.mark.skipif(
    importlib.util.find_spec("faster_whisper") is None, reason="bibliothèque faster-whisper non installée"
)

BACKEND = Path(__file__).resolve().parents[1]
DEPOT = BACKEND.parent
SCRIPT = BACKEND / "scripts" / "entrainer_darija.py"
GUIDE = DEPOT / "docs-projet" / "INSTALLATION_SERVEUR_FAC.md"
ECRAN = DEPOT / "frontend" / "src" / "presentation" / "components" / "TexteDictable.tsx"


def _wav(secondes: float, frequence: int = 16000) -> bytes:
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frequence)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 20))) for i in range(int(secondes * frequence))))
    return tampon.getvalue()


class _Moteur:
    def __init__(self, nom: str):
        self.nom, self.appels = nom, []

    def detect_language(self, audio, **_):
        return "ar", 0.9, [("ar", 0.9), ("fr", 0.05)]

    def transcribe(self, audio, language, **options):
        self.appels.append((language, options.get("initial_prompt")))
        return iter([SimpleNamespace(text=f" texte de {self.nom} ")]), SimpleNamespace()


@pytest.fixture
def modeles(tmp_path, monkeypatch):
    """Dossiers turbo et darija désignés par les réglages ; turbo installé ; chargement simulé."""
    from app.core.config import get_settings

    settings = get_settings()
    dossiers = {nom: tmp_path / nom for nom in ("whisper-base", "whisper-small", "whisper-large-v3-turbo", "whisper-darija")}
    for d in dossiers.values():
        d.mkdir()
    (dossiers["whisper-large-v3-turbo"] / "model.bin").write_bytes(b"0")
    monkeypatch.setattr(settings, "dictee_modele_dir", str(dossiers["whisper-base"]))
    monkeypatch.setattr(settings, "dictee_modele_precis_dir", str(dossiers["whisper-small"]))
    monkeypatch.setattr(settings, "dictee_modele_turbo_dir", str(dossiers["whisper-large-v3-turbo"]))
    monkeypatch.setattr(settings, "dictee_modele_darija_dir", str(dossiers["whisper-darija"]))
    dictee._moteur.cache_clear()  # avant de remplacer le chargement (le vrai cache est vidé)
    moteurs, illisibles = {}, set()

    def charger(dossier):
        nom = Path(dossier).name
        if nom in illisibles:
            raise RuntimeError("model.bin abîmé")
        return moteurs.setdefault(nom, _Moteur(nom))

    monkeypatch.setattr(dictee, "_charger", charger)
    yield SimpleNamespace(
        installer_darija=lambda: (dossiers["whisper-darija"] / "model.bin").write_bytes(b"0"),
        moteurs=moteurs, illisibles=illisibles,
    )
    dictee._illisibles.clear()


def _envoyer(client, token, langue, secondes=2.0, **data):
    return client.post("/api/dictee", headers=auth(token), data={"langue": langue, **data},
                       files={"audio": ("dictee.wav", _wav(secondes), "audio/wav")})


# ---------------------------------------------------------------------- dictée


@avec_faster_whisper
def test_darija_proposee_et_transcrite_par_son_modele(client, demo, modeles):
    modeles.installer_darija()
    token = demo("agent.m1.elkseur")
    etat = client.get("/api/dictee/etat", headers=auth(token)).json()
    assert etat["darija"] is True and etat["langues"] == ["ar", "en", "fr", "arq"]
    res = _envoyer(client, token, "arq", contexte="سبقت الكلام")
    assert res.status_code == 200, res.text
    assert res.json() == {"texte": "texte de whisper-darija", "langue": "arq", "duree": 2.0}
    langue, invite = modeles.moteurs["whisper-darija"].appels[0]
    # Whisper n'a pas de jeton pour la darija : le modèle affiné reçoit celui de l'arabe et le vocabulaire arabe.
    assert langue == "ar" and dictee.VOCABULAIRE["ar"] in invite and invite.endswith("سبقت الكلام")
    assert "whisper-large-v3-turbo" not in modeles.moteurs  # aucun autre modèle chargé pour la darija


@avec_faster_whisper
def test_sans_modele_de_darija_repli_sur_l_arabe(client, demo, modeles):
    token = demo("agent.m1.elkseur")
    etat = client.get("/api/dictee/etat", headers=auth(token)).json()
    assert etat["darija"] is False and "arq" not in etat["langues"]
    res = _envoyer(client, token, "arq")
    assert res.status_code == 200, res.text
    # Le texte est là, et la réponse dit « ar » : l'écran sait que ce n'était pas le modèle de darija.
    assert res.json() == {"texte": "texte de whisper-large-v3-turbo", "langue": "ar", "duree": 2.0}
    assert modeles.moteurs["whisper-large-v3-turbo"].appels[0][0] == "ar"
    # Enregistrement presque vide : même repli, sans calcul.
    court = _envoyer(client, token, "arq", secondes=0.1)
    assert court.status_code == 200 and court.json()["langue"] == "ar"


@avec_faster_whisper
def test_modele_de_darija_illisible_repli_sur_l_arabe_sans_erreur_500(client, demo, modeles):
    modeles.installer_darija()
    modeles.illisibles.add("whisper-darija")
    token = demo("agent.m1.elkseur")
    res = _envoyer(client, token, "arq")
    assert res.status_code == 200, res.text
    assert res.json()["langue"] == "ar" and res.json()["texte"] == "texte de whisper-large-v3-turbo"
    # Écarté jusqu'au redémarrage : plus proposé à l'écran.
    etat = client.get("/api/dictee/etat", headers=auth(token)).json()
    assert etat["darija"] is False and "arq" not in etat["langues"]


@avec_faster_whisper
def test_auto_ne_donne_jamais_la_darija(client, demo, modeles):
    modeles.installer_darija()
    token = demo("agent.m1.elkseur")
    res = _envoyer(client, token, "auto")
    assert res.status_code == 200 and res.json()["langue"] == "ar"
    assert res.json()["texte"] == "texte de whisper-large-v3-turbo"
    assert "whisper-darija" not in modeles.moteurs


def test_reglage_et_exemples_d_environnement():
    assert Settings(_env_file=None).dictee_modele_darija_dir == "modeles/whisper-darija"
    for nom in (".env.example", ".env.serveur.example"):
        assert "DICTEE_MODELE_DARIJA_DIR=modeles/whisper-darija" in (BACKEND / nom).read_text(encoding="utf-8")
    verif = (BACKEND / "scripts" / "verifier_serveur.py").read_text(encoding="utf-8")
    assert "s.dictee_modele_darija_dir" in verif
    assert dictee.DARIJA in dictee.CHOIX and dictee.DARIJA not in dictee.LANGUES


def test_ecran_propose_dz_seulement_avec_le_modele():
    ecran = ECRAN.read_text(encoding="utf-8")
    assert 'arq: "DZ"' in ecran and "etat.data?.darija" in ecran
    for fichier in ("sprint3.ts",):
        textes = (DEPOT / "frontend" / "src" / "application" / "i18n" / fichier).read_text(encoding="utf-8")
        for cle in ("s3.dic.darija", "s3.dic.languageDz", "s3.dic.kabOption"):
            assert textes.count(f'"{cle}"') == 2, cle  # français et arabe


# ---------------------------------------------------------------------- script d'entraînement


def _script():
    spec = importlib.util.spec_from_file_location("entrainer_darija", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["entrainer_darija"] = module
    spec.loader.exec_module(module)
    return module


def _donnees(dossier: Path, lignes: list[dict], colonnes=("fichier", "texte", "locuteur")) -> Path:
    (dossier / "audio").mkdir(parents=True, exist_ok=True)
    with (dossier / "transcriptions.csv").open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=list(colonnes))
        ecrivain.writeheader()
        for ligne in lignes:
            ecrivain.writerow({c: ligne.get(c, "") for c in colonnes})
    return dossier


def _jeu(tmp_path, n_locuteurs=20, par_locuteur=2) -> Path:
    lignes = []
    for k in range(n_locuteurs):
        for j in range(par_locuteur):
            nom = f"audio/l{k:02d}_{j}.wav"
            (tmp_path / "jeu" / "audio").mkdir(parents=True, exist_ok=True)
            (tmp_path / "jeu" / nom).write_bytes(_wav(1.0))
            lignes.append({"fichier": nom, "texte": "كاين حريق قريب من الدار", "locuteur": f"L{k:02d}"})
    return _donnees(tmp_path / "jeu", lignes)


def test_normalisation_et_taux_d_erreur():
    m = _script()
    # Voyelles brèves, tatweel, alefs, ى, chiffres orientaux, ponctuation, majuscules latines.
    assert m.normaliser("أَطْفِئـــوا النّار، فى ٣ دقائق! STOP") == "اطفئوا النار في 3 دقائق stop"
    assert m.distance_mots("a b c d".split(), "a x c".split()) == 2
    assert m.taux_erreur_mots(["كاين حريق قريب", "روح للدار"], ["كاين حريق", "روح للدار"]) == pytest.approx(1 / 5)
    assert m.taux_erreur_mots(["إِلى"], ["الى"]) == 0.0


def test_decoupage_par_locuteur_stable_et_sans_melange(tmp_path):
    m = _script()
    jeu = _jeu(tmp_path)
    b1, b2 = m.lire_donnees(jeu, 20.0), m.lire_donnees(jeu, 20.0)
    assert [e.partie for e in b1.exemples] == [e.partie for e in b2.exemples]  # même découpage à chaque fois
    entrainement = {e.locuteur for e in b1.partie(m.ENTRAINEMENT)}
    evaluation = {e.locuteur for e in b1.partie(m.EVALUATION)}
    assert entrainement and evaluation and not entrainement & evaluation
    r = b1.resume()
    assert r[m.ENTRAINEMENT]["enregistrements"] + r[m.EVALUATION]["enregistrements"] == 40 and r["refuses"] == 0


def test_lignes_fautives_refusees_sans_recopier_le_texte(tmp_path):
    m = _script()
    jeu = _jeu(tmp_path)
    (jeu / "audio" / "long.wav").write_bytes(_wav(31))
    (jeu / "audio" / "court.wav").write_bytes(_wav(0.2))
    (jeu / "audio" / "abime.wav").write_bytes(b"RIFF pas un wav")
    (jeu / "audio" / "bavard.wav").write_bytes(_wav(1))
    secret = "جملة لا يجب أن تظهر"
    with (jeu / "transcriptions.csv").open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerows([
            ["audio/long.wav", secret, "X1"], ["audio/court.wav", secret, "X2"], ["audio/abime.wav", secret, "X3"],
            ["audio/absent.wav", secret, "X4"], ["../dehors.wav", secret, "X5"], ["audio/l00_0.wav", secret, "X6"],
            ["audio/l00_1.wav", "", "X7"], ["audio/bavard.wav", "ك" * 401, "X8"],
        ])
    bilan = m.lire_donnees(jeu)
    assert len(bilan.exemples) == 40 and len(bilan.refus) == 8
    raisons = " ".join(bilan.refus)
    for attendu in ("plus de 30 s", "moins de 0.5 s", "illisible", "introuvable", "hors du dossier", "en double",
                    "vide", "plus de 400 caractères"):
        assert attendu in raisons, attendu
    assert secret not in raisons and re.fullmatch(r"(ligne \d+ : [^\n]+ ?)+", raisons)


def test_colonne_partie_et_locuteurs_des_deux_cotes(tmp_path):
    m = _script()
    jeu = tmp_path / "jeu"
    (jeu / "audio").mkdir(parents=True)
    for i in range(3):
        (jeu / "audio" / f"{i}.wav").write_bytes(_wav(1))
    _donnees(jeu, [{"fichier": "audio/0.wav", "texte": "واحد", "locuteur": "A", "partie": "entrainement"},
                   {"fichier": "audio/1.wav", "texte": "زوج", "locuteur": "A", "partie": "evaluation"},
                   {"fichier": "audio/2.wav", "texte": "ثلاثة", "locuteur": "B", "partie": "nimporte"}],
             colonnes=("fichier", "texte", "locuteur", "partie"))
    bilan = m.lire_donnees(jeu)
    assert [e.partie for e in bilan.exemples] == ["entrainement", "evaluation"]
    assert any("partie inconnue" in r for r in bilan.refus)
    assert any("des deux côtés" in r for r in bilan.refus)  # le WER serait trop optimiste


def test_donnees_dans_le_depot_ou_mal_formees_refusees(tmp_path, capsys):
    m = _script()
    with pytest.raises(m.DonneesInvalides, match="dans le dépôt"):
        m.lire_donnees(BACKEND / "tests")
    with pytest.raises(m.DonneesInvalides, match="transcriptions.csv"):
        m.lire_donnees(tmp_path)
    (tmp_path / "transcriptions.csv").write_text("nom,phrase\n", encoding="utf-8")
    with pytest.raises(m.DonneesInvalides, match="fichier et texte"):
        m.lire_donnees(tmp_path)
    # Un seul locuteur : impossible d'avoir les deux côtés.
    seul = _jeu(tmp_path / "seul", n_locuteurs=1)
    assert m.main(["verifier", "--donnees", str(seul)]) == 2
    assert "deux côtés" in capsys.readouterr().err


def test_commande_verifier_sans_torch(tmp_path, capsys):
    m = _script()
    assert m.main(["verifier", "--donnees", str(_jeu(tmp_path)), "--evaluation", "20"]) == 0
    sortie = capsys.readouterr().out
    assert re.search(r"entrainement\s+\d+ enregistrements", sortie) and "evaluation" in sortie
    # « verifier » n'importe pas torch : seul entrainer() le fait.
    assert "import torch" not in SCRIPT.read_text(encoding="utf-8").split("def entrainer(")[0]


def test_evaluer_un_modele_installe(tmp_path, monkeypatch, capsys):
    """« evaluer » transcrit la partie évaluation comme la dictée (arabe, recherche simple) et donne le WER."""
    faster_whisper = pytest.importorskip("faster_whisper")
    m = _script()
    jeu = _jeu(tmp_path)
    modele = tmp_path / "whisper-darija"
    modele.mkdir()
    (modele / "model.bin").write_bytes(b"0")
    appels = []

    class Faux:
        def __init__(self, dossier, **reglages):
            appels.append(reglages)

        def transcribe(self, audio, **options):
            assert options["language"] == "ar" and options["beam_size"] == 1
            return iter([SimpleNamespace(text="كاين حريق قريب")]), None

    monkeypatch.setattr(faster_whisper, "WhisperModel", Faux)
    assert m.main(["evaluer", "--donnees", str(jeu), "--modele", str(modele), "--materiel", "cpu", "--evaluation", "20"]) == 0
    # Une phrase de 5 mots dont 3 trouvés : 2 erreurs sur 5 mots.
    assert "WER de whisper-darija sur l'évaluation : 0.400" in capsys.readouterr().out
    assert appels == [{"device": "cpu", "compute_type": "int8", "local_files_only": True}]
    # Pas de modèle : arrêt expliqué.
    assert m.main(["evaluer", "--donnees", str(jeu), "--modele", str(tmp_path / "rien")]) == 2


def test_entrainer_refuse_un_dossier_de_travail_dans_le_depot(tmp_path, capsys):
    m = _script()
    assert m.main(["entrainer", "--donnees", str(_jeu(tmp_path)), "--travail", str(BACKEND / "darija")]) == 2
    assert "hors du dépôt" in capsys.readouterr().err


def test_reglages_d_entrainement_pour_24_go():
    m = _script()
    args = m.lire_arguments(["entrainer", "--donnees", "/srv/cadm-darija"])
    assert args.modele_depart == "openai/whisper-large-v3-turbo"
    assert (args.lot, args.accumulation, args.taux) == (8, 2, 1e-5)
    assert args.sortie == BACKEND / "modeles" / "whisper-darija" and not m.dans_le_depot(args.travail)
    texte = SCRIPT.read_text(encoding="utf-8")
    for attendu in ("gradient_checkpointing=True", "metric_for_best_model=\"wer\"", "--quantization\", \"float16\"",
                    "\"tokenizer.json\", \"preprocessor_config.json\""):
        assert attendu in texte, attendu
    requis = (BACKEND / "requirements-entrainement-darija.txt").read_text(encoding="utf-8")
    assert "torch" in requis and "transformers" in requis


def test_guide_du_serveur_explique_l_entrainement():
    guide = GUIDE.read_text(encoding="utf-8")
    debut = guide.index("### Dictée en darija algérienne")
    section = guide[debut: guide.index("\n## ", debut)]
    for attendu in ("entrainer_darija.py verifier", "entrainer_darija.py entrainer", "entrainer_darija.py evaluer",
                    "--essai", "DICTEE_MODELE_DARIJA_DIR", "requirements-entrainement-darija.txt", "transcriptions.csv",
                    "consentement"):
        assert attendu in section, attendu
