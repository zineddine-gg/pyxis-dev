"""Plan d'intervention « Inondation » 2024-2025 de la Direction de la protection civile de la wilaya de Béjaïa.

Contenu repris du document remis par les autorités, sans ajout :
- fiche 02 de ce plan de la DPC : les 9 modules qu'il décrit pour les inondations. Ce n'est pas la fiche 02 du canevas
  ORSEC 2022 (`seed.TYPES`) : un plan « Inondations » mobilise, lui, les 13 modules ;
- fiche 03-01 (déclenchement du plan d'intervention) : équipes de première intervention et actions à mener
  par les responsables des modules (alerte n° 1, alerte n° 2, au PCF, au PCO) ;
- fiches 04 à 12 : rôle de chaque module, services responsables, unités et moyens à recenser ;
- fiche 09-03 : sites de recasement d'urgence (hébergement provisoire) par secteur ;
- fiche 03 : points sensibles de surveillance et de vigilance (page 36 ; la suite n'a pas été remise).

Les numéros de modules sont ceux de l'application (fiche 06 du canevas ORSEC) ; la fiche du plan est indiquée.
"""

from __future__ import annotations

SOURCE = "Plan d'intervention « Inondation » 2024-2025 — Direction de la protection civile de la wilaya de Béjaïa"

# Fiche 03-01 : « dès réception de l'alerte n° 1 annoncée par Monsieur le Wali ».
DECLENCHEURS_ALERTE_1 = [
    "Menace de catastrophe d'inondation (BMS annonçant une forte pluviométrie)",
    "Lâchers des barrages",
    "Pluies torrentielles",
]

# Fiche 03-01, § 2 : actions à mener par les responsables des modules. Les phases « alerte n° 1 », « alerte n° 2 »
# et « au PCF » relèvent du PCF du module (directeur), la phase « au PCO » du responsable du module sur le site.
PHASES: list[dict] = [
    {
        "code": "alerte_1", "titre": "Alerte n° 1 — phase préparatoire", "role": "directeur_module", "page": 39,
        "consigne": "Dès réception de l'alerte n° 1 annoncée par Monsieur le Wali, le responsable du module actionne "
                    "le plan d'action suivant.",
        "actions": [
            ("a1_alerte", "Met en état d'alerte ses collaborateurs"),
            ("a1_consigne", "Consigne le personnel du module"),
            ("a1_moyens", "Prépare les moyens matériels du module susceptibles d'être engagés"),
            ("a1_meteo", "S'informe des conditions météorologiques"),
            ("a1_compte_rendu", "Rend compte au wali des mesures prises"),
        ],
        "suite": "Sur instruction de Monsieur le Wali, le responsable du module met fin à l'alerte n° 1 et met en "
                 "œuvre l'alerte n° 2.",
    },
    {
        "code": "alerte_2", "titre": "Alerte n° 2 — phase de mise en œuvre", "role": "directeur_module", "page": 39,
        "consigne": "Le responsable du module :",
        "actions": [
            ("a2_moyens", "Met en route les moyens de son module"),
            ("a2_permanence", "Installe une permanence opérationnelle au niveau de ses services"),
            ("a2_compte_rendu", "Rend compte au wali des actions entreprises"),
            ("a2_integration", "Sur décision du wali, s'intègre à l'état-major (PCF) ou rejoint le poste de "
                               "commandement opérationnel (PCO)"),
        ],
        "suite": "",
    },
    {
        "code": "pcf", "titre": "Au poste de commandement fixe (PCF)", "role": "directeur_module", "page": 40,
        "consigne": "Le responsable du module engage les actions suivantes :",
        "actions": [
            ("pcf_presence", "S'assure de la présence du responsable opérationnel et des moyens du module sur le site"),
            ("pcf_disponibilite", "S'assure de la disponibilité des moyens recensés de son module"),
        ],
        "suite": "",
    },
    {
        "code": "pco", "titre": "Au poste de commandement opérationnel (PCO)", "role": "responsable_module", "page": 40,
        "consigne": "Le responsable du module engage les actions suivantes :",
        "actions": [
            ("pco_cos", "Se met, ainsi que ses moyens, à la disposition du commandant des opérations de secours "
                        "(COS) au niveau du PCO"),
            ("pco_base", "Veille à l'implantation de la base logistique de son module"),
            ("pco_echelons", "Vérifie le fonctionnement des échelons de commandement de la base logistique de son "
                             "module"),
            ("pco_engage", "Sur instruction du COS : engage les moyens disponibles de son module"),
            ("pco_complement", "Sur instruction du COS : sollicite auprès du PCF des moyens complémentaires et veille "
                               "à leur réception et à leur intégration à son module"),
        ],
        "suite": "",
    },
]
ACTIONS: dict[str, dict] = {code: phase for phase in PHASES for code, _ in phase["actions"]}

# Fiches 04 à 12 : un module par entrée (numéro de l'application). « equipe » : fiche 03-01, § 1.
MODULES: dict[int, dict] = {
    1: {
        "fiche": "04", "intitule": "Secours, sauvetage et évacuation", "equipe": "a) Protection civile",
        "autorite": "Direction de la protection civile de la wilaya",
        "missions": ["Secours, sauvetage et évacuation des sinistrés (équipe de première intervention)."],
        "unites_titre": "Unités devant fournir un support au module (fiche 04-05)",
        "unites": [],  # rempli plus bas (UNITES_PROTECTION_CIVILE)
        "moyens_titre": "Moyens non roulants pour les inondations (fiche 04-05, légende)",
        "moyens": [
            "EPL — embarcation pneumatique légère : secours nautique, sauvetage, reconnaissance, transport de victimes "
            "et de personnel spécialisé",
            "EPSR — embarcation pneumatique semi-rigide : même usage",
            "EFP — embarcation à fond plat : même usage",
            "MPE — motopompe d'épuisement : épuisement des eaux en inondations",
            "GE — groupe électrogène : production d'électricité en zone sinistrée",
            "GME — groupe mobile d'éclairage : éclairage nocturne des zones d'intervention",
        ],
    },
    2: {
        "fiche": "05", "intitule": "Sécurité et ordre public", "equipe": "b) Sûreté nationale, Gendarmerie nationale",
        "autorite": "Chef de sûreté de wilaya et commandant du groupement de la Gendarmerie nationale, selon la "
                    "compétence territoriale",
        "missions": [
            "Assurer la sécurité des personnes et des biens.",
            "Maintenir l'ordre public.",
            "Organiser la circulation des personnes et des biens.",
            "Réprimer les infractions commises dans les zones sinistrées.",
            "Assurer les opérations d'identification des victimes blessées ou décédées.",
            "Veiller à la récupération ou à la sauvegarde des archives.",
        ],
        "unites_titre": "Unités devant fournir des moyens au module (fiches 05-02 et 05-04)",
        "unites": [f"{rang} sûreté urbaine" for rang in ("1re", "2e", "3e", "4e", "5e", "6e", "7e", "8e")]
                  + ["Compagnies territoriales et brigades de la Gendarmerie nationale"],
        "moyens_titre": "",
        "moyens": [],
    },
    3: {
        "fiche": "07", "intitule": "Prise en charge hospitalière et psychologique des sinistrés et hygiène des lieux",
        "equipe": "c) Direction de la santé", "autorite": "Directeur de la santé",
        "missions": [
            "Dès l'alerte, faire le point des places disponibles dans les différents centres hospitaliers.",
            "Prévoir des équipes médicales pour l'accueil médical.",
            "Prévoir la mobilisation de tous les produits médicaux nécessaires pour les soins et la désinfection.",
            "Assurer les opérations de santé publique : prévention des maladies et épidémies, contrôle sanitaire des "
            "produits alimentaires.",
            "Assurer l'hygiène du milieu sur les sites d'accueil des sinistrés.",
            "Assurer l'évacuation sanitaire.",
        ],
        "unites_titre": "Infrastructures sanitaires devant fournir des moyens au module (fiches 07-02 à 07-04)",
        "unites": [],  # rempli plus bas (ETABLISSEMENTS_SANTE)
        "moyens_titre": "Moyens à recenser (fiche 07-03)",
        "moyens": ["Professeurs, docents, maîtres assistants, chirurgiens, médecins spécialistes et généralistes, "
                   "ISP, conducteurs auto", "Véhicules de liaison, ambulances, transport lourd, lits d'hospitalisation",
                   "Plateaux techniques (fiche 07-04) : blocs et salles opératoires, radiologie, laboratoire, point de "
                   "transfusion sanguine, service des urgences"],
    },
    5: {
        "fiche": "10", "intitule": "Solidarité, actions humanitaires et approvisionnements",
        "equipe": "h) DCP, DASS, Croissant-Rouge algérien", "autorite": "Directeur du commerce",
        "missions": [
            "Évaluer et satisfaire les besoins alimentaires de la population sinistrée et des équipes engagées dans "
            "le dispositif de secours.",
            "Installer une base logistique pour la réception et la distribution des secours en nature à la "
            "population sinistrée.",
            "Prévoir une base de repos et de restauration pour les équipes engagées dans le dispositif de secours.",
            "Rétablir dès que possible le circuit normal de distribution des produits de première nécessité.",
        ],
        "unites_titre": "Unités devant fournir des moyens au module (fiches 10-02 à 10-05)",
        "unites": ["Croissant-Rouge algérien (fiche 10-05)"],
        "moyens_titre": "Moyens à recenser (fiche 10-04)",
        "moyens": ["Médecins, TS santé, personnel HS, chauffeurs, agents de maîtrise",
                   "Ambulances et infirmeries, motopompes et citernes tractées, chariots automoteurs de manutention"],
    },
    6: {
        "fiche": "11", "intitule": "Énergie", "equipe": "i) DEM, Sonelgaz, Naftal", "autorite": "Direction de l'énergie",
        "missions": [
            "Assurer la fourniture des produits énergétiques au profit des dispositifs de secours et de la population.",
            "Rétablir dès que possible le réseau public de distribution de l'énergie.",
        ],
        "unites_titre": "Unités devant fournir des moyens au module (fiche 11-03)", "unites": ["Sonelgaz", "Naftal"],
        "moyens_titre": "Moyens à recenser (fiche 11-04)",
        "moyens": ["Électriciens, électromécaniciens, conducteurs (poids lourds, transports en commun, véhicules légers, "
                   "engins, grues), TS et ingénieurs télécom",
                   "Camions à benne et plateau, camions remorques, camions-citernes, grues, citernes, groupes "
                   "électrogènes, ambulances, camions ravitailleurs en gaz butane et carburant, chargeurs, "
                   "compresseurs d'air, girafes d'éclairage"],
    },
    7: {
        "fiche": "09", "intitule": "Hébergement provisoire", "equipe": "g) DUAC, DL, DEP",
        "autorite": "Directeur de l'urbanisme, de l'architecture et de la construction et directeur des équipements "
                    "publics (responsabilité conjointe)",
        "missions": [
            "Faire un recensement des sites susceptibles d'accueillir la population sinistrée et installer une base "
            "logistique.",
            "Aménager les sites et installer les tentes, cabines, etc. destinés à accueillir les sinistrés.",
            "Gérer, en collaboration avec le CRA, les effets divers (couvertures, effets vestimentaires, etc.) "
            "destinés à la population sinistrée et veiller à leur attribution.",
            "Faire un inventaire exhaustif des matériels et équipements qui lui sont affectés ou remis.",
            "Installer des plaques indicatrices pour indiquer les lieux des sites d'accueil.",
            "Définir les conditions de récupération des habitations affectées par la catastrophe.",
        ],
        "unites_titre": "Services devant fournir des moyens au module (fiches 09-01, 09-02, 09-04)",
        "unites": ["DUAC et ses unités", "DEP et ses unités", "Direction du logement"],
        "moyens_titre": "", "moyens": [],
    },
    8: {
        "fiche": "08", "intitule": "Travaux publics", "equipe": "f) Direction des travaux publics",
        "autorite": "Directeur des travaux publics",
        "missions": [
            "Pourvoir le dispositif de secours en moyens de travaux publics.",
            "Assurer le rétablissement des infrastructures de base.",
            "Assurer le déneigement des sites enclavés.",
            "Procéder aux travaux de terrassement pour l'aménagement des sites d'accueil.",
            "Intervenir sur le terrain par l'intermédiaire des subdivisions territoriales de la wilaya.",
        ],
        "unites_titre": "Unités devant fournir des moyens au module (fiches 08-02 et 08-03)",
        "unites": ["Subdivisions territoriales des travaux publics", "Entreprises installées sur le territoire de la wilaya"],
        "moyens_titre": "Moyens à recenser (fiches 08-04 et 08-05)",
        "moyens": ["Personnel spécialisé, conducteurs poids lourds et légers, agents d'entretien, maintenance, agents de "
                   "sécurité, conducteurs d'engins et de transport, agents polyvalents",
                   "Véhicules de liaison 4×4, camions benne, ambulances, groupes électrogènes, motopompes, niveleuses, "
                   "tracteurs, porte-chars, camions-citernes, bulldozers, chargeurs, compresseurs, pelles chargeuses, "
                   "chasse-neige, grues"],
    },
    9: {
        "fiche": "06", "intitule": "Alimentation en eau potable", "equipe": "e) Direction des ressources en eau",
        "autorite": "Directeur des ressources en eau",
        "missions": [
            "Fournir tous les renseignements susceptibles d'aider les équipes de secours engagées sur le terrain.",
            "Prendre en charge les autres actions du secteur de l'hydraulique, notamment l'assainissement, "
            "l'évacuation et le traitement des eaux usées.",
            "Assurer l'alimentation en eau de la ou des zones sinistrées et des sites d'accueil, et garantir sa "
            "bonne qualité.",
        ],
        "unites_titre": "Unités devant fournir des moyens au module (fiches 06-02 et 06-03)",
        "unites": ["ADE Béjaïa", "ONA Béjaïa"],
        "moyens_titre": "Moyens à recenser (fiche 06-03)",
        "moyens": ["Cadres, agents de maîtrise, agents d'exécution",
                   "Véhicules légers de liaison, véhicules lourds, engins TP (pelle chargeur), groupes de soudure, "
                   "groupes motopompes"],
    },
    12: {
        "fiche": "12", "intitule": "Transport", "equipe": "d) Direction des transports",
        "autorite": "Direction des transports",
        "missions": [
            "Installer une base pour la réception et le stationnement des moyens de transport.",
            "Faire un inventaire exhaustif et exercer une bonne gestion des moyens de transport mis à sa disposition.",
            "Établir une carte des routes et des voies de circulation susceptibles d'être utilisées, et la tenir à jour.",
            "Faire assurer le transport des équipes engagées dans les opérations de secours.",
            "Faire assurer l'évacuation des personnes et des biens de la zone sinistrée vers les sites d'accueil.",
            "Faire assurer le transport des matériels et équipements divers.",
        ],
        "unites_titre": "Unités devant fournir des moyens au module (fiche 12-02)",
        "unites": ["Unités de transport installées sur le territoire de la wilaya"],
        "moyens_titre": "Moyens à recenser (fiche 12-03)",
        "moyens": ["Cadres dirigeants et techniques, agents de maîtrise, agents d'exécution",
                   "Véhicules légers, véhicules lourds, tracteurs, bus"],
    },
}
MODULES_INONDATION = sorted(MODULES)

# Fiche 04-05 : unités devant fournir un support au module « Secours, sauvetage et évacuation ».
# (désignation telle qu'écrite dans le plan, commune d'implantation)
UNITES_PROTECTION_CIVILE: list[tuple[str, str]] = [
    ("DPC et parc", "Béjaïa"), ("UPPC Béjaïa", "Béjaïa"), ("Unité marine", "Béjaïa"), ("UPC Akbou", "Akbou"),
    ("UPC Sidi Aïch", "Sidi Aïch"), ("UPC Amizour", "Amizour"), ("UPC Kherrata", "Kherrata"), ("UPC Aokas", "Aokas"),
    ("UPC Tazmalt", "Tazmalt"), ("UPC El Kseur", "El Kseur"), ("UPC Adekar", "Adekar"), ("UPC Seddouk", "Seddouk"),
    ("UPC Ighil Ali", "Ighil Ali"), ("UPC Souk El Tenine", "Souk El Tenine"), ("UPC Tichy", "Tichy"),
    ("UPC Beni Maouche", "Beni Maouche"), ("UPC Chemini", "Chemini"), ("US Akfadou", "Akfadou"),
    ("US Tizi N'Berber", "Tizi N'Berber"), ("US Oued Ghir", "Oued Ghir"), ("PA Ilmaten", "Fenaïa Ilmaten"),
    ("PSR Bordj Mira", "Taskriout"),
]
MODULES[1]["unites"] = [nom for nom, _ in UNITES_PROTECTION_CIVILE] + ["Colonne mobile"]

# Fiches 07-03 et 07-04 : établissements de santé (désignation, commune).
ETABLISSEMENTS_SANTE: list[tuple[str, str]] = [
    ("CHU de Béjaïa", "Béjaïa"), ("EPH Aokas", "Aokas"), ("EPH Akbou", "Akbou"), ("EPH Sidi Aïch", "Sidi Aïch"),
    ("EPH Kherrata", "Kherrata"), ("EPH Amizour", "Amizour"), ("EHS Ilmaten", "Fenaïa Ilmaten"),
    ("EPSP Béjaïa", "Béjaïa"), ("EPSP Aokas", "Aokas"), ("EPSP Tazmalt", "Tazmalt"), ("EPSP Seddouk", "Seddouk"),
    ("EPSP Sidi Aïch", "Sidi Aïch"), ("EPSP Adekar", "Adekar"), ("EPSP Kherrata", "Kherrata"),
    ("EPSP El Kseur", "El Kseur"),
]
MODULES[3]["unites"] = [nom for nom, _ in ETABLISSEMENTS_SANTE]

# Fiche 09-03 : sites de recasement d'urgence. (secteur, commune, sites) — texte du plan.
SITES_HEBERGEMENT: list[tuple[str, str, list[str]]] = [
    ("Béjaïa", "Béjaïa", ["09 lycées", "13 écoles fondamentales", "Salle de sport", "Voûte", "Salle bleue",
                          "Écoles primaires"]),
    ("Sidi Aïch", "Sidi Aïch", ["Technicum", "Lycée Taous Amrouche", "CFPA", "École fondamentale B04"]),
    ("Sidi Aïch", "Leflaye", ["Voûte communale", "Salle de sport", "École primaire", "École fondamentale B04"]),
    ("El Kseur", "El Kseur", ["Stade communal", "Salle de cinéma", "Marché communal", "CFPA Berchiche",
                              "Lycée 1000/300", "Cité universitaire 01 et 02"]),
    ("El Kseur", "Toudja", ["Lycée de Toudja"]),
    ("Amizour", "Amizour", ["Lycée mixte", "Lycée Fatma N'Soumer", "CEM 800/200", "CEM 600/200",
                            "École fondamentale Mardj Ouamane"]),
    ("Tichy", "Tichy", ["CEM Driss", "Lycée Tassift", "CEM Bensaid", "École fondamentale B06 cité Ben Said", "CSP"]),
    ("Tichy", "Tala Hamza", ["CEM Ighil Oubarouak", "CEM Tala Hamza centre", "École primaire Ighil Oubarouak",
                             "École primaire Ireyahane", "Boussaltane"]),
    ("Aokas", "Aokas", ["Centre culturel", "Voûte", "Maison de jeunes", "École primaire Felkai",
                        "École primaire cité des Palmiers", "02 lycées", "École fondamentale B06 Aokas"]),
    ("Aokas", "Tizi N'Berber", ["Salle de sport de Tizi N'Berber", "École fondamentale B06 Tizi N'Berber"]),
    ("Beni Maouche", "Beni Maouche", ["02 lycées", "01 école fondamentale", "04 écoles primaires", "01 CFPA"]),
    ("Tazmalt", "Tazmalt", ["02 lycées", "02 CEM", "09 écoles primaires", "Parc communal"]),
    ("Tazmalt", "Boudjellil", ["Lycée", "02 CEM", "École primaire"]),
    ("Tazmalt", "Beni Mellikeche", ["02 CEM", "06 écoles primaires", "01 lycée"]),
    ("Chemini", "Chemini", ["Stade communal", "Voûte", "Salle de sport", "Crèche", "10 écoles primaires", "03 CEM",
                            "02 lycées", "Maison de jeunes", "CFPA", "Bibliothèque"]),
    ("Chemini", "Akfadou", ["Voûte", "07 écoles primaires", "02 CEM", "Lycée", "Maison de jeunes"]),
    ("Chemini", "Tibane", ["01 CEM", "04 écoles primaires", "Maison de jeunes", "Bibliothèque", "Salle de sport"]),
    ("Chemini", "Souk Oufella", ["01 CEM", "06 écoles primaires", "Maison de jeunes", "Bibliothèque"]),
    ("Ighil Ali", "Ighil Ali", ["Lycée", "Voûte", "Salle de sport", "École fondamentale B05"]),
    ("Ighil Ali", "Aït R'zine", ["Voûte", "04 écoles fondamentales", "03 écoles primaires"]),
    ("Akbou", "Akbou", ["01 technicum", "04 lycées", "Salle de sport", "04 écoles fondamentales"]),
    ("Akbou", "Tamokra", ["École fondamentale", "01 école primaire"]),
    ("Akbou", "Chellata", ["02 écoles fondamentales", "02 écoles primaires"]),
    ("Akbou", "Ighram", ["02 écoles fondamentales", "02 écoles primaires"]),
    ("Seddouk", "Seddouk", ["Lycée", "Technicum", "CFPA", "05 écoles primaires", "02 écoles fondamentales"]),
    ("Seddouk", "Bouhamza", ["École fondamentale B05", "01 CEM", "05 écoles primaires", "01 lycée"]),
    ("Seddouk", "Amalou", ["04 écoles primaires", "02 CEM", "01 lycée"]),
    ("Seddouk", "M'Cisna", ["04 écoles primaires", "02 CEM"]),
    ("Timezrit", "Timezrit", ["02 lycées", "03 écoles fondamentales", "01 école primaire"]),
    ("Darguina", "Darguina", ["01 CEM", "01 école fondamentale", "01 lycée"]),
    ("Darguina", "Taskriout", ["01 CEM", "01 école fondamentale", "01 lycée"]),
    ("Darguina", "Aït Smail", ["02 CEM", "01 école primaire", "01 lycée"]),
    ("Adekar", "Adekar", ["01 voûte", "02 lycées", "06 classes", "Centre culturel", "03 écoles fondamentales",
                          "Ancien CEM", "École primaire"]),
    ("Souk El Tenine", "Souk El Tenine", ["02 lycées", "CEM B07", "07 écoles fondamentales B05"]),
    ("Barbacha", "Barbacha", ["01 lycée", "01 CEM", "01 école primaire"]),
    ("Kherrata", "Kherrata", ["02 lycées", "Technicum", "CFPA", "04 CEM"]),
    ("Draâ El Kaïd", "Draâ El Kaïd", ["02 lycées", "01 CEM", "01 école primaire"]),
]

# Bilan de la campagne feux de forêts 2024 (DPC de Béjaïa, p. 3-5) et bilan plages et feux de forêts 2024-2025
# (arrêté au 21/09/2025, p. 2). Un feu « important » a causé des dégâts d'au moins 1 ha de végétation.
BILAN_FEUX: dict = {
    "source": "Bilan de la campagne feux de forêts 2024 et bilan plages et feux de forêts 2024-2025 (arrêté au "
              "21/09/2025) — DPC de la wilaya de Béjaïa",
    "annees": [
        {"annee": 2024, "periode": "juin à octobre 2024", "feux": 466, "hectares": 504.077, "importants": 58},
        {"annee": 2025, "periode": "juin au 21 septembre 2025", "feux": 467, "hectares": 903.52, "importants": 91},
    ],
    # 2024, par mois : feux, interventions, surfaces brûlées en hectares par nature.
    "mois_2024": [
        {"mois": "Juin", "feux": 105, "interventions": 138, "forets": 0, "maquis": 1.53, "broussailles": 17.717,
         "recoltes": 1.51, "fourrages": 4.875},
        {"mois": "Juillet", "feux": 132, "interventions": 227, "forets": 47.5, "maquis": 49.52, "broussailles": 102.505,
         "recoltes": 2.23, "fourrages": 1.005},
        {"mois": "Août", "feux": 105, "interventions": 208, "forets": 136.2, "maquis": 3.6, "broussailles": 65.445,
         "recoltes": 0, "fourrages": 2.325},
        {"mois": "Septembre", "feux": 62, "interventions": 101, "forets": 1.2, "maquis": 6.98, "broussailles": 25.665,
         "recoltes": 0, "fourrages": 1.035},
        {"mois": "Octobre", "feux": 62, "interventions": 96, "forets": 3.07, "maquis": 6.15, "broussailles": 19.845,
         "recoltes": 0, "fourrages": 1.17},
    ],
    "natures_2024": {"forets": 187.97, "maquis": 67.78, "broussailles": 231.177, "recoltes": 3.74, "fourrages": 10.41,
                     "arbres_fruitiers": 9410},
    "pertes_2024": {"intoxications_fumee": 15, "brules_blesses": 0, "deces": 0, "habitations_touchees": 3,
                    "ruches": 1, "bottes_foin": 2192},
    "note": "Feu important : dégâts d'au moins 1 hectare de végétation.",
}

# Bilan feux de forêts 2024 (p. 1-2) : campagne de sensibilisation à la prévention des feux de forêts menée par la
# DPC de Béjaïa (texte arabe du bilan, traduit). (date, commune, lieu, partenaires) ; date ISO ou période.
SENSIBILISATION_FEUX_2024: list[tuple[str, str, str, str]] = [
    ("2024-05-06", "Beni Djellil", "Beni Djellil centre", ""),
    ("2024-05-06", "Souk El Tenine", "Souk El Ténine centre", ""),
    ("2024-05-08", "Melbou", "Melbou centre", ""),
    ("2024-05-08", "Ouzellaguen", "Centre de formation professionnelle d'Ouzellaguen", ""),
    ("2024-05-09", "Souk El Tenine", "Centre-ville de Souk El Ténine", ""),
    ("2024-05-09", "Aokas", "Commune d'Aokas", ""),
    ("2024-05-09", "Tamridjet", "Commune de Tamridjet", ""),
    ("2024-05-09", "Tizi N'Berber", "Trois-Chemins, commune de Tizi N'Berber", ""),
    ("2024-05-11", "Adekar", "Commune d'Adekar", ""),
    ("2024-05-14", "Béjaïa", "Bibliothèque communale de Béjaïa", "Organisée par la cour de Béjaïa"),
    ("2024-05-17", "Béjaïa", "Parc national de Gouraya – plage des Aiguades", ""),
    ("2024-05-17", "Ouzellaguen", "Commune d'Ouzellaguen", ""),
    ("2024-05-21", "El Kseur", "Route à sens unique d'El Kseur", ""),
    ("2024-05-22", "Adekar", "Exercice du plan de secours par le wali : feux de forêts, plusieurs unités engagées",
     "Plusieurs chaînes de télévision"),
    ("2024-05-22", "El Kseur", "Commune d'El Kseur", ""),
    ("2024-05-28", "Ighil Ali", "Commune d'Ighil Ali", ""),
    ("2024-05-30", "Oued Ghir", "Écoles primaires de la commune d'Oued Ghir", ""),
    ("2024-06-01", "El Kseur", "Route nationale n° 12, El Kseur",
     "Conservation des forêts, association des chasseurs, commune, scouts"),
    ("2024-06-04", "Oued Ghir", "Oued Ghir", "Conservation des forêts, association des chasseurs, commune, scouts"),
    ("2024-06-05", "Amizour", "Polyclinique d'Amizour", ""),
    ("2024-06-07", "Tichy", "Polyclinique et centre sportif de proximité de Tichy", ""),
    ("2024-06-08", "Tichy", "Centre sportif de proximité de Tichy", ""),
    ("2024-06-20", "Chemini", "Chemini centre", ""),
    ("2024-06-22", "Tizi N'Berber", "Commune de Tizi N'Berber", ""),
    ("2024-06-25", "Toudja", "Toudja", ""),
    ("2024-06-26", "Amizour", "Maison de la culture d'Amizour", ""),
    ("2024-06-29", "Taskriout", "Barrage fixe de Bordj Mira, RN9, commune de Taskriout",
     "Conservation des forêts, association des chasseurs, commune, scouts"),
    ("2024-06-30", "Tichy", "Tichy", ""),
    ("2024-07-07", "Ighil Ali", "Commune d'Ighil Ali", ""),
    ("2024-08-03", "Béjaïa", "Université Abderrahmane Mira, Targa Ouzemour", "Plusieurs acteurs"),
    ("juillet à octobre 2024", "Béjaïa", "Radio Béjaïa Soummam, chaque dimanche", ""),
]

# Fiche 03, § 2 (p. 36) : seule la première ligne a été remise.
POINTS_SENSIBLES: list[tuple[str, str, str]] = [
    ("Béjaïa", "Aéroport", "Bureau régional de météorologie"),
]

# Voies systématiquement inondées à éviter par fortes pluies (points noirs, p. 11 ; zones de la fiche 03).
VOIES_A_EVITER: list[tuple[str, str]] = [
    ("Béjaïa", "Trémie du carrefour Amriw"),
    ("Béjaïa", "Boulevard de l'ALN des Aurès, Sidi Ahmed, Krim-Belkacem"),
    ("Béjaïa", "Boulevard Amirouche, jusqu'au carrefour avec l'avenue de la Liberté"),
    ("El Kseur", "RN26 — sens unique"),
    ("Oued Ghir", "Entrée d'Oued Ghir et RN26"),
    ("Ouzellaguen", "Centre-ville RN26 (Ifri)"),
]
