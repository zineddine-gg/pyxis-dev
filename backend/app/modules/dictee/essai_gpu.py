"""Essai de la carte graphique pour la dictée, lancé dans un processus à part par gpu.py (jamais importé par l'API).

Charge le modèle Whisper donné sur CUDA, puis calcule une passe sur une seconde de son. Code de sortie 0 : la carte
marche. Le processus parent l'arrête s'il dépasse le délai (pilote ou bibliothèque qui bloque).
Usage : python essai_gpu.py <dossier du modèle> <type de calcul>
"""

import sys


def main(dossier: str, type_calcul: str) -> int:
    import ctranslate2
    import numpy as np
    from faster_whisper import WhisperModel

    modele = WhisperModel(dossier, device="cuda", compute_type=type_calcul, local_files_only=True)
    t = np.arange(16000, dtype=np.float32) / 16000
    son = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    segments, _ = modele.transcribe(son, language="fr", beam_size=1, vad_filter=False, without_timestamps=True)
    list(segments)  # le calcul se fait pendant cette lecture
    print(f"{ctranslate2.get_cuda_device_count()} carte(s), {type_calcul}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "int8_float16"))
