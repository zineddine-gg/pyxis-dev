"""Suite 3, tâche 23 : résumé des mesures d'un essai Locust (fichier `<préfixe>_stats.csv` de `--csv`).

    python charge/resume.py essai_stats.csv [--max-echecs 0] [--sortie resume.md]

Écrit un tableau Markdown (requêtes, échecs, médiane, 95e centile, maximum en millisecondes, requêtes par seconde)
et sort avec le code 1 si une ligne dépasse le nombre d'échecs permis. Les chiffres sont ceux mesurés par Locust,
sans retouche.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Ligne:
    type: str
    nom: str
    requetes: int
    echecs: int
    mediane_ms: float
    p95_ms: float
    max_ms: float
    par_seconde: float


def _nombre(valeur: str) -> float:
    return float(valeur) if valeur not in ("", "N/A") else 0.0


def lire(chemin: Path) -> list[Ligne]:
    with Path(chemin).open(encoding="utf-8", newline="") as f:
        return [Ligne(type=r["Type"], nom=r["Name"], requetes=int(r["Request Count"]),
                      echecs=int(r["Failure Count"]), mediane_ms=_nombre(r["Median Response Time"]),
                      p95_ms=_nombre(r["95%"]), max_ms=_nombre(r["Max Response Time"]),
                      par_seconde=_nombre(r["Requests/s"]))
                for r in csv.DictReader(f)]


def _ms(valeur: float) -> str:
    return f"{valeur:.0f}"


def tableau(lignes: list[Ligne]) -> str:
    entete = ("| Type | Requête | Nombre | Échecs | Médiane (ms) | 95e centile (ms) | Maximum (ms) | Requêtes/s |\n"
              "|---|---|---:|---:|---:|---:|---:|---:|")
    corps = [f"| {lig.type} | {lig.nom} | {lig.requetes} | {lig.echecs} | {_ms(lig.mediane_ms)} | {_ms(lig.p95_ms)} "
             f"| {_ms(lig.max_ms)} | {lig.par_seconde:.1f} |" for lig in lignes]
    return "\n".join([entete, *corps])


def ecarts(lignes: list[Ligne], max_echecs: int) -> list[str]:
    return [f"{lig.nom} : {lig.echecs} échec(s) sur {lig.requetes}" for lig in lignes
            if lig.nom != "Aggregated" and lig.echecs > max_echecs]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Résumé des mesures d'un essai Locust.")
    parser.add_argument("stats", type=Path)
    parser.add_argument("--max-echecs", type=int, default=0)
    parser.add_argument("--sortie", type=Path)
    args = parser.parse_args(argv)
    lignes = lire(args.stats)
    texte = tableau(lignes)
    if args.sortie:
        args.sortie.write_text(texte + "\n", encoding="utf-8")
    print(texte)
    problemes = ecarts(lignes, args.max_echecs)
    for probleme in problemes:
        print(f"Trop d'échecs : {probleme}", file=sys.stderr)
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
