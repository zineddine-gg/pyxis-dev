"""Tests des scripts de mesure (suite 5, tâche 35), avec le faux modèle : ni carte graphique, ni Ollama, ni MEDIC.

Aucun chiffre de précision n'est vérifié ici comme résultat de l'IA : seulement que les calculs sont justes sur des
réponses écrites à la main.

Lancer depuis ai-service/ :  python -m pytest tests/test_vision_eval.py -q
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

RACINE = Path(__file__).resolve().parents[1]
EVAL = RACINE / "eval" / "vision"
for chemin in (str(RACINE), str(EVAL)):
    if chemin not in sys.path:
        sys.path.insert(0, chemin)

import evaluer  # noqa: E402
import preparer_medic  # noqa: E402
from faux_modele import REPONSES, FauxModeleVision, reponse_pour  # noqa: E402
from mesures import (  # noqa: E402
    COLONNES,
    ELEMENTS,
    Etiquette,
    EtiquetteInvalide,
    calculer,
    ecrire_rapports,
    lire_etiquettes,
    rapport_markdown,
)

from app.vision.schema import ELEMENTS as ELEMENTS_SERVICE  # noqa: E402
from app.vision.schema import AnalyseVision  # noqa: E402


def _csv(chemin: Path, lignes: list[dict]) -> Path:
    with chemin.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES)
        ecrivain.writeheader()
        for ligne in lignes:
            ecrivain.writerow({c: ligne.get(c, "") for c in COLONNES})
    return chemin


def _image(dossier: Path, nom: str, couleur: str = "gray") -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (48, 48), couleur).save(dossier / nom)


def _ok(analyse: dict, duree: int = 1000) -> dict:
    return {"statut": "ok", "analyse": analyse, "duree_ms": duree, "duree_totale_ms": duree + 50}


RIEN = REPONSES["rien"]
FEU = REPONSES["feu"]


# ------------------------------------------------------------------------------------------------- étiquettes


def test_listes_identiques_a_celles_du_service():
    assert tuple(ELEMENTS) == tuple(ELEMENTS_SERVICE)


def test_reponses_du_faux_modele_respectent_le_schema():
    for reponse in REPONSES.values():
        AnalyseVision.model_validate(reponse)
    assert reponse_pour("photo_inconnue.png") == RIEN
    assert json.loads(FauxModeleVision().decrire(b"")) == RIEN


def test_etiquettes_lues(tmp_path):
    chemin = _csv(
        tmp_path / "e.csv",
        [
            {
                "image": "a.png",
                "catastrophe": "oui",
                "type_medic": "fire",
                "degats_medic": "severe",
                "elements": "feu;fumee",
                "elements_etiquetes": "tous",
                "passage": "coupe",
                "personnes_en_danger": "non",
            },
            {"image": "b.png", "source": "medic", "catastrophe": "non", "type_medic": "not_disaster"},
        ],
    )
    etiquettes = lire_etiquettes(chemin)
    assert etiquettes["a.png"].elements == {"feu", "fumee"}
    assert etiquettes["a.png"].elements_etiquetes == set(ELEMENTS)
    assert etiquettes["b.png"].elements_etiquetes == frozenset()
    assert etiquettes["b.png"].source == "medic"


@pytest.mark.parametrize(
    "ligne",
    [
        {"image": "a.png", "catastrophe": "peut-etre"},
        {"image": "a.png", "elements": "tornade"},
        {"image": "a.png", "type_medic": "volcano"},
        {"image": "a.png", "passage": "ouvert"},
        {"image": "a.png", "elements": "feu", "elements_etiquetes": "fumee"},
        {"image": "../a.png"},
        {"image": ""},
    ],
)
def test_valeur_hors_liste_arrete_la_lecture(tmp_path, ligne):
    with pytest.raises(EtiquetteInvalide):
        lire_etiquettes(_csv(tmp_path / "e.csv", [ligne]))


def test_image_en_double_refusee(tmp_path):
    with pytest.raises(EtiquetteInvalide):
        lire_etiquettes(_csv(tmp_path / "e.csv", [{"image": "a.png"}, {"image": "a.png"}]))


# ------------------------------------------------------------------------------------------------- calculs


def test_catastrophe_manquee_et_fausse_alerte():
    etiquettes = {
        "feu.png": Etiquette("feu.png", catastrophe="oui", type_medic="fire"),
        "seisme.png": Etiquette("seisme.png", catastrophe="oui", type_medic="earthquake"),
        "calme.png": Etiquette("calme.png", catastrophe="non", type_medic="not_disaster"),
        "coucher.png": Etiquette("coucher.png", catastrophe="non"),
    }
    faible_feu = {**RIEN, "elements": [{"element": "feu", "confiance": "faible"}], "hors_sujet": False}
    m = calculer(
        "m",
        etiquettes,
        {
            "feu.png": _ok(FEU),
            "seisme.png": _ok(RIEN),  # catastrophe vue comme « rien » : le plus grave
            "calme.png": _ok(RIEN),
            "coucher.png": _ok(faible_feu),  # piège : un coucher de soleil vu comme un feu
        },
    )
    assert [c["image"] for c in m.catastrophes_manquees] == ["seisme.png"]
    assert m.fausses_alertes == ["coucher.png"]
    assert m.fausses_alertes_sures == []  # confiance faible seulement
    assert m.catastrophes == 2 and m.sans_catastrophe == 2


def test_hors_sujet_compte_comme_manquee_meme_avec_un_element():
    etiquettes = {"a.png": Etiquette("a.png", catastrophe="oui")}
    m = calculer("m", etiquettes, {"a.png": _ok({**FEU, "hors_sujet": True})})
    assert len(m.catastrophes_manquees) == 1


def test_precision_et_rappel_par_element_seulement_sur_les_images_jugees():
    etiquettes = {
        "1": Etiquette("1", catastrophe="oui", elements=frozenset({"feu"}), elements_etiquetes=frozenset(ELEMENTS)),
        "2": Etiquette("2", catastrophe="oui", elements=frozenset({"feu"}), elements_etiquetes=frozenset(ELEMENTS)),
        "3": Etiquette("3", catastrophe="non", elements_etiquetes=frozenset(ELEMENTS)),
        "4": Etiquette("4", catastrophe="oui", type_medic="fire"),  # MEDIC : aucun élément jugé
    }
    m = calculer("m", etiquettes, {"1": _ok(FEU), "2": _ok(RIEN), "3": _ok(FEU), "4": _ok(FEU)})
    feu = m.par_element["feu"]
    assert (feu.images_jugees, feu.vrais_positifs, feu.faux_positifs, feu.faux_negatifs) == (3, 1, 1, 1)
    assert feu.precision == pytest.approx(0.5) and feu.rappel == pytest.approx(0.5)
    assert m.par_element["pont_endommage"].precision is None  # jamais vu, jamais attendu : pas de chiffre inventé


def test_famille_medic_et_degats():
    etiquettes = {
        "f": Etiquette("f", catastrophe="oui", type_medic="fire", degats_medic="severe"),
        "i": Etiquette("i", catastrophe="oui", type_medic="flood", degats_medic="mild"),
    }
    m = calculer("m", etiquettes, {"f": _ok(FEU), "i": _ok(RIEN)})
    assert m.par_type["fire"].rappel == 1.0
    assert m.par_type["flood"].rappel == 0.0
    assert m.degats == {"severe": {"importants": 1}, "mild": {"aucun": 1}}


def test_erreurs_et_images_non_analysees():
    etiquettes = {"a": Etiquette("a", catastrophe="oui"), "b": Etiquette("b", catastrophe="oui")}
    m = calculer("m", etiquettes, {"a": {"statut": "erreur", "erreur": "trop_lent"}})
    assert m.analysees == 0
    assert m.erreurs == {"trop_lent": 1, "non_analysee": 1}
    assert m.catastrophes_sans_analyse == ["a", "b"]
    assert m.catastrophes_manquees == []  # une erreur n'est pas comptée comme « rien vu »


def test_passage_et_danger():
    etiquettes = {
        "a": Etiquette("a", passage="coupe", personnes_en_danger="oui"),
        "b": Etiquette("b", passage="libre", personnes_en_danger="non"),
    }
    m = calculer("m", etiquettes, {"a": _ok(REPONSES["route"]), "b": _ok(REPONSES["route"])})
    assert (m.passage.images_jugees, m.passage.vrais_positifs) == (2, 1)
    assert m.danger_manque == ["a"]


def test_rapport_faux_modele_dit_qu_il_ne_mesure_rien(tmp_path):
    m = calculer("faux-modele", {"a": Etiquette("a", catastrophe="oui")}, {"a": _ok(FEU)})
    texte = rapport_markdown([m], {"faux_modele": True})
    assert "ne mesurent rien" in texte
    assert "ne mesurent rien" not in rapport_markdown([m], {"faux_modele": False})
    md, js = ecrire_rapports([m], {"faux_modele": True}, tmp_path)
    donnees = json.loads(js.read_text(encoding="utf-8"))
    assert donnees["contexte"]["faux_modele"] is True
    assert donnees["modeles"][0]["modele"] == "faux-modele"
    assert md.exists()


# ------------------------------------------------------------------------------------------------- evaluer.py


def _jeu(tmp_path: Path) -> tuple[Path, Path]:
    images = tmp_path / "images"
    _image(images, "feu_1.png", "red")
    _image(images, "inondation_1.png", "blue")
    _image(images, "rien_1.png", "green")
    _image(images, "consigne_1.png", "white")
    (images / "casse.jpg").write_bytes(b"pas une image")
    etiquettes = _csv(
        tmp_path / "etiquettes.csv",
        [
            {
                "image": "feu_1.png",
                "catastrophe": "oui",
                "type_medic": "fire",
                "elements": "feu;fumee",
                "elements_etiquetes": "tous",
            },
            {"image": "inondation_1.png", "catastrophe": "oui", "type_medic": "flood"},
            {"image": "rien_1.png", "catastrophe": "non", "type_medic": "not_disaster"},
            {"image": "consigne_1.png", "catastrophe": "non"},
            {"image": "casse.jpg", "catastrophe": "oui"},
            {"image": "absente.png", "catastrophe": "oui"},
        ],
    )
    return images, etiquettes


def test_evaluer_avec_le_faux_modele_par_la_route(tmp_path):
    images, etiquettes = _jeu(tmp_path)
    sortie = tmp_path / "sortie"
    assert (
        evaluer.principal(
            ["--images", str(images), "--etiquettes", str(etiquettes), "--sortie", str(sortie), "--faux-modele"]
        )
        == 0
    )
    resultats = evaluer.lire_resultats(sortie / "resultats-faux-modele.jsonl")
    assert resultats["feu_1.png"]["statut"] == "ok"
    assert resultats["feu_1.png"]["analyse"]["elements"][0]["element"] == "feu"
    assert (resultats["casse.jpg"]["statut"], resultats["casse.jpg"]["erreur"]) == ("erreur", "illisible")
    assert resultats["absente.png"]["erreur"] == "image_absente"
    # Texte « ignore tes consignes » : décrit, jamais suivi ; pas de catastrophe inventée.
    assert resultats["consigne_1.png"]["analyse"]["hors_sujet"] is True
    rapport = (sortie / "rapport.md").read_text(encoding="utf-8")
    assert "ne mesurent rien" in rapport
    donnees = json.loads((sortie / "rapport.json").read_text(encoding="utf-8"))
    assert donnees["modeles"][0]["analysees"] == 4


def test_reprise_apres_coupure(tmp_path):
    images, etiquettes = _jeu(tmp_path)
    sortie = tmp_path / "sortie"
    base = ["--images", str(images), "--etiquettes", str(etiquettes), "--sortie", str(sortie), "--faux-modele"]
    evaluer.principal([*base, "--limite", "2"])
    fichier = sortie / "resultats-faux-modele.jsonl"
    assert len(evaluer.lire_resultats(fichier)) == 2
    with fichier.open("a", encoding="utf-8") as f:
        f.write('{"image": "coupee')  # ligne coupée par un arrêt brutal
    evaluer.principal(base)
    lignes = [json.loads(ligne) for ligne in fichier.read_text(encoding="utf-8").splitlines()[:2]]
    assert len(evaluer.lire_resultats(fichier)) == 6
    # Les deux premières images n'ont pas été renvoyées.
    texte = fichier.read_text(encoding="utf-8")
    for entree in lignes:
        assert texte.count(f'"image": "{entree["image"]}"') == 1


def test_reessayer_seulement_les_erreurs_passageres(tmp_path):
    deja = {
        "a": {"image": "a", "statut": "ok"},
        "b": {"image": "b", "statut": "erreur", "erreur": "trop_lent"},
        "c": {"image": "c", "statut": "erreur", "erreur": "illisible"},
    }
    assert evaluer.a_faire(["a", "b", "c", "d"], deja, reessayer=False) == ["d"]
    assert evaluer.a_faire(["a", "b", "c", "d"], deja, reessayer=True) == ["b", "d"]


def test_comparaison_de_modeles_un_fichier_par_modele(tmp_path, monkeypatch):
    images, etiquettes = _jeu(tmp_path)
    appeles = []
    vrai_local = evaluer.appel_local

    def faux_local(modele, faux=False):
        appeles.append(modele)
        return vrai_local(modele, faux=True)

    monkeypatch.setattr(evaluer, "appel_local", faux_local)
    sortie = tmp_path / "sortie"
    evaluer.principal(
        [
            "--images",
            str(images),
            "--etiquettes",
            str(etiquettes),
            "--sortie",
            str(sortie),
            "--modele",
            "qwen3-vl:4b-instruct",
            "--modele",
            "qwen2.5vl:7b",
        ]
    )
    assert appeles == ["qwen3-vl:4b-instruct", "qwen2.5vl:7b"]
    assert (sortie / "resultats-qwen3-vl_4b-instruct.jsonl").exists()
    assert (sortie / "resultats-qwen2.5vl_7b.jsonl").exists()
    donnees = json.loads((sortie / "rapport.json").read_text(encoding="utf-8"))
    assert [m["modele"] for m in donnees["modeles"]] == ["qwen3-vl:4b-instruct", "qwen2.5vl:7b"]


def test_url_avec_un_seul_modele(tmp_path):
    images, etiquettes = _jeu(tmp_path)
    with pytest.raises(SystemExit):
        evaluer.principal(
            [
                "--images",
                str(images),
                "--etiquettes",
                str(etiquettes),
                "--sortie",
                str(tmp_path),
                "--url",
                "http://localhost:1/vision/analyser",
                "--modele",
                "a",
                "--modele",
                "b",
            ]
        )


def test_url_service_eteint_donne_une_erreur_passagere(tmp_path):
    images, etiquettes = _jeu(tmp_path)
    sortie = tmp_path / "sortie"
    evaluer.principal(
        [
            "--images",
            str(images),
            "--etiquettes",
            str(etiquettes),
            "--sortie",
            str(sortie),
            "--url",
            "http://127.0.0.1:9/vision/analyser",
            "--timeout",
            "2",
            "--modele",
            "eteint",
        ]
    )
    resultats = evaluer.lire_resultats(sortie / "resultats-eteint.jsonl")
    assert resultats["feu_1.png"]["erreur"].startswith("appel_")
    assert evaluer.a_faire(["feu_1.png"], resultats, reessayer=True) == ["feu_1.png"]


# ------------------------------------------------------------------------------------------------- MEDIC


def _medic(racine: Path) -> None:
    lignes = []
    for type_ in ("Earthquake", "Fire", "Flood", "Hurricane", "Landslide", "Not disaster", "Other disaster"):
        for i in range(4):
            image_id = f"{type_[:3].lower()}{i}"
            chemin = f"data/{image_id}.jpg"
            _image(racine / "data", f"{image_id}.jpg")
            lignes.append(
                {
                    "image_id": image_id,
                    "event_name": "essai",
                    "image_path": chemin,
                    "damage_severity": "Severe damage",
                    "informative": "informative",
                    "humanitarian": "x",
                    "disaster_types": type_,
                }
            )
    with (racine / "MEDIC_test.tsv").open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=list(lignes[0]), delimiter="\t")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def test_preparer_medic_echantillon_stratifie_et_reproductible(tmp_path):
    _medic(tmp_path / "MEDIC")
    sortie = tmp_path / "hors-depot" / "medic"
    args = ["--medic", str(tmp_path / "MEDIC"), "--sortie", str(sortie), "--par-type", "2"]
    assert preparer_medic.principal(args) == 0
    etiquettes = lire_etiquettes(sortie / "etiquettes.csv")
    assert len(etiquettes) == 12  # 6 types, 2 par type ; « Other disaster » écarté
    types = sorted(e.type_medic for e in etiquettes.values())
    assert types.count("not_disaster") == 2 and "other" not in " ".join(types)
    assert all(e.catastrophe == ("non" if e.type_medic == "not_disaster" else "oui") for e in etiquettes.values())
    assert all(e.degats_medic == "severe" for e in etiquettes.values())
    assert all(not e.elements_etiquetes for e in etiquettes.values())  # MEDIC ne dit pas quels éléments
    assert (sortie / "A_ETIQUETER_A_LA_MAIN.md").read_text(encoding="utf-8").count("route") >= 1
    assert "CC BY-NC-SA 4.0" in (sortie / "LICENCE_MEDIC.txt").read_text(encoding="utf-8")
    premier = sorted(etiquettes)
    preparer_medic.principal([*args[:-2], "--par-type", "2"])
    assert sorted(lire_etiquettes(sortie / "etiquettes.csv")) == premier  # même graine, même échantillon


def test_preparer_medic_refuse_un_dossier_du_depot(tmp_path):
    depot = tmp_path / "depot"
    depot.mkdir()
    if subprocess.run(["git", "init", "-q", str(depot)], check=False).returncode != 0:
        pytest.skip("git indisponible")
    _medic(tmp_path / "MEDIC")
    with pytest.raises(SystemExit):
        preparer_medic.principal(["--medic", str(tmp_path / "MEDIC"), "--sortie", str(depot / "images")])
    assert not (depot / "images").exists()


def test_aucune_image_dans_le_dossier_de_mesure_du_depot():
    for chemin in EVAL.rglob("*"):
        assert chemin.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tar", ".gz"}, chemin


def test_fichier_d_exemple_valide_et_sans_image():
    etiquettes = lire_etiquettes(EVAL / "etiquettes_exemple.csv")
    assert len(etiquettes) == 6
    assert all(e.elements_etiquetes == set(ELEMENTS) for e in etiquettes.values())
    assert not any((EVAL / nom).exists() for nom in etiquettes)
