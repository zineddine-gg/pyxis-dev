"""Suite 9, tâche 64 : référentiel des actions attendues pendant un plan ORSEC, par type de catastrophe (C1 à C10), par
module (1 à 13) et par phase (urgence, relèvement).

À quoi il sert : la note de l'exercice (tâche 65) vérifie ces actions, et le scénario de l'IA (tâche 68) s'en sert pour
ses événements. Les demandes précises de la Protection civile à un module (tâche 66) sont les actions « pc_demande »
de ce fichier : c'est la liste fermée de chaque module.

D'où il vient (chaque ligne donne sa source, `Source`) :
- canevas ORSEC 2022 de la commune, fiche 07د (missions de chaque module : 7د-1 urgence, 7د-2 évaluation et contrôle,
  7د-3 réhabilitation), fiche 05 (déroulement du plan), fiche 06أ (missions du PCF), fiche 08 (mobilisation des
  ressources du module) : `references/canevas/canevas_orsec_commune_2022.txt` ;
- décret exécutif 19-59 (art. 16 à 18, phases ; art. 28 à 40, PCF et PCO, déclenchement et levée ; art. 43, modules ;
  art. 46 à 48, ressources, exercices et rapport) et loi 24-04 (art. 10, 68, 78, 80, 83) : `references/textes/`.
Le repère d'une source est un passage exact du fichier (après suppression des marques de direction et des espaces en
double) : le test `test_suite9_attendus.py` vérifie qu'il y est.

Ce que les textes ne disent pas est marqué « choix de l'application » (`choix`) : qui fait l'action dans l'application,
les délais indicatifs (aucun texte n'en fixe : le canevas dit seulement « في أقرب الآجال », au plus vite), l'adaptation
d'une mission au type de catastrophe, la confirmation par la Protection civile (OC-11), l'évacuation au déclenchement
(choix du 10/12). Le canevas a trois phases ; l'application en a deux : les tâches d'« évaluation et contrôle » (7د-2)
sont faites pendant les deux phases (règle du projet).

Décisions du chef de projet (18/12) appliquées ici : seuls les modules prévus pour le type sont mobilisés (table
`seed.TYPES`, lue telle quelle et jamais modifiée) ; sur le terrain, c'est la Protection civile qui intervient : les
autres modules se préparent et agissent à sa demande (`pc_demande`) ; aucune tâche autonome de terrain n'est créée pour
eux (leurs propres actions sont l'engagement, la préparation, l'accusé d'évacuation, les comptes rendus, et pour les
modules 4 et 13 l'information et le bilan).

Codes : `U-` urgence, `R-` relèvement ; `AU` autorité, `Mxx` module ; un code ne change jamais et n'est jamais
réutilisé (la note et les scénarios les gardent).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

URGENCE = "urgence"
RELEVEMENT = "rehabilitation"
PHASES = (URGENCE, RELEVEMENT)

# Qui fait l'action : l'autorité (P/APC ou wali), le directeur du poste de commandement fixe du module (PCF), le chef
# du module au poste de commandement opérationnel (PCO), les agents du module, ou les agents du module à la demande
# de la Protection civile (circuit PCO → PCF, puis PCF → PCF, lot L4).
ACTEURS = ("autorite", "pcf", "pco", "agents", "pc_demande")

# Fait qui fait partir le délai d'une action (la note, tâche 65, le lit dans les tables et le journal).
DEPUIS = (
    "signalement", "confirmation", "intervention", "hors_controle", "demande_declenchement", "declenchement",
    "evacuation", "demande_pc", "demande_interdiction", "demande_compte_rendu", "passage_releve",
)

# Contrôle que la note (tâche 65) fait pour dire si l'action est faite. « manuel » : la machine ne le voit pas dans les
# tables (le pilote de l'exercice le constate) ; jamais compté comme « fait » sans un geste humain.
CONTROLES = (
    "signalement_confirme", "intervention_lancee", "agents_sur_place", "perimetre_pose", "renfort_demande",
    "hors_controle", "demande_declenchement", "plan_declenche", "evacuation_decidee", "module_engage", "agents_prets",
    "accuse_evacuation", "tente_installee", "interdiction_prise", "demande_pc_executee", "point_situation_pc",
    "point_superieur", "compte_rendu_phase", "passage_releve", "point_situation_module", "mesure_releve", "levee",
    "rapport_art48", "manuel",
)

CHOIX_APPLICATION = "choix de l'application"
_ADAPTATION = "adaptation de la mission au type de catastrophe : choix de l'application"
_A_LA_DEMANDE = (
    "fait par les agents du module à la demande de la Protection civile (décision du 18/12) : choix de l'application"
)

# Délais indicatifs ajoutés par la tâche 64 aux paramètres (réglables par l'administrateur). Aucun texte n'en fixe :
# valeurs par défaut et bornes = choix de l'application. Nom de la colonne -> (défaut, minimum, maximum).
DELAIS_NOUVEAUX: dict[str, tuple[int, int, int]] = {
    "delai_confirmation_minutes": (10, 1, 240),  # signalement → confirmation par la Protection civile
    "delai_intervention_minutes": (10, 1, 240),  # confirmation → intervention lancée
    "delai_sur_place_minutes": (30, 5, 480),  # intervention → agents sur place
    "delai_hors_controle_minutes": (15, 1, 240),  # hors de contrôle → demande du PCF au P/APC ou au wali
    "delai_engagement_minutes": (30, 5, 480),  # déclenchement → module engagé par son PCF
    "delai_accuse_evacuation_minutes": (15, 1, 240),  # évacuation décidée → accusé de chaque module prévenu
    "delai_demande_pc_minutes": (30, 5, 480),  # demande de la Protection civile → « fait » ou « impossible »
}
# Délais qui existaient déjà dans les paramètres (choix de l'application, OC-13, L1, OC-12) et que le référentiel reprend.
DELAIS_EXISTANTS = (
    "delai_relance_minutes", "point_situation_minutes", "point_situation_releve_minutes", "point_superieur_minutes",
    "point_superieur_releve_minutes", "relance_interdiction_minutes", "rappel_compte_rendu_minutes",
    "appel_sans_reponse_minutes", "relance_renfort_minutes",
)

# Choix du 10/12 : l'autorité décide l'évacuation au déclenchement pour ces types (repris de l'application).
TYPES_EVACUATION = frozenset({"C1", "C2", "C4", "C5", "C6", "C9"})
# Modules prévenus d'une évacuation décidée (repris de l'application, `evacuations/models.py`) : 1, 2, 7, 12, et 3 s'il
# est mobilisé.
MODULES_EVACUATION = frozenset({1, 2, 3, 7, 12})


@dataclass(frozen=True)
class Source:
    fichier: str  # chemin sous `references/`
    repere: str  # passage exact du fichier
    citation: str  # ce qu'on affiche : texte, article ou fiche


@dataclass(frozen=True)
class Attendu:
    code: str
    phase: str
    module: int | None  # None : l'autorité du plan
    acteur: str
    ordre: int
    fr: str
    ar: str
    sources: tuple[Source, ...] = ()
    choix: str | None = None  # ce qui est un choix de l'application (tout, si aucune source)
    delai: str | None = None  # nom du réglage (paramètres) qui donne le délai indicatif
    depuis: str | None = None
    controle: str = "manuel"
    types: frozenset[str] | None = field(default=None)  # None : tous les types où le module est mobilisé

    @property
    def choix_application(self) -> bool:
        return not self.sources or self.choix is not None

    def vaut_pour(self, type_code: str) -> bool:
        return self.types is None or type_code in self.types


# ---------------------------------------------------------------------- sources

_DECRET = "textes/decret_19-59.txt"
_LOI = "textes/loi_24-04.txt"
_CANEVAS = "canevas/canevas_orsec_commune_2022.txt"


def _decret(article: int, objet: str) -> Source:
    return Source(_DECRET, f"Art. {article}. —", f"décret 19-59, art. {article} ({objet})")


def _loi(article: int, objet: str) -> Source:
    return Source(_LOI, f"Art. {article}. —", f"loi 24-04, art. {article} ({objet})")


def _canevas(fiche: str, passage: str) -> Source:
    return Source(_CANEVAS, passage, f"canevas ORSEC 2022 (commune), fiche {fiche} : « {passage} »")


D16 = _decret(16, "phase d'urgence")
D17 = _decret(17, "phase d'évaluation et de contrôle")
D18 = _decret(18, "phase de réhabilitation")
D28 = _decret(28, "déclenchement du plan de wilaya par le wali")
D33 = _decret(33, "levée du plan de wilaya")
D35 = _decret(35, "déclenchement du plan communal par le P/APC, qui en informe le wali")
D37 = _decret(37, "directeur du PCF de la commune")
D38 = _decret(38, "PCO sur le lieu de la catastrophe, dirigé par la protection civile")
D39 = _decret(39, "directeur du PCO : rendre compte régulièrement, demandes de renfort")
D40 = _decret(40, "levée du plan communal")
D43 = _decret(43, "modules d'intervention")
D46 = _decret(46, "ressources disponibles et opérationnelles à tout moment")
D48 = _decret(48, "rapport détaillé après la levée et après chaque simulation")
L10 = _loi(10, "information des citoyens sur les risques")
L68 = _loi(68, "priorités de la prise en charge des sinistrés")
L78 = _loi(78, "réserves stratégiques")
L80 = _loi(80, "réhabilitation : services essentiels, vie normale, reprise économique, santé")
L83 = _loi(83, "gestion des décombres")

# Fiche 05 (déroulement), 06أ (PCF), 08 (mobilisation des ressources du module), 07د-1/2/3 (missions des modules).
F05_URGENCE = _canevas("05أ", "إنقاذ الأشخاص ونجدتهم")
F05_LOGISTIQUE = _canevas("05أ", "وضع قاعدة لوجيستيكية")
F05_COMMUNICATION = _canevas("05أ", "إتصال خاص بالأزمة")
F05_RELEVEMENT = _canevas("05ج", "بقيادة مدير عمليات جديد")
F06_EVALUER = _canevas("06أ", "تقييم الوضعية في الميدان")
F06_MOBILISER = _canevas("06أ", "تعبئة الموارد وتجنيدها")
F06_RENDRE_COMPTE = _canevas("06أ", "تقديم عرض حال عن الوضعية")
F08_MOBILISATION = _canevas("08", "تعبئة موارد المقياس")
F07_RAPPORT = _canevas("07د-2", "إعداد تقرير مفصل حول نشاط")
F07_EVALUER = _canevas("07د-2", "تقييم الإجراءات المتخذة في")


# ---------------------------------------------------------------------- autorité du plan (P/APC ou wali)

_AUTORITE: tuple[Attendu, ...] = (
    Attendu("U-AU-01", URGENCE, None, "autorite", 50,
            "Décider sur la demande du PCF de la Protection civile et déclencher le plan",
            "البت في طلب مدير مركز القيادة الثابت للحماية المدنية وتفعيل المخطط",
            (D35, D28), "délai de décision indicatif : choix de l'application",
            "delai_relance_minutes", "demande_declenchement", "plan_declenche"),
    Attendu("U-AU-02", URGENCE, None, "autorite", 52,
            "Décider l'évacuation de la zone menacée au déclenchement",
            "تقرير إخلاء المنطقة المهددة عند تفعيل المخطط",
            (D16,), "évacuation décidée au déclenchement pour ces types : choix du 10/12",
            None, "declenchement", "evacuation_decidee", TYPES_EVACUATION),
    Attendu("U-AU-03", URGENCE, None, "autorite", 75,
            "Informer le wali (ou le ministre) de la situation, puis régulièrement",
            "إعلام الوالي (أو الوزير) بالوضعية ثم بانتظام",
            (D35, F06_RENDRE_COMPTE), "fréquence : choix de l'application (le décret dit « régulièrement »)",
            "point_superieur_minutes", "declenchement", "point_superieur"),
    Attendu("U-AU-04", URGENCE, None, "autorite", 95,
            "Passer le plan en phase de relèvement",
            "الانتقال بالمخطط إلى مرحلة التعافي",
            (D18,), "moment du passage décidé par l'autorité dans l'application : choix de l'application",
            None, None, "passage_releve"),
    Attendu("R-AU-01", RELEVEMENT, None, "autorite", 100,
            "Désigner le chef de module qui dirige les opérations du relèvement",
            "تعيين رئيس المقياس الذي يقود عمليات التعافي",
            (F05_RELEVEMENT,), "pas encore dans l'application : constaté par le pilote",
            None, "passage_releve", "manuel"),
    Attendu("R-AU-02", RELEVEMENT, None, "autorite", 125,
            "Continuer à informer le wali (ou le ministre) pendant le relèvement",
            "مواصلة إعلام الوالي (أو الوزير) خلال مرحلة التعافي",
            (D35, F06_RENDRE_COMPTE), "fréquence : choix de l'application",
            "point_superieur_releve_minutes", "passage_releve", "point_superieur"),
    Attendu("R-AU-03", RELEVEMENT, None, "autorite", 140,
            "Lever le plan",
            "رفع المخطط",
            (D40, D33), None, None, None, "levee"),
    Attendu("R-AU-04", RELEVEMENT, None, "autorite", 150,
            "Établir le rapport détaillé après la levée (ou après la simulation)",
            "إعداد التقرير المفصل بعد رفع المخطط (أو بعد المحاكاة)",
            (D48,), None, None, None, "rapport_art48"),
)


# ---------------------------------------------------------------------- module 1 : la Protection civile (urgence)

_M1_MISSION_SAUVETAGE = _canevas("07د-1", "ضمان كل عمليات البحث")
_M1_MISSION_EVACUATION = _canevas("07د-1", "إجلاء الضحايا نحو المؤسسات")

_PROTECTION_CIVILE: tuple[Attendu, ...] = (
    Attendu("U-M01-01", URGENCE, 1, "pco", 10,
            "Confirmer ou rejeter le signalement (gravité, type)",
            "تأكيد البلاغ أو رفضه (الخطورة، النوع)",
            (D39,), "la Protection civile reçoit seule chaque signalement et le confirme : choix de l'application (OC-11)",
            "delai_confirmation_minutes", "signalement", "signalement_confirme"),
    Attendu("U-M01-02", URGENCE, 1, "pco", 20,
            "Lancer l'intervention et envoyer des agents",
            "إطلاق التدخل وإرسال الأعوان",
            (D16, _M1_MISSION_SAUVETAGE, L68), "délai indicatif : choix de l'application",
            "delai_intervention_minutes", "confirmation", "intervention_lancee"),
    Attendu("U-M01-03", URGENCE, 1, "agents", 25,
            "Arriver sur place et le signaler",
            "الوصول إلى المكان والإبلاغ بذلك",
            (_M1_MISSION_SAUVETAGE,), "délai indicatif : choix de l'application",
            "delai_sur_place_minutes", "intervention", "agents_sur_place"),
    Attendu("U-M01-04", URGENCE, 1, "pco", 30,
            "Poser le périmètre de sécurité",
            "تحديد محيط الأمن",
            (D16,), "périmètre et consigne dans le fil de coordination : choix de l'application",
            None, "intervention", "perimetre_pose"),
    Attendu("U-M01-05", URGENCE, 1, "agents", 35,
            "Évacuer les victimes vers les établissements de santé",
            "إجلاء الضحايا نحو المؤسسات الاستشفائية",
            (_M1_MISSION_EVACUATION,), None, None, "intervention", "manuel"),
    Attendu("U-M01-06", URGENCE, 1, "pco", 38,
            "Demander à un autre module l'action précise qui manque",
            "طلب الإجراء المحدد الناقص من مقياس آخر",
            (D39,), "liste fermée d'actions par module (tâche 66), circuit PCO → PCF → PCF : choix de l'application",
            "relance_renfort_minutes", "intervention", "renfort_demande"),
    Attendu("U-M01-07", URGENCE, 1, "pco", 40,
            "Déclarer la situation hors de contrôle et saisir son PCF",
            "التصريح بأن الوضعية خارجة عن السيطرة وإخطار مدير مركز القيادة الثابت",
            (D39,), "étape « hors de contrôle » : choix de l'application (OC-11)",
            None, "intervention", "hors_controle"),
    Attendu("U-M01-08", URGENCE, 1, "pcf", 45,
            "Demander le déclenchement du plan au P/APC (ou au wali)",
            "طلب تفعيل المخطط من رئيس المجلس الشعبي البلدي (أو الوالي)",
            (D35, D37), "demande du PCF de la Protection civile et son délai : choix de l'application",
            "delai_hors_controle_minutes", "hors_controle", "demande_declenchement"),
    Attendu("U-M01-09", URGENCE, 1, "pco", 60,
            "Installer le poste de commandement opérationnel sur les lieux",
            "تنصيب مركز القيادة العملياتي في عين المكان",
            (D38,), None, None, "declenchement", "tente_installee"),
    Attendu("U-M01-10", URGENCE, 1, "pco", 70,
            "Faire le point de situation au PCF, régulièrement",
            "تقديم نقطة الوضعية إلى مدير مركز القيادة الثابت بانتظام",
            (D39, F06_EVALUER), "fréquence : choix de l'application (le décret dit « régulièrement »)",
            "point_situation_minutes", "declenchement", "point_situation_pc"),
)


# ---------------------------------------------------------------------- socle commun à chaque module mobilisé


def _socle(module: int) -> tuple[Attendu, ...]:
    m = f"M{module:02d}"
    actions: list[Attendu] = []
    if module != 1:  # la Protection civile est engagée d'office
        actions.append(Attendu(
            f"U-{m}-E1", URGENCE, module, "pcf", 55,
            "Engager le module",
            "إشراك المقياس",
            (D43, F06_MOBILISER), "engagement par le PCF et son délai : choix de l'application",
            "delai_engagement_minutes", "declenchement", "module_engage"))
    actions += [
        Attendu(f"U-{m}-E2", URGENCE, module, "pco", 56,
                "Préparer les agents et les moyens du module",
                "تحضير أعوان المقياس ووسائله",
                (F08_MOBILISATION, D46), "agents appelés qui confirment, délai de réponse : choix de l'application",
                "appel_sans_reponse_minutes", "declenchement", "agents_prets"),
        Attendu(f"U-{m}-CR", URGENCE, module, "pcf", 90,
                "Remettre le compte rendu de la phase d'urgence",
                "تقديم تقرير مرحلة الاستعجال",
                (F07_RAPPORT, D17), "compte rendu par phase et son délai : choix de l'application",
                "rappel_compte_rendu_minutes", "demande_compte_rendu", "compte_rendu_phase"),
        Attendu(f"R-{m}-PS", RELEVEMENT, module, "pco", 120,
                "Faire le point de situation du module, régulièrement",
                "تقديم نقطة وضعية المقياس بانتظام",
                (D39, F07_EVALUER), "fréquence en relèvement : choix de l'application (L1)",
                "point_situation_releve_minutes", "passage_releve", "point_situation_module"),
        Attendu(f"R-{m}-CR", RELEVEMENT, module, "pcf", 130,
                "Remettre le compte rendu de la phase de relèvement",
                "تقديم تقرير مرحلة التعافي",
                (F07_RAPPORT, D17), "compte rendu par phase et son délai : choix de l'application",
                "rappel_compte_rendu_minutes", "demande_compte_rendu", "compte_rendu_phase"),
    ]
    if module in MODULES_EVACUATION:
        actions.append(Attendu(
            f"U-{m}-E3", URGENCE, module, "pco", 58,
            "Accuser réception de l'évacuation décidée",
            "الإشعار باستلام قرار الإخلاء",
            (), "modules prévenus d'une évacuation, accusé et délai : choix de l'application (L3)",
            "delai_accuse_evacuation_minutes", "evacuation", "accuse_evacuation", TYPES_EVACUATION))
    return tuple(actions)


# ---------------------------------------------------------------------- missions des modules 2 à 13 (canevas 7د)


def _verifier_types(types: object) -> None:
    if types is not None and not (isinstance(types, set) and all(re.fullmatch(r"C(10|[1-9])", t) for t in types)):
        raise ValueError(f"types inconnus : {types!r}")


def _demande(code: str, module: int, fr: str, ar: str, sources: tuple[Source, ...], types: set[str] | None = None,
             choix: str | None = None) -> Attendu:
    """Action faite par le module à la demande de la Protection civile : c'est la liste fermée de la tâche 66."""
    _verifier_types(types)
    texte_choix = _A_LA_DEMANDE if choix is None else f"{choix} ; {_A_LA_DEMANDE}"
    return Attendu(code, URGENCE, module, "pc_demande", 65, fr, ar, sources, texte_choix,
                   "delai_demande_pc_minutes", "demande_pc", "demande_pc_executee",
                   frozenset(types) if types else None)


def _propre(code: str, phase: str, module: int, acteur: str, ordre: int, fr: str, ar: str,
            sources: tuple[Source, ...], choix: str | None = None, controle: str = "manuel",
            types: set[str] | None = None) -> Attendu:
    """Action que le module fait lui-même (information, bilan, relèvement) ; jamais une tâche de terrain en urgence."""
    _verifier_types(types)
    return Attendu(code, phase, module, acteur, ordre, fr, ar, sources, choix, None,
                   "passage_releve" if phase == RELEVEMENT else "declenchement", controle,
                   frozenset(types) if types else None)


_U, _R = URGENCE, RELEVEMENT

_MISSIONS: tuple[Attendu, ...] = (
    # Module 2 : sécurité et ordre public
    Attendu("U-M02-01", URGENCE, 2, "pc_demande", 62,
            "Interdire l'accès au périmètre, sauf aux secours",
            "منع الدخول إلى المحيط إلا لفرق النجدة",
            (_canevas("07د-1", "لحماية الأشخاص و الممتلكات"),),
            "circuit d'interdiction (OC-12) et son délai : choix de l'application",
            "relance_interdiction_minutes", "demande_interdiction", "interdiction_prise"),
    _demande("U-M02-02", 2, "Fermer ou dévier un axe de circulation", "غلق محور مروري أو تحويله",
             (_canevas("07د-1", "تنظيم نقل الأشخاص و الممتلكات"),)),
    _demande("U-M02-03", 2, "Garder un couloir libre pour les véhicules de secours", "إبقاء ممر حر لمركبات النجدة",
             (_canevas("07د-1", "حماية و تأمين جهاز الإسعاف"),)),
    _demande("U-M02-04", 2, "Protéger les maisons et les commerces évacués", "حماية المنازل والمحلات التي تم إخلاؤها",
             (_canevas("07د-1", "محاربة المخالفات داخل المنطقة"),)),
    _demande("U-M02-05", 2, "Aider à identifier les victimes (en chiffres, sans nom dans l'application)",
             "المساعدة في التعرف على هوية الضحايا (بالأرقام، دون أسماء في التطبيق)",
             (_canevas("07د-1", "للضحايا المصابين و المتوفين"),),
             choix="chiffres seulement (loi 25-11) : choix de l'application"),
    _demande("U-M02-11", 2, "Interdire l'entrée dans les bâtiments fissurés", "منع الدخول إلى المباني المتصدعة",
             (_canevas("07د-1", "لحماية الأشخاص و الممتلكات"),), {"C1"}, _ADAPTATION),
    _demande("U-M02-21", 2, "Fermer les ponts, les gués et les routes inondés",
             "غلق الجسور والمخاضات والطرق المغمورة بالمياه",
             (_canevas("07د-1", "تنظيم نقل الأشخاص و الممتلكات"),), {"C2"}, _ADAPTATION),
    _demande("U-M02-41", 2, "Accompagner l'évacuation des maisons menacées par le feu",
             "مرافقة إخلاء المنازل المهددة بالنار",
             (_canevas("07د-1", "لحماية الأشخاص و الممتلكات"),), {"C4"}, _ADAPTATION),
    # Module 3 : prise en charge médicale et psychologique, hygiène des lieux
    _demande("U-M03-01", 3, "Donner le nombre de places disponibles dans les hôpitaux",
             "تقديم عدد الأماكن المتوفرة في المستشفيات",
             (_canevas("07د-1", "بالصحة العمومية"),), choix="places en chiffres : choix de l'application"),
    _demande("U-M03-02", 3, "Recevoir les blessés évacués par la Protection civile",
             "استقبال الجرحى الذين تجليهم الحماية المدنية",
             (_canevas("07د-1", "بالصحة العمومية"), _M1_MISSION_EVACUATION)),
    _demande("U-M03-03", 3, "Envoyer une équipe de soutien psychologique", "إرسال فريق للدعم النفسي",
             (_canevas("07د-1", "التكفل النفسي بالمنكوبين"),)),
    _demande("U-M03-04", 3, "Contrôler l'hygiène des sites d'accueil", "مراقبة نظافة مواقع الاستقبال",
             (_canevas("07د-1", "بنظافة الأمكنة"),)),
    _demande("U-M03-05", 3, "Contrôler les denrées distribuées aux sinistrés", "مراقبة المواد الغذائية الموزعة على المنكوبين",
             (_canevas("07د-1", "المراقبة الصحية للمواد"),)),
    _demande("U-M03-11", 3, "Installer un poste médical avancé près du site", "تنصيب مركز طبي متقدم قرب الموقع",
             (_canevas("07د-1", "بالصحة العمومية"),), {"C1"}, _ADAPTATION),
    _demande("U-M03-41", 3, "Préparer la prise en charge des brûlés et des asphyxiés",
             "تحضير التكفل بالمصابين بالحروق والاختناق",
             (_canevas("07د-1", "بالصحة العمومية"),), {"C4"}, _ADAPTATION),
    # Module 4 : communication et information (l'autorité valide ce qui est diffusé, tâche 67a)
    _demande("U-M04-01", 4, "Diffuser les consignes de sécurité à la population", "بث تعليمات السلامة للسكان",
             (_canevas("07د-1", "توعية و إعلام"), L10)),
    _propre("U-M04-02", _U, 4, "pcf", 66, "Publier le communiqué validé par l'autorité",
            "نشر البيان الذي صادقت عليه السلطة",
            (_canevas("07د-1", "التي تتلائم مع مترتبات الكارثة"), F05_COMMUNICATION),
            "validation par l'autorité avant l'envoi : choix de l'application (D16)"),
    _propre("U-M04-03", _U, 4, "pcf", 67, "Démentir une rumeur", "تكذيب إشاعة",
            (_canevas("07د-1", "لأشكال تحريف الرأي"),)),
    _propre("U-M04-04", _U, 4, "pcf", 68, "Informer les citoyens à chaque étape de la crise",
            "إعلام المواطنين في كل مرحلة من مراحل الأزمة",
            (_canevas("07د-1", "مراحل تسيير الكارثة و إعلام"),)),
    _demande("U-M04-41", 4, "Prévenir les villages sous le vent de se tenir prêts",
             "تنبيه القرى الواقعة في اتجاه الريح للاستعداد",
             (_canevas("07د-1", "توعية و إعلام"),), {"C4"}, _ADAPTATION),
    _propre("R-M04-01", _R, 4, "pcf", 110, "Continuer à informer les sinistrés jusqu'au retour à la normale",
            "مواصلة إعلام المنكوبين إلى غاية تعافي الأوضاع",
            (_canevas("07د-3", "الاستمرار رفي إعلام"),)),
    # Module 5 : solidarité, action humanitaire et approvisionnements
    _demande("U-M05-01", 5, "Apporter eau, repas et couvertures aux sinistrés", "توفير الماء والوجبات والأغطية للمنكوبين",
             (_canevas("07د-1", "الغذائية اللازمة للمنكوبين"), L78)),
    _demande("U-M05-02", 5, "Ouvrir un point de distribution des aides en nature", "فتح نقطة لتوزيع الإعانات العينية",
             (_canevas("07د-1", "العينية على المنكوبين"), L68, F05_LOGISTIQUE)),
    _demande("U-M05-03", 5, "Ravitailler les équipes de secours", "تموين فرق النجدة",
             (_canevas("07د-1", "للفرق المجندة في جهاز"),)),
    # Module 6 : énergie
    _demande("U-M06-01", 6, "Couper le gaz du secteur", "قطع الغاز عن القطاع", (),
             choix="aucune mission du canevas ne parle de coupure : choix de l'application"),
    _demande("U-M06-02", 6, "Couper l'électricité du secteur", "قطع الكهرباء عن القطاع", (),
             choix="aucune mission du canevas ne parle de coupure : choix de l'application"),
    _demande("U-M06-03", 6, "Installer un groupe électrogène et un éclairage", "تنصيب مولد كهربائي وإنارة",
             (_canevas("07د-1", "بمواد الطاقة و الكهرباء"),)),
    _demande("U-M06-04", 6, "Fournir des bouteilles de gaz aux sinistrés", "توفير قارورات الغاز للمنكوبين",
             (_canevas("07د-1", "قارورات الغاز"),)),
    _demande("U-M06-05", 6, "Rétablir le réseau dès que la zone est sûre", "إعادة الشبكة بمجرد أن تصبح المنطقة آمنة",
             (_canevas("07د-3", "إصلاح الشبكة العمومية المتضررة"), D17)),
    _demande("U-M06-11", 6, "Chercher et arrêter les fuites de gaz", "البحث عن تسربات الغاز وإيقافها", (),
             {"C1"}, "aucune mission du canevas ne parle de fuite : choix de l'application"),
    _demande("U-M06-21", 6, "Couper les postes électriques menacés par l'eau", "قطع المحولات الكهربائية المهددة بالمياه",
             (), {"C2"}, "aucune mission du canevas ne parle de coupure : choix de l'application"),
    _propre("R-M06-01", _R, 6, "pco", 110, "Approvisionner la zone sinistrée en énergie", "تموين المنطقة المنكوبة بالطاقة",
            (_canevas("07د-3", "تموين المنطقة المنكوبة بالطاقة"), L80), None, "mesure_releve"),
    _propre("R-M06-02", _R, 6, "agents", 112, "Réparer au plus vite le réseau public endommagé",
            "إصلاح الشبكة العمومية المتضررة في أقرب الآجال",
            (_canevas("07د-3", "إصلاح الشبكة العمومية المتضررة"), L80), None, "mesure_releve"),
    # Module 7 : hébergement provisoire
    _demande("U-M07-01", 7, "Ouvrir un site d'hébergement provisoire", "فتح موقع للإيواء المؤقت",
             (_canevas("07د-1", "ضمان الإسكان المنكوبين"), D16, L68)),
    _demande("U-M07-02", 7, "Choisir la zone d'hébergement provisoire", "تحديد منطقة الإيواء المؤقت",
             (_canevas("07د-1", "تحديد مناطق الإسكان المؤقت"),)),
    _demande("U-M07-03", 7, "Installer les tentes avec les travaux publics", "تهيئة مناطق إقامة الخيم بالتعاون مع الأشغال العمومية",
             (_canevas("07د-1", "تهيئة مناطق إقامة الخيم"),)),
    _demande("U-M07-04", 7, "Donner le nombre de familles hébergées et de places libres",
             "تقديم عدد العائلات المؤواة والأماكن الشاغرة",
             (_canevas("07د-2", "العائلات المنكوبة و إحصائها"),), choix="en chiffres : choix de l'application"),
    _demande("U-M07-21", 7, "Ouvrir le site d'hébergement en hauteur, loin de l'oued",
             "فتح موقع الإيواء في مكان مرتفع بعيدا عن الوادي",
             (_canevas("07د-1", "تحديد مناطق الإسكان المؤقت"),), {"C2"}, _ADAPTATION),
    _propre("R-M07-01", _R, 7, "pco", 110, "Continuer à héberger les sinistrés", "مواصلة ضمان إسكان المنكوبين",
            (_canevas("07د-3", "ضمان إسكان المنكوبين"), L80), None, "mesure_releve"),
    _propre("R-M07-02", _R, 7, "agents", 112, "Aménager les zones de tentes avec les travaux publics",
            "تهيئة مناطق إقامة الخيم بالتعاون مع مصالح الأشغال العمومية",
            (_canevas("07د-3", "تهيئة مناطق إقامة الخيم"),)),
    # Module 8 : travaux publics
    _demande("U-M08-01", 8, "Envoyer un engin pour dégager un axe", "إرسال آلية لفتح محور",
             (_canevas("07د-1", "بوسائل الأشغال العمومية"),)),
    _demande("U-M08-02", 8, "Aménager les lieux d'accueil des sinistrés", "تهيئة الأماكن المخصصة لاحتضان المنكوبين",
             (_canevas("07د-1", "تهيئة الأماكن المخصصة"),)),
    _demande("U-M08-03", 8, "Poser des barrières et la signalisation de déviation", "وضع الحواجز وإشارات التحويل",
             (), choix="aucune mission du canevas ne parle de signalisation : choix de l'application"),
    _demande("U-M08-11", 8, "Dégager les décombres (grue, pelle)", "رفع الأنقاض (رافعة، جرافة)",
             (_canevas("07د-1", "بوسائل الأشغال العمومية"), L83), {"C1"}, _ADAPTATION),
    _demande("U-M08-21", 8, "Déboucher les avaloirs et dégager le lit de l'oued", "تسريح البالوعات وتنظيف مجرى الوادي",
             (_canevas("07د-1", "بوسائل الأشغال العمومية"),), {"C2"}, _ADAPTATION),
    _demande("U-M08-41", 8, "Ouvrir une piste ou une tranchée coupe-feu", "فتح مسلك أو خندق لقطع النار",
             (_canevas("07د-1", "بوسائل الأشغال العمومية"),), {"C4"}, _ADAPTATION),
    _propre("R-M08-01", _R, 8, "agents", 110, "Réparer les infrastructures de base", "إصلاح المنشآت القاعدية",
            (_canevas("07د-3", "إصلاح المنشآت القاعدية"), L80), None, "mesure_releve"),
    # Module 9 : alimentation en eau potable
    _demande("U-M09-01", 9, "Apporter des citernes d'eau potable", "جلب صهاريج الماء الصالح للشرب",
             (_canevas("07د-1", "تموين المنطقة المنكوبة بالماء"), L68)),
    _demande("U-M09-02", 9, "Contrôler la qualité de l'eau destinée à la boisson", "مراقبة نوعية المياه الموجهة للشرب",
             (_canevas("07د-1", "مراقبة نوعية المياه"),)),
    _demande("U-M09-03", 9, "Couper ou réparer la conduite d'eau du secteur", "قطع أو إصلاح قناة الماء في القطاع",
             (), choix="aucune mission du canevas ne parle de coupure : choix de l'application"),
    _demande("U-M09-21", 9, "Pomper les zones basses et évacuer les eaux usées", "ضخ المياه من المناطق المنخفضة وصرف المياه المستعملة",
             (_canevas("07د-1", "تموين المنطقة المنكوبة بالماء"),), {"C2"}, _ADAPTATION),
    _propre("R-M09-01", _R, 9, "pco", 110, "Approvisionner la zone sinistrée en eau potable",
            "تموين المنطقة المنكوبة بالماء الصالح للشرب",
            (_canevas("07د-3", "تموين المنطقة المنكوبة بالماء"), L80), None, "mesure_releve"),
    _propre("R-M09-02", _R, 9, "agents", 112, "Contrôler la qualité de l'eau destinée à la boisson",
            "مراقبة نوعية المياه الموجهة للشرب",
            (_canevas("07د-3", "مراقبة نوعية المياه"),)),
    # Module 10 : matériels et équipements divers
    _demande("U-M10-01", 10, "Fournir aux secours le matériel qui leur manque", "تزويد مصالح النجدة بالعتاد الذي ينقصها",
             (_canevas("07د-1", "بالموارد الضرورية التي لا تتوفر"),)),
    _demande("U-M10-02", 10, "Donner la liste du matériel prêt à partir", "تقديم قائمة العتاد الجاهز للانطلاق",
             (_canevas("07د-1", "بالموارد الضرورية التي لا تتوفر"), D46)),
    _demande("U-M10-41", 10, "Envoyer les brigades forestières et guider sur les pistes",
             "إرسال الفرق الغابية والإرشاد عبر المسالك",
             (_canevas("07د-1", "بالموارد الضرورية التي لا تتوفر"),), {"C4"}, _ADAPTATION),
    # Module 11 : liaisons et télécommunications
    _demande("U-M11-01", 11, "Installer une liaison radio entre le site et le poste de commandement",
             "تنصيب ربط لاسلكي بين الموقع ومركز القيادة",
             (_canevas("07د-1", "بوسائل الإتصال"),)),
    _demande("U-M11-02", 11, "Fournir des radios ou des téléphones aux équipes", "تزويد الفرق بأجهزة لاسلكية أو هواتف",
             (_canevas("07د-1", "بوسائل الإتصال"),)),
    _demande("U-M11-03", 11, "Rétablir le réseau téléphonique de la zone", "إعادة تشغيل الشبكة الهاتفية في المنطقة",
             (_canevas("07د-3", "إصلاح وإعادة تشغيل الشبكة"), D17)),
    _propre("R-M11-01", _R, 11, "agents", 110, "Remettre en marche le réseau public de la poste et des télécommunications",
            "إصلاح وإعادة تشغيل الشبكة العمومية للبريد والمواصلات تدريجيا",
            (_canevas("07د-3", "إصلاح وإعادة تشغيل الشبكة"), L80), None, "mesure_releve"),
    # Module 12 : transports
    _demande("U-M12-01", 12, "Envoyer des bus pour évacuer les habitants vers les sites d'accueil",
             "إرسال حافلات لإجلاء السكان نحو مواقع الاستقبال",
             (_canevas("07د-1", "من المنطقة المنكوبة إلى مراكز"),)),
    _demande("U-M12-02", 12, "Transporter les équipes et le matériel demandés", "نقل الفرق والعتاد المطلوب",
             (_canevas("07د-1", "بوسائل النقل"),)),
    _demande("U-M12-03", 12, "Installer une zone de stationnement des véhicules", "تهيئة منطقة لتوقف المركبات",
             (_canevas("07د-1", "بوسائل النقل"), F05_LOGISTIQUE)),
    _demande("U-M12-41", 12, "Tenir des bus prêts pour les villages menacés", "إبقاء حافلات جاهزة للقرى المهددة",
             (_canevas("07د-1", "من المنطقة المنكوبة إلى مراكز"),), {"C4"}, _ADAPTATION),
    _propre("R-M12-01", _R, 12, "pco", 110, "Rétablir au plus vite le transport public", "تحسين شبكة النقل العمومية في أقرب الآجال",
            (_canevas("07د-3", "مع تحسين شبكة النقل"), L80), None, "mesure_releve"),
    # Module 13 : expertises, évaluations et bilans
    _propre("U-M13-01", _U, 13, "pcf", 66, "Réunir les données des chefs de module pour une image globale",
            "جمع المعطيات من مسؤولي المقاييس للحصول على صورة إجمالية",
            (_canevas("07د-1", "مسؤولي المقاييس لجمع المعطيات"), D17)),
    _propre("U-M13-02", _U, 13, "pcf", 67, "Relever les dépenses et les pertes de la phase d'urgence",
            "إحصاء النفقات والخسائر في مرحلة الاستعجال",
            (_canevas("07د-1", "التي أنفقت في مرحلة الطوارئ"),)),
    _demande("U-M13-03", 13, "Évaluer les dégâts et dire si la zone est sûre pour les équipes",
             "تقييم الأضرار وتحديد ما إذا كانت المنطقة آمنة للفرق",
             (D17,), choix="expertise de terrain à la demande : choix de l'application"),
    _demande("U-M13-11", 13, "Classer les bâtiments : utilisable, dangereux, à évacuer",
             "تصنيف المباني : صالحة، خطيرة، يجب إخلاؤها",
             (D17,), {"C1"}, _ADAPTATION),
    _demande("U-M13-41", 13, "Estimer la surface brûlée et les maisons touchées", "تقدير المساحة المحروقة والمنازل المتضررة",
             (D17,), {"C4"}, _ADAPTATION),
    _propre("R-M13-01", _R, 13, "pcf", 110, "Recenser les sinistrés et leurs dommages", "إحصاء عدد المنكوبين والأضرار التي لحقت بهم",
            (_canevas("07د-2", "إحصاء عدد المنكوبين"),), None, "mesure_releve"),
    _propre("R-M13-02", _R, 13, "pcf", 112, "Estimer le coût du retour à une activité normale",
            "تقدير المبالغ اللازمة لإعادة النشاط العادي للمنطقة",
            (_canevas("07د-2", "لإعادة النشاط العادي"), L80)),
    _propre("R-M13-03", _R, 13, "pcf", 114, "Verser les leçons de la catastrophe dans le plan général de prévention",
            "إدراج الدروس المستخلصة من الكارثة في تحيين المخطط العام للوقاية",
            (_canevas("07د-3", "في تحيين المخطط العام للوقاية"),)),
)


# ---------------------------------------------------------------------- lecture


@lru_cache(maxsize=1)
def tous() -> tuple[Attendu, ...]:
    actions = list(_AUTORITE) + list(_PROTECTION_CIVILE) + list(_MISSIONS)
    for module in range(1, 14):
        actions += _socle(module)
    return tuple(sorted(actions, key=lambda a: (PHASES.index(a.phase), a.ordre, a.module or 0, a.code)))


def est_socle(action: Attendu) -> bool:
    """Action commune à tout module mobilisé (engagement, préparation, accusé, point, compte rendu)."""
    return action.code.rsplit("-", 1)[-1] in ("E1", "E2", "E3", "PS", "CR")


def par_code(code: str) -> Attendu | None:
    return next((a for a in tous() if a.code == code), None)


def table_des_types() -> dict[str, tuple[list[int], list[int]]]:
    """Table type → modules (urgence, relèvement) de l'application (`seed.TYPES`), lue sans la modifier."""
    from app.seed import TYPES

    return {code: (list(urgence), list(releve)) for code, (_, _, urgence, releve) in TYPES.items()}


def modules_du_type(type_code: str, phase: str) -> list[int]:
    urgence, releve = table_des_types()[type_code]
    return urgence if phase == URGENCE else releve


def attendus(type_code: str | None = None, module: int | None = None, phase: str | None = None) -> list[Attendu]:
    """Actions attendues, filtrées. Avec un type : seulement les modules prévus pour ce type et cette phase (un module
    non prévu n'a aucune action attendue, décision 1 du 18/12), et les actions propres à ce type."""
    resultat = []
    for a in tous():
        if phase and a.phase != phase:
            continue
        if module is not None and a.module != module:
            continue
        if type_code:
            if not a.vaut_pour(type_code):
                continue
            if a.module is not None and a.module not in modules_du_type(type_code, a.phase):
                continue
        resultat.append(a)
    return resultat


def demandes_possibles(module: int, type_code: str | None = None) -> list[Attendu]:
    """Liste fermée des actions que la Protection civile peut demander à un module (tâche 66)."""
    return [a for a in attendus(type_code, module, URGENCE) if a.acteur == "pc_demande"]


# ---------------------------------------------------------------------- déroulés types

# Déroulés complets pour la démonstration (décision du 18/12) : du signalement à la levée, module par module.
TYPES_DEROULE_COMPLET = ("C1", "C2", "C4")


@dataclass(frozen=True)
class Etape:
    rang: int
    phase: str
    module: int | None
    acteur: str
    code: str
    fr: str
    ar: str
    delai: str | None
    depuis: str | None


def deroule(type_code: str) -> list[Etape]:
    """Déroulé type, dans l'ordre : complet pour C1, C2 et C4 (toutes les actions attendues) ; plus court pour les
    autres (la chaîne d'alerte, l'autorité, et pour chaque module son engagement, une demande type et ses comptes
    rendus)."""
    actions = attendus(type_code)
    if type_code not in TYPES_DEROULE_COMPLET:
        gardees: list[Attendu] = []
        deja: set[tuple[int | None, str]] = set()
        for a in actions:
            if a.module not in (None, 1) and not est_socle(a):
                if (a.module, a.phase) in deja:
                    continue  # une seule mission par module et par phase dans le déroulé court
                deja.add((a.module, a.phase))
            gardees.append(a)
        actions = gardees
    return [Etape(rang, a.phase, a.module, a.acteur, a.code, a.fr, a.ar, a.delai, a.depuis)
            for rang, a in enumerate(actions, start=1)]


# ---------------------------------------------------------------------- outils pour les tests et la relecture


def normaliser(texte: str) -> str:
    """Comme le test des sources : sans marques de direction ni tatwil, espaces réduits."""
    return re.sub(r"\s+", " ", re.sub("[\u202a-\u202e\u200e\u200f\u0640]", "", texte))
