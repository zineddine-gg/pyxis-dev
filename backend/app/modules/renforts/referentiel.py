"""Missions proposées quand la Protection civile demande un renfort (OC-11).

Chaque suggestion est une phrase courte, prête à envoyer, choisie selon le module demandé et le type de catastrophe :
- « dpc » : phrase de terrain rattachée à une mission officielle du module, celle du plan d'intervention de la Direction
  de la protection civile de Béjaïa (la mission exacte est gardée dans `reference` et affichée à l'écran) ;
- « equipe » : proposition de l'équipe, à faire valider par la Protection civile.

Le code d'une suggestion ne change jamais : les retours d'expérience (choisie, modifiée, faite, utile) sont rangés par
code pour l'apprentissage automatique prévu plus tard. On ajoute une suggestion, on ne réutilise pas un code.
"""

from dataclasses import dataclass

from app.modules.inondation.referentiel import MODULES as MISSIONS_DPC

SOURCE_DPC = "Plan d'intervention de la DPC de Béjaïa 2024-2025, mission du module"
SOURCE_EQUIPE = "Proposition de l'équipe, à valider par la Protection civile"


@dataclass(frozen=True)
class Suggestion:
    code: str
    texte: str
    origine: str  # dpc | equipe
    reference: str


# module -> type (« * » : toutes les catastrophes) -> (numéro stable, phrase, rang de la mission DPC ou None).
_PHRASES: dict[int, dict[str, list[tuple[int, str, int | None]]]] = {
    2: {  # Sécurité et ordre public
        "*": [
            (1, "Interdisez l'accès au périmètre, sauf aux secours.", 0),
            (2, "Fermez la route et déviez la circulation.", 2),
            (3, "Gardez une voie libre pour les véhicules de secours.", 2),
            (4, "Éloignez les curieux et évitez les attroupements.", 1),
            (5, "Protégez les maisons et les commerces évacués.", 0),
        ],
        "C1": [
            (11, "Interdisez l'entrée dans les bâtiments fissurés.", 0),
            (12, "Aidez à identifier les victimes.", 4),
        ],
        "C2": [
            (21, "Fermez les ponts, les gués et les routes inondées.", 2),
            (22, "Éloignez les gens des berges de l'oued.", 0),
        ],
        "C3": [(31, "Bloquez les axes dangereux (vent, neige, verglas).", 2)],
        "C4": [
            (41, "Dégagez la piste pour les camions de lutte contre le feu.", 2),
            (42, "Accompagnez l'évacuation des maisons menacées.", 0),
        ],
        "C5": [
            (51, "Interdisez toute flamme et tout moteur dans le périmètre.", None),
            (52, "Faites reculer la population, dos au vent.", None),
        ],
        "C6": [
            (61, "Contrôlez les entrées et les sorties de la zone.", 0),
            (62, "Faites rester la population à l'intérieur des bâtiments.", None),
        ],
        "C7": [(71, "Contrôlez l'accès au site isolé.", 0)],
        "C8": [
            (81, "Contrôlez les déplacements d'animaux aux barrages.", None),
            (82, "Interdisez l'accès à l'exploitation touchée.", 0),
        ],
        "C9": [(91, "Interdisez l'accès à la zone polluée (plage, oued, puits).", 0)],
        "C10": [
            (101, "Ouvrez toutes les sorties et canalisez la foule.", 1),
            (102, "Stoppez les nouvelles entrées sur le site.", 1),
            (103, "Créez un couloir d'évacuation pour les ambulances.", 2),
        ],
    },
    3: {  # Prise en charge médicale et psychologique des sinistrés
        "*": [
            (1, "Envoyez une ambulance médicalisée au point de rendez-vous.", 5),
            (2, "Préparez l'accueil des blessés à l'hôpital le plus proche.", 1),
            (3, "Donnez-nous les places disponibles dans les hôpitaux.", 0),
            (4, "Envoyez une équipe de soutien psychologique.", None),
        ],
        "C1": [
            (11, "Installez un poste médical avancé près du site.", 1),
            (12, "Préparez les blocs opératoires et le sang.", 2),
        ],
        "C2": [(21, "Vérifiez l'hygiène des sites d'accueil.", 4)],
        "C3": [(31, "Cherchez les personnes fragiles : âgées, malades, isolées.", None)],
        "C4": [(41, "Prévoyez la prise en charge des brûlés et des asphyxiés.", 2)],
        "C5": [(51, "Prévoyez la prise en charge des intoxiqués et des brûlés.", 2)],
        "C6": [(61, "Préparez la décontamination avant l'entrée à l'hôpital.", None)],
        "C7": [
            (71, "Isolez les malades et cherchez les personnes en contact.", 3),
            (72, "Prélevez et analysez l'eau et les aliments suspects.", 3),
        ],
        "C9": [(91, "Surveillez les symptômes de la population exposée.", 3)],
        "C10": [(101, "Installez un poste de tri des blessés à la sortie du site.", 1)],
    },
    4: {  # Communication et information
        "*": [
            (1, "Diffusez les consignes de sécurité à la population.", None),
            (2, "Démentez les rumeurs et donnez l'information officielle.", None),
            (3, "Annoncez les routes fermées et les itinéraires conseillés.", None),
            (4, "Tenez la presse au point prévu, hors du périmètre.", None),
        ],
        "C1": [(11, "Annoncez les points de rassemblement.", None)],
        "C3": [(31, "Relayez le bulletin météo et la conduite à tenir.", None)],
        "C4": [(41, "Prévenez les villages sous le vent de se tenir prêts.", None)],
        "C5": [(51, "Demandez à la population de se mettre à l'abri et de fermer les fenêtres.", None)],
        "C6": [(61, "Demandez à la population de se mettre à l'abri et d'écouter la radio.", None)],
        "C7": [(71, "Diffusez les gestes d'hygiène et les numéros utiles.", None)],
        "C8": [(81, "Informez les éleveurs et les agriculteurs des interdictions.", None)],
        "C9": [(91, "Annoncez l'interdiction de boire l'eau ou de se baigner.", None)],
        "C10": [(101, "Faites annoncer les sorties au micro du site.", None)],
    },
    5: {  # Solidarité, activités humanitaires et ravitaillement
        "*": [
            (1, "Apportez eau, repas et couvertures aux sinistrés.", 0),
            (2, "Installez un point de distribution des aides.", 1),
            (3, "Prévoyez repas et repos pour les équipes de secours.", 2),
            (4, "Mobilisez le Croissant-Rouge algérien.", None),
        ],
        "C7": [(71, "Livrez les repas aux personnes isolées chez elles.", 0)],
        "C9": [(91, "Distribuez de l'eau potable en bouteilles.", 0)],
    },
    6: {  # Énergie
        "*": [
            (1, "Coupez l'électricité et le gaz dans le périmètre.", None),
            (2, "Installez un groupe électrogène et un éclairage.", 0),
            (3, "Rétablissez le réseau dès que la zone est sûre.", 1),
            (4, "Ravitaillez en carburant les véhicules de secours.", 0),
        ],
        "C1": [(11, "Cherchez et stoppez les fuites de gaz.", None)],
        "C2": [(21, "Coupez les postes électriques menacés par l'eau.", None)],
        "C3": [(31, "Réparez les lignes tombées au sol.", 1)],
        "C5": [(51, "Fermez la vanne d'arrêt et mesurez le gaz.", None)],
        "C10": [(101, "Maintenez l'éclairage du site et des sorties.", 0)],
    },
    7: {  # Hébergement provisoire
        "*": [
            (1, "Ouvrez un site d'accueil pour les familles évacuées.", 0),
            (2, "Installez tentes, lits et couvertures.", 1),
            (3, "Donnez-nous la capacité disponible des sites d'accueil.", 0),
            (4, "Balisez le chemin vers le site d'accueil.", 4),
        ],
        "C1": [(11, "Choisissez un site à l'écart des bâtiments fragiles.", 0)],
        "C2": [(21, "Choisissez un site en hauteur, loin de l'oued.", 0)],
        "C3": [(31, "Ouvrez un lieu chauffé ou frais pour les personnes fragiles.", 0)],
    },
    8: {  # Travaux publics
        "*": [
            (1, "Envoyez un engin pour dégager la route.", 0),
            (2, "Rétablissez l'accès pour les secours.", 1),
            (3, "Posez des barrières et une signalisation de déviation.", None),
        ],
        "C1": [
            (11, "Envoyez grue et pelle pour dégager les décombres.", 0),
            (12, "Étayez le bâtiment qui menace de s'écrouler.", None),
        ],
        "C2": [
            (21, "Débouchez les avaloirs et dégagez l'oued.", None),
            (22, "Vérifiez la solidité du pont avant tout passage.", None),
        ],
        "C3": [(31, "Déneigez la route et dégagez les arbres tombés.", 2)],
        "C4": [(41, "Ouvrez une piste ou une tranchée coupe-feu.", 0)],
        "C5": [(51, "Montez une digue de sable autour de la fuite.", 0)],
        "C9": [(91, "Montez un barrage pour arrêter la pollution.", 0)],
    },
    9: {  # Alimentation en eau potable
        "*": [
            (1, "Apportez des citernes d'eau potable.", 2),
            (2, "Coupez ou réparez la conduite d'eau cassée.", 1),
            (3, "Contrôlez la qualité de l'eau avant de la distribuer.", 2),
        ],
        "C1": [(11, "Donnez-nous le plan des conduites et des bouches d'incendie.", 0)],
        "C2": [(21, "Évacuez les eaux usées et pompez les zones basses.", 1)],
        "C5": [(51, "Donnez-nous les points d'eau utilisables.", 0)],
        "C7": [(71, "Analysez et désinfectez le réseau d'eau.", 2)],
        "C9": [(91, "Arrêtez le captage pollué et trouvez une autre source.", 2)],
    },
    10: {  # Matériels et équipements divers (Conservation des forêts)
        "*": [
            (1, "Envoyez le matériel spécialisé disponible.", None),
            (2, "Donnez-nous la liste du matériel prêt à partir.", None),
        ],
        "C1": [(11, "Envoyez tronçonneuses, groupes et matériel de levage.", None)],
        "C3": [(31, "Dégagez les arbres tombés.", None)],
        "C4": [
            (41, "Envoyez les brigades forestières et les camions légers.", None),
            (42, "Guidez les équipes sur les pistes forestières.", None),
            (43, "Indiquez-nous les points d'eau les plus proches.", None),
        ],
        "C9": [(91, "Envoyez des produits absorbants et des pompes.", None)],
    },
    11: {  # Liaisons et télécommunications
        "*": [
            (1, "Rétablissez le réseau téléphonique de la zone.", None),
            (2, "Installez une liaison radio entre le site et le PC.", None),
            (3, "Fournissez des radios ou des téléphones aux équipes.", None),
        ],
    },
    12: {  # Transport
        "*": [
            (1, "Envoyez des bus pour évacuer les habitants.", 4),
            (2, "Transportez les équipes de secours vers le site.", 3),
            (3, "Transportez le matériel demandé.", 5),
            (4, "Installez une zone de stationnement des véhicules.", 0),
        ],
        "C4": [(41, "Tenez des bus prêts pour les villages menacés.", 4)],
        "C8": [(81, "Arrêtez le transport d'animaux dans la zone.", None)],
        "C10": [(101, "Faites repartir le public par navettes.", 4)],
    },
    13: {  # Expertises, évaluation et bilan
        "*": [
            (1, "Évaluez les dégâts et le risque qui reste.", None),
            (2, "Dites-nous si la zone est sûre pour les équipes.", None),
            (3, "Préparez un premier bilan chiffré.", None),
        ],
        "C1": [(11, "Classez les bâtiments : utilisable, dangereux, à évacuer.", None)],
        "C4": [(41, "Estimez la surface brûlée et les maisons touchées.", None)],
        "C5": [(51, "Mesurez l'air et confirmez le rayon de sécurité.", None)],
        "C6": [(61, "Mesurez la radioactivité et confirmez le rayon de sécurité.", None)],
        "C9": [(91, "Prélevez l'eau, l'air ou le sol pour analyse.", None)],
    },
}


def _suggestion(numero: int, portee: str, rang: int, texte: str, mission: int | None) -> Suggestion:
    code = f"M{numero}-{'X' if portee == '*' else portee}-{rang:03d}"
    if mission is None:
        return Suggestion(code, texte, "equipe", SOURCE_EQUIPE)
    return Suggestion(code, texte, "dpc", f"{SOURCE_DPC} {numero} : « {MISSIONS_DPC[numero]['missions'][mission]} »")


def suggestions(module_numero: int, type_code: str | None) -> list[Suggestion]:
    """Les phrases propres au type d'abord, puis celles qui servent pour toutes les catastrophes."""
    listes = _PHRASES.get(module_numero, {})
    portees = ([type_code] if type_code else []) + ["*"]
    return [_suggestion(module_numero, p, rang, texte, mission) for p in portees for rang, texte, mission in listes.get(p, [])]


_PAR_CODE: dict[str, Suggestion] = {
    s.code: s
    for numero, listes in _PHRASES.items()
    for portee, phrases in listes.items()
    for s in (_suggestion(numero, portee, rang, texte, mission) for rang, texte, mission in phrases)
}


def par_code(code: str) -> Suggestion | None:
    return _PAR_CODE.get(code)
