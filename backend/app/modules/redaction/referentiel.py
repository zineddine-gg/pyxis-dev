"""Modèles de fiche (missions types des 13 modules, d'après le canevas ORSEC) et règles d'une fiche.

Canevas suivis (docs/canevas) :
- fiche 03 du canevas communal : responsable du module et suppléant (nom, organisme, téléphones) ;
- canevas du module Énergie : nom et prénom, fonction, fonction dans le module, téléphones bureau et domicile ;
- inventaire anti-pollution : coordonnées des membres (organisme, téléphones, e-mail) ; moyens humains répartis
  en cadres, agents de maîtrise et agents d'exécution ; moyens (désignation, nombre, localisation, état) ;
- annexe 2 (moyens humains et matériels) : désignation, nombre, type, état.
"""

from __future__ import annotations

import re

from app.core.exceptions import BusinessRuleError

# Missions types, reprises à l'ouverture d'une première version (le PCF les adapte).
MISSIONS_TYPE: dict[int, list[str]] = {
    1: ["Secourir et sauver les personnes en danger", "Évacuer les sinistrés vers les lieux sûrs", "Lutter contre l'incendie et ses extensions"],
    2: ["Assurer l'ordre public et la sécurité des biens", "Organiser la circulation et les itinéraires de secours", "Protéger les zones sinistrées et évacuées"],
    3: ["Prendre en charge les blessés et orienter vers les hôpitaux", "Assurer le soutien psychologique des sinistrés", "Veiller à l'hygiène des lieux et à la qualité de l'eau"],
    4: ["Informer la population et diffuser les consignes", "Assurer la liaison avec les médias", "Tenir la main courante de l'information"],
    5: ["Ravitailler les sinistrés en eau et en vivres", "Recenser et distribuer les dons", "Accompagner les familles sinistrées"],
    6: ["Couper ou rétablir l'électricité et le gaz", "Sécuriser les installations énergétiques", "Alimenter les sites prioritaires (groupes électrogènes)"],
    7: ["Recenser les sites d'hébergement provisoire", "Installer et gérer les centres d'accueil", "Tenir le registre des personnes hébergées"],
    8: ["Dégager les voies d'accès et les décombres", "Évaluer la stabilité des constructions", "Rétablir les réseaux routiers"],
    # Numérotation de l'application (seed, fiche 06) : 9 eau potable, 10 matériels et équipements divers,
    # 11 liaisons et télécommunications.
    9: ["Assurer l'approvisionnement en eau potable", "Surveiller les ouvrages hydrauliques", "Gérer l'assainissement"],
    10: ["Recenser les matériels et équipements mobilisables", "Mettre les matériels à la disposition des modules engagés",
         "Suivre l'emploi et la restitution des matériels"],
    11: ["Assurer les transmissions entre postes de commandement", "Rétablir les réseaux de télécommunication", "Fournir les moyens radio de secours"],
    12: ["Mettre à disposition les moyens de transport", "Organiser les rotations d'évacuation", "Acheminer les renforts et le matériel"],
    13: ["Réaliser les expertises techniques des ouvrages", "Évaluer les dommages", "Conseiller l'autorité sur les risques résiduels"],
}

# Missions types décalées d'avant le 09/12 (le module 9 recevait celles des télécommunications, le 10 celles des feux
# de forêts, le 11 celles de l'eau). Une fiche qui les a gardées telles quelles est corrigée au démarrage.
MISSIONS_DECALEES: dict[int, list[str]] = {
    9: ["Assurer les transmissions entre postes de commandement", "Rétablir les réseaux de télécommunication", "Fournir les moyens radio de secours"],
    10: ["Surveiller et combattre les feux de forêts", "Protéger les massifs et les riverains", "Évaluer les surfaces touchées"],
    11: ["Assurer l'approvisionnement en eau potable", "Surveiller les ouvrages hydrauliques", "Gérer l'assainissement"],
}

# Numéros algériens : mobiles 05/06/07 + 8 chiffres, fixes 02x à 04x (9 chiffres).
_TEL = re.compile(r"^(0[567]\d{8}|0[234]\d{7})$")
CHAMPS_PERSONNE = ("nom", "prenom", "fonction", "organisme", "telephone", "telephone2", "email")

# Moyens humains (canevas anti-pollution, annexe 2) : catégorie de chaque personne de la fiche.
CATEGORIES = {"cadre": "Cadre", "maitrise": "Agent de maîtrise", "execution": "Agent d'exécution"}
# État d'un moyen matériel (annexe 2) : mêmes codes que l'inventaire des modules.
ETATS_MOYEN = {"disponible": "Opérationnel", "indisponible": "En panne / hors service"}
TYPES_MOYEN = {"vehicule", "engin", "materiel", "equipe", "medical"}

FONCTION_MIN, FONCTION_MAX = 2, 120
MISSION_MIN, MISSION_MAX, MISSIONS_MAX = 5, 300, 20
DESIGNATION_MIN, DESIGNATION_MAX = 3, 120
QUANTITE_MAX = 10_000
LOCALISATION_MAX = 80
MOYENS_MAX = 200
SUPPLEANTS = 2


def numero(value: object) -> str:
    return re.sub(r"\D", "", str(value or ""))


def telephone_valide(value: object) -> bool:
    return bool(_TEL.match(numero(value)))


def espace(value: object) -> str:
    return " ".join(str(value or "").split())


def fonction_valide(value: object, qui: str) -> str:
    fonction = espace(value)
    if not FONCTION_MIN <= len(fonction) <= FONCTION_MAX:
        raise BusinessRuleError(f"Fonction dans le module de {qui} : {FONCTION_MIN} à {FONCTION_MAX} caractères.")
    return fonction


def categorie_valide(value: object, qui: str) -> str:
    categorie = str(value or "").strip()
    if categorie not in CATEGORIES:
        raise BusinessRuleError(f"Catégorie de {qui} : cadre, agent de maîtrise ou agent d'exécution.")
    return categorie


def missions_valides(missions: list | None) -> list[str]:
    propres, vues = [], set()
    for brut in missions or []:
        mission = espace(brut)
        if not mission:
            continue
        if not MISSION_MIN <= len(mission) <= MISSION_MAX:
            raise BusinessRuleError(f"Chaque mission fait de {MISSION_MIN} à {MISSION_MAX} caractères : « {mission[:40]} ».")
        if mission.lower() in vues:
            raise BusinessRuleError(f"Mission en double : « {mission[:40]} ».")
        vues.add(mission.lower())
        propres.append(mission)
    if len(propres) > MISSIONS_MAX:
        raise BusinessRuleError(f"{MISSIONS_MAX} missions au plus.")
    return propres


def missions_par_phase(urgence: list | None, releve: list | None) -> tuple[list[str], list[str]]:
    """L5 : missions de la fiche groupées par phase, urgence puis relèvement (codes `urgence` / `rehabilitation`).
    Les textes ne changent pas ; une même mission n'est que dans une phase ; 20 missions au plus en tout."""
    propres_urgence = missions_valides(urgence)
    propres_releve = missions_valides(releve)
    communes = {m.lower() for m in propres_urgence} & {m.lower() for m in propres_releve}
    if communes:
        doublon = next(m for m in propres_releve if m.lower() in communes)
        raise BusinessRuleError(f"Mission dans les deux phases : « {doublon[:40]} ». Choisissez une seule phase.")
    if len(propres_urgence) + len(propres_releve) > MISSIONS_MAX:
        raise BusinessRuleError(f"{MISSIONS_MAX} missions au plus pour les deux phases.")
    return propres_urgence, propres_releve


def moyen_valide(m: dict, rang: int) -> dict:
    """Une ligne de moyens matériels : désignation, type, nombre (1 à 10 000), état, localisation."""
    designation = espace(m.get("designation"))
    qui = f"ligne {rang}" + (f" ({designation[:30]})" if designation else "")
    if not DESIGNATION_MIN <= len(designation) <= DESIGNATION_MAX:
        raise BusinessRuleError(f"Moyens, {qui} : désignation de {DESIGNATION_MIN} à {DESIGNATION_MAX} caractères.")
    nature = str(m.get("nature") or "").strip()
    if nature not in TYPES_MOYEN:
        raise BusinessRuleError(f"Moyens, {qui} : type inconnu (véhicule, engin, matériel, équipe, médical).")
    try:
        quantite = int(m.get("quantite"))
    except (TypeError, ValueError):
        raise BusinessRuleError(f"Moyens, {qui} : nombre invalide.") from None
    if not 1 <= quantite <= QUANTITE_MAX:
        raise BusinessRuleError(f"Moyens, {qui} : nombre de 1 à {QUANTITE_MAX}.")
    etat = str(m.get("etat") or "disponible").strip()
    if etat not in ETATS_MOYEN:
        raise BusinessRuleError(f"Moyens, {qui} : état « opérationnel » ou « en panne ».")
    localisation = espace(m.get("localisation"))
    if len(localisation) > LOCALISATION_MAX:
        raise BusinessRuleError(f"Moyens, {qui} : localisation de {LOCALISATION_MAX} caractères au plus.")
    ligne = {"designation": designation, "nature": nature, "quantite": quantite, "etat": etat, "localisation": localisation}
    if isinstance(m.get("moyen_id"), int):
        ligne["moyen_id"] = m["moyen_id"]
    return ligne
