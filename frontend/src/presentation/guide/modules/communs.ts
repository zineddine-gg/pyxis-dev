// EQ02-484 : ce que les modules 2 à 13 font de la même façon (préparer, répondre à la Protection civile, s'engager,
// rendre compte). Chaque fichier mNN.ts ajoute ce qui est propre au module : son rôle, ce qu'on peut lui demander, ses
// outils, sa suite en relèvement. Le module 1 a sa fiche entière (m01.ts) : c'est lui qui demande.
import { tx, type Capture, type Etape, type Texte } from "../guideContenu";
import { capturesDuModule, type FicheRole, type ModuleGuide, type RoleModule } from "./typesModule";

export type FichePropre = {
  court: Texte;
  mission: Texte;
  /** Étapes propres au module, pendant le plan (ses outils) et après. */
  plan: Etape[];
  apres?: Etape[];
  limites: Texte[];
};

export type ModulePropre = {
  numero: number;
  mission: Texte;
  /** Actions que la Protection civile peut demander (libellés exacts de backend/app/modules/exercices/attendus.py). */
  demandes: Texte[];
  /** Le module n'est mobilisé en relèvement pour aucun type de catastrophe : il est libéré à la fin de l'urgence. */
  libere?: boolean;
  fiches: Record<RoleModule, FichePropre>;
};

type Cap = (nom: string, fr: string, ar: string) => Capture;

const liste = (avant: Texte, demandes: Texte[], apres: Texte): Texte => ({
  fr: `${avant.fr} ${demandes.map((d) => `« ${d.fr} »`).join(", ")}. ${apres.fr}`,
  ar: `${avant.ar} ${demandes.map((d) => `« ${d.ar} »`).join("، ")}. ${apres.ar}`,
});

function agent(p: ModulePropre, cap: Cap): FicheRole {
  const f = p.fiches.agent;
  return {
    court: f.court,
    mission: f.mission,
    demo: [`agent.m${p.numero}.elkseur@cadm.dz`],
    moments: {
      avant: [
        {
          titre: tx("Dites si vous êtes disponible", "بيّنوا إن كنتم متاحين"),
          ou: tx("Accueil", "الرئيسية"),
          texte: tx(
            "Le bouton vert « Disponible » veut dire que votre PCF peut vous envoyer. Touchez-le pour passer en « Indisponible » (congé, maladie), et remettez-le à votre retour.",
            "الزر الأخضر « متاح » يعني أن PCF يمكنه إرسالكم. المسوه لتصبحوا « غير متاح » (عطلة، مرض)، وأعيدوه عند عودتكم.",
          ),
          capture: cap("agent-accueil", "L'accueil de l'agent : disponible, et les accès utiles", "الصفحة الرئيسية للعون: متاح، والمداخل المفيدة"),
        },
        {
          titre: tx("Vérifiez vos téléphones", "تحققوا من هواتفكم"),
          ou: tx("Votre nom, en haut › Mon profil", "اسمكم في الأعلى › ملفي الشخصي"),
          texte: tx(
            "Votre PCO vous appelle sur ces numéros. Corrigez-les s'ils ont changé, puis « Enregistrer ».",
            "يتصل بكم PCO على هذين الرقمين. صححوهما إذا تغيّرا ثم « تسجيل ».",
          ),
        },
      ],
      alerte: [
        {
          titre: tx("On vous envoie : touchez « Je pars »", "تم إرسالكم: المسوا « أنا في الطريق »"),
          ou: tx("Accueil", "الرئيسية"),
          texte: tx(
            "La Protection civile a demandé votre module et votre PCF vous a choisi. Une fenêtre rouge s'ouvre et la mission passe en tête de l'accueil. « Je pars » suffit : votre PCO le voit aussitôt.",
            "طلبت الحماية المدنية مقياسكم واختاركم PCF. تفتح نافذة حمراء وتظهر المهمة في أعلى الصفحة الرئيسية. يكفي « أنا في الطريق »: يراه PCO فورا.",
          ),
          capture: cap("agent-mission", "La mission du moment, avec un seul grand bouton", "المهمة الحالية مع زر كبير واحد"),
        },
        {
          titre: tx("Faites ce que la Protection civile a demandé", "أنجزوا ما طلبته الحماية المدنية"),
          ou: tx("Menu › Mes tâches", "القائمة › مهامي"),
          texte: tx(
            "Sous « Missions demandées par la Protection civile », touchez « Je commence », puis dites quand c'est fait. La position s'ouvre sur la carte et le numéro de votre PCO est affiché. Le bouton rouge du bas avance avec vous, jusqu'à « Terminer la tâche ».",
            "أسفل « المهام التي طلبتها الحماية المدنية »، المسوا « أبدأ »، ثم بيّنوا متى تنتهون. يُفتح الموقع على الخريطة ورقم PCO معروض. والزر الأحمر في الأسفل يتقدم معكم حتى « إنهاء المهمة ».",
          ),
          capture: cap("agent-taches", "La mission demandée par la Protection civile et le compte rendu", "المهمة التي طلبتها الحماية المدنية والتقرير"),
          aSavoir: tx(
            "Une seule mission à la fois : terminez-la pour redevenir libre.",
            "مهمة واحدة في كل مرة: أنهوها لتصبحوا متفرغين من جديد.",
          ),
        },
        {
          titre: tx("Un problème sur place ? Prévenez", "مشكلة في الميدان؟ نبّهوا"),
          ou: tx("Mes tâches › Alerter mon PCO", "مهامي › تنبيه PCO الخاص بي"),
          texte: tx(
            "« Très grave » ou « Hors de contrôle », une phrase prête ou quelques mots à la voix, et l'alerte sonne chez votre PCO.",
            "« خطير جداً » أو « خارج السيطرة »، وجملة جاهزة أو بضع كلمات بالصوت، فيرنّ التنبيه عند PCO.",
          ),
        },
        {
          titre: tx("Envoyez votre compte rendu", "أرسلوا تقريركم"),
          ou: tx("Mes tâches › Compte rendu", "مهامي › التقرير"),
          texte: tx(
            "Touchez les phrases qui conviennent, complétez à la voix, puis « Envoyer le compte rendu ». Des nombres, jamais de noms de victimes.",
            "المسوا الجمل المناسبة، وأكملوا بالصوت، ثم « إرسال التقرير ». أعداد فقط، ولا أسماء ضحايا أبدا.",
          ),
        },
      ],
      plan: [
        {
          titre: tx("Le plan est déclenché : répondez à l'appel", "تم تفعيل المخطط: ردوا على الاستدعاء"),
          ou: tx("Menu › Appels", "القائمة › الاستدعاءات"),
          texte: tx(
            "« Je confirme ma participation » ou « Je suis indisponible ». Sans réponse, vous recevez un rappel et votre nom apparaît chez votre PCO. Répondre ne veut pas dire partir : vous partez quand votre PCF vous envoie.",
            "« أؤكد مشاركتي » أو « أنا غير متاح ». دون رد، تتلقون تذكيرا ويظهر اسمكم عند PCO. والرد لا يعني الانطلاق: تنطلقون عندما يرسلكم PCF.",
          ),
          capture: cap("agent-appels", "L'appel du plan, avec les deux réponses", "استدعاء المخطط مع الجوابين"),
        },
        ...f.plan,
        {
          titre: tx("Votre position et le réseau", "موقعكم والشبكة"),
          ou: tx("Bandeau bleu, en haut", "الشريط الأزرق في الأعلى"),
          texte: tx(
            "« Donner mon accord GPS » montre où vous êtes à votre PCO et à votre PCF, pendant le service seulement. Sans réseau, vos tâches restent lisibles et ce que vous faites part tout seul au retour de la connexion.",
            "« إعطاء موافقتي على تحديد الموقع » يبيّن مكانكم لـ PCO وPCF أثناء الخدمة فقط. ودون شبكة، تبقى مهامكم مقروءة وما تقومون به يُرسل وحده عند عودة الاتصال.",
          ),
          aSavoir: tx(
            "Vous retirez votre accord quand vous voulez ; les traces sont supprimées 30 jours après la levée du plan.",
            "يمكنكم سحب موافقتكم متى شئتم، وتُحذف الآثار بعد 30 يوما من رفع المخطط.",
          ),
        },
      ],
      apres: [
        ...(f.apres ?? []),
        {
          titre: tx("Terminez votre mission", "أنهوا مهمتكم"),
          ou: tx("Menu › Mes tâches", "القائمة › مهامي"),
          texte: tx(
            "Vérifiez que chaque mission est terminée et que son compte rendu est parti : votre PCF s'en sert pour le compte rendu du module.",
            "تأكدوا من أن كل مهمة منتهية وأن تقريرها أُرسل: يعتمد عليها PCF في تقرير المقياس.",
          ),
        },
      ],
    },
    limites: [
      ...f.limites,
      tx("Vous ne partez pas de vous-même : votre PCF vous envoie, à la demande de la Protection civile.", "لا تنطلقون من تلقاء أنفسكم: يرسلكم PCF بطلب من الحماية المدنية."),
    ],
  };
}

function pco(p: ModulePropre, cap: Cap): FicheRole {
  const f = p.fiches.pco;
  return {
    court: f.court,
    mission: f.mission,
    demo: [`resp.m${p.numero}.elkseur@cadm.dz`],
    moments: {
      avant: [
        {
          titre: tx("Voyez qui est disponible", "اطّلعوا على المتاحين"),
          ou: tx("Menu › Mon équipe", "القائمة › فريقي"),
          texte: tx(
            "« Agents » montre qui est disponible, en mission ou indisponible, avec son téléphone. « Moyens » montre ce que le module possède et ce qui est à contrôler.",
            "تعرض « الأعوان » من هو متاح أو في مهمة أو غير متاح، مع هاتفه. وتعرض « الوسائل » ما يملكه المقياس وما يجب مراقبته.",
          ),
          capture: cap("pco-agents", "Les agents du module et leur état", "أعوان المقياس وحالتهم"),
        },
      ],
      alerte: [
        {
          titre: tx("Un sinistre est confirmé : préparez-vous", "تأكد وقوع كارثة: استعدوا"),
          ou: tx("Menu › Alertes", "القائمة › التنبيهات"),
          texte: tx(
            "La Protection civile vérifie le signalement et part en premier. Si votre module est prévu pour ce type de catastrophe, vous êtes prévenu : regardez la gravité et le lieu, prévenez vos agents, préparez vos moyens. L'onglet « Renforts demandés » montre ce qu'on vous demande.",
            "تتحقق الحماية المدنية من البلاغ وتنطلق أولا. وإذا كان مقياسكم مقررا لهذا النوع من الكوارث، تُبلَّغون: اطلعوا على الخطورة والمكان، وأعلموا أعوانكم، وحضّروا وسائلكم. ويعرض تبويب « تعزيزات مطلوبة » ما يُطلب منكم.",
          ),
          capture: cap("pco-alertes", "Une alerte confirmée par la Protection civile", "تنبيه أكدته الحماية المدنية"),
        },
        {
          titre: tx("Dirigez vos agents envoyés en renfort", "قودوا أعوانكم المرسلين للتعزيز"),
          ou: tx("Menu › Interventions", "القائمة › التدخلات"),
          texte: tx(
            "Votre PCF choisit les agents ; sur place, c'est vous qui les dirigez. L'intervention de votre module montre où en est chacun. « Agents et moyens en plus » demande du renfort à votre PCF, « Hors de contrôle » le prévient si la situation vous dépasse.",
            "يختار PCF الأعوان؛ وفي عين المكان، أنتم من يقودهم. يبين تدخل مقياسكم أين وصل كل واحد. « أعوان ووسائل إضافية » يطلب الدعم من PCF، و« خارج السيطرة » يُعلمه إذا تجاوزكم الوضع.",
          ),
        },
        {
          titre: tx("Coordonnez-vous avec la Protection civile", "نسّقوا مع الحماية المدنية"),
          ou: tx("Menu › Coordination de l'intervention", "القائمة › تنسيق التدخل"),
          texte: tx(
            "Ouvrez l'alerte : vous voyez le périmètre de sécurité, les modules engagés et le fil commun. Touchez une phrase prête ou dictez, puis envoyez à tous ou à certains modules.",
            "افتحوا التنبيه: ترون محيط الأمن والمقاييس المشاركة والخيط المشترك. المسوا جملة جاهزة أو أملوا، ثم أرسلوها إلى الجميع أو إلى بعض المقاييس.",
          ),
          capture: cap("pco-coordination", "Le fil commun entre la Protection civile et les modules", "الخيط المشترك بين الحماية المدنية والمقاييس"),
        },
      ],
      plan: [
        {
          titre: tx("Entrez dans le plan et rejoignez la tente", "ادخلوا إلى المخطط والتحقوا بالخيمة"),
          ou: tx("Accueil › Entrer › Terrain › Carte et postes", "الرئيسية › دخول › الميدان › الخريطة ومراكز القيادة"),
          texte: tx(
            "La carte montre la zone, l'évacuation et la tente du PCO de la Protection civile. « Rejoindre la tente » dit que vous êtes arrivé : le PCO de la Protection civile et votre PCF sont prévenus.",
            "تعرض الخريطة المنطقة والإخلاء وخيمة PCO الحماية المدنية. « الالتحاق بالخيمة » يعني أنكم وصلتم: يُبلَّغ PCO الحماية المدنية وPCF الخاص بكم.",
          ),
          capture: cap("pco-terrain", "La carte du plan et la tente à rejoindre", "خريطة المخطط والخيمة التي يجب الالتحاق بها"),
        },
        {
          titre: tx("Une évacuation est décidée : accusez réception", "تقرر إخلاء: أكدوا الاستلام"),
          ou: tx("Bandeau rouge, ou Terrain › Évacuations", "الشريط الأحمر، أو الميدان › عمليات الإخلاء"),
          texte: tx(
            "Touchez « Accuser réception ». La fiche donne la zone, les consignes et les modules prévenus : tous les modules mobilisés le sont d'office.",
            "المسوا « تأكيد الاستلام ». تعطي البطاقة المنطقة والتعليمات والمقاييس المبلَّغة: تُبلَّغ كل المقاييس المعبأة تلقائيا.",
          ),
        },
        {
          titre: tx("Lisez les demandes de la Protection civile", "اقرؤوا طلبات الحماية المدنية"),
          ou: tx("Coordination › Demandes de la PC", "التنسيق › طلبات الحماية المدنية"),
          texte: liste(
            tx("Elle demande une action précise, choisie dans la liste de votre module :", "تطلب إجراء محددا من قائمة مقياسكم:"),
            p.demandes,
            tx("Votre PCF engage les agents et répond ; vous faites exécuter sur place.", "يجند PCF الأعوان ويرد؛ وأنتم تتابعون التنفيذ في عين المكان."),
          ),
          capture: cap("pco-demandes-pc", "Une action demandée à votre module", "إجراء مطلوب من مقياسكم"),
        },
        ...f.plan,
        {
          titre: tx("Relancez ceux qui n'ont pas répondu", "ذكّروا من لم يرد"),
          ou: tx("Mon équipe › Agents sans réponse", "فريقي › أعوان بلا رد"),
          texte: tx(
            "Vos agents sont appelés dès le déclenchement. Relancez avec un message prêt, ou appelez-les : leur numéro est affiché.",
            "يُستدعى أعوانكم بمجرد التفعيل. ذكّروهم برسالة جاهزة أو اتصلوا بهم: رقمهم معروض.",
          ),
        },
        {
          titre: tx("Envoyez un point de situation", "أرسلوا تقرير وضع"),
          ou: tx("Menu du plan › Point de situation", "قائمة المخطط › تقرير الوضع"),
          texte: tx(
            "Des chiffres seulement, sans aucun nom. Touchez les moyens engagés de votre module, puis dites ce que vous attendez des autres modules. « Envoyer au PCF » : votre directeur le reçoit tout de suite.",
            "أرقام فقط، دون أي اسم. المسوا وسائل مقياسكم المستعملة، ثم بيّنوا ما تنتظرونه من المقاييس الأخرى. « إرسال إلى PCF »: يتلقاه مديركم فورا.",
          ),
          capture: cap("pco-point", "Le point de situation du module", "تقرير وضع المقياس"),
        },
      ],
      apres: [
        ...(f.apres ?? []),
        p.libere
          ? {
              titre: tx("Votre module est libéré", "مقياسكم محرَّر"),
              texte: tx(
                "Au passage en relèvement, votre module n'est plus mobilisé. Faites terminer les missions en cours et aidez votre PCF à écrire le compte rendu de l'urgence.",
                "عند الانتقال إلى التعافي، لا يبقى مقياسكم معبأ. أنهوا المهام الجارية وساعدوا PCF على كتابة تقرير الاستعجال.",
              ),
            }
          : {
              titre: tx("Relèvement : envoyez le point de votre module", "التعافي: أرسلوا تقرير وضع مقياسكم"),
              ou: tx("Menu du plan › Point de situation", "قائمة المخطط › تقرير الوضع"),
              texte: tx(
                "En relèvement, la Protection civile est libérée et chaque module qui reste mobilisé envoie son propre point, toutes les 2 heures par défaut. Vous recevez un rappel ; en retard, votre PCF est prévenu.",
                "في مرحلة التعافي، تُحرَّر الحماية المدنية ويرسل كل مقياس باق تقريره الخاص، كل ساعتين افتراضيا. تتلقون تذكيرا؛ وعند التأخر يُبلَّغ PCF.",
              ),
              aSavoir: tx(
                "Les modules qui restent mobilisés dépendent du type de catastrophe : l'application les fixe, personne ne les choisit.",
                "تتوقف المقاييس الباقية على نوع الكارثة: يحددها التطبيق ولا يختارها أحد.",
              ),
            },
      ],
    },
    limites: [
      ...f.limites,
      tx("Vous ne confirmez pas les signalements : seule la Protection civile le fait.", "لا تؤكدون البلاغات: الحماية المدنية وحدها تفعل ذلك."),
      tx("Vous ne demandez pas un autre module : dites le besoin dans votre point de situation ou dans la coordination, la Protection civile fait la demande.", "لا تطلبون مقياسا آخر: اذكروا الحاجة في تقرير الوضع أو في التنسيق، والحماية المدنية تقدم الطلب."),
    ],
  };
}

function pcf(p: ModulePropre, cap: Cap): FicheRole {
  const f = p.fiches.pcf;
  return {
    court: f.court,
    mission: f.mission,
    demo: [`pcf.m${p.numero}.elkseur@cadm.dz`],
    moments: {
      avant: [
        {
          titre: tx("Composez votre équipe", "شكّلوا فريقكم"),
          ou: tx("Menu › Mon équipe", "القائمة › فريقي"),
          texte: tx(
            "Désignez vos deux suppléants (ce sont les PCO), puis vos agents, parmi les comptes proposés. Le président de l'APC (commune) ou le wali (wilaya) vous a désigné, vous.",
            "عيّنوا نائبيكم (وهما PCO)، ثم أعوانكم، من بين الحسابات المقترحة. أما أنتم، فقد عيّنكم رئيس المجلس الشعبي البلدي (البلدية) أو الوالي (الولاية).",
          ),
          capture: cap("pcf-equipe", "Les suppléants, les agents et les moyens du module", "نواب المقياس وأعوانه ووسائله"),
          aSavoir: tx(
            "Une fois le plan du semestre soumis, l'équipe est figée jusqu'au semestre suivant.",
            "بعد تقديم مخطط السداسي، يصبح الفريق ثابتا إلى السداسي الموالي.",
          ),
        },
        {
          titre: tx("Recensez et contrôlez vos moyens", "أحصوا وسائلكم وراقبوها"),
          ou: tx("Mon équipe › Moyens", "فريقي › الوسائل"),
          texte: tx(
            "Ajoutez chaque véhicule, engin ou matériel avec sa quantité. Tenez l'état à jour et touchez « Contrôlé aujourd'hui » après chaque vérification.",
            "أضيفوا كل مركبة أو آلية أو عتاد مع الكمية. حدّثوا الحالة والمسوا « رُوقبت اليوم » بعد كل مراقبة.",
          ),
          capture: cap("pcf-moyens", "Les moyens du module, leur état et leur contrôle", "وسائل المقياس وحالتها ومراقبتها"),
        },
        {
          titre: tx("Remplissez la fiche du module", "املؤوا بطاقة المقياس"),
          ou: tx("Plan ORSEC › Le plan › Fiche du module", "مخطط ORSEC › المخطط › بطاقة المقياس"),
          texte: tx(
            "Quatre parties : responsable et suppléants, agents, moyens, missions (déjà écrites : rangez-les entre urgence et relèvement). Puis « Remettre au secrétaire général ».",
            "أربعة أجزاء: المسؤول والنائبان، الأعوان، الوسائل، المهام (مكتوبة مسبقا: رتّبوها بين الاستعجال والتعافي). ثم « تسليمها إلى الأمين العام ».",
          ),
          capture: cap("pcf-fiche", "La fiche du module à remplir", "بطاقة المقياس للملء"),
        },
        {
          titre: tx("Venez à la commission", "احضروا اللجنة"),
          ou: tx("Plan ORSEC › Le plan › Commission", "مخطط ORSEC › المخطط › اللجنة"),
          texte: tx(
            "Lisez la convocation, touchez « Je suis présent » le jour de la réunion, puis déposez les remarques de votre module. Le procès-verbal ne se clôt qu'avec les 13 modules présents.",
            "اقرؤوا الاستدعاء، والمسوا « أنا حاضر » يوم الاجتماع، ثم أودعوا ملاحظات مقياسكم. لا يُختم المحضر إلا بحضور المقاييس الثلاثة عشر.",
          ),
        },
      ],
      alerte: [
        {
          titre: tx("La Protection civile demande votre module", "الحماية المدنية تطلب مقياسكم"),
          ou: tx("Menu › Remontées › Demandes à traiter", "القائمة › الحالات المرفوعة › طلبات للمعالجة"),
          texte: tx(
            "Vous lisez la mission, le lieu et l'urgence. « Envoyer des agents », ou « Refuser » avec un motif. Répondez vite : sans réponse, vous êtes relancé, puis la Protection civile est prévenue.",
            "تقرؤون المهمة والمكان ودرجة الاستعجال. « إرسال الأعوان »، أو « رفض » مع السبب. أجيبوا بسرعة: دون رد، تتلقون تذكيرا ثم تُبلَّغ الحماية المدنية.",
          ),
          capture: cap("pcf-demandes", "Un renfort demandé à votre module", "تعزيز مطلوب من مقياسكم"),
        },
        {
          titre: tx("Choisissez les agents par leur nom", "اختاروا الأعوان بأسمائهم"),
          ou: tx("Remontées › Envoyer des agents", "الحالات المرفوعة › إرسال الأعوان"),
          texte: tx(
            "Les plus proches sont en tête de liste, un agent déjà en mission ne peut pas partir. Ajoutez des moyens de votre inventaire si besoin, puis « Envoyer ». Votre PCO les dirige sur place.",
            "الأقرب في أعلى القائمة، والعون الموجود في مهمة لا يمكنه الانطلاق. أضيفوا وسائل من جردكم عند الحاجة، ثم أرسلوا. يقودهم PCO في عين المكان.",
          ),
          capture: cap("pcf-envoyer", "Le choix des agents et des moyens à envoyer", "اختيار الأعوان والوسائل المرسلة"),
        },
      ],
      plan: [
        {
          titre: tx("Engagez votre module", "أشركوا مقياسكم"),
          ou: tx("Accueil › Entrer › Situation › Modules mobilisés", "الرئيسية › دخول › الوضع › المقاييس المعبأة"),
          texte: tx(
            "Au déclenchement, votre module est « En attente » : il se prépare. « Engager mon module », avec un motif, permet à vos agents de partir. Si vous acceptez un renfort de la Protection civile, l'engagement se fait tout seul.",
            "عند التفعيل، يكون مقياسكم « في الانتظار »: يستعد فقط. « إشراك مقياسي في الميدان » مع السبب يسمح لأعوانكم بالانطلاق. وإذا قبلتم تعزيزا للحماية المدنية، يتم الإشراك تلقائيا.",
          ),
          capture: cap("pcf-engager", "Votre module en attente et le bouton pour l'engager", "مقياسكم في الانتظار وزر إشراكه"),
        },
        {
          titre: tx("Répondez aux demandes de la Protection civile", "أجيبوا على طلبات الحماية المدنية"),
          ou: tx("Messages › Demandes de la PC", "الرسائل › طلبات الحماية المدنية"),
          texte: liste(
            tx("Elle peut vous demander :", "يمكنها أن تطلب منكم:"),
            p.demandes,
            tx("« Engager des agents » d'abord, puis « Faite » quand c'est terminé. « Impossible » demande un motif.", "« تجنيد أعوان » أولا، ثم « منجزة » عند الانتهاء. ويتطلب « مستحيل » سببا."),
          ),
          capture: cap("pcf-demandes-pc", "Une demande de la Protection civile à traiter", "طلب من الحماية المدنية للمعالجة"),
        },
        {
          titre: tx("Dites si votre module est prêt", "صرّحوا بجاهزية مقياسكم"),
          ou: tx("Messages › Préparation des modules", "الرسائل › جاهزية المقاييس"),
          texte: tx(
            "L'écran compte vos agents disponibles et vos moyens prêts. Choisissez « Prêt » ou « Pas prêt » (avec un motif), puis « Déclarer » : l'autorité et la Protection civile le voient.",
            "تحسب الشاشة أعوانكم المتاحين ووسائلكم الجاهزة. اختاروا « جاهزة » أو « غير جاهزة » (مع السبب)، ثم « تصريح »: تراه السلطة والحماية المدنية.",
          ),
          capture: cap("pcf-preparation", "La préparation du module, à déclarer", "جاهزية المقياس للتصريح بها"),
        },
        ...f.plan,
        {
          titre: tx("Parlez aux autres PCF", "تواصلوا مع مسؤولي PCF الآخرين"),
          ou: tx("Messages › Messages des PCF, Décisions des PCF", "الرسائل › رسائل مسؤولي PCF، قرارات مسؤولي PCF"),
          texte: tx(
            "Une phrase prête et une précision à la voix suffisent ; l'autorité lit aussi ce fil. Ce qui est décidé ensemble s'enregistre dans « Décisions des PCF » : les modules concernés sont prévenus.",
            "تكفي جملة جاهزة وتوضيح بالصوت؛ وتقرأ السلطة أيضا هذا الخيط. وما يُقرَّر معا يُسجَّل في « قرارات مسؤولي PCF »: تُبلَّغ المقاييس المعنية.",
          ),
        },
      ],
      apres: [
        ...(f.apres ?? []),
        {
          titre: tx("Remettez le compte rendu du module", "سلّموا تقرير المقياس"),
          ou: tx("Plan ORSEC › Le plan › Comptes rendus", "مخطط ORSEC › المخطط › تقارير المقاييس"),
          texte: tx(
            "Le compte rendu de l'urgence est demandé au passage en relèvement. « Rédiger », puis « Générer un brouillon IA » si vous voulez partir des faits enregistrés. Relisez, corrigez, « Remettre le compte rendu ».",
            "يُطلب تقرير الاستعجال عند الانتقال إلى التعافي. « تحرير »، ثم « إنشاء مسودة بالذكاء الاصطناعي » إن أردتم الانطلاق من الوقائع المسجلة. راجعوا وصححوا، ثم « تسليم التقرير ».",
          ),
          capture: cap("pcf-compte-rendu", "Le compte rendu du module", "تقرير المقياس"),
          aSavoir: p.libere
            ? tx(
                "Votre module est libéré au passage en relèvement, mais le plan ne peut pas être levé sans ce compte rendu.",
                "يُحرَّر مقياسكم عند الانتقال إلى التعافي، لكن لا يمكن رفع المخطط دون هذا التقرير.",
              )
            : tx(
                "Si votre module reste mobilisé en relèvement, un second compte rendu est demandé pour cette phase. Le plan ne peut pas être levé tant qu'il en manque un.",
                "إذا بقي مقياسكم معبأ في مرحلة التعافي، يُطلب تقرير ثان عن هذه المرحلة. ولا يمكن رفع المخطط ما دام أحد التقارير ناقصا.",
              ),
        },
      ],
    },
    limites: [
      ...f.limites,
      tx("Vous ne déclenchez pas le plan et ne décidez pas l'évacuation : c'est le président de l'APC ou le wali.", "لا تفعّلون المخطط ولا تقررون الإخلاء: هذا دور رئيس المجلس الشعبي البلدي أو الوالي."),
      tx("Vous n'envoyez pas le point de situation : c'est votre PCO, depuis le terrain.", "لا ترسلون تقرير الوضع: هذا دور PCO من الميدان."),
    ],
  };
}

/** La fiche complète d'un module : le tronc commun et ce qui lui est propre. */
export function ficheDuModule(p: ModulePropre): ModuleGuide {
  const cap = capturesDuModule(p.numero);
  return { numero: p.numero, mission: p.mission, fiches: { agent: agent(p, cap), pco: pco(p, cap), pcf: pcf(p, cap) } };
}
