// Module 12 : transport. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(12);

export const MODULE_12: ModuleGuide = ficheDuModule({
  numero: 12,
  mission: tx(
    "Le module 12 déplace : les habitants évacués vers les sites d'accueil, les équipes et le matériel vers le terrain. Puis il remet le transport public en marche.",
    "المقياس 12 ينقل: السكان الذين تم إجلاؤهم نحو مواقع الاستقبال، والفرق والعتاد نحو الميدان. ثم يعيد النقل العمومي إلى العمل.",
  ),
  demandes: [
    tx("Envoyer des bus pour évacuer les habitants vers les sites d'accueil", "إرسال حافلات لإجلاء السكان نحو مواقع الاستقبال"),
    tx("Transporter les équipes et le matériel demandés", "نقل الفرق والعتاد المطلوب"),
    tx("Installer une zone de stationnement des véhicules", "تهيئة منطقة لتوقف المركبات"),
    tx("Tenir des bus prêts pour les villages menacés", "إبقاء حافلات جاهزة للقرى المهددة"),
  ],
  fiches: {
    agent: {
      court: tx("Conduire, embarquer, déposer", "القيادة، الإركاب، الإنزال"),
      mission: tx(
        "Vous conduisez le bus ou le véhicule demandé et vous comptez les passagers.",
        "تقودون الحافلة أو المركبة المطلوبة وتعدّون الركاب.",
      ),
      plan: [
        {
          titre: tx("Comptez au départ et à l'arrivée", "عدّوا عند الانطلاق والوصول"),
          texte: tx(
            "Donnez à votre PCO le nombre de personnes montées, puis dites quand vous êtes arrivé. Une route coupée ? Alertez-le : il regarde l'état des axes.",
            "بلّغوا PCO بعدد الركاب، ثم أعلموه عند الوصول. هل الطريق مقطوع؟ نبّهوه: يطلع على حالة المحاور.",
          ),
        },
      ],
      limites: [
        tx("Vous n'entrez pas dans une zone interdite sans l'accord du module 2.", "لا تدخلون منطقة ممنوعة دون موافقة المقياس 2."),
      ],
    },
    pco: {
      court: tx("Prévoir et suivre les rotations", "برمجة الرحلات ومتابعتها"),
      mission: tx(
        "Vous organisez les bus : d'où ils partent, vers quel site, avec combien de personnes.",
        "تنظمون الحافلات: من أين تنطلق، ونحو أي موقع، وبكم شخصا.",
      ),
      plan: [
        {
          titre: tx("Prévoyez une rotation", "برمجوا رحلة"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Choisissez le site d'arrivée, l'évacuation, le lieu de départ, le nombre de personnes et de véhicules, puis « Prévoir la rotation ». Touchez « Départ » quand le bus part et « Arrivée » quand il arrive.",
            "اختاروا موقع الوصول والإخلاء ومكان الانطلاق وعدد الأشخاص والمركبات، ثم « برمجة الرحلة ». سجّلوا الانطلاق عندما تنطلق الحافلة، والوصول عندما تصل.",
          ),
          capture: cap("pco-outils", "Une rotation de bus vers un site ouvert", "رحلة حافلات نحو موقع مفتوح"),
          aSavoir: tx(
            "Il faut un site ouvert par le module 7 : sans lui, la rotation attend.",
            "يجب أن يفتح المقياس 7 موقعا: وبدونه تنتظر الرحلة.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne choisissez pas où loger les familles : c'est le module 7.",
          "لا تختارون مكان إيواء العائلات: هذا دور المقياس 7.",
        ),
      ],
    },
    pcf: {
      court: tx("Les bus et les chauffeurs", "الحافلات والسائقون"),
      mission: tx(
        "Vous trouvez assez de véhicules et de chauffeurs, et vous gardez une réserve pour les secours.",
        "توفرون ما يكفي من المركبات والسائقين، وتحتفظون باحتياط لفرق النجدة.",
      ),
      plan: [
        {
          titre: tx("Suivez les rotations", "تابعوا الرحلات"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Chaque ligne dit d'où part le bus, vers quel site, avec combien de personnes, et s'il est prévu, en route ou arrivé. Comparez avec les places libres du module 7.",
            "يبين كل سطر من أين تنطلق الحافلة ونحو أي موقع وبكم شخصا، وهل هي مبرمجة أو في الطريق أو وصلت. قارنوها بالأماكن الشاغرة لدى المقياس 7.",
          ),
          capture: cap("pcf-outils", "Une rotation de bus vers un site ouvert", "رحلة حافلات نحو موقع مفتوح"),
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
          "Vous ne transportez pas les blessés graves : c'est la Protection civile et le module 3.",
          "لا تنقلون الجرحى في حالة خطيرة: هذا دور الحماية المدنية والمقياس 3.",
        ),
      ],
    },
  },
});
