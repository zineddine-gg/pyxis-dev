// Module 7 : hébergement provisoire. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(7);

export const MODULE_7: ModuleGuide = ficheDuModule({
  numero: 7,
  mission: tx(
    "Le module 7 loge ceux qui ne peuvent pas rentrer chez eux : il ouvre des sites, installe les tentes et dit en permanence combien de places restent.",
    "المقياس 7 يؤوي من لا يستطيع العودة إلى بيته: يفتح المواقع وينصب الخيم ويبيّن باستمرار عدد الأماكن المتبقية.",
  ),
  demandes: [
    tx("Ouvrir un site d'hébergement provisoire", "فتح موقع للإيواء المؤقت"),
    tx("Choisir la zone d'hébergement provisoire", "تحديد منطقة الإيواء المؤقت"),
    tx("Installer les tentes avec les travaux publics", "تهيئة مناطق إقامة الخيم بالتعاون مع الأشغال العمومية"),
    tx("Donner le nombre de familles hébergées et de places libres", "تقديم عدد العائلات المؤواة والأماكن الشاغرة"),
    tx("Ouvrir le site d'hébergement en hauteur, loin de l'oued", "فتح موقع الإيواء في مكان مرتفع بعيدا عن الوادي"),
  ],
  fiches: {
    agent: {
      court: tx("Accueillir, installer, compter", "الاستقبال، التنصيب، العدّ"),
      mission: tx(
        "Vous êtes sur le site d'hébergement : vous accueillez les familles, vous les installez et vous donnez le nombre de places prises.",
        "أنتم في موقع الإيواء: تستقبلون العائلات وتسكّنونها وتبيّنون عدد الأماكن المشغولة.",
      ),
      plan: [
        {
          titre: tx("Comptez les arrivées", "عدّوا الوافدين"),
          texte: tx(
            "Envoyez régulièrement le nombre de personnes présentes dans votre compte rendu. Votre PCO met l'occupation à jour : c'est elle qui dit s'il faut ouvrir un autre site.",
            "أرسلوا بانتظام عدد الأشخاص الموجودين في تقريركم. ويحدّث PCO نسبة الشغل: وهي التي تبين هل يجب فتح موقع آخر.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne notez pas le nom des personnes hébergées dans l'application.",
          "لا تسجلون أسماء الأشخاص المأويين في التطبيق.",
        ),
      ],
    },
    pco: {
      court: tx("Ouvrir le site, tenir l'occupation", "فتح الموقع، متابعة الشغل"),
      mission: tx(
        "Vous ouvrez le site quand la Protection civile le demande et vous tenez le nombre de personnes hébergées à jour.",
        "تفتحون الموقع عندما تطلبه الحماية المدنية وتحدّثون عدد الأشخاص المأويين.",
      ),
      plan: [
        {
          titre: tx("Ouvrez un site et tenez l'occupation", "افتحوا موقعا وتابعوا الشغل"),
          ou: tx("Mon équipe › Hébergement provisoire", "فريقي › الإيواء المؤقت"),
          texte: tx(
            "Choisissez le site dans la liste et « Ouvrir le site ». À chaque arrivée ou départ, changez « Personnes hébergées », puis « Enregistrer ». « Fermer le site » quand il est vide.",
            "اختاروا الموقع من القائمة و« فتح الموقع ». وعند كل وصول أو مغادرة، غيّروا « الأشخاص المأويون » ثم « حفظ ». و« إغلاق الموقع » عندما يصبح فارغا.",
          ),
          capture: cap("pco-hebergement", "Un site ouvert et son occupation", "موقع مفتوح ونسبة شغله"),
        },
        {
          titre: tx("Orientez une évacuation vers le site", "وجّهوا إخلاء نحو الموقع"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Choisissez le site ouvert, l'évacuation décidée et le nombre de personnes prévues, puis « Orienter vers le site ». La capacité ne peut pas être dépassée. Le module 12 prévoit ensuite ses bus vers ce site.",
            "اختاروا الموقع المفتوح والإخلاء المقرر وعدد الأشخاص المتوقع، ثم « التوجيه نحو الموقع ». لا يمكن تجاوز السعة. ثم يبرمج المقياس 12 حافلاته نحو هذا الموقع.",
          ),
          capture: cap("pco-outils", "Les sites sur la carte et l'évacuation orientée vers l'un d'eux", "المواقع على الخريطة والإخلاء الموجّه نحو أحدها"),
          aSavoir: tx(
            "Vous et votre PCO (ou PCF) écrivez ; l'autorité et la Protection civile lisent. Après la levée du plan, tout reste en lecture seule.",
            "تكتبون أنتم وPCO (أو PCF)؛ وتقرأ السلطة والحماية المدنية. وبعد رفع المخطط، يبقى كل شيء للاطلاع فقط.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous n'inventez pas de site : seuls les sites recensés par votre PCF peuvent ouvrir.",
          "لا تضيفون موقعا من عندكم: لا تُفتح إلا المواقع التي أحصاها PCF.",
        ),
      ],
    },
    pcf: {
      court: tx("Recenser les sites, garder des places", "إحصاء المواقع، توفير الأماكن"),
      mission: tx(
        "Avant la crise, vous recensez les sites d'après les documents officiels. Pendant, vous gardez toujours des places d'avance.",
        "قبل الأزمة، تُحصون المواقع وفق الوثائق الرسمية. وأثناءها، تحافظون دائما على أماكن احتياطية.",
      ),
      plan: [
        {
          titre: tx("Recensez les sites", "أحصوا المواقع"),
          ou: tx("Menu › Mon équipe › Hébergement provisoire", "القائمة › فريقي › الإيواء المؤقت"),
          texte: tx(
            "« Ajouter un site » : nom, capacité et référence du document de la Protection civile. Un site sans document n'est pas accepté. À faire avant la crise ; pendant le plan, vous l'ouvrez et suivez l'occupation ici.",
            "« إضافة موقع »: الاسم والسعة ومرجع وثيقة الحماية المدنية. لا يُقبل موقع بدون وثيقة. يجب القيام بذلك قبل الأزمة؛ وأثناء المخطط، تفتحونه وتتابعون شغله هنا.",
          ),
          capture: cap("pcf-hebergement", "Les sites recensés, leur capacité et leur occupation (site d'essai fictif)", "المواقع المُحصاة وسعتها وشغلها (موقع تجريبي خيالي)"),
        },
        {
          titre: tx("Placez les sites sur la carte", "ضعوا المواقع على الخريطة"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Choisissez le site, puis touchez la carte à son endroit. Un site ouvert devient vert, et les citoyens de la commune voient où aller et combien de places restent.",
            "اختاروا الموقع، ثم المسوا الخريطة في مكانه. يصبح الموقع المفتوح أخضر، ويرى مواطنو البلدية أين يذهبون وكم بقي من الأماكن.",
          ),
          capture: cap("pcf-outils", "La carte des sites d'hébergement", "خريطة مواقع الإيواء"),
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
            "Votre module suit la mesure « Retour des sinistrés à une vie normale ». « Remplir » : non commencée, en cours ou faite, avec un commentaire à la voix. L'autorité la voit et elle figure au rapport de levée.",
            "يتابع مقياسكم التدبير « مساعدة المنكوبين على العودة إلى الحياة الطبيعية ». « ملء »: لم تبدأ أو قيد الإنجاز أو منجزة، مع تعليق بالصوت. تراه السلطة ويظهر في تقرير الرفع.",
          ),
          capture: cap("pcf-releve", "La mesure du relèvement suivie par le module", "تدبير التعافي الذي يتابعه المقياس"),
          aSavoir: tx(
            "La mesure n'avance que si votre module a été engagé sur le terrain.",
            "لا يتقدم التدبير إلا إذا أُشرك مقياسكم في الميدان.",
          ),
        },
      ],
      limites: [
        tx("Vous ne transportez pas les familles : c'est le module 12.", "لا تنقلون العائلات: هذا دور المقياس 12."),
      ],
    },
  },
});
