/**
 * 20/12 : bouton « Déclencher un plan » du P/APC et du wali (ou de leur représentant), sans demande du PCF.
 */

export const DPS_FR: Record<string, string> = {
  "dps.bouton": "Déclencher un plan",
  "dps.boutonAide": "Sans attendre une demande : vous choisissez le type, la gravité et le motif.",
  "dps.titre": "Déclencher un plan ORSEC ({niveau})",
  "dps.type": "Type de catastrophe",
  "dps.typeHint": "Aucun type n'est choisi d'avance. Un type grisé a déjà un plan en cours sur votre territoire.",
  "dps.dejaActif": "Un plan de ce type est déjà en cours sur votre territoire : un seul plan par type.",
  "dps.dejaActifCourt": "déjà en cours",
  "dps.motifHint": "Obligatoire : {n} caractères au moins.",
  "dps.manque.type": "Choisissez le type de catastrophe (étape Plan).",
  "dps.manque.motif": "Écrivez le motif du déclenchement, {n} caractères au moins (étape Plan).",
  "dps.prevenus.choisirType": "Choisissez d'abord le type de catastrophe : les modules mobilisés en dépendent.",
};

export const DPS_AR: Record<string, string> = {
  "dps.bouton": "تفعيل مخطط",
  "dps.boutonAide": "دون انتظار طلب: تختارون النوع والخطورة والسبب.",
  "dps.titre": "تفعيل مخطط ORSEC ({niveau})",
  "dps.type": "نوع الكارثة",
  "dps.typeHint": "لا يوجد نوع مختار مسبقًا. النوع الرمادي له مخطط جارٍ في إقليمكم.",
  "dps.dejaActif": "يوجد مخطط من هذا النوع جارٍ في إقليمكم: مخطط واحد لكل نوع.",
  "dps.dejaActifCourt": "جارٍ",
  "dps.motifHint": "إلزامي: {n} أحرف على الأقل.",
  "dps.manque.type": "اختاروا نوع الكارثة (مرحلة المخطط).",
  "dps.manque.motif": "اكتبوا سبب التفعيل، {n} أحرف على الأقل (مرحلة المخطط).",
  "dps.prevenus.choisirType": "اختاروا أولًا نوع الكارثة: المقاييس المجندة تتوقف عليه.",
};
