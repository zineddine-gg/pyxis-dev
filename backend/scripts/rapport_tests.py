"""Rapport des tests automatisés en Markdown, à partir du fichier JUnit XML de pytest.

    pytest -q --junitxml=rapport-tests.xml
    python scripts/rapport_tests.py rapport-tests.xml -o rapport-tests.md

Le rapport donne, pour chaque fichier de tests : réussis, échoués, sautés et durée ; puis les totaux, la liste des tests
échoués et celle des tests sautés avec leur raison. Dans la CI (GitHub Actions), il indique aussi le numéro de
l'exécution, la branche et le commit (variables GITHUB_RUN_NUMBER, GITHUB_REF_NAME, GITHUB_SHA).

Suite 2, tâche 17 : le rapport est publié comme artefact de la CI (fichiers rapport-tests.xml et rapport-tests.md).
"""

from __future__ import annotations

import argparse
import os
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Fichier:
    nom: str
    reussis: int = 0
    echoues: int = 0
    sautes: int = 0
    duree: float = 0.0

    @property
    def total(self) -> int:
        return self.reussis + self.echoues + self.sautes


@dataclass
class Resultat:
    fichiers: dict[str, Fichier] = field(default_factory=dict)
    echecs: list[tuple[str, str, str]] = field(default_factory=list)  # (fichier, test, message)
    sautes: list[tuple[str, str, str]] = field(default_factory=list)  # (fichier, test, raison)

    def total(self, attribut: str) -> int | float:
        return sum(getattr(f, attribut) for f in self.fichiers.values())


def fichier_du_test(cas: ET.Element) -> str:
    """Chemin du fichier de tests d'un cas : attribut `file` s'il existe (xunit1), sinon tiré de `classname`
    (« tests.test_auth » ou « tests.test_auth.TestClasse » donnent « tests/test_auth.py »)."""
    if cas.get("file"):
        return cas.get("file", "").replace("\\", "/")
    parties = (cas.get("classname") or "").split(".")
    for i, partie in enumerate(parties):
        if partie.startswith("test_") or partie.endswith("_test"):
            return "/".join(parties[: i + 1]) + ".py"
    return "/".join(parties) + ".py" if parties != [""] else "(sans fichier)"


def _message(element: ET.Element) -> str:
    texte = element.get("message") or (element.text or "")
    texte = " ".join(texte.split())
    return texte[:200] + ("…" if len(texte) > 200 else "")


def lire(chemin: Path | str) -> Resultat:
    racine = ET.parse(chemin).getroot()
    resultat = Resultat()
    for cas in racine.iter("testcase"):
        nom_fichier = fichier_du_test(cas)
        fichier = resultat.fichiers.setdefault(nom_fichier, Fichier(nom_fichier))
        fichier.duree += float(cas.get("time") or 0)
        nom = cas.get("name", "")
        probleme = cas.find("failure")
        if probleme is None:
            probleme = cas.find("error")
        saute = cas.find("skipped")
        if probleme is not None:
            fichier.echoues += 1
            resultat.echecs.append((nom_fichier, nom, _message(probleme)))
        elif saute is not None:
            fichier.sautes += 1
            resultat.sautes.append((nom_fichier, nom, _message(saute)))
        else:
            fichier.reussis += 1
    return resultat


def _duree(secondes: float) -> str:
    return f"{secondes:.1f} s" if secondes < 60 else f"{int(secondes // 60)} min {secondes % 60:04.1f} s"


def markdown(resultat: Resultat, environ: dict[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    lignes = ["# Rapport des tests automatisés (backend)", ""]
    if env.get("GITHUB_RUN_NUMBER"):
        lignes += [
            f"- Exécution de la CI : n° {env['GITHUB_RUN_NUMBER']}",
            f"- Branche : `{env.get('GITHUB_REF_NAME', '')}`",
            f"- Commit : `{env.get('GITHUB_SHA', '')[:7]}`",
            "",
        ]
    total = resultat.total("total")
    reussis, echoues, sautes = resultat.total("reussis"), resultat.total("echoues"), resultat.total("sautes")
    taux = f"{100 * reussis / (total - sautes):.1f} %" if total - sautes else "—"
    lignes += [
        "## Totaux",
        "",
        "| Tests | Réussis | Échoués | Sautés | Taux de réussite (hors sautés) | Durée |",
        "|---:|---:|---:|---:|---:|---:|",
        f"| {total} | {reussis} | {echoues} | {sautes} | {taux} | {_duree(resultat.total('duree'))} |",
        "",
        f"Fichiers de tests : {len(resultat.fichiers)}.",
        "",
        "## Détail par fichier",
        "",
        "| Fichier | Réussis | Échoués | Sautés | Durée |",
        "|---|---:|---:|---:|---:|",
    ]
    for f in sorted(resultat.fichiers.values(), key=lambda x: x.nom):
        lignes.append(f"| `{f.nom}` | {f.reussis} | {f.echoues} | {f.sautes} | {_duree(f.duree)} |")
    lignes += ["", "## Tests échoués", ""]
    if resultat.echecs:
        lignes += ["| Fichier | Test | Message |", "|---|---|---|"]
        lignes += [f"| `{f}` | `{n}` | {m.replace('|', '/')} |" for f, n, m in resultat.echecs]
    else:
        lignes.append("Aucun.")
    lignes += ["", "## Tests sautés", ""]
    if resultat.sautes:
        lignes += ["| Fichier | Test | Raison |", "|---|---|---|"]
        lignes += [f"| `{f}` | `{n}` | {m.replace('|', '/')} |" for f, n, m in resultat.sautes]
    else:
        lignes.append("Aucun.")
    return "\n".join(lignes) + "\n"


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parseur.add_argument("xml", help="fichier JUnit XML produit par pytest --junitxml")
    parseur.add_argument("-o", "--sortie", help="fichier Markdown à écrire (sinon : sortie standard)")
    args = parseur.parse_args(argv)
    texte = markdown(lire(args.xml))
    if args.sortie:
        Path(args.sortie).write_text(texte, encoding="utf-8")
    else:
        sys.stdout.write(texte)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
