"""Suite 6, tâche 42 : le conseiller. L'IA conseille, l'humain décide : un conseil ne change rien dans l'application.

Huit cas d'usage : évacuation (calculé en arrière-plan au moment de la décision, tâche 43), plan déclenché (première
heure), « est-ce que j'oublie quelque chose ? », « et si… » (2 ou 3 options sur une hypothèse choisie dans une liste),
point de situation, plan ORSEC du semestre avant soumission, après la levée, après un exercice (route à part, qui juge
le contenu de l'exercice).

Chaque conseil : action (liste fermée, actions.py), module, qui décide, urgence, raison, faits cités (F..), texte
officiel (seulement un article de references/textes, sinon « choix de l'application »), quoi vérifier, confiance.

Le service IA contrôle déjà la réponse ; le serveur refait tous les contrôles avec les règles de l'application et
retire, en les comptant dans le journal : action, fait, module ou article inconnu ; chiffre absent du dossier ; numéro
de téléphone ; mauvais décideur ; module non mobilisé (ou déjà mobilisé pour « mobiliser ») ; module hors de la portée du
compte ; doublon. Rien de valide → « je n'ai pas assez d'éléments », avec ce qui manque.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.conseil_ia import actions as catalogue
from app.modules.conseil_ia import articles, client, regles
from app.modules.conseil_ia.dossier import Dossier, Fait, construire
from app.modules.conseil_ia.models import ARRETE, EN_ATTENTE, EN_COURS, ERREUR, FINI, ConseilCalcul
from app.modules.journal.service import journaliser

CAS: dict[str, tuple[str, str]] = {
    "evacuation": ("Évacuation : quoi vérifier maintenant", "الإخلاء: ما يجب التحقق منه الآن"),
    "premiere_heure": ("Plan déclenché : la première heure", "تفعيل المخطط: الساعة الأولى"),
    "oublis": ("Est-ce que j'oublie quelque chose ?", "هل نسيت شيئاً؟"),
    "et_si": ("Et si… ?", "ماذا لو…؟"),
    "point_situation": ("Préparer le point de situation", "تحضير نقطة الوضعية"),
    "plan_orsec": ("Plan ORSEC du semestre avant soumission", "مخطط ORSEC للسداسي قبل الإيداع"),
    "apres_levee": ("Après la levée du plan", "بعد رفع المخطط"),
    "apres_exercice": ("Après l'exercice : relecture", "بعد التمرين: مراجعة"),
}
CAS_PLAN = ("evacuation", "premiere_heure", "oublis", "et_si", "point_situation", "apres_levee")
# Hypothèses du « et si… » (choix prédéfinis, précision dictée pour « autre »).
HYPOTHESES: dict[str, tuple[str, str]] = {
    "vent_tourne": ("Le vent tourne vers les habitations", "تغير اتجاه الرياح نحو المساكن"),
    "pluie_continue": ("La pluie continue toute la nuit", "استمرار الأمطار طوال الليل"),
    "route_coupee": ("La route principale est coupée", "انقطاع الطريق الرئيسي"),
    "pont_coupe": ("Un pont est coupé", "انقطاع جسر"),
    "renfort_retarde": ("Les renforts arrivent en retard", "تأخر وصول التعزيزات"),
    "victimes_augmentent": ("Le nombre de victimes augmente", "ارتفاع عدد الضحايا"),
    "coupure_reseau": ("Le téléphone et l'électricité sont coupés", "انقطاع الهاتف والكهرباء"),
    "replique": ("Une réplique ou un nouvel épisode survient", "حدوث هزة ارتدادية أو حلقة جديدة"),
    "nuit": ("La nuit tombe avant la fin des opérations", "حلول الليل قبل انتهاء العمليات"),
    "autre": ("Autre (précisez)", "أخرى (حدّد)"),
}
URGENCES = {"immediate": ("Tout de suite", "فوراً"), "dans_l_heure": ("Dans l'heure", "خلال الساعة"),
            "a_planifier": ("À planifier", "للبرمجة")}
CONFIANCES = {"forte": ("forte", "قوية"), "moyenne": ("moyenne", "متوسطة"), "faible": ("faible", "ضعيفة")}
PRIORITES = {"evacuation": 1, "premiere_heure": 2, "oublis": 2, "et_si": 2, "point_situation": 2, "apres_levee": 3,
             "plan_orsec": 3, "apres_exercice": 3}
PRECISION_MAX = 300
_CHIFFRES_ARABES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_TELEPHONE = re.compile(r"(?<!\d)(?:\+?\d[\s.\-]?){8,14}\d(?!\d)")


def _now() -> datetime:
    return datetime.now(UTC)


def _nombres(texte: str) -> set[int]:
    return {int(n) for n in re.findall(r"\d+", (texte or "").translate(_CHIFFRES_ARABES))}


def _qui(user: User) -> str | None:
    return catalogue.ROLE_VERS_QUI.get(user.role_code)


# ------------------------------------------------------------------------------------------ dossier par cas
def _dossier_plan(db: Session, user: User, plan_id: int, cas: str) -> Dossier:
    """Dossier de situation (tâche 40) + anomalies constatées par les règles (tâche 41), mêmes droits que l'écran."""
    from app.modules.conseil_ia import anomalies

    dossier = construire(db, user, plan_id)
    plan = _plan(db, plan_id)
    if cas == "apres_levee" and plan.actif:
        raise ConflictError("Le plan n'est pas encore levé.")
    if cas != "apres_levee" and cas != "apres_exercice" and not plan.actif:
        raise ConflictError("Le plan est levé : seuls les conseils « après la levée » restent possibles.")
    _, lignes = anomalies.lister(db, user, plan_id)
    for a in lignes:
        if a.origine == "regle" and a.etat == "ouverte" and a.disparue_le is None:
            dossier.faits.append(Fait("anomalie", "Anomalie constatée par une règle : " + regles.texte(a.regle, a.valeurs,
                                      "fr"), a.constatee_le, "règles de l'application", {}, a.module,
                                      f"F{len(dossier.faits) + 1}"))
    if cas == "apres_exercice":
        _faits_de_la_note(db, plan, dossier)
    return dossier


def _faits_de_la_note(db: Session, plan, dossier: Dossier) -> None:
    """Suite 9, tâche 65 : la note calculée par des règles entre dans les faits de la relecture, pour que l'IA la
    commente en la citant. Elle ne la calcule pas et ne la change pas."""
    if getattr(plan, "exercice_id", None) is None:
        return
    from sqlalchemy import select

    from app.modules.exercices.models import ExerciceNote

    notes = list(db.scalars(select(ExerciceNote).where(ExerciceNote.exercice_id == plan.exercice_id)
                            .order_by(ExerciceNote.id)))
    for n in notes:
        if n.cible == "global":
            texte = f"Note globale de l'exercice, calculée par les règles : {n.note}/20"
        elif n.cible == "chaine":
            texte = f"Note de la chaîne d'alerte, calculée par les règles : {n.note}/20"
        elif n.cible == "autorite":
            texte = f"Note de l'autorité, calculée par les règles : {n.note}/20"
        else:
            texte = f"Note du module {n.module_numero}, calculée par les règles : {n.note}/20"
        pertes = [p["fr"] for c in (n.detail or {}).get("criteres", []) for p in c.get("pertes", [])]
        pertes += [p["fr"] for p in (n.detail or {}).get("pertes", [])]
        if pertes:
            texte += " ; points perdus : " + " ; ".join(pertes[:3])
        dossier.faits.append(Fait("note_exercice", texte, n.calculee_le, "note de l'exercice (règles)", {},
                                  n.module_numero, f"F{len(dossier.faits) + 1}"))


def _plan(db: Session, plan_id: int):
    from app.modules.plans.models import Plan

    plan = db.get(Plan, plan_id)
    if plan is None:
        raise NotFoundError("Plan introuvable.")
    return plan


_PERSONNE = re.compile(r"M(\d+) — (responsable|agent|suppléant \d+) (.+?)(?: : (.+))?")
_NUMERO_PARTAGE = re.compile(r"(\S+) : (.+) et (.+)")


def _detail_sans_nom(detail: str) -> str:
    from app.modules.assistant_ia.base.normalisation import masquer_telephones

    m = _PERSONNE.fullmatch(detail)
    if m:
        return f"Module {m.group(1)} — {m.group(2)}" + (f" : {m.group(4)}" if m.group(4) else "")
    m = _NUMERO_PARTAGE.fullmatch(detail)
    if m:
        return "un même numéro pour deux personnes"
    return masquer_telephones(detail)


def _dossier_plan_orsec(db: Session, user: User, plan_orsec_id: int) -> Dossier:
    """Dossier du plan ORSEC du semestre : les contrôles de soumission (CC-..), sans nom ni téléphone."""
    from app.modules.redaction.service import RedactionService

    service = RedactionService(db)
    plan = service.get_entier_for(plan_orsec_id, user)  # 403/404 comme l'écran de rédaction
    if plan.etat != "en_redaction":
        raise ConflictError("Le plan n'est plus en rédaction : rien à préparer avant la soumission.")
    resultats = service.controler(plan_orsec_id, user)
    maintenant = _now()
    dossier = Dossier(plan_id=plan.id, exercice=False, etabli_le=maintenant, portee="plan_orsec")
    faits = [Fait("plan", f"Plan ORSEC {plan.niveau} de {plan.territoire.nom}, version {plan.version}, en rédaction"
                          + (f", échéance {plan.echeance.isoformat()}" if plan.echeance else ", échéance non saisie")
                          + f", {len(list(plan.fiches))} fiches.", plan.ouvert_le, "rédaction du plan")]
    for r in resultats:
        details = [_detail_sans_nom(d) for d in r.get("details", [])][:6]
        etat = "satisfait" if r["ok"] else ("NON satisfait (bloquant)" if r["bloquant"] else "non satisfait")
        texte = f"Contrôle {r['code']} « {r['libelle']} » : {etat}"
        if details:
            texte += " — " + " ; ".join(details) + (f" (et {len(r['details']) - 6} autres)" if len(r["details"]) > 6
                                                    else "")
        faits.append(Fait("controle", texte + ".", maintenant, "contrôles de soumission",
                          {"code": r["code"], "ok": r["ok"]}))
    for i, f in enumerate(faits, 1):
        f.id = f"F{i}"
    dossier.faits = faits
    return dossier


def _empreinte(dossier: Dossier) -> str:
    """Empreinte de la situation (faits sans les heures relatives) pour proposer de recalculer si elle a changé."""
    textes = [re.sub(r"\d+ minutes?|\d+ h\b", "", f.texte) for f in dossier.faits]
    return hashlib.sha256("\n".join(textes).encode()).hexdigest()


# ------------------------------------------------------------------------------------------ demande
def verifier_demande(db: Session, user: User, cas: str, plan_id: int | None, plan_orsec_id: int | None,
                     hypothese_code: str | None, precision: str) -> None:
    if cas not in CAS:
        raise BusinessRuleError("Cas de conseil inconnu.")
    if cas == "et_si":
        if hypothese_code not in HYPOTHESES:
            raise BusinessRuleError("Choisissez une hypothèse dans la liste.")
        if hypothese_code == "autre" and not (precision or "").strip():
            raise BusinessRuleError("Précisez l'hypothèse.")
    if cas == "apres_exercice":
        plan = _plan(db, plan_id)
        if not plan.exercice:
            raise ConflictError("La relecture après exercice ne concerne que les exercices.")
        if plan.actif:
            raise ConflictError("L'exercice n'est pas encore levé.")
        # Suite 9, tâche 65 : pour un exercice du programme, le commentaire de l'IA vient une fois l'exercice terminé
        # par le pilote (la note est alors calculée par des règles ; l'IA ne la change jamais).
        if getattr(plan, "exercice_id", None) is not None:
            from app.modules.exercices.models import ExerciceProgramme

            exercice = db.get(ExerciceProgramme, plan.exercice_id)
            if exercice is not None and exercice.termine_le is None:
                raise ConflictError("L'exercice n'est pas encore terminé par son pilote.")
        if user.role_code not in (RoleCode.PRESIDENT_APC.value, RoleCode.WALI.value, RoleCode.MINISTRE.value):
            raise PermissionDeniedError("La relecture après exercice est réservée à l'autorité du plan.")


def dossier_pour(db: Session, user: User, calcul: ConseilCalcul) -> Dossier:
    if calcul.cas == "plan_orsec":
        return _dossier_plan_orsec(db, user, calcul.plan_orsec_id)
    return _dossier_plan(db, user, calcul.plan_id, calcul.cas)


def creer(db: Session, user: User, cas: str, plan_id: int | None = None, plan_orsec_id: int | None = None,
          langue: str = "fr", hypothese_code: str | None = None, precision: str = "",
          avant=None) -> ConseilCalcul:
    """Enregistre la demande (droits vérifiés tout de suite : 403/404/409). Le calcul est fait par `executer`.
    `avant(calcul)` (tâche 43, file d'attente) peut renvoyer une demande identique déjà en file, ou lever (limite)."""
    verifier_demande(db, user, cas, plan_id, plan_orsec_id, hypothese_code, precision)
    if cas == "plan_orsec":
        dossier = _dossier_plan_orsec(db, user, plan_orsec_id)
        exercice = False
    else:
        dossier = _dossier_plan(db, user, plan_id, cas)
        exercice = dossier.exercice
        # Lot 1 (18/12) : pendant un exercice (plan d'exercice non levé), le conseiller est muet (409). La relecture
        # « après exercice » et les conseils « après la levée » restent possibles une fois l'exercice levé.
        from app.modules.exercices.ia_muette import refuser_pendant_exercice
        from app.modules.plans.models import Plan

        plan_du_conseil = db.get(Plan, plan_id) if plan_id is not None else None
        refuser_pendant_exercice(exercice and plan_du_conseil is not None and plan_du_conseil.actif)
    with atomic(db):
        calcul = ConseilCalcul(plan_id=plan_id if cas != "plan_orsec" else None, plan_orsec_id=plan_orsec_id, cas=cas,
                               langue="ar" if langue == "ar" else "fr", hypothese_code=hypothese_code,
                               precision=(precision or "").strip()[:PRECISION_MAX], exercice=exercice,
                               demande_par_id=user.id, priorite=PRIORITES[cas], etat=EN_ATTENTE,
                               situation_le=dossier.etabli_le, empreinte=_empreinte(dossier))
        if avant is not None:
            _verrou_compte(db, user.id)
            existant = avant(calcul)
            if existant is not None:
                return existant
        db.add(calcul)
        db.flush()
        journaliser(db, user, "CONSEIL_DEMANDE", "plan" if plan_id else "plan_orsec", plan_id or plan_orsec_id,
                    calcul=calcul.id, cas=cas, exercice=exercice)
    return calcul


VERROU_DEMANDES = 4_306_042  # clé du verrou des demandes de conseil (choix de l'application)


def _verrou_compte(db: Session, user_id: int) -> None:
    """Tâche 47 : deux demandes du même compte envoyées en même temps (double clic, deux onglets) passent l'une après
    l'autre : la seconde voit la première (même demande renvoyée, limite par compte respectée). Verrou de transaction
    PostgreSQL (la base du déploiement), libéré à la fin du dépôt ; rien sous SQLite (tests)."""
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy import text

        db.execute(text("SELECT pg_advisory_xact_lock(:cle, :compte)"), {"cle": VERROU_DEMANDES, "compte": user_id})


def _hypothese(calcul: ConseilCalcul) -> str | None:
    if calcul.cas != "et_si":
        return None
    texte = HYPOTHESES[calcul.hypothese_code][0]
    if calcul.precision:
        from app.modules.assistant_ia.base.normalisation import masquer_telephones

        texte += " : " + masquer_telephones(calcul.precision)
    return texte


def charge_pour(calcul: ConseilCalcul, dossier: Dossier, user: User) -> dict:
    """Ce qui part au service IA : le dossier filtré, les listes fermées, les nombres du dossier. Rien d'autre."""
    if calcul.cas == "apres_exercice":
        return {"langue": calcul.langue, "dossier": dossier.pour_le_modele(), "faits": [f.id for f in dossier.faits],
                "articles": articles.references(), "nombres": sorted(dossier.nombres())}
    acts = catalogue.pour_le_cas(calcul.cas, _qui(user))
    return {
        "cas": calcul.cas, "langue": calcul.langue, "exercice": calcul.exercice, "dossier": dossier.pour_le_modele(),
        "faits": [f.id for f in dossier.faits], "modules": sorted(dossier.modules_mobilises),
        "actions": [{"code": a.code, "libelle": a.fr, "qui": list(a.qui), "module": a.module} for a in acts],
        "articles": articles.references(), "nombres": sorted(dossier.nombres()), "hypothese": _hypothese(calcul),
    }


# ------------------------------------------------------------------------------------------ contrôle du serveur
class _Compteur(dict):
    def retirer(self, motif: str) -> None:
        self[motif] = self.get(motif, 0) + 1


def _permis(dossier: Dossier, refs: set[str], hypothese: str | None) -> set[int]:
    permis = dossier.nombres() | set(range(0, 14))
    for r in refs:
        permis |= _nombres(r)
    return permis


def controler_conseils(conseils: list, dossier: Dossier, user: User, cas: str, compteur: _Compteur) -> list[dict]:
    faits = {f.id for f in dossier.faits}
    permis_actions = {a.code: a for a in catalogue.pour_le_cas(cas, _qui(user))}
    refs = set(articles.references())
    permis = _permis(dossier, refs, None)
    mobilises = set(dossier.modules_mobilises)
    module_compte = user.module.numero if user.role_code in ("directeur_module", "responsable_module") and \
        user.module is not None else None
    gardes, vus = [], set()
    for c in conseils:
        if not isinstance(c, dict):
            compteur.retirer("format")
            continue
        a = permis_actions.get(c.get("action"))
        cites = [f for f in (c.get("faits") or []) if isinstance(f, str)]
        module = c.get("module") if isinstance(c.get("module"), int) else None
        texte = f"{c.get('raison') or ''} {c.get('a_verifier') or ''}"
        if a is None:
            compteur.retirer("action_inconnue")
        elif not cites or any(f not in faits for f in cites):
            compteur.retirer("fait_inconnu")
        elif c.get("qui") not in a.qui:
            compteur.retirer("mauvais_decideur")
        elif module is not None and not 1 <= module <= 13:
            compteur.retirer("module_inconnu")
        elif module_compte is not None and module is not None and module != module_compte:
            compteur.retirer("hors_portee")
        elif a.module == "obligatoire" and module is None:
            compteur.retirer("module_manquant")
        elif a.module == "interdit" and module is not None:
            compteur.retirer("module_en_trop")
        elif a.mobilise is True and module not in mobilises:
            compteur.retirer("module_non_mobilise")
        elif a.mobilise is False and module in mobilises:
            compteur.retirer("module_deja_mobilise")
        elif c.get("texte_officiel") is not None and c.get("texte_officiel") not in refs:
            compteur.retirer("article_inconnu")
        elif _TELEPHONE.search(texte.translate(_CHIFFRES_ARABES)):
            compteur.retirer("telephone")
        elif not _nombres(texte) <= permis:
            compteur.retirer("chiffre_absent")
        elif (a.code, module) in vus:
            compteur.retirer("doublon")
        else:
            vus.add((a.code, module))
            gardes.append({
                "action": a.code, "module": module, "qui": c["qui"],
                "urgence": c.get("urgence") if c.get("urgence") in URGENCES else "a_planifier",
                "raison": str(c.get("raison") or "")[:300], "faits": cites,
                "texte_officiel": c.get("texte_officiel"), "a_verifier": str(c.get("a_verifier") or "")[:200],
                "confiance": c.get("confiance") if c.get("confiance") in CONFIANCES else "faible",
            })
    return gardes


def controler_constats(constats: list, dossier: Dossier, compteur: _Compteur) -> list[dict]:
    faits = {f.id for f in dossier.faits}
    refs = set(articles.references())
    permis = _permis(dossier, refs, None)
    gardes = []
    for c in constats:
        if not isinstance(c, dict) or c.get("type") not in ("point_fort", "a_ameliorer"):
            compteur.retirer("format")
            continue
        cites = [f for f in (c.get("faits") or []) if isinstance(f, str)]
        texte = str(c.get("texte") or "")[:300]
        if not cites or any(f not in faits for f in cites):
            compteur.retirer("fait_inconnu")
        elif c.get("texte_officiel") is not None and c["texte_officiel"] not in refs:
            compteur.retirer("article_inconnu")
        elif _TELEPHONE.search(texte.translate(_CHIFFRES_ARABES)):
            compteur.retirer("telephone")
        elif not _nombres(texte) <= permis:
            compteur.retirer("chiffre_absent")
        else:
            gardes.append({"type": c["type"], "texte": texte, "faits": cites, "texte_officiel": c.get("texte_officiel")})
    return gardes


# ------------------------------------------------------------------------------------------ exécution
def executer(db: Session, calcul_id: int, etape=None) -> ConseilCalcul:
    """Fait le calcul : dossier reconstruit avec les droits du demandeur à l'heure du calcul, appel au service IA,
    contrôles, enregistrement. `etape(nom)` est appelé à chaque étape (affichage, tâche 43). Ne lève pas pour une IA
    indisponible : le calcul finit en erreur avec un code simple."""
    calcul = db.get(ConseilCalcul, calcul_id)
    if calcul is None:
        raise NotFoundError("Calcul introuvable.")
    user = db.get(User, calcul.demande_par_id)

    def marquer(nom: str) -> None:
        # Tâche 43 : un calcul arrêté par son demandeur s'arrête à l'étape suivante ; rien n'est enregistré après.
        db.refresh(calcul)
        if calcul.etat == ARRETE:
            raise _Arrete
        with atomic(db):
            calcul.etape, calcul.vu_le = nom, _now()
        if etape:
            etape(nom)

    if calcul.etat in (FINI, ERREUR, ARRETE):
        return calcul
    with atomic(db):
        calcul.etat, calcul.debut_le = EN_COURS, calcul.debut_le or _now()
    try:
        return _executer(db, calcul, user, marquer)
    except _Arrete:
        return calcul


class _Arrete(Exception):
    """Le demandeur a arrêté le calcul (tâche 43)."""


def _executer(db: Session, calcul: ConseilCalcul, user: User, marquer) -> ConseilCalcul:
    try:
        marquer("lecture")
        dossier = dossier_pour(db, user, calcul)
        marquer("proposition")
        route = "apres-exercice" if calcul.cas == "apres_exercice" else "conseiller"
        reponse = client.appeler(route, charge_pour(calcul, dossier, user))
        _encore_valable(db, user, calcul)
    except client.ConseilIndisponible as exc:
        return _finir(db, calcul, user, ERREUR, erreur=exc.code)
    except (PermissionDeniedError, NotFoundError, ConflictError) as exc:
        # Les droits ou l'état du plan ont changé depuis la demande (plan levé pendant le calcul, compte désactivé…).
        return _finir(db, calcul, user, ERREUR, erreur=type(exc).__name__.replace("Error", "").lower())
    marquer("verification")
    compteur = _Compteur()
    resultat: dict = {"faits_cites": {}, "manque": []}
    if calcul.cas == "apres_exercice":
        resultat["constats"] = controler_constats(reponse.get("constats") or [], dossier, compteur)
        cites = {f for c in resultat["constats"] for f in c["faits"]}
        vide = not resultat["constats"]
    elif calcul.cas == "et_si":
        options = []
        for o in (reponse.get("options") or [])[:3]:
            if not isinstance(o, dict):
                compteur.retirer("format")
                continue
            titre, hypo = str(o.get("titre") or "")[:80], str(o.get("hypothese") or "")[:200]
            if not _nombres(titre + " " + hypo) <= _permis(dossier, set(articles.references()), None):
                compteur.retirer("chiffre_absent")
                continue
            conseils = controler_conseils(o.get("conseils") or [], dossier, user, calcul.cas, compteur)
            if conseils:
                options.append({"titre": titre, "hypothese": hypo, "conseils": conseils})
        resultat["options"] = options
        cites = {f for o in options for c in o["conseils"] for f in c["faits"]}
        vide = not options
    else:
        resultat["conseils"] = controler_conseils(reponse.get("conseils") or [], dossier, user, calcul.cas, compteur)
        cites = {f for c in resultat["conseils"] for f in c["faits"]}
        vide = not resultat["conseils"]
    for f in dossier.faits:
        if f.id in cites:
            resultat["faits_cites"][f.id] = {"texte": f.texte, "heure": f.heure.isoformat() if f.heure else None,
                                             "source": f.source}
    if vide:
        resultat["manque"] = [str(m)[:200] for m in (reponse.get("manque") or []) if m != "pas_assez_d_elements"][:5] \
            + [i["texte"] for i in dossier.inconnus][:5]
    marquer("fin")
    return _finir(db, calcul, user, FINI, resultat=resultat, retires_serveur=dict(compteur),
                  retires_ia=reponse.get("retires") or {}, modele=str(reponse.get("modele") or "")[:60],
                  duree_ms=reponse.get("duree_ms"), etapes=reponse.get("etapes") or [])


def _finir(db, calcul, user, etat, erreur="", resultat=None, retires_serveur=None, retires_ia=None, modele="",
           duree_ms=None, etapes=None) -> ConseilCalcul:
    db.refresh(calcul)
    if calcul.etat == ARRETE:  # arrêté pendant l'appel au modèle : la réponse est jetée
        return calcul
    with atomic(db):
        calcul.etat, calcul.fin_le, calcul.erreur = etat, _now(), erreur
        if resultat is not None:
            calcul.resultat = {**resultat, "etapes": etapes or []}
        calcul.retires = {"serveur": retires_serveur or {}, "service_ia": retires_ia or {}}
        calcul.modele, calcul.duree_ms = modele, duree_ms if isinstance(duree_ms, int) else None
        nb = len((resultat or {}).get("conseils") or []) + sum(len(o["conseils"]) for o in (resultat or {}).get(
            "options") or []) + len((resultat or {}).get("constats") or [])
        journaliser(db, user, "CONSEIL_CALCULE", "plan" if calcul.plan_id else "plan_orsec",
                    calcul.plan_id or calcul.plan_orsec_id, calcul=calcul.id, cas=calcul.cas, etat=etat, erreur=erreur,
                    retenus=nb, retires=calcul.retires, exercice=calcul.exercice)
    return calcul


def demander(db: Session, user: User, cas: str, **k) -> ConseilCalcul:
    """Demande et calcul tout de suite (la tâche 43 met le calcul dans la file d'attente)."""
    calcul = creer(db, user, cas, **k)
    return executer(db, calcul.id)


# ------------------------------------------------------------------------------------------ lecture
def lire(db: Session, user: User, calcul_id: int) -> ConseilCalcul:
    calcul = db.get(ConseilCalcul, calcul_id)
    # Seul le demandeur relit son calcul : il a été fait avec les droits de son compte.
    if calcul is None or calcul.demande_par_id != user.id:
        raise NotFoundError("Calcul introuvable.")
    # Tâche 47 : et seulement tant qu'il garde ces droits (changement de rôle, de commune ou de module, désignation
    # terminée) : les faits enregistrés dans le calcul ne se relisent pas avec un accès perdu.
    try:
        verifier_acces(db, user, calcul)
    except (PermissionDeniedError, NotFoundError):
        raise NotFoundError("Calcul introuvable.") from None
    return calcul


def verifier_acces(db: Session, user: User, calcul: ConseilCalcul) -> None:
    """Le compte lit-il toujours le plan (ou le plan ORSEC) du calcul, avec la même portée ? 403/404 sinon."""
    if calcul.cas == "plan_orsec":
        from app.modules.redaction.service import RedactionService

        RedactionService(db).get_entier_for(calcul.plan_orsec_id, user)
        return
    from app.modules.conseil_ia.dossier import _plan_et_portee

    _plan_et_portee(db, user, calcul.plan_id)


def _encore_valable(db: Session, user: User, calcul: ConseilCalcul) -> None:
    """Tâche 47 : revérifié après la réponse du modèle, qui peut prendre plusieurs minutes. Plan levé ou repris en
    rédaction, droits perdus, exercice et réel qui ne correspondent plus : la réponse est jetée (409/403/404)."""
    verifier_acces(db, user, calcul)
    if calcul.cas == "plan_orsec":
        from app.modules.redaction.models import PlanOrsec

        plan_orsec = db.get(PlanOrsec, calcul.plan_orsec_id)
        db.refresh(plan_orsec)
        if plan_orsec.etat != "en_redaction":
            raise ConflictError("Le plan n'est plus en rédaction : rien à préparer avant la soumission.")
        return
    plan = _plan(db, calcul.plan_id)
    db.refresh(plan)
    if bool(plan.exercice) != bool(calcul.exercice):
        raise ConflictError("La situation a changé (exercice ou réel) : demandez une nouvelle proposition.")
    if calcul.cas == "apres_levee" and plan.actif:
        raise ConflictError("Le plan n'est pas encore levé.")
    if calcul.cas not in ("apres_levee", "apres_exercice") and not plan.actif:
        raise ConflictError("Le plan est levé : seuls les conseils « après la levée » restent possibles.")


def _page(code: str, user: User) -> str | None:
    from app.modules.assistant_ia.base.pages import PAGES_PRO, lien, ouvrable

    a = catalogue.PAR_CODE.get(code)
    if a is None or a.page is None:
        return None
    page = next((p for p in PAGES_PRO if p.chemin == a.page), None)
    return lien(page) if page is not None and ouvrable(page, user) else None


def _conseil_en_dict(c: dict, numero: str, faits: dict, user: User, langue: str, exercice: bool) -> dict:
    i = 1 if langue == "ar" else 0
    texte = articles.decrire(c["texte_officiel"], langue) if c.get("texte_officiel") else None
    return {
        "numero": numero, "action": c["action"], "action_libelle": catalogue.libelle(c["action"], langue),
        "qui": c["qui"], "qui_libelle": catalogue.QUI_LIBELLES.get(c["qui"], (c["qui"], c["qui"]))[i],
        "module": c["module"], "urgence": c["urgence"], "urgence_libelle": URGENCES[c["urgence"]][i],
        "raison": c["raison"], "a_verifier": c["a_verifier"], "confiance": c["confiance"],
        "confiance_libelle": CONFIANCES[c["confiance"]][i],
        "faits": [{"id": f, **faits.get(f, {})} for f in c["faits"]],
        "texte_officiel": texte, "choix_application": texte is None,
        "page": _page(c["action"], user), "constat": "supposition_ia", "exercice": exercice,
    }


# Tâche 43 : ce que la page affiche pendant et après le calcul (messages simples, FR et AR).
ETATS_LIBELLES = {
    EN_ATTENTE: ("En attente", "في الانتظار"), EN_COURS: ("En cours", "جارٍ"), FINI: ("Terminé", "انتهى"),
    ERREUR: ("Pas de conseil", "لا توجد نصيحة"), ARRETE: ("Arrêté", "أوقف"),
}
ETAPES_LIBELLES = {
    "": ("En attente de son tour", "في انتظار الدور"),
    "lecture": ("Lecture de la situation", "قراءة الوضعية"),
    "proposition": ("L'IA prépare ses conseils", "الذكاء الاصطناعي يحضّر نصائحه"),
    "verification": ("Vérification avec les règles de l'application", "التحقق بقواعد التطبيق"),
    "fin": ("Terminé", "انتهى"),
}
ERREURS_LIBELLES = {
    "eteint": ("Le conseiller est éteint. Les faits et les règles restent affichés.",
               "المستشار متوقف. تبقى الوقائع والقواعد معروضة."),
    "trop_lent": ("Le conseiller a mis trop de temps. Les faits et les règles restent affichés.",
                  "استغرق المستشار وقتاً طويلاً. تبقى الوقائع والقواعد معروضة."),
    "abandonne": ("Le calcul a été interrompu. Vous pouvez le relancer.", "توقف الحساب. يمكنكم إعادة تشغيله."),
}
_ERREUR_PAR_DEFAUT = ("Le conseiller ne répond pas. Les faits et les règles restent affichés.",
                      "المستشار لا يجيب. تبقى الوقائع والقواعد معروضة.")
_ERREUR_DROITS = ("La situation ou vos droits ont changé : refaites la demande.",
                  "تغيّرت الوضعية أو صلاحياتكم: أعيدوا الطلب.")


def libelles(calcul: ConseilCalcul, langue: str) -> dict:
    from app.modules.assistant_ia.base.reponse import heure_locale

    i = 1 if langue == "ar" else 0
    erreur = None
    if calcul.etat == ERREUR:
        if calcul.erreur in ("permissiondenied", "notfound", "conflict"):
            erreur = _ERREUR_DROITS[i]
        else:
            erreur = ERREURS_LIBELLES.get(calcul.erreur, _ERREUR_PAR_DEFAUT)[i]
    situation = None
    if calcul.situation_le:
        heure = heure_locale(calcul.situation_le, langue)
        situation = f"Situation de {heure}" if i == 0 else f"الوضعية على الساعة {heure}"
    return {"etat_libelle": ETATS_LIBELLES[calcul.etat][i],
            "etape_libelle": ETAPES_LIBELLES.get(calcul.etape, ETAPES_LIBELLES[""])[i]
            if calcul.etat in (EN_ATTENTE, EN_COURS) else None,
            "erreur_message": erreur, "situation": situation,
            "mention": ("EXERCICE", "تمرين")[i] if calcul.exercice else None,
            "peut_arreter": calcul.etat in (EN_ATTENTE, EN_COURS)}


def en_dict(calcul: ConseilCalcul, user: User, langue: str | None = None) -> dict:
    langue = langue or calcul.langue
    i = 1 if langue == "ar" else 0
    r = calcul.resultat or {}
    faits = r.get("faits_cites") or {}
    conseils = [_conseil_en_dict(c, f"C{n}", faits, user, langue, calcul.exercice)
                for n, c in enumerate(r.get("conseils") or [], 1)]
    options = []
    for k, o in enumerate(r.get("options") or [], 1):
        options.append({"numero": f"O{k}", "titre": o["titre"], "hypothese": o["hypothese"],
                        "conseils": [_conseil_en_dict(c, f"O{k}C{n}", faits, user, langue, calcul.exercice)
                                     for n, c in enumerate(o["conseils"], 1)]})
    constats = [{"numero": f"K{n}", **c, "faits": [{"id": f, **faits.get(f, {})} for f in c["faits"]],
                 "texte_officiel": articles.decrire(c["texte_officiel"], langue) if c.get("texte_officiel") else None}
                for n, c in enumerate(r.get("constats") or [], 1)]
    vide = calcul.etat == FINI and not conseils and not options and not constats
    return {
        "id": calcul.id, "cas": calcul.cas, "cas_libelle": CAS[calcul.cas][i], "plan": calcul.plan_id,
        "plan_orsec": calcul.plan_orsec_id, "etat": calcul.etat, "etape": calcul.etape, "erreur": calcul.erreur,
        "exercice": calcul.exercice, "langue": calcul.langue,
        "hypothese": (HYPOTHESES[calcul.hypothese_code][i] if calcul.hypothese_code else None),
        "situation_le": calcul.situation_le, "cree_le": calcul.cree_le, "fin_le": calcul.fin_le,
        "duree_ms": calcul.duree_ms, "modele": calcul.modele,
        "conseils": conseils, "options": options, "constats": constats,
        "pas_assez": vide,
        "message": (("Je n'ai pas assez d'éléments pour conseiller.", "ليست لدي عناصر كافية لتقديم النصيحة.")[i]
                    if vide else None),
        "manque": r.get("manque") or [],
        "retires": calcul.retires or {},
        "bandeau": ("Aide à la décision : c'est vous qui décidez.", "مساعدة على اتخاذ القرار: أنتم من يقرر.")[i],
        **libelles(calcul, langue),
    }


def choix(langue: str = "fr") -> dict:
    i = 1 if langue == "ar" else 0
    from app.modules.conseil_ia.avis import motifs

    return {"cas": [{"code": k, "libelle": v[i]} for k, v in CAS.items()],
            "hypotheses": [{"code": k, "libelle": v[i]} for k, v in HYPOTHESES.items()],
            "motifs_pas_utile": motifs(langue)}


def _json(d) -> str:  # utilitaire des tests
    return json.dumps(d, ensure_ascii=False, default=str)
