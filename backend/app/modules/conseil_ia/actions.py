"""Suite 6, tâche 42 : les actions qu'un conseil peut proposer, avec qui les décide et où on les fait.

Liste fermée, écrite à la main : le modèle choisit une action de cette liste, jamais une action libre. « qui » suit les
règles de l'application (évacuation : seule l'autorité décide, règle L3 ; renfort : de PCF à PCF ; point de situation :
le PCO le saisit). Un conseil dont le « qui » n'est pas prévu pour l'action, ou qui vise un module non mobilisé quand
l'action l'exige, est retiré par le serveur. Le lien mène à la page où l'humain agit ; il n'est donné que si le compte
peut l'ouvrir.
"""

from __future__ import annotations

from dataclasses import dataclass

AUTORITE, PCF, PCO, SG = "autorite", "pcf", "pco", "sg"
QUI_LIBELLES = {
    AUTORITE: ("Autorité du plan", "سلطة المخطط"),
    PCF: ("Directeur du module (PCF)", "مدير المقياس (PCF)"),
    PCO: ("Responsable du module (PCO)", "مسؤول المقياس (PCO)"),
    SG: ("Secrétaire général", "الأمين العام"),
}
ROLE_VERS_QUI = {"president_apc": AUTORITE, "wali": AUTORITE, "ministre": AUTORITE, "directeur_module": PCF,
                 "responsable_module": PCO, "secretaire_general": SG}


@dataclass(frozen=True)
class Action:
    code: str
    fr: str
    ar: str
    qui: tuple[str, ...]
    # obligatoire : un module est cité ; interdit : aucun ; libre : au choix.
    module: str = "libre"
    # Vrai : le module cité doit être mobilisé sur le plan. Faux : il ne doit PAS l'être (plus utilisé depuis le
    # lot 0 : l'action « mobiliser un module » est retirée).
    mobilise: bool | None = None
    page: str | None = None  # chemin de base/pages.py
    plan_orsec: bool = False  # action du plan ORSEC du semestre (rédaction), pas d'un plan déclenché


ACTIONS: tuple[Action, ...] = (
    Action("decider_evacuation", "Décider une évacuation (périmètre et consignes)", "تقرير إخلاء (المحيط والتعليمات)",
           (AUTORITE,), "interdit", page="evacuations"),
    Action("lever_evacuation", "Lever une évacuation", "رفع إخلاء", (AUTORITE,), "interdit", page="evacuations"),
    # Lot 0 (18/12) : seul un module mobilisé du plan peut être prévenu d'une évacuation.
    Action("prevenir_module_evacuation", "Prévenir un module de l'évacuation", "إبلاغ مقياس بالإخلاء", (AUTORITE,),
           "obligatoire", mobilise=True, page="evacuations"),
    Action("ouvrir_hebergement", "Ouvrir ou compléter un site d'hébergement", "فتح أو استكمال موقع إيواء",
           (AUTORITE, PCF), page="hebergement"),
    # Lot 0 (18/12, décision du chef de projet) : plus d'action « Mobiliser un module ». Les modules d'un plan sont
    # ceux prévus pour le type de catastrophe ; personne ne peut en ajouter (D42 retiré au lot L1). Un conseil qui la
    # proposerait encore est retiré par le serveur (action inconnue).
    Action("demander_point_situation", "Demander un point de situation au module", "طلب نقطة وضعية من المقياس",
           (AUTORITE, PCF), "obligatoire", mobilise=True, page="tableau-situation"),
    Action("saisir_point_situation", "Saisir le point de situation du module", "إدخال نقطة وضعية المقياس", (PCO,),
           "obligatoire", mobilise=True, page="situation"),
    Action("confirmer_agents", "Faire confirmer les agents appelés", "تأكيد الأعوان المستدعين", (PCF, PCO),
           "obligatoire", mobilise=True, page="agents"),
    Action("demander_renfort", "Demander un renfort à un autre PCF", "طلب تعزيز من مدير مقياس آخر", (PCF,),
           "obligatoire", mobilise=True, page="interventions"),
    Action("repondre_renfort", "Répondre à une demande de renfort", "الرد على طلب تعزيز", (PCF,), "obligatoire",
           mobilise=True, page="interventions"),
    Action("verifier_bilan", "Vérifier le bilan (victimes, sinistrés, hébergés)", "التحقق من الحصيلة",
           (AUTORITE, PCF, PCO), page="tableau-situation"),
    Action("informer_population", "Informer la population", "إعلام السكان", (AUTORITE,), "interdit", page="plans"),
    Action("lever_interdiction_zone", "Lever l'interdiction d'une zone", "رفع الحظر عن منطقة", (AUTORITE,), "interdit",
           page="zones-surveillees"),
    Action("passer_relevement", "Passer en phase de relèvement", "الانتقال إلى مرحلة التعافي", (AUTORITE,), "interdit",
           page="plans"),
    Action("lancer_mesure_relevement", "Lancer une mesure de relèvement", "إطلاق إجراء تعافٍ", (AUTORITE, PCF),
           page="plans"),
    Action("lever_plan", "Lever le plan", "رفع المخطط", (AUTORITE,), "interdit", page="plans"),
    Action("requisitionner", "Préparer une réquisition", "تحضير تسخير", (AUTORITE,), page="plans"),
    Action("faire_point_superieur", "Faire le point au niveau supérieur", "رفع نقطة الوضع إلى المستوى الأعلى",
           (AUTORITE,), "interdit", page="points-superieurs"),
    Action("verifier_terrain", "Faire vérifier sur le terrain", "التحقق ميدانياً", (AUTORITE, PCF, PCO)),
    # Plan ORSEC du semestre (avant la soumission).
    Action("completer_fiche", "Compléter ou corriger la fiche du module", "استكمال أو تصحيح بطاقة المقياس", (PCF,),
           "obligatoire", page="fiche", plan_orsec=True),
    Action("corriger_controle", "Corriger un contrôle non satisfait", "تصحيح ضابط غير مستوفى", (SG,),
           page="redaction", plan_orsec=True),
    Action("reunir_commission", "Réunir la commission du plan", "جمع لجنة المخطط", (SG,), "interdit",
           page="commission", plan_orsec=True),
)
PAR_CODE = {a.code: a for a in ACTIONS}


def pour_le_cas(cas: str, qui_du_compte: str | None) -> list[Action]:
    """Actions proposées au modèle : celles du cas, et dont le compte peut voir le décideur (l'autorité voit tout ; un
    module ne reçoit que les actions de son rôle)."""
    plan_orsec = cas == "plan_orsec"
    actions = [a for a in ACTIONS if a.plan_orsec == plan_orsec]
    if qui_du_compte in (PCF, PCO):
        actions = [a for a in actions if qui_du_compte in a.qui]
    return actions


def libelle(code: str, langue: str) -> str:
    a = PAR_CODE.get(code)
    return "" if a is None else (a.ar if langue == "ar" else a.fr)
