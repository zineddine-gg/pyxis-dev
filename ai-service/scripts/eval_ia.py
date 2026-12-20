#!/usr/bin/env python3
"""Lien d'exécution pour eval_ia.py depuis ai-service/scripts/."""

import os
import sys
from pathlib import Path

# Se positionner à la racine du projet
root_dir = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(root_dir))
os.chdir(root_dir)

import eval_ia

if __name__ == "__main__":
    eval_ia.main()
