// Module 11 : liaisons et télécommunications. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(11);

export const MODULE_11: ModuleGuide = ficheDuModule({
  numero: 11,
  mission: tx(
    "Le module 11 garde tout le monde en contact : radios, téléphones, liaison entre le terrain et le poste de commandement, puis réparation du réseau.",
    "المقياس 11 يُبقي الجميع على اتصال: أجهزة لاسلكية، هواتف، ربط بين الميدان ومركز القيادة، ثم إصلاح الشبكة.",
  ),
  demandes: [
    tx("Installer une liaison radio entre le site et le poste de commandement", "تنصيب ربط لاسلكي بين الموقع ومركز القيادة"),
    tx("Fournir des radios ou des téléphones aux équipes", "تزويد الفرق بأجهزة لاسلكية أو هواتف"),
    tx("Rétablir le réseau téléphonique de la zone", "إعادة تشغيل الشبكة الهاتفية في المنطقة"),
  ],
  fiches: {
    agent: {
      court: tx("Installer une liaison, réparer le réseau", "تنصيب ربط، إصلاح الشبكة"),
      mission: tx(
        "Vous installez la radio entre le site et le poste de commandement, et vous remettez le téléphone en marche.",
        "تنصبون الربط اللاسلكي بين الموقع ومركز القيادة، وتعيدون تشغيل الهاتف.",
      ),
      plan: [
        {
          titre: tx("Testez avant de partir", "جرّبوا قبل المغادرة"),
          texte: tx(
            "Une liaison installée est une liaison essayée des deux côtés. Dites dans votre compte rendu qui a répondu et où ça ne passe pas.",
            "الربط المنجز هو ربط تمت تجربته من الجهتين. اذكروا في تقريركم من أجاب وأين لا يصل الاتصال.",
          ),
        },
      ],
      limites: [
        tx("Vous ne donnez pas les numéros des équipes à des personnes extérieures.", "لا تعطون أرقام الفرق لأشخاص من الخارج."),
      ],
    },
    pco: {
      court: tx("Radio, téléphone, secteurs sans réseau", "الراديو، الهاتف، القطاعات دون شبكة"),
      mission: tx(
        "Vous reliez la tente du PCO au poste fixe et vous dites quels secteurs n'ont plus de réseau.",
        "تربطون خيمة PCO بالمركز الثابت وتبيّنون أي القطاعات بلا شبكة.",
      ),
      plan: [
        {
          titre: tx("Indiquez l'état des télécommunications", "بيّنوا حالة الاتصالات"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Nommez le secteur, choisissez « Normal », « Perturbé » ou « Coupé », ajoutez les foyers touchés. Les autres modules savent ainsi où prévoir une radio.",
            "سمّوا القطاع، واختاروا « عادي » أو « مضطرب » أو « مقطوع »، وأضيفوا الأسر المتضررة. هكذا تعرف المقاييس الأخرى أين تحتاج إلى جهاز لاسلكي.",
          ),
          capture: cap("pco-outils", "L'état du réseau par secteur : télécommunications", "حالة الشبكة حسب القطاع: الاتصالات"),
          aSavoir: tx(
            "Sans réseau, l'application garde ce que chacun fait et l'envoie au retour de la connexion.",
            "دون شبكة، يحتفظ التطبيق بما يقوم به كل واحد ويرسله عند عودة الاتصال.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne rétablissez pas l'électricité des antennes : c'est le module 6.",
          "لا تعيدون كهرباء الهوائيات: هذا دور المقياس 6.",
        ),
      ],
    },
    pcf: {
      court: tx("Le réseau et les moyens radio", "الشبكة ووسائل الراديو"),
      mission: tx(
        "Vous répartissez les radios et vous fixez l'ordre des réparations du réseau.",
        "توزعون الأجهزة اللاسلكية وتحددون ترتيب إصلاح الشبكة.",
      ),
      plan: [
        {
          titre: tx("Suivez les secteurs sans réseau", "تابعوا القطاعات دون شبكة"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Un secteur « Coupé » veut dire que des agents peuvent être injoignables : prévenez les autres PCF et envoyez des radios.",
            "القطاع « المقطوع » يعني أن أعوانا قد لا يمكن الاتصال بهم: أعلموا مسؤولي PCF الآخرين وأرسلوا أجهزة لاسلكية.",
          ),
          capture: cap("pcf-outils", "L'état du réseau par secteur : télécommunications", "حالة الشبكة حسب القطاع: الاتصالات"),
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
        tx("Vous n'écrivez pas à la population : c'est le module 4.", "لا تخاطبون السكان: هذا دور المقياس 4."),
      ],
    },
  },
});
