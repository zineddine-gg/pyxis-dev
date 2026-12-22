"""Suite 9, tâche 65 : le bilan d'un exercice terminé (note calculée par des règles, chronologie, ce qui manquait).

Qui lit quoi (choix de l'application, demande du chef de projet) : l'autorité du territoire, le secrétaire général et
le pilote lisent tout ; le PCF et le PCO d'un module ne lisent que la note de leur module. Le bilan est joint au
rapport de l'exercice (rapport de levée du plan d'exercice, décret 19-59, art. 48).

La note se calcule quand le pilote a terminé l'exercice (ou l'autorité l'a interrompu) ; le pilote peut la recalculer
(par exemple après avoir constaté une action « manuelle », ou après un changement des poids par l'administrateur).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.exercices import attendus as referentiel
from app.modules.exercices import notation
from app.modules.exercices.models import ExerciceConstat, ExerciceNote, ExerciceProgramme
from app.modules.journal.service import journaliser
from app.modules.plans.destinataires import conduit_crise

CONTROLES_CONSTATES = ("manuel", "mesure_releve")

# Titres de la chronologie du bilan (français et arabe). Une action sans titre ici ni dans la main courante n'est pas
# montrée : jamais de code brut à l'écran (même règle que la main courante).
TITRES_CHRONOLOGIE: dict[str, tuple[str, str]] = {
    "EXERCICE_PROGRAMME": ("Exercice programmé", "برمجة التمرين"),
    "EXERCICE_AVIS": ("Avis de la Protection civile", "رأي الحماية المدنية"),
    "EXERCICE_ARRETE": ("Exercice arrêté par l'autorité", "اعتماد التمرين من السلطة"),
    "EXERCICE_LANCE": ("Exercice lancé par le pilote", "إطلاق التمرين من القائد"),
    "SIGNALEMENT_CREE": ("Signalement d'exercice envoyé", "إرسال بلاغ التمرين"),
    "SIGNALEMENT_ROUTE": ("Signalement transmis à la Protection civile", "تحويل البلاغ إلى الحماية المدنية"),
    "SIGNALEMENT_CONFIRME": ("Signalement confirmé par la Protection civile", "تأكيد البلاغ من الحماية المدنية"),
    "MODULES_ALERTES": ("Modules du type prévenus", "إبلاغ مقاييس النوع"),
    "MODULE_SECURITE_ASSOCIE": ("Module de sécurité associé", "إشراك مقياس الأمن"),
    "PERIMETRE_SECURITE": ("Périmètre de sécurité posé", "تحديد محيط الأمن"),
    "INTERVENTION_LANCEE": ("Intervention lancée", "إطلاق التدخل"),
    "AGENTS_AFFECTES": ("Agents envoyés", "إرسال الأعوان"),
    "HORS_CONTROLE": ("Situation hors de contrôle", "وضعية خارجة عن السيطرة"),
    "PLAN_DEMANDE_PAR_PCF": ("Plan demandé par le PCF", "طلب المخطط من مدير مركز القيادة الثابت"),
    "DEMANDE_CREEE": ("Demande de déclenchement envoyée", "إرسال طلب التفعيل"),
    "DEMANDE_ACCEPTEE": ("Demande acceptée par l'autorité", "قبول الطلب من السلطة"),
    "DEMANDE_REFUSEE": ("Demande refusée par l'autorité", "رفض الطلب من السلطة"),
    "PLAN_DECLENCHE": ("Plan d'exercice déclenché", "تفعيل مخطط التمرين"),
    "EVACUATION_DECIDEE": ("Évacuation décidée", "تقرير الإخلاء"),
    "EVACUATION_LEVEE": ("Évacuation levée", "رفع الإخلاء"),
    "TENTE_PCO_INSTALLEE": ("Poste de commandement opérationnel installé", "تنصيب مركز القيادة العملياتي"),
    "POINT_SITUATION": ("Point de situation", "نقطة الوضعية"),
    "POINT_SUPERIEUR": ("Point au niveau supérieur", "نقطة إلى المستوى الأعلى"),
    "INTERDICTION_PRISE": ("Interdiction d'accès prise", "تنفيذ منع الدخول"),
    "COMPTES_RENDUS_DEMANDES": ("Comptes rendus demandés aux modules", "طلب تقارير المقاييس"),
    "COMPTE_RENDU_REMIS": ("Compte rendu remis", "تسليم التقرير"),
    "PLAN_PHASE": ("Changement de phase", "تغيير المرحلة"),
    "PLAN_LEVE": ("Plan levé", "رفع المخطط"),
    "EXERCICE_TERMINE": ("Exercice terminé par le pilote", "إنهاء التمرين من القائد"),
    "EXERCICE_INTERROMPU": ("Exercice interrompu par l'autorité", "إيقاف التمرين من السلطة"),
    "EXERCICE_CONSTAT": ("Constat du pilote", "معاينة القائد"),
    "EXERCICE_NOTE": ("Note calculée", "حساب النقطة"),
}


def _titre(action: str) -> tuple[str, str] | None:
    if action in TITRES_CHRONOLOGIE:
        return TITRES_CHRONOLOGIE[action]
    from app.core.traduction import traduire_ar
    from app.modules.plans.main_courante import ACTIONS

    if action not in ACTIONS:
        return None
    fr = ACTIONS[action][1]
    return fr, traduire_ar(fr) or fr
ROLES_MODULE = (RoleCode.DIRECTEUR_MODULE.value, RoleCode.RESPONSABLE_MODULE.value)


def _now() -> datetime:
    return datetime.now(UTC)


def _role(user: User) -> str:
    return getattr(user.role_code, "value", user.role_code)


class BilanService:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------ droits

    def _exercice(self, exercice_id: int) -> ExerciceProgramme:
        exercice = self.db.get(ExerciceProgramme, exercice_id)
        if exercice is None:
            raise NotFoundError("Exercice introuvable.")
        return exercice

    def _service(self):
        from app.modules.exercices.service import ExerciceService

        return ExerciceService(self.db)

    def _numero_module(self, user: User) -> int | None:
        from app.modules.organismes.models import Module

        if user.module_id is None:
            return None
        module = self.db.get(Module, user.module_id)
        return module.numero if module is not None else None

    def portee(self, exercice: ExerciceProgramme, user: User) -> str | int:
        """« tout » (autorité, secrétaire général, pilote) ou le numéro du module du PCF ou du PCO. 404 hors territoire,
        403 pour un autre compte du territoire."""
        territoire = exercice.territoire
        if self._service().est_pilote(user, exercice) or conduit_crise(user, territoire, self.db):
            return "tout"
        if _role(user) == RoleCode.SECRETAIRE_GENERAL.value and user.territoire_id == territoire.id:
            return "tout"
        plan = notation.plan_de_l_exercice(self.db, exercice)
        territoires = {territoire.id} | ({plan.territoire_id} if plan is not None else set())
        if user.territoire_id not in territoires:
            raise NotFoundError("Exercice introuvable.")
        numero = self._numero_module(user)
        if _role(user) in ROLES_MODULE and numero is not None:
            return numero
        raise PermissionDeniedError("Le bilan de l'exercice est lu par l'autorité, le secrétaire général, le pilote, "
                                    "et par le PCF et le PCO de chaque module pour leur module.")

    # ------------------------------------------------------------------ calcul

    def _exiger_termine(self, exercice: ExerciceProgramme) -> None:
        if exercice.termine_le is None:
            raise ConflictError("Le bilan se calcule quand l'exercice est terminé.")

    def notes(self, exercice: ExerciceProgramme) -> list[ExerciceNote]:
        return list(self.db.scalars(select(ExerciceNote).where(ExerciceNote.exercice_id == exercice.id)
                                    .order_by(ExerciceNote.id)))

    def calculer(self, exercice: ExerciceProgramme, user: User | None) -> list[ExerciceNote]:
        """Calcule et garde les notes (les anciennes sont remplacées) ; met le bilan dans le rapport de l'art. 48."""
        from app.modules.plans.repository import PlanRepository

        params = PlanRepository(self.db).parametres()
        resultat = notation.calculer(self.db, exercice, params)
        commentaire_fr, commentaire_ar = notation.commentaire_regles(resultat)
        maintenant = _now()
        plan_id = resultat["plan_id"]
        with atomic(self.db):
            self.db.execute(delete(ExerciceNote).where(ExerciceNote.exercice_id == exercice.id))
            commun = {"exercice_id": exercice.id, "plan_id": plan_id, "version_grille": resultat["version"],
                      "calculee_le": maintenant, "calculee_par_id": user.id if user else None}
            g = resultat["global"]
            self.db.add(ExerciceNote(
                cible="global", note=g["note"], commentaire_fr=commentaire_fr, commentaire_ar=commentaire_ar,
                commentaire_source="regles",
                detail={"global": g, "poids": resultat["poids"], "plan_declenche": resultat["plan_declenche"],
                        "releve": resultat["releve"]}, **commun))
            self.db.add(ExerciceNote(cible="chaine", note=resultat["chaine"]["note"], detail=resultat["chaine"],
                                     **commun))
            self.db.add(ExerciceNote(cible="autorite", note=resultat["autorite"]["note"],
                                     detail=resultat["autorite"], **commun))
            for m in resultat["modules"]:
                self.db.add(ExerciceNote(cible="module", module_numero=m["module"], note=m["note"], detail=m,
                                         **commun))
            self.db.flush()
            self._joindre_au_rapport(exercice, resultat, commentaire_fr, commentaire_ar, maintenant)
            if user is not None:
                journaliser(self.db, user, "EXERCICE_NOTE", "exercice", exercice.id, note=g["note"],
                            version=resultat["version"], exercice=True, exercice_id=exercice.id)
        return self.notes(exercice)

    def _joindre_au_rapport(self, exercice, resultat, commentaire_fr, commentaire_ar, maintenant) -> None:
        """Le bilan est joint au rapport détaillé de l'exercice (rapport de levée, décret 19-59, art. 48)."""
        from app.modules.exercices.service import plans_de_l_exercice
        from app.modules.rapports.models import RapportLevee

        g = resultat["global"]
        bilan = {
            "exercice_id": exercice.id, "note": g["note"], "chaine": g["chaine"], "modules": g["modules"],
            "autorite": g["autorite"], "version": resultat["version"], "calcule_le": maintenant.isoformat(),
            "notes_modules": [{"module": m["module"], "note": m["note"]} for m in resultat["modules"]],
            "commentaire_fr": commentaire_fr, "commentaire_ar": commentaire_ar,
        }
        for plan in plans_de_l_exercice(self.db, exercice):
            rapport = self.db.scalar(select(RapportLevee).where(RapportLevee.plan_id == plan.id))
            if rapport is not None:
                rapport.contenu = {**(rapport.contenu or {}), "bilan_exercice": bilan}
                flag_modified(rapport, "contenu")
        # Suite 13, tâche 102 : et au rapport de l'exercice lui-même (il existe même sans plan déclenché).
        from app.modules.exercices.rapport import RapportExerciceService

        RapportExerciceService(self.db).noter(exercice)

    def _notes_a_jour(self, exercice: ExerciceProgramme) -> list[ExerciceNote]:
        notes = self.notes(exercice)
        return notes if notes else self.calculer(exercice, None)

    # ------------------------------------------------------------------ lecture

    def bilan(self, exercice_id: int, user: User) -> dict:
        from app.modules.exercices.service import journal_de_l_exercice

        exercice = self._exercice(exercice_id)
        portee = self.portee(exercice, user)
        self._exiger_termine(exercice)
        notes = self._notes_a_jour(exercice)
        par_cible = {(n.cible, n.module_numero): n for n in notes}
        modules = [n for n in notes if n.cible == "module"]
        g = par_cible.get(("global", None))
        if portee != "tout":
            mien = [n.detail for n in modules if n.module_numero == portee]
            return {"exercice_id": exercice.id, "portee": "module", "module": portee,
                    "version": g.version_grille if g else notation.VERSION_GRILLE,
                    "calculee_le": g.calculee_le if g else None, "modules": mien, "global": None, "chaine": None,
                    "autorite": None, "chronologie": [], "commentaire_fr": "", "commentaire_ar": "",
                    "relecture_ia": None, "constats": [], "pilote": False}
        chronologie = []
        for j in journal_de_l_exercice(self.db, exercice):
            titre = _titre(j.action)
            if titre is not None:
                chronologie.append({"date": j.date, "action": j.action, "titre_fr": titre[0], "titre_ar": titre[1],
                                    "acteur": j.acteur.nom_complet if j.acteur else None})
        return {
            "exercice_id": exercice.id, "portee": "tout", "module": None,
            "version": g.version_grille if g else notation.VERSION_GRILLE,
            "calculee_le": g.calculee_le if g else None,
            "global": g.detail if g else None,
            "chaine": par_cible[("chaine", None)].detail if ("chaine", None) in par_cible else None,
            "autorite": par_cible[("autorite", None)].detail if ("autorite", None) in par_cible else None,
            "modules": [n.detail for n in modules],
            "chronologie": chronologie,
            "commentaire_fr": g.commentaire_fr if g else "", "commentaire_ar": g.commentaire_ar if g else "",
            "relecture_ia": self._relecture_ia(g.plan_id if g else None),
            "constats": self.constats(exercice),
            "pilote": self._service().est_pilote(user, exercice),
        }

    def _relecture_ia(self, plan_id: int | None) -> dict | None:
        """Dernière relecture « après l'exercice » de l'IA (suite 6) sur le plan d'exercice : ses constats, qui citent
        les faits (dont les notes). L'IA ne change jamais la note."""
        from app.modules.conseil_ia.models import FINI, ConseilCalcul

        if plan_id is None:
            return None
        calcul = self.db.scalars(select(ConseilCalcul).where(
            ConseilCalcul.plan_id == plan_id, ConseilCalcul.cas == "apres_exercice", ConseilCalcul.etat == FINI)
            .order_by(ConseilCalcul.id.desc())).first()
        if calcul is None:
            return None
        constats = (calcul.resultat or {}).get("constats") or []
        return {"calcul_id": calcul.id, "langue": calcul.langue, "fin_le": calcul.fin_le,
                "constats": [{"type": c.get("type"), "texte": c.get("texte")} for c in constats]}

    def recalculer(self, exercice_id: int, user: User) -> dict:
        exercice = self._exercice(exercice_id)
        self._service()._exiger_pilote(exercice, user)
        self._exiger_termine(exercice)
        self.calculer(exercice, user)
        return self.bilan(exercice_id, user)

    def mes_notes(self, user: User) -> list[dict]:
        """PCF et PCO d'un module : la note de leur module dans chaque exercice terminé de leur territoire."""
        from app.modules.plans.models import Plan

        numero = self._numero_module(user)
        if _role(user) not in ROLES_MODULE or numero is None or user.territoire_id is None:
            raise PermissionDeniedError("Réservé au PCF et au PCO d'un module.")
        plans = self.db.scalars(select(Plan).where(Plan.exercice_id.is_not(None),
                                                   Plan.territoire_id == user.territoire_id))
        ids = {p.exercice_id for p in plans}
        exercices = self.db.scalars(select(ExerciceProgramme).where(
            (ExerciceProgramme.territoire_id == user.territoire_id) | ExerciceProgramme.id.in_(ids or {0}),
            ExerciceProgramme.termine_le.is_not(None)).order_by(ExerciceProgramme.termine_le.desc()))
        lignes = []
        for exercice in exercices:
            note = next((n for n in self._notes_a_jour(exercice) if n.cible == "module" and n.module_numero == numero),
                        None)
            if note is None:
                continue
            lignes.append({"exercice_id": exercice.id, "type_code": exercice.type_code,
                           "type_libelle": exercice.type_ref.libelle, "territoire": exercice.territoire.nom,
                           "date_prevue": exercice.date_prevue, "termine_le": exercice.termine_le,
                           "module": numero, "note": note.note, "detail": note.detail})
        return lignes

    # ------------------------------------------------------------------ constats du pilote

    def _attendus_constatables(self, exercice: ExerciceProgramme) -> list[referentiel.Attendu]:
        plan = notation.plan_de_l_exercice(self.db, exercice)
        prevus = (plan.modules_prevus or {}) if plan is not None else {}
        modules = set(prevus.get(referentiel.URGENCE) or referentiel.modules_du_type(exercice.type_code,
                                                                                    referentiel.URGENCE))
        modules |= set(prevus.get(referentiel.RELEVEMENT) or referentiel.modules_du_type(exercice.type_code,
                                                                                        referentiel.RELEVEMENT))
        return [a for a in referentiel.attendus(exercice.type_code) if a.controle in CONTROLES_CONSTATES
                and (a.module is None or a.module in modules)]

    def constats(self, exercice: ExerciceProgramme) -> list[dict]:
        faits = {c.code: c for c in self.db.scalars(select(ExerciceConstat).where(
            ExerciceConstat.exercice_id == exercice.id))}
        return [{"code": a.code, "module": a.module, "phase": a.phase, "fr": a.fr, "ar": a.ar,
                 "fait": faits[a.code].fait if a.code in faits else None,
                 "le": faits[a.code].le if a.code in faits else None}
                for a in self._attendus_constatables(exercice)]

    def lister_constats(self, exercice_id: int, user: User) -> list[dict]:
        exercice = self._exercice(exercice_id)
        self._service()._exiger_pilote(exercice, user)
        return self.constats(exercice)

    def constater(self, exercice_id: int, user: User, code: str, fait: bool) -> list[dict]:
        """Le pilote constate une action que la machine ne voit pas (faite ou non). Exercice lancé (en cours ou
        terminé) ; une note déjà calculée se recalcule ensuite (bouton du pilote)."""
        exercice = self._exercice(exercice_id)
        self._service()._exiger_pilote(exercice, user)
        if exercice.statut != "lance":
            raise ConflictError("Lancez d'abord l'exercice.")
        if code not in {a.code for a in self._attendus_constatables(exercice)}:
            raise BusinessRuleError("Cette action ne se constate pas pour cet exercice.")
        with atomic(self.db):
            constat = self.db.scalar(select(ExerciceConstat).where(ExerciceConstat.exercice_id == exercice.id,
                                                                   ExerciceConstat.code == code))
            if constat is None:
                constat = ExerciceConstat(exercice_id=exercice.id, code=code, fait=fait, par_id=user.id, le=_now())
                self.db.add(constat)
            else:
                constat.fait, constat.par_id, constat.le = fait, user.id, _now()
            self.db.flush()
            journaliser(self.db, user, "EXERCICE_CONSTAT", "exercice", exercice.id, code=code, fait=fait,
                        exercice=True, exercice_id=exercice.id)
        return self.constats(exercice)
