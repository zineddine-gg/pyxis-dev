"""Prépare UNE fois les modèles locaux de dictée kabyle et de traduction (français / arabe / kabyle).

Ce script ne tourne PAS dans le venv de la plateforme : il a besoin de bibliothèques lourdes que le backend
n'installe pas. On l'exécute une seule fois, dans des environnements séparés (supprimables ensuite).

Traduction (torch + transformers + ctranslate2) :

    python -m venv venv-export
    venv-export/Scripts/python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    venv-export/Scripts/python -m pip install transformers ctranslate2 sentencepiece protobuf safetensors numpy
    venv-export/Scripts/python scripts/preparer_modeles_langues.py traduction

Dictée kabyle (NVIDIA NeMo, qui demande Python 3.11 : environnement créé avec uv, https://docs.astral.sh/uv/) :

    uv venv --python 3.11 venv-nemo
    uv pip install --python venv-nemo/Scripts/python.exe torch --index-url https://download.pytorch.org/whl/cpu
    uv pip install --python venv-nemo/Scripts/python.exe "nemo_toolkit[asr]==3.0.0" onnx onnxruntime numpy
    venv-nemo/Scripts/python scripts/preparer_modeles_langues.py dictee

« tout » (par défaut) enchaîne les deux, dans un environnement qui a les deux jeux de bibliothèques.

Seul ce script accède à Internet (téléchargement des modèles depuis Hugging Face). Ensuite la
plateforme fonctionne sans Internet ni API : elle ne lit que les dossiers produits, avec ce qui est
déjà dans backend/.venv (ctranslate2, onnxruntime, tokenizers, numpy) ; ni NeMo ni torch à l'exécution.

Dossiers produits (ignorés par git, comme les modèles whisper) :
  - modeles/nllb-200-600m/  : facebook/nllb-200-distilled-600M converti en CTranslate2 int8
    (licence CC-BY-NC 4.0 : usage non commercial uniquement) ;
  - modeles/kabyle-nvidia/  : nvidia/stt_kab_conformer_transducer_large (NeMo Conformer-Transducer, licence
    CC-BY-4.0 : citer NVIDIA et le modèle, indiquer les modifications) exporté en ONNX :
      encoder.onnx        audio_signal [1, 80, T] (mels normalisés), length [1] → outputs [1, 512, T/4], encoded_lengths ;
      decoder_joint.onnx  décodeur LSTM + réseau joint (encoder_outputs, targets, target_length, input_states_1/2) ;
      tokens.txt          « jeton id » par ligne (morceaux SentencePiece, « ▁ » = début de mot), <blk> = blanc.
    L'encodeur est quantifié en int8 (MatMul seulement, poids QInt8 par canal : mêmes textes que NeMo sur nos essais) ;
    le décodeur/joint reste en float32 (en int8 il change les textes pour 2 Mo de gain). Les mels sont calculés par la
    plateforme en numpy (backend/app/modules/dictee/kabyle.py), comme le prétraitement NeMo du modèle.

Option --nllb=SOURCE (suite 8, tâche 59, serveur à carte de 24 Go) : prépare un NLLB-200 plus gros que le 600M
distillé, dans son propre dossier ; le script donne la ligne TRADUCTION_MODELE_DIR à écrire dans backend/.env.
Sources acceptées : celles de NLLB_SOURCES (toutes CC-BY-NC 4.0, usage non commercial uniquement).

    python scripts/preparer_modeles_langues.py traduction --nllb=facebook/nllb-200-3.3B

Option --fp32 : garde l'encodeur kabyle en float32 (≈ 480 Mo) au lieu de la version int8 (≈ 186 Mo).
"""

import datetime
import shutil
import sys
from pathlib import Path

MODELES = Path(__file__).resolve().parents[1] / "modeles"
ESSAI_KABYLE = Path(__file__).resolve().parents[1] / "tests" / "donnees" / "kabyle_essai.wav"

NLLB_SOURCE = "facebook/nllb-200-distilled-600M"
NLLB_DIR = MODELES / "nllb-200-600m"
# Suite 8, tâche 59 : NLLB-200 de Meta publiés sur Hugging Face, et leur dossier sous modeles/.
NLLB_SOURCES = {
    "facebook/nllb-200-distilled-600M": "nllb-200-600m",
    "facebook/nllb-200-distilled-1.3B": "nllb-200-distilled-1.3b",
    "facebook/nllb-200-1.3B": "nllb-200-1.3b",
    "facebook/nllb-200-3.3B": "nllb-200-3.3b",
}


def dossier_nllb(source: str) -> Path:
    """Dossier produit pour une source NLLB connue ; une autre source est refusée."""
    if source not in NLLB_SOURCES:
        raise SystemExit(f"Source NLLB inconnue : {source} (choisir parmi {', '.join(NLLB_SOURCES)}).")
    return MODELES / NLLB_SOURCES[source]


def option(nom: str, argv: list[str], defaut: str) -> str:
    """Valeur d'une option --nom=valeur (défaut si absente)."""
    for a in argv:
        if a.startswith(f"--{nom}="):
            return a.split("=", 1)[1]
    return defaut

KABYLE_SOURCE = "nvidia/stt_kab_conformer_transducer_large"
KABYLE_DIR = MODELES / "kabyle-nvidia"
# Noms d'entrées et de sorties lus par backend/app/modules/dictee/kabyle.py.
ENTREES_ATTENDUES = {
    "encoder.onnx": {"audio_signal", "length"},
    "decoder_joint.onnx": {"encoder_outputs", "targets", "target_length", "input_states_1", "input_states_2"},
}
SORTIES_ATTENDUES = {
    "encoder.onnx": {"outputs", "encoded_lengths"},
    "decoder_joint.onnx": {"outputs", "prednet_lengths", "output_states_1", "output_states_2"},
}


def aujourd_hui() -> str:
    return datetime.date.today().isoformat()


def preparer_traduction(source: str = NLLB_SOURCE) -> None:
    """Convertit NLLB-200 (600M distillé par défaut, ou --nllb=SOURCE) en CTranslate2 int8, avec son tokenizer."""
    from ctranslate2.converters import TransformersConverter

    NLLB_DIR = dossier_nllb(source)  # noqa: N806 (même nom que la constante du dossier par défaut)
    NLLB_SOURCE = source  # noqa: N806
    print(f"Conversion de {NLLB_SOURCE} en CTranslate2 int8 dans {NLLB_DIR} …")
    convertisseur = TransformersConverter(
        NLLB_SOURCE,
        copy_files=["tokenizer.json", "tokenizer_config.json", "special_tokens_map.json"],
    )
    convertisseur.convert(str(NLLB_DIR), quantization="int8", force=True)

    # Vérification : les trois codes de langue utilisés par la plateforme doivent exister.
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(NLLB_DIR / "tokenizer.json"))
    for code in ("fra_Latn", "arb_Arab", "kab_Latn"):
        if tok.token_to_id(code) is None:
            raise SystemExit(f"Code de langue absent du tokenizer : {code}")

    (NLLB_DIR / "LISEZMOI.txt").write_text(
        "Modèle de traduction locale (français / arabe / kabyle)\n"
        f"Origine : https://huggingface.co/{NLLB_SOURCE}\n"
        "Licence : CC-BY-NC 4.0 (Meta AI) - usage NON COMMERCIAL uniquement.\n"
        "Conversion : ctranslate2 TransformersConverter, quantization int8.\n"
        f"Date de conversion : {aujourd_hui()}\n"
        "Codes : fra_Latn (français), arb_Arab (arabe), kab_Latn (kabyle).\n"
        "Produit par backend/scripts/preparer_modeles_langues.py ; aucune connexion à l'exécution.\n",
        encoding="utf-8",
    )
    if NLLB_DIR.name != "nllb-200-600m":
        print(f"Pour l'utiliser, dans backend/.env : TRADUCTION_MODELE_DIR=modeles/{NLLB_DIR.name}")
    print("Traduction prête.")


def _verifier_onnx(chemin: Path) -> None:
    """Les deux réseaux s'ouvrent avec onnxruntime et ont les entrées/sorties que lit la plateforme."""
    import onnxruntime as ort

    for nom in ENTREES_ATTENDUES:
        session = ort.InferenceSession(str(chemin / nom), providers=["CPUExecutionProvider"])
        entrees = {e.name for e in session.get_inputs()}
        sorties = {s.name for s in session.get_outputs()}
        if not ENTREES_ATTENDUES[nom] <= entrees or not SORTIES_ATTENDUES[nom] <= sorties:
            raise SystemExit(f"{nom} : entrées {sorted(entrees)}, sorties {sorted(sorties)} inattendues.")


def preparer_dictee(fp32: bool) -> None:
    """Exporte nvidia/stt_kab_conformer_transducer_large (NeMo) en ONNX : encodeur (int8 sauf --fp32) et
    décodeur/joint (float32), avec la liste des jetons."""
    from nemo.collections.asr.models import ASRModel

    KABYLE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Téléchargement de {KABYLE_SOURCE} …")
    modele = ASRModel.from_pretrained(KABYLE_SOURCE, map_location="cpu").eval()
    # Pas de bruit ajouté (dither) ni de remplissage : comme les mels calculés par la plateforme.
    modele.preprocessor.featurizer.dither = 0.0
    modele.preprocessor.featurizer.pad_to = 0

    # Texte de référence donné par NeMo lui-même, à comparer avec celui de la plateforme (même audio).
    if ESSAI_KABYLE.is_file():
        resultat = modele.transcribe([str(ESSAI_KABYLE)], batch_size=1, verbose=False)
        if isinstance(resultat, tuple):  # anciennes versions : (meilleures hypothèses, toutes)
            resultat = resultat[0]
        texte = getattr(resultat[0], "text", resultat[0])
        print(f"Référence NeMo sur {ESSAI_KABYLE.name} : {texte}")

    # Export NeMo d'un transducteur : deux réseaux, « encoder-<nom> » et « decoder_joint-<nom> », axes dynamiques.
    print("Export ONNX (NeMo model.export, opset 17, axes dynamiques) …")
    export = KABYLE_DIR / "model.onnx"
    modele.export(str(export), onnx_opset_version=17, check_trace=False)
    encodeur_fp32 = KABYLE_DIR / "encoder-model.onnx"
    shutil.move(KABYLE_DIR / "decoder_joint-model.onnx", KABYLE_DIR / "decoder_joint.onnx")

    final = KABYLE_DIR / "encoder.onnx"
    if fp32:
        shutil.move(encodeur_fp32, final)
        precision = "encodeur float32"
    else:
        from onnxruntime.quantization import QuantType, quantize_dynamic

        # Seules les MatMul sont quantifiées, poids par canal : mêmes textes que float32 sur nos essais, 2,6 fois plus
        # petit. Quantifier aussi les convolutions (ConvInteger) change les textes et ralentit l'inférence.
        print("Quantification dynamique int8 de l'encodeur (MatMul, poids QInt8 par canal) …")
        quantize_dynamic(
            str(encodeur_fp32), str(final), weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul"],
            per_channel=True,
        )
        encodeur_fp32.unlink()
        precision = "encodeur int8 (onnxruntime quantize_dynamic, MatMul seulement, poids QInt8 par canal)"
    for reste in [*KABYLE_DIR.glob("*.onnx.data"), *KABYLE_DIR.glob("*-model.onnx"), export]:
        if reste.is_file():
            reste.unlink()

    # Jetons : vocabulaire SentencePiece du modèle dans l'ordre des identifiants, puis le blanc du transducteur.
    vocabulaire = list(modele.joint.vocabulary)
    lignes = [f"{jeton} {i}" for i, jeton in enumerate(vocabulaire)] + [f"<blk> {len(vocabulaire)}"]
    (KABYLE_DIR / "tokens.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    _verifier_onnx(KABYLE_DIR)

    (KABYLE_DIR / "LISEZMOI.txt").write_text(
        "Modèle de dictée kabyle (taqbaylit, alphabet latin) - NVIDIA Conformer-Transducer Large\n"
        f"Origine : https://huggingface.co/{KABYLE_SOURCE}\n"
        "          (NVIDIA NeMo, Conformer-Transducer, environ 120 millions de paramètres, entraîné sur Common Voice\n"
        "          kabyle)\n"
        "Auteur  : NVIDIA. Licence : Creative Commons Attribution 4.0 (CC-BY-4.0),\n"
        "          https://creativecommons.org/licenses/by/4.0/\n"
        "          À citer : « Dictée kabyle : modèle stt_kab_conformer_transducer_large de NVIDIA (CC-BY-4.0),\n"
        "          converti en ONNX et quantifié en int8 ».\n"
        "Modifications (attribution CC-BY) : modèle NeMo d'origine converti en ONNX (NeMo model.export, opset 17,\n"
        f"          axes dynamiques) ; {precision} ; décodeur et joint laissés en float32.\n"
        f"Date de conversion : {aujourd_hui()}\n"
        "\n"
        "Fichiers (lus par backend/app/modules/dictee/kabyle.py) :\n"
        "- encoder.onnx : audio_signal float32 [1, 80, T] (mels normalisés), length int64 [1]\n"
        "                 → outputs float32 [1, 512, T/4], encoded_lengths int64 [1]\n"
        "- decoder_joint.onnx : encoder_outputs [1, 512, t], targets int32 [1, 1], target_length int32 [1],\n"
        "                 input_states_1 / input_states_2 float32 [1, 1, 640]\n"
        "                 → outputs [1, t, 1, V+1] (scores des jetons et du blanc), prednet_lengths, output_states_1/2\n"
        f"- tokens.txt : « jeton id » par ligne, {len(vocabulaire)} morceaux SentencePiece (« ▁ » = début de mot),\n"
        f"                 <blk> {len(vocabulaire)} = blanc.\n"
        "\n"
        "Prétraitement attendu (calculé en numpy par la plateforme) : 16 kHz mono, pré-accentuation 0,97,\n"
        "TFD 512, fenêtre de Hann symétrique de 400 échantillons (25 ms) tous les 160 (10 ms), puissance,\n"
        "80 bandes mel slaney (0-8 kHz), log(x + 2^-24), normalisation par bande (écart type non biaisé + 1e-5),\n"
        "T = nombre d'échantillons // 160 trames. Décodage RNN-T glouton, au plus 30 jetons par trame.\n"
        "Produit par backend/scripts/preparer_modeles_langues.py ; aucune connexion à l'exécution.\n",
        encoding="utf-8",
    )
    print("Dictée kabyle prête.")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    fp32 = "--fp32" in sys.argv[1:]
    source = option("nllb", sys.argv[1:], NLLB_SOURCE)
    dossier_nllb(source)  # source inconnue : arrêt avant tout téléchargement
    quoi = args[0] if args else "tout"
    if quoi not in {"tout", "traduction", "dictee"}:
        raise SystemExit("Usage : preparer_modeles_langues.py [tout|traduction|dictee] [--fp32]")
    if quoi in {"tout", "traduction"}:
        try:
            import ctranslate2  # noqa: F401
            import torch  # noqa: F401
            import transformers  # noqa: F401
        except ImportError:
            raise SystemExit(
                "La traduction se prépare dans un environnement séparé avec torch, transformers et ctranslate2 "
                "(voir l'en-tête)."
            ) from None
    if quoi in {"tout", "dictee"}:
        try:
            import nemo.collections.asr  # noqa: F401
            import onnxruntime.quantization  # noqa: F401
        except ImportError:
            raise SystemExit(
                "La dictée kabyle se prépare dans un environnement séparé Python 3.11 avec NeMo et onnxruntime "
                "(voir l'en-tête)."
            ) from None
    MODELES.mkdir(exist_ok=True)
    if quoi in {"tout", "traduction"}:
        preparer_traduction(source)
    if quoi in {"tout", "dictee"}:
        preparer_dictee(fp32)
    print("Terminé. La plateforme utilise ces dossiers sans Internet.")


if __name__ == "__main__":
    main()
