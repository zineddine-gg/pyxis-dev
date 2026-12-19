"""Suite 6, tâche 38 : « Où est-ce dans l'application ? ». Copie des règles du menu (frontend/src/presentation/pro/menu.ts
et des pages du citoyen) : un lien n'est donné que si le compte a le droit d'ouvrir la page. Un test vérifie que chaque
chemin du menu figure ici.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.modules.auth.models import User


@dataclass(frozen=True)
class Page:
    chemin: str
    fr: str
    ar: str
    perms: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()
    modules: tuple[int, ...] = ()
    familles: tuple[str, ...] = ()


_MOD = ("responsable_module", "directeur_module")
_AUT = ("president_apc", "wali", "ministre")

PAGES_PRO: tuple[Page, ...] = (
    Page("taches", "Mes tâches", "مهامي", ("agent:taches",), familles=("taches",)),
    Page("appels", "Appels", "النداءات", ("agent:taches",), familles=("plan",)),
    Page("alertes", "Alertes du module", "إنذارات المقياس", ("module:alertes_lire",), familles=("signalements",)),
    Page("interventions", "Interventions", "التدخلات", ("intervention:lire",), familles=("interventions", "renforts")),
    Page("coordination-securite", "Coordination de l'intervention", "تنسيق التدخل", ("intervention:lire",),
         (*_MOD, *_AUT), familles=("interventions",)),
    Page("evacuations", "Évacuations", "عمليات الإخلاء", ("plan:lire",), (*_MOD, *_AUT), familles=("evacuations",)),
    Page("points-superieurs", "Points de situation au niveau supérieur", "نقاط الوضع إلى المستوى الأعلى", ("plan:lire",),
         _AUT, familles=("bilan",)),
    Page("equipe", "Mon équipe", "فريقي", ("designation:equipe",), ("directeur_module",), familles=("personnes",)),
    Page("agents", "Agents du module", "أعوان المقياس", ("intervention:lire",), _MOD, familles=("personnes",)),
    Page("moyens", "Moyens", "الوسائل", ("moyen:gerer", "moyen:lire_tous"), familles=("moyens",)),
    Page("situation", "Situation", "الوضع", ("plan:lire",), familles=("plan",)),
    Page("tableau-situation", "Tableau de situation", "جدول الوضع", ("plan:lire",), (*_AUT, "directeur_module"),
         familles=("bilan", "plan")),
    Page("zones-risque", "Zones à risque", "المناطق المعرضة للخطر", ("zone_risque:lire",), familles=("zones",)),
    Page("zones-surveillees", "Zones surveillées", "المناطق المراقبة", ("zone_risque:lire",),
         ("agent_module", *_MOD, *_AUT), familles=("zones",)),
    Page("zones-interdites", "Zones interdites", "المناطق المحظورة", ("zone_risque:lire",), _MOD, (1, 2),
         familles=("zones",)),
    Page("inondation", "Plan inondation", "مخطط الفيضانات", ("zone_risque:lire",), familles=("zones",)),
    Page("demandes", "Demandes", "الطلبات", ("demande:traiter",), familles=("plan",)),
    Page("plans", "Plan ORSEC", "مخطط ORSEC", ("plan:declencher",), familles=("plan", "decisions")),
    Page("communication", "Communication avec le module 4", "التواصل مع المقياس 4", ("information:echanger",),
         ("president_apc", "wali", "directeur_module"), (4,)),
    Page("designations", "Désignations", "التعيينات", ("designation:directeur",), familles=("personnes",)),
    Page("redaction", "Rédaction du plan", "تحرير المخطط", ("plan_orsec:coordonner", "plan_orsec:approuver"),
         familles=("plan_semestre",)),
    Page("commission", "Commission du plan", "لجنة المخطط", ("plan_orsec:coordonner", "fiche:rediger", "plan_orsec:approuver"),
         ("secretaire_general", "directeur_module"), familles=("plan_semestre",)),
    Page("scenarios-exercice", "Scénarios d'exercice IA", "سيناريوهات تمارين الذكاء الاصطناعي", ("plan:lire", "assistant:documents_gerer"),
         ("responsable_module", "directeur_module", "president_apc", "wali", "secretaire_general", "admin"),
         familles=("plan_semestre",)),
    Page("consultation", "Consulter le plan", "الاطلاع على المخطط", ("fiche:lire", "plan_orsec:approuver",
                                                                      "plan_orsec:coordonner"), familles=("plan_semestre",)),
    Page("fiche", "Fiche du module", "بطاقة المقياس", ("fiche:rediger", "fiche:lire"),
         ("directeur_module", "responsable_module", "agent_module"), familles=("personnes", "numeros")),
    Page("comptes-rendus", "Comptes rendus des modules", "تقارير المقاييس", ("rapport:compte_rendu",), familles=("bilan",)),
    Page("rapports", "Rapports de levée", "تقارير الرفع", ("rapport:lire",), familles=("bilan", "decisions")),
    Page("semestres", "Historique des semestres", "سجل السداسيات", ("historique:lire",),
         ("secretaire_general", "president_apc", "wali", "admin"), familles=("decisions",)),
    Page("veille", "Bulletins de veille", "نشرات اليقظة", ("veille:lire", "veille:emettre"), familles=("veille",)),
    Page("exercices", "Exercices", "التمارين", ("exercice:lire", "exercice:avis"), familles=("exercices",)),
    Page("notes-exercice", "Notes d'exercice", "علامات التمارين", (), ("directeur_module", "responsable_module"),
         familles=("exercices",)),
    # Suite 10, tâche 71 : partie « Plan ORSEC », onglets « Plans réels » et « Plans d'exercice ».
    Page("plans-reels", "Plans réels", "المخططات الحقيقية", ("plan:lire",), familles=("plan", "bilan")),
    Page("plans-exercice", "Plans d'exercice", "مخططات التمارين", ("plan:lire",), familles=("exercices",)),
    Page("hebergement", "Hébergement provisoire", "الإيواء المؤقت", ("hebergement:lire",), familles=("hebergement",)),
    Page("kpi", "Tableau de bord KPI", "لوحة المؤشرات", ("kpi:lire",), familles=("chiffres",)),
    Page("comptes", "Comptes", "الحسابات", ("compte:gerer",), familles=("personnes",)),
    Page("comptes/nouveau", "Créer un compte", "إنشاء حساب", ("compte:gerer",)),
    Page("comptes/demandes", "Demandes des PCF", "طلبات المديرين", ("compte:gerer",)),
    Page("territoires", "Territoires", "الأقاليم", ("referentiel:gerer",)),
    Page("territoires/ajouter", "Ajouter une commune", "إضافة بلدية", ("referentiel:gerer",)),
    Page("territoires/voisinage", "Voisinage", "الجوار", ("referentiel:gerer",)),
    Page("historique", "Historique des signalements", "سجل البلاغات", ("signalement:moderer",), familles=("signalements",)),
    Page("modules", "Modules", "المقاييس", ("referentiel:gerer",)),
    Page("modules/organisme", "Ajouter un organisme", "إضافة هيئة", ("referentiel:gerer",)),
    Page("modules/types", "Consignes aux citoyens", "تعليمات للمواطنين", ("referentiel:gerer",)),
    Page("semestres/retards", "Plans en retard", "المخططات المتأخرة", ("historique:lire",), ("admin",)),
    Page("semestres/horloge", "Horloge (démo)", "الساعة (تجريبي)", ("horloge:demo",), ("admin",)),
    Page("profil", "Mes numéros", "أرقامي", familles=("moi",)),
    Page("mes-donnees", "Mes données", "بياناتي", familles=("moi",)),
    Page("donnees-personnelles", "Données personnelles", "المعطيات الشخصية", ("donnees:gerer",)),
    Page("parametres", "Paramètres", "الإعدادات", ("referentiel:gerer",)),
)

# Pages du citoyen (App.tsx, CitizenLayout) : chemin absolu.
PAGES_CITOYEN: tuple[Page, ...] = (
    Page("/dashboard", "Accueil", "الرئيسية", familles=("plan",)),
    Page("/alerts", "Alertes", "الإنذارات", familles=("plan", "zones")),
    Page("/resources", "Abris et ressources", "الملاجئ والموارد", familles=("hebergement",)),
    Page("/consignes", "Consignes", "التعليمات"),
    Page("/contacts", "Numéros utiles", "أرقام مفيدة", familles=("urgence",)),
    Page("/events", "Événements", "الأحداث"),
    Page("/signaler", "Signaler", "الإبلاغ", ("signalement:creer",), familles=("signalements",)),
    Page("/mes-signalements", "Mes signalements", "بلاغاتي", ("signalement:lire_propres",), familles=("signalements",)),
    Page("/mes-donnees", "Mes données", "بياناتي", familles=("moi",)),
)


def ouvrable(page: Page, user: User) -> bool:
    if page.roles and user.role_code not in page.roles:
        return False
    if page.perms and not any(user.has_permission(p) for p in page.perms):
        return False
    if page.modules and user.role_code in ("agent_module", "responsable_module", "directeur_module"):
        numero = user.module.numero if user.module else None
        if numero not in page.modules:
            return False
    return True


def lien(page: Page) -> str:
    return page.chemin if page.chemin.startswith("/") else f"/pro/{page.chemin}"


def pages_du_compte(user: User) -> tuple[Page, ...]:
    pages = PAGES_CITOYEN if user.role_code == "citoyen" else PAGES_PRO
    return tuple(p for p in pages if ouvrable(p, user))


def page_pour(user: User, *familles: str) -> Page | None:
    """Première page ouvrable par le compte qui montre l'une des familles demandées."""
    for famille in familles:
        for p in pages_du_compte(user):
            if famille in p.familles:
                return p
    return None
