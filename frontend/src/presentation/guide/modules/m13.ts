// Module 13 : expertises, évaluation et bilan. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(13);

export const MODULE_13: ModuleGuide = ficheDuModule({
  numero: 13,
  mission: tx(
    "Le module 13 mesure : quels bâtiments sont sûrs, quels dégâts, combien ça coûte, combien de sinistrés. Pendant le relèvement, c'est lui qui suit la reprise économique.",
    "المقياس 13 يقيّم: أي المباني آمنة، ما هي الأضرار، كم تكلف، وكم عدد المنكوبين. وفي مرحلة التعافي، يتابع استئناف النشاط الاقتصادي.",
  ),
  demandes: [
    tx("Évaluer les dégâts et dire si la zone est sûre pour les équipes", "تقييم الأضرار وتحديد ما إذا كانت المنطقة آمنة للفرق"),
    tx("Classer les bâtiments : utilisable, dangereux, à évacuer", "تصنيف المباني : صالحة، خطيرة، يجب إخلاؤها"),
    tx("Estimer la surface brûlée et les maisons touchées", "تقدير المساحة المحروقة والمنازل المتضررة"),
  ],
  fiches: {
    agent: {
      court: tx("Visiter, classer, compter", "المعاينة، التصنيف، العدّ"),
      mission: tx(
        "Vous visitez les bâtiments et les ouvrages, et vous dites s'ils sont utilisables, dangereux ou à évacuer.",
        "تعاينون المباني والمنشآت، وتبيّنون هل هي صالحة أو خطيرة أو يجب إخلاؤها.",
      ),
      plan: [
        {
          titre: tx("Dites d'abord si c'est sûr", "بيّنوا أولا إن كان المكان آمنا"),
          texte: tx(
            "La première question des secours est « peut-on entrer ? ». Répondez-y en premier dans votre compte rendu, puis donnez le nombre de bâtiments touchés.",
            "أول سؤال لفرق النجدة هو « هل يمكن الدخول؟ ». أجيبوا عنه أولا في تقريركم، ثم اذكروا عدد المباني المتضررة.",
          ),
        },
      ],
      limites: [
        tx("Vous n'entrez pas dans un bâtiment fissuré sans la Protection civile.", "لا تدخلون مبنى متشققا دون الحماية المدنية."),
      ],
    },
    pco: {
      court: tx("Recenser les dégâts sur place", "إحصاء الأضرار في عين المكان"),
      mission: tx(
        "Vous transformez les visites de vos agents en chiffres que l'autorité peut lire.",
        "تحوّلون معاينات أعوانكم إلى أرقام يمكن للسلطة قراءتها.",
      ),
      plan: [
        {
          titre: tx("Recensez les dégâts", "أحصوا الأضرار"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Indiquez le lieu, la catégorie (habitations, bâtiments publics, routes et ouvrages, réseaux, agriculture, commerces), la gravité et le nombre. Le coût est facultatif : ne l'inventez pas, laissez-le vide.",
            "حددوا المكان والفئة (مساكن، مبان عمومية، طرق ومنشآت، شبكات، فلاحة، محلات تجارية) والخطورة والعدد. التكلفة اختيارية: لا تخترعوها واتركوها فارغة.",
          ),
          capture: cap("pco-outils", "Le recensement des dégâts, en nombres", "إحصاء الأضرار بالأعداد"),
          aSavoir: tx(
            "Vous et votre PCO (ou PCF) écrivez ; l'autorité et la Protection civile lisent. Après la levée du plan, tout reste en lecture seule.",
            "تكتبون أنتم وPCO (أو PCF)؛ وتقرأ السلطة والحماية المدنية. وبعد رفع المخطط، يبقى كل شيء للاطلاع فقط.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne donnez pas le nombre de victimes : c'est la Protection civile.",
          "لا تقدمون عدد الضحايا: هذا دور الحماية المدنية.",
        ),
      ],
    },
    pcf: {
      court: tx("Le bilan et le coût", "الحصيلة والتكلفة"),
      mission: tx(
        "Vous réunissez les chiffres et vous remettez à l'autorité un rapport qu'elle peut utiliser pour décider.",
        "تجمعون الأرقام وتسلّمون السلطة تقريرا يمكنها الاعتماد عليه في القرار.",
      ),
      plan: [
        {
          titre: tx("Remettez le rapport des dégâts", "سلّموا تقرير الأضرار"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Vérifiez les lignes et les coûts estimés, ajoutez votre observation à la voix, puis « Remettre le rapport à l'autorité ». Vous pouvez en remettre un nouveau quand les chiffres changent.",
            "تحققوا من الأسطر والتكاليف المقدرة، وأضيفوا ملاحظتكم بالصوت، ثم « تسليم التقرير إلى السلطة ». ويمكنكم تسليم تقرير جديد عندما تتغير الأرقام.",
          ),
          capture: cap("pcf-outils", "Le recensement des dégâts, en nombres", "إحصاء الأضرار بالأعداد"),
          aSavoir: tx(
            "Vous et votre PCO (ou PCF) écrivez ; l'autorité et la Protection civile lisent. Après la levée du plan, tout reste en lecture seule.",
            "تكتبون أنتم وPCO (أو PCF)؛ وتقرأ السلطة والحماية المدنية. وبعد رفع المخطط، يبقى كل شيء للاطلاع فقط.",
          ),
        },
      ],
      apres: [
        {
          titre: tx("Suivez la mesure du relèvement", "تابعوا تدبير التعافي"),
          ou: tx("Comptes rendus › Mesures du relèvement", "تقارير المقاييس › تدابير التعافي"),
          texte: tx(
            "Votre module suit la mesure « Reprise des activités économiques ». « Remplir » : non commencée, en cours ou faite, avec un commentaire à la voix. L'autorité la voit et elle figure au rapport de levée.",
            "يتابع مقياسكم التدبير « تسهيل استئناف الأنشطة الاقتصادية ». « ملء »: لم تبدأ أو قيد الإنجاز أو منجزة، مع تعليق بالصوت. تراه السلطة ويظهر في تقرير الرفع.",
          ),
          capture: cap("pcf-releve", "La mesure du relèvement suivie par le module", "تدبير التعافي الذي يتابعه المقياس"),
          aSavoir: tx(
            "La mesure n'avance que si votre module a été engagé sur le terrain.",
            "لا يتقدم التدبير إلا إذا أُشرك مقياسكم في الميدان.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne donnez pas une estimation comme un chiffre définitif : le rapport dit qu'elle est estimée.",
          "لا تقدمون التقدير على أنه رقم نهائي: يبين التقرير أنه تقديري.",
        ),
      ],
    },
  },
});
