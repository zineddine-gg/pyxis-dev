// Module 10 : matériels et équipements divers. Le tronc commun est dans communs.ts ; ici, ce qui est propre au module.
import { tx } from "../guideContenu";
import { ficheDuModule } from "./communs";
import type { ModuleGuide } from "./typesModule";

export const MODULE_10: ModuleGuide = ficheDuModule({
  numero: 10,
  mission: tx(
    "Le module 10 trouve et prête le matériel qui manque aux secours. Son inventaire à jour vaut de l'or : c'est lui qui dit ce qui peut partir tout de suite.",
    "المقياس 10 يجد العتاد الذي ينقص فرق النجدة ويوفّره. جرده المحدّث ثمين: هو الذي يبين ما يمكن إرساله فورا.",
  ),
  demandes: [
    tx("Fournir aux secours le matériel qui leur manque", "تزويد مصالح النجدة بالعتاد الذي ينقصها"),
    tx("Donner la liste du matériel prêt à partir", "تقديم قائمة العتاد الجاهز للانطلاق"),
    tx("Envoyer les brigades forestières et guider sur les pistes", "إرسال الفرق الغابية والإرشاد عبر المسالك"),
  ],
  libere: true,
  fiches: {
    agent: {
      court: tx("Préparer, livrer, récupérer", "التحضير، التسليم، الاسترجاع"),
      mission: tx(
        "Vous sortez le matériel, vous le livrez sur place et vous le récupérez à la fin.",
        "تُخرجون العتاد وتسلّمونه في عين المكان وتسترجعونه في النهاية.",
      ),
      plan: [
        {
          titre: tx("Livrez au bon endroit", "سلّموا في المكان الصحيح"),
          texte: tx(
            "Ouvrez la position depuis « Mes tâches » et présentez-vous à la tente du PCO de la Protection civile. Dites dans votre compte rendu ce que vous avez laissé, et en quelle quantité.",
            "افتحوا الموقع من « مهامي » وتقدموا إلى خيمة PCO الحماية المدنية. واذكروا في تقريركم ما تركتموه وبأي كمية.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne prêtez pas de matériel hors demande : tout passe par votre PCF.",
          "لا تعيرون عتادا خارج الطلب: كل شيء يمر عبر PCF.",
        ),
      ],
    },
    pco: {
      court: tx("Le matériel sur le terrain", "العتاد في الميدان"),
      mission: tx(
        "Vous savez à tout moment où est le matériel prêté et ce qui reste disponible.",
        "تعرفون في كل لحظة أين يوجد العتاد المُعار وما بقي متوفرا.",
      ),
      plan: [
        {
          titre: tx("Suivez le matériel prêté", "تابعوا العتاد المُعار"),
          ou: tx("Mon équipe › Moyens", "فريقي › الوسائل"),
          texte: tx(
            "Votre module n'a pas d'outil à part : son outil, c'est l'inventaire. Les filtres « Disponibles », « Engagés » et « Indisponibles » disent ce qui peut encore partir.",
            "ليس لمقياسكم أداة خاصة: أداته هي الجرد. تبين المرشحات الوسائل المتوفرة والمستعملة وغير المتوفرة، أي ما يمكن إرساله بعد.",
          ),
        },
      ],
      limites: [
        tx("Vous ne réquisitionnez pas : la réquisition revient à l'autorité.", "لا تسخّرون الوسائل: التسخير يعود إلى السلطة."),
      ],
    },
    pcf: {
      court: tx("L'inventaire et les prêts", "الجرد والإعارة"),
      mission: tx(
        "Vous tenez l'inventaire et vous répondez vite : oui, combien, dans combien de temps.",
        "تحدّثون الجرد وتجيبون بسرعة: نعم، كم، وفي أي أجل.",
      ),
      plan: [
        {
          titre: tx("Donnez la liste du matériel prêt", "قدّموا قائمة العتاد الجاهز"),
          ou: tx("Mon équipe › Moyens", "فريقي › الوسائل"),
          texte: tx(
            "Changez l'état dès qu'un matériel part ou revient. La préparation des modules compte les moyens « Disponibles » : si l'inventaire est faux, la Protection civile compte sur du matériel qui n'existe pas.",
            "غيّروا الحالة بمجرد خروج العتاد أو رجوعه. تحسب جاهزية المقاييس الوسائل المتوفرة: إذا كان الجرد خاطئا، تعتمد الحماية المدنية على عتاد غير موجود.",
          ),
        },
      ],
      limites: [
        tx(
          "Vous ne réquisitionnez pas un matériel privé : demandez-le à l'autorité.",
          "لا تسخّرون عتادا خاصا: اطلبوا ذلك من السلطة.",
        ),
      ],
    },
  },
});
