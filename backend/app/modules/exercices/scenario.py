"""Suite 9, tâche 68 : scénario de l'IA relié au vrai exercice programmé, et moteur d'injection par règles.

- Le scénario est généré **pour un exercice programmé** : son type et son territoire viennent du programme ; ses
  modules viennent de la table du type (`modules_cibles`, envoyé au service d'IA) ; il couvre les **2 phases**
  (urgence, relèvement). Il contient un **signalement de départ** et des **événements prévus**, pris dans une liste
  fermée, avec leur heure relative.
- Le service d'IA de l'équipe n'est pas modifié ici (`taches/PATCH_EQUIPE_SCENARIO.md`). Sans son patch, le serveur
  convertit le scénario actuel (`deroule_minute`) : il garde les modules du type seulement et classe chaque étape dans
  la liste fermée. Si le service d'IA ne répond pas, le serveur écrit un scénario par règles (choix de l'application).
- Le **pilote** relit et valide le scénario ; « Démarrer » crée le signalement de départ **d'exercice** par la route du
  lot 1 (`ExerciceService.creer_signalement`). Les joueurs ne voient jamais le scénario.
- Le **moteur d'injection** (tâche de fond) crée les événements prévus à l'heure, comme de vrais objets marqués
  exercice : un nouveau signalement d'exercice, ou un message d'exercice aux modules concernés du type. Il ne donne
  jamais de conseil et n'envoie aucun texte écrit par l'IA aux joueurs : seulement des phrases fixes.

Tout ce qui suit est un choix de l'application, à écrire dans un futur OC.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, DomainError, NotFoundError
from app.modules.auth.models import User
from app.modules.exercices import attendus as referentiel
from app.modules.exercices.models import ExerciceInjection, ExerciceProgramme
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier

log = logging.getLogger("cadm.exercices.scenario")

URGENCE, RELEVEMENT = referentiel.URGENCE, referentiel.RELEVEMENT

# Liste fermée des événements qu'un scénario peut injecter (choix de l'application).
NATURES: dict[str, tuple[str, str]] = {
    "nouveau_signalement": ("Nouveau signalement", "بلاغ جديد"),
    "aggravation": ("Aggravation de la situation", "تفاقم الوضعية"),
    "axe_coupe": ("Axe routier coupé", "طريق مقطوع"),
    "reseau_coupe": ("Réseau coupé", "شبكة مقطوعة"),
}
# Modules qu'un événement concerne (il n'est possible que si l'un d'eux est prévu pour le type, dans sa phase).
MODULES_NATURE: dict[str, tuple[int, ...]] = {
    "nouveau_signalement": (1,), "aggravation": (1,), "axe_coupe": (2, 8), "reseau_coupe": (6, 9, 11),
}
# Événements possibles en relèvement : seulement ceux qui touchent un module du relèvement (pas de nouveau
# signalement ni d'aggravation : la Protection civile est libérée au relèvement).
NATURES_RELEVEMENT = ("axe_coupe", "reseau_coupe")
RESEAUX: dict[str, tuple[int, str, str]] = {
    "electricite": (6, "électricité", "الكهرباء"), "gaz": (6, "gaz", "الغاز"),
    "eau": (9, "eau potable", "الماء الصالح للشرب"), "telecom": (11, "télécommunications", "الاتصالات"),
}
AGGRAVATIONS: dict[str, tuple[str, str]] = {
    "extension": ("la zone touchée s'étend", "المنطقة المتضررة تتسع"),
    "victimes": ("de nouvelles victimes sont signalées", "يُبلَّغ عن ضحايا جدد"),
    "acces": ("l'accès aux lieux devient difficile", "الوصول إلى المكان يصبح صعبا"),
}
STATUTS_INJECTION = ("prevue", "injectee", "annulee", "echec")
EVENEMENTS_MAX = 12
MINUTES_MAX = 24 * 60
# Scénario par règles (le service d'IA ne répond pas) : heures relatives, choix de l'application.
SCENARIO_REGLES = (
    (URGENCE, 30, "aggravation"), (URGENCE, 45, "axe_coupe"), (URGENCE, 60, "reseau_coupe"),
    (URGENCE, 90, "nouveau_signalement"), (RELEVEMENT, 30, "axe_coupe"), (RELEVEMENT, 45, "reseau_coupe"),
)


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(d: datetime | None) -> datetime | None:
    if d is None:
        return None
    return d if d.tzinfo is not None else d.replace(tzinfo=UTC)


def _sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn").lower()


def modules_du_type(type_code: str) -> dict[str, list[int]]:
    return {URGENCE: referentiel.modules_du_type(type_code, URGENCE),
            RELEVEMENT: referentiel.modules_du_type(type_code, RELEVEMENT)}


def nature_possible(nature: str, phase: str, modules: dict[str, list[int]]) -> bool:
    if nature not in NATURES or phase not in (URGENCE, RELEVEMENT):
        return False
    if phase == RELEVEMENT and nature not in NATURES_RELEVEMENT:
        return False
    return any(m in modules[phase] for m in MODULES_NATURE[nature])


def reseau_pour(phase: str, modules: dict[str, list[int]], indice: str = "") -> str | None:
    """Réseau d'un événement « réseau coupé » : celui que l'étape nomme, s'il est tenu par un module du type ;
    sinon le premier réseau tenu par un module du type."""
    texte = _sans_accents(indice)
    mots = {"electricite": ("electric", "courant"), "gaz": ("gaz",), "eau": ("eau", "potable"),
            "telecom": ("telecom", "telephon", "reseau mobile")}
    possibles = [r for r, (m, _, _) in RESEAUX.items() if m in modules[phase]]
    for r in possibles:
        if any(m in texte for m in mots[r]):
            return r
    return possibles[0] if possibles else None


def _minutes(horaire) -> int | None:
    if isinstance(horaire, int):
        return horaire
    m = re.search(r"(\d{1,2})\s*[:h]\s*(\d{2})", str(horaire or ""))
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.search(r"(\d+)\s*min", str(horaire or ""))
    return int(m.group(1)) if m else None


def _nature_de_l_etape(texte: str) -> str:
    t = _sans_accents(texte)
    if any(m in t for m in ("route", "axe", "pont", "voie", "chaussee")):
        return "axe_coupe"
    if any(m in t for m in ("electric", "gaz", "eau potable", "reseau", "telecom", "coupure", "courant")):
        return "reseau_coupe"
    if any(m in t for m in ("nouveau signalement", "second foyer", "autre foyer", "replique", "nouvel incident")):
        return "nouveau_signalement"
    return "aggravation"


def _phase_de_l_etape(texte: str) -> str:
    t = _sans_accents(texte)
    return RELEVEMENT if any(m in t for m in ("releve", "rehabilit", "retablis", "cloture", "retour")) else URGENCE


def convertir(data: dict, type_code: str) -> dict:
    """Le scénario du service d'IA, converti et filtré par le serveur : signalement de départ, événements de la liste
    fermée (au plus 12), modules du type seulement. Lit le format du patch (`signalement_depart`, `evenements`) s'il
    est là, sinon le format actuel (`deroule_minute`)."""
    modules = modules_du_type(type_code)
    autorises = set(modules[URGENCE]) | set(modules[RELEVEMENT])
    retires: set[int] = set()
    evenements: list[dict] = []
    ecartes = 0

    def module_ids(valeurs) -> list[int]:
        garde = []
        for v in valeurs or []:
            m = re.search(r"\d+", str(v))
            if not m:
                continue
            n = int(m.group())
            if n in autorises:
                garde.append(n)
            else:
                retires.add(n)
        return sorted(set(garde))

    depart = data.get("signalement_depart") if isinstance(data.get("signalement_depart"), dict) else {}
    etapes = data.get("evenements") if isinstance(data.get("evenements"), list) else None
    if etapes is None:
        deroule = [e for e in (data.get("deroule_minute") or []) if isinstance(e, dict)]
        if deroule:
            module_ids(deroule[0].get("modules_impliques"))
        etapes = []
        for e in deroule[1:]:
            texte = f"{e.get('evenement') or ''} {e.get('phase') or ''}"
            etapes.append({"nature": _nature_de_l_etape(str(e.get("evenement") or "")),
                           "phase": _phase_de_l_etape(texte), "minutes": _minutes(e.get("horaire")),
                           "indice": str(e.get("evenement") or ""), "modules": e.get("modules_impliques")})
    debut_releve = None
    for e in etapes:
        if not isinstance(e, dict):
            ecartes += 1
            continue
        nature, phase = str(e.get("nature") or ""), str(e.get("phase") or URGENCE)
        phase = RELEVEMENT if phase in ("rehabilitation", "relevement", "relèvement") else URGENCE
        minutes = _minutes(e.get("minutes"))
        module_ids(e.get("modules"))
        if minutes is None or not 0 <= minutes <= MINUTES_MAX or not nature_possible(nature, phase, modules):
            ecartes += 1
            continue
        if phase == RELEVEMENT:
            # Les heures du relèvement comptent à partir du passage en relèvement.
            debut_releve = minutes if debut_releve is None else debut_releve
            minutes = max(0, minutes - debut_releve) if "evenements" not in data else minutes
        evenement = {"nature": nature, "phase": phase, "minutes": minutes}
        if nature == "reseau_coupe":
            evenement["reseau"] = e.get("reseau") if e.get("reseau") in RESEAUX and \
                RESEAUX[e["reseau"]][0] in modules[phase] else reseau_pour(phase, modules, str(e.get("indice") or ""))
        if nature == "aggravation":
            evenement["motif"] = e.get("motif") if e.get("motif") in AGGRAVATIONS else "extension"
        evenements.append(evenement)
    evenements = sorted(evenements, key=lambda x: (x["phase"] != URGENCE, x["minutes"]))[:EVENEMENTS_MAX]
    personnes = depart.get("nombre_personnes")
    return {
        "signalement_depart": {
            "nombre_personnes": personnes if isinstance(personnes, int) and 0 <= personnes <= 1000 else 0,
        },
        "evenements": evenements,
        "modules_cibles": modules,
        "modules_retires": sorted(retires),
        "etapes_ecartees": ecartes,
    }


def scenario_par_regles(type_code: str) -> dict:
    modules = modules_du_type(type_code)
    evenements = []
    for phase, minutes, nature in SCENARIO_REGLES:
        if not nature_possible(nature, phase, modules):
            continue
        e = {"nature": nature, "phase": phase, "minutes": minutes}
        if nature == "reseau_coupe":
            e["reseau"] = reseau_pour(phase, modules)
        if nature == "aggravation":
            e["motif"] = "extension"
        evenements.append(e)
    return {"signalement_depart": {"nombre_personnes": 0}, "evenements": evenements, "modules_cibles": modules,
            "modules_retires": [], "etapes_ecartees": 0}


# ---------------------------------------------------------------------- service


class ScenarioService:
    def __init__(self, db: Session):
        self.db = db

    def _exercice(self, exercice_id: int, user: User) -> ExerciceProgramme:
        from app.modules.exercices.service import ExerciceService

        service = ExerciceService(self.db)
        exercice = service._du_territoire(exercice_id, user)
        service._exiger_pilote(exercice, user)
        return exercice

    def scenario_de(self, exercice: ExerciceProgramme):
        from app.modules.scenarios_exercice.models import ScenarioExercice

        if exercice.scenario_id is None:
            return None
        return self.db.get(ScenarioExercice, exercice.scenario_id)

    def injections(self, exercice: ExerciceProgramme) -> list[ExerciceInjection]:
        return list(self.db.scalars(select(ExerciceInjection).where(ExerciceInjection.exercice_id == exercice.id)
                                    .order_by(ExerciceInjection.ordre)))

    def lire(self, exercice_id: int, user: User):
        exercice = self._exercice(exercice_id, user)
        scenario = self.scenario_de(exercice)
        if scenario is None:
            raise NotFoundError("Aucun scénario pour cet exercice.")
        return exercice, scenario

    def _appeler_ia(self, exercice: ExerciceProgramme, modules: dict[str, list[int]], langue: str) -> dict | None:
        from app.core.config import get_settings

        url = f"{get_settings().ai_service_url.rstrip('/')}/scenarios/exercice"
        payload = {
            "type_risque": f"{exercice.type_code} - {exercice.type_ref.libelle}",
            "territoire": exercice.territoire.nom, "niveau": "wilaya" if exercice.territoire.type == "wilaya"
            else "commune", "duree_heures": 3, "modules_cibles": sorted(set(modules[URGENCE]) | set(modules[RELEVEMENT])),
            "langue": langue,
            # Champs du patch de l'équipe (ignorés par le service actuel) : type C1-C10, modules par phase.
            "type_code": exercice.type_code, "modules_par_phase": modules, "phases": [URGENCE, RELEVEMENT],
            "natures": list(NATURES),
        }
        try:
            with httpx.Client(timeout=300.0) as client:
                resp = client.post(url, json=payload)
            if resp.status_code >= 400:
                return None
            data = resp.json()
            return data if isinstance(data, dict) else None
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Service d'IA injoignable pour le scénario de l'exercice %s : %s", exercice.id, exc)
            return None

    def generer(self, exercice_id: int, user: User, langue: str = "fr"):
        """Le pilote fait générer le scénario de l'exercice (arrêté, ou lancé mais pas encore démarré)."""
        from app.modules.scenarios_exercice.models import ScenarioExercice

        exercice = self._exercice(exercice_id, user)
        if exercice.statut == "annule" or (exercice.statut == "prevu" and exercice.arrete_le is None):
            raise ConflictError("Le scénario se prépare pour un exercice arrêté par l'autorité.")
        if exercice.demarre_le is not None or not (exercice.statut == "prevu" or exercice.en_cours):
            raise ConflictError("L'exercice est déjà démarré ou terminé : son scénario ne change plus.")
        modules = modules_du_type(exercice.type_code)
        brut = self._appeler_ia(exercice, modules, langue)
        contenu = convertir(brut, exercice.type_code) if brut else scenario_par_regles(exercice.type_code)
        contenu["source"] = "ia" if brut else "regles"
        if brut:
            # Ce que l'IA a écrit reste lisible par le pilote seulement ; il n'est jamais envoyé aux joueurs.
            contenu["resume_ia"] = {k: brut.get(k) for k in ("titre", "objectif_pedagogique", "contexte_initial")
                                    if isinstance(brut.get(k), str)}
        with atomic(self.db):
            ancien = self.scenario_de(exercice)
            if ancien is not None and ancien.statut != "rejete":
                ancien.statut = "rejete"
                ancien.commentaire_validation = "Remplacé par un nouveau scénario."
            for i in self.injections(exercice):
                self.db.delete(i)
            scenario = ScenarioExercice(
                titre=f"[EXERCICE] {exercice.type_ref.libelle} — {exercice.territoire.nom}"[:220],
                type_risque=f"{exercice.type_code} - {exercice.type_ref.libelle}"[:120],
                territoire=exercice.territoire.nom[:120], niveau="wilaya" if exercice.territoire.type == "wilaya"
                else "commune", duree_heures=3, langue=langue if langue in ("fr", "ar") else "fr", est_exercice=True,
                statut="brouillon", contenu=contenu, sources=[], cree_par_id=user.id,
                exercice_id=exercice.id, type_code=exercice.type_code,
            )
            self.db.add(scenario)
            self.db.flush()
            exercice.scenario_id = scenario.id
            journaliser(self.db, user, "EXERCICE_SCENARIO_GENERE", "exercice", exercice.id, scenario=scenario.id,
                        source=contenu["source"], evenements=len(contenu["evenements"]),
                        modules_retires=contenu["modules_retires"], exercice=True, exercice_id=exercice.id)
        return exercice, scenario

    def valider(self, exercice_id: int, user: User, approuver: bool, commune_id: int | None = None):
        """Le pilote relit et valide (ou rejette) le scénario. Validé, ses événements deviennent des injections
        prévues ; la commune du signalement de départ est celle de l'exercice, ou une commune de sa wilaya."""
        exercice, scenario = self.lire(exercice_id, user)
        if exercice.demarre_le is not None:
            raise ConflictError("L'exercice est déjà démarré : son scénario ne change plus.")
        if scenario.statut != "brouillon":
            raise ConflictError("Ce scénario est déjà validé ou rejeté.")
        commune = self._commune(exercice, commune_id)
        with atomic(self.db):
            scenario.statut = "valide" if approuver else "rejete"
            scenario.valide_par_id, scenario.valide_le = user.id, _now()
            if approuver:
                contenu = dict(scenario.contenu or {})
                contenu["signalement_depart"] = {**(contenu.get("signalement_depart") or {}), "commune_id": commune.id}
                scenario.contenu = contenu
                for ordre, e in enumerate(contenu.get("evenements") or [], start=1):
                    self.db.add(ExerciceInjection(
                        exercice_id=exercice.id, scenario_id=scenario.id, ordre=ordre, phase=e["phase"],
                        nature=e["nature"], minutes=int(e["minutes"]), commune_id=commune.id,
                        parametres={k: v for k, v in e.items() if k in ("reseau", "motif")}, statut="prevue"))
            self.db.flush()
            journaliser(self.db, user, "EXERCICE_SCENARIO_VALIDE" if approuver else "EXERCICE_SCENARIO_REJETE",
                        "exercice", exercice.id, scenario=scenario.id, exercice=True, exercice_id=exercice.id)
        return exercice, scenario

    def _commune(self, exercice: ExerciceProgramme, commune_id: int | None):
        from app.modules.territoires.repository import TerritoireRepository

        repo = TerritoireRepository(self.db)
        territoire = exercice.territoire
        if territoire.type == "commune":
            if commune_id is not None and commune_id != territoire.id:
                raise BusinessRuleError("Choisissez une commune du territoire de l'exercice.")
            return territoire
        if commune_id is None:
            raise BusinessRuleError("Choisissez la commune du signalement de départ.")
        commune = repo.get(commune_id)
        if commune is None or commune.id not in repo.descendant_ids(territoire) or commune.type != "commune":
            raise BusinessRuleError("Choisissez une commune du territoire de l'exercice.")
        return commune

    def demarrer(self, exercice_id: int, user: User):
        """« Démarrer » : le pilote envoie le signalement de départ d'exercice par la route du lot 1 ; les événements
        prévus partent ensuite à l'heure (moteur d'injection). Refusé sans exercice lancé ni scénario validé."""
        from app.modules.exercices.service import ExerciceService
        from app.modules.signalements.schemas import SignalementIn

        exercice = self._exercice(exercice_id, user)
        if exercice.statut != "lance" or not exercice.en_cours:
            raise ConflictError("Lancez d'abord l'exercice : le scénario démarre un exercice en cours.")
        if exercice.demarre_le is not None:
            raise ConflictError("Le scénario de cet exercice est déjà démarré.")
        scenario = self.scenario_de(exercice)
        if scenario is None or scenario.statut != "valide":
            raise ConflictError("Validez d'abord le scénario de l'exercice.")
        depart = (scenario.contenu or {}).get("signalement_depart") or {}
        commune = self._commune(exercice, depart.get("commune_id"))
        data = SignalementIn(categorie=categorie_du_type(exercice.type_code),
                             description=phrase_signalement(exercice.type_ref.libelle, commune.nom, depart=True),
                             commune_id=commune.id, nombre_personnes=int(depart.get("nombre_personnes") or 0))
        with atomic(self.db):
            signalement = ExerciceService(self.db).creer_signalement(exercice.id, user, data)
            exercice.demarre_le = _now()
            journaliser(self.db, user, "EXERCICE_DEMARRE", "exercice", exercice.id, scenario=scenario.id,
                        signalement=signalement.id, exercice=True, exercice_id=exercice.id)
        self.db.refresh(exercice)
        return exercice, scenario


def categorie_du_type(type_code: str) -> str:
    """Première catégorie du signalement qui correspond au type (ex. C4 : incendie de forêt)."""
    from app.modules.signalements.referentiels import EVENEMENTS

    for code, (_, t) in EVENEMENTS.items():
        if t == type_code:
            return code
    raise BusinessRuleError("Aucune catégorie de signalement pour ce type.")


def phrase_signalement(libelle: str, commune: str, depart: bool = False) -> str:
    if depart:
        return f"Signalement de départ de l'exercice : {libelle.lower()} simulé sur {commune}."
    return f"Nouveau signalement de l'exercice : {libelle.lower()} simulé sur {commune}."


# ---------------------------------------------------------------------- moteur d'injection


def heure_prevue(injection: ExerciceInjection, exercice: ExerciceProgramme, passage_le: datetime | None) -> datetime | None:
    if exercice.demarre_le is None:
        return None
    if injection.phase == RELEVEMENT:
        return None if passage_le is None else passage_le + timedelta(minutes=injection.minutes)
    return _aware(exercice.demarre_le) + timedelta(minutes=injection.minutes)


def _passage_releve(db: Session, plan) -> datetime | None:
    from app.modules.journal.models import Journal

    if plan is None or plan.phase != RELEVEMENT:
        return None
    lignes = db.scalars(select(Journal).where(Journal.action == "PLAN_PHASE", Journal.objet_type == "plan",
                                              Journal.objet_id == plan.id).order_by(Journal.date))
    for j in lignes:
        if isinstance(j.details, dict) and j.details.get("vers") == RELEVEMENT:
            return _aware(j.date)
    return None


def _destinataires(db: Session, exercice: ExerciceProgramme, plan, modules: tuple[int, ...]) -> list[User]:
    """Comptes PCF et PCO des modules visés, seulement s'ils sont prévus pour le type (jamais un autre module), sur le
    territoire de l'exercice (et celui du plan d'exercice)."""
    from app.modules.organismes.models import Module
    from app.modules.plans.destinataires import roles_modules

    prevus = set(modules_du_type(exercice.type_code)[URGENCE]) | set(modules_du_type(exercice.type_code)[RELEVEMENT])
    if plan is not None and plan.modules_prevus:
        prevus = {int(m) for ms in plan.modules_prevus.values() for m in (ms or [])}
    vises = [m for m in modules if m in prevus]
    ids = set(db.scalars(select(Module.id).where(Module.numero.in_(vises or [0]))))
    territoires = {exercice.territoire_id} | ({plan.territoire_id} if plan is not None else set())
    return roles_modules(db, ids, territoires)


def _injecter(db: Session, injection: ExerciceInjection, exercice: ExerciceProgramme, plan) -> tuple[str | None, int | None]:
    from app.modules.exercices.service import ExerciceService
    from app.modules.signalements.schemas import SignalementIn
    from app.modules.territoires.repository import TerritoireRepository

    commune = TerritoireRepository(db).get(injection.commune_id) if injection.commune_id else exercice.territoire
    nom = commune.nom if commune is not None else exercice.territoire.nom
    p = injection.parametres or {}
    if injection.nature == "nouveau_signalement":
        pilote = exercice.lance_par
        data = SignalementIn(categorie=categorie_du_type(exercice.type_code),
                             description=phrase_signalement(exercice.type_ref.libelle, nom),
                             commune_id=commune.id if commune is not None else None)
        signalement = ExerciceService(db).creer_signalement(exercice.id, pilote, data)
        return "signalement", signalement.id
    if injection.nature == "aggravation":
        motif = AGGRAVATIONS.get(p.get("motif") or "extension", AGGRAVATIONS["extension"])[0]
        message = f"Aggravation simulée sur {nom} : {motif}."
    elif injection.nature == "axe_coupe":
        message = f"Axe routier coupé (simulé) sur {nom} : à vérifier sur place et à signaler."
    else:
        reseau = RESEAUX.get(p.get("reseau") or "", (0, "réseau", ""))
        message = f"Réseau {reseau[1]} coupé (simulé) sur {nom}."
    modules = MODULES_NATURE[injection.nature]
    if injection.nature == "reseau_coupe" and p.get("reseau") in RESEAUX:
        modules = (RESEAUX[p["reseau"]][0],)
    if injection.nature in ("axe_coupe", "reseau_coupe") and injection.phase == URGENCE:
        modules = (1, *modules)  # la Protection civile, qui intervient sur le terrain, est prévenue aussi
    destinataires = _destinataires(db, exercice, plan, modules)
    if not destinataires:
        raise BusinessRuleError("Aucun module du type à prévenir pour cet événement.")
    notifs = notifier(db, destinataires, Evenement.EXERCICE_INJECTION, message,
                      "plan" if plan is not None else None, plan.id if plan is not None else None, exercice=True)
    return "notification", notifs[0].id if notifs else None


def plan_de_l_exercice(db: Session, exercice: ExerciceProgramme):
    """Le plan d'exercice né du circuit (celui que le programme garde), sinon le premier plan de l'exercice."""
    from app.modules.exercices.service import plans_de_l_exercice
    from app.modules.plans.models import Plan

    if exercice.plan_id is not None:
        return db.get(Plan, exercice.plan_id)
    plans = plans_de_l_exercice(db, exercice)
    return plans[0] if plans else None


def injecter_dues(db: Session, maintenant: datetime | None = None) -> list[ExerciceInjection]:
    """Tâche de fond : crée les événements prévus dont l'heure est venue. Un exercice terminé ou dont le jeu est fini
    annule ce qui reste ; un vrai plan du même type sur le territoire aussi (le réel passe d'abord)."""
    from app.modules.exercices.service import jeu_fini
    from app.modules.plans.repository import PlanRepository

    maintenant = maintenant or _now()
    faites: list[ExerciceInjection] = []
    prevues = list(db.scalars(select(ExerciceInjection).where(ExerciceInjection.statut == "prevue")
                              .order_by(ExerciceInjection.exercice_id, ExerciceInjection.ordre)))
    for injection in prevues:
        exercice = db.get(ExerciceProgramme, injection.exercice_id)
        if exercice is None or exercice.demarre_le is None:
            continue
        plan = plan_de_l_exercice(db, exercice)
        if not exercice.en_cours or jeu_fini(db, exercice):
            with atomic(db):
                injection.statut, injection.raison = "annulee", "Exercice terminé."
            continue
        heure = heure_prevue(injection, exercice, _passage_releve(db, plan))
        if heure is None or heure > maintenant:
            continue
        if PlanRepository(db).actif_du_type(exercice.territoire_id, exercice.type_code, exercice=False) is not None:
            with atomic(db):
                injection.statut, injection.raison = "annulee", "Un plan réel de ce type est en cours : le réel passe d'abord."
            continue
        try:
            with atomic(db):
                objet_type, objet_id = _injecter(db, injection, exercice, plan)
                injection.statut, injection.injectee_le = "injectee", maintenant
                injection.objet_type, injection.objet_id = objet_type, objet_id
                journaliser(db, exercice.lance_par, "EXERCICE_INJECTION", "exercice", exercice.id,
                            injection=injection.id, nature=injection.nature, phase=injection.phase,
                            objet_cree=objet_type, objet_cree_id=objet_id, exercice=True, exercice_id=exercice.id)
            faites.append(injection)
        except DomainError as exc:
            with atomic(db):
                injection.statut, injection.raison = "echec", str(exc)[:300]
    return faites
