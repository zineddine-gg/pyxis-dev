// Suite 11, tâche 89b : noms officiels des 13 modules ORSEC et leur nom arabe officiel, tels que le serveur les
// enregistre (backend/app/seed.py). Le serveur n'envoie pas toujours le nom arabe avec le module (profil, comptes
// rendus…) : en arabe, l'écran le retrouve ici. Ce n'est pas une traduction : le nom arabe est celui du référentiel.
// Un module renommé par l'administrateur garde son nom tel quel.

export const MODULES_ORSEC_AR: Record<string, string> = {
  "Secours, sauvetage et évacuation": "الإسعاف والإنقاذ والإخلاء",
  "Sécurité et ordre public": "الأمن والنظام العام",
  "Prise en charge médicale et psychologique des sinistrés et hygiène des lieux": "التكفل الطبي والنفسي بالمنكوبين ونظافة الأماكن",
  "Communication et information": "الاتصال والإعلام",
  "Solidarité, activités humanitaires et ravitaillement": "التضامن والنشاطات الإنسانية والتموين",
  "Énergie": "الطاقة",
  "Hébergement provisoire": "الإيواء المؤقت",
  "Travaux publics": "الأشغال العمومية",
  "Alimentation en eau potable": "التزويد بالماء الشروب",
  "Matériels et équipements divers": "العتاد والتجهيزات المختلفة",
  "Liaisons et télécommunications": "المواصلات السلكية واللاسلكية",
  "Transport": "النقل",
  "Expertises, évaluation et bilan": "الخبرة والتقييم والحصيلة",
};
