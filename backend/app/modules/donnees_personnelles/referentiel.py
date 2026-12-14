"""Suite 4, tâche 27 : motifs prédéfinis (choix de l'application) des demandes sur les données et du registre des
violations. Chaque motif a son libellé en français et en arabe ; une précision dictée peut s'y ajouter (jamais un texte
libre seul)."""

# Délai de réponse : loi 18-07, art. 35 (« dans un délai de dix (10) jours »).
DELAI_REPONSE_JOURS = 10
# Rappel à l'administrateur deux jours avant l'échéance, puis à l'échéance : choix de l'application.
RAPPEL_AVANT_JOURS = 2

TYPES_DEMANDE: dict[str, tuple[str, str]] = {
    "rectification": ("Rectification", "تصحيح"),
    "effacement": ("Effacement", "مسح"),
}

MOTIFS_DEMANDE: dict[str, dict[str, tuple[str, str]]] = {
    "rectification": {
        "nom_inexact": ("Nom inexact", "الاسم غير صحيح"),
        "adresse_electronique_inexacte": ("Adresse électronique inexacte", "البريد الإلكتروني غير صحيح"),
        "telephone_inexact": ("Numéro de téléphone inexact", "رقم الهاتف غير صحيح"),
        "commune_inexacte": ("Commune inexacte", "البلدية غير صحيحة"),
        "signalement_inexact": ("Signalement inexact", "بلاغ غير صحيح"),
        "autre": ("Autre (à préciser)", "سبب آخر (يجب توضيحه)"),
    },
    "effacement": {
        "ne_plus_utiliser": ("Je n'utilise plus l'application", "لم أعد أستعمل التطبيق"),
        "retrait_accord": ("Je retire mon accord", "أسحب موافقتي"),
        "donnees_inutiles": ("Mes données ne sont plus nécessaires", "لم تعد معطياتي ضرورية"),
        "autre": ("Autre (à préciser)", "سبب آخر (يجب توضيحه)"),
    },
}

DECISIONS: dict[str, tuple[str, str]] = {
    "faite": ("Faite", "مُنجزة"),
    "refusee": ("Refusée", "مرفوضة"),
}

MOTIFS_REFUS: dict[str, tuple[str, str]] = {
    "plan_en_cours": (
        "Données encore utiles à un plan ORSEC déclenché (effacées après la levée)",
        "معطيات ما زالت ضرورية لمخطط تنظيم النجدة المفعّل (تُمسح بعد رفعه)",
    ),
    "demande_imprecise": ("Demande imprécise : précisez-la dans une nouvelle demande", "طلب غير دقيق: وضّحه في طلب جديد"),
    "donnees_exactes": ("Les données sont déjà exactes", "المعطيات صحيحة من قبل"),
    "autre": ("Autre (à préciser)", "سبب آخر (يجب توضيحه)"),
}

NATURES_VIOLATION: dict[str, tuple[str, str]] = {
    "acces_non_autorise": ("Accès non autorisé", "دخول غير مرخص"),
    "divulgation": ("Divulgation", "إفشاء"),
    "perte": ("Perte de données", "ضياع معطيات"),
    "modification": ("Modification non autorisée", "تعديل غير مرخص"),
    "vol_materiel": ("Vol ou perte de matériel", "سرقة أو ضياع عتاد"),
    "autre": ("Autre (à préciser)", "سبب آخر (يجب توضيحه)"),
}

MESURES_VIOLATION: dict[str, tuple[str, str]] = {
    "mots_de_passe_reinitialises": ("Mots de passe réinitialisés", "إعادة تعيين كلمات المرور"),
    "comptes_bloques": ("Comptes bloqués", "حظر الحسابات"),
    "acces_retires": ("Accès retirés", "سحب الصلاحيات"),
    "faille_corrigee": ("Faille corrigée", "إصلاح الثغرة"),
    "sauvegarde_restauree": ("Sauvegarde restaurée", "استرجاع النسخة الاحتياطية"),
    "personnes_prevenues": ("Personnes concernées prévenues", "إعلام الأشخاص المعنيين"),
    "autre": ("Autre (à préciser)", "إجراء آخر (يجب توضيحه)"),
}
