// Module 1 : secours, sauvetage et évacuation (Protection civile). C'est le module qui reçoit les signalements, dirige
// les secours sur place et demande l'aide des autres modules.
import { tx } from "../guideContenu";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(1);

export const MODULE_1: ModuleGuide = {
  numero: 1,
  mission: tx(
    "La Protection civile reçoit seule les signalements des citoyens. Elle vérifie, part en premier, recherche et secourt les victimes, les évacue vers les établissements de santé et dirige le poste de commandement sur les lieux. Les autres modules agissent à sa demande.",
    "الحماية المدنية وحدها تتلقى بلاغات المواطنين. تتحقق منها، وتنطلق أولا، وتبحث عن الضحايا وتنجدهم وتجليهم نحو المؤسسات الاستشفائية، وتقود مركز القيادة في عين المكان. وتتدخل المقاييس الأخرى بطلب منها.",
  ),
  fiches: {
    // ------------------------------------------------------------------------------------------------ agent
    agent: {
      court: tx("Partir, secourir, rendre compte", "الانطلاق، النجدة، تقديم التقرير"),
      mission: tx(
        "Vous êtes sur le terrain. Votre PCO vous affecte à une intervention. Vous dites où vous en êtes, vous secourez, vous prévenez si la situation s'aggrave et vous envoyez votre compte rendu.",
        "أنتم في الميدان. يكلفكم PCO بتدخل. تبيّنون أين وصلتم، وتقومون بالنجدة، وتنبّهون إذا تفاقم الوضع، وترسلون تقريركم.",
      ),
      demo: ["agent.m1.elkseur@cadm.dz"],
      moments: {
        avant: [
          {
            titre: tx("Dites si vous êtes disponible", "بيّنوا إن كنتم متاحين"),
            ou: tx("Accueil", "الرئيسية"),
            texte: tx(
              "Le bouton vert « Disponible » veut dire que votre PCO peut vous envoyer. Touchez-le pour passer en « Indisponible » (congé, maladie), et remettez-le à votre retour.",
              "الزر الأخضر « متاح » يعني أن PCO يمكنه إرسالكم. المسوه لتصبحوا « غير متاح » (عطلة، مرض)، وأعيدوه عند عودتكم.",
            ),
            capture: cap("agent-accueil", "Accueil de l'agent : le bouton de disponibilité et ses deux accès", "الصفحة الرئيسية للعون: زر الجاهزية ومدخلاه"),
          },
          {
            titre: tx("Vérifiez vos numéros de téléphone", "تحققوا من أرقام هاتفكم"),
            ou: tx("Bouton rond avec vos initiales, en haut › Mon profil", "الزر الدائري بالحروف الأولى لاسمكم في الأعلى › ملفي الشخصي"),
            texte: tx(
              "Votre PCO vous appelle sur ces deux numéros. Corrigez-les s'ils ont changé, puis « Enregistrer ». Vous changez aussi votre mot de passe ici.",
              "يتصل بكم PCO على هذين الرقمين. صححوهما إذا تغيّرا ثم « تسجيل ». ويمكنكم أيضا تغيير كلمة المرور هنا.",
            ),
          },
        ],
        alerte: [
          {
            titre: tx("Une mission arrive : touchez « Je pars »", "وصلت مهمة: المسوا « أنا في الطريق »"),
            ou: tx("Accueil", "الرئيسية"),
            texte: tx(
              "Une fenêtre rouge s'ouvre et l'accueil montre votre mission en premier. « Je pars » suffit : votre PCO voit aussitôt que vous êtes en route.",
              "تفتح نافذة حمراء وتعرض الصفحة الرئيسية مهمتكم أولا. يكفي « أنا في الطريق »: يرى PCO فورا أنكم في الطريق.",
            ),
            capture: cap("agent-mission", "La mission du moment, avec un seul grand bouton", "المهمة الحالية مع زر كبير واحد"),
          },
          {
            titre: tx("Suivez la mission pas à pas", "تابعوا المهمة خطوة بخطوة"),
            ou: tx("Menu › Mes tâches", "القائمة › مهامي"),
            texte: tx(
              "Vous y trouvez la description, la gravité, « Ouvrir la position sur la carte » et le numéro de votre PCO. Un seul bouton avance avec vous : « Je pars », « Je suis sur place », « Terminer la tâche ».",
              "تجدون الوصف والخطورة و« فتح الموقع على الخريطة » ورقم PCO. زر واحد يتقدم معكم: « أنا في الطريق »، « أنا في عين المكان »، « إنهاء المهمة ».",
            ),
            capture: cap("agent-taches", "Une mission dans « Mes tâches » : alerter, avancer, rendre compte", "مهمة في « مهامي »: التنبيه، التقدم، التقرير"),
            aSavoir: tx(
              "Une seule mission à la fois : tant que vous n'avez pas terminé, on ne peut pas vous en donner une autre.",
              "مهمة واحدة في كل مرة: ما لم تنهوها، لا يمكن تكليفكم بأخرى.",
            ),
          },
          {
            titre: tx("Secourez et évacuez les victimes", "أنجدوا الضحايا وأجلوهم"),
            texte: tx(
              "Votre mission dans le plan ORSEC : chercher, secourir et évacuer les victimes vers les établissements de santé. Donnez les nombres dans votre compte rendu, jamais les noms.",
              "مهمتكم في مخطط ORSEC: البحث عن الضحايا وإنقاذهم وإجلاؤهم نحو المؤسسات الاستشفائية. اذكروا الأعداد في تقريركم، ولا تذكروا الأسماء أبدا.",
            ),
          },
          {
            titre: tx("Ça s'aggrave : alertez votre PCO", "الوضع يتفاقم: نبّهوا PCO"),
            ou: tx("Mes tâches › Alerter mon PCO", "مهامي › تنبيه PCO الخاص بي"),
            texte: tx(
              "Choisissez « Très grave » ou « Hors de contrôle », touchez une phrase prête (« Victimes sur place », « Accès bloqué »…) ou dictez, puis « Envoyer l'alerte au PCO ». Une sirène sonne chez lui.",
              "اختاروا « خطير جداً » أو « خارج السيطرة »، والمسوا جملة جاهزة أو أملوا كلامكم، ثم « إرسال التنبيه إلى PCO ». تنطلق صفارة عنده.",
            ),
            capture: cap("agent-alerter", "L'alerte au PCO, avec des phrases toutes prêtes", "التنبيه إلى PCO مع جمل جاهزة"),
          },
          {
            titre: tx("Envoyez votre compte rendu", "أرسلوا تقريركم"),
            ou: tx("Mes tâches › Compte rendu", "مهامي › التقرير"),
            texte: tx(
              "Touchez les phrases qui conviennent (« Zone sécurisée », « Victimes prises en charge »…), complétez à la voix, puis « Envoyer le compte rendu ». Finissez par « Terminer la tâche » : vous redevenez libre.",
              "المسوا الجمل المناسبة، وأكملوا بالصوت، ثم « إرسال التقرير ». وانتهوا بـ« إنهاء المهمة »: تصبحون متفرغين من جديد.",
            ),
          },
        ],
        plan: [
          {
            titre: tx("Le plan est déclenché : répondez à l'appel", "تم تفعيل المخطط: ردوا على الاستدعاء"),
            ou: tx("Menu › Appels", "القائمة › الاستدعاءات"),
            texte: tx(
              "« Je confirme ma participation » ou « Je suis indisponible ». Répondez vite : sans réponse, vous recevez un rappel et votre PCO voit votre nom dans sa liste.",
              "« أؤكد مشاركتي » أو « أنا غير متاح ». أجيبوا بسرعة: دون رد، تتلقون تذكيرا ويظهر اسمكم في قائمة PCO.",
            ),
            capture: cap("agent-appels", "L'appel du plan, avec les deux réponses", "استدعاء المخطط مع الجوابين"),
          },
          {
            titre: tx("Laissez voir votre position", "اسمحوا برؤية موقعكم"),
            ou: tx("Bandeau bleu, en haut", "الشريط الأزرق في الأعلى"),
            texte: tx(
              "Pendant le plan, « Donner mon accord GPS » envoie votre position. Sans GPS, « Choisir ma position sur la carte ». Votre PCO et votre PCF savent ainsi qui est le plus près.",
              "أثناء المخطط، يرسل « إعطاء موافقتي على تحديد الموقع » موقعكم. ودون GPS، « اختيار موقعي على الخريطة ». هكذا يعرف PCO وPCF من هو الأقرب.",
            ),
            aSavoir: tx(
              "Seulement pendant le service. Vous retirez votre accord quand vous voulez, et les traces sont supprimées 30 jours après la levée du plan.",
              "أثناء الخدمة فقط. يمكنكم سحب موافقتكم متى شئتم، وتُحذف الآثار بعد 30 يوما من رفع المخطط.",
            ),
          },
          {
            titre: tx("Surveillez une zone à risque", "راقبوا منطقة خطر"),
            ou: tx("Menu › Mes tâches", "القائمة › مهامي"),
            texte: tx(
              "Votre PCO peut aussi vous envoyer sur une zone : surveiller, évaluer les dégâts, signaler l'évolution. Choisissez le constat (« Situation stable », « Situation qui s'aggrave »…), envoyez, puis « Mission faite ».",
              "يمكن لـ PCO أيضا إرسالكم إلى منطقة: المراقبة، تقييم الأضرار، الإبلاغ عن التطور. اختاروا المعاينة وأرسلوها، ثم « المهمة منجزة ».",
            ),
          },
          {
            titre: tx("Pas de réseau ? Continuez", "لا توجد شبكة؟ واصلوا"),
            texte: tx(
              "Vos tâches restent lisibles et ce que vous faites est gardé sur le téléphone : tout part seul au retour du réseau. Pour une urgence, appelez votre PCO : son numéro est sous la mission.",
              "تبقى مهامكم مقروءة وما تقومون به محفوظ في الهاتف: يُرسل كل شيء وحده عند عودة الشبكة. وفي حالة الاستعجال، اتصلوا بـ PCO: رقمه أسفل المهمة.",
            ),
          },
        ],
        apres: [
          {
            titre: tx("Terminez votre mission", "أنهوا مهمتكم"),
            ou: tx("Menu › Mes tâches", "القائمة › مهامي"),
            texte: tx(
              "Vérifiez que chaque mission est terminée et que son compte rendu est parti : votre PCF s'en sert pour le compte rendu du module. Remettez-vous « Disponible » quand vous êtes prêt.",
              "تأكدوا من أن كل مهمة منتهية وأن تقريرها أُرسل: يعتمد عليها PCF في تقرير المقياس. وعودوا إلى « متاح » عندما تكونون جاهزين.",
            ),
          },
        ],
      },
      limites: [
        tx("Vous ne confirmez pas les signalements : c'est votre PCO.", "لا تؤكدون البلاغات: هذا دور PCO."),
        tx("Vous ne demandez pas de renfort vous-même : vous alertez votre PCO, qui le demande.", "لا تطلبون التعزيز بأنفسكم: تنبّهون PCO، وهو من يطلبه."),
      ],
    },

    // ------------------------------------------------------------------------------------------------ PCO
    pco: {
      court: tx("Vérifier, lancer les secours, diriger sur place", "التحقق، إطلاق الإغاثة، القيادة في الميدان"),
      mission: tx(
        "Vous êtes le premier à voir chaque signalement. Vous dites s'il est vrai, vous envoyez vos agents, vous demandez ce qui manque et vous tenez votre PCF au courant. Pendant le plan, vous tenez le poste de commandement sur les lieux : votre directeur le dirige (décret 19-59, art. 38), et vous le dirigez par délégation quand il n'y est pas.",
        "أنتم أول من يرى كل بلاغ. تحددون إن كان صحيحا، وترسلون أعوانكم، وتطلبون ما ينقص، وتُبقون PCF على علم. وأثناء المخطط، تتولون مركز القيادة في عين المكان: يقوده مديركم (المرسوم 19-59، المادة 38)، وتقودونه بتفويض منه في غيابه.",
      ),
      demo: ["resp.m1.elkseur@cadm.dz"],
      moments: {
        avant: [
          {
            titre: tx("Voyez qui est disponible", "اطّلعوا على المتاحين"),
            ou: tx("Menu › Mon équipe", "القائمة › فريقي"),
            texte: tx(
              "« Agents » montre qui est disponible, en mission ou indisponible, avec son téléphone. « Moyens » montre les véhicules et le matériel, et ce qui est à contrôler.",
              "تعرض « الأعوان » من هو متاح أو في مهمة أو غير متاح، مع هاتفه. وتعرض « الوسائل » المركبات والعتاد وما يجب مراقبته.",
            ),
            capture: cap("pco-agents", "Les agents du module et leur état", "أعوان المقياس وحالتهم"),
          },
          {
            titre: tx("Mettez une zone à risque sous surveillance", "ضعوا منطقة خطر تحت المراقبة"),
            ou: tx("Menu › Zones › Zones surveillées", "القائمة › المناطق › المناطق المراقبة"),
            texte: tx(
              "Ouvrez la zone, choisissez « Surveillée » et un motif, puis « Enregistrer le nouvel état ». « Envoyer des agents » donne une mission sur cette zone. Pour en fermer l'accès, vous le demandez au module 2 : c'est lui qui ferme.",
              "افتحوا المنطقة، واختاروا « مراقبة » وسببا، ثم « تسجيل الحالة الجديدة ». يعطي « إرسال أعوان » مهمة على هذه المنطقة. ولغلق الدخول إليها، تطلبون ذلك من المقياس 2: هو من يغلق.",
            ),
            capture: cap("pco-zone", "Une zone à risque et le changement de son état", "منطقة خطر وتغيير حالتها"),
          },
        ],
        alerte: [
          {
            titre: tx("Un signalement arrive", "وصول بلاغ"),
            ou: tx("Menu › Alertes", "القائمة › التنبيهات"),
            texte: tx(
              "Il s'affiche tout seul, avec une sirène s'il est urgent. L'onglet « À vérifier » contient ce qui attend votre réponse. « Détail » donne le lieu, la photo et le nombre de personnes concernées.",
              "يظهر وحده، مع صفارة إذا كان مستعجلا. يضم تبويب « للتحقق » ما ينتظر ردكم. ويعطي « التفاصيل » المكان والصورة وعدد الأشخاص المعنيين.",
            ),
            capture: cap("pco-alertes", "Un signalement à vérifier : confirmer, rejeter ou voir le détail", "بلاغ للتحقق: التأكيد أو الرفض أو عرض التفاصيل"),
          },
          {
            titre: tx("Aidez-vous de la photo", "استعينوا بالصورة"),
            ou: tx("Alertes › Détail", "التنبيهات › التفاصيل"),
            texte: tx(
              "S'il y a une photo, l'IA dit ce qu'elle y voit et prévient quand cela ne correspond pas au type choisi par le citoyen. Vous corrigez le type d'un clic, ou vous ne changez rien.",
              "إذا وُجدت صورة، يبين الذكاء الاصطناعي ما يراه فيها وينبّه عندما لا يطابق النوع الذي اختاره المواطن. تصححون النوع بنقرة، أو لا تغيّرون شيئا.",
            ),
            capture: cap("pco-photo", "Le citoyen signale un feu, la photo montre une inondation", "يبلّغ المواطن عن حريق والصورة تُظهر فيضانا"),
            aSavoir: tx(
              "L'IA se trompe parfois : elle aide à vérifier, elle ne confirme jamais à votre place.",
              "يخطئ الذكاء الاصطناعي أحيانا: يساعد على التحقق، ولا يؤكد مكانكم أبدا.",
            ),
          },
          {
            titre: tx("Vraie ou fausse alerte ?", "إنذار حقيقي أم كاذب؟"),
            ou: tx("Alertes › Confirmer ou Rejeter", "التنبيهات › تأكيد أو رفض"),
            texte: tx(
              "Choisissez la gravité (Faible, Modérée, Grave, Critique) : elle n'est jamais choisie d'avance. Puis confirmez. Pour une fausse alerte, dites si c'est une erreur de bonne foi ou une fausse alerte volontaire ; un motif est obligatoire et le citoyen le voit. Plusieurs signalements de la même catastrophe arrivent sur une seule carte : sortez celui qui parle d'autre chose.",
              "اختاروا الخطورة (ضعيفة، متوسطة، خطيرة، حرجة): لا تُختار مسبقا أبدا. ثم أكدوا. وفي حالة الإنذار الكاذب، حددوا إن كان خطأ بحسن نية أو إنذارا كاذبا عمدا؛ السبب إجباري ويراه المواطن. تصل بلاغات الكارثة نفسها في بطاقة واحدة: أخرجوا البلاغ الذي يخص أمرا آخر.",
            ),
            capture: cap("pco-confirmer", "La gravité est obligatoire avant de confirmer", "الخطورة إجبارية قبل التأكيد"),
            aSavoir: tx(
              "Dès que vous confirmez, les modules prévus pour ce type de catastrophe sont prévenus et se préparent. Ils ne partent que si vous le demandez.",
              "بمجرد التأكيد، تُبلَّغ المقاييس المقررة لهذا النوع من الكوارث وتستعد. ولا تنطلق إلا إذا طلبتم ذلك.",
            ),
          },
          {
            titre: tx("Lancez l'intervention", "أطلقوا التدخل"),
            ou: tx("Alertes › Pris en charge › Détail", "التنبيهات › تم التكفل بها › التفاصيل"),
            texte: tx(
              "« Lancer l'intervention », puis cochez vos agents disponibles. Vous hésitez ? « Préparer une proposition » : l'IA propose des agents proches, des tâches et des renforts. Rien ne part sans votre validation.",
              "« إطلاق التدخل »، ثم اختاروا أعوانكم المتاحين. هل أنتم مترددون؟ « إعداد اقتراح »: يقترح الذكاء الاصطناعي أعوانا قريبين ومهام وتعزيزات. لا ينطلق شيء دون مصادقتكم.",
            ),
            capture: cap("pco-lancer", "Un signalement confirmé, prêt pour l'intervention", "بلاغ مؤكد جاهز للتدخل"),
          },
          {
            titre: tx("Suivez l'intervention", "تابعوا التدخل"),
            ou: tx("Menu › Interventions", "القائمة › التدخلات"),
            texte: tx(
              "Vous voyez l'étape de chaque agent et l'état de chaque renfort. Tout se fait en bas de la fenêtre : demander des renforts, affecter des agents, demander des agents et moyens en plus, déclarer hors de contrôle. « Clôturer » est dans « Plus d'actions ».",
              "ترون مرحلة كل عون وحالة كل تعزيز. كل شيء في أسفل النافذة: طلب تعزيزات، تكليف أعوان، طلب أعوان ووسائل إضافية، الإعلان عن الخروج عن السيطرة. و« إغلاق » داخل « إجراءات أخرى ».",
            ),
            capture: cap("pco-intervention", "L'intervention, ses agents, ses renforts et ses actions", "التدخل وأعوانه وتعزيزاته وإجراءاته"),
          },
          {
            titre: tx("Il vous manque des agents ou des moyens", "ينقصكم أعوان أو وسائل"),
            ou: tx("Intervention › Agents et moyens en plus", "التدخل › أعوان ووسائل إضافية"),
            texte: tx(
              "Dites combien d'agents et quels moyens de votre module il vous faut, avec un motif. Votre PCF choisit les agents par leur nom et les envoie.",
              "حددوا عدد الأعوان والوسائل التي تحتاجونها من مقياسكم، مع السبب. يختار PCF الأعوان بأسمائهم ويرسلهم.",
            ),
            capture: cap("pco-demande-interne", "La demande d'agents et de moyens à votre PCF", "طلب الأعوان والوسائل من PCF"),
          },
          {
            titre: tx("Il vous faut un autre module", "تحتاجون إلى مقياس آخر"),
            ou: tx("Intervention › Demander des renforts", "التدخل › طلب تعزيزات"),
            texte: tx(
              "Choisissez le module, la mission, l'urgence et le lieu de rendez-vous. Le chemin est toujours le même : vous, votre PCF, puis le PCF du module demandé, qui envoie ses agents. Vous suivez la réponse dans l'intervention.",
              "اختاروا المقياس والمهمة ودرجة الاستعجال ومكان اللقاء. المسار واحد دائما: أنتم، ثم PCF الخاص بكم، ثم PCF المقياس المطلوب الذي يرسل أعوانه. وتتابعون الرد داخل التدخل.",
            ),
            capture: cap("pco-renfort", "Seuls les modules prévus pour ce type de catastrophe sont proposés", "تُعرض فقط المقاييس المقررة لهذا النوع من الكوارث"),
            aSavoir: tx(
              "Si votre PCF ne répond pas après 3 relances, la demande part toute seule au module demandé.",
              "إذا لم يرد PCF بعد 3 تذكيرات، يُرسل الطلب تلقائيا إلى المقياس المطلوب.",
            ),
          },
          {
            titre: tx("Tracez le périmètre de sécurité", "ارسموا محيط الأمن"),
            ou: tx("Menu › Coordination de l'intervention", "القائمة › تنسيق التدخل"),
            texte: tx(
              "Ouvrez l'alerte, choisissez le rayon et une consigne, déplacez le centre en touchant la carte si besoin, puis « Enregistrer le périmètre ». Tous les modules engagés sont prévenus.",
              "افتحوا التنبيه، واختاروا نصف القطر وتعليمة، وانقلوا المركز بلمس الخريطة عند الحاجة، ثم « تسجيل المحيط ». تُبلَّغ كل المقاييس المشاركة.",
            ),
            capture: cap("pco-perimetre", "Le périmètre de sécurité sur la carte et ses consignes", "محيط الأمن على الخريطة وتعليماته"),
          },
          {
            titre: tx("Parlez aux modules engagés", "تواصلوا مع المقاييس المشاركة"),
            ou: tx("Coordination de l'intervention › Messages", "تنسيق التدخل › الرسائل"),
            texte: tx(
              "Choisissez le type de message, touchez une phrase prête ou dictez, puis envoyez à tous ou à certains modules. Tout le monde lit le même fil.",
              "اختاروا نوع الرسالة، والمسوا جملة جاهزة أو أملوا، ثم أرسلوها إلى الجميع أو إلى بعض المقاييس. يقرأ الجميع نفس الخيط.",
            ),
            capture: cap("pco-messages", "Les messages entre la Protection civile et les modules engagés", "الرسائل بين الحماية المدنية والمقاييس المشاركة"),
          },
          {
            titre: tx("La situation vous dépasse", "الوضع يتجاوزكم"),
            ou: tx("Intervention › Hors de contrôle", "التدخل › خارج السيطرة"),
            texte: tx(
              "Choisissez la raison, puis « Déclarer hors de contrôle ». Votre PCF reçoit une alerte sonore : c'est lui qui demande le plan ORSEC au président de l'APC.",
              "اختاروا السبب، ثم « الإعلان عن الخروج عن السيطرة ». يتلقى PCF تنبيها صوتيا: هو من يطلب مخطط ORSEC من رئيس المجلس الشعبي البلدي.",
            ),
            capture: cap("pco-hors-controle", "Déclarer l'intervention hors de contrôle, avec un motif", "الإعلان عن خروج التدخل عن السيطرة مع السبب"),
          },
        ],
        plan: [
          {
            titre: tx("Entrez dans le plan", "ادخلوا إلى المخطط"),
            ou: tx("Accueil › Entrer", "الرئيسية › دخول"),
            texte: tx(
              "Le menu devient celui du plan : Terrain, Mon équipe, Coordination, Point de situation. « Sortir du plan » vous ramène à l'accueil.",
              "تصبح القائمة قائمة المخطط: الميدان، فريقي، التنسيق، تقرير الوضع. ويعيدكم « الخروج من المخطط » إلى الصفحة الرئيسية.",
            ),
            capture: cap("pco-entrer", "Le plan en cours sur l'accueil, avec « Entrer »", "المخطط الجاري في الصفحة الرئيسية مع زر « دخول »"),
          },
          {
            titre: tx("Installez votre tente", "انصبوا خيمتكم"),
            ou: tx("Terrain › Carte et postes › Installer la tente ici", "الميدان › الخريطة ومراكز القيادة › نصب الخيمة هنا"),
            texte: tx(
              "Donnez la position (GPS ou point sur la carte) et le type d'emplacement. Les PCO des modules engagés la voient et vous y rejoignent. Vous pouvez la déplacer, puis la fermer.",
              "حددوا الموقع (GPS أو نقطة على الخريطة) ونوع المكان. يراها PCO المقاييس المشاركة ويلتحقون بكم. ويمكنكم نقلها ثم غلقها.",
            ),
            capture: cap("pco-carte", "La carte du plan : tente du PCO, évacuation et suivi en direct", "خريطة المخطط: خيمة PCO والإخلاء والتتبع المباشر"),
          },
          {
            titre: tx("Vérifiez que vos agents ont répondu", "تحققوا من رد أعوانكم"),
            ou: tx("Mon équipe › Agents sans réponse", "فريقي › أعوان بلا رد"),
            texte: tx(
              "Vos agents sont appelés dès le déclenchement. Ici, vous voyez ceux qui n'ont pas répondu : relancez-les avec un message prêt, ou appelez-les.",
              "يُستدعى أعوانكم بمجرد التفعيل. ترون هنا من لم يرد: ذكّروهم برسالة جاهزة أو اتصلوا بهم.",
            ),
            capture: cap("pco-sans-reponse", "Les agents appelés qui n'ont pas encore répondu", "الأعوان المستدعون الذين لم يردوا بعد"),
          },
          {
            titre: tx("L'autorité décide une évacuation", "السلطة تقرر إخلاء"),
            ou: tx("Terrain › Évacuations", "الميدان › عمليات الإخلاء"),
            texte: tx(
              "Le bandeau rouge vous le dit : touchez « Accuser réception ». La fiche donne la zone, les consignes et les modules prévenus. Si l'évacuation ne se fait pas, « Signaler une évacuation non faite » prévient l'autorité.",
              "يُعلمكم الشريط الأحمر: المسوا « تأكيد الاستلام ». تعطي البطاقة المنطقة والتعليمات والمقاييس المبلَّغة. وإذا لم يتم الإخلاء، فإن « التبليغ عن إخلاء لم يُنفَّذ » يُعلم السلطة.",
            ),
            capture: cap("pco-evacuation", "Une évacuation décidée : zone, consignes et modules prévenus", "إخلاء مقرر: المنطقة والتعليمات والمقاييس المبلَّغة"),
            aSavoir: tx(
              "La Protection civile ne décide pas et ne propose pas l'évacuation : la décision revient au président de l'APC ou au wali.",
              "لا تقرر الحماية المدنية الإخلاء ولا تقترحه: القرار يعود لرئيس المجلس الشعبي البلدي أو الوالي.",
            ),
          },
          {
            titre: tx("Demandez une action précise à un module", "اطلبوا إجراء محددا من مقياس"),
            ou: tx("Coordination › Demandes de la PC", "التنسيق › طلبات الحماية المدنية"),
            texte: tx(
              "Choisissez le module, puis l'action dans sa liste (par exemple « Garder un couloir libre pour les véhicules de secours » pour le module 2). Votre PCF la transmet, le module répond « Faite » ou « Impossible ».",
              "اختاروا المقياس ثم الإجراء من قائمته (مثلا « إبقاء ممر حر لمركبات النجدة » للمقياس 2). يرسلها PCF، ويرد المقياس بأنها منجزة أو مستحيلة.",
            ),
            capture: cap("pco-demandes-pc", "Une action demandée au module 2, en attente du PCF", "إجراء مطلوب من المقياس 2 في انتظار PCF"),
          },
          {
            titre: tx("Envoyez le point de situation", "أرسلوا تقرير الوضع"),
            ou: tx("Point de situation › Envoyer un point de situation", "تقرير الوضع › إرسال تقرير وضع"),
            texte: tx(
              "Des chiffres (décès, blessés, disparus, sinistrés, hébergés), les moyens engagés et les besoins, puis « Envoyer au PCF ». Rien de nouveau ? « Rien de changé, renvoyer ». Le bandeau indique la fréquence attendue et le retard.",
              "أرقام (وفيات، جرحى، مفقودون، منكوبون، مؤوون)، والوسائل المستعملة والاحتياجات، ثم « إرسال إلى PCF ». لا جديد؟ « لا تغيير، إعادة الإرسال ». يبين الشريط الوتيرة المنتظرة والتأخر.",
            ),
            capture: cap("pco-point", "Le point de situation : des chiffres, jamais de noms", "تقرير الوضع: أرقام دون أسماء"),
            aSavoir: tx(
              "Votre point sert de référence à tout le plan. Le décret 19-59 (art. 39) demande de rendre compte régulièrement ; la fréquence est réglée dans l'application.",
              "تقريركم هو المرجع لكل المخطط. يطلب المرسوم 19-59 (المادة 39) تقديم التقارير بانتظام؛ والوتيرة مضبوطة في التطبيق.",
            ),
          },
        ],
        apres: [
          {
            titre: tx("Clôturez vos interventions", "أغلقوا تدخلاتكم"),
            ou: tx("Intervention › Plus d'actions › Clôturer (maîtrisée)", "التدخل › إجراءات أخرى › إغلاق (تحت السيطرة)"),
            texte: tx(
              "La clôture libère vos agents et les renforts. Vous pouvez dire quelles missions ont été utiles : cela améliore les prochaines propositions. Fermez aussi votre tente.",
              "يحرر الإغلاق أعوانكم والتعزيزات. ويمكنكم ذكر المهام المفيدة: يحسّن ذلك الاقتراحات القادمة. وأغلقوا خيمتكم أيضا.",
            ),
          },
          {
            titre: tx("Le plan passe en relèvement", "ينتقل المخطط إلى التعافي"),
            texte: tx(
              "La Protection civile est libérée : l'accueil indique que votre module n'est plus mobilisé, et les autres modules prennent la suite. Vous continuez à recevoir les signalements des citoyens.",
              "تُحرَّر الحماية المدنية: تبين الصفحة الرئيسية أن مقياسكم لم يعد معبأ، وتواصل المقاييس الأخرى العمل. وتستمرون في تلقي بلاغات المواطنين.",
            ),
          },
          {
            titre: tx("Entraînez-vous", "تدرّبوا"),
            ou: tx("Plan ORSEC › Plans d'exercice", "مخطط ORSEC › مخططات التمارين"),
            texte: tx(
              "Un exercice suit le même chemin que le réel, avec la mention [EXERCICE]. À la fin, « Notes d'exercice » montre la note du module et ce qui manquait.",
              "يتبع التمرين نفس مسار الواقع مع علامة التمرين. وفي النهاية، تعرض « نقاط التمارين » نقطة المقياس وما كان ينقص.",
            ),
          },
        ],
      },
      limites: [
        tx("Vous ne déclenchez pas le plan : votre PCF le demande, le président de l'APC ou le wali décide.", "لا تفعّلون المخطط: يطلبه PCF، ويقرر رئيس المجلس الشعبي البلدي أو الوالي."),
        tx("Vous n'envoyez pas les agents d'un autre module : c'est son PCF.", "لا ترسلون أعوان مقياس آخر: هذا دور PCF الخاص به."),
        tx("Vous ne fermez pas l'accès à une zone : vous le demandez au module 2.", "لا تغلقون الدخول إلى منطقة: تطلبون ذلك من المقياس 2."),
      ],
    },

    // ------------------------------------------------------------------------------------------------ PCF
    pcf: {
      court: tx("Décider, renforcer, saisir le président de l'APC", "القرار، التعزيز، إخطار رئيس المجلس الشعبي البلدي"),
      mission: tx(
        "Vous dirigez le module 1, et le PCO sur les lieux (décret 19-59, art. 31 et 38) : dans la tente vous-même, ou par votre suppléant. Vous choisissez votre équipe, vous validez les demandes de votre PCO, vous envoyez les agents et vous êtes le seul à demander le plan ORSEC au président de l'APC. Vous assurez aussi le secrétariat de la commission du plan (décret 19-59, art. 8).",
        "تقودون المقياس 1 ومركز PCO في عين المكان (المرسوم 19-59، المادتان 31 و38): بأنفسكم في الخيمة أو عن طريق مستخلفكم. تختارون فريقكم، وتصادقون على طلبات PCO، وترسلون الأعوان، وأنتم وحدكم من يطلب مخطط ORSEC من رئيس المجلس الشعبي البلدي. كما تتولون أمانة لجنة المخطط (المرسوم 19-59، المادة 8).",
      ),
      demo: ["pcf.elkseur@cadm.dz"],
      moments: {
        avant: [
          {
            titre: tx("Composez votre équipe", "شكّلوا فريقكم"),
            ou: tx("Menu › Mon équipe", "القائمة › فريقي"),
            texte: tx(
              "Choisissez vos deux suppléants (les PCO), puis vos agents. Vous préparez aussi le semestre suivant.",
              "اختاروا نائبيكم (PCO) ثم أعوانكم. وتحضّرون أيضا السداسي المقبل.",
            ),
            capture: cap("pcf-equipe", "Les deux suppléants, les agents et les moyens du module", "النائبان والأعوان ووسائل المقياس"),
            aSavoir: tx(
              "Une fois le plan du semestre soumis, l'équipe ne change plus. Vous êtes vous-même désigné par le président de l'APC ou le wali (décret 19-59, art. 43).",
              "بعد تقديم مخطط السداسي، لا يتغير الفريق. وأنتم أنفسكم يعيّنكم رئيس المجلس الشعبي البلدي أو الوالي (المرسوم 19-59، المادة 43).",
            ),
          },
          {
            titre: tx("Recensez et contrôlez vos moyens", "أحصوا وسائلكم وراقبوها"),
            ou: tx("Mon équipe › Moyens", "فريقي › الوسائل"),
            texte: tx(
              "Ajoutez chaque véhicule, engin ou matériel avec sa quantité. Tenez l'état à jour et touchez « Contrôlé aujourd'hui » après une vérification. Le filtre « À contrôler » montre ce qui reste.",
              "أضيفوا كل مركبة أو آلية أو عتاد مع الكمية. حدّثوا الحالة والمسوا « رُوقبت اليوم » بعد كل مراقبة. ويبين مرشّح المراقبة ما تبقى.",
            ),
            capture: cap("pcf-moyens", "Les moyens du module, leur état et leur contrôle", "وسائل المقياس وحالتها ومراقبتها"),
          },
          {
            titre: tx("Remplissez la fiche du module", "املؤوا بطاقة المقياس"),
            ou: tx("Plan ORSEC › Le plan › Fiche du module", "مخطط ORSEC › المخطط › بطاقة المقياس"),
            texte: tx(
              "Quatre parties : responsable et suppléants, agents, moyens, missions (déjà écrites : rangez-les entre urgence et relèvement). « Avant de remettre la fiche » dit ce qui manque. Puis « Remettre au secrétaire général ».",
              "أربعة أجزاء: المسؤول والنائبان، الأعوان، الوسائل، المهام (مكتوبة مسبقا: رتّبوها بين الاستعجال والتعافي). يبين آخر الصفحة ما ينقص. ثم « تسليمها إلى الأمين العام ».",
            ),
            capture: cap("pcf-fiche", "La fiche du module 1 à remplir", "بطاقة المقياس 1 للملء"),
          },
          {
            titre: tx("Tenez le secrétariat de la commission", "تولّوا أمانة اللجنة"),
            ou: tx("Plan ORSEC › Le plan › Commission", "مخطط ORSEC › المخطط › اللجنة"),
            texte: tx(
              "Touchez « Je suis présent », puis « Pointer présent » pour les directeurs arrivés. Déposez vos remarques et préparez le brouillon du procès-verbal. Le secrétaire général préside, corrige et clôt.",
              "المسوا « أنا حاضر »، ثم « تسجيل الحضور » للمديرين الحاضرين. أودعوا ملاحظاتكم وحضّروا مسودة المحضر. يرأس الأمين العام الجلسة ويصحح ويختم.",
            ),
            capture: cap("pcf-commission", "La réunion de la commission : le secrétariat pointe les présents", "اجتماع اللجنة: الأمانة تسجل الحاضرين"),
            aSavoir: tx(
              "Le procès-verbal ne se clôt que si les 13 modules sont présents, et le plan ne peut pas être soumis sans lui.",
              "لا يُختم المحضر إلا بحضور المقاييس الثلاثة عشر، ولا يمكن تقديم المخطط بدونه.",
            ),
          },
          {
            titre: tx("Donnez votre avis sur les exercices", "أبدوا رأيكم في التمارين"),
            ou: tx("Plan ORSEC › Plans d'exercice › Exercices", "مخطط ORSEC › مخططات التمارين › التمارين"),
            texte: tx(
              "L'autorité programme un exercice, vous donnez l'avis de la Protection civile : « Avis favorable » ou « Avis favorable avec réserves ». Sans votre avis, l'exercice n'est pas arrêté au programme (décret 19-59, art. 47).",
              "تبرمج السلطة تمرينا، وتعطون رأي الحماية المدنية: « رأي بالموافقة » أو « رأي بالموافقة مع تحفظات ». دون رأيكم، لا يُعتمد التمرين في البرنامج (المرسوم 19-59، المادة 47).",
            ),
            capture: cap("pcf-exercice", "Un exercice programmé qui attend l'avis de la Protection civile", "تمرين مبرمج ينتظر رأي الحماية المدنية"),
          },
        ],
        alerte: [
          {
            titre: tx("Répondez à votre PCO", "أجيبوا PCO"),
            ou: tx("Menu › Remontées", "القائمة › الحالات المرفوعة"),
            texte: tx(
              "Deux listes : « Renforts à valider » (votre PCO demande un autre module : « Valider et transmettre ») et « Demandes à traiter » (il vous demande des agents ou des moyens : « Envoyer des agents »). Vous pouvez refuser avec un motif.",
              "قائمتان: « تعزيزات تنتظر المصادقة » (يطلب PCO مقياس آخر: « المصادقة والإرسال ») و« طلبات للمعالجة » (يطلب منكم أعوانا أو وسائل: « إرسال الأعوان »). ويمكنكم الرفض مع السبب.",
            ),
            capture: cap("pcf-demandes", "Un renfort à valider et une demande d'agents à traiter", "تعزيز ينتظر المصادقة وطلب أعوان للمعالجة"),
          },
          {
            titre: tx("Choisissez les agents par leur nom", "اختاروا الأعوان بأسمائهم"),
            ou: tx("Remontées › Envoyer des agents", "الحالات المرفوعة › إرسال الأعوان"),
            texte: tx(
              "Les plus proches sont en tête de liste. Un agent déjà en mission est grisé. Ajoutez des moyens de votre inventaire si besoin, puis « Envoyer ».",
              "الأقرب في أعلى القائمة. والعون الموجود في مهمة يظهر باللون الرمادي. أضيفوا وسائل من جردكم عند الحاجة، ثم أرسلوا.",
            ),
            capture: cap("pcf-envoyer", "Le choix des agents et des moyens à envoyer", "اختيار الأعوان والوسائل المرسلة"),
          },
          {
            titre: tx("Demandez le plan ORSEC", "اطلبوا مخطط ORSEC"),
            ou: tx("Remontées › intervention hors de contrôle", "الحالات المرفوعة › تدخل خارج السيطرة"),
            texte: tx(
              "Votre PCO a déclaré l'intervention hors de contrôle : ouvrez-la, lisez la raison, puis « Demander le plan ORSEC au maire » avec un motif. Le président de l'APC reçoit la demande ; il est relancé s'il tarde.",
              "أعلن PCO أن التدخل خارج السيطرة: افتحوه، واقرؤوا السبب، ثم « طلب مخطط ORSEC من رئيس البلدية » مع السبب. يتلقى رئيس المجلس الشعبي البلدي الطلب؛ ويُذكَّر إذا تأخر.",
            ),
            capture: cap("pcf-demande-plan", "L'intervention hors de contrôle et la demande du plan", "التدخل الخارج عن السيطرة وطلب المخطط"),
            aSavoir: tx(
              "Un plan communal est déjà en cours et ne suffit pas ? Le bouton devient « Demander l'escalade à la wilaya ».",
              "هل يوجد مخطط بلدي جار ولا يكفي؟ يصبح الزر « طلب الانتقال إلى مخطط الولاية ».",
            ),
          },
        ],
        plan: [
          {
            titre: tx("Entrez dans le plan et suivez la carte", "ادخلوا إلى المخطط وتابعوا الخريطة"),
            ou: tx("Accueil › Entrer › Situation", "الرئيسية › دخول › الوضع"),
            texte: tx(
              "La carte montre la zone du plan, l'évacuation, la tente de votre PCO et le suivi en direct. Le poste fixe est l'endroit où vous vous rendez : c'est le président de l'APC ou le wali qui le choisit. « Installer la tente ici » ou « Rejoindre la tente » : vous dirigez le PCO sur place, avec une seule tente pour vous et votre suppléant. Le bandeau rouge demande d'accuser réception d'une évacuation.",
              "تعرض الخريطة منطقة المخطط والإخلاء وخيمة PCO والتتبع المباشر. المركز الثابت هو المكان الذي تتوجهون إليه: يختاره رئيس المجلس الشعبي البلدي أو الوالي. « نصب الخيمة هنا » أو « الالتحاق بالخيمة »: تقودون PCO في الميدان، بخيمة واحدة لكم ولمستخلفكم. ويطلب الشريط الأحمر تأكيد استلام الإخلاء.",
            ),
            capture: cap("pcf-situation", "La situation du plan : carte, postes et suivi en direct", "وضع المخطط: الخريطة والمراكز والتتبع المباشر"),
          },
          {
            titre: tx("Transmettez les demandes de votre PCO", "أرسلوا طلبات PCO"),
            ou: tx("Messages › Demandes de la PC", "الرسائل › طلبات الحماية المدنية"),
            texte: tx(
              "Votre PCO demande une action précise à un module : « Transmettre au module » ou « Ne pas transmettre » avec un motif. Vous pouvez aussi faire une demande vous-même.",
              "يطلب PCO إجراء محددا من مقياس: « إرسال إلى المقياس » أو عدم الإرسال مع السبب. ويمكنكم أيضا تقديم طلب بأنفسكم.",
            ),
            capture: cap("pcf-demandes-pc", "Une demande à transmettre au module 2", "طلب للإرسال إلى المقياس 2"),
          },
          {
            titre: tx("Écrivez aux autres PCF", "راسلوا مسؤولي PCF الآخرين"),
            ou: tx("Messages › Messages des PCF", "الرسائل › رسائل مسؤولي PCF"),
            texte: tx(
              "Choisissez une phrase prête, ajoutez une précision à la voix si besoin, puis envoyez à tous les PCF du plan. L'autorité lit aussi ce fil.",
              "اختاروا جملة جاهزة، وأضيفوا توضيحا بالصوت عند الحاجة، ثم أرسلوا إلى كل مسؤولي PCF في المخطط. تقرأ السلطة أيضا هذا الخيط.",
            ),
            capture: cap("pcf-messages", "Le fil des PCF, avec des phrases toutes prêtes", "خيط مسؤولي PCF مع جمل جاهزة"),
          },
          {
            titre: tx("Voyez qui est prêt, dites si vous l'êtes", "اعرفوا من هو جاهز وصرّحوا بجاهزيتكم"),
            ou: tx("Messages › Préparation des modules", "الرسائل › جاهزية المقاييس"),
            texte: tx(
              "Pour chaque module : agents disponibles, véhicules et moyens prêts. En bas, déclarez votre module « Prêt » ou « Pas prêt » avec un motif.",
              "لكل مقياس: الأعوان المتاحون والمركبات والوسائل الجاهزة. وفي الأسفل، صرّحوا بأن مقياسكم جاهز أو غير جاهز مع السبب.",
            ),
            capture: cap("pcf-preparation", "La préparation de chaque module mobilisé", "جاهزية كل مقياس معبأ"),
          },
          {
            titre: tx("Gardez une trace de vos décisions", "احتفظوا بأثر قراراتكم"),
            ou: tx("Messages › Décisions des PCF", "الرسائل › قرارات مسؤولي PCF"),
            texte: tx(
              "Choisissez la décision et les modules concernés, puis « Enregistrer la décision ». Ils sont prévenus et la décision rejoint la main courante et le rapport.",
              "اختاروا القرار والمقاييس المعنية، ثم « تسجيل القرار ». تُبلَّغ المقاييس وينضم القرار إلى السجل اليومي والتقرير.",
            ),
          },
          {
            titre: tx("Lisez le bilan", "اقرؤوا الحصيلة"),
            ou: tx("Situation › Bilan", "الوضع › الحصيلة"),
            texte: tx(
              "Les derniers chiffres de la Protection civile servent de référence. Le bandeau est vert quand le point de votre PCO est à jour. En retard, vous êtes prévenu : appelez-le.",
              "آخر أرقام الحماية المدنية هي المرجع. يكون الشريط أخضر عندما يكون تقرير PCO محدّثا. وعند التأخر تُبلَّغون: اتصلوا به.",
            ),
            capture: cap("pcf-bilan", "Le bilan du plan et le dernier point de la Protection civile", "حصيلة المخطط وآخر تقرير للحماية المدنية"),
          },
        ],
        apres: [
          {
            titre: tx("Remettez le compte rendu du module", "سلّموا تقرير المقياس"),
            ou: tx("Plan ORSEC › Le plan › Comptes rendus", "مخطط ORSEC › المخطط › تقارير المقاييس"),
            texte: tx(
              "Au passage en relèvement, le compte rendu de l'urgence vous est demandé. « Rédiger », puis « Générer un brouillon IA » si vous voulez partir des faits enregistrés. Relisez, corrigez, « Remettre le compte rendu ».",
              "عند الانتقال إلى التعافي، يُطلب منكم تقرير الاستعجال. « تحرير »، ثم « إنشاء مسودة بالذكاء الاصطناعي » إن أردتم الانطلاق من الوقائع المسجلة. راجعوا وصححوا، ثم « تسليم التقرير ».",
            ),
            capture: cap("pcf-compte-rendu", "Le compte rendu du module pour la phase d'urgence", "تقرير المقياس عن مرحلة الاستعجال"),
            aSavoir: tx(
              "Le plan ne peut pas être levé tant que ce compte rendu manque.",
              "لا يمكن رفع المخطط ما دام هذا التقرير ناقصا.",
            ),
          },
          {
            titre: tx("Votre module est libéré", "مقياسكم محرَّر"),
            texte: tx(
              "La Protection civile n'est plus mobilisée en relèvement : les services essentiels, l'hébergement et le bilan sont suivis par les autres modules. Contrôlez vos moyens et remettez-les « Disponible ».",
              "لا تبقى الحماية المدنية معبأة في مرحلة التعافي: تتابع المقاييس الأخرى الخدمات الأساسية والإيواء والحصيلة. راقبوا وسائلكم وأعيدوها إلى حالة « متوفرة ».",
            ),
          },
        ],
      },
      limites: [
        tx("Vous ne déclenchez pas le plan : vous le demandez, le président de l'APC ou le wali décide.", "لا تفعّلون المخطط: تطلبونه، ويقرر رئيس المجلس الشعبي البلدي أو الوالي."),
        tx("Vous n'installez pas une deuxième tente : si votre suppléant tient déjà le PCO, vous rejoignez la sienne. Le point de situation part de l'un ou de l'autre.", "لا تنصبون خيمة ثانية: إذا كان مستخلفكم يتولى PCO، تلتحقون بخيمته. ويُرسل تقرير الوضع من أحدكما."),
        tx("Vous ne confirmez pas les signalements : c'est votre PCO.", "لا تؤكدون البلاغات: هذا دور PCO."),
      ],
    },
  },
};
