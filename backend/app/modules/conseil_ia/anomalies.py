"""Suite 6, tâche 41 : anomalies d'un plan, en deux temps.

1. **Tout de suite, des règles** (regles.py) : la détection met à jour une ligne par (plan, clé), sans doublon.
2. **Ensuite, l'IA** (si elle est allumée) relit le dossier de situation et ces anomalies : elle les classe par urgence,
   relie celles qui ont la même cause, explique le risque, propose quoi vérifier, et peut **supposer** d'autres
   anomalies. Tout ce qu'elle renvoie est contrôlé : clé ou fait inexistant, chiffre absent du dossier → retiré.

Traitement : vue, corrigée, fausse alerte (motif prédéfini), reportée. Une anomalie traitée ne revient pas toutes les
minutes : « vue » reste vue ; « fausse alerte » ne revient jamais pour la même clé ; « reportée » revient à l'heure
dite ; « corrigée » ne revient que si la règle la voit encore après `REOUVERTURE_MINUTES`.

Les anomalies d'évacuation déjà signalées par la Protection civile (`anomalies_evacuation`) ne sont pas recopiées :
la ligne de la règle pointe vers elles. L'IA conseille, l'humain décide : rien ici ne change le plan.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.conseil_ia import client, regles
from app.modules.conseil_ia.dossier import _numero, _plan_et_portee, construire
from app.modules.conseil_ia.models import (
    CORRIGEE,
    FAUSSE_ALERTE,
    MOTIFS_FAUSSE_ALERTE,
    ORIGINE_IA,
    ORIGINE_REGLE,
    OUVERTE,
    REPORTEE,
    REPORTS_MINUTES,
    VUE,
    AnomalieDetectee,
)
from app.modules.journal.service import journaliser
from app.modules.plans.destinataires import au_nom_de_plan, conduit_plan
from app.modules.plans.models import Plan

REOUVERTURE_MINUTES = 30
GRAVITES = {"haute": 0, "moyenne": 1, "basse": 2}
TEXTE_IA_MAX = 400
SUPPOSEES_MAX = 5


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=UTC) if d is not None and d.tzinfo is None else d


# --------------------------------------------------------------------------------------------- détection (règles)
def actualiser(db: Session, plan, maintenant: datetime | None = None) -> list[AnomalieDetectee]:
    """Passe les règles et met à jour les lignes du plan (une par clé). Ne touche pas aux anomalies supposées par l'IA."""
    from app.modules.evacuations.models import AnomalieEvacuation

    maintenant = maintenant or _now()
    constats = {c.cle: c for c in regles.detecter(db, plan, maintenant)}
    existantes = {a.cle: a for a in db.scalars(select(AnomalieDetectee).where(
        AnomalieDetectee.plan_id == plan.id, AnomalieDetectee.origine == ORIGINE_REGLE))}
    signalees = {a.evacuation_id: a.id for a in db.scalars(select(AnomalieEvacuation).where(
        AnomalieEvacuation.plan_id == plan.id, AnomalieEvacuation.traitee_le.is_(None)))}
    with atomic(db):
        for cle, c in constats.items():
            a = existantes.get(cle)
            if a is None:
                a = AnomalieDetectee(plan_id=plan.id, cle=cle, regle=c.regle, origine=ORIGINE_REGLE,
                                     exercice=plan.exercice, detectee_le=maintenant)
                db.add(a)
            a.gravite, a.module, a.valeurs = c.gravite, c.module, c.valeurs
            a.objet_type, a.objet_id = c.objet_type, c.objet_id
            a.constatee_le, a.disparue_le = maintenant, None
            a.anomalie_evacuation_id = signalees.get(c.objet_id) if c.objet_type == "evacuation" else None
            _reouvrir_si_besoin(a, maintenant)
        for cle, a in existantes.items():
            if cle not in constats and a.disparue_le is None:
                a.disparue_le = maintenant
    return list(db.scalars(select(AnomalieDetectee).where(AnomalieDetectee.plan_id == plan.id)))


def _reouvrir_si_besoin(a: AnomalieDetectee, maintenant: datetime) -> None:
    if a.etat == REPORTEE and a.reportee_jusqu_au and _aware(a.reportee_jusqu_au) <= maintenant:
        a.etat, a.reportee_jusqu_au = OUVERTE, None
    elif a.etat == CORRIGEE and a.traitee_le and \
            maintenant - _aware(a.traitee_le) >= timedelta(minutes=REOUVERTURE_MINUTES):
        a.etat = OUVERTE
    # VUE et FAUSSE_ALERTE ne reviennent pas d'elles-mêmes.


# --------------------------------------------------------------------------------------------- lecture
def _visibles(user: User, module_limite: int | None, lignes: list[AnomalieDetectee]) -> list[AnomalieDetectee]:
    if module_limite is None:
        return lignes
    from app.modules.organismes.models import Module  # noqa: F401  (numéro du module de l'utilisateur)

    numero = user.module.numero if getattr(user, "module", None) is not None else None
    return [a for a in lignes if a.module is None or a.module == numero]


def portee_de(db: Session, module_limite: int | None) -> str:
    """Même libellé que `Dossier.portee` : « autorite » ou « module N »."""
    return "autorite" if module_limite is None else f"module {_numero(db, module_limite)}"


def _lecture_ia_visible(a: AnomalieDetectee, portee: str) -> bool:
    """Tâche 47 : la lecture de l'IA (rang, explication, faits cités) et les anomalies qu'elle suppose ont été faites
    sur le dossier d'une portée ; on ne les montre qu'aux comptes de cette portée."""
    return a.ia_le is not None and a.ia_portee == portee


def _muette(plan) -> None:
    """Lot 1 (18/12) : sur un plan d'exercice actif, le conseiller (anomalies comprises) est muet (409)."""
    from app.modules.exercices.ia_muette import refuser_pendant_exercice

    refuser_pendant_exercice(bool(plan.exercice and plan.actif))


def lister_avec_portee(db: Session, user: User, plan_id: int, maintenant: datetime | None = None) -> tuple:
    """Anomalies du plan visibles par le compte (mêmes droits que le dossier), les plus graves d'abord ; les
    disparues et les traitées après. Renvoie (plan, lignes, portée du compte)."""
    plan, _, module_limite = _plan_et_portee(db, user, plan_id)
    _muette(plan)
    portee = portee_de(db, module_limite)
    lignes = _visibles(user, module_limite, actualiser(db, plan, maintenant))
    lignes = [a for a in lignes if a.origine == ORIGINE_REGLE or _lecture_ia_visible(a, portee)]
    maintenant = maintenant or _now()
    lignes = [a for a in lignes if not (a.etat == REPORTEE and a.reportee_jusqu_au
                                        and _aware(a.reportee_jusqu_au) > maintenant)]

    def ordre(a: AnomalieDetectee):
        a_traiter = a.etat == OUVERTE and a.disparue_le is None
        rang = a.ia_rang if a.ia_rang is not None and _lecture_ia_visible(a, portee) else 999
        return (not a_traiter, rang, GRAVITES.get(a.gravite, 3), a.origine != ORIGINE_REGLE, a.id)

    return plan, sorted(lignes, key=ordre), portee


def lister(db: Session, user: User, plan_id: int, maintenant: datetime | None = None) -> tuple:
    plan, lignes, _ = lister_avec_portee(db, user, plan_id, maintenant)
    return plan, lignes


def en_dict(a: AnomalieDetectee, langue: str, portee: str) -> dict:
    """`portee` : celle du compte qui lit (voir `lister_avec_portee`). La lecture de l'IA d'une autre portée est cachée."""
    if a.origine == ORIGINE_REGLE:
        texte = regles.texte(a.regle, a.valeurs, langue)
        justification = regles.REGLES.get(a.regle, ("", "", "", ""))[3]
    else:
        texte = (a.valeurs or {}).get("texte", "")
        justification = ""
    return {
        "id": a.id, "cle": a.cle, "regle": a.regle, "origine": a.origine,
        "constat": "regle" if a.origine == ORIGINE_REGLE else "supposition_ia",
        "gravite": a.gravite, "module": a.module, "texte": texte, "justification": justification,
        "exercice": a.exercice, "etat": a.etat, "disparue": a.disparue_le is not None,
        "detectee_le": a.detectee_le, "constatee_le": a.constatee_le, "reportee_jusqu_au": a.reportee_jusqu_au,
        "deja_signalee_par_pc": a.anomalie_evacuation_id,
        "ia": None if not _lecture_ia_visible(a, portee) else {
            "rang": a.ia_rang, "groupe": a.ia_groupe, "explication": a.ia_explication,
            "a_verifier": a.ia_a_verifier, "faits": a.ia_faits},
    }


# --------------------------------------------------------------------------------------------- traitement
def _peut_traiter(db: Session, user: User, plan: Plan, module_limite: int | None, a: AnomalieDetectee) -> bool:
    # Décision : l'autorité qui conduit le plan (ou son représentant), pas un niveau supérieur qui le lit seulement.
    if conduit_plan(user, plan, db):
        return True
    if module_limite is not None and user.role_code == RoleCode.DIRECTEUR_MODULE.value:
        return a.module is not None and user.module is not None and a.module == user.module.numero
    return False


def traiter(db: Session, user: User, anomalie_id: int, etat: str, motif_code: str | None = None,
            precision: str = "", reporter_minutes: int | None = None) -> tuple[AnomalieDetectee, str]:
    """Renvoie (anomalie, portée du compte)."""
    a = db.get(AnomalieDetectee, anomalie_id)
    if a is None:
        raise NotFoundError("Anomalie introuvable.")
    plan_a, _, module_limite = _plan_et_portee(db, user, a.plan_id)  # 403/404 comme l'écran du plan
    _muette(plan_a)
    portee = portee_de(db, module_limite)
    if a not in _visibles(user, module_limite, [a]) or (a.origine != ORIGINE_REGLE
                                                        and not _lecture_ia_visible(a, portee)):
        raise NotFoundError("Anomalie introuvable.")
    if not _peut_traiter(db, user, plan_a, module_limite, a):
        raise PermissionDeniedError("Seuls l'autorité du plan et le directeur du module concerné traitent une anomalie.")
    if etat not in (VUE, CORRIGEE, FAUSSE_ALERTE, REPORTEE):
        raise BusinessRuleError("État inconnu.")
    precision = (precision or "").strip()
    if etat == FAUSSE_ALERTE:
        if motif_code not in MOTIFS_FAUSSE_ALERTE:
            raise BusinessRuleError("Motif de fausse alerte inconnu.")
        if motif_code == "autre" and not precision:
            raise BusinessRuleError("Précisez le motif.")
    if etat == REPORTEE and reporter_minutes not in REPORTS_MINUTES:
        raise BusinessRuleError("Durée de report inconnue.")
    maintenant = _now()
    with atomic(db):
        a.etat, a.traitee_par_id, a.traitee_le = etat, user.id, maintenant
        a.motif_code = motif_code if etat == FAUSSE_ALERTE else None
        a.precision = precision[:500]
        a.reportee_jusqu_au = maintenant + timedelta(minutes=reporter_minutes) if etat == REPORTEE else None
        journaliser(db, user, "CONSEIL_ANOMALIE_TRAITEE", "plan", a.plan_id, anomalie=a.id, regle=a.regle, etat=etat,
                    motif_code=a.motif_code, exercice=a.exercice, **au_nom_de_plan(user, plan_a, db))
    return a, portee


# --------------------------------------------------------------------------------------------- deuxième temps (IA)
def _nombres(texte: str) -> set[int]:
    return {int(n) for n in re.findall(r"\d+", texte or "")}


def classer(db: Session, user: User, plan_id: int, langue: str = "fr") -> dict:
    """L'IA relit le dossier et les anomalies ouvertes. Renvoie le résumé des contrôles. Lève ConseilIndisponible si
    le service est éteint ou trop lent (les règles restent affichées)."""
    dossier = construire(db, user, plan_id)
    plan, lignes = lister(db, user, plan_id)
    ouvertes = [a for a in lignes if a.etat == OUVERTE and a.disparue_le is None]
    charge = {
        "langue": langue, "exercice": dossier.exercice, "dossier": dossier.pour_le_modele(),
        "faits": [f.id for f in dossier.faits],
        "anomalies": [{"cle": a.cle, "gravite": a.gravite, "texte": regles.texte(a.regle, a.valeurs, "fr")}
                      for a in ouvertes if a.origine == ORIGINE_REGLE],
    }
    reponse = client.appeler("anomalies", charge)
    faits_connus = set(charge["faits"])
    nombres_connus = dossier.nombres() | {n for a in ouvertes for n in _nombres(regles.texte(a.regle, a.valeurs, "fr"))}
    par_cle = {a.cle: a for a in ouvertes}
    retires: dict[str, int] = {}

    def retirer(motif: str) -> None:
        retires[motif] = retires.get(motif, 0) + 1

    maintenant = _now()
    gardes = 0
    with atomic(db):
        for item in reponse.get("classement") or []:
            if not isinstance(item, dict) or item.get("cle") not in par_cle:
                retirer("cle_inconnue")
                continue
            faits = [f for f in item.get("faits") or [] if isinstance(f, str)]
            if any(f not in faits_connus for f in faits):
                retirer("fait_inconnu")
                continue
            explication = str(item.get("explication") or "")[:TEXTE_IA_MAX]
            a_verifier = str(item.get("a_verifier") or "")[:TEXTE_IA_MAX]
            if not _nombres(explication + " " + a_verifier) <= nombres_connus:
                retirer("chiffre_absent")
                continue
            a = par_cle[item["cle"]]
            rang = item.get("rang")
            a.ia_rang = rang if isinstance(rang, int) and 0 < rang < 100 else None
            a.ia_groupe = str(item.get("groupe") or "")[:40] or None
            a.ia_explication, a.ia_a_verifier, a.ia_faits, a.ia_le = explication, a_verifier, faits, maintenant
            a.ia_portee = dossier.portee
            gardes += 1
        supposees = 0
        for item in (reponse.get("supposees") or [])[:SUPPOSEES_MAX]:
            if not isinstance(item, dict):
                retirer("format")
                continue
            texte = str(item.get("texte") or "").strip()[:TEXTE_IA_MAX]
            faits = [f for f in item.get("faits") or [] if isinstance(f, str)]
            if not texte or not faits:
                retirer("sans_fait")
                continue
            if any(f not in faits_connus for f in faits):
                retirer("fait_inconnu")
                continue
            if not _nombres(texte) <= nombres_connus:
                retirer("chiffre_absent")
                continue
            cle = "ia:" + hashlib.sha1("|".join(sorted(faits)).encode() + texte.encode()).hexdigest()[:16]
            a = db.scalars(select(AnomalieDetectee).where(AnomalieDetectee.plan_id == plan.id,
                                                          AnomalieDetectee.cle == cle)).first()
            if a is None:
                a = AnomalieDetectee(plan_id=plan.id, cle=cle, regle="supposition_ia", origine=ORIGINE_IA,
                                     exercice=plan.exercice, gravite="moyenne", detectee_le=maintenant)
                db.add(a)
            a.valeurs = {"texte": texte, "langue": langue}
            a.ia_a_verifier = str(item.get("a_verifier") or "")[:TEXTE_IA_MAX]
            a.ia_faits, a.ia_le, a.constatee_le = faits, maintenant, maintenant
            a.ia_portee = dossier.portee
            supposees += 1
        journaliser(db, user, "CONSEIL_ANOMALIES_CLASSEES", "plan", plan.id, gardes=gardes, supposees=supposees,
                    retires=retires, exercice=plan.exercice)
    return {"classees": gardes, "supposees": supposees, "retires": retires}
