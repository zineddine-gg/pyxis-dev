"""Contrôles de cohérence d'un plan ORSEC rédigé (CC-01 à CC-15).

CC-01 à CC-10 et CC-13 à CC-15 (décret 19-59, art. 9, voir `preparation`) sont bloquants pour la soumission ;
CC-11 (moyens matériels recensés) et CC-12 (missions rangées
par phase, correction L5 du 11/12) sont des avertissements.
Les contrôles propres à une fiche (CC-02 à CC-05, CC-07 à CC-11) sont aussi passés à la remise par le PCF et à
la validation par le secrétaire général : une fiche incomplète ne peut être ni remise ni validée.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.core.access.permissions import ROLES, RoleCode
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.redaction import preparation
from app.modules.redaction.models import FichePlan, PlanOrsec
from app.modules.redaction.referentiel import SUPPLEANTS, numero
from app.modules.territoires.repository import TerritoireRepository

NB_MODULES = 13
# Comptes qui peuvent figurer dans la fiche d'un module : ses agents, son PCO, son PCF.
ROLES_FICHE = {RoleCode.AGENT_MODULE, RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}

LIBELLES = {
    "CC-01": "Les 13 modules ont une fiche validée par le secrétaire général",
    "CC-02": "Chaque module a un responsable",
    "CC-03": "Chaque module a deux suppléants",
    "CC-04": "Chaque personne a deux numéros de téléphone",
    "CC-05": "Les deux numéros d'une même personne sont différents",
    "CC-06": "Un numéro n'appartient qu'à une seule personne",
    "CC-07": "Chaque module a au moins une mission",
    "CC-08": "Chaque module a au moins un agent recensé",
    "CC-09": "Chaque personne est un compte actif du module, avec son e-mail",
    "CC-10": "Une personne ne figure qu'une fois dans la fiche de son module",
    "CC-11": "Chaque module recense ses moyens matériels",
    # Correction L5 (11/12) : loi 24-04, art. 89 (missions de chaque intervenant pour chaque étape). Choix de
    # l'application : avertissement seulement, un module peut n'avoir aucune mission en relèvement.
    "CC-12": "Chaque module range ses missions entre la phase d'urgence et la phase de relèvement",
    # Suite 13, tâche 100 : décret 19-59, art. 9 (cartographie, historicité, synthèse de l'analyse des risques).
    "CC-13": "Au moins une zone à risque est sur la carte",
    "CC-14": "L'historique des catastrophes est rempli, ou « aucune catastrophe connue » est déclaré",
    "CC-15": "La synthèse de l'analyse des risques est écrite ou jointe",
}
NON_BLOQUANTS = {"CC-11", "CC-12"}
CODES_FICHE = ("CC-02", "CC-03", "CC-04", "CC-05", "CC-07", "CC-08", "CC-09", "CC-10")


class CompteDesigne:
    """Compte vu avec le rôle de sa désignation pour le semestre d'un plan préparé d'avance (OC-10) : le rôle, le
    module et la fonction par défaut sont ceux de la désignation ; identité, e-mail et numéros viennent du compte."""

    def __init__(self, compte: User, designation):
        self._compte = compte
        self.role_code = designation.role_code
        self.module_id = designation.module_id
        self.role = SimpleNamespace(libelle=ROLES[RoleCode(designation.role_code)][0], code=designation.role_code)
        self.fonction_par_defaut = designation.libelle

    def __getattr__(self, nom: str):
        return getattr(self._compte, nom)


def comptes_designes(db: Session, territoire_id: int, periode_id: int, module_ids: set[int] | None = None) -> dict:
    """Comptes actifs désignés dans les unités du territoire pour ce semestre (prévus, en vigueur ou reconduits)."""
    from app.modules.designations.models import ETATS_OCCUPANTS, Designation

    stmt = select(Designation).where(Designation.territoire_id == territoire_id, Designation.periode_id == periode_id,
                                     Designation.etat.in_(ETATS_OCCUPANTS))
    if module_ids is not None:
        stmt = stmt.where(Designation.module_id.in_(module_ids))
    return {d.compte_id: CompteDesigne(d.compte, d) for d in db.scalars(stmt) if d.compte.actif}


def comptes_du_plan(db: Session, plan: PlanOrsec) -> dict[int, User]:
    """Comptes actifs des modules sur le territoire du plan (et ses communes pour un plan de wilaya). Plan du prochain
    semestre : les comptes désignés pour ce semestre, avec le module de leur désignation (contrôle CC-09)."""
    from app.modules.designations import horloge

    if horloge.est_futur(db, plan.periode_id):
        return comptes_designes(db, plan.territoire_id, plan.periode_id)
    territoires = TerritoireRepository(db).descendant_ids(plan.territoire)
    return {u.id: u for u in UserRepository(db).active(ROLES_FICHE, None, territoires)}


def personnes(fiche: FichePlan) -> list[tuple[str, dict]]:
    gens = []
    if fiche.responsable:
        gens.append(("responsable", fiche.responsable))
    gens += [(f"suppléant {i}", p) for i, p in enumerate(fiche.suppleants or [], start=1) if p]
    gens += [("agent", p) for p in fiche.membres or [] if p]
    return gens


def nom_de(p: dict) -> str:
    return f"{p.get('prenom', '')} {p.get('nom', '')}".strip() or "sans nom"


def _qui(fiche: FichePlan, role: str, p: dict) -> str:
    return f"M{fiche.module.numero} — {role} {nom_de(p)}"


def identite(p: dict) -> str:
    return f"compte:{p['compte_id']}" if isinstance(p.get("compte_id"), int) else nom_de(p).lower()


def problemes_fiche(fiche: FichePlan, comptes: dict[int, User]) -> dict[str, list[str]]:
    """Contrôles propres à une fiche (tout sauf CC-01 et CC-06)."""
    res: dict[str, list[str]] = {code: [] for code in (*CODES_FICHE, "CC-11", "CC-12")}
    m = f"M{fiche.module.numero}"
    r = fiche.responsable or {}
    if not r.get("nom"):
        res["CC-02"].append(f"{m} : responsable non renseigné")
    nb_supp = len([p for p in fiche.suppleants or [] if p])
    if nb_supp < SUPPLEANTS:
        res["CC-03"].append(f"{m} : {nb_supp} suppléant(s) sur {SUPPLEANTS}")
    if not [x for x in [*(fiche.missions or []), *(fiche.missions_releve or [])] if str(x).strip()]:
        res["CC-07"].append(f"{m} : aucune mission")
    if not [p for p in fiche.membres or [] if p]:
        res["CC-08"].append(f"{m} : aucun agent")
    if not fiche.moyens:
        res["CC-11"].append(f"{m} : aucun moyen matériel")
    # Missions toutes laissées en urgence : le module ne les a pas rangées entre les deux phases.
    urgence = [x for x in fiche.missions or [] if str(x).strip()]
    releve = [x for x in fiche.missions_releve or [] if str(x).strip()]
    if urgence and not releve:
        res["CC-12"].append(f"{m} : missions non rangées par phase (aucune en relèvement)")
    vus: set[str] = set()
    for role, p in personnes(fiche):
        t1, t2 = numero(p.get("telephone")), numero(p.get("telephone2"))
        if not t1 or not t2:
            res["CC-04"].append(_qui(fiche, role, p) + (" : un seul numéro" if (t1 or t2) else " : aucun numéro"))
        if t1 and t1 == t2:
            res["CC-05"].append(_qui(fiche, role, p))
        compte = comptes.get(p.get("compte_id")) if isinstance(p.get("compte_id"), int) else None
        if compte is None:
            res["CC-09"].append(_qui(fiche, role, p) + " : pas un compte actif de la plateforme")
        elif compte.module_id != fiche.module_id:
            res["CC-09"].append(_qui(fiche, role, p) + " : compte d'un autre module")
        elif not (p.get("email") or compte.email):
            res["CC-09"].append(_qui(fiche, role, p) + " : e-mail manquant")
        cle = identite(p)
        if cle in vus:
            res["CC-10"].append(_qui(fiche, role, p))
        vus.add(cle)
    return res


def controler(plan: PlanOrsec, comptes: dict[int, User] | None = None) -> list[dict]:
    if comptes is None:
        comptes = comptes_du_plan(object_session(plan), plan)
    fiches = list(plan.fiches)
    resultats: dict[str, list[str]] = {code: [] for code in LIBELLES}

    modules = {f.module.numero for f in fiches}
    for n in range(1, NB_MODULES + 1):
        if n not in modules:
            resultats["CC-01"].append(f"Module {n} : aucune fiche")
    proprietaires: dict[str, tuple[str, str]] = {}
    for fiche in fiches:
        if fiche.etat != "validee":
            resultats["CC-01"].append(f"M{fiche.module.numero} : fiche non validée")
        for code, details in problemes_fiche(fiche, comptes).items():
            resultats[code] += details
        for _, p in personnes(fiche):
            for t in {numero(p.get("telephone")), numero(p.get("telephone2"))} - {""}:
                deja = proprietaires.get(t)
                if deja is not None and deja[0] != identite(p):
                    resultats["CC-06"].append(f"{t} : {deja[1]} et {nom_de(p)}")
                proprietaires.setdefault(t, (identite(p), nom_de(p)))
    resultats.update(preparation.manques(object_session(plan), plan))

    return [
        {"code": code, "libelle": LIBELLES[code], "ok": not details, "bloquant": code not in NON_BLOQUANTS,
         "details": details[:20], "details_ar": [detail_ar(d) for d in details[:20]], "nombre": len(details)}
        for code, details in resultats.items()
    ]


# Suite 2, tâche 15 : version arabe des détails des contrôles. Les détails gardent leur forme française (anciens
# clients, journal) ; leur version arabe est calculée à partir de ces formes fixes. Les noms et numéros restent tels
# quels.
_ROLES_AR = {"responsable": "المسؤول", "agent": "العون"}
_FINS_AR = {
    "responsable non renseigné": "المسؤول غير محدد",
    "aucune mission": "لا توجد أي مهمة",
    "aucun agent": "لا يوجد أي عون",
    "aucun moyen matériel": "لا توجد أي وسيلة مادية",
    "missions non rangées par phase (aucune en relèvement)": "المهام غير مرتبة حسب المرحلة (لا شيء في التعافي)",
    "fiche non validée": "البطاقة غير مصادق عليها",
    "aucune fiche": "لا توجد أي بطاقة",
    "un seul numéro": "رقم واحد فقط",
    "aucun numéro": "لا يوجد أي رقم",
    "pas un compte actif de la plateforme": "ليس حسابًا نشطًا في المنصة",
    "compte d'un autre module": "حساب مقياس آخر",
    "e-mail manquant": "البريد الإلكتروني ناقص",
}
# Suite 13, tâche 100.
_PREPARATION_AR = {
    "Aucune zone à risque sur la carte du territoire": "لا توجد أي منطقة معرضة للخطر على خريطة الإقليم",
    "Historique vide : saisissez les catastrophes passées ou déclarez « aucune catastrophe connue »":
        "تاريخ الكوارث فارغ: سجّلوا الكوارث السابقة أو صرّحوا بـ « لا توجد كارثة معروفة »",
    "Synthèse de l'analyse des risques absente": "خلاصة تحليل الأخطار غير موجودة",
}
_SUPPLEANTS = re.compile(r"(\d+) suppléant\(s\) sur (\d+)")
_PERSONNE = re.compile(r"M(\d+) — (responsable|agent|suppléant (\d+)) (.+?)(?: : (.+))?")
_MODULE = re.compile(r"(?:M|Module )(\d+) : (.+)")
_NUMERO_PARTAGE = re.compile(r"(\S+) : (.+) et (.+)")


def _nom_ar(nom: str) -> str:
    return "بدون اسم" if nom == "sans nom" else nom


def detail_ar(detail: str) -> str:
    """Version arabe d'un détail de contrôle ; le détail tel quel si sa forme n'est pas connue."""
    if detail in _PREPARATION_AR:
        return _PREPARATION_AR[detail]
    m = _PERSONNE.fullmatch(detail)
    if m:
        role = f"المستخلف {m.group(3)}" if m.group(3) else _ROLES_AR[m.group(2)]
        texte = f"المقياس {m.group(1)} — {role} {_nom_ar(m.group(4))}"
        return f"{texte}: {_FINS_AR.get(m.group(5), m.group(5))}" if m.group(5) else texte
    m = _MODULE.fullmatch(detail)
    if m:
        fin = m.group(2)
        s = _SUPPLEANTS.fullmatch(fin)
        fin_ar = f"{s.group(1)} مستخلف من أصل {s.group(2)}" if s else _FINS_AR.get(fin, fin)
        return f"المقياس {m.group(1)}: {fin_ar}"
    m = _NUMERO_PARTAGE.fullmatch(detail)
    if m:
        return f"{m.group(1)}: {_nom_ar(m.group(2))} و{_nom_ar(m.group(3))}"
    return detail


def bloquants(resultats: list[dict]) -> list[str]:
    return [r["code"] for r in resultats if r["bloquant"] and not r["ok"]]
