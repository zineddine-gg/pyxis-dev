"""Suite 4, tâche 30 : mesure de la capacité du serveur avec le scénario Locust (docs-projet/TESTS_DE_CHARGE.md).

Aucune cible n'est fixée (décision de la suite 4). La capacité mesurée est le plus grand nombre d'utilisateurs
simulés pour lequel, sur tout le palier :
- le 95e centile de toutes les requêtes (ligne « Aggregated » de Locust) reste à 2 000 ms ou moins ;
- les échecs restent à 1 % des requêtes ou moins.
Les paliers sont lancés l'un après l'autre sur le même serveur, préparé une fois par charge/scenario.py ; la série
s'arrête au premier palier qui dépasse l'un des deux seuils.

    export CADM_CHARGE_MOT_DE_PASSE=...  CADM_CHARGE_ESSAI=essai-charge.json
    python -m charge.capacite --host http://127.0.0.1:8000 --paliers 50,100,200,300 --duree 120 --prefixe mesure

Écrit un tableau Markdown (un palier par ligne) ; les chiffres sont ceux mesurés par Locust, sans retouche.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from charge.resume import lire

RACINE = Path(__file__).resolve().parents[1]
SEUIL_P95_MS = 2000.0
SEUIL_ECHECS = 0.01
MONTEE_PAR_SECONDE = 10


@dataclass
class Palier:
    utilisateurs: int
    requetes: int
    echecs: int
    mediane_ms: float
    p95_ms: float
    max_ms: float
    par_seconde: float

    @property
    def taux_echecs(self) -> float:
        return self.echecs / self.requetes if self.requetes else 1.0

    @property
    def tenu(self) -> bool:
        """Palier tenu : 95e centile ≤ 2 s et échecs ≤ 1 % (un palier sans requête n'est pas tenu)."""
        return self.requetes > 0 and self.p95_ms <= SEUIL_P95_MS and self.taux_echecs <= SEUIL_ECHECS


def palier_depuis(chemin: Path, utilisateurs: int) -> Palier:
    ensemble = next((lig for lig in lire(chemin) if lig.nom == "Aggregated"), None)
    if ensemble is None:
        return Palier(utilisateurs, 0, 0, 0.0, 0.0, 0.0, 0.0)
    return Palier(utilisateurs, ensemble.requetes, ensemble.echecs, ensemble.mediane_ms, ensemble.p95_ms,
                  ensemble.max_ms, ensemble.par_seconde)


def capacite(paliers: list[Palier]) -> int:
    """Plus grand nombre d'utilisateurs tenu avant le premier palier qui dépasse (0 si le premier dépasse)."""
    tenue = 0
    for palier in paliers:
        if not palier.tenu:
            break
        tenue = palier.utilisateurs
    return tenue


def tableau(paliers: list[Palier]) -> str:
    entete = ("| Utilisateurs | Requêtes | Échecs | Médiane (ms) | 95e centile (ms) | Maximum (ms) | Requêtes/s | Tenu |\n"
              "|---:|---:|---:|---:|---:|---:|---:|---|")
    lignes = [f"| {p.utilisateurs} | {p.requetes} | {p.echecs} ({p.taux_echecs:.1%}) | {p.mediane_ms:.0f} "
              f"| {p.p95_ms:.0f} | {p.max_ms:.0f} | {p.par_seconde:.1f} | {'oui' if p.tenu else 'non'} |"
              for p in paliers]
    return "\n".join([entete, *lignes])


def lancer_palier(host: str, utilisateurs: int, duree_s: int, prefixe: str) -> Path:
    montee_s = -(-utilisateurs // MONTEE_PAR_SECONDE)
    csv = f"{prefixe}-{utilisateurs}"
    subprocess.run(
        [sys.executable, "-m", "locust", "-f", str(Path(__file__).with_name("locustfile.py")), "--host", host,
         "--headless", "-u", str(utilisateurs), "-r", str(MONTEE_PAR_SECONDE), "--run-time", f"{montee_s + duree_s}s",
         "--csv", csv, "--only-summary"],
        check=False,
        # locustfile.py importe charge.scenario : le dossier backend doit être dans le chemin de Python.
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(RACINE), os.environ.get("PYTHONPATH")]))},
    )
    return Path(f"{csv}_stats.csv")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capacité du serveur par paliers d'utilisateurs simulés.")
    parser.add_argument("--host", default="http://127.0.0.1:8000")
    parser.add_argument("--paliers", default="50,100,200,300,400")
    parser.add_argument("--duree", type=int, default=120, help="secondes au palier, après la montée")
    parser.add_argument("--prefixe", default="capacite")
    parser.add_argument("--sortie", type=Path)
    args = parser.parse_args(argv)
    mesures: list[Palier] = []
    for utilisateurs in (int(x) for x in args.paliers.split(",")):
        palier = palier_depuis(lancer_palier(args.host, utilisateurs, args.duree, args.prefixe), utilisateurs)
        mesures.append(palier)
        print(tableau(mesures), flush=True)
        if not palier.tenu:
            break
    texte = f"{tableau(mesures)}\n\nCapacité mesurée : {capacite(mesures)} utilisateurs simulés.\n"
    if args.sortie:
        args.sortie.write_text(texte, encoding="utf-8")
    print(texte)
    return 0


if __name__ == "__main__":
    sys.exit(main())
