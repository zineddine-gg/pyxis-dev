// Tâche 61 : pages légales (mentions légales, politique de confidentialité, conditions d'utilisation, cookies), en
// français et en arabe. Les faits viennent du code (données traitées, durées, stockage du navigateur) et des textes de
// references/ (loi n° 25-11, décret n° 19-59, loi n° 24-04). Ce qui ne vient d'aucun texte est un choix de
// l'application ; ce qui dépend de l'installation (éditeur, hébergeur, déclaration) vient des réglages de
// l'administrateur, sinon « à renseigner par l'administrateur ».

export const LEG_FR: Record<string, string> = {
  // Liens en bas de chaque écran.
  "leg.nav": "Informations légales",
  "leg.lien.mentions": "Mentions légales",
  "leg.lien.confidentialite": "Confidentialité",
  "leg.lien.conditions": "Conditions d'utilisation",
  "leg.lien.cookies": "Cookies",
  "leg.retour": "Retour à l'accueil",
  "leg.maj": "Dernière mise à jour : {d}",
  "leg.charger": "Les réglages de cette page n'ont pas pu être chargés : réessayez plus tard.",
  // Page Paramètres de l'administrateur.
  "leg.param.title": "Pages légales",
  "leg.param.lead":
    "Repris dans les mentions légales et la politique de confidentialité. Un champ vide y affiche « à renseigner par l'administrateur ».",

  // Mentions légales.
  "leg.m.title": "Mentions légales",
  "leg.m.lead": "Qui publie CADM, qui en répond et où l'application est hébergée.",
  "leg.m.editeur": "Éditeur",
  "leg.m.publication": "Directeur de la publication",
  "leg.m.hebergeur": "Hébergeur",
  "leg.m.contact": "Contact",
  "leg.m.declaration": "Déclaration à l'autorité nationale de protection des données à caractère personnel",
  "leg.m.projet.t": "Réalisation",
  "leg.m.projet":
    "Application réalisée par l'équipe n° 2 du module Gestion de projet (4e année ING GL, Université Abderrahmane Mira de Béjaïa).",
  "leg.m.carte.t": "Fond de carte",
  "leg.m.carte": "© les contributeurs d'OpenStreetMap ; fond de carte Protomaps, gardé sur ce serveur.",
  "leg.m.textes.t": "Textes officiels",
  "leg.m.textes":
    "Les lois et décrets cités dans l'application viennent du Journal officiel de la République algérienne. En cas de différence, le Journal officiel fait foi.",

  // Politique de confidentialité (complète la notice de la suite 4, tâche 27).
  "leg.c.title": "Politique de confidentialité",
  "leg.c.lead": "Ce que CADM fait de vos données personnelles, en application de la loi n° 25-11 du 24 juillet 2025 (les numéros d'articles renvoient au texte modifié et complété par cette loi).",
  "leg.c.pro.t": "Comptes de la chaîne ORSEC",
  "leg.c.pro":
    "Pour les comptes créés par l'administrateur : nom, adresse électronique, téléphones, rôle, territoire et module. Pendant un plan déclenché, la position d'un agent ou d'un poste de commandement n'est suivie qu'avec l'accord de la personne, qu'elle peut retirer à tout moment ; les traces sont supprimées 30 jours après la levée du plan. Les fiches du plan ORSEC contiennent le nom, la fonction et les numéros des personnes à joindre.",
  "leg.c.journal.t": "Journal des actions",
  "leg.c.journal":
    "Chaque action faite dans l'application est inscrite au journal (qui, quoi, quand), sans adresse électronique. Le journal sert à contrôler l'usage de l'application ; il est gardé pendant la durée indiquée plus haut.",
  "leg.c.ia.t": "Décisions automatiques",
  "leg.c.ia":
    "Aucune décision ne vous concerne sur la seule base d'un traitement automatique (choix de l'application). L'intelligence artificielle de CADM tourne sur le serveur et ne fait que suggérer : une personne valide toujours.",
  "leg.c.securite.t": "Sécurité",
  "leg.c.securite":
    "Les mots de passe sont gardés sous une forme qui ne permet pas de les relire ; chaque compte ne voit que ce que son rôle et son territoire permettent ; chaque action est journalisée ; l'administrateur tient un registre des violations de données (art. 38).",
  "leg.c.transfert.t": "Hébergement et transfert à l'étranger",
  "leg.c.transfert":
    "Vos données sont gardées sur le serveur indiqué dans les mentions légales. L'application ne les envoie à aucun service étranger : le fond de carte, la traduction, la dictée et l'intelligence artificielle tournent sur ce serveur (art. 44).",
  "leg.google":
    "Exception à ce jour : l'écran télécharge des polices de caractères depuis les serveurs de Google (fonts.googleapis.com). Votre navigateur leur transmet alors son adresse IP.",
  "leg.c.mineurs.t": "Mineurs",
  "leg.c.mineurs": "L'inscription demande d'avoir 18 ans ou plus, ou l'accord de son représentant légal (art. 8).",
  "leg.c.reclamation.t": "Réclamation",
  "leg.c.reclamation":
    "Si votre demande de rectification ou d'effacement est refusée ou reste sans réponse dans les 10 jours, vous pouvez la porter devant l'autorité nationale de protection des données à caractère personnel (art. 35), chargée de recevoir les réclamations et les plaintes (art. 25).",
  "leg.c.declaration.t": "Déclaration",
  "leg.c.declaration": "Numéro de déclaration ou d'autorisation auprès de l'autorité nationale :",
  "leg.c.mesDonnees": "Voir et télécharger mes données",

  // Conditions d'utilisation.
  "leg.u.title": "Conditions d'utilisation",
  "leg.u.lead": "Les règles d'usage de CADM, pour les citoyens et pour les comptes de la chaîne ORSEC.",
  "leg.u.objet.t": "À quoi sert CADM",
  "leg.u.objet":
    "CADM aide les autorités à préparer et à conduire les plans ORSEC des communes et des wilayas. Il permet aux citoyens de signaler un danger, de suivre leurs signalements et de recevoir les alertes et les consignes de leur commune.",
  "leg.u.urgence.t": "En cas d'urgence",
  "leg.u.urgence":
    "CADM ne remplace pas les numéros d'urgence. En cas de danger immédiat, appelez la Protection civile au 14.",
  "leg.u.signalement.t": "Signalements",
  "leg.u.signalement":
    "Décrivez ce que vous voyez, sans exagérer. Chaque signalement est vérifié par une personne avant toute suite ; aucun délai de traitement n'est garanti.",
  "leg.u.abus.t": "Abus",
  "leg.u.abus":
    "Un compte qui envoie des signalements faux à répétition, des fausses alertes volontaires ou des propos injurieux ou menaçants peut être désactivé par l'administrateur, avec un motif. Il peut ensuite être réactivé.",
  "leg.u.compte.t": "Votre compte",
  "leg.u.compte":
    "Vos identifiants sont personnels : ne les prêtez pas. Les comptes de la chaîne ORSEC sont créés par l'administrateur avec un mot de passe de départ, à changer dans « Mon profil » dès la première connexion. Chaque compte ne voit que ce que son rôle et son territoire permettent, et chaque action est inscrite au journal.",
  "leg.u.alertes.t": "Alertes et consignes",
  "leg.u.alertes":
    "Les alertes et les consignes viennent des autorités. Sur place, suivez d'abord les instructions des services de secours.",
  "leg.u.ia.t": "Aides automatiques",
  "leg.u.ia":
    "La traduction, la dictée, l'analyse des photos et les propositions de l'intelligence artificielle sont des aides : relisez-les. Elles ne décident de rien.",
  "leg.u.dispo.t": "Disponibilité",
  "leg.u.dispo":
    "Le service peut être interrompu (panne du réseau, maintenance). Gardez toujours le 14 en tête pour les urgences.",
  "leg.u.textes.t": "Textes applicables",
  "leg.u.textes":
    "Plans ORSEC : décret exécutif n° 19-59 du 2 février 2019 et loi n° 24-04 du 26 février 2024. Données personnelles : loi n° 25-11 du 24 juillet 2025.",

  // Cookies et stockage du navigateur.
  "leg.k.title": "Cookies et stockage dans le navigateur",
  "leg.k.lead": "CADM ne dépose aucun cookie : ni publicité, ni mesure d'audience.",
  "leg.k.stock.t": "Ce que votre navigateur garde",
  "leg.k.stock":
    "Quelques éléments restent dans le stockage de votre navigateur, sur votre appareil. Seul le jeton de connexion est envoyé, au serveur de CADM, avec chaque demande.",
  "leg.k.jeton":
    "Jeton de connexion : pour la durée de l'onglet, ou jusqu'à la déconnexion si vous cochez « Se souvenir de moi » ou « Rester connecté ».",
  "leg.k.reglages": "Vos réglages : langue, thème clair ou sombre, menu replié, son des alertes, langue de la dictée, bandeau « Installer l'appli » fermé.",
  "leg.k.commune": "La commune choisie pour les consignes.",
  // Suite 11, tâche 86 : signalements faits sans réseau, gardés jusqu'à leur envoi.
  "leg.k.fileSignalements":
    "Un signalement fait sans réseau (avec sa photo), gardé sur ce téléphone jusqu'à son envoi, puis effacé. Il est aussi effacé à la déconnexion.",
  "leg.k.brouillon":
    "Le signalement que vous êtes en train d'écrire (sans la photo), pour ne pas le perdre si le réseau coupe. Il est effacé dès l'envoi.",
  "leg.k.position":
    "Votre accord pour utiliser la position de l'appareil (zones interdites) : pour l'onglet sans compte, pour votre compte une fois connecté. Cette position n'est pas envoyée au serveur.",
  "leg.k.notif": "Le numéro de la dernière alerte déjà sonnée, pour ne pas la faire sonner deux fois.",
  "leg.k.agent":
    "Pour les agents : les positions en attente d'envoi, effacées une fois envoyées. Pour tous les comptes : les dernières données lues et les actions faites sans réseau, gardées pour travailler hors ligne, effacées à la déconnexion ou au changement de compte.",
  "leg.k.copie": "Une copie des pages de l'application, pour l'ouvrir sans réseau. Les données du serveur n'y sont jamais gardées.",
  "leg.k.autres.t": "Autres sites",
  "leg.k.effacer.t": "Comment les effacer",
  "leg.k.effacer":
    "Déconnectez-vous : le jeton et les données gardées pour les agents sont effacés. Pour tout effacer, videz les données de ce site dans les réglages de votre navigateur.",
};

export const LEG_AR: Record<string, string> = {
  "leg.nav": "معلومات قانونية",
  "leg.lien.mentions": "البيانات القانونية",
  "leg.lien.confidentialite": "الخصوصية",
  "leg.lien.conditions": "شروط الاستعمال",
  "leg.lien.cookies": "ملفات تعريف الارتباط",
  "leg.retour": "العودة إلى الصفحة الرئيسية",
  "leg.maj": "آخر تحديث: {d}",
  "leg.charger": "تعذّر تحميل إعدادات هذه الصفحة: أعد المحاولة لاحقًا.",
  "leg.param.title": "الصفحات القانونية",
  "leg.param.lead": "تُعرض في البيانات القانونية وسياسة الخصوصية. الحقل الفارغ يظهر فيها « يحدّده المسؤول الإداري ».",

  "leg.m.title": "البيانات القانونية",
  "leg.m.lead": "من ينشر CADM، ومن يتحمّل مسؤوليته، وأين يُستضاف التطبيق.",
  "leg.m.editeur": "الناشر",
  "leg.m.publication": "مدير النشر",
  "leg.m.hebergeur": "المستضيف",
  "leg.m.contact": "جهة الاتصال",
  "leg.m.declaration": "التصريح لدى السلطة الوطنية لحماية المعطيات ذات الطابع الشخصي",
  "leg.m.projet.t": "الإنجاز",
  "leg.m.projet":
    "تطبيق أنجزه الفريق رقم 2 في مقياس تسيير المشاريع (السنة الرابعة هندسة، هندسة البرمجيات، جامعة عبد الرحمان ميرة ببجاية).",
  "leg.m.carte.t": "الخريطة الأساسية",
  "leg.m.carte": "© المساهمون في OpenStreetMap؛ خريطة أساسية من Protomaps محفوظة على هذا الخادم.",
  "leg.m.textes.t": "النصوص الرسمية",
  "leg.m.textes":
    "القوانين والمراسيم المذكورة في التطبيق مأخوذة من الجريدة الرسمية للجمهورية الجزائرية. وفي حال وجود اختلاف، يُعتمد نص الجريدة الرسمية.",

  "leg.c.title": "سياسة الخصوصية",
  "leg.c.lead": "ما يفعله CADM بمعطياتك الشخصية، تطبيقًا للقانون رقم 25-11 المؤرخ في 24 يوليو 2025 (تشير أرقام المواد إلى النص المعدَّل والمتمَّم بهذا القانون).",
  "leg.c.pro.t": "حسابات سلسلة ORSEC",
  "leg.c.pro":
    "بالنسبة للحسابات التي ينشئها المسؤول الإداري: الاسم، والبريد الإلكتروني، وأرقام الهاتف، والدور، والإقليم، والوحدة. أثناء مخطط مُفعَّل، لا يُتابَع موقع العون أو مركز القيادة إلا بموافقة الشخص، ويمكنه سحبها في أي وقت؛ وتُحذف الآثار بعد 30 يومًا من رفع المخطط. وتتضمن بطاقات مخطط ORSEC اسم الأشخاص الواجب الاتصال بهم ووظيفتهم وأرقامهم.",
  "leg.c.journal.t": "سجل العمليات",
  "leg.c.journal":
    "تُدوَّن كل عملية تتم في التطبيق في السجل (من، ماذا، متى)، دون البريد الإلكتروني. يُستعمل السجل لمراقبة استعمال التطبيق، ويُحتفظ به طوال المدة المذكورة أعلاه.",
  "leg.c.ia.t": "القرارات الآلية",
  "leg.c.ia":
    "لا يُتخذ أي قرار يخصك على أساس معالجة آلية وحدها (اختيار من التطبيق). يعمل الذكاء الاصطناعي لـ CADM على الخادم ولا يقدّم إلا اقتراحات: يصادق عليها شخص دائمًا.",
  "leg.c.securite.t": "الأمن",
  "leg.c.securite":
    "تُحفظ كلمات المرور بشكل لا يسمح بقراءتها؛ ولا يرى كل حساب إلا ما يسمح به دوره وإقليمه؛ وتُسجَّل كل عملية؛ ويمسك المسؤول الإداري سجلًا لانتهاكات المعطيات (المادة 38).",
  "leg.c.transfert.t": "الاستضافة والنقل إلى الخارج",
  "leg.c.transfert":
    "تُحفظ معطياتك على الخادم المذكور في البيانات القانونية. ولا يرسلها التطبيق إلى أي خدمة أجنبية: الخريطة الأساسية والترجمة والإملاء والذكاء الاصطناعي تعمل كلها على هذا الخادم (المادة 44).",
  "leg.google":
    "استثناء حاليًا: تُحمّل الشاشة خطوطًا من خوادم Google ‏(fonts.googleapis.com)، فيُرسل متصفحك إليها عنوان IP الخاص به.",
  "leg.c.mineurs.t": "القُصّر",
  "leg.c.mineurs": "يشترط التسجيل بلوغ 18 سنة أو أكثر، أو موافقة الممثل الشرعي (المادة 8).",
  "leg.c.reclamation.t": "التظلّم",
  "leg.c.reclamation":
    "إذا رُفض طلبك للتصحيح أو المسح أو لم يُردّ عليه خلال 10 أيام، يمكنك رفعه إلى السلطة الوطنية لحماية المعطيات ذات الطابع الشخصي (المادة 35)، المكلفة بتلقي الاحتجاجات والطعون والشكاوى (المادة 25).",
  "leg.c.declaration.t": "التصريح",
  "leg.c.declaration": "رقم التصريح أو الترخيص لدى السلطة الوطنية:",
  "leg.c.mesDonnees": "عرض معطياتي وتنزيلها",

  "leg.u.title": "شروط الاستعمال",
  "leg.u.lead": "قواعد استعمال CADM، للمواطنين ولحسابات سلسلة ORSEC.",
  "leg.u.objet.t": "الغرض من CADM",
  "leg.u.objet":
    "يساعد CADM السلطات على إعداد مخططات ORSEC للبلديات والولايات وتسييرها. ويتيح للمواطنين الإبلاغ عن خطر، ومتابعة بلاغاتهم، وتلقي إنذارات بلديتهم وتعليماتها.",
  "leg.u.urgence.t": "في حالة الطوارئ",
  "leg.u.urgence": "لا يعوّض CADM أرقام الطوارئ. في حالة خطر وشيك، اتصل بالحماية المدنية على الرقم 14.",
  "leg.u.signalement.t": "البلاغات",
  "leg.u.signalement":
    "صِف ما تراه دون مبالغة. يتحقق شخص من كل بلاغ قبل أي إجراء؛ ولا يُضمن أي أجل للمعالجة.",
  "leg.u.abus.t": "التجاوزات",
  "leg.u.abus":
    "يمكن للمسؤول الإداري تعطيل حساب يرسل بلاغات كاذبة متكررة، أو إنذارات كاذبة عمدًا، أو عبارات مسيئة أو تهديدية، مع ذكر السبب. ويمكن إعادة تفعيله بعد ذلك.",
  "leg.u.compte.t": "حسابك",
  "leg.u.compte":
    "معرّفاتك شخصية: لا تُعِرها لأحد. ينشئ المسؤول الإداري حسابات سلسلة ORSEC بكلمة مرور أولية، يجب تغييرها في « ملفي الشخصي » عند أول دخول. ولا يرى كل حساب إلا ما يسمح به دوره وإقليمه، وتُسجَّل كل عملية في السجل.",
  "leg.u.alertes.t": "الإنذارات والتعليمات",
  "leg.u.alertes": "تصدر الإنذارات والتعليمات عن السلطات. وفي عين المكان، اتبع أولًا تعليمات مصالح الإسعاف.",
  "leg.u.ia.t": "المساعدات الآلية",
  "leg.u.ia":
    "الترجمة والإملاء وتحليل الصور واقتراحات الذكاء الاصطناعي مجرد مساعدات: راجِعها. فهي لا تقرر شيئًا.",
  "leg.u.dispo.t": "التوفر",
  "leg.u.dispo": "قد تنقطع الخدمة (انقطاع الشبكة، الصيانة). احفظ دائمًا الرقم 14 للطوارئ.",
  "leg.u.textes.t": "النصوص المطبقة",
  "leg.u.textes":
    "مخططات ORSEC: المرسوم التنفيذي رقم 19-59 المؤرخ في 2 فبراير 2019 والقانون رقم 24-04 المؤرخ في 26 فبراير 2024. المعطيات الشخصية: القانون رقم 25-11 المؤرخ في 24 يوليو 2025.",

  "leg.k.title": "ملفات تعريف الارتباط والتخزين في المتصفح",
  "leg.k.lead": "لا يضع CADM أي ملف تعريف ارتباط: لا إشهار ولا قياس للجمهور.",
  "leg.k.stock.t": "ما يحفظه متصفحك",
  "leg.k.stock":
    "تبقى بعض العناصر في تخزين متصفحك، على جهازك. ولا يُرسل منها إلا رمز الدخول، إلى خادم CADM، مع كل طلب.",
  "leg.k.jeton": "رمز الدخول: طوال مدة علامة التبويب، أو حتى الخروج إذا اخترت « تذكرني » أو « البقاء متصلًا ».",
  "leg.k.reglages": "إعداداتك: اللغة، المظهر الفاتح أو الداكن، القائمة المطوية، صوت الإنذارات، لغة الإملاء، إغلاق شريط « ثبّت التطبيق ».",
  "leg.k.commune": "البلدية المختارة للتعليمات.",
  "leg.k.fileSignalements": "بلاغ أُنجز دون شبكة (مع صورته)، محفوظ في هذا الهاتف حتى إرساله، ثم يُمسح. ويُمسح أيضا عند الخروج من الحساب.",
  "leg.k.brouillon": "البلاغ الذي تكتبونه (دون الصورة)، حتى لا يضيع إذا انقطعت الشبكة. يُمسح فور الإرسال.",
  "leg.k.position":
    "موافقتك على استعمال موقع الجهاز (المناطق المحظورة): لعلامة التبويب دون حساب، ولحسابك بعد الدخول. ولا يُرسل هذا الموقع إلى الخادم.",
  "leg.k.notif": "رقم آخر إنذار رنّ من قبل، حتى لا يرنّ مرتين.",
  "leg.k.agent":
    "بالنسبة للأعوان: المواقع التي تنتظر الإرسال، وتُحذف بعد إرسالها. بالنسبة لكل الحسابات: آخر المعطيات المقروءة والإجراءات المنجزة دون شبكة، محفوظة للعمل دون اتصال، وتُحذف عند الخروج أو عند تغيير الحساب.",
  "leg.k.copie": "نسخة من صفحات التطبيق لفتحه دون شبكة. لا تُحفظ فيها معطيات الخادم أبدًا.",
  "leg.k.autres.t": "مواقع أخرى",
  "leg.k.effacer.t": "كيف تمسحها",
  "leg.k.effacer":
    "اخرج من حسابك: يُمسح رمز الدخول والمعطيات المحفوظة للأعوان. ولمسح كل شيء، امسح بيانات هذا الموقع من إعدادات متصفحك.",
};
