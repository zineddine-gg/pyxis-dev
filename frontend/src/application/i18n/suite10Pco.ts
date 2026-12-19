/**
 * Suite 10, tâche 75 (revue IHM, P1 des écrans de crise : PCO, PCF, agent, autorité) : textes en français et en arabe.
 * Lu après les autres dictionnaires.
 */

export const S10P_FR: Record<string, string> = {
  // Alertes du PCO (décisions 4 et 7)
  "s10p.detail": "Détail",
  "s10p.confirmerTitre": "Confirmer l'alerte {ref}",
  "s10p.rejeterTitre": "Rejeter l'alerte {ref}",
  "s10p.rejeterAide": "Choisissez un motif dans la liste, ou écrivez-le (5 caractères au moins).",
  "s10p.graviteAide": "Obligatoire : rien n'est choisi à l'avance.",
  "s10p.choisirGravite": "Choisissez la gravité",
  "s10p.choisirMotif": "Choisissez le motif.",
  "s10p.motifFacultatif": "Motif (facultatif)",
  "s10p.ia.graviteDabord": "Choisissez d'abord la gravité.",
  // Évacuation décidée : accuser réception depuis le bandeau
  "s10p.accuser": "Accuser réception",
  "s10p.reessayer": "Réessayer",
  // P2 du lot B
  "p2.retirerMoyen": "Retirer {moyen}",
  "p2.desCompteur": "{n}/{total} désignés",
};

export const S10P_AR: Record<string, string> = {
  "s10p.detail": "التفاصيل",
  "s10p.confirmerTitre": "تأكيد الإنذار {ref}",
  "s10p.rejeterTitre": "رفض الإنذار {ref}",
  "s10p.rejeterAide": "اختاروا سببا من القائمة، أو اكتبوه (5 أحرف على الأقل).",
  "s10p.graviteAide": "إلزامي: لا شيء مختار مسبقا.",
  "s10p.choisirGravite": "اختاروا الخطورة",
  "s10p.choisirMotif": "اختاروا السبب.",
  "s10p.motifFacultatif": "السبب (اختياري)",
  "s10p.ia.graviteDabord": "اختاروا الخطورة أولا.",
  "s10p.accuser": "تأكيد الاستلام",
  "s10p.reessayer": "إعادة المحاولة",
  "p2.retirerMoyen": "إزالة {moyen}",
  "p2.desCompteur": "{n}/{total} معيَّنين",
};
