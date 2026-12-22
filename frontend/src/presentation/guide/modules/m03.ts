// Module 3 : prise en charge médicale et psychologique, hygiène des lieux. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(3);

export const MODULE_3: ModuleGuide = ficheDuModule({
  numero: 3,
  mission: tx(
    "Le module 3 soigne : il reçoit les blessés, donne les places libres dans les hôpitaux, soutient les personnes choquées et contrôle l'hygiène des lieux d'accueil et des denrées.",
    "المقياس 3 يعالج: يستقبل الجرحى، ويبيّن الأماكن الشاغرة في المستشفيات، ويدعم المصدومين نفسيا، ويراقب نظافة أماكن الاستقبال والمواد الغذائية.",
  ),
  demandes: [
    tx("Donner le nombre de places disponibles dans les hôpitaux", "تقديم عدد الأماكن المتوفرة في المستشفيات"),
    tx("Recevoir les blessés évacués par la Protection civile", "استقبال الجرحى الذين تجليهم الحماية المدنية"),
    tx("Envoyer une équipe de soutien psychologique", "إرسال فريق للدعم النفسي"),
    tx("Contrôler l'hygiène des sites d'accueil", "مراقبة نظافة مواقع الاستقبال"),
    tx("Contrôler les denrées distribuées aux sinistrés", "مراقبة المواد الغذائية الموزعة على المنكوبين"),
    tx("Installer un poste médical avancé près du site", "تنصيب مركز طبي متقدم قرب الموقع"),
    tx("Préparer la prise en charge des brûlés et des asphyxiés", "تحضير التكفل بالمصابين بالحروق والاختناق"),
  ],
  libere: true,
  fiches: {
    agent: {
      court: tx("Soigner, soutenir, contrôler l'hygiène", "العلاج، الدعم، مراقبة النظافة"),
      mission: tx(
        "Vous êtes au poste médical avancé, dans l'ambulance ou sur un site d'accueil. Vous prenez en charge les blessés et les personnes choquées.",
        "أنتم في المركز الطبي المتقدم أو في سيارة الإسعاف أو في موقع استقبال. تتكفلون بالجرحى وبالمصدومين نفسيا.",
      ),
      plan: [
        {
          titre: tx("Des chiffres, jamais de noms", "أرقام فقط، ولا أسماء أبدا"),
          texte: tx(
            "Dans l'application, vous écrivez « 3 blessés pris en charge », pas qui ils sont ni ce qu'ils ont. Le dossier médical reste à l'hôpital (loi 25-11).",
            "في التطبيق، تكتبون « 3 جرحى تم التكفل بهم »، دون ذكر من هم ولا ما أصابهم. ويبقى الملف الطبي في المستشفى (القانون 25-11).",
          ),
        },
      ],
      limites: [
        tx(
          "Vous n'entrez pas dans le périmètre de danger : la Protection civile vous amène les blessés.",
          "لا تدخلون محيط الخطر: الحماية المدنية تُحضر إليكم الجرحى.",
        ),
      ],
    },
    pco: {
      court: tx("Poste médical, blessés, soutien psychologique", "المركز الطبي، الجرحى، الدعم النفسي"),
      mission: tx(
        "Vous dirigez les équipes de santé sur place et vous dites où il reste de la place pour les blessés.",
        "تقودون الفرق الصحية في عين المكان وتبيّنون أين توجد أماكن للجرحى.",
      ),
      plan: [
        {
          titre: tx("Donnez les places et suivez les blessés", "بيّنوا الأسرّة وتابعوا الجرحى"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Ajoutez l'établissement avec ses lits au total et ses lits libres, puis « Mettre à jour les places » à chaque changement. « Enregistrer l'évacuation » note le départ, le nombre de blessés et l'établissement ; « Signaler l'arrivée » la termine.",
            "أضيفوا المؤسسة مع مجموع الأسرّة والأسرّة الشاغرة، ثم « تحديث الأسرّة » عند كل تغيير. و« تسجيل الإجلاء » يدوّن الانطلاق وعدد الجرحى والمؤسسة؛ ثم تعلنون الوصول لإنهائه.",
          ),
          capture: cap("pco-outils", "Les places à l'hôpital et les évacuations sanitaires, en chiffres", "الأسرّة في المستشفى والإجلاء الصحي بالأرقام"),
          aSavoir: tx("Chiffres seulement : aucun nom, aucun diagnostic (loi 25-11).", "أرقام فقط: لا اسم ولا تشخيص (القانون 25-11)."),
        },
      ],
      limites: [
        tx(
          "Vous ne donnez pas le bilan officiel des victimes : c'est le point de situation de la Protection civile.",
          "لا تقدمون الحصيلة الرسمية للضحايا: هذا دور تقرير الوضع الصادر عن الحماية المدنية.",
        ),
      ],
    },
    pcf: {
      court: tx("Hôpitaux, équipes, hygiène", "المستشفيات، الفرق، النظافة"),
      mission: tx(
        "Vous organisez les hôpitaux et les équipes, et vous répondez à la Protection civile quand elle cherche des places.",
        "تنظمون المستشفيات والفرق، وتجيبون الحماية المدنية عندما تبحث عن أماكن.",
      ),
      plan: [
        {
          titre: tx("Tenez les places à jour", "حدّثوا الأسرّة"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "La Protection civile et l'autorité lisent les lits libres ici : un chiffre ancien envoie un blessé au mauvais endroit. Mettez à jour dès que ça change.",
            "تقرأ الحماية المدنية والسلطة الأسرّة الشاغرة هنا: رقم قديم قد يوجّه جريحا إلى المكان الخطأ. حدّثوها بمجرد تغيرها.",
          ),
          capture: cap("pcf-outils", "Les places à l'hôpital et les évacuations sanitaires, en chiffres", "الأسرّة في المستشفى والإجلاء الصحي بالأرقام"),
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
            "Votre module suit la mesure « Soutien psychologique et services de santé ». « Remplir » : non commencée, en cours ou faite, avec un commentaire à la voix. L'autorité la voit et elle figure au rapport de levée.",
            "يتابع مقياسكم التدبير « الدعم النفسي والخدمات الصحية ». « ملء »: لم تبدأ أو قيد الإنجاز أو منجزة، مع تعليق بالصوت. تراه السلطة ويظهر في تقرير الرفع.",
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
          "Vous n'écrivez jamais le nom ou l'état d'un patient dans l'application.",
          "لا تكتبون أبدا اسم مريض أو حالته في التطبيق.",
        ),
      ],
    },
  },
});
