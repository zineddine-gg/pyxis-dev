// Module 6 : énergie. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(6);

export const MODULE_6: ModuleGuide = ficheDuModule({
  numero: 6,
  mission: tx(
    "Le module 6 s'occupe du gaz et de l'électricité : il coupe pour éviter une explosion ou une électrocution, cherche les fuites, éclaire les secours et rétablit le réseau quand la zone est sûre.",
    "المقياس 6 يتكفل بالغاز والكهرباء: يقطعهما لتفادي انفجار أو صعقة، ويبحث عن التسربات، ويوفر الإنارة للنجدة، ويعيد الشبكة عندما تصبح المنطقة آمنة.",
  ),
  demandes: [
    tx("Couper le gaz du secteur", "قطع الغاز عن القطاع"),
    tx("Couper l'électricité du secteur", "قطع الكهرباء عن القطاع"),
    tx("Installer un groupe électrogène et un éclairage", "تنصيب مولد كهربائي وإنارة"),
    tx("Fournir des bouteilles de gaz aux sinistrés", "توفير قارورات الغاز للمنكوبين"),
    tx("Rétablir le réseau dès que la zone est sûre", "إعادة الشبكة بمجرد أن تصبح المنطقة آمنة"),
    tx("Chercher et arrêter les fuites de gaz", "البحث عن تسربات الغاز وإيقافها"),
    tx("Couper les postes électriques menacés par l'eau", "قطع المحولات الكهربائية المهددة بالمياه"),
  ],
  fiches: {
    agent: {
      court: tx("Couper, vérifier, rétablir", "القطع، التحقق، الإعادة"),
      mission: tx(
        "Vous coupez le gaz ou l'électricité du secteur demandé, vous cherchez les fuites et vous installez l'éclairage des secours.",
        "تقطعون الغاز أو الكهرباء عن القطاع المطلوب، وتبحثون عن التسربات، وتنصبون الإنارة لفرق النجدة.",
      ),
      plan: [
        {
          titre: tx("Confirmez la coupure", "أكدوا القطع"),
          texte: tx(
            "Dites dans votre compte rendu quel secteur est coupé et à quelle heure : les secours attendent cette confirmation pour entrer.",
            "اذكروا في تقريركم أي قطاع تم قطعه وفي أي ساعة: تنتظر فرق النجدة هذا التأكيد للدخول.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne rétablissez pas le réseau sans l'accord de votre PCO : la zone doit être sûre.",
          "لا تعيدون الشبكة دون موافقة PCO: يجب أن تكون المنطقة آمنة.",
        ),
      ],
    },
    pco: {
      court: tx("Gaz, électricité, éclairage des secours", "الغاز، الكهرباء، إنارة النجدة"),
      mission: tx(
        "Vous faites couper ou rétablir, secteur par secteur, et tout le monde voit où en est le réseau.",
        "تأمرون بالقطع أو الإعادة، قطاعا بقطاع، ويرى الجميع حالة الشبكة.",
      ),
      plan: [
        {
          titre: tx("Indiquez l'état du réseau", "بيّنوا حالة الشبكة"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Choisissez « Électricité » ou « Gaz », nommez le secteur, puis « Normal », « Perturbé » ou « Coupé » avec le nombre de foyers touchés. « Mettre à jour » dès que ça change.",
            "اختاروا « الكهرباء » أو « الغاز »، وسمّوا القطاع، ثم « عادي » أو « مضطرب » أو « مقطوع » مع عدد الأسر المتضررة. و« تحديث » بمجرد أي تغيير.",
          ),
          capture: cap("pco-outils", "L'état du réseau par secteur : gaz et électricité", "حالة الشبكة حسب القطاع: الغاز والكهرباء"),
          aSavoir: tx(
            "Vous et votre PCO (ou PCF) écrivez ; l'autorité et la Protection civile lisent. Après la levée du plan, tout reste en lecture seule.",
            "تكتبون أنتم وPCO (أو PCF)؛ وتقرأ السلطة والحماية المدنية. وبعد رفع المخطط، يبقى كل شيء للاطلاع فقط.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne décidez pas seul qu'une zone est sûre : voyez avec la Protection civile et le module 13.",
          "لا تقررون وحدكم أن المنطقة آمنة: نسّقوا مع الحماية المدنية والمقياس 13.",
        ),
      ],
    },
    pcf: {
      court: tx("Le réseau et les équipes d'énergie", "الشبكة وفرق الطاقة"),
      mission: tx(
        "Vous engagez les équipes et vous fixez l'ordre des réparations : d'abord les secours, les hôpitaux et les sites d'hébergement.",
        "تجنّدون الفرق وتحددون ترتيب الإصلاحات: النجدة والمستشفيات ومواقع الإيواء أولا.",
      ),
      plan: [
        {
          titre: tx("Suivez les secteurs coupés", "تابعوا القطاعات المقطوعة"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Chaque ligne donne le secteur, l'état et les foyers touchés. Comparez avec les demandes de la Protection civile avant de rétablir.",
            "يعطي كل سطر القطاع والحالة والأسر المتضررة. قارنوها بطلبات الحماية المدنية قبل إعادة الشبكة.",
          ),
          capture: cap("pcf-outils", "L'état du réseau par secteur : gaz et électricité", "حالة الشبكة حسب القطاع: الغاز والكهرباء"),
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
          "Vous ne remettez pas le gaz tant que la Protection civile travaille dans le secteur.",
          "لا تعيدون الغاز ما دامت الحماية المدنية تعمل في القطاع.",
        ),
      ],
    },
  },
});
