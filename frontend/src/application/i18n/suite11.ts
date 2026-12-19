/**
 * Suite 11 : textes, en français et en arabe, des décisions du 19/12 sur la suite 10 et des points P2 choisis.
 * Chaque tâche ajoute ses textes ici, sous son numéro.
 */

export const S11_FR: Record<string, string> = {
  // Tâche 82 : zone proposée par les règles (rayons réglables, ThinkHazard pour toute la wilaya).
  "s11.zone.rayonAConfirmer": "Rayon proposé par l'application, à confirmer : {rayon} m",
  "s11.zone.niveauWilaya": "Niveau pour toute la zone de {division} (ThinkHazard ne donne pas de niveau plus précis).",
  "s11.zone.set.title": "Zone d'évacuation proposée par les règles",
  "s11.zone.set.lead": "Rayon de base du cercle, en mètres, quand le service d'IA ne répond pas. Le niveau du risque l'agrandit ou le réduit ; la zone ne dépasse jamais 20 km. Valeurs par défaut : choix de l'application.",
  "s11.zone.set.hint": "Choix de l'application ; par défaut : {defaut} m.",
  "s11.zone.set.C1": "Séisme ou risque géologique (C1)",
  "s11.zone.set.C2": "Inondation (C2)",
  "s11.zone.set.C3": "Risque climatique (C3)",
  "s11.zone.set.C4": "Feu de forêt (C4)",
  "s11.zone.set.C5": "Risque industriel ou énergétique (C5)",
  "s11.zone.set.C6": "Risque radiologique ou nucléaire (C6)",
  "s11.zone.set.C7": "Risque pour la santé humaine (C7)",
  "s11.zone.set.C8": "Risque pour la santé animale et végétale (C8)",
  "s11.zone.set.C9": "Pollution (C9)",
  "s11.zone.set.C10": "Grand rassemblement (C10)",
  "s11.zone.set.defaut": "Autre type",
};

export const S11_AR: Record<string, string> = {
  "s11.zone.rayonAConfirmer": "نصف قطر يقترحه التطبيق، يجب تأكيده: {rayon} م",
  "s11.zone.niveauWilaya": "المستوى لكل منطقة {division} (ThinkHazard لا يعطي مستوى أدق).",
  "s11.zone.set.title": "منطقة الإخلاء التي تقترحها القواعد",
  "s11.zone.set.lead": "نصف القطر الأساسي للدائرة، بالأمتار، عندما لا تجيب خدمة الذكاء الاصطناعي. مستوى الخطر يكبّره أو يصغّره؛ ولا تتجاوز المنطقة 20 كلم أبدا. القيم الافتراضية: اختيار التطبيق.",
  "s11.zone.set.hint": "اختيار التطبيق؛ القيمة الافتراضية: {defaut} م.",
  "s11.zone.set.C1": "زلزال أو خطر جيولوجي (C1)",
  "s11.zone.set.C2": "فيضان (C2)",
  "s11.zone.set.C3": "خطر مناخي (C3)",
  "s11.zone.set.C4": "حريق غابة (C4)",
  "s11.zone.set.C5": "خطر صناعي أو طاقوي (C5)",
  "s11.zone.set.C6": "خطر إشعاعي أو نووي (C6)",
  "s11.zone.set.C7": "خطر على صحة الإنسان (C7)",
  "s11.zone.set.C8": "خطر على صحة الحيوان والنبات (C8)",
  "s11.zone.set.C9": "تلوث (C9)",
  "s11.zone.set.C10": "تجمع كبير (C10)",
  "s11.zone.set.defaut": "نوع آخر",
};
