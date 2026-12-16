"""Suite 6, tâche 39 : quelques questions proposées à l'ouverture de l'assistant, selon le rôle et la situation.

Chaque question est une phrase que la recherche comprend (un test vérifie qu'elle donne une réponse tirée des données,
pas un refus, pour ce rôle). Quand un plan est déclenché sur le territoire du compte, les questions sur la situation
passent en premier. Choix de l'application : 4 questions au plus.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.modules.assistant_ia.base.droits import contexte
from app.modules.assistant_ia.base.lecteurs import _plans_actifs
from app.modules.auth.models import User

MAX_SUGGESTIONS = 4

# (français, arabe) : phrases comprises par la recherche.
PAR_ROLE: dict[str, list[tuple[str, str]]] = {
    "citoyen": [("numéros d'urgence", "أرقام الطوارئ"), ("mes signalements", "بلاغاتي"),
                ("où signaler", "اين ابلغ"), ("mon compte", "حسابي")],
    "agent_module": [("mes tâches", "مهامي"), ("mon PCO", "من هو نائب المقياس"), ("mon directeur", "مديري"),
                     ("mon rôle", "دوري")],
    "responsable_module": [("agents disponibles", "الأعوان المتاحون"), ("interventions en cours", "التدخلات الجارية"),
                           ("moyens disponibles", "الوسائل المتاحة"), ("mon directeur", "مديري")],
    "directeur_module": [("agents disponibles", "الأعوان المتاحون"), ("renforts à valider", "التعزيزات"),
                         ("qui sont les directeurs de chaque module", "من هم مديرو المقاييس"),
                         ("moyens disponibles", "الوسائل المتاحة")],
    "president_apc": [("plans en cours", "المخططات الجارية"), ("bilan des victimes", "حصيلة الضحايا"),
                      ("qui sont les directeurs de chaque module", "من هم مديرو المقاييس"),
                      ("zones à risque", "المناطق المعرضة للخطر")],
    "secretaire_general": [("plan orsec du semestre", "الخطة المعتمدة"), ("zones à risque", "المناطق المعرضة للخطر"),
                           ("qui sont les directeurs de chaque module", "من هم مديرو المقاييس"),
                           ("chiffres du mois", "إحصائيات الشهر")],
    "wali": [("plans en cours", "المخططات الجارية"), ("plans orsec en retard", "مخططات orsec المتأخرة"),
             ("chiffres du mois", "إحصائيات الشهر"), ("bilan des victimes", "حصيلة الضحايا")],
    "ministre": [("plans en cours", "المخططات الجارية"), ("bilan des victimes", "حصيلة الضحايا"),
                 ("chiffres du mois", "إحصائيات الشهر")],
    "admin": [("qui sont les directeurs de chaque module", "من هم مديرو المقاييس"), ("mon compte", "حسابي")],
    "veille": [("dernier bulletin de veille", "آخر نشرة يقظة"), ("numéros d'urgence", "أرقام الطوارئ")],
}

# Quand un plan est déclenché : ces questions passent devant (si le rôle les a).
SITUATION: dict[str, list[tuple[str, str]]] = {
    "responsable_module": [("plans en cours", "المخططات الجارية")],
    "directeur_module": [("plans en cours", "المخططات الجارية"), ("bilan des victimes", "حصيلة الضحايا")],
}


def suggestions(db: Session, user: User, langue: str) -> dict:
    role = user.role_code
    liste = list(PAR_ROLE.get(role, [("mon compte", "حسابي")]))
    plan_en_cours = False
    exercice = False
    if role not in ("citoyen", "admin", "veille", "sans_role"):
        plans = _plans_actifs(db, contexte(db, user))
        if plans:
            plan_en_cours = any(not p.exercice for p in plans)
            exercice = not plan_en_cours
            avant = SITUATION.get(role, [])
            liste = avant + [s for s in liste if s not in avant]
    i = 1 if langue == "ar" else 0
    return {
        "questions": [s[i] for s in liste[:MAX_SUGGESTIONS]],
        "plan_en_cours": plan_en_cours,
        "exercice": exercice,
    }
