"""Suite 8, tâche 59 : mesure des modèles sur le serveur (temps de réponse, mémoire de la carte graphique).

À lancer par le chef de projet, sur le serveur, après avoir téléchargé les modèles. Ne télécharge rien : un modèle
absent est signalé « absent » et la mesure passe au suivant.

    cd /opt/cadm/backend
    # Modèles d'Ollama (texte et vision), 3 essais chacun :
    .venv/bin/python scripts/mesurer_modeles.py --ollama qwen2.5:7b --ollama qwen2.5:14b --vision qwen3-vl:8b-instruct
    # Dictée (dossiers faster-whisper) sur un enregistrement WAV, et traduction (dossiers NLLB en CTranslate2) :
    .venv/bin/python scripts/mesurer_modeles.py --whisper modeles/whisper-large-v3-turbo --whisper modeles/whisper-large-v3 \\
        --audio /chemin/essai.wav --nllb modeles/nllb-200-600m --nllb modeles/nllb-200-3.3b --materiel cuda

Pour chaque modèle : temps du premier appel (chargement compris), temps moyen des appels suivants, et mémoire de la
carte graphique lue par nvidia-smi après les appels (et, pour Ollama, la part du modèle en mémoire vidéo d'après
/api/ps). Le résultat est un tableau Markdown, à recopier dans le rapport. Les chiffres valent pour ce serveur, ces
réglages et ces phrases d'essai seulement.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
QUESTION = "Donne en trois points les premières mesures après une inondation dans une commune."
PHRASE = "Les habitants du quartier inondé doivent rejoindre le point de regroupement près de l'école."
DELAI = 600.0


@dataclass
class Mesure:
    modele: str
    sorte: str
    premier_s: float | None = None
    moyenne_s: float | None = None
    memoire_carte_mo: int | None = None
    detail: str = ""

    def ligne(self) -> str:
        def s(v):
            return "-" if v is None else f"{v:.2f}"

        mem = "-" if self.memoire_carte_mo is None else str(self.memoire_carte_mo)
        return f"| {self.sorte} | {self.modele} | {s(self.premier_s)} | {s(self.moyenne_s)} | {mem} | {self.detail} |"


def memoire_carte_mo() -> int | None:
    """Mémoire utilisée sur la carte (Mo, toutes cartes additionnées) d'après nvidia-smi ; None sans carte."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        sortie = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout
        return sum(int(x) for x in sortie.split() if x.strip().isdigit())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _post(url: str, corps: dict, delai: float = DELAI) -> dict:
    req = urllib.request.Request(url, data=json.dumps(corps).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=delai) as r:  # noqa: S310 (Ollama local)
        return json.loads(r.read())


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as r:  # noqa: S310
        return json.loads(r.read())


def image_essai() -> str:
    """Petite image d'essai (PNG en base64), dessinée ici : un rectangle et un trait, sans photo réelle."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (512, 384), "white")
    d = ImageDraw.Draw(img)
    d.rectangle((60, 200, 450, 360), fill=(90, 120, 200))
    d.line((0, 180, 512, 220), fill=(80, 60, 40), width=6)
    tampon = io.BytesIO()
    img.save(tampon, format="PNG")
    return base64.b64encode(tampon.getvalue()).decode()


def mesurer_ollama(hote: str, modele: str, vision: bool, essais: int) -> Mesure:
    m = Mesure(modele, "Ollama vision" if vision else "Ollama texte")
    hote = hote.rstrip("/")
    try:
        presents = {x.get("name") for x in _get(f"{hote}/api/tags").get("models", [])}
    except (urllib.error.URLError, OSError, ValueError) as e:
        m.detail = f"Ollama ne répond pas ({e})"
        return m
    if modele not in presents and f"{modele}:latest" not in presents:
        m.detail = "absent (ollama pull à faire)"
        return m
    corps = {"model": modele, "prompt": QUESTION, "stream": False, "options": {"temperature": 0}}
    if vision:
        corps["prompt"] = "Décris cette image en une phrase."
        corps["images"] = [image_essai()]
    temps, vitesse = [], []
    for _ in range(essais):
        debut = time.perf_counter()
        try:
            r = _post(f"{hote}/api/generate", corps)
        except (urllib.error.URLError, OSError, ValueError) as e:
            m.detail = f"erreur : {e}"
            return m
        temps.append(time.perf_counter() - debut)
        if r.get("eval_count") and r.get("eval_duration"):
            vitesse.append(r["eval_count"] / (r["eval_duration"] / 1e9))
    m.premier_s = temps[0]
    m.moyenne_s = sum(temps[1:]) / len(temps[1:]) if len(temps) > 1 else None
    m.memoire_carte_mo = memoire_carte_mo()
    vram = None
    try:
        for x in _get(f"{hote}/api/ps").get("models", []):
            if x.get("name") in (modele, f"{modele}:latest"):
                vram = x.get("size_vram")
    except (urllib.error.URLError, OSError, ValueError):
        pass
    morceaux = []
    if vitesse:
        morceaux.append(f"{sum(vitesse) / len(vitesse):.1f} jetons/s")
    if vram is not None:
        morceaux.append(f"modèle en mémoire vidéo : {vram / 1024 ** 2:.0f} Mo")
    m.detail = ", ".join(morceaux)
    return m


def mesurer_whisper(dossier: str, audio: Path, materiel: str, essais: int) -> Mesure:
    m = Mesure(Path(dossier).name, "Dictée (Whisper)")
    chemin = Path(dossier) if Path(dossier).is_absolute() else BACKEND / dossier
    if not (chemin / "model.bin").is_file():
        m.detail = "absent (scripts/telecharger_modele_dictee.py)"
        return m
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        m.detail = "faster-whisper non installé (requirements-dictee.txt)"
        return m
    if materiel == "cuda":
        from app.core.config import get_settings

        options = {"device": "cuda", "compute_type": get_settings().dictee_type_calcul_gpu}
    else:
        options = {"device": "cpu", "compute_type": "int8"}
    temps = []
    debut = time.perf_counter()
    modele = WhisperModel(str(chemin), local_files_only=True, **options)
    for i in range(essais):
        if i:
            debut = time.perf_counter()
        segments, _info = modele.transcribe(str(audio), beam_size=1)
        texte = " ".join(s.text for s in segments)
        temps.append(time.perf_counter() - debut)
    m.premier_s, m.moyenne_s = temps[0], (sum(temps[1:]) / len(temps[1:]) if len(temps) > 1 else None)
    m.memoire_carte_mo = memoire_carte_mo() if materiel == "cuda" else None
    m.detail = f"{options['device']} {options['compute_type']} : « {texte.strip()[:60]} »"
    return m


def mesurer_nllb(dossier: str, materiel: str, essais: int) -> Mesure:
    m = Mesure(Path(dossier).name, "Traduction (NLLB)")
    chemin = Path(dossier) if Path(dossier).is_absolute() else BACKEND / dossier
    if not (chemin / "model.bin").is_file():
        m.detail = "absent (scripts/preparer_modeles_langues.py traduction --nllb=…)"
        return m
    try:
        import ctranslate2
        from tokenizers import Tokenizer
    except ImportError:
        m.detail = "ctranslate2 ou tokenizers non installés"
        return m
    options = {"device": "cuda", "compute_type": "int8_float16"} if materiel == "cuda" else \
        {"device": "cpu", "compute_type": "int8"}
    tok = Tokenizer.from_file(str(chemin / "tokenizer.json"))
    source = ["fra_Latn", *tok.encode(PHRASE, add_special_tokens=False).tokens, "</s>"]
    temps = []
    debut = time.perf_counter()
    traducteur = ctranslate2.Translator(str(chemin), **options)
    sortie = []
    for i in range(essais):
        if i:
            debut = time.perf_counter()
        r = traducteur.translate_batch([source], target_prefix=[["arb_Arab"]], beam_size=4, max_decoding_length=256)
        sortie = r[0].hypotheses[0]
        temps.append(time.perf_counter() - debut)
    ids = [i for i in (tok.token_to_id(j) for j in sortie) if i is not None]
    m.premier_s, m.moyenne_s = temps[0], (sum(temps[1:]) / len(temps[1:]) if len(temps) > 1 else None)
    m.memoire_carte_mo = memoire_carte_mo() if materiel == "cuda" else None
    m.detail = f"{options['device']} {options['compute_type']} : « {tok.decode(ids, skip_special_tokens=True)[:60]} »"
    return m


def tableau(mesures: list[Mesure]) -> str:
    lignes = [
        "| Sorte | Modèle | 1er appel (s) | Appels suivants (s) | Mémoire carte après (Mo) | Détail |",
        "|---|---|---|---|---|---|",
    ]
    return "\n".join(lignes + [m.ligne() for m in mesures])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Mesure les modèles installés (n'en télécharge aucun).")
    p.add_argument("--ollama", action="append", default=[], help="modèle de texte d'Ollama (répéter)")
    p.add_argument("--vision", action="append", default=[], help="modèle de vision d'Ollama (répéter)")
    p.add_argument("--hote", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"), help="adresse d'Ollama")
    p.add_argument("--whisper", action="append", default=[], help="dossier d'un modèle faster-whisper (répéter)")
    p.add_argument("--audio", type=Path, help="enregistrement WAV pour la dictée")
    p.add_argument("--nllb", action="append", default=[], help="dossier d'un NLLB en CTranslate2 (répéter)")
    p.add_argument("--materiel", choices=["cpu", "cuda"], default="cuda", help="dictée et traduction (défaut cuda)")
    p.add_argument("--essais", type=int, default=3, help="appels par modèle (défaut 3)")
    a = p.parse_args(argv)
    if not (a.ollama or a.vision or a.whisper or a.nllb):
        p.error("donnez au moins un modèle (--ollama, --vision, --whisper ou --nllb)")
    if a.whisper and (not a.audio or not a.audio.is_file()):
        p.error("--whisper demande --audio avec un fichier WAV existant")
    essais = max(1, a.essais)
    mesures = [Mesure("(avant les mesures)", "Carte graphique", memoire_carte_mo=memoire_carte_mo())]
    for modele in a.ollama:
        mesures.append(mesurer_ollama(a.hote, modele, False, essais))
    for modele in a.vision:
        mesures.append(mesurer_ollama(a.hote, modele, True, essais))
    for dossier in a.whisper:
        mesures.append(mesurer_whisper(dossier, a.audio, a.materiel, essais))
    for dossier in a.nllb:
        mesures.append(mesurer_nllb(dossier, a.materiel, essais))
    print(tableau(mesures))
    return 0


if __name__ == "__main__":
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    sys.exit(main())
