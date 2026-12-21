// Suite 12, tâche 96 : contenu du guide d'utilisation de CADM, rôle par rôle, en français et en arabe.
// Chaque étape décrit un écran qui existe dans l'application (menus de pro/menu.ts, consignes des tests à l'écran
// tests-ecran/consignes_*.txt). Les captures sont dans public/captures-guide/ (pas public/guide/ : ce dossier cacherait la page /guide) ; une capture absente est remplacée à l'écran par
// un cadre « Capture à venir » (voir taches/SUITE12-96_CAPTURES.md pour les prendre).

import type { RoleCode } from "../../domain/auth";

export type Texte = { fr: string; ar: string };

const tx = (fr: string, ar: string): Texte => ({ fr, ar });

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

export type RoleGuide = {
  id: string;
  /** Rôles de l'application concernés : l'accueil de chaque espace ouvre le guide sur ce rôle. */
  roles: RoleCode[];
  icone: string;
  nom: Texte;
  court: Texte;
  mission: Texte;
  /** Espace et page de connexion. */
  connexion: Texte;
  /** Compte de démonstration (affiché seulement en mode démo). */
  demo?: string[];
  etapes: Etape[];
};

const cap = (fichier: string, fr: string, ar: string): Capture => ({ fichier: `/captures-guide/${fichier}.png`, legende: tx(fr, ar) });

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
    "يربط CADM على منصة واحدة بين المواطنين، وفرق الإغاثة في الميدان، ومديري الوحدات الثلاث عشرة لمخطط ORSEC، والسلطات (رئيس المجلس الشعبي البلدي، الوالي، الوزير). لكل شخص حساب بدور محدد، ولا يرى إلا شاشات هذا الدور. يشرح هذا الدليل، دورا بدور، فائدة كل شاشة وطريقة استعمالها.",
  ),
};

export const PRINCIPES: { icone: string; titre: Texte; texte: Texte }[] = [
  {
    icone: "👤",
    titre: tx("Un humain décide toujours", "الإنسان هو من يقرر دائما"),
    texte: tx(
      "L'IA décrit, propose et explique. Elle ne confirme, ne déclenche et n'évacue rien : chaque décision attend le clic de la personne responsable.",
      "الذكاء الاصطناعي يصف ويقترح ويشرح. لا يؤكد ولا يفعّل ولا يُخلي شيئا: كل قرار ينتظر نقرة الشخص المسؤول.",
    ),
  },
  {
    icone: "🏛️",
    titre: tx("Tout reste sur place", "كل شيء يبقى محليا"),
    texte: tx(
      "Le serveur et l'IA tournent sur une machine de la wilaya ou de l'université, sans service étranger. Les données des citoyens ne sortent pas.",
      "الخادم والذكاء الاصطناعي يعملان على جهاز تابع للولاية أو للجامعة، دون أي خدمة أجنبية. بيانات المواطنين لا تخرج.",
    ),
  },
  {
    icone: "📶",
    titre: tx("Marche sans réseau", "يعمل دون شبكة"),
    texte: tx(
      "Les écrans déjà ouverts restent lisibles. Les signalements et les actions de suivi partent seuls au retour du réseau. Les décisions sur le plan, elles, se prennent en ligne.",
      "الشاشات المفتوحة سابقا تبقى مقروءة. البلاغات وإجراءات المتابعة تُرسل وحدها عند عودة الشبكة. أما قرارات المخطط فتُتخذ عبر الشبكة.",
    ),
  },
  {
    icone: "🗣️",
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
  { qui: tx("PCF du module", "PCF الوحدة"), fait: tx("envoie les renforts et fait remonter ce qui dépasse le terrain", "يرسل التعزيزات ويرفع ما يتجاوز قدرات الميدان") },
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
  capture: cap("connexion", "Page de connexion", "صفحة الدخول"),
};

// ---------------------------------------------------------------------------------------------------------------
// Les rôles
// ---------------------------------------------------------------------------------------------------------------

export const ROLES: RoleGuide[] = [
  {
    id: "citoyen",
    roles: ["citoyen"],
    icone: "🧑",
    nom: tx("Citoyen", "المواطن"),
    court: tx("Signaler, être alerté, se protéger", "التبليغ، تلقي الإنذار، الحماية"),
    mission: tx(
      "Le citoyen est le premier témoin. Il signale un danger en quelques gestes, reçoit les alertes et les consignes quand un plan est déclenché dans sa commune, et trouve les abris et les numéros d'urgence.",
      "المواطن هو الشاهد الأول. يبلّغ عن الخطر في خطوات قليلة، ويتلقى الإنذارات والتعليمات عند تفعيل مخطط في بلديته، ويجد المآوي وأرقام الطوارئ.",
    ),
    connexion: tx("Espace citoyen · page « Se connecter »", "فضاء المواطن · صفحة « تسجيل الدخول »"),
    demo: ["citoyen.elkseur@cadm.dz", "citoyen.bejaia@cadm.dz"],
    etapes: [
      {
        titre: tx("Créer son compte", "إنشاء الحساب"),
        texte: tx(
          "Nom, adresse e-mail, numéro de téléphone (10 chiffres), commune et mot de passe. La commune sert à recevoir les alertes de chez soi ; le téléphone permet aux secours de rappeler. Lisez la notice de confidentialité et cochez les cases demandées.",
          "الاسم، البريد الإلكتروني، رقم الهاتف (10 أرقام)، البلدية وكلمة السر. تفيد البلدية في تلقي إنذارات مكان السكن، ويسمح الهاتف لفرق الإغاثة بإعادة الاتصال. اقرؤوا إشعار السرية وأشّروا على الخانات المطلوبة.",
        ),
        ou: tx("Accueil › Se connecter › Créer un compte", "الصفحة الرئيسية › تسجيل الدخول › إنشاء حساب"),
        capture: cap("citoyen-1-inscription", "Formulaire d'inscription du citoyen", "استمارة تسجيل المواطن"),
      },
      {
        titre: tx("Signaler un incident", "التبليغ عن حادث"),
        texte: tx(
          "Touchez le bouton rouge « Signaler ». Choisissez la catégorie, la commune (ou « Utiliser ma position »), décrivez ce que vous voyez, indiquez le nombre de personnes concernées et ajoutez une photo. Le signalement part directement aux secours prévus pour ce type de catastrophe dans la commune.",
          "اضغطوا على الزر الأحمر « إبلاغ ». اختاروا الفئة، والبلدية (أو « استخدام موقعي »)، وصِفوا ما ترونه، وحدّدوا عدد الأشخاص المعنيين، وأضيفوا صورة. يصل البلاغ مباشرة إلى فرق الإغاثة المختصة بهذا النوع من الكوارث في البلدية.",
        ),
        ou: tx("Bouton rouge « Signaler »", "الزر الأحمر « إبلاغ »"),
        capture: cap("citoyen-2-signaler", "Formulaire de signalement, avec la position sur la carte", "استمارة التبليغ مع الموقع على الخريطة"),
        aSavoir: tx(
          "Photo en JPEG, PNG ou WebP, 5 Mo au plus. Sans réseau, le signalement est gardé sur le téléphone et part seul au retour du réseau, avec l'heure réelle.",
          "الصورة بصيغة JPEG أو PNG أو WebP، بحجم 5 ميغابايت على الأكثر. دون شبكة، يُحفظ البلاغ في الهاتف ويُرسل وحده عند عودة الشبكة، مع الوقت الحقيقي.",
        ),
      },
      {
        titre: tx("Suivre ses signalements", "متابعة البلاغات"),
        texte: tx(
          "« Mes signalements » montre chaque envoi et son état : non vérifié, confirmé, rejeté ou en intervention. C'est la Protection civile qui confirme ou rejette ; la photo peut être analysée par une IA sur nos serveurs pour l'aider.",
          "تعرض « بلاغاتي » كل إرسال وحالته: غير متحقق منه، مؤكد، مرفوض أو قيد التدخل. الحماية المدنية هي من تؤكد أو ترفض؛ ويمكن أن يحلل ذكاء اصطناعي على خوادمنا الصورة لمساعدتها.",
        ),
        ou: tx("Menu › Mes signalements", "القائمة › بلاغاتي"),
        capture: cap("citoyen-3-mes-signalements", "Un signalement et son état", "بلاغ وحالته"),
      },
      {
        titre: tx("Recevoir les alertes et les consignes", "تلقي الإنذارات والتعليمات"),
        texte: tx(
          "Quand un plan ORSEC est déclenché ou qu'une commune est mise en alerte, le citoyen de cette commune reçoit l'alerte à l'écran (sirène), avec les consignes du type de catastrophe. Si le serveur SMS de la wilaya est en place, il la reçoit aussi par SMS.",
          "عند تفعيل مخطط ORSEC أو وضع البلدية في حالة إنذار، يتلقى مواطن هذه البلدية الإنذار على الشاشة (صفارة)، مع تعليمات نوع الكارثة. وإذا كان خادم الرسائل القصيرة للولاية مشغلا، يتلقاه أيضا برسالة قصيرة.",
        ),
        ou: tx("Menu › Alertes", "القائمة › التنبيهات"),
        capture: cap("citoyen-4-alerte", "Alerte reçue avec ses consignes", "إنذار مع تعليماته"),
      },
      {
        titre: tx("Consignes, abris et numéros", "التعليمات والمآوي والأرقام"),
        texte: tx(
          "« Consignes » donne les gestes à faire pour chaque risque (aussi sans compte). « Abris & secours » montre les sites d'hébergement ouverts et leurs places libres, les routes coupées et les points de distribution. « Contacts » appelle d'un toucher le 14, le 1021 ou le 1070 (feux de forêt).",
          "« الإرشادات » تقدم ما يجب فعله لكل خطر (حتى دون حساب). « المآوي والإغاثة » تعرض مواقع الإيواء المفتوحة وأماكنها الشاغرة، والطرق المقطوعة ونقاط التوزيع. « جهات الاتصال » تتصل بلمسة واحدة بالرقم 14 أو 1021 أو 1070 (حرائق الغابات).",
        ),
        ou: tx("Menu › Consignes · Abris & secours · Contacts", "القائمة › الإرشادات · المآوي والإغاثة · جهات الاتصال"),
        capture: cap("citoyen-5-abris", "Abris et ressources de la commune", "مآوي البلدية ومواردها"),
      },
      {
        titre: tx("Demander à l'assistant CADM IA", "سؤال المساعد CADM IA"),
        texte: tx(
          "Écrivez ou dictez votre question, même avec des fautes ou en darija : « il y a un feu, je vais où ? ». L'assistant donne d'abord les numéros d'urgence, puis le plan en cours dans la commune, les consignes et les abris les plus proches.",
          "اكتبوا سؤالكم أو أملوه، حتى مع أخطاء أو بالدارجة: « كاين حريق، وين نروح؟ ». يقدم المساعد أولا أرقام الطوارئ، ثم المخطط الجاري في البلدية، والتعليمات وأقرب المآوي.",
        ),
        ou: tx("Bouton « CADM IA » en haut de l'écran", "زر « CADM IA » أعلى الشاشة"),
        capture: cap("citoyen-6-assistant", "Réponse de l'assistant à une demande d'aide", "رد المساعد على طلب مساعدة"),
        aSavoir: tx(
          "L'assistant ne donne jamais le nom ni le numéro personnel d'un agent ou d'un responsable au citoyen.",
          "لا يقدم المساعد للمواطن أبدا اسم أو رقم هاتف شخصي لعون أو مسؤول.",
        ),
      },
      {
        titre: tx("Mes données", "بياناتي"),
        texte: tx(
          "Le citoyen voit tout ce que CADM garde sur lui, le télécharge et peut demander une rectification ou un effacement. L'administrateur a 10 jours pour répondre (loi 25-11).",
          "يرى المواطن كل ما يحتفظ به CADM عنه، ويحمّله، ويمكنه طلب التصحيح أو الحذف. لمسؤول النظام 10 أيام للرد (القانون 25-11).",
        ),
        ou: tx("Menu › Mes données", "القائمة › بياناتي"),
      },
    ],
  },
  {
    id: "agent",
    roles: ["agent_module"],
    icone: "🦺",
    nom: tx("Agent de module", "عون الوحدة"),
    court: tx("Intervenir et rendre compte", "التدخل وتقديم التقرير"),
    mission: tx(
      "L'agent est sur le terrain (pompier, policier, médecin, agent des forêts…). Il reçoit ses missions de son PCO, confirme sa participation à un plan et rend compte de ce qu'il fait.",
      "العون في الميدان (رجل إطفاء، شرطي، طبيب، عون غابات…). يتلقى مهامه من PCO، ويؤكد مشاركته في المخطط، ويقدم تقريرا عما يقوم به.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    demo: ["agent.m1.elkseur@cadm.dz"],
    etapes: [
      {
        titre: tx("Se déclarer disponible", "التصريح بالجاهزية"),
        texte: tx(
          "À l'accueil, l'interrupteur « Disponible / Indisponible » dit au PCO et au PCF s'il peut recevoir une mission.",
          "في الصفحة الرئيسية، يُعلم زر « متاح / غير متاح » كلا من PCO وPCF بقدرته على تلقي مهمة.",
        ),
        ou: tx("Accueil", "الصفحة الرئيسية"),
        capture: cap("agent-1-accueil", "Accueil de l'agent : tâche du moment et disponibilité", "الصفحة الرئيسية للعون: المهمة الحالية والجاهزية"),
      },
      {
        titre: tx("Répondre à un appel", "الرد على نداء"),
        texte: tx(
          "Quand un plan est déclenché, l'agent est appelé. Il confirme sa participation dans « Appels » ; son PCF sait alors sur qui compter.",
          "عند تفعيل مخطط، يُستدعى العون. يؤكد مشاركته في « النداءات »، فيعرف PCF على من يعتمد.",
        ),
        ou: tx("Menu › Appels", "القائمة › النداءات"),
        capture: cap("agent-2-appels", "Appel à confirmer", "نداء للتأكيد"),
      },
      {
        titre: tx("Suivre ses tâches", "متابعة المهام"),
        texte: tx(
          "« Mes tâches » donne chaque intervention ou mission de zone : lieu sur la carte, consignes du PCO, état. L'agent met l'état à jour et rédige son compte rendu à la fin.",
          "تعرض « مهامي » كل تدخل أو مهمة منطقة: المكان على الخريطة، تعليمات PCO، الحالة. يحدّث العون الحالة ويحرر تقريره في النهاية.",
        ),
        ou: tx("Menu › Mes tâches", "القائمة › مهامي"),
        capture: cap("agent-3-taches", "Une tâche avec son lieu et son état", "مهمة مع مكانها وحالتها"),
      },
      {
        titre: tx("Prévenir son PCO depuis le terrain", "إبلاغ PCO من الميدان"),
        texte: tx(
          "Un danger nouveau, un besoin de renfort : l'agent envoie une alerte à son PCO, avec photo et position.",
          "خطر جديد أو حاجة إلى تعزيز: يرسل العون تنبيها إلى PCO، مع صورة وموقع.",
        ),
      },
      {
        titre: tx("Position et travail sans réseau", "الموقع والعمل دون شبكة"),
        texte: tx(
          "Pendant le service seulement, sa position est envoyée pour que son PCO et son PCF le voient sur la carte. Sans réseau, ses tâches, ses appels et la fiche du module restent lisibles, et ses actions partent au retour du réseau.",
          "أثناء الخدمة فقط، يُرسل موقعه ليراه PCO وPCF على الخريطة. دون شبكة، تبقى مهامه ونداءاته وبطاقة الوحدة مقروءة، وتُرسل إجراءاته عند عودة الشبكة.",
        ),
        aSavoir: tx(
          "Un bandeau « Hors ligne » indique l'heure des données et les envois en attente.",
          "يبين شريط « دون اتصال » وقت البيانات والإرسالات المنتظرة.",
        ),
      },
    ],
  },
  {
    id: "pco",
    roles: ["responsable_module"],
    icone: "📟",
    nom: tx("PCO (poste de commandement opérationnel)", "PCO (مركز القيادة العملياتية)"),
    court: tx("Vérifier, intervenir, commander les agents", "التحقق، التدخل، قيادة الأعوان"),
    mission: tx(
      "Le PCO commande un module sur le terrain. Celui de la Protection civile (module 1) reçoit les signalements des citoyens : il les vérifie, les confirme ou les rejette, lance l'intervention et demande les renforts des autres modules.",
      "يقود PCO وحدة في الميدان. يتلقى PCO الحماية المدنية (الوحدة 1) بلاغات المواطنين: يتحقق منها، ويؤكدها أو يرفضها، ويطلق التدخل ويطلب تعزيزات الوحدات الأخرى.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    demo: ["resp.m1.elkseur@cadm.dz", "resp.m2.elkseur@cadm.dz"],
    etapes: [
      {
        titre: tx("Lire les alertes du module", "قراءة تنبيهات الوحدة"),
        texte: tx(
          "Les signalements arrivent en direct, sans recharger la page. Chaque fiche donne la description, le lieu sur la carte, l'heure, les personnes concernées et la photo.",
          "تصل البلاغات مباشرة، دون إعادة تحميل الصفحة. تعطي كل بطاقة الوصف والمكان على الخريطة والوقت والأشخاص المعنيين والصورة.",
        ),
        ou: tx("Menu › Alertes", "القائمة › التنبيهات"),
        capture: cap("pco-1-alertes", "Alertes du module et fiche d'un signalement", "تنبيهات الوحدة وبطاقة بلاغ"),
      },
      {
        titre: tx("Vérifier avec l'analyse de la photo", "التحقق بتحليل الصورة"),
        texte: tx(
          "Sous la photo, « Ce que l'IA voit sur la photo » : feu, fumée, eau, route coupée… Si la photo ne correspond pas au type déclaré par le citoyen, un bandeau le signale et propose le bon type. Le PCO corrige d'un clic, ou laisse tel quel.",
          "تحت الصورة، « ما يراه الذكاء الاصطناعي في الصورة »: نار، دخان، ماء، طريق مقطوع… إذا لم تطابق الصورة النوع الذي صرّح به المواطن، يُنبّه شريط إلى ذلك ويقترح النوع الصحيح. يصحح PCO بنقرة، أو يترك كما هو.",
        ),
        capture: cap("pco-2-analyse-photo", "Écart entre le type déclaré et la photo, avec la correction proposée", "اختلاف بين النوع المصرح به والصورة، مع التصحيح المقترح"),
        aSavoir: tx(
          "L'analyse est une aide à la vérification : elle ne change ni l'ordre, ni la gravité, ni le type sans le PCO.",
          "التحليل مساعدة على التحقق: لا يغيّر الترتيب ولا الخطورة ولا النوع دون PCO.",
        ),
      },
      {
        titre: tx("Confirmer ou rejeter", "التأكيد أو الرفض"),
        texte: tx(
          "Le PCO choisit la gravité (rien n'est choisi d'avance), puis « Vraie alerte ». Sinon, « Fausse alerte » avec un motif pris dans la liste. Le citoyen voit le nouvel état.",
          "يختار PCO الخطورة (لا شيء مختار مسبقا)، ثم « إنذار حقيقي ». وإلا، « إنذار كاذب » مع سبب من القائمة. يرى المواطن الحالة الجديدة.",
        ),
        capture: cap("pco-3-confirmer", "Choix de la gravité, puis « Vraie alerte » ou « Fausse alerte »", "اختيار الخطورة، ثم « إنذار حقيقي » أو « إنذار كاذب »"),
      },
      {
        titre: tx("Lancer l'intervention et demander des renforts", "إطلاق التدخل وطلب التعزيزات"),
        texte: tx(
          "Le PCO affecte ses agents. L'IA propose les renforts des autres modules (sécurité, santé, travaux publics…) avec le nombre d'agents, les véhicules et la mission de chacun. Le PCO coche, modifie et valide. La demande passe par son PCF, puis par le PCF du module demandé, qui choisit ses agents.",
          "يعيّن PCO أعوانه. يقترح الذكاء الاصطناعي تعزيزات الوحدات الأخرى (الأمن، الصحة، الأشغال العمومية…) مع عدد الأعوان والمركبات ومهمة كل منها. يؤشر PCO ويعدّل ويصادق. يمر الطلب عبر PCF الخاص به، ثم عبر PCF الوحدة المطلوبة، الذي يختار أعوانه.",
        ),
        ou: tx("Menu › Interventions", "القائمة › التدخلات"),
        capture: cap("pco-4-renforts", "Proposition de l'IA : renforts des modules 2, 3 et 8, avec agents, véhicules et missions", "اقتراح الذكاء الاصطناعي: تعزيزات الوحدات 2 و3 و8، مع الأعوان والمركبات والمهام"),
        aSavoir: tx(
          "Un PCO n'envoie jamais lui-même les agents d'un autre module : le circuit passe toujours par les PCF.",
          "لا يرسل PCO بنفسه أبدا أعوان وحدة أخرى: يمر المسار دائما عبر PCF.",
        ),
      },
      {
        titre: tx("Coordonner sur place", "التنسيق في الميدان"),
        texte: tx(
          "« Coordination de l'intervention » réunit la Protection civile et tous les modules engagés : périmètre de sécurité et fil de messages commun.",
          "« تنسيق التدخل » يجمع الحماية المدنية وكل الوحدات المشاركة: محيط الأمن وخيط رسائل مشترك.",
        ),
        ou: tx("Menu › Coordination", "القائمة › التنسيق"),
        capture: cap("pco-5-coordination", "Périmètre de sécurité et messages entre modules", "محيط الأمن والرسائل بين الوحدات"),
      },
      {
        titre: tx("Quand la situation dépasse le terrain", "عندما يتجاوز الوضع قدرات الميدان"),
        texte: tx(
          "Le PCO déclare l'intervention « hors de contrôle » : elle remonte à son PCF, qui peut demander le plan ORSEC à l'autorité. Le PCO de la Protection civile propose aussi les évacuations et pose l'état des zones (normale, surveillée, interdite).",
          "يصرّح PCO بأن التدخل « خارج السيطرة »: يُرفع إلى PCF، الذي يمكنه طلب مخطط ORSEC من السلطة. ويقترح PCO الحماية المدنية أيضا عمليات الإخلاء ويحدد حالة المناطق (عادية، تحت المراقبة، ممنوعة).",
        ),
        ou: tx("Interventions · Évacuations · Zones", "التدخلات · الإخلاء · المناطق"),
      },
      {
        titre: tx("Agents, moyens et comptes rendus", "الأعوان والوسائل والتقارير"),
        texte: tx(
          "Le PCO suit la disponibilité et les tâches de ses agents, l'état des véhicules et engins, et voit la note de son module après chaque exercice.",
          "يتابع PCO جاهزية أعوانه ومهامهم، وحالة المركبات والآليات، ويرى علامة وحدته بعد كل تمرين.",
        ),
      },
    ],
  },
  {
    id: "pcf",
    roles: ["directeur_module"],
    icone: "🏢",
    nom: tx("PCF (directeur de module)", "PCF (مدير الوحدة)"),
    court: tx("Diriger son module pendant le plan", "قيادة الوحدة أثناء المخطط"),
    mission: tx(
      "Le PCF est le directeur d'un des 13 modules ORSEC (Protection civile, Sûreté, Santé, Travaux publics…). Depuis son poste fixe, il compose son équipe, répond aux demandes de renfort, fait remonter ce qui dépasse le terrain et rend compte à l'autorité.",
      "PCF هو مدير إحدى الوحدات الثلاث عشرة لمخطط ORSEC (الحماية المدنية، الأمن، الصحة، الأشغال العمومية…). من مركزه الثابت، يشكّل فريقه، ويرد على طلبات التعزيز، ويرفع ما يتجاوز الميدان، ويقدم التقارير للسلطة.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    demo: ["pcf.elkseur@cadm.dz", "pcf.m2.elkseur@cadm.dz"],
    etapes: [
      {
        titre: tx("Composer son équipe", "تشكيل الفريق"),
        texte: tx(
          "Deux suppléants (les PCO), les agents du module et les moyens (véhicules, engins, matériels), chacun avec ses deux numéros joignables.",
          "نائبان (PCO)، وأعوان الوحدة والوسائل (مركبات، آليات، عتاد)، كل منهم برقمي هاتف يمكن الاتصال بهما.",
        ),
        ou: tx("Menu › Mon équipe", "القائمة › فريقي"),
        capture: cap("pcf-1-equipe", "Équipe du module : suppléants, agents et moyens", "فريق الوحدة: النواب والأعوان والوسائل"),
      },
      {
        titre: tx("Décider les renforts", "البت في التعزيزات"),
        texte: tx(
          "Une demande de renfort arrive (de son PCO ou d'un autre PCF) : le PCF envoie des agents, ou refuse avec un motif pris dans la liste, qu'il peut préciser au micro. Le PCO qui demande reçoit la réponse.",
          "يصل طلب تعزيز (من PCO الخاص به أو من PCF آخر): يرسل PCF أعوانا، أو يرفض بسبب من القائمة، يمكنه توضيحه عبر الميكروفون. يتلقى PCO الطالب الرد.",
        ),
        ou: tx("Menu › Alertes · Demandes à traiter", "القائمة › التنبيهات · الطلبات المعلقة"),
        capture: cap("pcf-2-renfort", "Renfort à décider", "تعزيز للبت فيه"),
      },
      {
        titre: tx("Faire remonter au maire", "الرفع إلى رئيس البلدية"),
        texte: tx(
          "« Situations remontées » liste les interventions déclarées hors de contrôle par les PCO. Le PCF demande alors le plan ORSEC au président de l'APC.",
          "تعرض « الحالات المرفوعة » التدخلات التي صرّح PCO بأنها خارج السيطرة. يطلب PCF حينها مخطط ORSEC من رئيس المجلس الشعبي البلدي.",
        ),
        ou: tx("Menu › Situations remontées", "القائمة › الحالات المرفوعة"),
      },
      {
        titre: tx("Travailler dans l'espace du plan", "العمل في فضاء المخطط"),
        texte: tx(
          "Pendant un plan, l'espace du plan réunit tout : Situation, Remontées, Mon équipe, Messages entre PCF (phrases prêtes et précision), décisions des PCF (les modules cochés sont prévenus), Terrain (carte des positions de son module) et Point de situation.",
          "أثناء المخطط، يجمع فضاء المخطط كل شيء: الوضع، الحالات المرفوعة، فريقي، الرسائل بين PCF (جمل جاهزة وتوضيح)، قرارات PCF (تُبلَّغ الوحدات المؤشر عليها)، الميدان (خريطة مواقع وحدته) وتقرير الوضع.",
        ),
        ou: tx("Accueil › Plans en cours › Entrer", "الصفحة الرئيسية › المخططات الجارية › دخول"),
        capture: cap("pcf-3-espace-plan", "Espace du plan, onglet Situation", "فضاء المخطط، تبويب الوضع"),
      },
      {
        titre: tx("Envoyer le point de situation", "إرسال تقرير الوضع"),
        texte: tx(
          "Le point de situation est pré-rempli avec le dernier point du module. S'il n'y a rien de nouveau : « Rien de changé, renvoyer ». L'autorité le reçoit aussitôt.",
          "يكون تقرير الوضع معبأ مسبقا بآخر تقرير للوحدة. إن لم يكن هناك جديد: « لا تغيير، أعد الإرسال ». تتلقاه السلطة فورا.",
        ),
        capture: cap("pcf-4-point", "Point de situation du module", "تقرير وضع الوحدة"),
      },
      {
        titre: tx("Relèvement et compte rendu", "التعافي والتقرير"),
        texte: tx(
          "Après l'urgence, le PCF fait avancer les mesures de relèvement dont son module a la charge (fait, en cours, non commencé). À la fin de chaque phase, il remet le compte rendu de son module : l'IA propose un brouillon à partir des faits enregistrés, à relire et corriger.",
          "بعد مرحلة الاستعجال، يتابع PCF تدابير التعافي التي تتكفل بها وحدته (منجز، قيد الإنجاز، لم يبدأ). وفي نهاية كل مرحلة، يسلّم تقرير وحدته: يقترح الذكاء الاصطناعي مسودة انطلاقا من الوقائع المسجلة، تُراجع وتُصحح.",
        ),
        ou: tx("Plan ORSEC › Comptes rendus", "مخطط ORSEC › التقارير"),
      },
      {
        titre: tx("Préparer le plan ORSEC", "تحضير مخطط ORSEC"),
        texte: tx(
          "Hors crise, le PCF remplit la fiche de son module (responsable, suppléants, agents, moyens, missions), la remet au secrétaire général et participe à la commission du plan.",
          "خارج الأزمة، يملأ PCF بطاقة وحدته (المسؤول، النواب، الأعوان، الوسائل، المهام)، ويسلّمها للأمين العام ويشارك في لجنة المخطط.",
        ),
        ou: tx("Plan ORSEC › Fiche du module · Commission", "مخطط ORSEC › بطاقة الوحدة · اللجنة"),
        aSavoir: tx(
          "Le PCF du module 4 (Communication) reçoit en plus les consignes de l'autorité sur ce qu'il faut dire à la population, et lui répond.",
          "يتلقى PCF الوحدة 4 (الاتصال) إضافة إلى ذلك تعليمات السلطة حول ما يجب قوله للسكان، ويرد عليها.",
        ),
      },
    ],
  },
  {
    id: "apc",
    roles: ["president_apc"],
    icone: "🏛️",
    nom: tx("Président de l'APC", "رئيس المجلس الشعبي البلدي"),
    court: tx("Déclencher, conduire et lever le plan communal", "تفعيل المخطط البلدي وقيادته ورفعه"),
    mission: tx(
      "Le président de l'APC est l'autorité du plan ORSEC de la commune. Il déclenche le plan, décide les évacuations, informe la population par le module 4, change la phase et lève le plan. CADM lui montre la situation en direct et l'aide à ne rien oublier.",
      "رئيس المجلس الشعبي البلدي هو سلطة مخطط ORSEC للبلدية. يفعّل المخطط، ويقرر الإخلاء، ويُعلم السكان عبر الوحدة 4، ويغيّر المرحلة ويرفع المخطط. يعرض عليه CADM الوضع مباشرة ويساعده على ألا ينسى شيئا.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    demo: ["apc.elkseur@cadm.dz"],
    etapes: [
      {
        titre: tx("Voir la situation", "رؤية الوضع"),
        texte: tx(
          "La carte montre les plans en cours, les territoires en alerte, les interventions, la zone d'évacuation, la tente du PCO et la dernière position des PCO et des PCF.",
          "تعرض الخريطة المخططات الجارية، والأقاليم في حالة إنذار، والتدخلات، ومنطقة الإخلاء، وخيمة PCO وآخر موقع لـ PCO وPCF.",
        ),
        ou: tx("Menu › Situation", "القائمة › الوضع"),
        capture: cap("apc-1-situation", "Carte de la situation de la commune", "خريطة وضع البلدية"),
      },
      {
        titre: tx("Accepter une demande de plan", "قبول طلب مخطط"),
        texte: tx(
          "Quand un PCF demande le plan, « Demandes » s'affiche. « Accepter » ouvre une fenêtre en 3 étapes : Plan (gravité et motif), Zone (zone d'évacuation proposée par l'IA ou par les règles : Garder, Modifier ou Refuser), Prévenus. Puis « Déclencher le plan ».",
          "عندما يطلب PCF المخطط، تظهر « الطلبات ». « قبول » يفتح نافذة من 3 مراحل: المخطط (الخطورة والسبب)، المنطقة (منطقة الإخلاء المقترحة من الذكاء الاصطناعي أو من القواعد: الإبقاء أو التعديل أو الرفض)، المبلَّغون. ثم « تفعيل المخطط ».",
        ),
        ou: tx("Menu › Demandes", "القائمة › الطلبات"),
        capture: cap("apc-2-declencher", "Fenêtre de déclenchement : étape Zone", "نافذة التفعيل: مرحلة المنطقة"),
        aSavoir: tx(
          "Tous les modules mobilisés sur le plan sont prévenus d'office : ils ne se choisissent pas. Le président peut aussi déclencher un plan seul, depuis l'accueil, sans attendre de demande.",
          "كل الوحدات المعبأة في المخطط تُبلَّغ تلقائيا: لا يتم اختيارها. ويمكن للرئيس أيضا تفعيل مخطط بنفسه من الصفحة الرئيسية دون انتظار طلب.",
        ),
      },
      {
        titre: tx("Lire la zone d'évacuation proposée", "قراءة منطقة الإخلاء المقترحة"),
        texte: tx(
          "La zone proposée indique son rayon, le nombre approximatif de constructions et les établissements à l'intérieur (écoles, santé, secours, sécurité…), avec la raison du choix. Rien n'est évacué sans la décision du président.",
          "تبيّن المنطقة المقترحة نصف قطرها، والعدد التقريبي للبنايات والمؤسسات الواقعة داخلها (مدارس، صحة، إغاثة، أمن…)، مع سبب الاختيار. لا يُخلى شيء دون قرار الرئيس.",
        ),
      },
      {
        titre: tx("Conduire le plan avec les conseils de l'IA", "قيادة المخطط بنصائح الذكاء الاصطناعي"),
        texte: tx(
          "Dans la console du plan, « Conseils de l'IA » affiche les anomalies repérées (chacune avec sa justification) et répond à « Est-ce que j'oublie quelque chose ? » ou « Que se passe-t-il si… ». Chaque conseil dit qui décide, l'urgence et les faits cités. Aucun conseil n'est appliqué tout seul.",
          "في لوحة المخطط، تعرض « نصائح الذكاء الاصطناعي » الاختلالات المرصودة (كل منها مع تبريره) وتجيب عن « هل أنسى شيئا؟ » أو « ماذا يحدث لو… ». كل نصيحة تبين من يقرر، ودرجة الاستعجال والوقائع المستند إليها. لا تُطبق أي نصيحة وحدها.",
        ),
        capture: cap("apc-3-conseils", "Conseils de l'IA dans la console du plan", "نصائح الذكاء الاصطناعي في لوحة المخطط"),
        aSavoir: tx(
          "Bandeau permanent : « Aide à la décision : c'est vous qui décidez. »",
          "شريط دائم: « مساعدة على القرار: أنتم من يقرر. »",
        ),
      },
      {
        titre: tx("Évacuer et informer la population", "الإخلاء وإعلام السكان"),
        texte: tx(
          "La Protection civile propose une évacuation, le président la décide ou la refuse ; les modules concernés accusent réception. Par « Communication avec le module 4 », il dit au PCF de la communication quelles informations donner à la population.",
          "تقترح الحماية المدنية الإخلاء، ويقرره الرئيس أو يرفضه؛ وتؤكد الوحدات المعنية الاستلام. وعبر « التواصل مع الوحدة 4 »، يحدد لـ PCF الاتصال المعلومات التي تُقدَّم للسكان.",
        ),
        ou: tx("Plan › Évacuations · Communication", "المخطط › الإخلاء · التواصل"),
      },
      {
        titre: tx("Mettre en alerte sans plan", "الوضع في حالة إنذار دون مخطط"),
        texte: tx(
          "Devant une menace (bulletin de veille, plan d'une commune voisine), le président met sa commune en alerte pour un type de catastrophe : les modules concernés se préparent et les citoyens reçoivent les consignes.",
          "أمام تهديد (نشرة يقظة، مخطط بلدية مجاورة)، يضع الرئيس بلديته في حالة إنذار لنوع من الكوارث: تستعد الوحدات المعنية ويتلقى المواطنون التعليمات.",
        ),
      },
      {
        titre: tx("Relèvement et levée du plan", "التعافي ورفع المخطط"),
        texte: tx(
          "Le président passe le plan en relèvement et suit les mesures (services essentiels, retour à la vie normale, reprise économique : décret 19-59, art. 18 ; soutien psychologique : loi 24-04, art. 80). Il lève le plan avec un motif quand tous les comptes rendus sont remis ; le rapport de levée est établi.",
          "ينقل الرئيس المخطط إلى مرحلة التعافي ويتابع التدابير (الخدمات الأساسية، العودة إلى الحياة العادية، استئناف النشاط الاقتصادي: المرسوم 19-59، المادة 18؛ الدعم النفسي: القانون 24-04، المادة 80). ويرفع المخطط بسبب عند تسليم كل التقارير؛ ويُعدّ تقرير الرفع.",
        ),
        capture: cap("apc-4-releve", "Mesures de relèvement et levée du plan", "تدابير التعافي ورفع المخطط"),
        aSavoir: tx(
          "La levée est refusée, avec un message clair, tant qu'un module n'a pas remis son compte rendu.",
          "يُرفض الرفع، برسالة واضحة، ما دامت وحدة لم تسلّم تقريرها.",
        ),
      },
      {
        titre: tx("Indicateurs, exercices et plan rédigé", "المؤشرات والتمارين والمخطط المحرر"),
        texte: tx(
          "Le tableau de bord KPI donne les signalements, la gravité, les temps de réponse et les modules mobilisés. Le président programme les exercices de l'année, les arrête après l'avis de la Protection civile et les lance. Il approuve par arrêté le plan ORSEC communal rédigé.",
          "تقدم لوحة المؤشرات البلاغات والخطورة وآجال الاستجابة والوحدات المعبأة. يبرمج الرئيس تمارين السنة، ويضبطها بعد رأي الحماية المدنية ويطلقها. ويصادق بقرار على مخطط ORSEC البلدي المحرر.",
        ),
        ou: tx("Plan ORSEC › Plans réels · Plans d'exercice · Le plan", "مخطط ORSEC › المخططات الفعلية · مخططات التمرين · المخطط"),
        capture: cap("apc-5-kpi", "Tableau de bord des indicateurs", "لوحة المؤشرات"),
      },
    ],
  },
  {
    id: "wali",
    roles: ["wali"],
    icone: "🏙️",
    nom: tx("Wali", "الوالي"),
    court: tx("Suivre les communes, conduire le plan de wilaya", "متابعة البلديات وقيادة مخطط الولاية"),
    mission: tx(
      "Le wali voit toute la wilaya. Il reçoit les points de situation des plans communaux, déclenche et conduit le plan ORSEC de wilaya avec les mêmes écrans que le président de l'APC, et envoie ses points au ministre.",
      "يرى الوالي كامل الولاية. يتلقى تقارير الوضع للمخططات البلدية، ويفعّل مخطط ORSEC الولائي ويقوده بنفس شاشات رئيس المجلس الشعبي البلدي، ويرسل تقاريره إلى الوزير.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    demo: ["wali@cadm.dz"],
    etapes: [
      {
        titre: tx("Suivre les plans communaux", "متابعة المخططات البلدية"),
        texte: tx(
          "« Points de situation au niveau supérieur » reçoit automatiquement les points envoyés au nom des présidents d'APC. La carte « Situation » montre toutes les communes.",
          "تستقبل « تقارير الوضع إلى المستوى الأعلى » تلقائيا التقارير المرسلة باسم رؤساء المجالس الشعبية البلدية. وتعرض خريطة « الوضع » كل البلديات.",
        ),
        ou: tx("Menu › Points au niveau supérieur · Situation", "القائمة › التقارير إلى المستوى الأعلى · الوضع"),
        capture: cap("wali-1-points", "Points de situation reçus des communes", "تقارير الوضع الواردة من البلديات"),
      },
      {
        titre: tx("Conduire le plan de wilaya", "قيادة مخطط الولاية"),
        texte: tx(
          "Mêmes gestes que le président de l'APC : demandes, déclenchement en 3 étapes, évacuations, communication avec le module 4, relèvement et levée, au niveau de la wilaya.",
          "نفس خطوات رئيس المجلس الشعبي البلدي: الطلبات، التفعيل على 3 مراحل، الإخلاء، التواصل مع الوحدة 4، التعافي والرفع، على مستوى الولاية.",
        ),
      },
      {
        titre: tx("Tableau de situation et indicateurs", "جدول الوضع والمؤشرات"),
        texte: tx(
          "Le tableau de situation donne, module par module, les interventions, les agents, les renforts et les bilans. Les KPI couvrent toute la wilaya.",
          "يعطي جدول الوضع، وحدة بوحدة، التدخلات والأعوان والتعزيزات والحصائل. وتغطي المؤشرات كامل الولاية.",
        ),
        ou: tx("Menu › Tableau de situation · Plan ORSEC › KPI", "القائمة › جدول الوضع · مخطط ORSEC › المؤشرات"),
      },
      {
        titre: tx("Approuver le plan de wilaya", "المصادقة على مخطط الولاية"),
        texte: tx("Le wali approuve le plan de wilaya rédigé et suit l'état des plans communaux.", "يصادق الوالي على مخطط الولاية المحرر ويتابع حالة المخططات البلدية."),
        ou: tx("Plan ORSEC › Le plan", "مخطط ORSEC › المخطط"),
      },
    ],
  },
  {
    id: "ministre",
    roles: ["ministre"],
    icone: "🇩🇿",
    nom: tx("Ministre", "الوزير"),
    court: tx("Vue nationale", "رؤية وطنية"),
    mission: tx(
      "Le ministre de l'Intérieur suit le pays : points de situation des plans de wilaya, interventions et moyens des modules, indicateurs nationaux.",
      "يتابع وزير الداخلية البلاد: تقارير الوضع لمخططات الولايات، تدخلات الوحدات ووسائلها، المؤشرات الوطنية.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    demo: ["ministre@cadm.dz"],
    etapes: [
      {
        titre: tx("Points de situation des wilayas", "تقارير وضع الولايات"),
        texte: tx("Les points des plans de wilaya arrivent automatiquement, avec leur heure.", "تصل تقارير مخططات الولايات تلقائيا، مع وقتها."),
        ou: tx("Menu › Points au niveau supérieur", "القائمة › التقارير إلى المستوى الأعلى"),
      },
      {
        titre: tx("Carte et indicateurs nationaux", "الخريطة والمؤشرات الوطنية"),
        texte: tx(
          "La carte de situation et le tableau de bord KPI regroupent les signalements et les plans de toutes les wilayas.",
          "تجمع خريطة الوضع ولوحة المؤشرات بلاغات ومخططات كل الولايات.",
        ),
        capture: cap("ministre-1-kpi", "Indicateurs au niveau national", "المؤشرات على المستوى الوطني"),
      },
    ],
  },
  {
    id: "sg",
    roles: ["secretaire_general"],
    icone: "📋",
    nom: tx("Secrétaire général", "الأمين العام"),
    court: tx("Préparer le plan ORSEC et les exercices", "تحضير مخطط ORSEC والتمارين"),
    mission: tx(
      "Le secrétaire général de la commune ou de la wilaya prépare le plan ORSEC : il désigne les directeurs des 13 modules, conduit la rédaction et la commission, tient les zones à risque et pilote les exercices.",
      "يحضّر الأمين العام للبلدية أو الولاية مخطط ORSEC: يعيّن مديري الوحدات الثلاث عشرة، ويقود التحرير واللجنة، ويحيّن المناطق المعرضة للخطر ويشرف على التمارين.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    demo: ["sg.elkseur@cadm.dz", "sg.wilaya@cadm.dz"],
    etapes: [
      {
        titre: tx("Désigner les directeurs des modules", "تعيين مديري الوحدات"),
        texte: tx("Pour chaque semestre, le directeur de chacun des 13 modules.", "لكل سداسي، مدير كل وحدة من الوحدات الثلاث عشرة."),
        ou: tx("Plan ORSEC › Le plan › Désignations", "مخطط ORSEC › المخطط › التعيينات"),
      },
      {
        titre: tx("Conduire la rédaction", "قيادة التحرير"),
        texte: tx(
          "Le SG ouvre la rédaction, relance les modules en retard, valide les fiches et lit les contrôles du plan (CC-01 à CC-12) : bloquants à corriger, avertissements à regarder. Puis il soumet le plan à l'autorité.",
          "يفتح الأمين العام التحرير، ويذكّر الوحدات المتأخرة، ويصادق على البطاقات ويقرأ مراقبات المخطط (CC-01 إلى CC-12): الحاجبة للتصحيح، والتنبيهات للمراجعة. ثم يقدم المخطط للسلطة.",
        ),
        ou: tx("Plan ORSEC › Le plan › Rédaction", "مخطط ORSEC › المخطط › التحرير"),
        capture: cap("sg-1-redaction", "Rédaction du plan : fiches des 13 modules et contrôles", "تحرير المخطط: بطاقات الوحدات الثلاث عشرة والمراقبات"),
      },
      {
        titre: tx("Réunir la commission", "عقد اللجنة"),
        texte: tx("Convocation, présences, remarques des modules et procès-verbal.", "الاستدعاء، الحضور، ملاحظات الوحدات والمحضر."),
        ou: tx("Plan ORSEC › Le plan › Commission", "مخطط ORSEC › المخطط › اللجنة"),
      },
      {
        titre: tx("Consulter et imprimer le plan", "الاطلاع على المخطط وطباعته"),
        texte: tx(
          "Le plan s'affiche comme le canevas officiel, en arabe : couverture, sommaire, cartes 01 à 11 et fiches des 13 modules. Il s'imprime en A4 et se télécharge en PDF.",
          "يُعرض المخطط مثل النموذج الرسمي، بالعربية: الغلاف، الفهرس، البطاقات 01 إلى 11 وبطاقات الوحدات الثلاث عشرة. يُطبع بحجم A4 ويُحمّل بصيغة PDF.",
        ),
        ou: tx("Plan ORSEC › Le plan", "مخطط ORSEC › المخطط"),
        capture: cap("sg-2-plan", "Plan ORSEC de la commune, comme le canevas", "مخطط ORSEC للبلدية، مثل النموذج"),
      },
      {
        titre: tx("Tenir les zones à risque", "تحيين المناطق المعرضة للخطر"),
        texte: tx("Feux de forêts, inondations, séismes, sites industriels : carte et sources.", "حرائق الغابات، الفيضانات، الزلازل، المواقع الصناعية: الخريطة والمصادر."),
        ou: tx("Menu › Zones", "القائمة › المناطق"),
      },
      {
        titre: tx("Préparer le scénario d'un exercice", "تحضير سيناريو تمرين"),
        texte: tx(
          "Pour un exercice arrêté par l'autorité, le SG (pilote) fait préparer un scénario par l'IA : un signalement de départ et des événements prévus (aggravation, route coupée, réseau coupé…). Il le relit, le valide, puis le démarre. Les joueurs ne voient pas le scénario ; tout ce qui part est marqué « EXERCICE ».",
          "بالنسبة لتمرين ضبطته السلطة، يطلب الأمين العام (المشرف) من الذكاء الاصطناعي تحضير سيناريو: بلاغ انطلاق وأحداث مبرمجة (تفاقم، طريق مقطوع، شبكة مقطوعة…). يراجعه ويصادق عليه ثم يطلقه. لا يرى المشاركون السيناريو؛ وكل ما يُرسل يحمل علامة « تمرين ».",
        ),
        ou: tx("Plan ORSEC › Plans d'exercice › Scénarios", "مخطط ORSEC › مخططات التمرين › السيناريوهات"),
        capture: cap("sg-3-scenario", "Scénario d'exercice à relire et valider", "سيناريو تمرين للمراجعة والمصادقة"),
      },
    ],
  },
  {
    id: "veille",
    roles: ["veille"],
    icone: "📡",
    nom: tx("Cellule de veille", "خلية اليقظة"),
    court: tx("Émettre et lever les bulletins", "إصدار النشرات ورفعها"),
    mission: tx(
      "La cellule de veille de la wilaya surveille les menaces (météo, crues…) et émet des bulletins de veille vers les autorités et la Protection civile des communes touchées.",
      "تراقب خلية اليقظة للولاية التهديدات (الأرصاد، الفيضانات…) وتصدر نشرات يقظة إلى السلطات والحماية المدنية للبلديات المعنية.",
    ),
    connexion: tx("Accéder au PC de crise", "الدخول إلى مركز الأزمة"),
    etapes: [
      {
        titre: tx("Émettre un bulletin", "إصدار نشرة"),
        texte: tx(
          "Niveau, source, durée et communes touchées. Le président de l'APC, le secrétaire général, le wali et le PCO de la Protection civile de ces communes le reçoivent ; les autres communes, non.",
          "المستوى، المصدر، المدة والبلديات المعنية. يتلقاها رئيس المجلس الشعبي البلدي والأمين العام والوالي وPCO الحماية المدنية لهذه البلديات؛ أما البلديات الأخرى فلا.",
        ),
        ou: tx("Menu › Veille", "القائمة › اليقظة"),
        capture: cap("veille-1-bulletin", "Bulletin de veille en cours", "نشرة يقظة جارية"),
      },
      {
        titre: tx("Lever le bulletin", "رفع النشرة"),
        texte: tx("Avec un motif (par exemple « fin de la menace ») : les mêmes destinataires sont prévenus.", "بسبب (مثلا « زوال التهديد »): يُبلَّغ نفس المرسَل إليهم."),
      },
    ],
  },
  {
    id: "admin",
    roles: ["admin"],
    icone: "⚙️",
    nom: tx("Administrateur", "مسؤول النظام"),
    court: tx("Comptes, territoires, réglages", "الحسابات، الأقاليم، الإعدادات"),
    mission: tx(
      "L'administrateur de la wilaya prépare CADM pour les autres : comptes et rôles, communes, modules et consignes aux citoyens, réglages et demandes sur les données personnelles. Il ne conduit pas la crise.",
      "يهيئ مسؤول النظام للولاية CADM للآخرين: الحسابات والأدوار، البلديات، الوحدات وتعليمات المواطنين، الإعدادات وطلبات البيانات الشخصية. لا يقود الأزمة.",
    ),
    connexion: tx("Accès administration", "دخول الإدارة"),
    demo: ["admin@cadm.dz"],
    etapes: [
      {
        titre: tx("Créer les comptes", "إنشاء الحسابات"),
        texte: tx(
          "Créer un compte, lui donner un rôle et un rattachement (module, commune), traiter les demandes des PCF.",
          "إنشاء حساب، ومنحه دورا وانتماء (وحدة، بلدية)، ومعالجة طلبات PCF.",
        ),
        ou: tx("Menu › Comptes", "القائمة › الحسابات"),
        capture: cap("admin-1-comptes", "Liste des comptes de la wilaya", "قائمة حسابات الولاية"),
      },
      {
        titre: tx("Territoires et modules", "الأقاليم والوحدات"),
        texte: tx(
          "Communes de la wilaya et leur voisinage ; 13 modules et leurs organismes ; consignes envoyées aux citoyens pour chaque type de catastrophe.",
          "بلديات الولاية وجوارها؛ الوحدات الثلاث عشرة وهيئاتها؛ التعليمات المرسلة إلى المواطنين لكل نوع من الكوارث.",
        ),
        ou: tx("Menu › Territoires · Modules", "القائمة › الأقاليم · الوحدات"),
      },
      {
        titre: tx("Signalements abusifs", "البلاغات التعسفية"),
        texte: tx("L'historique des signalements permet de bannir un auteur abusif, avec un motif.", "يسمح سجل البلاغات بحظر صاحب بلاغات تعسفية، بسبب."),
        ou: tx("Menu › Historique", "القائمة › السجل"),
      },
      {
        titre: tx("Réglages et données personnelles", "الإعدادات والبيانات الشخصية"),
        texte: tx(
          "Délais de relance, durées de conservation, rayons de la zone d'évacuation proposée par les règles. Demandes des citoyens sur leurs données (10 jours) et registre des violations (loi 25-11).",
          "آجال التذكير، مدد الحفظ، أنصاف أقطار منطقة الإخلاء المقترحة بالقواعد. طلبات المواطنين حول بياناتهم (10 أيام) وسجل الانتهاكات (القانون 25-11).",
        ),
        ou: tx("Menu › Paramètres · Données personnelles", "القائمة › الإعدادات · البيانات الشخصية"),
      },
    ],
  },
];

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
    { qui: tx("PCO", "PCO"), quoi: tx("Propose les renforts des autres modules pour une intervention.", "يقترح تعزيزات الوحدات الأخرى لتدخل ما.") },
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
    texte: tx("Le bouton FR / AR en haut de chaque écran passe toute l'application en arabe ou en français.", "زر FR / AR أعلى كل شاشة يحوّل التطبيق كاملا إلى العربية أو الفرنسية."),
  },
  {
    titre: tx("Dicter au micro", "الإملاء عبر الميكروفون"),
    texte: tx("Les précisions (motifs, messages, questions) peuvent être dictées, en français ou en arabe.", "يمكن إملاء التوضيحات (الأسباب، الرسائل، الأسئلة) بالعربية أو الفرنسية."),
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
      "Sur un téléphone, CADM s'installe comme une application depuis le navigateur (bouton « Installer » sur Android, « Partager › Sur l'écran d'accueil » sur iPhone), dès que le serveur est en HTTPS.",
      "على الهاتف، يُثبَّت CADM كتطبيق من المتصفح (زر « تثبيت » على أندرويد، « مشاركة › على الشاشة الرئيسية » على آيفون)، بمجرد أن يعمل الخادم بـ HTTPS.",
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
    { qui: "pcf", texte: tx("Le PCF du module demandé envoie ses agents en renfort.", "يرسل PCF الوحدة المطلوبة أعوانه للتعزيز.") },
    { qui: "pco", texte: tx("Le feu s'étend : le PCO déclare « hors de contrôle ».", "يتسع الحريق: يصرّح PCO بأنه « خارج السيطرة ».") },
    { qui: "pcf", texte: tx("Le PCF de la Protection civile demande le plan ORSEC au président de l'APC.", "يطلب PCF الحماية المدنية مخطط ORSEC من رئيس المجلس الشعبي البلدي.") },
    { qui: "apc", texte: tx("Le président accepte : gravité, zone d'évacuation proposée, modules prévenus d'office. Le plan est déclenché.", "يقبل الرئيس: الخطورة، منطقة الإخلاء المقترحة، الوحدات المبلَّغة تلقائيا. يُفعَّل المخطط.") },
    { qui: "citoyen", texte: tx("Les citoyens de la commune reçoivent l'alerte et les consignes.", "يتلقى مواطنو البلدية الإنذار والتعليمات.") },
    { qui: "apc", texte: tx("Le président suit la carte, demande « Est-ce que j'oublie quelque chose ? » et décide l'évacuation proposée.", "يتابع الرئيس الخريطة، ويسأل « هل أنسى شيئا؟ » ويقرر الإخلاء المقترح.") },
    { qui: "pcf", texte: tx("Chaque PCF envoie son point de situation ; le wali les reçoit.", "يرسل كل PCF تقرير وضعه؛ ويتلقاها الوالي.") },
    { qui: "apc", texte: tx("Relèvement, comptes rendus remis, levée du plan et rapport de levée.", "التعافي، تسليم التقارير، رفع المخطط وتقرير الرفع.") },
  ],
};

// ---------------------------------------------------------------------------------------------------------------
// Glossaire
// ---------------------------------------------------------------------------------------------------------------

export const GLOSSAIRE: { mot: Texte; sens: Texte }[] = [
  { mot: tx("ORSEC", "ORSEC"), sens: tx("Organisation des secours : le plan qui dit qui fait quoi en cas de catastrophe (loi 24-04, décret 19-59).", "تنظيم الإسعافات: المخطط الذي يحدد من يفعل ماذا عند وقوع كارثة (القانون 24-04، المرسوم 19-59).") },
  { mot: tx("Module", "الوحدة"), sens: tx("Un des 13 services du plan : secours, sécurité, santé, communication, solidarité, énergie, hébergement, travaux publics, eau potable, matériels, télécommunications, transport, expertises.", "إحدى المصالح الثلاث عشرة للمخطط: الإسعاف، الأمن، الصحة، الاتصال، التضامن، الطاقة، الإيواء، الأشغال العمومية، الماء الشروب، العتاد، المواصلات السلكية واللاسلكية، النقل، الخبرة.") },
  { mot: tx("PCO", "PCO"), sens: tx("Poste de commandement opérationnel : celui qui commande le module sur le terrain.", "مركز القيادة العملياتية: من يقود الوحدة في الميدان.") },
  { mot: tx("PCF", "PCF"), sens: tx("Poste de commandement fixe : le directeur du module.", "مركز القيادة الثابت: مدير الوحدة.") },
  { mot: tx("P/APC", "رئيس م.ش.ب"), sens: tx("Président de l'assemblée populaire communale, autorité du plan communal.", "رئيس المجلس الشعبي البلدي، سلطة المخطط البلدي.") },
  { mot: tx("C1 à C10", "C1 إلى C10"), sens: tx("Types de catastrophe : séisme (C1), inondation (C2), climat (C3), feu de forêt (C4), industriel (C5), radiologique (C6), santé humaine (C7), santé animale et végétale (C8), pollution (C9), grand rassemblement (C10).", "أنواع الكوارث: زلزال (C1)، فيضان (C2)، مناخي (C3)، حريق غابة (C4)، صناعي (C5)، إشعاعي (C6)، صحة الإنسان (C7)، صحة الحيوان والنبات (C8)، تلوث (C9)، تجمع كبير (C10).") },
  { mot: tx("Gravité", "الخطورة"), sens: tx("Niveau choisi par le PCO à la confirmation, puis par l'autorité au déclenchement.", "مستوى يختاره PCO عند التأكيد، ثم السلطة عند التفعيل.") },
  { mot: tx("Relèvement", "التعافي"), sens: tx("Phase qui suit l'urgence : rétablir les services et revenir à la vie normale.", "المرحلة التي تلي الاستعجال: إعادة الخدمات والعودة إلى الحياة العادية.") },
  { mot: tx("Point de situation", "تقرير الوضع"), sens: tx("Message court d'un module à l'autorité : ce qui est fait, ce qui manque.", "رسالة قصيرة من وحدة إلى السلطة: ما أنجز، وما ينقص.") },
  { mot: tx("Levée", "الرفع"), sens: tx("Fin du plan, décidée par l'autorité, avec un rapport.", "نهاية المخطط، بقرار من السلطة، مع تقرير.") },
];
