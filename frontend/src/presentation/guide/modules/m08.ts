// Module 8 : travaux publics. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(8);

export const MODULE_8: ModuleGuide = ficheDuModule({
  numero: 8,
  mission: tx(
    "Le module 8 ouvre le passage : engins pour dégager une route ou des décombres, barrières et panneaux de déviation, lieux d'accueil aménagés, puis réparation des routes et des ouvrages.",
    "المقياس 8 يفتح الممر: آليات لفتح طريق أو رفع الأنقاض، حواجز ولافتات التحويل، تهيئة أماكن الاستقبال، ثم إصلاح الطرق والمنشآت.",
  ),
  demandes: [
    tx("Envoyer un engin pour dégager un axe", "إرسال آلية لفتح محور"),
    tx("Aménager les lieux d'accueil des sinistrés", "تهيئة الأماكن المخصصة لاحتضان المنكوبين"),
    tx("Poser des barrières et la signalisation de déviation", "وضع الحواجز وإشارات التحويل"),
    tx("Dégager les décombres (grue, pelle)", "رفع الأنقاض (رافعة، جرافة)"),
    tx("Déboucher les avaloirs et dégager le lit de l'oued", "تسريح البالوعات وتنظيف مجرى الوادي"),
    tx("Ouvrir une piste ou une tranchée coupe-feu", "فتح مسلك أو خندق لقطع النار"),
  ],
  fiches: {
    agent: {
      court: tx("Dégager, baliser, réparer", "فتح الطريق، وضع الإشارات، الإصلاح"),
      mission: tx(
        "Vous conduisez l'engin ou vous posez les barrières là où la Protection civile en a besoin.",
        "تقودون الآلية أو تضعون الحواجز حيث تحتاجها الحماية المدنية.",
      ),
      plan: [
        {
          titre: tx("Dégagez sans mettre personne en danger", "افتحوا الطريق دون تعريض أحد للخطر"),
          texte: tx(
            "Sur des décombres, attendez le feu vert de la Protection civile avant de faire bouger l'engin : quelqu'un peut être dessous. Dites dans votre compte rendu quand la voie est libre.",
            "فوق الأنقاض، انتظروا إذن الحماية المدنية قبل تحريك الآلية: قد يكون أحد تحتها. واذكروا في تقريركم متى يصبح الطريق سالكا.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne fermez pas une route de vous-même : le module 2 tient les accès.",
          "لا تغلقون طريقا من تلقاء أنفسكم: المقياس 2 يتولى المداخل.",
        ),
      ],
    },
    pco: {
      court: tx("Engins, axes, barrières", "الآليات، المحاور، الحواجز"),
      mission: tx(
        "Vous placez vos engins et vous dites quels axes sont ouverts, déviés ou fermés.",
        "توزعون آلياتكم وتبيّنون أي المحاور سالكة أو محوّلة أو مغلقة.",
      ),
      plan: [
        {
          titre: tx("Tenez l'état des axes", "حدّثوا حالة المحاور"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Tracez l'axe en touchant la carte (deux points au moins), nommez-le, puis « Fermé », « Dévié » ou « Dégagé » avec la consigne au citoyen. « Changer l'état » quand vos engins ont fini.",
            "ارسموا المحور بلمس الخريطة (نقطتان على الأقل)، وسمّوه، ثم « مغلق » أو « محوّل » أو « سالك » مع التعليمة للمواطن. و« تغيير الحالة » عندما تنتهي آلياتكم.",
          ),
          capture: cap("pco-outils", "L'état des axes, avec la consigne donnée au citoyen", "حالة المحاور مع التعليمة الموجهة للمواطن"),
          aSavoir: tx(
            "Vous et votre PCO (ou PCF) écrivez ; l'autorité et la Protection civile lisent. Après la levée du plan, tout reste en lecture seule.",
            "تكتبون أنتم وPCO (أو PCF)؛ وتقرأ السلطة والحماية المدنية. وبعد رفع المخطط، يبقى كل شيء للاطلاع فقط.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne changez que les axes tracés par votre module : ceux du module 2 lui appartiennent.",
          "لا تغيّرون إلا المحاور التي رسمها مقياسكم: محاور المقياس 2 تخصه.",
        ),
      ],
    },
    pcf: {
      court: tx("Engins et réparations", "الآليات والإصلاحات"),
      mission: tx(
        "Vous décidez quels engins partent et, après l'urgence, par quoi commencer les réparations.",
        "تقررون أي الآليات تنطلق، وبعد الاستعجال، بماذا تبدأ الإصلاحات.",
      ),
      plan: [
        {
          titre: tx("Suivez les axes", "تابعوا المحاور"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "La carte réunit vos axes et ceux du module 2. Un axe dégagé doit passer à « Dégagé » : les citoyens et le module 12 (transport) s'en servent.",
            "تجمع الخريطة محاوركم ومحاور المقياس 2. يجب أن يصبح المحور المفتوح « سالكا »: يعتمد عليه المواطنون والمقياس 12 (النقل).",
          ),
          capture: cap("pcf-outils", "L'état des axes, avec la consigne donnée au citoyen", "حالة المحاور مع التعليمة الموجهة للمواطن"),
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
        tx(
          "Vous ne classez pas les bâtiments : c'est le module 13 qui dit s'ils sont dangereux.",
          "لا تصنفون المباني: المقياس 13 هو من يحدد إن كانت خطيرة.",
        ),
      ],
    },
  },
});
