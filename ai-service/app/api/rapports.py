"""Aide IA locale à la rédaction des comptes rendus de phase et synthèses de rapports ORSEC (D34 / OC-12)."""

import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from app.llm.client import LLMError, generate

router = APIRouter(prefix="/rapports", tags=["rapports-ia"])


class DemandeBrouillonCR(BaseModel):
    plan_reference: str
    plan_libelle: str
    territoire: str = ""
    niveau: str = "commune"
    phase: str = "urgence"
    phase_libelle: str = "Phase d'urgence"
    module_numero: int
    module_nom: str
    faits: dict = Field(default_factory=dict)
    langue: Literal["fr", "ar"] = "fr"


class BrouillonCROut(BaseModel):
    actions: str = Field(description="Synthèse chronologique et factuelle des actions menées durant la phase")
    ressources_humaines: str = Field(description="Effectifs, équipes et personnels mobilisés selon les faits")
    moyens_materiels: str = Field(description="Moyens matériels et équipements engagés selon les faits")
    bilan: str = Field(description="Bilan opérationnel, humain et matériel basé uniquement sur les faits")
    difficultes: str = Field(description="Difficultés constatées, retards ou points de vigilance issus des faits")


class DemandeSyntheseRapport(BaseModel):
    reference: str
    plan_libelle: str
    niveau: str = "commune"
    territoire: str = ""
    destinataire: str = ""
    contenu: dict = Field(default_factory=dict)
    comptes_rendus: list[dict] = Field(default_factory=list)
    langue: Literal["fr", "ar"] = "fr"


class SyntheseRapportOut(BaseModel):
    synthese: str = Field(description="Synthèse exécutive claire et officielle du rapport de levée")
    points_cles: list[str] = Field(default_factory=list, description="3 à 5 faits majeurs vérifiés")
    recommandations: list[str] = Field(default_factory=list, description="2 à 4 axes d'amélioration tirés des difficultés")


_SYSTEM_CR = (
    "Tu es un rédacteur administratif spécialisé en gestion de crise ORSEC (plateforme CADM, Algérie). "
    "Tu rédiges un PREMIER BROUILLON clair et factuel de compte rendu de phase pour le responsable de module (PCF). "
    "Règles impératives (RG05) :\n"
    "1. Exploite TOUTES les données fournies ci-dessous (interventions, agents affectés, moyens engagés, indisponibilités, chronologie).\n"
    "2. N'invente JAMAIS de chiffres, de dates, d'heures, de noms, de victimes ou d'engins absents des données.\n"
    "3. Recopie EXACTEMENT les heures locales fournies (format JJ/MM/AAAA à HHhMM) sans jamais les modifier.\n"
    "4. Ne dis JAMAIS « rien n'est enregistré » pour une rubrique si des éléments figurent dans les faits correspondants. "
    "N'indique « À compléter par le PCF » que si la rubrique est réellement vide.\n"
    "5. Adopte un style administratif clair, structuré et sans fautes. Renvoie uniquement le JSON conforme au schéma."
)

_SYSTEM_SYNTHESE = (
    "Tu es un assistant de synthèse officielle pour les autorités ORSEC (plateforme CADM, décret 19-59 art. 48). "
    "Tu rédiges une synthèse exécutive à partir d'un rapport de levée et des comptes rendus remis par les modules. "
    "Règles impératives :\n"
    "1. Reste strictement fidèle aux faits fournis. N'invente aucun chiffre ni aucun événement.\n"
    "2. Mets en avant les faits marquants, les difficultés remontées par les modules et des pistes concrètes de révision du plan.\n"
    "3. Renvoie uniquement un objet JSON valide conforme au schéma demandé."
)


def _lang_directive(langue: str) -> str:
    if langue == "ar":
        return "أجب بالكامل باللغة العربية الفصحى الإدارية الواضحة."
    return "Rédige entièrement en français administratif clair et précis."


def _est_vide_ou_refus(texte: str) -> bool:
    t = (texte or "").strip().lower()
    if not t:
        return True
    marqueurs = ("rien n'est enregistré", "aucune donnée", "à compléter", "non enregistré", "لا توجد بيانات")
    return len(t) < 120 and any(m in t for m in marqueurs)


def _garantir_faits_dans_brouillon(out: BrouillonCROut, faits: dict, langue: str) -> BrouillonCROut:
    """Si un petit modèle omet des faits bien présents en base, injecte la synthèse factuelle exacte."""
    eff = faits.get("effectifs_module") or {}
    affs = eff.get("agents_affectes_sur_interventions") or []
    moyens = faits.get("moyens_module") or {}
    engages = moyens.get("engages") or [] if isinstance(moyens, dict) else []
    indisp = moyens.get("indisponibles") or [] if isinstance(moyens, dict) else []
    invs = faits.get("interventions_module") or []

    if affs and _est_vide_ou_refus(out.ressources_humaines):
        if langue == "ar":
            out.ressources_humaines = "الأعوان المكلّفون بالتدخلات : " + "، ".join(affs) + "."
        else:
            out.ressources_humaines = (
                f"{len(affs)} agent(s) affecté(s) sur intervention : " + " ; ".join(affs) + "."
            )

    if engages and _est_vide_ou_refus(out.moyens_materiels):
        if langue == "ar":
            out.moyens_materiels = "الوسائل المادية المسخّرة : " + "، ".join(engages) + "."
        else:
            out.moyens_materiels = "Moyens matériels engagés : " + ", ".join(engages) + "."
            if indisp:
                out.moyens_materiels += " Moyens indisponibles : " + ", ".join(indisp) + "."

    if invs and _est_vide_ou_refus(out.actions):
        lignes = []
        for inv in invs:
            num = inv.get("numero")
            debut = inv.get("debut_heure_locale") or ""
            etat = inv.get("etat") or ""
            sig = inv.get("signalement") or {}
            stype = sig.get("type") or ""
            lignes.append(f"Intervention n°{num} ({stype}, démarrée le {debut}, état : {etat})")
        out.actions = " ; ".join(lignes) + "."

    if indisp and _est_vide_ou_refus(out.difficultes):
        if langue == "ar":
            out.difficultes = "وسائل غير متاحة : " + "، ".join(indisp) + "."
        else:
            out.difficultes = "Moyens matériels signalés indisponibles : " + ", ".join(indisp) + "."

    return out


def _to_str(val) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return " ; ".join(str(x).strip() for x in val if str(x).strip())
    return str(val).strip()


def _brouillon_factuel_fallback(demande: DemandeBrouillonCR) -> BrouillonCROut:
    """Repli factuel structuré à partir des données réelles de la base si Ollama timeout ou tronque le JSON."""
    faits = demande.faits or {}
    eff = faits.get("effectifs_module") or {}
    affs = eff.get("agents_affectes_sur_interventions") or []
    appeles = eff.get("agents_appeles_sur_le_plan", 0)
    confirmes = eff.get("agents_confirmes_sur_le_plan", 0)
    moyens = faits.get("moyens_module") or {}
    engages = moyens.get("engages") or [] if isinstance(moyens, dict) else []
    indisp = moyens.get("indisponibles") or [] if isinstance(moyens, dict) else []
    disp = moyens.get("disponibles") or [] if isinstance(moyens, dict) else []
    invs = faits.get("interventions_module") or []
    plan_info = faits.get("plan") or {}
    motif_plan = plan_info.get("motif") or ""

    if demande.langue == "ar":
        actions = (
            "التدخلات المسجلة : "
            + " ؛ ".join(
                f"التدخل رقم {i.get('numero')} ({(i.get('signalement') or {}).get('type') or ''}, الحالة: {i.get('etat')})"
                for i in invs
            )
            + "."
            if invs
            else f"متابعة مهام الوحدة M{demande.module_numero} ({demande.module_nom}) ضمن {demande.plan_reference}."
        )
        rh = (
            "الأعوان المكلّفون : " + "، ".join(affs) + "."
            if affs
            else (f"الأعوان المستدعون: {appeles}، المؤكّدون: {confirmes}." if appeles else "لا توجد بيانات مسجلة في القاعدة لهذا البند.")
        )
        mat = (
            "الوسائل المسخّرة : " + "، ".join(engages) + "."
            if engages
            else (f"الوسائل المتاحة المسجلة: {len(disp)}." if disp else "لا توجد بيانات مسجلة في القاعدة لهذا البند.")
        )
        bilan = f"حصيلة مرحلة {demande.phase_libelle} للوحدة M{demande.module_numero} على مستوى {demande.territoire} ({len(invs)} تدخل مسجل)."
        diff = (
            "وسائل غير متاحة : " + "، ".join(indisp) + "."
            if indisp
            else "لم تُسجّل صعوبات خاصة في القاعدة خلال هذه المرحلة."
        )
        return BrouillonCROut(
            actions=actions, ressources_humaines=rh, moyens_materiels=mat, bilan=bilan, difficultes=diff
        )

    if invs:
        lignes_inv = []
        for inv in invs:
            sig = inv.get("signalement") or {}
            lignes_inv.append(
                f"Intervention n°{inv.get('numero')} ({sig.get('type') or 'sinistre'}, début {inv.get('debut_heure_locale') or 'non précisé'}, état : {inv.get('etat')})"
            )
        actions = "Actions menées par le module : " + " ; ".join(lignes_inv) + "."
    else:
        actions = (
            f"Mobilisation et suivi opérationnel du module M{demande.module_numero} ({demande.module_nom}) "
            f"dans le cadre du plan {demande.plan_reference} ({demande.plan_libelle}, phase : {demande.phase_libelle})"
            + (f" — motif : {motif_plan}." if motif_plan else ".")
        )

    if affs:
        rh = f"{len(affs)} agent(s) affecté(s) sur intervention : " + " ; ".join(affs) + "."
        if appeles:
            rh += f" Effectifs appelés sur le plan : {appeles} (confirmés : {confirmes})."
    elif appeles:
        rh = f"Effectifs mobilisés sur le plan : {appeles} agent(s) appelé(s), {confirmes} confirmé(s)."
    else:
        rh = "Rien n'est enregistré en base pour cette rubrique (à compléter par le PCF si nécessaire)."

    if engages:
        mat = "Moyens matériels engagés : " + ", ".join(engages) + "."
        if indisp:
            mat += " Moyens signalés indisponibles : " + ", ".join(indisp) + "."
    elif indisp:
        mat = "Aucun moyen marqué engagé en base. Moyens signalés indisponibles : " + ", ".join(indisp) + "."
    elif disp:
        mat = f"{len(disp)} moyen(s) disponible(s) recensé(s) pour ce module (aucun engagement matériel enregistré en base)."
    else:
        mat = "Rien n'est enregistré en base pour cette rubrique."

    bilan = (
        f"Bilan de la phase {demande.phase_libelle} pour le module M{demande.module_numero} ({demande.module_nom}) "
        f"sur {demande.territoire} : {len(invs)} intervention(s) recensée(s), "
        f"{len(engages)} moyen(s) engagé(s), {len(affs)} affectation(s) d'agents."
    )

    diffs = []
    if indisp:
        diffs.append("Moyens matériels indisponibles : " + ", ".join(indisp))
    for inv in invs:
        if inv.get("motif_hors_controle"):
            diffs.append(f"Situation hors de contrôle (intervention n°{inv.get('numero')}) : {inv.get('motif_hors_controle')}")
        if inv.get("retour_terrain"):
            diffs.append(f"Retour terrain (intervention n°{inv.get('numero')}) : {inv.get('retour_terrain')}")
    difficultes = " ; ".join(diffs) + "." if diffs else "Aucune difficulté particulière enregistrée en base sur cette phase."

    return BrouillonCROut(
        actions=actions,
        ressources_humaines=rh,
        moyens_materiels=mat,
        bilan=bilan,
        difficultes=difficultes,
    )


@router.post("/brouillon-compte-rendu", response_model=BrouillonCROut)
def generer_brouillon_cr(demande: DemandeBrouillonCR) -> BrouillonCROut:
    faits_json = json.dumps(demande.faits, ensure_ascii=False, separators=(",", ":"))[:3200]
    prompt = (
        f"Plan ORSEC : {demande.plan_reference} — {demande.plan_libelle}\n"
        f"Territoire : {demande.territoire} (niveau : {demande.niveau})\n"
        f"Phase : {demande.phase_libelle} ({demande.phase})\n"
        f"Module : M{demande.module_numero} — {demande.module_nom}\n\n"
        f"Faits enregistrés en base :\n{faits_json}\n\n"
        "Consigne par rubrique (phrases courtes et factuelles) :\n"
        "- actions : résume les interventions (interventions_module) et la chronologie du plan.\n"
        "- ressources_humaines : cite les agents affectés (agents_affectes_sur_interventions) et les effectifs appelés.\n"
        "- moyens_materiels : cite les moyens engagés (moyens_module.engages) et les indisponibles.\n"
        "- bilan : résume l'état d'avancement des interventions et la situation du module.\n"
        "- difficultes : mentionne les moyens indisponibles, situations hors de contrôle ou retours terrain.\n\n"
        f"{_lang_directive(demande.langue)}\n"
        "Produis un brouillon JSON avec les 5 champs texte : actions, ressources_humaines, moyens_materiels, bilan, difficultes."
    )
    try:
        raw = generate(
            prompt,
            system=_SYSTEM_CR,
            schema=BrouillonCROut.model_json_schema(),
            temperature=0.0,
            num_ctx=3072,
            num_predict=1000,
        )
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return _brouillon_factuel_fallback(demande)
        fallback = _brouillon_factuel_fallback(demande)
        out = BrouillonCROut(
            actions=_to_str(parsed.get("actions")) or fallback.actions,
            ressources_humaines=_to_str(parsed.get("ressources_humaines")) or fallback.ressources_humaines,
            moyens_materiels=_to_str(parsed.get("moyens_materiels")) or fallback.moyens_materiels,
            bilan=_to_str(parsed.get("bilan")) or fallback.bilan,
            difficultes=_to_str(parsed.get("difficultes")) or fallback.difficultes,
        )
        return _garantir_faits_dans_brouillon(out, demande.faits, demande.langue)
    except (LLMError, ValidationError, json.JSONDecodeError, TypeError, ValueError):
        return _brouillon_factuel_fallback(demande)


def _synthese_factuelle_fallback(demande: DemandeSyntheseRapport) -> SyntheseRapportOut:
    nb_cr = len(demande.comptes_rendus)
    modules = list(dict.fromkeys(f"M{c.get('module_numero')} ({c.get('module_nom')})" for c in demande.comptes_rendus if c.get("module_numero")))
    points = [
        f"Plan concerné : {demande.plan_libelle} ({demande.territoire}, niveau : {demande.niveau}).",
        f"{nb_cr} compte(s) rendu(s) de phase remis" + (f" par : {', '.join(modules[:6])}." if modules else "."),
    ]
    recommandations = [
        "Organiser le retour d'expérience (RETEX) avec les responsables des modules mobilisés.",
        "Mettre à jour les fiches opérationnelles du plan ORSEC en tenant compte des difficultés remontées.",
    ]
    synthese = (
        f"Synthèse factuelle du rapport {demande.reference} ({demande.plan_libelle}, territoire : {demande.territoire}), "
        f"adressé à {demande.destinataire}. {nb_cr} compte(s) rendu(s) de module consolidé(s)."
    )
    return SyntheseRapportOut(synthese=synthese, points_cles=points, recommandations=recommandations)


@router.post("/synthese-rapport", response_model=SyntheseRapportOut)
def generer_synthese_rapport(demande: DemandeSyntheseRapport) -> SyntheseRapportOut:
    resume_cr = [
        {
            "phase": c.get("phase_libelle") or c.get("phase"),
            "module": f"M{c.get('module_numero')} {c.get('module_nom')}",
            "actions": (c.get("actions") or "")[:400],
            "bilan": (c.get("bilan") or "")[:300],
            "difficultes": (c.get("difficultes") or "")[:300],
        }
        for c in demande.comptes_rendus[:20]
    ]
    donnees = json.dumps(
        {"contenu": demande.contenu, "comptes_rendus": resume_cr},
        ensure_ascii=False,
        separators=(",", ":"),
    )[:3600]
    prompt = (
        f"Rapport de levée : {demande.reference} — {demande.plan_libelle}\n"
        f"Territoire : {demande.territoire} (niveau : {demande.niveau})\n"
        f"Destinataire : {demande.destinataire}\n\n"
        f"Données du rapport :\n{donnees}\n\n"
        f"{_lang_directive(demande.langue)}\n"
        "Produis un objet JSON avec : synthese, points_cles (liste), recommandations (liste)."
    )
    try:
        raw = generate(
            prompt,
            system=_SYSTEM_SYNTHESE,
            schema=SyntheseRapportOut.model_json_schema(),
            temperature=0.0,
            num_ctx=3072,
            num_predict=900,
        )
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return _synthese_factuelle_fallback(demande)
        fallback = _synthese_factuelle_fallback(demande)
        pts = parsed.get("points_cles")
        recs = parsed.get("recommandations")
        if isinstance(pts, str):
            pts = [pts]
        if isinstance(recs, str):
            recs = [recs]
        out = SyntheseRapportOut(
            synthese=_to_str(parsed.get("synthese")) or fallback.synthese,
            points_cles=list(dict.fromkeys(str(p).strip() for p in (pts or []) if str(p).strip()))[:5] or fallback.points_cles,
            recommandations=list(dict.fromkeys(str(r).strip() for r in (recs or []) if str(r).strip()))[:4] or fallback.recommandations,
        )
        return out
    except (LLMError, ValidationError, json.JSONDecodeError, TypeError, ValueError):
        return _synthese_factuelle_fallback(demande)
