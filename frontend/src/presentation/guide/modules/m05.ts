// Module 5 : solidarité, activités humanitaires et ravitaillement. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import { capturesDuModule, type ModuleGuide } from "./typesModule";

const cap = capturesDuModule(5);

export const MODULE_5: ModuleGuide = ficheDuModule({
  numero: 5,
  mission: tx(
    "Le module 5 nourrit et équipe les sinistrés : eau, repas, couvertures, aides en nature. Il ouvre des points de distribution et ravitaille aussi les équipes de secours.",
    "المقياس 5 يطعم المنكوبين ويجهّزهم: ماء ووجبات وأغطية وإعانات عينية. يفتح نقاط توزيع ويموّن أيضا فرق النجدة.",
  ),
  demandes: [
    tx("Apporter eau, repas et couvertures aux sinistrés", "توفير الماء والوجبات والأغطية للمنكوبين"),
    tx("Ouvrir un point de distribution des aides en nature", "فتح نقطة لتوزيع الإعانات العينية"),
    tx("Ravitailler les équipes de secours", "تموين فرق النجدة"),
  ],
  libere: true,
  fiches: {
    agent: {
      court: tx("Distribuer et compter", "التوزيع والعدّ"),
      mission: tx(
        "Vous livrez, vous distribuez et vous comptez les personnes servies, sans noter leur nom.",
        "توصلون وتوزعون وتعدّون المستفيدين دون تسجيل أسمائهم.",
      ),
      plan: [
        {
          titre: tx("Servez et donnez le nombre", "وزعوا واذكروا العدد"),
          texte: tx(
            "Dans votre compte rendu : combien de personnes servies, ce qui manque, si la file s'allonge. Votre PCO met à jour le point de distribution avec ce chiffre.",
            "في تقريركم: عدد المستفيدين، ما ينقص، وهل يطول الطابور. ويحدّث PCO نقطة التوزيع بهذا الرقم.",
          ),
        },
      ],
      limites: [
        tx("Vous ne faites pas de liste de noms des personnes aidées.", "لا تُعدّون قائمة بأسماء الأشخاص الذين تلقوا المساعدة."),
      ],
    },
    pco: {
      court: tx("Ouvrir et tenir les points de distribution", "فتح نقاط التوزيع وتسييرها"),
      mission: tx(
        "Vous placez les points de distribution là où sont les gens et vous suivez ce qui est donné.",
        "تضعون نقاط التوزيع حيث يوجد الناس وتتابعون ما يُوزَّع.",
      ),
      plan: [
        {
          titre: tx("Ouvrez un point de distribution", "افتحوا نقطة توزيع"),
          ou: tx("Terrain › Outils des modules", "الميدان › أدوات المقاييس"),
          texte: tx(
            "Touchez la carte pour placer le point, donnez son nom et ce qui est distribué (eau, vivres, produits non alimentaires), puis « Ouvrir le point ». Notez les personnes servies, et fermez le point quand il est vide.",
            "المسوا الخريطة لوضع النقطة، وأعطوها اسما وحددوا ما يُوزَّع (ماء، مواد غذائية، مواد غير غذائية)، ثم « فتح النقطة ». سجّلوا عدد المستفيدين، وأغلقوا النقطة عندما تنفد.",
          ),
          capture: cap("pco-outils", "Un point de distribution ouvert, avec les personnes servies", "نقطة توزيع مفتوحة مع عدد المستفيدين"),
          aSavoir: tx(
            "Un point ouvert apparaît chez les citoyens de la commune. Pensez à le fermer : sinon des gens se déplacent pour rien.",
            "تظهر النقطة المفتوحة لمواطني البلدية. لا تنسوا غلقها: وإلا تنقّل الناس دون فائدة.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne contrôlez pas l'hygiène des denrées : c'est le module 3.",
          "لا تراقبون نظافة المواد الغذائية: هذا دور المقياس 3.",
        ),
      ],
    },
    pcf: {
      court: tx("Stocks, dons, ravitaillement", "المخزون، التبرعات، التموين"),
      mission: tx(
        "Vous organisez les stocks et vous décidez ce qui part, en accord avec le module 7 pour les sites d'hébergement.",
        "تنظمون المخزون وتقررون ما يُرسل، بالتنسيق مع المقياس 7 بشأن مواقع الإيواء.",
      ),
      plan: [
        {
          titre: tx("Suivez les points de distribution", "تابعوا نقاط التوزيع"),
          ou: tx("Remontées › Outils des modules", "الحالات المرفوعة › أدوات المقاييس"),
          texte: tx(
            "Vous voyez sur la carte vos points et ceux du module 9 (eau), ouverts ou fermés, avec le nombre de personnes servies : c'est ce qui dit où renforcer.",
            "ترون على الخريطة نقاطكم ونقاط المقياس 9 (الماء)، مفتوحة أو مغلقة، مع عدد المستفيدين: وهذا ما يبين أين يجب الدعم.",
          ),
          capture: cap("pcf-outils", "Un point de distribution ouvert, avec les personnes servies", "نقطة توزيع مفتوحة مع عدد المستفيدين"),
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
        tx(
          "Les réserves de la wilaya sont saisies par les comptes de la wilaya, pas par la commune.",
          "تُسجَّل احتياطات الولاية من طرف حسابات الولاية وليس البلدية.",
        ),
      ],
    },
  },
});
