"""Préparer un échantillon de MEDIC pour la mesure (suite 5, tâche 35).

MEDIC (https://crisisnlp.qcri.org/medic/) : environ 71 000 images de catastrophes tirées des réseaux sociaux, avec un
type (séisme, feu, inondation, ouragan, glissement de terrain, pas de catastrophe, autre) et un niveau de dégâts.
Licence annoncée : CC BY-NC-SA 4.0 (fichier LICENSE_CC_BY_NC_SA_4.0.txt du dépôt github.com/firojalam/medic) :
usage non commercial, attribution, partage dans les mêmes conditions.

**Aucune image de MEDIC n'entre dans le dépôt.** Ce script refuse d'écrire dans un dossier suivi par git. Il copie
l'échantillon dans un dossier à part, sur le PC de mesure, avec un fichier `etiquettes.csv` au format de `mesures.py`.

Étapes, sur le PC de mesure :

    # 1. télécharger et décompresser MEDIC (environ 11 Go), hors du dépôt
    curl -LO https://crisisnlp.qcri.org/data/medic/MEDIC.tar.gz && tar xzf MEDIC.tar.gz -C ~/cadm-eval/
    # 2. tirer l'échantillon (300 images : 50 par type, toujours les mêmes grâce à la graine)
    python eval/vision/preparer_medic.py --medic ~/cadm-eval/MEDIC --sortie ~/cadm-eval/medic

Ce que MEDIC ne permet **pas** de mesurer est affiché à la fin et écrit dans `A_ETIQUETER_A_LA_MAIN.md`.
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ICI = Path(__file__).resolve().parent
if str(ICI) not in sys.path:
    sys.path.insert(0, str(ICI))

from mesures import COLONNES  # noqa: E402

# Types retenus (« Other disaster » est trop vague pour être comparé à nos éléments).
TYPES = ("Earthquake", "Fire", "Flood", "Hurricane", "Landslide", "Not disaster")
CODE_TYPE = {
    "Earthquake": "earthquake",
    "Fire": "fire",
    "Flood": "flood",
    "Hurricane": "hurricane",
    "Landslide": "landslide",
    "Not disaster": "not_disaster",
}
CODE_DEGATS = {
    "Little or no damage": "little_or_none",
    "Mild damage": "mild",
    "Severe damage": "severe",
}

NON_MESURABLE = """# Ce que MEDIC ne permet pas de mesurer

MEDIC donne pour chaque image un **type de catastrophe** et un **niveau de dégâts**. Il ne dit pas quels éléments
sont visibles. La mesure sur MEDIC répond donc à deux questions seulement :

- le modèle voit-il une situation de risque quand il y en a une (catastrophes manquées), et n'en voit-il pas quand
  il n'y en a pas (fausses alertes) ;
- les éléments trouvés sont-ils de la bonne famille (un feu pour « Fire », de l'eau pour « Flood »…) et le niveau de
  dégâts est-il cohérent.

À étiqueter à la main (colonnes du fichier CSV laissées vides par ce script ; format dans `mesures.py`) :

1. **Éléments précis** (`elements`, et `elements_etiquetes` pour dire lesquels ont été jugés) :
   `batiment_fissure` ou `batiment_effondre`, `fumee` seule, etc.
2. **Passage** (`passage`) : route coupée, gênée ou libre. MEDIC n'en dit rien, c'est pourtant l'information
   la plus utile aux secours.
3. **Personnes visibles et en danger** (`personnes_en_danger`).
4. **Éléments absents de MEDIC** : `route_effondree`, `route_bloquee`, `pont_endommage`, `accident_vehicules`,
   `arbre_ou_poteau_tombe`, `pollution_visible`, `neige_ou_verglas`. Il faut des photos à part, de préférence prises
   en Algérie (routes de montagne, oueds en crue, neige en Kabylie).
5. **Pièges** : feu de cuisine, barbecue, coucher de soleil, brouillard, route en travaux. MEDIC en contient peu ;
   ajoutez-en avec `catastrophe=non`, `source=manuel` et le mot « piège » dans `remarque`.
6. **Ouragans** : rares en Algérie. Ils servent ici de dégâts de vent et d'inondation ; ne pas en tirer de conclusion
   sur nos types.
7. **Images de réseaux sociaux** : montages, textes incrustés, photos d'écran. Une photo de citoyen prise sur place
   ressemble peu à cela ; la mesure sur MEDIC est une première idée, pas une preuve.

Choix de l'application (à valider) : correspondance type MEDIC → éléments attendus, dans `mesures.py` (`FAMILLES`).
"""


def dans_un_depot_git(dossier: Path) -> bool:
    dossier = dossier.resolve()
    existant = dossier
    while not existant.exists():
        existant = existant.parent
    try:
        sortie = subprocess.run(
            ["git", "-C", str(existant), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:  # pas de git sur la machine : on vérifie seulement la présence d'un dossier .git
        return any((p / ".git").exists() for p in [existant, *existant.parents])
    return sortie.stdout.strip() == "true"


def lire_medic(racine: Path, partie: str) -> list[dict[str, str]]:
    fichier = racine / f"MEDIC_{partie}.tsv"
    if not fichier.is_file():
        raise SystemExit(f"Fichier introuvable : {fichier} (attendu après décompression de MEDIC.tar.gz)")
    with fichier.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def tirer(lignes: list[dict[str, str]], par_type: int, graine: int) -> list[dict[str, str]]:
    groupes: dict[str, list[dict[str, str]]] = defaultdict(list)
    for ligne in lignes:
        if ligne.get("disaster_types") in TYPES:
            groupes[ligne["disaster_types"]].append(ligne)
    hasard = random.Random(graine)
    choisis = []
    for type_ in TYPES:
        groupe = sorted(groupes[type_], key=lambda ligne: ligne["image_id"])
        hasard.shuffle(groupe)
        choisis.extend(groupe[:par_type])
    return choisis


def etiquette(ligne: dict[str, str], nom: str) -> dict[str, str]:
    type_ = CODE_TYPE[ligne["disaster_types"]]
    return {
        "image": nom,
        "source": "medic",
        "catastrophe": "non" if type_ == "not_disaster" else "oui",
        "type_medic": type_,
        "degats_medic": CODE_DEGATS.get(ligne.get("damage_severity", ""), ""),
        "elements": "",
        "elements_etiquetes": "",
        "passage": "",
        "personnes_en_danger": "",
        "remarque": f"MEDIC {ligne.get('event_name', '')}".strip(),
    }


def principal(arguments: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description="Échantillon de MEDIC pour la mesure (hors du dépôt).")
    parseur.add_argument("--medic", type=Path, required=True, help="dossier MEDIC décompressé")
    parseur.add_argument("--sortie", type=Path, required=True, help="dossier de l'échantillon (hors du dépôt)")
    parseur.add_argument("--par-type", type=int, default=50, help="images par type (6 types ; 50 → 300 images)")
    parseur.add_argument("--partie", default="test", choices=("train", "dev", "test"))
    parseur.add_argument("--graine", type=int, default=2026)
    args = parseur.parse_args(arguments)

    if dans_un_depot_git(args.sortie):
        parseur.error("le dossier de sortie est dans un dépôt git : les images de MEDIC ne doivent pas y entrer")
    choisis = tirer(lire_medic(args.medic, args.partie), args.par_type, args.graine)
    images = args.sortie / "images"
    images.mkdir(parents=True, exist_ok=True)
    lignes, manquantes = [], 0
    for ligne in choisis:
        source = args.medic / ligne["image_path"]
        if not source.is_file():
            manquantes += 1
            continue
        nom = f"{CODE_TYPE[ligne['disaster_types']]}_{ligne['image_id']}{source.suffix.lower()}"
        shutil.copyfile(source, images / nom)
        lignes.append(etiquette(ligne, nom))
    with (args.sortie / "etiquettes.csv").open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES)
        ecrivain.writeheader()
        ecrivain.writerows(lignes)
    (args.sortie / "A_ETIQUETER_A_LA_MAIN.md").write_text(NON_MESURABLE, encoding="utf-8")
    (args.sortie / "LICENCE_MEDIC.txt").write_text(
        "Images tirées de MEDIC (Alam et al., CrisisNLP, QCRI), licence CC BY-NC-SA 4.0 : usage non commercial,\n"
        "attribution, partage dans les mêmes conditions. Ne pas copier ces images dans le dépôt de CADM.\n",
        encoding="utf-8",
    )
    print(f"{len(lignes)} images copiées dans {images} ({manquantes} introuvables).")
    print(NON_MESURABLE)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
