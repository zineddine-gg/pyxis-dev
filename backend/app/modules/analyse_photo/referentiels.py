"""Listes fermées de l'analyse des photos (suite 5, tâches 32 et 33). Choix de l'application, aucun texte ne les fixe.

Les valeurs du modèle sont les mêmes que dans ai-service/app/vision/schema.py : le serveur de l'application les
contrôle de nouveau à la réception (une valeur hors liste est refusée, jamais devinée).
"""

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
CONFIANCES = ("forte", "moyenne", "faible")
DEGATS = ("aucun", "legers", "importants", "impossible_a_dire")
PASSAGES = ("libre", "gene", "coupe", "non_visible")
OUI_NON = ("oui", "non", "incertain")
QUALITES = ("bonne", "faible", "inexploitable")

# Accord entre le type d'événement choisi par le citoyen et ce que la photo montre : éléments qu'on s'attend à voir.
# Un type absent (canicule, fuite de gaz, épidémie, rassemblement…) ne se voit pas sur une photo : « non comparable ».
ATTENDUS: dict[str, frozenset[str]] = {
    "seisme": frozenset(
        {"batiment_effondre", "batiment_fissure", "route_effondree", "pont_endommage", "glissement_terrain"}
    ),
    "glissement_terrain": frozenset(
        {"glissement_terrain", "route_effondree", "route_bloquee", "batiment_effondre", "batiment_fissure"}
    ),
    "inondation": frozenset({"inondation"}),
    "submersion_marine": frozenset({"inondation"}),
    "tempete": frozenset({"arbre_ou_poteau_tombe", "route_bloquee", "batiment_fissure", "inondation"}),
    "froid_neige": frozenset({"neige_ou_verglas", "route_bloquee"}),
    "incendie_foret": frozenset({"feu", "fumee"}),
    "incendie": frozenset({"feu", "fumee"}),
    "accident_industriel": frozenset({"feu", "fumee", "pollution_visible", "batiment_effondre"}),
    "pollution": frozenset({"pollution_visible", "fumee"}),
    "accident_route": frozenset({"accident_vehicules", "route_bloquee"}),
    "accident": frozenset({"accident_vehicules", "route_bloquee"}),
}

# Suite 7, tâche 49 : type proposé au PCO quand la photo montre autre chose que le type déclaré (bouton « Corriger le
# type : … »). Choix de l'application : seulement les éléments qui désignent un seul type sans hésitation ; les autres
# (bâtiment effondré, route effondrée, fumée…) peuvent venir de plusieurs catastrophes : le PCO choisit lui-même dans
# « Autre type… ». Rien n'est corrigé sans son clic.
TYPE_PROPOSE: dict[str, str] = {
    "feu": "incendie_foret",
    "inondation": "inondation",
    "glissement_terrain": "glissement_terrain",
    "accident_vehicules": "accident_route",
    "pollution_visible": "pollution",
    "neige_ou_verglas": "froid_neige",
    "arbre_ou_poteau_tombe": "tempete",
}

# Cause probable : types de catastrophe (C1 à C10) qui peuvent expliquer un élément vu. La photo ne dit jamais la
# cause ; elle vient d'un plan déclenché ou de signalements proches et récents, et s'affiche toujours « à vérifier ».
CAUSES_POSSIBLES: dict[str, tuple[str, ...]] = {
    "batiment_effondre": ("C1", "C2", "C5"),
    "batiment_fissure": ("C1", "C2"),
    "route_effondree": ("C1", "C2"),
    "pont_endommage": ("C1", "C2"),
    "glissement_terrain": ("C1", "C2"),
    "route_bloquee": ("C1", "C2", "C3"),
    "inondation": ("C2", "C3"),
    "arbre_ou_poteau_tombe": ("C3",),
    "neige_ou_verglas": ("C3",),
    "feu": ("C4", "C5"),
    "fumee": ("C4", "C5"),
    "pollution_visible": ("C9", "C5"),
}

# Avis de la Protection civile sur l'analyse.
AVIS = ("juste", "en_partie_juste", "fausse")
MOTIFS_AVIS = {
    "element_oublie": ("Un élément visible a été oublié", "تم إغفال عنصر ظاهر"),
    "element_en_trop": ("Un élément annoncé n'est pas sur la photo", "عنصر مذكور غير موجود في الصورة"),
    "confiance_mal_placee": ("Confiance trop haute ou trop basse", "درجة الثقة مرتفعة أو منخفضة أكثر من اللازم"),
    "degats_mal_estimes": ("Dégâts mal estimés", "تقدير خاطئ للأضرار"),
    "passage_mal_estime": ("Passage mal estimé", "تقدير خاطئ لحالة الممر"),
    "personnes_mal_estimees": ("Personnes ou danger mal estimés", "تقدير خاطئ للأشخاص أو للخطر"),
    "piege": (
        "Confusion (cuisine, barbecue, coucher de soleil, brouillard, travaux…)",
        "خلط (مطبخ، شواء، غروب الشمس، ضباب، أشغال…)",
    ),
    "hors_sujet_mal_juge": ("Photo jugée à tort hors sujet ou dans le sujet", "حكم خاطئ على أن الصورة خارج الموضوع أو ضمنه"),
    "photo_inexploitable": ("Photo trop floue ou trop sombre pour juger", "الصورة غير واضحة أو مظلمة جدًا للحكم"),
    "autre": ("Autre (préciser)", "أخرى (يرجى التوضيح)"),
}
LIBELLES_AVIS = {
    "juste": ("Juste", "صحيح"),
    "en_partie_juste": ("En partie juste", "صحيح جزئيًا"),
    "fausse": ("Fausse", "خاطئ"),
}
PRECISION_MAX = 500
