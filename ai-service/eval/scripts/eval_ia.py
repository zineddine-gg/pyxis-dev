#!/usr/bin/env python3
"""Point d'entrée du script de mesure depuis ai-service/eval/scripts/.

Le script de mesure officiel reste `eval_ia.py` à la racine du dépôt. Ce point
d'entrée le réutilise tel quel et fixe par défaut les jeux de données sur
`ai-service/eval/data/` ainsi que les rapports sur `ai-service/eval/results/`.

Utilisation (depuis la racine du dépôt) :
  python ai-service/eval/scripts/eval_ia.py
  python ai-service/eval/scripts/eval_ia.py --base-url http://localhost:8001 -v
  python ai-service/eval/scripts/eval_ia.py --in-process

Toutes les options du script d'origine restent disponibles ; les chemins
passés explicitement sont prioritaires sur les valeurs par défaut.
"""

import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = EVAL_DIR.parents[1]
sys.path.insert(0, str(ROOT_DIR))

import eval_ia  # noqa: E402  (import après ajustement de sys.path)


def _option_presente(argv: list[str], option: str) -> bool:
    return option in argv or any(arg.startswith(f"{option}=") for arg in argv)


def main() -> None:
    argv = list(sys.argv[1:])
    valeurs_par_defaut = {
        "--questions": EVAL_DIR / "data" / "questions_benchmark.json",
        "--signalements": EVAL_DIR / "data" / "signalements_eval.json",
        "--output-json": EVAL_DIR / "results" / "v0.6.json",
        "--output-md": EVAL_DIR / "results" / "v0.6.md",
    }
    for option, chemin in valeurs_par_defaut.items():
        if not _option_presente(argv, option):
            argv.extend([option, str(chemin)])

    sys.argv = [sys.argv[0], *argv]
    eval_ia.main()


if __name__ == "__main__":
    main()
