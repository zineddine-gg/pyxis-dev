/**
 * Phrases toutes prêtes des champs de saisie (domain/saisie.ts, PhrasesRapides) : motifs, comptes rendus, messages.
 * Ce ne sont pas des données des autorités : de simples raccourcis de rédaction, que l'on complète à la voix ou au
 * clavier. Clés `ph.<groupe>.<n>` ; le nombre de phrases de chaque groupe est dans GROUPES_PHRASES.
 */

export const PH_FR: Record<string, string> = {
  "ph.choose": "Choix rapides (un clic ajoute, un second retire)",

  "ph.horsControle.1": "Moyens du module insuffisants",
  "ph.horsControle.2": "Sinistre en extension",
  "ph.horsControle.3": "Victimes nombreuses",
  "ph.horsControle.4": "Plusieurs sites touchés en même temps",
  "ph.horsControle.5": "Accès impossible pour nos engins",
  "ph.horsControle.6": "Renforts demandés restés sans réponse",

  "ph.demandePlan.1": "Situation hors de contrôle des modules engagés",
  "ph.demandePlan.2": "Plusieurs quartiers touchés",
  "ph.demandePlan.3": "Victimes nombreuses",
  "ph.demandePlan.4": "Sinistrés à héberger",
  "ph.demandePlan.5": "Moyens d'autres modules nécessaires",

  "ph.alertePco.1": "Victimes sur place",
  "ph.alertePco.2": "La situation s'aggrave",
  "ph.alertePco.3": "Danger pour l'équipe",
  "ph.alertePco.4": "Besoin de renfort",
  "ph.alertePco.5": "Accès bloqué",
  "ph.alertePco.6": "Matériel insuffisant",

  "ph.renfortImpossible.1": "Moyens déjà engagés ailleurs",
  "ph.renfortImpossible.2": "Personnel insuffisant",
  "ph.renfortImpossible.3": "Matériel en panne",
  "ph.renfortImpossible.4": "Délai d'arrivée trop long",
  "ph.renfortImpossible.5": "Mission hors de nos attributions",

  "ph.declenchement.1": "Situation hors de contrôle des moyens engagés",
  "ph.declenchement.2": "Demande du PCF",
  "ph.declenchement.3": "Victimes nombreuses",
  "ph.declenchement.4": "Sinistre étendu à plusieurs quartiers",
  "ph.declenchement.5": "Exercice programmé",

  "ph.refusDemande.1": "Situation maîtrisée par les moyens engagés",
  "ph.refusDemande.2": "Informations insuffisantes : complétez la demande",
  "ph.refusDemande.3": "Demande en double",
  "ph.refusDemande.4": "Relève d'un autre territoire",

  "ph.levee.1": "Situation revenue à la normale",
  "ph.levee.2": "Fin des opérations de secours",
  "ph.levee.3": "Relèvement terminé",
  "ph.levee.4": "Sinistrés pris en charge",

  "ph.niveauSuperieur.1": "Moyens de la commune dépassés",
  "ph.niveauSuperieur.2": "Sinistre étendu à plusieurs communes",
  "ph.niveauSuperieur.3": "Moyens de la wilaya nécessaires",
  "ph.niveauSuperieur.4": "Victimes nombreuses",

  "ph.retraitDesignation.1": "Mutation",
  "ph.retraitDesignation.2": "Départ à la retraite",
  "ph.retraitDesignation.3": "Indisponibilité prolongée",
  "ph.retraitDesignation.4": "Changement de fonction",
  "ph.retraitDesignation.5": "Demande de l'intéressé",

  "ph.refusCompte.1": "Personne inconnue du service",
  "ph.refusCompte.2": "Informations incomplètes",
  "ph.refusCompte.3": "Compte déjà existant",
  "ph.refusCompte.4": "Personne étrangère au module",

  "ph.compteRenduAgent.1": "Arrivés sur place",
  "ph.compteRenduAgent.2": "Zone sécurisée",
  "ph.compteRenduAgent.3": "Victimes prises en charge",
  "ph.compteRenduAgent.4": "Personnes mises à l'abri",
  "ph.compteRenduAgent.5": "Situation maîtrisée",
  "ph.compteRenduAgent.6": "Besoin de renfort",
  "ph.compteRenduAgent.7": "Accès difficile",

  "ph.motifAlerte.1": "Aucun sinistre constaté sur place",
  "ph.motifAlerte.2": "Signalement en double",
  "ph.motifAlerte.3": "Adresse introuvable",
  "ph.motifAlerte.4": "Type de catastrophe corrigé",
  "ph.motifAlerte.5": "Gravité corrigée après vérification",

  "ph.relanceFiches.1": "Merci de remettre votre fiche avant l'échéance",
  "ph.relanceFiches.2": "Votre fiche est à corriger",
  "ph.relanceFiches.3": "Complétez les moyens de votre module",
  "ph.relanceFiches.4": "La commission doit bientôt se réunir",

  "ph.messageRenfort.1": "Présentez-vous au point de rendez-vous",
  "ph.messageRenfort.2": "Victimes sur place : venez vite",
  "ph.messageRenfort.3": "Prévoyez votre autonomie (eau, carburant)",
  "ph.messageRenfort.4": "Contactez le PCO à l'arrivée",

  "ph.avisRenfort.1": "Renfort arrivé à temps",
  "ph.avisRenfort.2": "Renfort arrivé en retard",
  "ph.avisRenfort.3": "Moyens insuffisants",
  "ph.avisRenfort.4": "Bonne coordination sur place",
  "ph.avisRenfort.5": "Toutes les missions ont été faites",

  "ph.echangeAutorite.1": "Annoncez le déclenchement du plan",
  "ph.echangeAutorite.2": "Rappelez les consignes de sécurité",
  "ph.echangeAutorite.3": "Demandez d'éviter la zone sinistrée",
  "ph.echangeAutorite.4": "Démentez les fausses informations",

  "ph.echangePcf.1": "Information diffusée",
  "ph.echangePcf.2": "Diffusion en cours",
  "ph.echangePcf.3": "Besoin de précisions",
};

export const PH_AR: Record<string, string> = {
  "ph.choose": "اختيارات سريعة (نقرة تضيف، ونقرة ثانية تحذف)",

  "ph.horsControle.1": "وسائل المقياس غير كافية",
  "ph.horsControle.2": "الكارثة في توسع",
  "ph.horsControle.3": "الضحايا كثيرون",
  "ph.horsControle.4": "عدة مواقع متضررة في الوقت نفسه",
  "ph.horsControle.5": "تعذر وصول آلياتنا",
  "ph.horsControle.6": "طلبات التعزيز بقيت دون رد",

  "ph.demandePlan.1": "الوضع خارج عن سيطرة المقاييس المسخرة",
  "ph.demandePlan.2": "عدة أحياء متضررة",
  "ph.demandePlan.3": "الضحايا كثيرون",
  "ph.demandePlan.4": "منكوبون يجب إيواؤهم",
  "ph.demandePlan.5": "الحاجة إلى وسائل مقاييس أخرى",

  "ph.alertePco.1": "ضحايا في المكان",
  "ph.alertePco.2": "الوضع يتفاقم",
  "ph.alertePco.3": "خطر على الفريق",
  "ph.alertePco.4": "الحاجة إلى تعزيز",
  "ph.alertePco.5": "الطريق مسدود",
  "ph.alertePco.6": "العتاد غير كاف",

  "ph.renfortImpossible.1": "الوسائل مسخرة في مكان آخر",
  "ph.renfortImpossible.2": "عدد الأفراد غير كاف",
  "ph.renfortImpossible.3": "العتاد معطل",
  "ph.renfortImpossible.4": "مدة الوصول طويلة جدا",
  "ph.renfortImpossible.5": "مهمة خارج صلاحياتنا",

  "ph.declenchement.1": "الوضع خارج عن سيطرة الوسائل المسخرة",
  "ph.declenchement.2": "طلب من مركز القيادة الثابت",
  "ph.declenchement.3": "الضحايا كثيرون",
  "ph.declenchement.4": "الكارثة امتدت إلى عدة أحياء",
  "ph.declenchement.5": "تمرين مبرمج",

  "ph.refusDemande.1": "الوضع متحكم فيه بالوسائل المسخرة",
  "ph.refusDemande.2": "معلومات غير كافية: أكملوا الطلب",
  "ph.refusDemande.3": "طلب مكرر",
  "ph.refusDemande.4": "من اختصاص إقليم آخر",

  "ph.levee.1": "عودة الوضع إلى طبيعته",
  "ph.levee.2": "انتهاء عمليات الإسعاف",
  "ph.levee.3": "انتهاء مرحلة التعافي",
  "ph.levee.4": "التكفل بالمنكوبين",

  "ph.niveauSuperieur.1": "وسائل البلدية تجاوزها الوضع",
  "ph.niveauSuperieur.2": "الكارثة امتدت إلى عدة بلديات",
  "ph.niveauSuperieur.3": "الحاجة إلى وسائل الولاية",
  "ph.niveauSuperieur.4": "الضحايا كثيرون",

  "ph.retraitDesignation.1": "نقل",
  "ph.retraitDesignation.2": "إحالة على التقاعد",
  "ph.retraitDesignation.3": "غياب طويل",
  "ph.retraitDesignation.4": "تغيير المهام",
  "ph.retraitDesignation.5": "بطلب من المعني",

  "ph.refusCompte.1": "شخص غير معروف لدى المصلحة",
  "ph.refusCompte.2": "معلومات ناقصة",
  "ph.refusCompte.3": "الحساب موجود مسبقا",
  "ph.refusCompte.4": "شخص لا ينتمي إلى المقياس",

  "ph.compteRenduAgent.1": "وصلنا إلى المكان",
  "ph.compteRenduAgent.2": "المنطقة مؤمنة",
  "ph.compteRenduAgent.3": "تم التكفل بالضحايا",
  "ph.compteRenduAgent.4": "تم إيواء الأشخاص في مكان آمن",
  "ph.compteRenduAgent.5": "الوضع متحكم فيه",
  "ph.compteRenduAgent.6": "الحاجة إلى تعزيز",
  "ph.compteRenduAgent.7": "صعوبة الوصول",

  "ph.motifAlerte.1": "لم تتم معاينة أي كارثة في المكان",
  "ph.motifAlerte.2": "بلاغ مكرر",
  "ph.motifAlerte.3": "العنوان غير موجود",
  "ph.motifAlerte.4": "تم تصحيح نوع الكارثة",
  "ph.motifAlerte.5": "تم تصحيح الخطورة بعد التحقق",

  "ph.relanceFiches.1": "يرجى تسليم بطاقتكم قبل الأجل",
  "ph.relanceFiches.2": "بطاقتكم تحتاج إلى تصحيح",
  "ph.relanceFiches.3": "أكملوا وسائل مقياسكم",
  "ph.relanceFiches.4": "اللجنة ستجتمع قريبا",

  "ph.messageRenfort.1": "توجهوا إلى نقطة الالتقاء",
  "ph.messageRenfort.2": "ضحايا في المكان: أسرعوا",
  "ph.messageRenfort.3": "احرصوا على اكتفائكم الذاتي (ماء، وقود)",
  "ph.messageRenfort.4": "اتصلوا بمركز القيادة العملياتي عند الوصول",

  "ph.avisRenfort.1": "وصل التعزيز في الوقت",
  "ph.avisRenfort.2": "وصل التعزيز متأخرا",
  "ph.avisRenfort.3": "الوسائل غير كافية",
  "ph.avisRenfort.4": "تنسيق جيد في الميدان",
  "ph.avisRenfort.5": "أنجزت كل المهام",

  "ph.echangeAutorite.1": "أعلنوا تفعيل المخطط",
  "ph.echangeAutorite.2": "ذكّروا بتعليمات السلامة",
  "ph.echangeAutorite.3": "اطلبوا تجنب المنطقة المنكوبة",
  "ph.echangeAutorite.4": "كذّبوا الأخبار الكاذبة",

  "ph.echangePcf.1": "تم نشر المعلومة",
  "ph.echangePcf.2": "النشر جار",
  "ph.echangePcf.3": "الحاجة إلى توضيحات",
};
