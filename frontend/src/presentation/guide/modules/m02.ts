// Module 2 : sécurité et ordre public. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(2);

export const MODULE_2: ModuleGuide = ficheDuModule({
  numero: 2,
  mission: tx(
    "Le module 2 garde les accès : il ferme ou dévie les routes, laisse passer les secours, protège les maisons évacuées et fait respecter les zones interdites. C'est lui qui ferme un accès, à la demande de la Protection civile.",
    "المقياس 2 يحرس المداخل: يغلق الطرق أو يحوّلها، ويترك الممر للنجدة، ويحمي المنازل التي تم إخلاؤها، ويفرض احترام المناطق الممنوع دخولها. هو من يغلق المداخل بطلب من الحماية المدنية.",
  ),
  demandes: [
    tx("Interdire l'accès au périmètre, sauf aux secours", "منع الدخول إلى المحيط إلا لفرق النجدة"),
    tx("Fermer ou dévier un axe de circulation", "غلق محور مروري أو تحويله"),
    tx("Garder un couloir libre pour les véhicules de secours", "إبقاء ممر حر لمركبات النجدة"),
    tx("Protéger les maisons et les commerces évacués", "حماية المنازل والمحلات التي تم إخلاؤها"),
    tx(
      "Aider à identifier les victimes (en chiffres, sans nom dans l'application)",
      "المساعدة في التعرف على هوية الضحايا (بالأرقام، دون أسماء في التطبيق)",
    ),
    tx("Interdire l'entrée dans les bâtiments fissurés", "منع الدخول إلى المباني المتصدعة"),
    tx("Fermer les ponts, les gués et les routes inondés", "غلق الجسور والمخاضات والطرق المغمورة بالمياه"),
    tx("Accompagner l'évacuation des maisons menacées par le feu", "مرافقة إخلاء المنازل المهددة بالنار"),
  ],
  libere: true,
  fiches: {
    agent: {
      court: tx("Tenir un accès, dévier, protéger", "حراسة مدخل، تحويل المرور، الحماية"),
      mission: tx(
        "Vous êtes à un barrage, sur une déviation ou devant un quartier évacué. Vous laissez passer les secours et personne d'autre dans le périmètre.",
        "أنتم عند حاجز أو تحويلة أو أمام حي تم إخلاؤه. تتركون النجدة تمر، ولا أحد غيرها داخل المحيط.",
      ),
      plan: [
        {
          titre: tx("Tenez l'accès qu'on vous confie", "احرسوا المدخل الموكل إليكم"),
          texte: tx(
            "Une zone interdite vous arrive comme une mission dans « Mes tâches » : barrage, patrouille, déviation ou passage réservé aux secours. Dites ce que vous constatez (« Situation stable », « Situation qui s'aggrave »…), puis « Mission faite ».",
            "تصلكم المنطقة الممنوعة كمهمة في « مهامي »: حاجز أو دورية أو تحويلة أو ممر مخصص للإسعاف. بيّنوا ما تعاينونه (وضع مستقر، وضع يتفاقم…)، ثم « المهمة منجزة ».",
          ),
        },
      ],
      limites: [
        tx(
          "Vous n'écrivez jamais le nom d'une victime ou d'une personne contrôlée : des nombres seulement.",
          "لا تكتبون أبدا اسم ضحية أو شخص خضع للمراقبة: أعداد فقط.",
        ),
      ],
    },
    pco: {
      court: tx("Fermer un accès, dévier, tenir la zone", "غلق مدخل، تحويل المرور، حراسة المنطقة"),
      mission: tx(
        "Vous fermez les accès dangereux et vous tenez l'état des routes à jour. La Protection civile demande une interdiction : c'est vous qui la rendez réelle, avec vos barrages.",
        "تغلقون المداخل الخطيرة وتحدّثون حالة الطرق. تطلب الحماية المدنية منع الدخول: وأنتم من يجعله فعليا بحواجزكم.",
      ),
      plan: [
        {
          titre: tx("Fermez l'accès à une zone", "أغلقوا الدخول إلى منطقة"),
          ou: tx("Menu › Zones › Zones interdites", "القائمة › المناطق › المناطق الممنوع دخولها"),
          texte: tx(
            "La demande de la Protection civile s'affiche ici. Ouvrez-la, cochez les mesures prises (barrages, patrouilles, signalisation, déviation…), puis « Fermer l'accès ». La zone devient interdite à ce moment-là, et les citoyens de la commune sont prévenus. « Envoyer des agents » leur donne la mission.",
            "يظهر طلب الحماية المدنية هنا. افتحوه، واختاروا التدابير المتخذة (حواجز، دوريات، إشارات، تحويل…)، ثم أغلقوا الدخول. تصبح المنطقة ممنوعة في تلك اللحظة، ويُبلَّغ مواطنو البلدية. ويكلف « إرسال أعوان » أعوانكم بالمهمة.",
          ),
          capture: cap("pco-interdites", "Une interdiction demandée par la Protection civile, à fermer", "طلب منع دخول من الحماية المدنية في انتظار الغلق"),
          aSavoir: tx(
            "Un danger que personne n'a encore signalé ? Vous pouvez aussi fermer un accès sans attendre une demande.",
            "هل من خطر لم يبلّغ عنه أحد بعد؟ يمكنكم أيضا غلق مدخل دون انتظار طلب.",
          ),
        },
        {
          titre: tx("Tenez l'état des axes", "حدّثوا حالة المحاور"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Tracez l'axe en touchant la carte (deux points au moins), donnez son nom, puis « Fermé », « Dévié » ou « Dégagé » et la consigne au citoyen. « Changer l'état » le met à jour quand la route rouvre.",
            "ارسموا المحور بلمس الخريطة (نقطتان على الأقل)، وأعطوه اسما، ثم « مغلق » أو « محوّل » أو « سالك » والتعليمة للمواطن. و« تغيير الحالة » يحدّثه عند إعادة فتح الطريق.",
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
          "Vous ne décidez pas l'évacuation : vous protégez la zone évacuée.",
          "لا تقررون الإخلاء: تحمون المنطقة التي تم إخلاؤها.",
        ),
      ],
    },
    pcf: {
      court: tx("Engager les forces, suivre les accès", "إشراك القوات، متابعة المداخل"),
      mission: tx(
        "Vous décidez qui part et avec quoi. Vous suivez les zones interdites et les axes fermés, et vous êtes prévenu si une interdiction tarde.",
        "تقررون من ينطلق وبأي وسائل. تتابعون المناطق الممنوعة والمحاور المغلقة، وتُبلَّغون إذا تأخر تنفيذ منع الدخول.",
      ),
      plan: [
        {
          titre: tx("Suivez les routes fermées", "تابعوا الطرق المغلقة"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "La carte montre les axes de votre module et ceux du module 8 (travaux publics). Les citoyens de la commune voient les routes à éviter et la consigne choisie.",
            "تعرض الخريطة محاور مقياسكم ومحاور المقياس 8 (الأشغال العمومية). ويرى مواطنو البلدية الطرق التي يجب تجنبها والتعليمة المختارة.",
          ),
          capture: cap("pcf-outils", "L'état des axes, avec la consigne donnée au citoyen", "حالة المحاور مع التعليمة الموجهة للمواطن"),
          aSavoir: tx(
            "Vous et votre PCO (ou PCF) écrivez ; l'autorité et la Protection civile lisent. Après la levée du plan, tout reste en lecture seule.",
            "تكتبون أنتم وPCO (أو PCF)؛ وتقرأ السلطة والحماية المدنية. وبعد رفع المخطط، يبقى كل شيء للاطلاع فقط.",
          ),
        },
        {
          titre: tx("Suivez les zones interdites", "تابعوا المناطق الممنوع دخولها"),
          ou: tx("Menu › Zones › Zones interdites", "القائمة › المناطق › المناطق الممنوع دخولها"),
          texte: tx(
            "Vous lisez chaque interdiction : qui l'a demandée, qui l'a fermée, quelles mesures. Si elle n'est pas prise en charge à temps, vous recevez le retard : appelez votre PCO.",
            "تقرؤون كل منع: من طلبه، ومن أغلق الدخول، وما هي التدابير. وإذا لم يُنفَّذ في الوقت المحدد، يصلكم التأخر: اتصلوا بـ PCO.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne fermez pas la zone vous-même dans l'application : c'est votre PCO, qui la tient sur place.",
          "لا تغلقون المنطقة بأنفسكم في التطبيق: هذا دور PCO الذي يحرسها في الميدان.",
        ),
      ],
    },
  },
});
