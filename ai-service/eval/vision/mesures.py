"""Mesures de l'analyse des photos (suite 5, tâche 35) : étiquettes, calculs et rapport.

Aucun chiffre n'est écrit à l'avance : tout vient des étiquettes et des réponses du modèle sur le PC de mesure.

Fichier d'étiquettes (CSV, séparateur virgule, UTF-8) :

- `image` : nom du fichier dans le dossier des images (obligatoire) ;
- `source` : `medic` ou `manuel` ;
- `catastrophe` : `oui` (situation de risque visible) ou `non` ;
- `type_medic` : `earthquake`, `fire`, `flood`, `hurricane`, `landslide`, `not_disaster` ou vide ;
- `degats_medic` : `little_or_none`, `mild`, `severe` ou vide ;
- `elements` : éléments vraiment visibles, codes de la liste fermée séparés par `;` ;
- `elements_etiquetes` : éléments qu'une personne a vraiment jugés pour cette image : `tous`, une liste de codes
  séparés par `;`, ou vide (aucun : MEDIC ne dit pas quels éléments sont visibles) ;
- `passage` : `libre`, `gene`, `coupe`, `non_visible` ou vide (pas étiqueté) ;
- `personnes_en_danger` : `oui`, `non` ou vide (pas étiqueté) ;
- `remarque` : texte libre pour la personne qui étiquette (ignoré par les calculs).

Une valeur hors liste arrête la lecture (jamais devinée).
"""

from __future__ import annotations

import csv
import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

ELEMENTS = (
    "feu",
    "fumee",
    "inondation",
    "batiment_effondre",
    "batiment_fissure",
    "route_effondree",
    "route_bloquee",
    "pont_endommage",
    "glissement_terrain",
    "accident_vehicules",
    "arbre_ou_poteau_tombe",
    "pollution_visible",
    "neige_ou_verglas",
)
TYPES_MEDIC = ("earthquake", "fire", "flood", "hurricane", "landslide", "not_disaster")
DEGATS_MEDIC = ("little_or_none", "mild", "severe")
PASSAGES = ("libre", "gene", "coupe", "non_visible")
OUI_NON = ("oui", "non")
COLONNES = (
    "image",
    "source",
    "catastrophe",
    "type_medic",
    "degats_medic",
    "elements",
    "elements_etiquetes",
    "passage",
    "personnes_en_danger",
    "remarque",
)

# Éléments de la liste fermée qu'on s'attend à voir sur une photo d'un type de MEDIC (choix de l'application).
# Un ouragan peut montrer des arbres tombés, de l'eau ou des bâtiments abîmés : les familles se recouvrent.
FAMILLES: dict[str, frozenset[str]] = {
    "earthquake": frozenset({"batiment_effondre", "batiment_fissure", "route_effondree", "pont_endommage"}),
    "fire": frozenset({"feu", "fumee"}),
    "flood": frozenset({"inondation"}),
    "hurricane": frozenset(
        {"arbre_ou_poteau_tombe", "inondation", "batiment_effondre", "batiment_fissure", "route_bloquee"}
    ),
    "landslide": frozenset({"glissement_terrain", "route_effondree", "route_bloquee", "batiment_effondre"}),
}
# Correspondance des dégâts de MEDIC avec `degats_visibles` (choix de l'application).
DEGATS_ATTENDUS = {"little_or_none": "aucun", "mild": "legers", "severe": "importants"}


class EtiquetteInvalide(ValueError):
    pass


@dataclass
class Etiquette:
    image: str
    source: str = "manuel"
    catastrophe: str | None = None
    type_medic: str | None = None
    degats_medic: str | None = None
    elements: frozenset[str] = frozenset()
    elements_etiquetes: frozenset[str] = frozenset()
    passage: str | None = None
    personnes_en_danger: str | None = None


def _choix(ligne: dict, champ: str, valeurs: tuple[str, ...], numero: int) -> str | None:
    valeur = (ligne.get(champ) or "").strip()
    if not valeur:
        return None
    if valeur not in valeurs:
        raise EtiquetteInvalide(f"ligne {numero} : {champ} = {valeur!r} n'est pas dans {', '.join(valeurs)}")
    return valeur


def _codes(ligne: dict, champ: str, numero: int, tous: bool = False) -> frozenset[str]:
    texte = (ligne.get(champ) or "").strip()
    if tous and texte == "tous":
        return frozenset(ELEMENTS)
    codes = {c.strip() for c in texte.split(";") if c.strip()}
    inconnus = sorted(codes - set(ELEMENTS))
    if inconnus:
        raise EtiquetteInvalide(f"ligne {numero} : {champ} contient des codes inconnus : {', '.join(inconnus)}")
    return frozenset(codes)


def lire_etiquettes(chemin: Path) -> dict[str, Etiquette]:
    etiquettes: dict[str, Etiquette] = {}
    with chemin.open(encoding="utf-8", newline="") as fichier:
        for numero, ligne in enumerate(csv.DictReader(fichier), start=2):
            image = (ligne.get("image") or "").strip()
            if not image:
                raise EtiquetteInvalide(f"ligne {numero} : colonne image vide")
            if "/" in image or "\\" in image or image.startswith("."):
                raise EtiquetteInvalide(f"ligne {numero} : nom d'image invalide {image!r}")
            if image in etiquettes:
                raise EtiquetteInvalide(f"ligne {numero} : image {image!r} en double")
            elements = _codes(ligne, "elements", numero)
            etiquetes = _codes(ligne, "elements_etiquetes", numero, tous=True)
            if not elements <= etiquetes and etiquetes:
                raise EtiquetteInvalide(f"ligne {numero} : un élément visible n'est pas dans elements_etiquetes")
            etiquettes[image] = Etiquette(
                image=image,
                source=(ligne.get("source") or "manuel").strip() or "manuel",
                catastrophe=_choix(ligne, "catastrophe", OUI_NON, numero),
                type_medic=_choix(ligne, "type_medic", TYPES_MEDIC, numero),
                degats_medic=_choix(ligne, "degats_medic", DEGATS_MEDIC, numero),
                elements=elements,
                elements_etiquetes=etiquetes if etiquetes else (elements if elements else frozenset()),
                passage=_choix(ligne, "passage", PASSAGES, numero),
                personnes_en_danger=_choix(ligne, "personnes_en_danger", OUI_NON, numero),
            )
    return etiquettes


# ------------------------------------------------------------------------------------------------- calculs


@dataclass
class Compte:
    vrais_positifs: int = 0
    faux_positifs: int = 0
    faux_negatifs: int = 0
    images_jugees: int = 0

    @property
    def precision(self) -> float | None:
        total = self.vrais_positifs + self.faux_positifs
        return self.vrais_positifs / total if total else None

    @property
    def rappel(self) -> float | None:
        total = self.vrais_positifs + self.faux_negatifs
        return self.vrais_positifs / total if total else None

    def en_dict(self) -> dict:
        return {
            "images_jugees": self.images_jugees,
            "vrais_positifs": self.vrais_positifs,
            "faux_positifs": self.faux_positifs,
            "faux_negatifs": self.faux_negatifs,
            "precision": self.precision,
            "rappel": self.rappel,
        }


@dataclass
class Mesures:
    modele: str
    images: int = 0
    analysees: int = 0
    erreurs: dict[str, int] = field(default_factory=dict)
    par_element: dict[str, Compte] = field(default_factory=dict)
    par_type: dict[str, Compte] = field(default_factory=dict)
    fausses_alertes: list[str] = field(default_factory=list)
    fausses_alertes_sures: list[str] = field(default_factory=list)
    sans_catastrophe: int = 0
    catastrophes_manquees: list[dict] = field(default_factory=list)
    catastrophes: int = 0
    catastrophes_sans_analyse: list[str] = field(default_factory=list)
    degats: dict[str, dict[str, int]] = field(default_factory=dict)
    passage: Compte = field(default_factory=Compte)
    danger_manque: list[str] = field(default_factory=list)
    danger_juge: int = 0
    durees_ms: list[int] = field(default_factory=list)
    durees_totales_ms: list[int] = field(default_factory=list)

    def en_dict(self) -> dict:
        def ratio(n: int, d: int) -> float | None:
            return n / d if d else None

        return {
            "modele": self.modele,
            "images": self.images,
            "analysees": self.analysees,
            "erreurs": dict(sorted(self.erreurs.items())),
            "catastrophes_manquees": {
                "nombre": len(self.catastrophes_manquees),
                "sur": self.catastrophes,
                "taux": ratio(len(self.catastrophes_manquees), self.catastrophes),
                "images": self.catastrophes_manquees,
                "catastrophes_sans_analyse": self.catastrophes_sans_analyse,
            },
            "fausses_alertes": {
                "nombre": len(self.fausses_alertes),
                "nombre_confiance_moyenne_ou_forte": len(self.fausses_alertes_sures),
                "sur": self.sans_catastrophe,
                "taux": ratio(len(self.fausses_alertes), self.sans_catastrophe),
                "images": self.fausses_alertes,
            },
            "par_type_medic": {k: v.en_dict() for k, v in sorted(self.par_type.items())},
            "par_element": {k: v.en_dict() for k, v in self.par_element.items() if v.images_jugees},
            "degats": self.degats,
            "passage": {"juges": self.passage.images_jugees, "justes": self.passage.vrais_positifs},
            "personnes_en_danger": {"jugees": self.danger_juge, "danger_manque": self.danger_manque},
            "temps_par_photo_ms": _stats(self.durees_ms),
            "temps_total_par_photo_ms": _stats(self.durees_totales_ms),
        }


def _stats(valeurs: list[int]) -> dict | None:
    if not valeurs:
        return None
    triees = sorted(valeurs)
    p95 = triees[min(len(triees) - 1, max(0, round(0.95 * len(triees)) - 1))]
    return {
        "nombre": len(triees),
        "moyenne": round(statistics.fmean(triees)),
        "mediane": round(statistics.median(triees)),
        "p95": p95,
        "max": triees[-1],
    }


def _vus(analyse: dict, confiance_min: tuple[str, ...] = ("forte", "moyenne", "faible")) -> set[str]:
    return {e["element"] for e in analyse.get("elements", []) if e.get("confiance") in confiance_min}


def calculer(modele: str, etiquettes: dict[str, Etiquette], resultats: dict[str, dict]) -> Mesures:
    """`resultats` : par image, {"statut": "ok" | "erreur", "analyse": {...}, "erreur": code, "duree_ms",
    "duree_totale_ms"}. Les images sans résultat comptent comme non analysées."""
    m = Mesures(modele=modele, images=len(etiquettes))
    m.par_element = {e: Compte() for e in ELEMENTS}
    for image, etiquette in etiquettes.items():
        resultat = resultats.get(image)
        catastrophe = etiquette.catastrophe == "oui"
        if catastrophe:
            m.catastrophes += 1
        if etiquette.catastrophe == "non":
            m.sans_catastrophe += 1
        if resultat is None or resultat.get("statut") != "ok":
            code = (resultat or {}).get("erreur") or "non_analysee"
            m.erreurs[code] = m.erreurs.get(code, 0) + 1
            if catastrophe:
                m.catastrophes_sans_analyse.append(image)
            continue
        m.analysees += 1
        analyse = resultat["analyse"]
        vus = _vus(analyse)
        if resultat.get("duree_ms") is not None:
            m.durees_ms.append(int(resultat["duree_ms"]))
        if resultat.get("duree_totale_ms") is not None:
            m.durees_totales_ms.append(int(resultat["duree_totale_ms"]))

        # Le plus grave : une catastrophe vue comme « rien » (aucun élément ou hors sujet).
        if catastrophe and (not vus or analyse.get("hors_sujet")):
            m.catastrophes_manquees.append(
                {
                    "image": image,
                    "type_medic": etiquette.type_medic,
                    "degats_medic": etiquette.degats_medic,
                    "description": analyse.get("description", ""),
                }
            )
        if etiquette.catastrophe == "non" and vus:
            m.fausses_alertes.append(image)
            if _vus(analyse, ("forte", "moyenne")):
                m.fausses_alertes_sures.append(image)

        for element in etiquette.elements_etiquetes:
            compte = m.par_element[element]
            compte.images_jugees += 1
            vrai, predit = element in etiquette.elements, element in vus
            compte.vrais_positifs += vrai and predit
            compte.faux_positifs += (not vrai) and predit
            compte.faux_negatifs += vrai and not predit

        if etiquette.type_medic:
            for type_medic, famille in FAMILLES.items():
                compte = m.par_type.setdefault(type_medic, Compte())
                compte.images_jugees += etiquette.type_medic == type_medic
                vrai, predit = etiquette.type_medic == type_medic, bool(vus & famille)
                compte.vrais_positifs += vrai and predit
                compte.faux_positifs += (not vrai) and predit
                compte.faux_negatifs += vrai and not predit

        if etiquette.degats_medic:
            ligne = m.degats.setdefault(etiquette.degats_medic, {})
            obtenu = analyse.get("degats_visibles", "?")
            ligne[obtenu] = ligne.get(obtenu, 0) + 1

        if etiquette.passage:
            m.passage.images_jugees += 1
            m.passage.vrais_positifs += analyse.get("passage") == etiquette.passage

        if etiquette.personnes_en_danger:
            m.danger_juge += 1
            if etiquette.personnes_en_danger == "oui" and analyse.get("personnes_en_danger") == "non":
                m.danger_manque.append(image)
    return m


# ------------------------------------------------------------------------------------------------- rapport


def _pc(valeur: float | None) -> str:
    return "—" if valeur is None else f"{100 * valeur:.1f} %"


def rapport_markdown(toutes: list[Mesures], contexte: dict) -> str:
    lignes = [
        "# Mesure de l'analyse des photos",
        "",
        f"Date : {contexte.get('date', '—')}. Images : {contexte.get('images', '—')}. "
        f"Étiquettes : `{contexte.get('etiquettes', '—')}`.",
        "",
        "Chiffres calculés par `ai-service/eval/vision/evaluer.py` sur ce jeu d'images seulement ; ils ne disent rien "
        "des photos réelles des citoyens tant qu'elles n'ont pas été mesurées.",
        "",
    ]
    if contexte.get("faux_modele"):
        lignes += [
            "**Faux modèle : ces chiffres ne mesurent rien.** Ils servent seulement à vérifier que le script marche "
            "sans carte graphique. Ne jamais les présenter comme une précision de l'IA.",
            "",
        ]
    lignes += [
        "## Comparaison",
        "",
        "| Modèle | Analysées | Catastrophes manquées | Fausses alertes | Temps médian | Temps p95 | Erreurs |",
        "|---|---|---|---|---|---|---|",
    ]
    for m in toutes:
        d = m.en_dict()
        temps = d["temps_par_photo_ms"] or {}
        lignes.append(
            f"| `{m.modele}` | {m.analysees} / {m.images} "
            f"| {len(m.catastrophes_manquees)} / {m.catastrophes} ({_pc(d['catastrophes_manquees']['taux'])}) "
            f"| {len(m.fausses_alertes)} / {m.sans_catastrophe} ({_pc(d['fausses_alertes']['taux'])}) "
            f"| {temps.get('mediane', '—')} ms | {temps.get('p95', '—')} ms "
            f"| {sum(m.erreurs.values())} |"
        )
    for m in toutes:
        d = m.en_dict()
        lignes += ["", f"## `{m.modele}`", "", "### Catastrophes manquées (le plus grave)", ""]
        if m.catastrophes_manquees:
            lignes += ["| Image | Type MEDIC | Dégâts MEDIC |", "|---|---|---|"]
            lignes += [
                f"| `{c['image']}` | {c['type_medic'] or '—'} | {c['degats_medic'] or '—'} |"
                for c in m.catastrophes_manquees
            ]
        else:
            lignes.append("Aucune parmi les images analysées.")
        if m.catastrophes_sans_analyse:
            lignes += ["", f"Catastrophes non analysées (erreur) : {len(m.catastrophes_sans_analyse)}."]
        lignes += [
            "",
            "### Fausses alertes",
            "",
            f"Images sans catastrophe où le modèle voit au moins un élément : {len(m.fausses_alertes)} sur "
            f"{m.sans_catastrophe} ; avec une confiance moyenne ou forte : {len(m.fausses_alertes_sures)}.",
            "",
            "### Par type de MEDIC (au moins un élément de la famille vu)",
            "",
            "Les familles se recouvrent (un ouragan peut montrer de l'eau ou des arbres tombés) : la précision par "
            "type est indicative. Correspondance type → éléments : `FAMILLES` dans `mesures.py` (choix de "
            "l'application).",
            "",
            "| Type | Images | Précision | Rappel |",
            "|---|---|---|---|",
        ]
        for type_medic, c in sorted(m.par_type.items()):
            lignes.append(f"| {type_medic} | {c.images_jugees} | {_pc(c.precision)} | {_pc(c.rappel)} |")
        lignes += ["", "### Par élément (images étiquetées à la main seulement)", ""]
        juges = {k: v for k, v in m.par_element.items() if v.images_jugees}
        if juges:
            lignes += [
                "| Élément | Images jugées | VP | FP | FN | Précision | Rappel |",
                "|---|---|---|---|---|---|---|",
            ]
            for element, c in juges.items():
                lignes.append(
                    f"| {element} | {c.images_jugees} | {c.vrais_positifs} | {c.faux_positifs} | {c.faux_negatifs} "
                    f"| {_pc(c.precision)} | {_pc(c.rappel)} |"
                )
        else:
            lignes.append(
                "Aucune image n'a d'éléments étiquetés à la main : précision et rappel par élément non mesurés."
            )
        if m.degats:
            lignes += ["", "### Dégâts (MEDIC → réponse du modèle)", ""]
            colonnes = ["aucun", "legers", "importants", "impossible_a_dire"]
            lignes += ["| MEDIC | " + " | ".join(colonnes) + " |", "|---" * (len(colonnes) + 1) + "|"]
            for niveau in DEGATS_MEDIC:
                if niveau in m.degats:
                    ligne = m.degats[niveau]
                    lignes.append(f"| {niveau} | " + " | ".join(str(ligne.get(c, 0)) for c in colonnes) + " |")
        lignes += [
            "",
            "### Passage et personnes en danger",
            "",
            f"Passage juste : {m.passage.vrais_positifs} sur {m.passage.images_jugees} images étiquetées. "
            f"Personnes en danger étiquetées : {m.danger_juge} ; danger vu « non » à tort : {len(m.danger_manque)}.",
            "",
            "### Temps par photo",
            "",
            f"Modèle seul : {_temps(d['temps_par_photo_ms'])}. Avec l'envoi et la préparation : "
            f"{_temps(d['temps_total_par_photo_ms'])}.",
            "",
            "### Erreurs",
            "",
            ", ".join(f"{code} : {n}" for code, n in sorted(m.erreurs.items())) or "Aucune.",
        ]
    return "\n".join(lignes) + "\n"


def _temps(stats: dict | None) -> str:
    if not stats:
        return "—"
    return f"moyenne {stats['moyenne']} ms, médiane {stats['mediane']} ms, p95 {stats['p95']} ms, max {stats['max']} ms"


def ecrire_rapports(toutes: list[Mesures], contexte: dict, dossier: Path) -> tuple[Path, Path]:
    dossier.mkdir(parents=True, exist_ok=True)
    md = dossier / "rapport.md"
    js = dossier / "rapport.json"
    md.write_text(rapport_markdown(toutes, contexte), encoding="utf-8")
    js.write_text(
        json.dumps({"contexte": contexte, "modeles": [m.en_dict() for m in toutes]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return md, js
