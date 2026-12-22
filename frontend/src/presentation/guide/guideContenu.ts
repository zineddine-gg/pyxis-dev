// Suite 12, tâche 96 : parties communes du guide d'utilisation de CADM, en français et en arabe. Les fiches sont dans
// comptesContenu.ts (autorités, SG, citoyen…) et modules/ (agent, PCO et PCF de chaque module).
// Chaque étape décrit un écran qui existe dans l'application (menus de pro/menu.ts, consignes des tests à l'écran
// tests-ecran/consignes_*.txt). Les captures sont dans public/captures-guide/ (pas public/guide/ : ce dossier cacherait la page /guide) ; une capture absente est remplacée à l'écran par
// un cadre « Capture à venir » (voir taches/SUITE12-96_CAPTURES.md pour les prendre).

import type { RoleCode } from "../../domain/auth";

export type Texte = { fr: string; ar: string };

export const tx = (fr: string, ar: string): Texte => ({ fr, ar });

export type Capture = { fichier: string; legende: Texte };

export type Etape = {
  titre: Texte;
  texte: Texte;
  /** Chemin à suivre dans l'application (menu, bouton). */
  ou?: Texte;
  capture?: Capture;
  /** Remarque utile (règle, sécurité, conseil). */
  aSavoir?: Texte;
};

/** Moment de la crise ; « wilaya » : ce qui change à l'échelle de la wilaya. */
export type MomentCompte = "avant" | "alerte" | "plan" | "apres" | "wilaya";
export type EtapeCompte = Etape & { moment: MomentCompte };

export type RoleGuide = {
  id: string;
  /** Rôles de l'application concernés : l'accueil de chaque espace ouvre le guide sur ce rôle. */
  roles: RoleCode[];
  nom: Texte;
  court: Texte;
  mission: Texte;
  /** Espace et page de connexion. */
  connexion: Texte;
  /** Compte de démonstration (affiché seulement en mode démo). */
  demo?: string[];
  etapes: EtapeCompte[];
  /** Ce que ce compte ne fait pas. */
  limites: Texte[];
};

// ---------------------------------------------------------------------------------------------------------------
// Présentation
// ---------------------------------------------------------------------------------------------------------------

export const INTRO = {
  titre: tx("Guide d'utilisation de CADM", "دليل استعمال CADM"),
  sousTitre: tx(
    "Gestion des catastrophes selon le dispositif ORSEC, du signalement du citoyen à la levée du plan.",
    "تسيير الكوارث وفق جهاز ORSEC، من بلاغ المواطن إلى رفع المخطط.",
  ),
  presentation: tx(
    "CADM (Central Algerian Disaster Management) relie, sur une même plateforme, les citoyens, les secours sur le terrain, les directeurs des 13 modules ORSEC et les autorités (président de l'APC, wali, ministre). Chaque personne a un compte avec un rôle et ne voit que les écrans de ce rôle. Ce guide explique, rôle par rôle, à quoi sert chaque écran et comment s'en servir.",
    "يربط CADM على منصة واحدة بين المواطنين، وفرق الإغاثة في الميدان، ومديري المقاييس الثلاثة عشر لمخطط ORSEC، والسلطات (رئيس المجلس الشعبي البلدي، الوالي، الوزير). لكل شخص حساب بدور محدد، ولا يرى إلا شاشات هذا الدور. يشرح هذا الدليل، دورا بدور، فائدة كل شاشة وطريقة استعمالها.",
  ),
};

export const PRINCIPES: { titre: Texte; texte: Texte }[] = [
  {
    titre: tx("Un humain décide toujours", "الإنسان هو من يقرر دائما"),
    texte: tx(
      "L'IA décrit, propose et explique. Elle ne confirme, ne déclenche et n'évacue rien : chaque décision attend le clic de la personne responsable.",
      "الذكاء الاصطناعي يصف ويقترح ويشرح. لا يؤكد ولا يفعّل ولا يُخلي شيئا: كل قرار ينتظر نقرة الشخص المسؤول.",
    ),
  },
  {
    titre: tx("Tout reste sur place", "كل شيء يبقى محليا"),
    texte: tx(
      "Le serveur et l'IA tournent sur une machine de la wilaya ou de l'université, sans service étranger. Les données des citoyens ne sortent pas.",
      "الخادم والذكاء الاصطناعي يعملان على جهاز تابع للولاية أو للجامعة، دون أي خدمة أجنبية. بيانات المواطنين لا تخرج.",
    ),
  },
  {
    titre: tx("Marche sans réseau", "يعمل دون شبكة"),
    texte: tx(
      "Les écrans déjà ouverts restent lisibles. Les signalements et les actions de suivi partent seuls au retour du réseau. Les décisions sur le plan, elles, se prennent en ligne.",
      "الشاشات المفتوحة سابقا تبقى مقروءة. البلاغات وإجراءات المتابعة تُرسل وحدها عند عودة الشبكة. أما قرارات المخطط فتُتخذ عبر الشبكة.",
    ),
  },
  {
    titre: tx("En français et en arabe", "بالعربية والفرنسية"),
    texte: tx(
      "Chaque écran existe dans les deux langues, de gauche à droite et de droite à gauche. Les précisions peuvent être dictées au micro.",
      "كل شاشة متوفرة باللغتين، من اليسار إلى اليمين ومن اليمين إلى اليسار. يمكن إملاء التوضيحات عبر الميكروفون.",
    ),
  },
];

/** La chaîne d'alerte ORSEC telle que CADM la suit. */
export const CHAINE: { qui: Texte; fait: Texte }[] = [
  { qui: tx("Citoyen", "المواطن"), fait: tx("signale le danger avec une photo et sa position", "يبلّغ عن الخطر بصورة وموقعه") },
  { qui: tx("PCO de la Protection civile", "PCO الحماية المدنية"), fait: tx("vérifie, confirme et lance l'intervention", "يتحقق ويؤكد ويطلق التدخل") },
  { qui: tx("PCF du module", "PCF المقياس"), fait: tx("envoie les renforts et fait remonter ce qui dépasse le terrain", "يرسل التعزيزات ويرفع ما يتجاوز قدرات الميدان") },
  { qui: tx("Président de l'APC", "رئيس المجلس الشعبي البلدي"), fait: tx("déclenche le plan ORSEC communal et décide les évacuations", "يفعّل مخطط ORSEC البلدي ويقرر الإخلاء") },
  { qui: tx("Wali", "الوالي"), fait: tx("suit les communes, déclenche le plan de wilaya", "يتابع البلديات ويفعّل مخطط الولاية") },
  { qui: tx("Ministre", "الوزير"), fait: tx("suit les plans de wilaya au niveau national", "يتابع مخططات الولايات على المستوى الوطني") },
];

export const CONNEXION = {
  titre: tx("Se connecter", "الدخول إلى التطبيق"),
  etapes: [
    tx(
      "Ouvrez l'adresse de CADM donnée par l'administrateur, dans un navigateur (ordinateur ou téléphone).",
      "افتحوا عنوان CADM الذي يقدمه مسؤول النظام، في متصفح (حاسوب أو هاتف).",
    ),
    tx(
      "Citoyen : « Se connecter », ou « Créer un compte » la première fois. Responsables de crise : « Accéder au PC de crise ». Administrateur : « Accès administration ».",
      "المواطن: « تسجيل الدخول »، أو « إنشاء حساب » في المرة الأولى. مسؤولو الأزمة: « الدخول إلى مركز الأزمة ». مسؤول النظام: « دخول الإدارة ».",
    ),
    tx(
      "Saisissez votre adresse e-mail et votre mot de passe. Chaque compte arrive dans son espace : il n'y a rien à choisir.",
      "أدخلوا بريدكم الإلكتروني وكلمة السر. كل حساب يصل إلى فضائه مباشرة: لا شيء للاختيار.",
    ),
    tx(
      "Les comptes des responsables sont créés par l'administrateur de la wilaya, qui donne le mot de passe de départ.",
      "حسابات المسؤولين يُنشئها مسؤول النظام على مستوى الولاية، وهو من يقدم كلمة السر الأولى.",
    ),
  ],
  capture: { fichier: "/captures-guide/comptes/connexion.webp", legende: tx("Page de connexion", "صفحة الدخول") },
};

// ---------------------------------------------------------------------------------------------------------------
// L'IA dans CADM
// ---------------------------------------------------------------------------------------------------------------

export const IA = {
  titre: tx("Ce que fait l'IA, et ce qu'elle ne fait pas", "ما يفعله الذكاء الاصطناعي، وما لا يفعله"),
  lead: tx(
    "Les modèles d'IA tournent sur le serveur local, sans service externe. Ils aident à aller plus vite ; la décision reste à la personne responsable, et l'application marche aussi IA éteinte.",
    "تعمل نماذج الذكاء الاصطناعي على الخادم المحلي، دون خدمة خارجية. تساعد على الإسراع؛ ويبقى القرار للشخص المسؤول، ويعمل التطبيق أيضا والذكاء الاصطناعي متوقف.",
  ),
  points: [
    { qui: tx("PCO", "PCO"), quoi: tx("Décrit la photo d'un signalement et repère un écart avec le type déclaré.", "يصف صورة البلاغ ويرصد الاختلاف مع النوع المصرح به.") },
    { qui: tx("PCO", "PCO"), quoi: tx("Propose les renforts des autres modules pour une intervention.", "يقترح تعزيزات المقاييس الأخرى لتدخل ما.") },
    { qui: tx("Autorité", "السلطة"), quoi: tx("Propose la zone d'évacuation au déclenchement du plan.", "يقترح منطقة الإخلاء عند تفعيل المخطط.") },
    { qui: tx("Autorité, PCF", "السلطة، PCF"), quoi: tx("Repère les anomalies et répond « Est-ce que j'oublie quelque chose ? ».", "يرصد الاختلالات ويجيب عن « هل أنسى شيئا؟ ».") },
    { qui: tx("PCF", "PCF"), quoi: tx("Signale une anomalie dans les évacuations ; propose le brouillon du compte rendu.", "ينبّه إلى اختلال في عمليات الإخلاء؛ ويقترح مسودة التقرير.") },
    { qui: tx("Tous", "الجميع"), quoi: tx("Répond sur la loi 24-04 et le décret 19-59 en citant l'extrait exact, qui fait foi.", "يجيب حول القانون 24-04 والمرسوم 19-59 مع ذكر المقطع الحرفي، وهو المرجع.") },
    { qui: tx("Pilote d'exercice", "مشرف التمرين"), quoi: tx("Prépare le scénario d'un exercice, relu et validé avant le départ.", "يحضّر سيناريو التمرين، ويُراجع ويُصادق عليه قبل الانطلاق.") },
  ],
  jamais: tx(
    "Jamais : confirmer ou rejeter un signalement, déclencher ou lever un plan, décider une évacuation, juger une photo « vraie » ou « fausse », reconnaître un visage ou une plaque.",
    "أبدا: تأكيد بلاغ أو رفضه، تفعيل مخطط أو رفعه، تقرير إخلاء، الحكم على صورة بأنها « حقيقية » أو « مزيفة »، التعرف على وجه أو لوحة ترقيم.",
  ),
};

// ---------------------------------------------------------------------------------------------------------------
// Pour tous les comptes
// ---------------------------------------------------------------------------------------------------------------

export const COMMUN: { titre: Texte; texte: Texte }[] = [
  {
    titre: tx("Changer de langue", "تغيير اللغة"),
    texte: tx("Le bouton « Langue » en haut de chaque écran passe toute l'application en arabe ou en français.", "زر « اللغة » أعلى كل شاشة يحوّل التطبيق كاملا إلى العربية أو الفرنسية."),
  },
  {
    titre: tx("Dicter au micro", "الإملاء عبر الميكروفون"),
    texte: tx("Les précisions (motifs, messages, questions) peuvent être dictées en français, en arabe, en anglais ou en kabyle. « Auto » reconnaît seul les trois premières ; pour le kabyle, touchez « Kab » à côté du micro.", "يمكن إملاء التوضيحات (الأسباب، الرسائل، الأسئلة) بالعربية أو الفرنسية أو الإنجليزية أو القبائلية. يتعرّف « Auto » وحده على الثلاث الأولى؛ وللقبائلية المسوا « Kab » بجانب الميكروفون."),
  },
  {
    titre: tx("Notifications", "الإشعارات"),
    texte: tx("La cloche en haut de l'écran garde chaque message reçu ; un clic ouvre l'écran concerné.", "يحتفظ الجرس أعلى الشاشة بكل رسالة واردة؛ ونقرة تفتح الشاشة المعنية."),
  },
  {
    titre: tx("Sans réseau", "دون شبكة"),
    texte: tx(
      "Un bandeau « Hors ligne » donne l'heure des données et les envois en attente. Les décisions qui engagent la population (déclencher, lever, évacuer) attendent le réseau : en urgence, prévenez par téléphone.",
      "يبين شريط « دون اتصال » وقت البيانات والإرسالات المنتظرة. القرارات التي تخص السكان (التفعيل، الرفع، الإخلاء) تنتظر الشبكة: في حالة الاستعجال، أبلغوا بالهاتف.",
    ),
  },
  {
    titre: tx("Installer l'application", "تثبيت التطبيق"),
    texte: tx(
      "Sur un téléphone, CADM s'installe comme une application depuis le navigateur (bouton « Installer » sur Android, « Partager › Sur l'écran d'accueil » sur iPhone).",
      "على الهاتف، يُثبَّت CADM كتطبيق من المتصفح (زر « تثبيت » على أندرويد، « مشاركة › على الشاشة الرئيسية » على آيفون).",
    ),
  },
  {
    titre: tx("Exercices", "التمارين"),
    texte: tx(
      "Tout ce qui vient d'un exercice porte la mention « [EXERCICE] ». Un vrai signalement reçu pendant un exercice n'est jamais marqué ainsi.",
      "كل ما يصدر عن تمرين يحمل عبارة « [تمرين] ». والبلاغ الحقيقي الوارد أثناء تمرين لا يحمل هذه العلامة أبدا.",
    ),
  },
  {
    titre: tx("Mes numéros et mes données", "أرقامي وبياناتي"),
    texte: tx("Chacun tient à jour ses deux numéros joignables et voit tout ce que CADM garde sur lui.", "يحيّن كل شخص رقمي هاتفه ويرى كل ما يحتفظ به CADM عنه."),
  },
];

// ---------------------------------------------------------------------------------------------------------------
// Parcours de démonstration : un incident de bout en bout
// ---------------------------------------------------------------------------------------------------------------

export const PARCOURS = {
  titre: tx("Parcours de démonstration : un feu de forêt à El Kseur", "مسار العرض: حريق غابة في القصر"),
  lead: tx(
    "Un déroulé complet à jouer devant la Protection civile et les autorités, un compte par onglet. Comptez 30 à 40 minutes.",
    "مسار كامل يُعرض أمام الحماية المدنية والسلطات، حساب في كل تبويب. احسبوا من 30 إلى 40 دقيقة.",
  ),
  etapes: [
    { qui: "citoyen", texte: tx("Le citoyen signale un feu avec une photo et sa position.", "يبلّغ المواطن عن حريق بصورة وموقعه.") },
    { qui: "pco", texte: tx("Le PCO de la Protection civile lit l'analyse de la photo, corrige le type si besoin et confirme avec la gravité.", "يقرأ PCO الحماية المدنية تحليل الصورة، ويصحح النوع إن لزم ويؤكد مع الخطورة.") },
    { qui: "pco", texte: tx("Il lance l'intervention, affecte un agent et valide les renforts proposés.", "يطلق التدخل، ويعيّن عونا ويصادق على التعزيزات المقترحة.") },
    { qui: "agent", texte: tx("L'agent voit sa tâche, se met en route et rend compte.", "يرى العون مهمته، وينطلق ويقدم تقريره.") },
    { qui: "pcf", texte: tx("Le PCF de la Protection civile transmet la demande, puis le PCF du module demandé envoie ses agents.", "يرسل PCF الحماية المدنية الطلب، ثم يرسل PCF المقياس المطلوب أعوانه.") },
    { qui: "pco", texte: tx("Le feu s'étend : le PCO déclare « hors de contrôle ».", "يتسع الحريق: يصرّح PCO بأنه « خارج السيطرة ».") },
    { qui: "pcf", texte: tx("Le PCF de la Protection civile demande le plan ORSEC au président de l'APC.", "يطلب PCF الحماية المدنية مخطط ORSEC من رئيس المجلس الشعبي البلدي.") },
    { qui: "apc", texte: tx("Le président accepte : gravité, zone d'évacuation proposée, modules prévenus d'office. Le plan est déclenché.", "يقبل الرئيس: الخطورة، منطقة الإخلاء المقترحة، المقاييس المبلَّغة تلقائيا. يُفعَّل المخطط.") },
    { qui: "citoyen", texte: tx("Les citoyens de la commune reçoivent l'alerte et les consignes.", "يتلقى مواطنو البلدية الإنذار والتعليمات.") },
    { qui: "apc", texte: tx("Le président suit la carte, demande « Est-ce que j'oublie quelque chose ? » et décide l'évacuation s'il le faut.", "يتابع الرئيس الخريطة، ويسأل « هل أنسى شيئا؟ » ويقرر الإخلاء عند الضرورة.") },
    { qui: "pco", texte: tx("Le PCO de la Protection civile envoie le point de situation ; son PCF et l'autorité suivent le bilan.", "يرسل PCO الحماية المدنية تقرير الوضع؛ ويتابع PCF والسلطة الحصيلة.") },
    { qui: "apc", texte: tx("Relèvement, comptes rendus remis, levée du plan et rapport de levée.", "التعافي، تسليم التقارير، رفع المخطط وتقرير الرفع.") },
  ],
};

// ---------------------------------------------------------------------------------------------------------------
// Glossaire
// ---------------------------------------------------------------------------------------------------------------

export const GLOSSAIRE: { mot: Texte; sens: Texte }[] = [
  { mot: tx("ORSEC", "ORSEC"), sens: tx("Organisation des secours : le plan qui dit qui fait quoi en cas de catastrophe (loi 24-04, décret 19-59).", "تنظيم الإسعافات: المخطط الذي يحدد من يفعل ماذا عند وقوع كارثة (القانون 24-04، المرسوم 19-59).") },
  { mot: tx("Module", "المقياس"), sens: tx("Un des 13 services du plan : secours, sécurité, santé, communication, solidarité, énergie, hébergement, travaux publics, eau potable, matériels, télécommunications, transport, expertises.", "إحدى المصالح الثلاث عشرة للمخطط: الإسعاف، الأمن، الصحة، الاتصال، التضامن، الطاقة، الإيواء، الأشغال العمومية، الماء الشروب، العتاد، المواصلات السلكية واللاسلكية، النقل، الخبرة.") },
  { mot: tx("PCO", "PCO"), sens: tx("Poste de commandement opérationnel : celui qui commande le module sur le terrain.", "مركز القيادة العملياتية: من يقود المقياس في الميدان.") },
  { mot: tx("PCF", "PCF"), sens: tx("Poste de commandement fixe : le directeur du module.", "مركز القيادة الثابت: مدير المقياس.") },
  { mot: tx("P/APC", "رئيس م.ش.ب"), sens: tx("Président de l'assemblée populaire communale, autorité du plan communal.", "رئيس المجلس الشعبي البلدي، سلطة المخطط البلدي.") },
  { mot: tx("C1 à C10", "C1 إلى C10"), sens: tx("Types de catastrophe : séisme (C1), inondation (C2), climat (C3), feu de forêt (C4), industriel (C5), radiologique (C6), santé humaine (C7), santé animale et végétale (C8), pollution (C9), grand rassemblement (C10).", "أنواع الكوارث: زلزال (C1)، فيضان (C2)، مناخي (C3)، حريق غابة (C4)، صناعي (C5)، إشعاعي (C6)، صحة الإنسان (C7)، صحة الحيوان والنبات (C8)، تلوث (C9)، تجمع كبير (C10).") },
  { mot: tx("Gravité", "الخطورة"), sens: tx("Niveau choisi par le PCO à la confirmation, puis par l'autorité au déclenchement.", "مستوى يختاره PCO عند التأكيد، ثم السلطة عند التفعيل.") },
  { mot: tx("Relèvement", "التعافي"), sens: tx("Phase qui suit l'urgence : rétablir les services et revenir à la vie normale.", "المرحلة التي تلي الاستعجال: إعادة الخدمات والعودة إلى الحياة العادية.") },
  { mot: tx("Point de situation", "تقرير الوضع"), sens: tx("Message court d'un module à l'autorité : ce qui est fait, ce qui manque.", "رسالة قصيرة من مقياس إلى السلطة: ما أنجز، وما ينقص.") },
  { mot: tx("Levée", "الرفع"), sens: tx("Fin du plan, décidée par l'autorité, avec un rapport.", "نهاية المخطط، بقرار من السلطة، مع تقرير.") },
];
