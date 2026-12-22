// Module 9 : alimentation en eau potable. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(9);

export const MODULE_9: ModuleGuide = ficheDuModule({
  numero: 9,
  mission: tx(
    "Le module 9 garantit l'eau : citernes pour ceux qui n'en ont plus, contrôle de la qualité, coupure ou réparation des conduites. Sa réponse sur la qualité devient une consigne pour les citoyens.",
    "المقياس 9 يضمن الماء: صهاريج لمن انقطع عنهم، ومراقبة النوعية، وقطع القنوات أو إصلاحها. وما يصرّح به عن النوعية يصبح تعليمة للمواطنين.",
  ),
  demandes: [
    tx("Apporter des citernes d'eau potable", "جلب صهاريج الماء الصالح للشرب"),
    tx("Contrôler la qualité de l'eau destinée à la boisson", "مراقبة نوعية المياه الموجهة للشرب"),
    tx("Couper ou réparer la conduite d'eau du secteur", "قطع أو إصلاح قناة الماء في القطاع"),
    tx("Pomper les zones basses et évacuer les eaux usées", "ضخ المياه من المناطق المنخفضة وصرف المياه المستعملة"),
  ],
  fiches: {
    agent: {
      court: tx("Citernes, qualité, conduites", "الصهاريج، النوعية، القنوات"),
      mission: tx(
        "Vous amenez l'eau, vous la contrôlez et vous réparez ou coupez une conduite.",
        "تجلبون الماء وتراقبونه وتصلحون قناة أو تقطعونها.",
      ),
      plan: [
        {
          titre: tx("Signalez tout doute sur l'eau", "أبلغوا عن أي شك في الماء"),
          texte: tx(
            "Une conduite cassée, une eau trouble, une odeur ? Alertez votre PCO tout de suite : il change la consigne donnée aux habitants.",
            "قناة مكسورة، ماء عكر، رائحة؟ نبّهوا PCO فورا: يغيّر التعليمة الموجهة للسكان.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne dites pas à un habitant que l'eau est bonne tant que votre PCO ne l'a pas déclarée potable.",
          "لا تقولون للسكان إن الماء صالح ما لم يصرّح PCO بذلك.",
        ),
      ],
    },
    pco: {
      court: tx("Le réseau d'eau et les points d'eau", "شبكة الماء ونقاط الماء"),
      mission: tx(
        "Vous dites, secteur par secteur, s'il y a de l'eau et si on peut la boire. Vous ouvrez les points de distribution.",
        "تبيّنون، قطاعا بقطاع، هل يوجد ماء وهل يمكن شربه. وتفتحون نقاط التوزيع.",
      ),
      plan: [
        {
          titre: tx("Déclarez l'eau et ouvrez un point d'eau", "صرّحوا بحالة الماء وافتحوا نقطة ماء"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Pour chaque secteur : « Normal », « Perturbé » ou « Coupé », puis la qualité : « Potable », « À faire bouillir » ou « Non potable ». Plus bas, touchez la carte pour ouvrir un point de distribution d'eau et comptez les personnes servies.",
            "لكل قطاع: « عادي » أو « مضطرب » أو « مقطوع »، ثم النوعية: « صالح للشرب » أو « يجب غليه » أو « غير صالح للشرب ». وفي الأسفل، المسوا الخريطة لفتح نقطة توزيع ماء وسجّلوا عدد المستفيدين.",
          ),
          capture: cap("pco-outils", "L'état du réseau par secteur : eau potable et sa qualité", "حالة الشبكة حسب القطاع: الماء الشروب ونوعيته"),
          aSavoir: tx(
            "« À faire bouillir » et « Non potable » affichent aussitôt la consigne chez les citoyens de la commune.",
            "تُظهر « يجب غليه » و« غير صالح للشرب » التعليمة فورا لمواطني البلدية.",
          ),
        },
      ],
      limites: [
        tx("Vous ne distribuez pas les vivres : c'est le module 5.", "لا توزعون المواد الغذائية: هذا دور المقياس 5."),
      ],
    },
    pcf: {
      court: tx("Citernes et qualité de l'eau", "الصهاريج ونوعية الماء"),
      mission: tx(
        "Vous engagez les citernes et vous répondez de la qualité de l'eau devant l'autorité.",
        "تجنّدون الصهاريج وتتحملون مسؤولية نوعية الماء أمام السلطة.",
      ),
      plan: [
        {
          titre: tx("Suivez l'eau secteur par secteur", "تابعوا الماء قطاعا بقطاع"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Vérifiez que la qualité affichée est la bonne avant tout : les citoyens la lisent. Puis regardez où ouvrir un point de distribution.",
            "تحققوا قبل كل شيء من أن النوعية المعروضة صحيحة: يقرؤها المواطنون. ثم انظروا أين يجب فتح نقطة توزيع.",
          ),
          capture: cap("pcf-outils", "L'état du réseau par secteur : eau potable et sa qualité", "حالة الشبكة حسب القطاع: الماء الشروب ونوعيته"),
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
            "Votre module suit la mesure « Continuité du fonctionnement des services essentiels ». « Remplir » : non commencée, en cours ou faite, avec un commentaire à la voix. L'autorité la voit et elle figure au rapport de levée.",
            "يتابع مقياسكم التدبير « ضمان استمرار سير الخدمات الأساسية ». « ملء »: لم تبدأ أو قيد الإنجاز أو منجزة، مع تعليق بالصوت. تراه السلطة ويظهر في تقرير الرفع.",
          ),
          capture: cap("pcf-releve", "La mesure du relèvement suivie par le module", "تدبير التعافي الذي يتابعه المقياس"),
          aSavoir: tx(
            "La mesure n'avance que si votre module a été engagé sur le terrain.",
            "لا يتقدم التدبير إلا إذا أُشرك مقياسكم في الميدان.",
          ),
        },
      ],
      limites: [
        tx("Vous ne déclarez pas l'eau potable sans contrôle.", "لا تصرّحون بأن الماء صالح للشرب دون مراقبة."),
      ],
    },
  },
});
