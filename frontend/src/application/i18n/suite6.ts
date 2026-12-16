// Suite 6 : textes de l'assistant qui lit les données de l'application, en français et en arabe.
// Tâche 39 : écran de l'assistant (source, choix, fiches, tableaux, questions proposées, dictée).
// Tâche 38 : paragraphe de la notice « Confidentialité » (loi 18-07) sur l'historique de l'assistant.

export const S6_FR: Record<string, string> = {
  "s6.source.base": "Données de l'application",
  "s6.source.documents": "Réponse tirée des documents officiels",
  "s6.source.conseil": "Conseil de l'IA, à vérifier",
  "s6.exercice": "EXERCICE",
  "s6.reafficher": "Afficher à nouveau",
  "s6.reafficher.erreur": "Impossible de relire les données pour l'instant.",
  "s6.numeroMasque": "[numéro masqué]",
  "s6.choix.ferme": "Choix fait : la conversation a continué.",
  "s6.tableau.total": "{n} au total",
  "s6.tableau.premiers": "Les {k} premiers sur {n}.",
  "s6.suggestions.titre": "Vous pouvez demander :",
  "s6.suggestions.plan": "Un plan ORSEC est déclenché. Vous pouvez demander :",
  "s6.suggestions.exercice": "EXERCICE en cours. Vous pouvez demander :",
  "s6.dictee": "Dicter",
  "s6.dictee.arreter": "Arrêter",
  "s6.dictee.transcription": "Je transcris…",
  "s6.dictee.ecoute": "En écoute… touchez « Arrêter » quand vous avez fini.",
  "s6.dictee.refus": "Le micro n'est pas accessible : vérifiez l'autorisation du navigateur.",
  "s6.dictee.horsLigne": "Pas de réseau : l'assistant et la dictée ont besoin de la connexion au serveur.",
  "s6.notice.t": "Assistant",
  "s6.notice":
    "L'assistant répond avec les données que votre compte peut déjà voir à l'écran. Les questions et les réponses sont gardées dans votre historique, que vous seul voyez et pouvez effacer ; les numéros de téléphone n'y sont jamais gardés. « Afficher à nouveau » relit les données avec les droits actuels de votre compte. Aucun nom ni numéro n'est envoyé au modèle d'IA, qui est installé sur les serveurs de l'application.",
};

export const S6_AR: Record<string, string> = {
  "s6.source.base": "بيانات التطبيق",
  "s6.source.documents": "إجابة مأخوذة من الوثائق الرسمية",
  "s6.source.conseil": "نصيحة الذكاء الاصطناعي، يجب التحقق منها",
  "s6.exercice": "تمرين",
  "s6.reafficher": "عرض من جديد",
  "s6.reafficher.erreur": "تعذّرت إعادة قراءة البيانات حاليًا.",
  "s6.numeroMasque": "[رقم مخفي]",
  "s6.choix.ferme": "تم الاختيار: تواصلت المحادثة.",
  "s6.tableau.total": "المجموع {n}",
  "s6.tableau.premiers": "أول {k} من {n}.",
  "s6.suggestions.titre": "يمكنك أن تسأل:",
  "s6.suggestions.plan": "مخطط تنظيم النجدة مفعّل. يمكنك أن تسأل:",
  "s6.suggestions.exercice": "تمرين جارٍ. يمكنك أن تسأل:",
  "s6.dictee": "إملاء",
  "s6.dictee.arreter": "إيقاف",
  "s6.dictee.transcription": "جارٍ التحويل إلى نص…",
  "s6.dictee.ecoute": "أستمع… المس « إيقاف » عند الانتهاء.",
  "s6.dictee.refus": "الميكروفون غير متاح: تحقق من إذن المتصفح.",
  "s6.dictee.horsLigne": "لا توجد شبكة: يحتاج المساعد والإملاء إلى الاتصال بالخادم.",
  "s6.notice.t": "المساعد",
  "s6.notice":
    "يجيب المساعد بالمعطيات التي يمكن لحسابك رؤيتها على الشاشة من قبل. تُحفظ الأسئلة والأجوبة في سجلك، الذي تراه وحدك ويمكنك مسحه؛ ولا تُحفظ فيه أرقام الهاتف أبدًا. يعيد زر « عرض من جديد » قراءة المعطيات بالصلاحيات الحالية لحسابك. لا يُرسل أي اسم ولا رقم إلى نموذج الذكاء الاصطناعي، المثبت على خوادم التطبيق.",
};
