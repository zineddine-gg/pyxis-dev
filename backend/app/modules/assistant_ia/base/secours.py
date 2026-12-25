"""Suite 12, tâche 93 : un citoyen qui demande de l'aide reçoit toujours les numéros d'urgence, les consignes et les
abris, jamais « Pas accessible » ni « aucun élément ».

Règles (choix de l'application, OC-93 ; voir taches/SUITE12-93_RAPPORT.md) :
- une question qui dit un danger ou une demande d'aide (« il y a un feu », « je vais où », « au secours », « زلزال »)
  est reconnue par les mots de `vocabulaire.json` (section « secours_citoyen ») ; pour un compte citoyen (ou sans rôle)
  elle passe avant toute autre lecture ; pour les autres comptes, elle remplace seulement un refus ;
- rien n'est inventé :
  * numéros : ceux que l'application affiche déjà au citoyen (page « Numéros utiles », `NUMEROS_URGENCE`) ;
  * consignes : celles du type de catastrophe (table fixe `TypeCatastrophe`, déjà montrées au citoyen par la
    situation de sa commune), avec leur version arabe de `messages_ar.py` ;
  * abris : sites de recasement d'urgence (fiche 09-03), unités de la Protection civile (fiche 04-05) et établissements
    de santé (fiches 07-03, 07-04) du plan d'intervention « Inondation » 2024-2025 de la DPC de Béjaïa, les mêmes que
    la page « Abris et ressources » (`/api/inondation/public`) ;
  * plan ORSEC : seulement un plan réel déclenché qui couvre la commune (les exercices ne sont jamais montrés) ;
- lecture seule, aucun nom de personne, aucun appel au service d'IA.

Demande du 25/12 : tous les dangers sont reconnus (gaz, noyade, malaise, électricité, accident, décombres, tempête,
usine…), en français, en arabe et en darija (`urgences.py`, mots dans `urgences.json`). Un danger qui menace une vie passe
avant tout pour tous les comptes. Aucun geste de secourisme n'est donné : il faut d'abord l'avis de la Protection civile.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.assistant_ia.base import pages as pages_app
from app.modules.assistant_ia.base import urgences
from app.modules.assistant_ia.base.analyse import vocabulaire
from app.modules.assistant_ia.base.droits import Contexte
from app.modules.assistant_ia.base.lecteurs import ROLES_PUBLIC  # noqa: F401 (comptes du public : citoyen, sans rôle)
from app.modules.assistant_ia.base.normalisation import mots, normaliser, proche, sans_article
from app.modules.assistant_ia.base.reponse import Reponse, bloc_fiche, bloc_lien, bloc_tableau, bloc_texte
from app.modules.assistant_ia.base.textes import t
from app.modules.territoires.models import Territoire

APPELS = ("14", "1021")  # Protection civile : numéros déjà affichés par l'application (« Urgences vitales »).
NUMERO_FORETS = "1070"
RISQUES = ("C4", "C2", "C1")  # feux de forêts, inondations, séismes : types C1 à C10 de seed.py, sans ajout.
AFFICHE = {"14": "14", "1021": "10 21", NUMERO_FORETS: "10 70", "17": "17", "1548": "15 48", "1055": "10 55",
           "3303": "33 03", "1111": "11 11", "1026": "10 26"}
VIES = frozenset({"medical", "noyade", "enfant_seul", "detresse_morale"})  # même si on parle de l'appli
SEULS_AMBIGUS = frozenset({("danger",), ("خطر",), ("نجده",)})
D_ABORD = {"gaz": "sc_gaz", "medical": "sc_medical", "noyade": "sc_noyade", "detresse_morale": "sc_moral"}
AUTRE_SERVICE = ("femmes", "enfance", "securite")  # police, gendarmerie ou numéro dédié avant la Protection civile


@dataclass(frozen=True)
class Danger:
    risque: str | None  # code du type de catastrophe (C1, C2, C4) ou None
    feu: bool
    detresse: bool
    que_faire: bool = False  # « que faire », « je fais quoi », « ماذا أفعل »
    textes: bool = False  # la question cite les textes (« loi », « article », « que dit »)
    familles: tuple[str, ...] = ()  # familles de `urgences.json` reconnues (« gaz », « noyade »…)
    vital: bool = False  # une vie est peut-être menacée : la réponse passe avant tout, pour tous les comptes
    habitation: bool = False  # le feu est dans un bâtiment : consignes « Incendie » en plus

    def questions_de_textes(self) -> bool:
        """« Que dit la loi sur les inondations ? » : une question sur les textes, pas une urgence."""
        return self.textes and not (self.detresse or self.que_faire or self.vital)


@lru_cache(maxsize=1)
def _lexique() -> dict[str, tuple[tuple[str, ...], ...]]:
    section = vocabulaire()["secours_citoyen"]
    return {cle: tuple(tuple(sans_article(m) for m in mots(normaliser(terme))) for terme in termes)
            for cle, termes in section.items() if not cle.startswith("_")}


def _present(jetons: list[str], formes: tuple[tuple[str, ...], ...]) -> bool:
    for forme in formes:
        n = len(forme)
        for i in range(len(jetons) - n + 1):
            if all(j == f or (len(f) >= 5 and not urgences.mot_juste(j) and proche(j, f) is not None)
                   for j, f in zip(jetons[i:i + n], forme)):
                return True
    return False


# « مخطط تنظيم النجدة » est le nom officiel du plan ORSEC (décret 19-59) : ce « النجدة » n'est pas un appel à l'aide.
NOM_DU_PLAN = re.compile(r"\b(?:ال)?(?:تنظيم|مخطط|مخططات) (?:ال)?نجده\b")


def detecter(texte: str) -> Danger | None:
    """Danger ou demande d'aide dite dans la question, sinon None."""
    jetons = [sans_article(m) for m in mots(urgences.sans_neutres(NOM_DU_PLAN.sub(" ", normaliser(texte))))]
    if not jetons:
        return None
    lex = _lexique()
    feu = _present(jetons, lex["feu"])
    risque = None
    if feu:
        risque = "C4" if _present(jetons, lex["foret"]) else None
    elif _present(jetons, lex["C2"]):
        risque = "C2"
    elif _present(jetons, lex["C1"]):
        risque = "C1"
    phrase = urgences.Phrase.lire(texte)
    mots_urgence = urgences.lexique()
    # « danger », « خطر » ou « النجدة » dans une longue phrase n'appellent pas à l'aide (« le risque de… »), sauf si la
    # phrase s'ouvre par « النجدة ! ».
    detresse = jetons[0] == "نجده" or _present(
        jetons, tuple(f for f in lex["detresse"] if len(jetons) <= 4 or f not in SEULS_AMBIGUS))
    textes = _present(jetons, lex["textes"]) or phrase.dit(mots_urgence["textes"])
    que_faire = _present(jetons, lex["que_faire"]) or phrase.dit(mots_urgence["que_faire"])
    familles = () if textes and not detresse else urgences.reperer(phrase)
    if phrase.dit_appli():  # « mon compte est bloqué », « un exercice d'explosion » : pas une urgence
        familles = tuple(f for f in familles if f.vital and f.cle in VIES)
    feu = feu or (not textes and phrase.dit(mots_urgence["feu"]))
    if feu and any(f.cle == "medical" for f in familles) and not _vrai_feu(jetons):
        feu = False  # « elle s'est brûlée avec de l'eau » : une brûlure, pas un incendie
        risque = None if risque == "C4" else risque
    elif feu and risque is None:
        risque = "C4" if _present(jetons, lex["foret"]) else None
    if not feu and risque is None:
        risque = next((f.risque for f in familles if f.risque in ("C1", "C2")), None)
    vital = any(f.vital for f in familles)
    vague = que_faire and not textes and len(jetons) <= 4  # « je fais quoi ? », « واش ندير؟ » : peut-être un danger
    if not (feu or risque or detresse or familles or vague):
        return None
    return Danger(risque=risque, feu=feu, detresse=detresse,
                  que_faire=que_faire, textes=textes,
                  familles=tuple(f.cle for f in familles), vital=vital,
                  habitation=feu and phrase.dit(mots_urgence["habitation"]))


def _vrai_feu(jetons: list[str]) -> bool:
    """Un incendie est dit autrement que par « brûlé » (« feu », « fumée », « flammes », « نار »…)."""
    return _present(jetons, tuple(f for f in _lexique()["feu"] if not f[-1].startswith("brul")))


def pour_tout_compte(danger: Danger) -> bool:
    """Un compte professionnel reçoit aussi les secours d'abord (décision du 20/12) quand il demande de l'aide ou ce
    qu'il faut faire, sauf s'il cite les textes (« que dit la loi sur les séismes » reste une question de textes)."""
    precis = bool(danger.feu or danger.risque or set(danger.familles) - {"vague"})
    return not danger.textes and (danger.detresse or danger.vital or (danger.que_faire and precis))


# ---------------------------------------------------------------------------------------------- pièces de la réponse
def _arabe(texte: str) -> str:
    from app.core.messages_ar import MESSAGES_AR

    return MESSAGES_AR.get(texte, texte)


def _type(db: Session, code: str):
    from app.modules.plans.models import TypeCatastrophe

    return db.scalar(select(TypeCatastrophe).where(TypeCatastrophe.code == code))


def _libelle_type(type_, langue: str) -> str:
    return _arabe(type_.libelle) if langue == "ar" else type_.libelle


def _consignes(type_, langue: str) -> str:
    return _arabe(type_.consignes) if langue == "ar" else type_.consignes


def bloc_appel(langue: str, feu: bool, autres: tuple[str, ...] = (), autres_d_abord: bool = False) -> dict:
    """Fiche « Appeler les secours » avec un bouton par numéro (14 et 10 21, 10 70 pour un feu, et ceux du danger dit)."""
    base = [*APPELS, NUMERO_FORETS] if feu else list(APPELS)
    numeros = list(dict.fromkeys([*autres, *base] if autres_d_abord else [*base, *autres]))
    lignes = [(t(f"u_{n}", langue), AFFICHE[n]) for n in numeros]
    lignes.append((t("sc_appel_detail_titre", langue), t("sc_appel_detail", langue)))
    actions = [{"type": "appeler", "libelle": t("sc_appeler_n", langue, n=AFFICHE[n]), "valeur": f"tel:{n}"}
               for n in numeros]
    return bloc_fiche(t("sc_appel_titre", langue), lignes, actions)


def _commune(db: Session, ctx: Contexte, communes: list[int]) -> Territoire | None:
    if communes:
        territoire = db.get(Territoire, communes[0])
        if territoire is not None and territoire.type == "commune":
            return territoire
    territoire = ctx.user.territoire
    return territoire if territoire is not None and territoire.type == "commune" else None


def _distance_km(a: Territoire, b: Territoire) -> float:
    if None in (a.latitude, a.longitude, b.latitude, b.longitude):
        return math.inf
    la1, lo1, la2, lo2 = map(math.radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def abris(db: Session, ctx: Contexte, communes: list[int], langue: str) -> list[dict]:
    """Sites d'hébergement d'urgence et secours de la commune (ou de la plus proche qui en a), depuis le plan de la
    DPC de Béjaïa : les mêmes que la page « Abris et ressources »."""
    from app.modules.inondation import referentiel as ref

    blocs: list[dict] = []
    commune = _commune(db, ctx, communes)
    page = pages_app.page_pour(ctx.user, "hebergement")
    if commune is None:
        blocs.append(bloc_texte(t("sc_abris_sans_commune", langue)))
    else:
        sites = {c: list(s) for _, c, s in ref.SITES_HEBERGEMENT}
        cible = commune
        if commune.nom not in sites:
            candidates = db.scalars(select(Territoire).where(Territoire.type == "commune",
                                                             Territoire.nom.in_(sorted(sites)))).all()
            proches = sorted(candidates, key=lambda c: _distance_km(commune, c))
            cible = proches[0] if proches and _distance_km(commune, proches[0]) < math.inf else None
            blocs.append(bloc_texte(t("sc_abris_ailleurs", langue, commune=commune.nom,
                                      proche=cible.nom if cible else "—")))
        if cible is not None:
            lignes = [[s] for s in sites.get(cible.nom, [])]
            blocs.append(bloc_tableau(t("sc_abris_titre", langue, commune=cible.nom), [t("sc_col_site", langue)],
                                      lignes, langue, lien=pages_app.lien(page) if page else None))
        secours = [n for n, c in [*ref.UNITES_PROTECTION_CIVILE, *ref.ETABLISSEMENTS_SANTE] if c == commune.nom]
        if secours:
            blocs.append(bloc_texte(t("sc_secours_proches", langue, commune=commune.nom, liste=", ".join(secours))))
        blocs.append(bloc_texte(t("sc_abris_source", langue)))
    if page is not None:
        blocs.append(bloc_lien(t("sc_lien_abris", langue), pages_app.lien(page)))
    return blocs


def _plans_reels(db: Session, commune: Territoire | None) -> list:
    if commune is None:
        return []
    from app.modules.plans.service import PlanService

    return [p for p in PlanService(db).plans_de_commune(commune) if not p.exercice]


def repondre(db: Session, ctx: Contexte, danger: Danger, communes: list[int], langue: str) -> Reponse:
    """Numéros d'abord, puis le plan déclenché sur la commune, les consignes, les abris et les numéros utiles."""
    from app.modules.assistant_ia.base import lecteurs

    sujet = {**lecteurs.sujet_vide(), "famille": "secours", "communes": list(communes), "risque": danger.risque,
             "feu": danger.feu, "secours": list(danger.familles), "habitation": danger.habitation}
    reponse = Reponse(requete={"lecteur": "secours", "sujet": sujet})
    familles = [f for f in map(urgences.famille, danger.familles) if f is not None]
    cles = {f.cle for f in familles}
    for cle, texte in D_ABORD.items():
        if cle in cles:
            reponse.ajouter(bloc_texte(t(texte, langue)))
    autre_service = bool(cles) and cles <= set(AUTRE_SERVICE) and not (danger.feu or danger.risque)
    if autre_service:
        reponse.ajouter(bloc_texte(t("sc_police", langue)))
    else:
        reponse.ajouter(bloc_texte(t("sc_appel", langue)))
    reponse.ajouter(bloc_appel(langue, danger.feu, tuple(n for f in familles for n in f.numeros), autre_service))
    if danger.feu:
        reponse.ajouter(bloc_texte(t("sc_feu_foret", langue)))

    commune = _commune(db, ctx, communes)
    plans = _plans_reels(db, commune)
    codes = [danger.risque] if danger.risque else []
    for plan in plans:
        reponse.ajouter(bloc_texte(t("sc_plan", langue, commune=commune.nom,
                                     type=_libelle_type(plan.type_ref, langue))))
        if plan.type_code not in codes:
            codes.append(plan.type_code)
    if not codes and danger.feu:
        codes.append("C4")
    codes.extend(f.risque for f in familles if f.risque and f.risque not in codes)
    codes = list(dict.fromkeys(codes))
    rubriques = [c for f in familles for c in f.consignes]
    if danger.habitation:
        rubriques.insert(0, "incendie")
    if danger.risque == "C1" and not cles & {"decombres", "terrain"}:
        rubriques.insert(0, "seisme")  # pendant la secousse, avant les consignes d'après
    for rubrique in dict.fromkeys(rubriques):
        (titre_fr, titre_ar), lignes = urgences.CONSIGNES[rubrique]
        entete = t("sc_gestes", langue, type=titre_ar if langue == "ar" else titre_fr)
        reponse.ajouter(bloc_texte("\n".join([entete, *(f"- {ar if langue == 'ar' else fr}" for fr, ar in lignes)])))
    for code in codes:
        type_ = _type(db, code)
        if type_ is not None and type_.consignes:
            entete = t("sc_gestes", langue, type=_libelle_type(type_, langue))
            reponse.ajouter(bloc_texte(f"{entete}\n{_consignes(type_, langue)}"))
    # Les abris servent à qui doit partir de chez lui, pas à qui a un blessé ou une fuite de gaz devant lui.
    if danger.feu or danger.risque or danger.detresse or plans or any(f.abris for f in familles):
        reponse.ajouter(bloc_texte(t("sc_evacuation", langue)))
        for bloc in abris(db, ctx, communes, langue):
            reponse.ajouter(bloc)
    urgence = lecteurs.lire_urgence(db, ctx, sujet, langue)
    reponse.blocs.extend(urgence.blocs)
    pages = {p.chemin: p for p in pages_app.pages_du_compte(ctx.user)}
    for chemin, cle in (("/signaler", "sc_lien_signaler"), ("/consignes", "sc_lien_consignes")):
        if chemin in pages:
            reponse.ajouter(bloc_lien(t(cle, langue), pages_app.lien(pages[chemin])))
    reponse.total = len(reponse.blocs)
    return reponse


def lire_secours(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    """« Afficher à nouveau » d'une réponse de secours (le sujet garde le risque, le feu et la commune)."""
    connues = tuple(c for c in sujet.get("secours") or [] if isinstance(c, str) and urgences.famille(c) is not None)
    danger = Danger(risque=sujet.get("risque") if sujet.get("risque") in RISQUES else None,
                    feu=bool(sujet.get("feu")), detresse=not connues, familles=connues,
                    habitation=bool(sujet.get("habitation")))
    return repondre(db, ctx, danger, [c for c in sujet.get("communes", []) if isinstance(c, int)], langue)


def lire_abris(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    """Abris pour un compte du public (« il y a des abris à El Kseur ? ») : sites du plan de la DPC, numéros d'appel."""
    from app.modules.assistant_ia.base.lecteurs import _requete

    reponse = Reponse(requete=_requete("hebergement", sujet))
    for bloc in abris(db, ctx, [c for c in sujet.get("communes", []) if isinstance(c, int)], langue):
        reponse.ajouter(bloc)
    reponse.ajouter(bloc_texte(t("sc_appel", langue)))
    reponse.total = len(reponse.blocs)
    return reponse


def rappel_public(role: str, langue: str) -> str:
    """Ligne ajoutée à toute réponse de l'IA, à tout refus et à toute panne pour un compte du public : jamais un refus
    sans le 14 et le 10 21, même si le danger n'a pas été reconnu."""
    return t("sc_appel", langue) if role in ROLES_PUBLIC else ""
