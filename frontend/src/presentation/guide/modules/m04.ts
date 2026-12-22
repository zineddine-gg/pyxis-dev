// Module 4 : communication et information. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(4);

export const MODULE_4: ModuleGuide = ficheDuModule({
  numero: 4,
  mission: tx(
    "Le module 4 parle à la population : consignes de sécurité, routes fermées, sites ouverts, démenti des rumeurs. Il écrit le communiqué, l'autorité le valide, puis il part aux citoyens.",
    "المقياس 4 يخاطب السكان: تعليمات السلامة، الطرق المغلقة، المواقع المفتوحة، تكذيب الإشاعات. يحرر البلاغ، وتصادق عليه السلطة، ثم يُرسل إلى المواطنين.",
  ),
  demandes: [
    tx("Diffuser les consignes de sécurité à la population", "بث تعليمات السلامة للسكان"),
    tx("Prévenir les villages sous le vent de se tenir prêts", "تنبيه القرى الواقعة في اتجاه الريح للاستعداد"),
  ],
  fiches: {
    agent: {
      court: tx("Porter les consignes aux habitants", "نقل التعليمات إلى السكان"),
      mission: tx(
        "Vous passez les consignes dans les quartiers et vous faites remonter les rumeurs que vous entendez.",
        "تنقلون التعليمات في الأحياء وتُبلغون عن الإشاعات التي تسمعونها.",
      ),
      plan: [
        {
          titre: tx("Dites seulement ce qui est validé", "قولوا فقط ما تمت المصادقة عليه"),
          texte: tx(
            "Répétez le communiqué officiel, mot pour mot. Une rumeur circule ? Notez-la dans votre compte rendu : votre module peut publier un démenti.",
            "كرروا البلاغ الرسمي حرفيا. هل تنتشر إشاعة؟ اذكروها في تقريركم: يمكن لمقياسكم نشر تكذيب.",
          ),
        },
      ],
      limites: [
        tx("Vous ne donnez pas de bilan ni d'avis personnel à la presse.", "لا تقدمون حصيلة ولا رأيا شخصيا للصحافة."),
      ],
    },
    pco: {
      court: tx("Écrire les communiqués depuis le terrain", "تحرير البلاغات من الميدان"),
      mission: tx(
        "Vous savez ce qui se passe sur place : vous préparez les messages dont les habitants ont besoin tout de suite.",
        "تعرفون ما يجري في عين المكان: تحضّرون الرسائل التي يحتاجها السكان فورا.",
      ),
      plan: [
        {
          titre: tx("Rédigez un communiqué", "حرّروا بلاغا"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Choisissez le modèle (évacuation, site d'hébergement ouvert, route fermée, numéro utile, retour à la normale, démenti d'une rumeur), remplissez les champs, puis « Soumettre à l'autorité ». Le texte est écrit en français et en arabe.",
            "اختاروا النموذج (إجلاء، فتح موقع إيواء، طريق مغلق، رقم مفيد، العودة إلى الوضع الطبيعي، تكذيب إشاعة)، واملؤوا الحقول، ثم « عرض على السلطة ». يُكتب النص بالفرنسية والعربية.",
          ),
          capture: cap("pco-outils", "Un communiqué écrit à partir d'un modèle, en attente de l'autorité", "بلاغ محرر انطلاقا من نموذج في انتظار السلطة"),
          aSavoir: tx(
            "Rien ne part aux citoyens sans la validation de l'autorité. En exercice, rien ne part du tout.",
            "لا يُرسل شيء إلى المواطنين دون مصادقة السلطة. وفي التمرين، لا يُرسل شيء إطلاقا.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous n'envoyez pas le communiqué vous-même : l'autorité le valide ou le refuse avec un motif.",
          "لا ترسلون البلاغ بأنفسكم: السلطة تصادق عليه أو ترفضه مع السبب.",
        ),
      ],
    },
    pcf: {
      court: tx("Le lien entre l'autorité et la population", "الصلة بين السلطة والسكان"),
      mission: tx(
        "Vous recevez les consignes du président de l'APC ou du wali et vous les transformez en messages clairs pour les habitants.",
        "تتلقون توجيهات رئيس المجلس الشعبي البلدي أو الوالي وتحولونها إلى رسائل واضحة للسكان.",
      ),
      plan: [
        {
          titre: tx("Lisez les consignes de l'autorité", "اقرؤوا توجيهات السلطة"),
          ou: tx("Messages › Consignes", "الرسائل › التوجيهات"),
          texte: tx(
            "Le président de l'APC (ou le wali) vous écrit ici ce qu'il faut dire à la population. Répondez pour dire ce qui est fait : le fil reste entre vous deux.",
            "يكتب لكم رئيس المجلس الشعبي البلدي (أو الوالي) هنا ما يجب قوله للسكان. أجيبوا لتبيّنوا ما أُنجز: يبقى الخيط بينكما.",
          ),
          capture: cap("pcf-consignes", "L'échange avec le président de l'APC", "التواصل مع رئيس المجلس الشعبي البلدي"),
        },
        {
          titre: tx("Suivez vos communiqués", "تابعوا بلاغاتكم"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Chaque communiqué est « À valider », « Envoyé » ou « Refusé », avec le nombre de citoyens prévenus. Refusé ? Lisez le motif et écrivez-en un nouveau. Vous pouvez aussi demander l'envoi par SMS.",
            "كل بلاغ « ينتظر المصادقة » أو « مُرسل » أو « مرفوض »، مع عدد المواطنين المبلَّغين. هل رُفض؟ اقرؤوا السبب وحرّروا بلاغا جديدا. ويمكنكم أيضا طلب الإرسال عبر الرسائل القصيرة.",
          ),
          capture: cap("pcf-outils", "Un communiqué écrit à partir d'un modèle, en attente de l'autorité", "بلاغ محرر انطلاقا من نموذج في انتظار السلطة"),
          aSavoir: tx(
            "Vous et votre PCO (ou PCF) écrivez ; l'autorité et la Protection civile lisent. Après la levée du plan, tout reste en lecture seule.",
            "تكتبون أنتم وPCO (أو PCF)؛ وتقرأ السلطة والحماية المدنية. وبعد رفع المخطط، يبقى كل شيء للاطلاع فقط.",
          ),
        },
      ],
      apres: [
        {
          titre: tx("Informez jusqu'au retour à la normale", "أعلموا السكان حتى العودة إلى الوضع الطبيعي"),
          texte: tx(
            "En relèvement, continuez : où trouver de l'aide, quelles routes rouvrent, quand l'eau revient. Finissez par le modèle « Retour à la normale ».",
            "في مرحلة التعافي، واصلوا: أين توجد المساعدة، أي الطرق أُعيد فتحها، متى يعود الماء. واختموا بنموذج « العودة إلى الوضع الطبيعي ».",
          ),
        },
      ],
      limites: [
        tx(
          "Vous n'annoncez jamais un chiffre de victimes que la Protection civile n'a pas donné.",
          "لا تعلنون أبدا عددا للضحايا لم تقدمه الحماية المدنية.",
        ),
      ],
    },
  },
});
