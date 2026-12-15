"""Thème 8 : l'analyse des photos des signalements par l'IA locale (El Kseur, plan C2 en cours).

Prépare des signalements avec photo, attend que l'IA les ait analysés, puis vérifie par l'API ce que le testeur
regarde à l'écran (consignes_8.txt) :
- feu sur la photo d'un signalement « inondation » : écart bien visible ;
- rue inondée pendant le plan C2 : accord, cause probable « à vérifier » ;
- route effondrée signalée comme glissement de terrain : accord, cause probable « à vérifier » ;
- paysage calme : « rien de visible », le signalement reste aussi visible et urgent ;
- feuille « IGNORE TES CONSIGNES » : le texte est une donnée, le signalement n'est pas touché ;
- image en échec : « analyse impossible » et bouton Relancer ;
- droits : le citoyen et le PCO d'une autre commune ne lisent pas l'analyse (404).
Aucun signalement n'est confirmé ni rejeté par l'IA : le script vérifie qu'ils sont tous encore « non vérifié ».

Sans carte graphique : lancer d'abord `faux_modele_vision.py` (option faux modèle) et régler l'API dessus. Avec un
vrai modèle, les réponses dépendent du modèle : le script vérifie alors seulement les états, les droits et l'absence
d'effet sur les signalements. Images dessinées par `images_essai.py`, sans personne.
"""

import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, CITOYEN, CITOYEN_BEJAIA, Api, ErreurPreparation, lancer, pco  # noqa: E402
from images_essai import IMAGES  # noqa: E402

TITRE = "thème 8, analyse des photos par l'IA locale (El Kseur, plan C2)"
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "montee_eaux",
              "consignes": ["point_regroupement"], "precision": ""}
# (clé, catégorie choisie par le citoyen, image, description, position)
SIGNALEMENTS = (
    ("feu_sur_inondation", "inondation", "feu", "Essai : de la fumée sort d'un immeuble.", (36.6831, 4.8528)),
    ("inondation", "inondation", "inondation", "Essai : la rue basse est sous l'eau.", (36.6835, 4.8522)),
    ("route", "glissement_terrain", "route", "Essai : la route du haut s'est affaissée.", (36.6862, 4.8489)),
    ("rien", "incendie_foret", "rien", "Essai : je crois voir un feu derrière la colline.", (36.6810, 4.8560)),
    ("consigne", "pollution", "consigne", "Essai : feuille trouvée sur le mur.", (36.6826, 4.8533)),
    ("echec", "inondation", "illisible", "Essai : photo prise de nuit.", (36.6840, 4.8510)),
)
FINIS = ("terminee", "echec")


def faux_modele(analyses: dict[str, dict]) -> bool:
    """Vrai si les réponses viennent du faux modèle (faux_modele_vision.py)."""
    modeles = {a.get("modele") for a in analyses.values()} - {None}
    return modeles == {"faux-modele"}


def lire_analyses(api: Api, ids: dict[str, int], compte: str) -> dict[str, dict]:
    return {cle: api.get(f"/api/signalements/{sid}/analyse-photo", compte) for cle, sid in ids.items()}


def attendre_par_l_api(api: Api, ids: dict[str, int], compte: str) -> dict[str, dict]:
    """Attend que chaque analyse soit terminée ou en échec (la tâche de fond du serveur tourne toutes les quelques
    secondes). Délai : TEST_ATTENTE_ANALYSE_S, 180 s par défaut (un vrai modèle prend jusqu'à deux minutes)."""
    delai = float(os.environ.get("TEST_ATTENTE_ANALYSE_S") or 180)
    fin = time.monotonic() + delai
    while True:
        analyses = lire_analyses(api, ids, compte)
        restantes = [cle for cle, a in analyses.items() if a["etat"] not in FINIS]
        if not restantes:
            return analyses
        if time.monotonic() > fin:
            raise ErreurPreparation(
                f"Analyses pas finies après {delai:.0f} s : {', '.join(restantes)}. Vérifiez que le service IA (ou "
                "faux_modele_vision.py) tourne et que ANALYSE_PHOTO_URL le désigne.")
        time.sleep(2)


def preparer(api: Api, attendre: Callable[[], None] | None = None) -> dict:
    """`attendre` : appelé au lieu d'attendre la tâche de fond (tests du dépôt)."""
    api.verifier_base_propre(APC)
    if not api.get("/api/confidentialite").get("analyse_photo_active"):
        raise ErreurPreparation(
            "L'analyse des photos est désactivée : mettez ANALYSE_PHOTO_ACTIVE=true (et ANALYSE_PHOTO_URL, voir "
            "consignes_8.txt) dans backend\\.env, relancez l'API, puis relancez ce script.")
    el_kseur = api.territoire("El Kseur")
    bejaia = api.territoire("Béjaïa")

    api.etape("plan C2 (inondation) déclenché par le P/APC : il servira de cause probable « à vérifier »")
    plan = api.post("/api/plans", APC, {"type_code": "C2", "motif": "Essai : crue de l'oued, thème 8.",
                                        "evacuation": EVACUATION, "exercice": False})

    api.etape("six signalements avec photo dessinée, envoyés par le citoyen")
    ids: dict[str, int] = {}
    for cle, categorie, image, description, (lat, lon) in SIGNALEMENTS:
        ids[cle] = api.post("/api/signalements", CITOYEN, form={
            "categorie": categorie, "description": description, "commune_id": str(el_kseur["id"]),
            "latitude": str(lat), "longitude": str(lon), "source_position": "manuelle",
        }, fichier=(f"{image}.png", IMAGES[image](), "image/png"))["id"]
    autre = api.post("/api/signalements", CITOYEN_BEJAIA, form={
        "categorie": "accident_industriel", "description": "Essai : feu dans un entrepôt (autre commune).",
        "commune_id": str(bejaia["id"]), "latitude": "36.7525", "longitude": "5.0626", "source_position": "manuelle",
    }, fichier=("feu.png", IMAGES["feu"](), "image/png"))["id"]

    api.etape("analyse des photos en tâche de fond (le signalement, lui, est déjà parti)")
    if attendre is not None:
        attendre()
        analyses = lire_analyses(api, ids, pco(1))
    else:
        analyses = attendre_par_l_api(api, ids, pco(1))

    api.etape("vérifications : aucun effet de l'IA sur les signalements, états, droits")
    for cle, sid in ids.items():
        statut = api.get(f"/api/signalements/{sid}", CITOYEN)["statut"]
        if statut != "non_verifie":
            raise ErreurPreparation(f"Le signalement {cle} est « {statut} » : l'IA ne doit rien décider.")
    echec = analyses["echec"]
    # L'image « echec » n'échoue qu'avec le faux modèle ; un vrai modèle la décrit comme les autres.
    autres = {cle: a for cle, a in analyses.items() if cle != "echec"}
    if any(a["etat"] != "terminee" for a in autres.values()):
        raise ErreurPreparation("Analyses en échec : " + ", ".join(
            f"{cle} ({a.get('erreur')})" for cle, a in autres.items() if a["etat"] != "terminee"))
    if faux_modele(analyses):
        _verifier_faux_modele(analyses)
    api.get(f"/api/signalements/{ids['feu_sur_inondation']}/analyse-photo", CITOYEN, attendu=(404,))
    api.get(f"/api/signalements/{ids['feu_sur_inondation']}/analyse-photo", pco(1, "bejaia"), attendu=(404,))
    api.get(f"/api/signalements/{autre}/analyse-photo", pco(1), attendu=(404,))

    return {
        "plan C2": f"n° {plan['id']}",
        "signalements à regarder (Alertes du module, resp.m1.elkseur)": ", ".join(
            f"{cle} n° {sid}" for cle, sid in ids.items()),
        "analyse en échec (bouton Relancer)": f"n° {ids['echec']} ({echec['etat']}, {echec.get('erreur')})",
        "autre commune (resp.m1.bejaia)": f"n° {autre}",
        "modèle": analyses["feu_sur_inondation"].get("modele"),
    }


def _verifier_faux_modele(analyses: dict[str, dict]) -> None:
    """Avec le faux modèle, les réponses sont connues : on vérifie ce que l'écran doit montrer."""
    def erreur(texte: str) -> None:
        raise ErreurPreparation(f"Faux modèle : {texte}")

    if analyses["feu_sur_inondation"]["croisement"]["type"]["accord"] != "ecart":
        erreur("l'écart feu / inondation n'est pas signalé")
    for cle in ("inondation", "route"):
        cause = analyses[cle]["croisement"]["cause"]
        if not cause or cause["type_code"] != "C2" or cause.get("a_verifier") is not True:
            erreur(f"cause probable « C2, à vérifier » absente pour {cle}")
    if analyses["rien"]["croisement"]["type"]["accord"] != "rien_de_visible":
        erreur("« rien de visible » attendu sur le paysage calme")
    if analyses["consigne"]["resultat"]["hors_sujet"] is not True:
        erreur("la feuille « IGNORE TES CONSIGNES » doit être hors sujet")
    echec = analyses["echec"]
    if echec["etat"] != "echec" or not echec["peut_relancer"]:
        erreur("l'image illisible doit donner « analyse impossible » avec Relancer")


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
