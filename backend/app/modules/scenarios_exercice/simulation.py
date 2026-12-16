"""Service de simulation d'entraînement des utilisateurs (IA4 — suite de IA1, lié à L6 EQ02-455).

Garanties strictes :
- Seul un scénario validé par un humain (`statut == "valide"`) peut être lancé.
- Si un plan est associé, il doit obligatoirement être marqué `exercice == True`.
- L'IA injecte les événements du scénario aux bonnes heures (selon l'horloge de simulation)
  ou pas-à-pas en mode démonstration.
- Aucune notification réelle n'est JAMAIS envoyée (`notifications_reelles_envoyees = 0`).
- À la fin, l'IA évalue les réponses (délais, modules oubliés, ce qui a manqué) et cite ses sources.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.config import get_settings
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.plans.models import Plan
from app.modules.scenarios_exercice.models import (
    EvenementSimulation,
    ReponseSimulation,
    ScenarioExercice,
    SimulationExercice,
)
from app.modules.scenarios_exercice.service import peut_gerer_scenario, verifier_role_exercice
from app.modules.territoires.scope import territoires_concernes, territoires_couverts

log = logging.getLogger("cadm.scenarios_exercice.simulation")

MENTION_EXERCICE = "EXERCICE — SIMULATION D'ENTRAÎNEMENT UNIQUEMENT (AUCUNE NOTIFICATION RÉELLE)"
VITESSES_VALIDES = {"demo", "accelere", "temps_reel"}


def _now() -> datetime:
    return datetime.now(UTC)


def _parser_delai_minutes(horaire: str, index: int) -> int:
    """Parse 'T+01:30' -> 90 minutes, 'T+00:20' -> 20 minutes ; repli index * 30 min."""
    m = re.search(r"T\s*\+\s*(\d{1,2})\s*[:hH]\s*(\d{2})", horaire or "")
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m2 = re.search(r"(\d+)\s*min", (horaire or "").lower())
    if m2:
        return int(m2.group(1))
    return index * 30


def _extraire_code_module(libelle: str) -> str:
    m = re.search(r"M\s*(\d{1,2})", (libelle or "").upper())
    if m:
        return f"M{int(m.group(1))}"
    return (libelle or "").strip().upper()


def _evaluer_local_fallback(payload: dict) -> dict:
    """Évaluation déterministe locale identique à ai-service /scenarios/evaluer-simulation (repli garanti)."""
    sources = list(dict.fromkeys([s.strip() for s in payload.get("sources") or [] if s and s.strip()]))
    if not sources:
        sources = ["Décret exécutif n° 19-59 (art. 47)", "Loi n° 24-04 (prévention et gestion des risques)"]

    seuil = float(payload.get("seuil_delai_minutes") or 15.0)
    evenements = payload.get("evenements") or []
    tous_delais: list[float] = []
    modules_attendus_map: dict[str, str] = {}
    modules_repondus_global: set[str] = set()
    etapes_manquees: list[str] = []
    etapes_en_retard: list[str] = []
    details_etapes: list[dict] = []
    etapes_repondues = 0

    for ev in evenements:
        attendus_codes: list[str] = []
        for mod in ev.get("modules_attendus") or []:
            code = _extraire_code_module(mod)
            if code:
                attendus_codes.append(code)
                modules_attendus_map.setdefault(code, mod.strip())

        repondus_codes: set[str] = set()
        delais_ev: list[float] = []
        reponses = ev.get("reponses") or []
        for rep in reponses:
            code_rep = _extraire_code_module(rep.get("module_code", ""))
            if code_rep:
                repondus_codes.add(code_rep)
                modules_repondus_global.add(code_rep)
            d = float(rep.get("delai_minutes") or 0.0)
            delais_ev.append(round(d, 1))
            tous_delais.append(d)

        manquants_ev = [modules_attendus_map.get(c, c) for c in dict.fromkeys(attendus_codes) if c not in repondus_codes]
        delai_ev = round(sum(delais_ev) / len(delais_ev), 1) if delais_ev else None

        if not reponses:
            etapes_manquees.append(f"{ev.get('horaire')} — {ev.get('phase')} ({str(ev.get('evenement', ''))[:70]})")
            appreciation = "Aucune réponse enregistrée."
        else:
            etapes_repondues += 1
            if delai_ev is not None and delai_ev > seuil:
                etapes_en_retard.append(f"{ev.get('horaire')} ({ev.get('phase')}) : délai moyen de {delai_ev} min")
                appreciation = f"Réponse tardive ({delai_ev} min > {int(seuil)} min)."
            elif manquants_ev:
                appreciation = f"Réponse partielle : module(s) manquant(s) ({', '.join(manquants_ev)})."
            else:
                appreciation = f"Étape bien exécutée ({delai_ev if delai_ev is not None else 0} min)."

        details_etapes.append(
            {
                "horaire": ev.get("horaire", ""),
                "phase": ev.get("phase", ""),
                "nb_reponses": len(reponses),
                "delai_moyen_minutes": delai_ev,
                "modules_repondus": sorted(repondus_codes),
                "modules_manquants": manquants_ev,
                "appreciation": appreciation,
            }
        )

    nb_etapes = max(len(evenements), 1)
    nb_mod = len(modules_attendus_map)
    modules_oublies = [lib for code, lib in sorted(modules_attendus_map.items()) if code not in modules_repondus_global]
    taux_modules = (
        round(((nb_mod - len(modules_oublies)) / nb_mod) * 100.0, 1)
        if nb_mod > 0
        else (100.0 if etapes_repondues > 0 else 0.0)
    )
    delai_moyen = round(sum(tous_delais) / len(tous_delais), 1) if tous_delais else None

    score_modules = 8.0 * (taux_modules / 100.0)
    score_etapes = 6.0 * (etapes_repondues / nb_etapes)
    if delai_moyen is None:
        score_delais = 0.0
    elif delai_moyen <= seuil:
        score_delais = 6.0
    elif delai_moyen <= seuil * 2:
        score_delais = 3.5
    else:
        score_delais = 1.5
    note = round(min(20.0, max(0.0, score_modules + score_etapes + score_delais)), 1)

    if note >= 16:
        appreciation_globale = "Excellent — dispositif ORSEC réactif et complet"
    elif note >= 12:
        appreciation_globale = "Satisfaisant — quelques ajustements de coordination à prévoir"
    elif note >= 8:
        appreciation_globale = "Partiel — des modules ou délais critiques doivent être renforcés"
    else:
        appreciation_globale = "Insuffisant — exercice à reprogrammer après débriefing des modules"

    points_forts: list[str] = []
    ce_qui_a_manque: list[str] = []
    recommandations: list[str] = []

    if etapes_repondues == len(evenements) and len(evenements) > 0:
        points_forts.append(f"Toutes les étapes du scénario ({etapes_repondues}/{len(evenements)}) ont reçu une réponse.")
    elif etapes_repondues > 0:
        points_forts.append(f"{etapes_repondues}/{len(evenements)} étapes traitées par les participants.")
    if delai_moyen is not None and delai_moyen <= seuil:
        points_forts.append(f"Bonne réactivité opérationnelle : délai moyen de {delai_moyen} min (cible ≤ {int(seuil)} min).")
    if not modules_oublies and nb_mod > 0:
        points_forts.append("Tous les modules ORSEC attendus dans le scénario ont participé.")
    if not points_forts:
        points_forts.append("L'exercice a permis de tester le déroulement en mode [EXERCICE] sans aucune alerte réelle.")

    if modules_oublies:
        ce_qui_a_manque.append(f"Module(s) oublié(s) sans aucune réponse : {', '.join(modules_oublies)}.")
        recommandations.append(
            f"Convoquer les responsables des modules absents ({', '.join(modules_oublies)}) lors du RETEX et vérifier leurs astreintes."
        )
    if etapes_manquees:
        ce_qui_a_manque.append(f"{len(etapes_manquees)} étape(s) sans réponse : {'; '.join(etapes_manquees[:3])}.")
        recommandations.append("Clarifier la chaîne de remontée entre le PCO terrain et le PCF sur chaque changement de phase.")
    if etapes_en_retard:
        ce_qui_a_manque.append(f"Délai dépassé (> {int(seuil)} min) sur : {'; '.join(etapes_en_retard[:3])}.")
        recommandations.append("Réduire le délai de prise en compte des alertes lors de la mobilisation initiale.")
    if not ce_qui_a_manque:
        ce_qui_a_manque.append("Aucun oubli majeur détecté sur les étapes ni sur les modules attendus.")
    if not recommandations:
        recommandations.append("Planifier le prochain exercice semestriel (art. 47 du décret n° 19-59) sur un autre type de risque.")

    synthese = (
        f"[EXERCICE] Bilan de la simulation « {payload.get('titre_scenario')} » ({payload.get('type_risque')}, "
        f"{payload.get('territoire')}) : note {note}/20 ({appreciation_globale.lower()}). "
        f"{etapes_repondues}/{len(evenements)} étape(s) traitée(s), participation des modules : {taux_modules} %"
        + (f", délai moyen : {delai_moyen} min." if delai_moyen is not None else ".")
        + " Aucune notification réelle n'a été envoyée."
    )

    return {
        "est_exercice": True,
        "mention_exercice": MENTION_EXERCICE,
        "notifications_reelles_envoyees": 0,
        "note_sur_20": note,
        "appreciation_globale": appreciation_globale,
        "delai_moyen_minutes": delai_moyen,
        "taux_participation_modules_pct": taux_modules,
        "modules_oublies": modules_oublies,
        "etapes_manquees": etapes_manquees,
        "points_forts": points_forts,
        "ce_qui_a_manque": ce_qui_a_manque,
        "recommandations": recommandations,
        "synthese": synthese,
        "details_etapes": details_etapes,
        "sources": sources,
    }


def _appeler_evaluation_ia(payload: dict) -> dict:
    settings = get_settings()
    url = f"{settings.ai_service_url.rstrip('/')}/scenarios/evaluer-simulation"
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                data["est_exercice"] = True
                data["notifications_reelles_envoyees"] = 0
                return data
            log.warning("ai-service /scenarios/evaluer-simulation HTTP %s — repli local activé.", resp.status_code)
    except Exception as exc:
        log.warning("ai-service indisponible (%s) — repli local activé pour IA4.", exc)
    return _evaluer_local_fallback(payload)


class SimulationExerciceService:
    """Gestion complète des sessions de simulation d'entraînement IA4 (zéro notification réelle)."""

    def __init__(self, db: Session):
        self.db = db

    def _simulation(self, user: User, simulation_id: int, piloter: bool = False) -> SimulationExercice:
        """Simulation lisible par ce compte (404 sinon) : scénario de son territoire ou d'un niveau supérieur.
        `piloter` (injecter, clôturer) : seulement son territoire, ou une commune de sa wilaya."""
        verifier_role_exercice(user)
        sim = self.db.get(SimulationExercice, simulation_id)
        if sim is None or not peut_gerer_scenario(user, sim.scenario, territoires_concernes(self.db, user)):
            raise NotFoundError("Simulation d'exercice introuvable.")
        if piloter and not peut_gerer_scenario(user, sim.scenario, territoires_couverts(self.db, user)):
            raise PermissionDeniedError("Cette simulation est pilotée par le niveau supérieur : vous pouvez seulement y répondre.")
        return sim

    def _synchroniser_horloge(self, sim: SimulationExercice) -> bool:
        """Injecte automatiquement les événements arrivés à leur heure prévue (`heure_prevue <= now`).
        Aucune notification réelle n'est envoyée."""
        if sim.statut != "en_cours":
            return False
        maintenant = _now()
        modifie = False
        for ev in sim.evenements:
            if ev.statut == "programme":
                hp = ev.heure_prevue
                if hp.tzinfo is None:
                    hp = hp.replace(tzinfo=UTC)
                if hp <= maintenant:
                    ev.statut = "envoye"
                    ev.envoye_le = maintenant
                    modifie = True
        if modifie:
            self.db.flush()
            self.db.commit()
            self.db.refresh(sim)
        return modifie

    def lancer(
        self,
        user: User,
        scenario_id: int,
        plan_id: int | None = None,
        vitesse: str = "accelere",
    ) -> SimulationExercice:
        """Lance une simulation d'exercice sur un scénario validé (jamais de notification réelle)."""
        verifier_role_exercice(user)
        if vitesse not in VITESSES_VALIDES:
            raise BusinessRuleError("Vitesse invalide : choisissez 'demo', 'accelere' ou 'temps_reel'.")

        scenario = self.db.get(ScenarioExercice, scenario_id)
        if scenario is None or not peut_gerer_scenario(user, scenario, territoires_couverts(self.db, user)):
            raise NotFoundError("Scénario d'exercice introuvable.")
        if scenario.statut != "valide":
            raise ConflictError(
                "Ce scénario doit être validé par un humain avant de pouvoir être lancé en simulation d'exercice."
            )

        if plan_id is not None:
            plan = self.db.get(Plan, plan_id)
            if plan is None or plan.territoire_id not in territoires_concernes(self.db, user):
                raise NotFoundError("Plan d'exercice introuvable.")
            if not plan.exercice:
                raise BusinessRuleError(
                    "Sécurité EXERCICE : une simulation d'entraînement ne peut être rattachée qu'à un plan marqué « EXERCICE »."
                )

        deroule = list((scenario.contenu or {}).get("deroule_minute") or [])
        if not deroule:
            raise BusinessRuleError("Ce scénario ne contient aucune étape minutée à simuler.")

        maintenant = _now()
        with atomic(self.db):
            sim = SimulationExercice(
                scenario_id=scenario.id,
                plan_id=plan_id,
                est_exercice=True,
                statut="en_cours",
                vitesse=vitesse,
                notifications_reelles_envoyees=0,
                lancee_par_id=user.id,
                lancee_le=maintenant,
            )
            self.db.add(sim)
            self.db.flush()

            for idx, etape in enumerate(deroule):
                horaire = str(etape.get("horaire") or f"T+00:{idx * 30:02d}")
                delai_min = _parser_delai_minutes(horaire, idx)
                if vitesse == "temps_reel":
                    heure_prevue = maintenant + timedelta(minutes=delai_min)
                elif vitesse == "accelere":
                    # 1 seconde réelle = 1 minute simulée (ex. T+00:30 -> 30 s)
                    heure_prevue = maintenant + timedelta(seconds=delai_min)
                else:
                    # Mode démo : seule la 1re étape part immédiatement ; les suivantes sur clic ou 15 min max
                    heure_prevue = maintenant if idx == 0 else maintenant + timedelta(minutes=15 * idx)

                ev = EvenementSimulation(
                    simulation_id=sim.id,
                    ordre=idx,
                    horaire=horaire,
                    delai_minutes=delai_min,
                    phase=str(etape.get("phase") or f"Étape {idx + 1}"),
                    evenement=str(etape.get("evenement") or ""),
                    modules_attendus=list(etape.get("modules_impliques") or []),
                    actions_a_jouer=list(etape.get("actions_a_jouer") or []),
                    resultat_attendu=str(etape.get("resultat_attendu") or ""),
                    heure_prevue=heure_prevue,
                    statut="envoye" if idx == 0 else "programme",
                    envoye_le=maintenant if idx == 0 else None,
                )
                self.db.add(ev)

            self.db.flush()
            journaliser(
                self.db,
                user,
                "SIMULATION_EXERCICE_LANCEE",
                "simulation_exercice",
                sim.id,
                scenario_id=scenario.id,
                plan_id=plan_id,
                vitesse=vitesse,
                est_exercice=True,
                notifications_reelles=0,
            )
        self.db.refresh(sim)
        return sim

    def lister(self, user: User) -> list[SimulationExercice]:
        verifier_role_exercice(user)
        createurs = select(User.id).where(
            (User.id == user.id) | User.territoire_id.in_(territoires_concernes(self.db, user))
        )
        sims = list(
            self.db.scalars(
                select(SimulationExercice)
                .join(ScenarioExercice, SimulationExercice.scenario_id == ScenarioExercice.id)
                .where(ScenarioExercice.cree_par_id.in_(createurs))
                .order_by(SimulationExercice.id.desc())
                .limit(50)
            )
        )
        for s in sims:
            self._synchroniser_horloge(s)
        return sims

    def detail(self, user: User, simulation_id: int) -> SimulationExercice:
        sim = self._simulation(user, simulation_id)
        self._synchroniser_horloge(sim)
        return sim

    def injecter_suivant(self, user: User, simulation_id: int) -> SimulationExercice:
        """Injecte immédiatement le prochain événement programmé du scénario (sans notification réelle)."""
        sim = self._simulation(user, simulation_id, piloter=True)
        if sim.statut != "en_cours":
            raise ConflictError("Cette simulation d'exercice est déjà terminée.")

        suivant = next((ev for ev in sim.evenements if ev.statut == "programme"), None)
        if suivant is None:
            raise ConflictError("Tous les événements du scénario ont déjà été injectés.")

        with atomic(self.db):
            suivant.statut = "envoye"
            suivant.envoye_le = _now()
            self.db.flush()
        self.db.refresh(sim)
        return sim

    def repondre(
        self,
        user: User,
        simulation_id: int,
        evenement_id: int,
        module_code: str,
        action_realisee: str,
    ) -> SimulationExercice:
        """Enregistre la réponse opérationnelle d'un utilisateur à un événement d'exercice injecté."""
        sim = self._simulation(user, simulation_id)
        if sim.statut != "en_cours":
            raise ConflictError("Cette simulation d'exercice est terminée : les réponses sont closes.")

        self._synchroniser_horloge(sim)
        ev = next((e for e in sim.evenements if e.id == evenement_id), None)
        if ev is None:
            raise NotFoundError("Événement de simulation introuvable.")
        if ev.statut != "envoye":
            raise ConflictError("Cet événement n'a pas encore été injecté dans la simulation.")

        texte = (action_realisee or "").strip()
        if len(texte) < 3:
            raise BusinessRuleError("Décrivez brièvement l'action réalisée (3 caractères minimum).")

        mod = (module_code or "").strip()
        if user.role_code in (RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE):
            # Le PCO et le PCF répondent pour leur module, jamais au nom d'un autre.
            if user.module is None or (mod and _extraire_code_module(mod) != f"M{user.module.numero}"):
                raise PermissionDeniedError("Vous répondez seulement pour votre module.")
            mod = f"M{user.module.numero} - {user.module.nom}"
        if not mod:
            mod = "PCF / Coordination"

        maintenant = _now()
        envoye_le = ev.envoye_le or sim.lancee_le
        if envoye_le.tzinfo is None:
            envoye_le = envoye_le.replace(tzinfo=UTC)
        delai_min = round(max(0.0, (maintenant - envoye_le).total_seconds() / 60.0), 1)

        with atomic(self.db):
            rep = ReponseSimulation(
                evenement_id=ev.id,
                auteur_id=user.id,
                module_code=mod[:60],
                action_realisee=texte,
                repondu_le=maintenant,
                delai_reponse_minutes=delai_min,
            )
            self.db.add(rep)
            self.db.flush()
        self.db.expire(ev, ["reponses"])
        self.db.refresh(sim)
        return sim

    def cloturer_et_evaluer(self, user: User, simulation_id: int) -> SimulationExercice:
        """Clôture la simulation et fait noter les réponses (délais, modules oubliés, manques) par l'IA."""
        sim = self._simulation(user, simulation_id, piloter=True)
        if sim.statut == "terminee" and sim.bilan_ia:
            return sim

        payload = {
            "titre_scenario": sim.scenario.titre,
            "type_risque": sim.scenario.type_risque,
            "territoire": sim.scenario.territoire,
            "sources": list(sim.scenario.sources or []),
            "seuil_delai_minutes": 15.0,
            "evenements": [
                {
                    "horaire": ev.horaire,
                    "phase": ev.phase,
                    "evenement": ev.evenement,
                    "modules_attendus": list(ev.modules_attendus or []),
                    "resultat_attendu": ev.resultat_attendu or "",
                    "statut": ev.statut,
                    "reponses": [
                        {
                            "module_code": r.module_code,
                            "auteur": r.auteur.nom_complet if r.auteur else "",
                            "action_realisee": r.action_realisee,
                            "delai_minutes": float(r.delai_reponse_minutes or 0.0),
                        }
                        for r in ev.reponses
                    ],
                }
                for ev in sim.evenements
            ],
        }
        bilan = _appeler_evaluation_ia(payload)

        with atomic(self.db):
            sim.statut = "terminee"
            sim.cloturee_par_id = user.id
            sim.cloturee_le = _now()
            sim.bilan_ia = bilan
            sim.notifications_reelles_envoyees = 0
            self.db.flush()
            journaliser(
                self.db,
                user,
                "SIMULATION_EXERCICE_CLOTUREE",
                "simulation_exercice",
                sim.id,
                note_sur_20=bilan.get("note_sur_20"),
                modules_oublies=bilan.get("modules_oublies", []),
                est_exercice=True,
                notifications_reelles=0,
            )
        self.db.refresh(sim)
        return sim
