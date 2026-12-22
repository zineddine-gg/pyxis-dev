"""Listes fermées de la proposition de moyens (suite 7, tâche 50). Choix de l'application sauf mention contraire.

- Tâches : les missions types des 13 modules (`redaction.referentiel.MISSIONS_TYPE`, d'après le canevas ORSEC). Le
  code d'une tâche est « T<module>-<rang> » (rang à partir de 1) ; il ne change pas tant que la liste ne change pas.
  La traduction arabe est celle de l'application (aucun texte officiel arabe de ces missions dans le dépôt).
- Renforts : modules de la case « Intervention » du type (table de l'OC-11, `ModuleRepository.modules_for`) ; les
  missions envoyées avec la demande sont les phrases déjà proposées à la main (`renforts.referentiel.suggestions`).
- Moyens : les types de l'inventaire des modules (`moyens.models.Moyen.type`).
- Règles sans IA : quand le modèle est éteint, trop lent ou injoignable (voir `regles` dans service.py).
"""

from __future__ import annotations

from app.modules.redaction.referentiel import MISSIONS_TYPE

# Traduction de l'application, dans l'ordre de MISSIONS_TYPE (même nombre de phrases par module).
_MISSIONS_AR: dict[int, list[str]] = {
    1: ["إسعاف وإنقاذ الأشخاص المعرضين للخطر", "إجلاء المنكوبين نحو أماكن آمنة", "مكافحة الحريق وامتداداته"],
    2: ["ضمان النظام العام وأمن الممتلكات", "تنظيم حركة المرور ومسالك الإسعاف", "حماية المناطق المنكوبة والمخلاة"],
    3: ["التكفل بالجرحى وتوجيههم نحو المستشفيات", "ضمان الدعم النفسي للمنكوبين", "السهر على نظافة الأماكن وجودة المياه"],
    4: ["إعلام السكان ونشر التعليمات", "ضمان الاتصال بوسائل الإعلام", "مسك السجل اليومي للإعلام"],
    5: ["تموين المنكوبين بالماء والمواد الغذائية", "إحصاء الهبات وتوزيعها", "مرافقة العائلات المنكوبة"],
    6: ["قطع الكهرباء والغاز أو إعادتهما", "تأمين المنشآت الطاقوية", "تزويد المواقع ذات الأولوية بالكهرباء (مولدات)"],
    7: ["إحصاء مواقع الإيواء المؤقت", "تجهيز مراكز الاستقبال وتسييرها", "مسك سجل الأشخاص المأويين"],
    8: ["فتح طرق الوصول ورفع الأنقاض", "تقييم ثبات البنايات", "إعادة شبكات الطرق"],
    9: ["ضمان التزويد بالماء الشروب", "مراقبة المنشآت المائية", "تسيير التطهير"],
    10: ["إحصاء العتاد والتجهيزات القابلة للتعبئة", "وضع العتاد تحت تصرف المقاييس المشاركة", "متابعة استعمال العتاد وإرجاعه"],
    11: ["ضمان الاتصالات بين مراكز القيادة", "إعادة شبكات الاتصالات", "توفير وسائل الاتصال اللاسلكي للإسعاف"],
    12: ["وضع وسائل النقل تحت التصرف", "تنظيم رحلات الإجلاء", "نقل التعزيزات والعتاد"],
    13: ["إنجاز الخبرات التقنية للمنشآت", "تقييم الأضرار", "تقديم المشورة للسلطة حول الأخطار المتبقية"],
}


def tache_utile(tache: dict, type_code: str | None) -> bool:
    """19/12 : la lutte contre l'incendie n'est proposée que pour un feu de forêt (C4) ou un risque industriel (C5) ;
    elle était proposée aussi pour une inondation (choix de l'application)."""
    if "incendie" in tache["fr"].lower():
        return type_code in ("C4", "C5")
    return True


def taches_du_module(numero: int) -> list[dict]:
    """Tâches du module : code, texte français, texte arabe."""
    francais = MISSIONS_TYPE.get(numero, [])
    arabe = _MISSIONS_AR.get(numero, [])
    return [
        {"code": f"T{numero}-{rang}", "fr": texte, "ar": arabe[rang - 1] if rang <= len(arabe) else texte}
        for rang, texte in enumerate(francais, start=1)
    ]


# Priorité d'une tâche : 1 tout de suite, 2 ensuite, 3 quand c'est possible.
PRIORITES: dict[int, tuple[str, str]] = {
    1: ("Tout de suite", "فورًا"),
    2: ("Ensuite", "بعد ذلك"),
    3: ("Quand c'est possible", "عند الإمكان"),
}

TYPES_MOYEN: dict[str, tuple[str, str]] = {
    "vehicule": ("Véhicules", "مركبات"),
    "engin": ("Engins", "آليات"),
    "materiel": ("Matériel", "عتاد"),
    "equipe": ("Équipes", "فرق"),
    "medical": ("Moyens médicaux", "وسائل طبية"),
    "reserve": ("Réserve de la wilaya", "احتياطي الولاية"),
}

# Plafonds (choix de l'application) : au-delà, la ligne est refusée.
AGENTS_PAR_LIGNE_MAX = 50
QUANTITE_MOYEN_MAX = 999
RENFORTS_MAX = 12
MISSIONS_PAR_RENFORT = 2

# Lignes retirées par le serveur : motif et libellés.
MOTIFS_RETRAIT: dict[str, tuple[str, str]] = {
    "module_inexistant": ("Module inexistant", "مقياس غير موجود"),
    "module_non_prevu": ("Module non prévu pour ce type de catastrophe", "مقياس غير مقرر لهذا النوع من الكوارث"),
    "renfort_reserve_protection_civile": (
        "Seule la Protection civile demande des renforts", "الحماية المدنية وحدها تطلب التعزيزات"
    ),
    "nombre_superieur_agents_libres": ("Plus d'agents que d'agents libres", "عدد أكبر من الأعوان المتاحين"),
    "nombre_invalide": ("Nombre invalide", "عدد غير صالح"),
    "tache_inexistante": ("Tâche absente des missions du module", "مهمة غير موجودة ضمن مهام المقياس"),
    "priorite_invalide": ("Priorité invalide", "أولوية غير صالحة"),
    "moyen_inexistant": ("Moyen inexistant ou absent de l'inventaire du module", "وسيلة غير موجودة في جرد المقياس"),
    "doublon": ("Ligne en double", "سطر مكرر"),
    "ligne_illisible": ("Ligne illisible", "سطر غير مقروء"),
}

# Ce qui manque quand rien n'est valable (« pas assez d'éléments »).
MANQUES: dict[str, tuple[str, str]] = {
    "type": ("Le type de catastrophe n'est pas connu", "نوع الكارثة غير معروف"),
    "gravite": ("La gravité n'est pas fixée", "درجة الخطورة غير محددة"),
    "agents_libres": ("Aucun agent libre dans votre module et votre commune", "لا يوجد عون متاح في مقياسكم وبلديتكم"),
    "position": ("Le lieu n'a pas de position : pas de calcul de distance", "لا يوجد موقع للمكان: لا حساب للمسافة"),
    "photo": ("Aucune analyse de photo", "لا يوجد تحليل للصورة"),
    "taches": ("Aucune tâche du module retenue", "لم تُعتمد أي مهمة للمقياس"),
}

# Avis du PCO sur la proposition (motifs prédéfinis ; précision dictée obligatoire pour « autre »).
AVIS = ("utile", "pas_utile")
MOTIFS_AVIS: dict[str, dict[str, tuple[str, str]]] = {
    "utile": {
        "gain_de_temps": ("M'a fait gagner du temps", "وفّر لي الوقت"),
        "conforme": ("Proche de ce que j'aurais décidé", "قريب مما كنت سأقرره"),
        "rappel_renfort": ("M'a rappelé un renfort utile", "ذكّرني بتعزيز مفيد"),
        "autre": ("Autre (préciser)", "أخرى (يرجى التوضيح)"),
    },
    "pas_utile": {
        "trop_d_agents": ("Trop d'agents proposés", "عدد كبير جدًا من الأعوان"),
        "pas_assez_d_agents": ("Pas assez d'agents proposés", "عدد غير كاف من الأعوان"),
        "agents_mal_choisis": ("Agents mal choisis", "أعوان غير مناسبين"),
        "taches_inadaptees": ("Tâches inadaptées", "مهام غير مناسبة"),
        "renforts_inutiles": ("Renforts inutiles", "تعزيزات غير ضرورية"),
        "renfort_manquant": ("Un renfort nécessaire manque", "ينقص تعزيز ضروري"),
        "trop_lent": ("Arrivée trop tard", "وصلت متأخرة"),
        "autre": ("Autre (préciser)", "أخرى (يرجى التوضيح)"),
    },
}
PRECISION_MAX = 500

# Règles sans IA (choix de l'application) : agents proposés selon la gravité, renforts dès la gravité 3.
AGENTS_PAR_GRAVITE = {1: 1, 2: 2, 3: 3, 4: 4}
GRAVITE_RENFORTS = 3
AGENTS_RENFORT_PAR_GRAVITE = {3: 2, 4: 4}
