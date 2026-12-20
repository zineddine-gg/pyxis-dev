"""Génération de scénarios d'exercice ORSEC minutés par module via RAG local (IA1 / art. 47 décret 19-59)."""

import json
import logging
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.llm.client import LLMError, generate
from app.rag.store import search

log = logging.getLogger("cadm.exercices")
router = APIRouter(prefix="/scenarios", tags=["scenarios-exercice"])

MENTION_EXERCICE_FR = "EXERCICE — SIMULATION UNIQUEMENT (AUCUNE ALERTE RÉELLE)"
MENTION_EXERCICE_AR = "تمرين محاكاة فقط — لا يُطلق أي إنذار حقيقي (EXERCICE)"


class DemandeScenarioExercice(BaseModel):
    type_risque: str = Field(min_length=2, max_length=120, description="Ex: C2 - Inondation, C1 - Séisme, C3 - Feu de forêt")
    territoire: str = Field(min_length=2, max_length=120, description="Commune ou Wilaya ciblée")
    niveau: Literal["commune", "wilaya"] = "commune"
    duree_heures: int = Field(default=3, ge=1, le=24)
    modules_cibles: list[int] | None = Field(default=None, description="Numéros des modules ORSEC (1 à 13)")
    langue: Literal["fr", "ar"] = "fr"
    k: int = Field(default=6, ge=2, le=10)
    # Suite 9, tâche 68 (exercice programmé) : envoyés par le serveur CADM, facultatifs pour IA1 et IA4.
    type_code: str | None = Field(default=None, max_length=8)
    modules_par_phase: dict[str, list[int]] | None = None
    phases: list[str] | None = None
    natures: list[str] | None = None


# Suite 9, tâche 68 : liste fermée des événements d'un exercice et modules qu'ils touchent.
NATURES_CONNUES = ("nouveau_signalement", "aggravation", "axe_coupe", "reseau_coupe")
MOTIFS_AGGRAVATION = ("extension", "victimes", "acces")
RESEAUX = {"electricite": 6, "gaz": 6, "eau": 9, "telecom": 11}
EVENEMENTS_MAX = 12


class EvenementLLM(BaseModel):
    nature: str
    phase: Literal["urgence", "rehabilitation"]
    minutes: int
    motif: str | None = None
    reseau: str | None = None


class SignalementDepartLLM(BaseModel):
    nombre_personnes: int


class EtapeDeroule(BaseModel):
    horaire: str = Field(description="Horodatage relatif ex: T+00:00, T+00:30, T+01:30, T+02:30")
    phase: str = Field(description="Urgence ou Relèvement")
    evenement: str = Field(description="Événement fictif concret injecté dans l'exercice")
    modules_impliques: list[str] = Field(description="Liste non vide des modules ORSEC impliqués")
    actions_a_jouer: list[str] = Field(description="Liste de 2 actions opérationnelles concrètes à jouer par les modules")
    resultat_attendu: str = Field(description="Critère concret et mesurable de réussite de cette étape (obligatoire, non vide)")


class ScenarioExerciceLLM(BaseModel):
    titre: str
    objectif_pedagogique: str
    contexte_initial: str
    deroule_minute: list[EtapeDeroule]
    resultats_attendus_globaux: list[str]


class ScenarioExerciceLLMExercice(ScenarioExerciceLLM):
    """Format demandé quand le serveur envoie `natures` (exercice programmé, tâche 68)."""

    signalement_depart: SignalementDepartLLM
    evenements: list[EvenementLLM]


class ScenarioExerciceOut(ScenarioExerciceLLM):
    signalement_depart: dict | None = None
    evenements: list[dict] | None = None
    mention_exercice: str
    est_exercice: bool = True
    type_risque: str
    territoire: str
    niveau: Literal["commune", "wilaya"]
    duree_heures: int
    langue: Literal["fr", "ar"]
    sources: list[str] = Field(default_factory=list)


_SYSTEM_EXERCICE = (
    "Tu es un expert en planification d'exercices de simulation ORSEC (Algérie — décret exécutif n° 19-59, art. 47, "
    "et loi n° 24-04 relative aux règles de prévention, d'intervention et de réduction des risques de catastrophes). "
    "Tu conçois un SCÉNARIO D'EXERCICE (simulation pédagogique, jamais d'alerte réelle) en t'appuyant sur les extraits "
    "fournis du plan ORSEC et des textes officiels.\n"
    "Règles impératives :\n"
    "1. Le titre commence par « [EXERCICE] ».\n"
    "2. Propose un déroulé minuté réaliste de 4 à 5 étapes (T+00:00, T+00:20, T+00:45, T+01:30, T+02:30...) "
    "adapté à la durée demandée et au territoire.\n"
    "3. Chaque étape précise clairement les modules ORSEC impliqués, écrits « M<numéro> - <nom> » et pris "
    "UNIQUEMENT dans la liste des modules reçue, les actions concrètes à jouer et le résultat attendu. "
    "La phase de chaque étape est « Urgence » ou « Relèvement » (il n'y a que ces deux phases).\n"
    "4. Reste fidèle aux procédures ORSEC et aux extraits fournis. Ne génère aucun contenu hors sujet.\n"
    "5. Renvoie uniquement un objet JSON valide conforme au schéma demandé."
)


def _clean_source(name: str) -> str:
    return re.sub(r"\s*§\d+$", "", name or "").strip()


def _lang_directive(langue: str) -> str:
    if langue == "ar":
        return "أجب بالكامل باللغة العربية الفصحى الواضحة مع إبقاء وسم [EXERCICE] في العنوان."
    return "Rédige entièrement en français clair, structuré et professionnel."


def _numero_module(libelle: str) -> int | None:
    m = re.search(r"M\s*(\d{1,2})", (libelle or "").upper())
    return int(m.group(1)) if m else None


def _modules_permis(demande: DemandeScenarioExercice) -> set[int]:
    permis = set(demande.modules_cibles or [])
    for liste in (demande.modules_par_phase or {}).values():
        permis |= set(liste)
    return {m for m in permis if 1 <= m <= 13}


def _modules_de_phase(demande: DemandeScenarioExercice, phase: str) -> set[int]:
    par_phase = demande.modules_par_phase or {}
    if phase in par_phase:
        return set(par_phase[phase])
    return _modules_permis(demande)


def _consignes_evenements(demande: DemandeScenarioExercice) -> str:
    natures = [n for n in (demande.natures or []) if n in NATURES_CONNUES]
    par_phase = demande.modules_par_phase or {}
    return (
        "\n\nExercice programmé : ajoute aussi « signalement_depart » (nombre_personnes, 0 à 1000) et « evenements » "
        "(4 à 8 événements). Pour chaque événement :\n"
        f"- nature : une de {', '.join(natures)} ;\n"
        "- phase : « urgence » ou « rehabilitation » ; en rehabilitation, seulement axe_coupe ou reseau_coupe ;\n"
        "- minutes : en urgence, minutes après le démarrage ; en rehabilitation, minutes après le passage en relèvement ;\n"
        "- motif (seulement pour aggravation) : extension, victimes ou acces ;\n"
        "- reseau (seulement pour reseau_coupe) : electricite, gaz, eau ou telecom.\n"
        f"Modules de l'urgence : {', '.join(f'M{m}' for m in par_phase.get('urgence', [])) or '?'} ; "
        f"modules du relèvement : {', '.join(f'M{m}' for m in par_phase.get('rehabilitation', [])) or '?'}. "
        "Un réseau coupé n'est possible que si son module est prévu dans la phase (électricité ou gaz : M6 ; eau : M9 ; "
        "télécommunications : M11). Un axe coupé demande M2 ou M8. Aucun autre texte dans ces deux clés."
    )


def _depart(brut) -> dict:
    n = brut.get("nombre_personnes") if isinstance(brut, dict) else None
    n = n if isinstance(n, int) and not isinstance(n, bool) else 0
    return {"nombre_personnes": max(0, min(1000, n))}


def _evenements(bruts, demande: DemandeScenarioExercice) -> list[dict]:
    """Tâche 68 : garde seulement les événements de la liste fermée qui touchent un module prévu pour leur phase."""
    natures = {n for n in (demande.natures or []) if n in NATURES_CONNUES}
    gardes: list[dict] = []
    for e in bruts if isinstance(bruts, list) else []:
        if not isinstance(e, dict):
            continue
        nature, phase, minutes = e.get("nature"), e.get("phase"), e.get("minutes")
        if nature not in natures or phase not in ("urgence", "rehabilitation"):
            continue
        if not isinstance(minutes, int) or isinstance(minutes, bool) or not 0 <= minutes <= 1440:
            continue
        modules = _modules_de_phase(demande, phase)
        evenement = {"nature": nature, "phase": phase, "minutes": minutes}
        if phase == "rehabilitation" and nature not in ("axe_coupe", "reseau_coupe"):
            continue
        if nature in ("aggravation", "nouveau_signalement") and 1 not in modules:
            continue
        if nature == "aggravation":
            evenement["motif"] = e.get("motif") if e.get("motif") in MOTIFS_AGGRAVATION else "extension"
        if nature == "axe_coupe" and not modules & {2, 8}:
            continue
        if nature == "reseau_coupe":
            reseau = e.get("reseau")
            if reseau not in RESEAUX or RESEAUX[reseau] not in modules:
                continue
            evenement["reseau"] = reseau
        gardes.append(evenement)
    gardes.sort(key=lambda x: (x["phase"] != "urgence", x["minutes"]))
    return gardes[:EVENEMENTS_MAX]


@router.post("/exercice", response_model=ScenarioExerciceOut)
def generer_scenario_exercice(
    demande: DemandeScenarioExercice,
    db: Session = Depends(get_db),
) -> ScenarioExerciceOut:
    """Génère un scénario d'exercice ORSEC minuté avec sources officielles (sans validation auto)."""
    query = (
        f"exercice simulation ORSEC décret 19-59 loi 24-04 {demande.type_risque} "
        f"{demande.territoire} {demande.niveau} modules intervention"
    )
    chunks = search(db, query, k=demande.k, owner_role="system")
    sources = sorted({_clean_source(c["source"]) for c in chunks if _clean_source(c.get("source", ""))})
    if not sources:
        sources = ["Décret exécutif n° 19-59 (art. 47)", "Loi n° 24-04 (prévention et gestion des risques)"]

    contexte_docs = "\n\n".join(
        f"[{_clean_source(c['source'])}] {c['content'][:280]}" for c in chunks[:3]
    ) or "Référentiel réglementaire : Décret exécutif n° 19-59 (art. 47) et Loi n° 24-04."

    modules_permis = _modules_permis(demande)
    modules_txt = (
        f"Modules prévus pour ce type (et SEULEMENT eux) : {', '.join(f'M{m}' for m in sorted(modules_permis))}."
        if modules_permis
        else "Modules ORSEC : M1 Secours, M2 Sécurité, M3 Santé, M4 Communication, M7 Hébergement, M8 Travaux publics."
    )
    mode_exercice = bool(demande.natures)

    autorite = "le Président de l'APC (Maire)" if demande.niveau == "commune" else "le Wali"
    prompt = (
        f"Risque : {demande.type_risque} | Territoire : {demande.territoire} (niveau : {demande.niveau}) | Durée : {demande.duree_heures} h\n"
        f"Autorité compétente pour ce niveau : {autorite} (ne confonds pas commune et wilaya).\n"
        f"{modules_txt}\n"
        f"Extraits ORSEC :\n{contexte_docs}\n\n"
        f"{_lang_directive(demande.langue)}\n"
        "Règles strictes : remplis TOUS les champs de chaque étape (aucun champ vide) avec des phrases courtes (max 15 mots par phrase). "
        "Génère exactement 4 étapes minutées (T+00:00, T+00:30, T+01:30, T+02:30). "
        "Pour chaque étape : 1 événement réaliste, 1 à 2 modules ORSEC, 1 à 2 actions concrètes courtes dans actions_a_jouer, "
        "et 1 critère mesurable court dans resultat_attendu. "
        "Donne aussi 3 critères concrets dans resultats_attendus_globaux."
        + (_consignes_evenements(demande) if mode_exercice else "")
    )

    try:
        raw = generate(
            prompt,
            system=_SYSTEM_EXERCICE,
            schema=(ScenarioExerciceLLMExercice if mode_exercice else ScenarioExerciceLLM).model_json_schema(),
            temperature=0.1,
            num_ctx=3072,
            num_predict=1800 if mode_exercice else 1400,
        )
        parsed = json.loads(raw)
        evenements_bruts = parsed.pop("evenements", None) if isinstance(parsed, dict) else None
        depart_brut = parsed.pop("signalement_depart", None) if isinstance(parsed, dict) else None
        if isinstance(parsed.get("deroule_minute"), list):
            for et in parsed["deroule_minute"]:
                if isinstance(et, dict):
                    for key in ("modules_impliques", "actions_a_jouer"):
                        val = et.get(key)
                        if isinstance(val, str):
                            et[key] = [val] if val.strip() else []
        if isinstance(parsed.get("resultats_attendus_globaux"), str):
            parsed["resultats_attendus_globaux"] = [parsed["resultats_attendus_globaux"]]
        llm_out = ScenarioExerciceLLM.model_validate(parsed)
    except LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValidationError, json.JSONDecodeError, TypeError) as exc:
        log.warning("Scénario IA JSON invalide : %s | raw=%s", exc, raw[:300] if "raw" in locals() else "")
        raise HTTPException(status_code=502, detail=f"Scénario IA invalide : {exc}") from exc

    titre = llm_out.titre.strip()
    if "EXERCICE" not in titre.upper():
        titre = f"[EXERCICE] {titre}"

    resultats = list(dict.fromkeys(r.strip() for r in llm_out.resultats_attendus_globaux if r.strip()))[:6]

    for etape in llm_out.deroule_minute:
        etape.modules_impliques = [m.strip() for m in etape.modules_impliques if m.strip()]
        if modules_permis:
            # Tâche 68 : jamais un module qui n'est pas prévu pour le type.
            etape.modules_impliques = [
                m for m in etape.modules_impliques
                if (n := _numero_module(m)) is None or n in modules_permis
            ]
        etape.modules_impliques = etape.modules_impliques or ["M1 - Secours et sauvetage"]
        etape.actions_a_jouer = [a.strip() for a in etape.actions_a_jouer if a.strip()] or [
            f"Exécuter la procédure ORSEC prévue pour la phase {etape.phase} et rendre compte au PCO/PCF."
        ]
        if not etape.resultat_attendu.strip():
            etape.resultat_attendu = (
                f"Coordination effective des modules ({', '.join(etape.modules_impliques)}) et compte rendu transmis."
            )

    return ScenarioExerciceOut(
        titre=titre,
        objectif_pedagogique=llm_out.objectif_pedagogique.strip(),
        contexte_initial=llm_out.contexte_initial.strip(),
        deroule_minute=llm_out.deroule_minute,
        resultats_attendus_globaux=resultats or llm_out.resultats_attendus_globaux,
        signalement_depart=_depart(depart_brut) if mode_exercice else None,
        evenements=_evenements(evenements_bruts, demande) if mode_exercice else None,
        mention_exercice=MENTION_EXERCICE_AR if demande.langue == "ar" else MENTION_EXERCICE_FR,
        est_exercice=True,
        type_risque=demande.type_risque,
        territoire=demande.territoire,
        niveau=demande.niveau,
        duree_heures=demande.duree_heures,
        langue=demande.langue,
        sources=sources,
    )


# ------------------------------------------------------------------ IA4 : Évaluation d'une simulation d'entraînement


class ReponseSimulationEvalIn(BaseModel):
    module_code: str = Field(default="", max_length=60)
    auteur: str = Field(default="", max_length=120)
    action_realisee: str = Field(default="", max_length=2000)
    delai_minutes: float = Field(default=0.0, ge=0.0)


class EvenementSimulationEvalIn(BaseModel):
    horaire: str
    phase: str
    evenement: str
    modules_attendus: list[str] = Field(default_factory=list)
    resultat_attendu: str = ""
    statut: str = "envoye"
    reponses: list[ReponseSimulationEvalIn] = Field(default_factory=list)


class DemandeEvaluationSimulation(BaseModel):
    titre_scenario: str
    type_risque: str
    territoire: str
    sources: list[str] = Field(default_factory=list)
    seuil_delai_minutes: float = Field(default=15.0, ge=1.0, le=120.0)
    evenements: list[EvenementSimulationEvalIn] = Field(default_factory=list)


class DetailEtapeBilan(BaseModel):
    horaire: str
    phase: str
    nb_reponses: int
    delai_moyen_minutes: float | None
    modules_repondus: list[str]
    modules_manquants: list[str]
    appreciation: str


class BilanSimulationOut(BaseModel):
    est_exercice: bool = True
    mention_exercice: str = MENTION_EXERCICE_FR
    notifications_reelles_envoyees: int = 0
    note_sur_20: float
    appreciation_globale: str
    delai_moyen_minutes: float | None
    taux_participation_modules_pct: float
    modules_oublies: list[str]
    etapes_manquees: list[str]
    points_forts: list[str]
    ce_qui_a_manque: list[str]
    recommandations: list[str]
    synthese: str
    details_etapes: list[DetailEtapeBilan]
    sources: list[str]


def _extraire_numero_module(libelle: str) -> str:
    m = re.search(r"M\s*(\d{1,2})", (libelle or "").upper())
    if m:
        return f"M{int(m.group(1))}"
    return (libelle or "").strip().upper()


def evaluer_simulation_exercice(demande: DemandeEvaluationSimulation) -> BilanSimulationOut:
    """Évalue objectivement une simulation d'exercice IA4 : délais, modules oubliés et manques."""
    sources = list(dict.fromkeys([s.strip() for s in demande.sources if s and s.strip()]))
    if not sources:
        sources = ["Décret exécutif n° 19-59 (art. 47)", "Loi n° 24-04 (prévention et gestion des risques)"]

    tous_delais: list[float] = []
    modules_attendus_map: dict[str, str] = {}
    modules_repondus_global: set[str] = set()
    etapes_manquees: list[str] = []
    etapes_en_retard: list[str] = []
    details_etapes: list[DetailEtapeBilan] = []
    etapes_repondues = 0

    for ev in demande.evenements:
        attendus_codes: list[str] = []
        for mod in ev.modules_attendus:
            code = _extraire_numero_module(mod)
            if code:
                attendus_codes.append(code)
                modules_attendus_map.setdefault(code, mod.strip())

        repondus_codes: set[str] = set()
        delais_ev: list[float] = []
        for rep in ev.reponses:
            code_rep = _extraire_numero_module(rep.module_code)
            if code_rep:
                repondus_codes.add(code_rep)
                modules_repondus_global.add(code_rep)
            delais_ev.append(round(float(rep.delai_minutes), 1))
            tous_delais.append(float(rep.delai_minutes))

        manquants_ev = [modules_attendus_map.get(c, c) for c in dict.fromkeys(attendus_codes) if c not in repondus_codes]
        delai_ev = round(sum(delais_ev) / len(delais_ev), 1) if delais_ev else None

        if not ev.reponses:
            etapes_manquees.append(f"{ev.horaire} — {ev.phase} ({ev.evenement[:70]})")
            appreciation = "Aucune réponse enregistrée."
        else:
            etapes_repondues += 1
            if delai_ev is not None and delai_ev > demande.seuil_delai_minutes:
                etapes_en_retard.append(f"{ev.horaire} ({ev.phase}) : délai moyen de {delai_ev} min")
                appreciation = f"Réponse tardive ({delai_ev} min > {int(demande.seuil_delai_minutes)} min)."
            elif manquants_ev:
                appreciation = f"Réponse partielle : module(s) manquant(s) ({', '.join(manquants_ev)})."
            else:
                appreciation = f"Étape bien exécutée ({delai_ev if delai_ev is not None else 0} min)."

        details_etapes.append(
            DetailEtapeBilan(
                horaire=ev.horaire,
                phase=ev.phase,
                nb_reponses=len(ev.reponses),
                delai_moyen_minutes=delai_ev,
                modules_repondus=sorted(repondus_codes),
                modules_manquants=manquants_ev,
                appreciation=appreciation,
            )
        )

    nb_etapes = max(len(demande.evenements), 1)
    nb_modules_attendus = len(modules_attendus_map)
    modules_oublies = [
        lib for code, lib in sorted(modules_attendus_map.items()) if code not in modules_repondus_global
    ]
    taux_modules = (
        round(((nb_modules_attendus - len(modules_oublies)) / nb_modules_attendus) * 100.0, 1)
        if nb_modules_attendus > 0
        else (100.0 if etapes_repondues > 0 else 0.0)
    )
    delai_moyen = round(sum(tous_delais) / len(tous_delais), 1) if tous_delais else None

    # Barème transparent sur 20 : 8 pts couverture modules + 6 pts couverture étapes + 6 pts délais.
    score_modules = 8.0 * (taux_modules / 100.0)
    score_etapes = 6.0 * (etapes_repondues / nb_etapes)
    if delai_moyen is None:
        score_delais = 0.0
    elif delai_moyen <= demande.seuil_delai_minutes:
        score_delais = 6.0
    elif delai_moyen <= demande.seuil_delai_minutes * 2:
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

    if etapes_repondues == len(demande.evenements) and len(demande.evenements) > 0:
        points_forts.append(f"Toutes les étapes du scénario ({etapes_repondues}/{len(demande.evenements)}) ont reçu une réponse.")
    elif etapes_repondues > 0:
        points_forts.append(f"{etapes_repondues}/{len(demande.evenements)} étapes traitées par les participants.")

    if delai_moyen is not None and delai_moyen <= demande.seuil_delai_minutes:
        points_forts.append(f"Bonne réactivité opérationnelle : délai moyen de {delai_moyen} min (cible ≤ {int(demande.seuil_delai_minutes)} min).")
    if not modules_oublies and nb_modules_attendus > 0:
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
        ce_qui_a_manque.append(f"Délai dépassé (> {int(demande.seuil_delai_minutes)} min) sur : {'; '.join(etapes_en_retard[:3])}.")
        recommandations.append("Réduire le délai de prise en compte des alertes lors de la mobilisation initiale.")
    if not ce_qui_a_manque:
        ce_qui_a_manque.append("Aucun oubli majeur détecté sur les étapes ni sur les modules attendus.")
    if not recommandations:
        recommandations.append("Planifier le prochain exercice semestriel (art. 47 du décret n° 19-59) sur un autre type de risque.")

    synthese = (
        f"[EXERCICE] Bilan de la simulation « {demande.titre_scenario} » ({demande.type_risque}, {demande.territoire}) : "
        f"note {note}/20 ({appreciation_globale.lower()}). "
        f"{etapes_repondues}/{len(demande.evenements)} étape(s) traitée(s), "
        f"participation des modules : {taux_modules} %"
        + (f", délai moyen : {delai_moyen} min." if delai_moyen is not None else ".")
        + " Aucune notification réelle n'a été envoyée."
    )

    return BilanSimulationOut(
        est_exercice=True,
        mention_exercice=MENTION_EXERCICE_FR,
        notifications_reelles_envoyees=0,
        note_sur_20=note,
        appreciation_globale=appreciation_globale,
        delai_moyen_minutes=delai_moyen,
        taux_participation_modules_pct=taux_modules,
        modules_oublies=modules_oublies,
        etapes_manquees=etapes_manquees,
        points_forts=points_forts,
        ce_qui_a_manque=ce_qui_a_manque,
        recommandations=recommandations,
        synthese=synthese,
        details_etapes=details_etapes,
        sources=sources,
    )


@router.post("/evaluer-simulation", response_model=BilanSimulationOut)
def evaluer_simulation_route(demande: DemandeEvaluationSimulation) -> BilanSimulationOut:
    """Note une simulation d'exercice IA4 (délais, modules oubliés, ce qui a manqué) avec sources citées."""
    return evaluer_simulation_exercice(demande)
