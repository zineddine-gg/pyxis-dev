"""Zone d'évacuation proposée (suite 10, tâche 70 ; contrat : taches/PATCH_EQUIPE_ZONE_IA.md).

POST /proposer-zone-evacuation : le serveur CADM envoie des FAITS (type, lieu, niveaux ThinkHazard, zones à risque,
cartes ONS, proposition des règles). Le modèle choisit la forme de la zone et un rayon, et écrit la raison en français
et en arabe. Il ne fait que PROPOSER : l'autorité (P/APC, wali) décide seule.

Garde-fous écrits ici (le serveur CADM relit tout de nouveau) :
- le centre d'un cercle est TOUJOURS le centre reçu (le modèle ne déplace pas la zone) ;
- le rayon reste entre la moitié et le double de celui des règles, et dans les bornes reçues ;
- une zone n'est retenue que si son identifiant est dans `zones_risque` reçues ;
- `lieux_cites` est calculé ici, à partir des noms reçus qui apparaissent dans la raison (jamais pris du modèle) ;
- aucun nom de personne, téléphone ni description n'est reçu ; aucun texte de loi n'est cité.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.llm.client import LLMError, generate

log = logging.getLogger("cadm.zone")
router = APIRouter(tags=["zone-evacuation"])

RAISON_MIN, RAISON_MAX = 20, 1500
MANQUANTES_MAX = 6
NIVEAUX = {"VLO": "très faible", "LOW": "faible", "MED": "modéré", "HIG": "élevé"}


class Centre(BaseModel):
    model_config = ConfigDict(extra="ignore")
    latitude: float
    longitude: float
    source: str | None = None


class ZoneRecue(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: int
    libelle: str = ""
    type_code: str = ""
    niveau: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    rayon_m: int | None = None


class PropositionRegles(BaseModel):
    model_config = ConfigDict(extra="ignore")
    mode: str = "cercle"
    zone_id: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    rayon_m: int = 500


class DemandeZone(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type_code: str
    type: str = ""
    territoire: str = ""
    wilaya: str = ""
    centre: Centre | None = None
    thinkhazard: dict[str, Any] = Field(default_factory=dict)
    zones_risque: list[ZoneRecue] = Field(default_factory=list)
    cartes_ons: dict[str, Any] = Field(default_factory=dict)
    donnees_manquantes: list[str] = Field(default_factory=list)
    proposition_regles: PropositionRegles
    bornes_rayon_m: list[int] = Field(default_factory=lambda: [50, 20000])


class ReponseModele(BaseModel):
    """Ce que le modèle doit rendre (format imposé à Ollama)."""

    mode: Literal["cercle", "zone"]
    zone_id: int | None = None
    rayon_m: int
    raison: str
    donnees_manquantes: list[str]


# L'arabe n'est PAS demandé au modèle (qwen2.5:7b l'écrit mal : essai du 19/12) : il est construit par des règles,
# avec les mêmes noms que le serveur CADM (zone_evacuation_ia/service.py).
TYPES_AR = {
    "C1": "زلزال أو خطر جيولوجي", "C2": "فيضان", "C3": "خطر مناخي", "C4": "حريق غابة",
    "C5": "خطر صناعي أو طاقوي", "C6": "خطر إشعاعي أو نووي", "C7": "خطر على صحة الإنسان",
    "C8": "خطر على صحة الحيوان والنبات", "C9": "تلوث", "C10": "تجمع كبير",
}
NIVEAUX_AR = {"VLO": "ضعيف جدا", "LOW": "ضعيف", "MED": "متوسط", "HIG": "مرتفع"}
LIEUX_AR = {"béjaïa": "بجاية", "bejaia": "بجاية", "el kseur": "القصر"}


def _raison_ar(d: DemandeZone, mode: str, rayon: int | None, libelle_zone: str = "") -> str:
    """Raison en arabe par règles : type, niveau ThinkHazard, wilaya, forme et rayon (aucun texte du modèle)."""
    type_ar = TYPES_AR.get(d.type_code, d.type_code)
    wilaya = LIEUX_AR.get((d.wilaya or "").casefold(), d.wilaya)
    niveau = (d.thinkhazard or {}).get("niveau_retenu")
    phrases = [f"{type_ar}، خطر {NIVEAUX_AR[niveau]} في ولاية {wilaya}." if niveau in NIVEAUX_AR
               else f"{type_ar} في ولاية {wilaya}."]
    if mode == "zone":
        phrases.append(f"المنطقة المقترحة هي منطقة الخطر المسجلة « {libelle_zone} » التي تضم مكان الإبلاغ.")
    else:
        base = d.proposition_regles.rayon_m
        ecart = "أوسع من" if rayon > base else "أضيق من" if rayon < base else "مطابق لـ"
        phrases.append(f"دائرة نصف قطرها {rayon} م حول مكان الإبلاغ، {ecart} اقتراح القواعد ({base} م).")
    phrases.append("هذا اقتراح فقط: السلطة هي التي تقرر.")
    return " ".join(phrases)


_SYSTEME = (
    "Tu aides une autorité algérienne (président de l'APC ou wali) à délimiter une zone d'évacuation. "
    "Tu PROPOSES seulement : l'autorité décide. Tu réponds uniquement en JSON, au format demandé.\n"
    "Règles :\n"
    "1. Pars du lieu reçu et du type de catastrophe. Un niveau de risque élevé élargit la zone, un niveau faible la réduit.\n"
    "2. Si une zone à risque reçue contient le lieu et convient, réponds mode « zone » avec son identifiant ; sinon « cercle ».\n"
    "3. Inondation : la zone doit englober le cours d'eau proche. Feu de forêt : prévois large du côté du versant boisé, "
    "et dis que le contour de la forêt manque. Radiologique ou nucléaire : très large.\n"
    "4. N'écris AUCUN nom de lieu qui n'est pas dans la liste des noms permis. N'invente ni rue, ni quartier, ni chiffre.\n"
    "5. Ne cite aucun texte de loi ni aucune source de données (pas de ThinkHazard, GFDRR). Ne choisis ni le motif ni les consignes.\n"
    "6. raison : 2 à 4 phrases courtes en français simple. La 1re phrase commence par le type et le niveau, ex. "
    "« Feu de forêt, risque élevé à Béjaïa. » Puis ce que montrent les cartes, puis le rayon choisi : "
    "si tu gardes le rayon des règles, dis « rayon des règles gardé » ; si tu l'élargis ou le réduis, dis pourquoi.\n"
    "7. donnees_manquantes : 0 à 6 éléments courts, EN FRANÇAIS, ce qui aurait aidé et manque."
)


def _noms_permis(d: DemandeZone) -> list[str]:
    noms = [d.territoire, d.wilaya, *(z.libelle for z in d.zones_risque)]
    noms += [str(lieu.get("nom", "")) for lieu in (d.cartes_ons.get("lieux") or []) if isinstance(lieu, dict)]
    vus: dict[str, str] = {}
    for nom in noms:
        nom = (nom or "").strip()
        if nom and nom.casefold() not in vus:
            vus[nom.casefold()] = nom
    return list(vus.values())


def _lieux_dans(raison: str, noms: list[str]) -> list[str]:
    texte = raison.casefold()
    return [n for n in noms if re.search(r"(?<!\w)" + re.escape(n.casefold()) + r"(?!\w)", texte)]


_MOTS_PERMIS = {"thinkhazard", "gfdrr", "ons", "rgph", "apc", "p/apc", "pco", "pcf", "wali", "orsec", "protection",
                "civile", "algérie", "c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10"}


def _noms_suspects(raison: str, noms: list[str]) -> list[str]:
    """Mots en majuscule au milieu d'une phrase qui ne viennent ni des noms reçus ni d'une petite liste connue :
    signe d'un lieu inventé (on redemande une fois, puis les règles répondent à la place)."""
    permis = set(_MOTS_PERMIS)
    for n in noms:
        permis |= {m.casefold() for m in re.findall(r"[\wÀ-ÿ'-]+", n)}
    suspects = []
    for phrase in re.split(r"(?<=[.!?:;])\s+", raison):
        mots = re.findall(r"[\wÀ-ÿ'-]+", phrase)
        for mot in mots[1:]:
            if mot[:1].isupper() and mot.casefold() not in permis and not mot.isupper():
                suspects.append(mot)
    return suspects


def _faits_lisibles(d: DemandeZone, noms: list[str]) -> str:
    th = d.thinkhazard or {}
    niveau = th.get("niveau_retenu")
    ons = d.cartes_ons or {}
    lignes = [
        f"Type de catastrophe : {d.type or d.type_code} ({d.type_code}).",
        f"Territoire : {d.territoire} (wilaya de {d.wilaya}).",
        f"Lieu : {'lieu du signalement' if d.centre and d.centre.source == 'signalement' else 'centre du territoire (lieu exact inconnu)'}.",
        f"Niveau du risque pour toute la zone de {d.wilaya} : {NIVEAUX.get(niveau, 'inconnu')} "
        ".",
        f"Proposition des règles : cercle de {d.proposition_regles.rayon_m} m.",
    ]
    if ons.get("couvert"):
        if ons.get("cours_eau_m") is not None:
            lignes.append(f"Cartes ONS : cours d'eau le plus proche à {ons['cours_eau_m']} m.")
        if ons.get("constructions") is not None:
            lignes.append(f"Cartes ONS : environ {ons['constructions']} constructions dans le cercle des règles.")
        eq = ons.get("equipements") or {}
        if eq:
            lignes.append("Cartes ONS, équipements dans le cercle : " + ", ".join(f"{k} {v}" for k, v in eq.items()) + ".")
    else:
        lignes.append("Cartes ONS : pas de couverture pour ce lieu.")
    if d.zones_risque:
        lignes.append("Zones à risque saisies (identifiant, nom, niveau, rayon) : " + "; ".join(
            f"{z.id}, {z.libelle}, {z.niveau or '?'}, {z.rayon_m or '?'} m" for z in d.zones_risque[:12]) + ".")
    else:
        lignes.append("Aucune zone à risque saisie pour ce type.")
    if d.donnees_manquantes:
        lignes.append("Données déjà connues comme manquantes : " + ", ".join(d.donnees_manquantes) + ".")
    lignes.append("Noms permis (et seulement eux) : " + ", ".join(noms) + ".")
    return "\n".join(lignes)


@router.post("/proposer-zone-evacuation")
def proposer_zone(demande: DemandeZone) -> dict:
    noms = _noms_permis(demande)
    borne_min, borne_max = (demande.bornes_rayon_m + [50, 20000])[:2]
    base = demande.proposition_regles.rayon_m
    rmin, rmax = max(borne_min, base // 2), min(borne_max, base * 2)
    prompt = (
        _faits_lisibles(demande, noms)
        + f"\n\nChoisis un rayon entre {rmin} et {rmax} m. Réponds en JSON."
    )
    lue = None
    for essai in range(2):
        try:
            brut = generate(prompt, system=_SYSTEME, schema=ReponseModele.model_json_schema(), temperature=0.1,
                            num_ctx=3072, num_predict=700)
            lue = ReponseModele.model_validate(json.loads(brut))
        except LLMError as exc:
            raise HTTPException(status_code=503, detail="modele_injoignable") from exc
        except (ValueError, TypeError) as exc:
            log.warning("Zone : réponse hors format (%s)", exc)
            raise HTTPException(status_code=502, detail="reponse_hors_format") from exc
        suspects = _noms_suspects(lue.raison, noms)
        if not suspects:
            break
        log.warning("Zone : noms non reçus dans la raison %s (essai %d)", suspects, essai + 1)
        prompt += ("\n\nTa réponse précédente citait des noms qui ne sont pas dans la liste des noms permis ("
                   + ", ".join(suspects[:5]) + "). Réécris la raison sans eux.")
    else:
        raise HTTPException(status_code=502, detail="nom_non_recu")

    raison = re.sub(r"\s*\(?\b(?:source\s*:\s*)?(?:ThinkHazard|GFDRR)[^.)]*\)?", "", lue.raison, flags=re.I)
    raison = re.sub(r"\s+", " ", raison).strip()[:RAISON_MAX]
    if len(raison) < RAISON_MIN:
        raise HTTPException(status_code=502, detail="raison_trop_courte")
    manquantes = [m.strip()[:200] for m in lue.donnees_manquantes if m and m.strip()][:MANQUANTES_MAX]
    commun = {"raison": raison, "lieux_cites": _lieux_dans(raison, noms), "donnees_manquantes": manquantes}

    zones = {z.id: z for z in demande.zones_risque}
    if lue.mode == "zone" and lue.zone_id in zones:
        z = zones[lue.zone_id]
        return {**commun, "raison_ar": _raison_ar(demande, "zone", z.rayon_m, z.libelle), "mode": "zone",
                "zone_id": z.id, "latitude": z.latitude, "longitude": z.longitude, "rayon_m": z.rayon_m}

    centre = demande.centre
    lat = centre.latitude if centre else demande.proposition_regles.latitude
    lng = centre.longitude if centre else demande.proposition_regles.longitude
    if lat is None or lng is None:
        raise HTTPException(status_code=502, detail="centre_absent")
    rayon = int(round(min(rmax, max(rmin, lue.rayon_m)) / 50) * 50)
    return {**commun, "raison_ar": _raison_ar(demande, "cercle", rayon), "mode": "cercle", "zone_id": None,
            "latitude": lat, "longitude": lng, "rayon_m": rayon}
