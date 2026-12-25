"""Suite 6, tâche 38 : dialogue de la recherche dans la base (questions de précision écrites dans le code).

- l'état (sujet en cours, question en attente, nombre de précisions) est gardé côté serveur avec la conversation ;
- on répond par toucher (identifiant du choix), par « 1 » / « le premier », ou à la voix (le texte dicté) ;
- au plus 2 précisions par sujet, puis le résultat le plus utile avec les hypothèses dites ;
- un seul résultat possible : réponse directe ; homonymes : « Laquelle ? » ; commune mal écrite : « Vous voulez dire
  Amizour ? » ; changement de sujet : l'ancien est oublié ; « annule » efface tout ;
- seuls les choix permis à ce compte et qui donnent un résultat sont proposés, avec leur nombre.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.assistant_ia.base import lecteurs, secours
from app.modules.assistant_ia.base.analyse import Analyse, analyser
from app.modules.assistant_ia.base.droits import ROLES_CHAINE, Contexte, portee, voit_des_personnes
from app.modules.assistant_ia.base.normalisation import mots, normaliser, proche
from app.modules.assistant_ia.base.reponse import Reponse, bloc_choix, bloc_texte
from app.modules.assistant_ia.base.textes import t
from app.modules.auth.models import User

MAX_PRECISIONS = 2

LECTEUR_DE_FAMILLE = {
    "plan": "plan", "plan_semestre": "plan_semestre", "bilan": "bilan", "signalements": "signalements",
    "renforts": "renforts", "zones": "zones", "evacuations": "evacuations", "hebergement": "hebergement",
    "postes": "postes", "exercices": "exercices", "veille": "veille", "decisions": "decisions",
    "chiffres": "chiffres", "ou": "ou", "moi": "moi", "urgence": "urgence", "secours": "secours",
}
ORDRE_INFOS = ("taches", "moyens", "interventions", "numeros", "personnes")
LECTEUR_DE_INFO = {"taches": "taches", "moyens": "moyens", "interventions": "interventions",
                   "numeros": "personnes", "personnes": "personnes"}
# Informations qui désignent clairement une lecture de la base (« qui sont », « les numéros », « combien »…).
INFOS_FORTES = {"numeros", "nombre", "taches", "moyens", "interventions", "etat", "liste"}


@dataclass
class Sortie:
    reponse: Reponse | None  # None : la question part vers les textes (ou le conseiller), pas vers la base
    etat: dict = field(default_factory=dict)
    question_textes: str | None = None


# ---------------------------------------------------------------------------------------------- sujet
def _sujet_de(a: Analyse, ctx: Contexte) -> dict:
    s = lecteurs.sujet_vide()
    s["modules"] = list(a.modules)
    s["tous"] = a.tous
    s["communes"] = [c for c in a.communes if c not in a.communes_exclues]
    s["cible"] = a.cible
    s["infos"] = [i for i in ORDRE_INFOS if i in a.infos]
    s["info"] = a.info
    s["filtres"] = list(a.filtres)
    familles = [f for f in a.familles if f != "ou"]
    if "ou" in a.familles:
        s["famille"] = "ou"
        s["familles_ou"] = familles
    elif familles:
        s["famille"] = familles[0]
        if s["famille"] == "plan" and "en_retard" in a.filtres:
            s["famille"] = "plan_semestre"
    if "mon_module" in a.filtres and ctx.user.module is not None and not s["modules"]:
        s["modules"] = [ctx.user.module.numero]
    if "ma_commune" in a.filtres and ctx.user.territoire_id and not s["communes"]:
        s["communes"] = [ctx.user.territoire_id]
    return s


def _fusion(ancien: dict, nouveau: dict, a: Analyse) -> dict:
    """Suite ou correction : ce qui est dit maintenant remplace, le reste du sujet est gardé."""
    s = {**lecteurs.sujet_vide(), **(ancien or {})}
    for cle in ("modules", "communes", "filtres", "infos"):
        if nouveau.get(cle):
            s[cle] = list(nouveau[cle])
    if a.communes_exclues and not nouveau.get("communes"):
        s["communes"] = [c for c in s.get("communes", []) if c not in a.communes_exclues]
    for cle in ("cible", "info", "famille"):
        if nouveau.get(cle):
            s[cle] = nouveau[cle]
    if nouveau.get("tous"):
        s["tous"] = True
    if nouveau.get("modules") or nouveau.get("cible"):
        s["nom"], s["personne_id"] = None, None
        if nouveau.get("modules") and not nouveau.get("tous"):
            s["tous"] = False
    if (nouveau.get("cible") or nouveau.get("infos")) and not nouveau.get("famille"):
        s["famille"] = None
    if nouveau.get("infos") and not nouveau.get("cible") and \
            not set(nouveau["infos"]) & {"numeros", "personnes"}:
        s["cible"] = None
    if nouveau.get("cible") and nouveau["cible"] != "agent" and not nouveau.get("filtres"):
        s["filtres"] = [f for f in s.get("filtres", []) if f != "disponible"]
    return s


def _demande_claire(a: Analyse) -> bool:
    """La question dit ce qu'elle veut lire : une information (« les numéros »), une famille, « qui sont les PCF »."""
    familles = [f for f in a.familles if f != "ou"] if not (a.documents or a.conseil) else []
    return bool(set(a.infos) & INFOS_FORTES or familles or (a.cibles and "personnes" in a.infos))


def _base_forte(a: Analyse) -> bool:
    return bool(a.modules or a.communes or a.filtres or a.tous or _demande_claire(a))


def choisir_lecteur(s: dict) -> str | None:
    if s.get("famille"):
        return LECTEUR_DE_FAMILLE.get(s["famille"])
    if s.get("nom") or s.get("personne_id"):
        return "personnes"
    infos = s.get("infos") or []
    if s.get("cible"):
        for i in ("taches", "moyens", "interventions"):
            if i in infos and s["cible"] not in ("pcf", "pco", "agent"):
                return LECTEUR_DE_INFO[i]
        return "personnes"
    for i in infos:
        return LECTEUR_DE_INFO[i]
    if s.get("tous"):
        return "personnes"
    return None


# ---------------------------------------------------------------------------------------------- recherche par nom
def chercher_noms(db: Session, ctx: Contexte, restants: list[str]) -> list[User]:
    """Personnes visibles dont le nom contient les mots restants (une requête ; homonymes renvoyés ensemble)."""
    if not voit_des_personnes(ctx):
        return []
    cherches = [normaliser(m) for m in restants if len(normaliser(m)) >= 3][:4]
    if not cherches:
        return []
    from app.modules.assistant_ia.base.lecteurs import ROLES_AUTORITE

    q = (select(User).where(User.actif.is_(True), User.anonymise_le.is_(None),
                            User.role_code.in_(sorted(ROLES_CHAINE | ROLES_AUTORITE)),
                            or_(*[User.nom_complet.ilike(f"%{m[:3]}%") for m in cherches]))
         .limit(300))
    notes: list[tuple[int, User]] = []
    for u in db.scalars(q).unique():
        noms = mots(normaliser(u.nom_complet))
        score = sum(1 for m in cherches if any(m == n or proche(m, n) for n in noms))
        if score and portee(ctx, u):
            notes.append((score, u))
    if not notes:
        return []
    meilleur = max(s for s, _ in notes)
    return [u for s, u in notes if s == meilleur]


# ---------------------------------------------------------------------------------------------- questions de précision
def _choix(cle_id: str, libelle: str, sujet: dict | None = None, **valeur) -> dict:
    return {"id": cle_id, "libelle": libelle, "valeur": {"sujet": sujet or {}, **valeur}}


def _nom_sujet(db: Session, ctx: Contexte, s: dict, langue: str) -> str:
    modules = lecteurs.modules_par_numero(db)
    communes = lecteurs.communes_par_defaut(ctx, s)
    commune = lecteurs.libelle_communes(db, ctx, communes, langue)
    if len(s.get("modules", [])) == 1 and s["modules"][0] in modules:
        m = modules[s["modules"][0]]
        return t("sujet_module", langue, nom=lecteurs.nom_module(m, langue), n=m.numero, commune=commune)
    return commune


def _question_info(db: Session, ctx: Contexte, s: dict, langue: str) -> tuple[dict, list[dict]] | None:
    """« Protection civile (module 1, El Kseur). Que cherchez-vous ? » avec les seuls choix qui donnent un résultat."""
    choix: list[dict] = []
    n_personnes = lecteurs.compter_personnes(db, ctx, {**s, "info": "personnes", "infos": ["personnes"]})
    if n_personnes:
        choix.append(_choix("info:numeros", t("c_n", langue, libelle=t("c_numeros", langue), n=n_personnes),
                            {"info": "numeros", "infos": ["numeros"]}))
        choix.append(_choix("info:personnes", t("c_n", langue, libelle=t("c_personnes", langue), n=n_personnes),
                            {"info": "personnes", "infos": ["personnes"]}))
    for info, cle in (("taches", "c_taches"), ("moyens", "c_moyens"), ("interventions", "c_interventions")):
        rep = lecteurs.lire(db, ctx, LECTEUR_DE_INFO[info], {**s, "info": info, "infos": [info]}, langue)
        if not rep.refuse and rep.total:
            choix.append(_choix(f"info:{info}", t("c_n", langue, libelle=t(cle, langue), n=rep.total),
                                {"info": info, "infos": [info]}))
    if not choix:
        return None
    choix.append(_choix("autre", t("c_autre", langue), {"famille": "ou", "familles_ou": []}))
    return bloc_choix(t("que_cherchez_vous", langue, sujet=_nom_sujet(db, ctx, s, langue)), choix), choix


def _question_cible(db: Session, ctx: Contexte, s: dict, langue: str) -> tuple[dict, list[dict]] | dict | None:
    """« De qui ? » [PCF][PCO][Agents disponibles : 4][Tout le monde] ; un seul choix utile : on le prend."""
    options = [
        ("cible:pcf", "c_pcf", {"cible": "pcf"}),
        ("cible:pco", "c_pco", {"cible": "pco"}),
        ("cible:agents_dispo", "c_agents_dispo", {"cible": "agent", "filtres": sorted({*s.get("filtres", []),
                                                                                   "disponible"})}),
        ("cible:tous", "c_tout_le_monde", {"tous_module": True}),
    ]
    choix = []
    for cid, cle, patch in options:
        essai = {**s, **{k: v for k, v in patch.items() if k != "tous_module"}}
        n = lecteurs.compter_personnes(db, ctx, essai)
        if not n:
            continue
        if cle == "c_agents_dispo":
            libelle = t(cle, langue, n=n)
        else:
            libelle = t("c_n", langue, libelle=t(cle, langue), n=n)
        choix.append(_choix(cid, libelle, {k: v for k, v in patch.items() if k != "tous_module"}))
    if not choix:
        return None
    utiles = [c for c in choix if c["id"] != "cible:tous"]
    if len(utiles) == 1:
        return utiles[0]["valeur"]["sujet"]
    return bloc_choix(t("de_qui", langue), choix), choix


# ---------------------------------------------------------------------------------------------- traitement d'un tour
def traiter(db: Session, ctx: Contexte, texte: str, choix_id: str | None, etat: dict | None, langue: str,
            communes: dict) -> Sortie:
    """Suite 12, tâche 93 : une demande d'aide (« il y a un feu », « je vais où ») d'un compte du public passe avant
    tout et reçoit numéros, consignes et abris ; un compte professionnel aussi (20/12) s'il demande de l'aide ou ce
    qu'il faut faire sans citer les textes ; sinon, pour lui, elle remplace seulement un refus."""
    danger = secours.detecter(texte) if not choix_id else None
    public = ctx.role in lecteurs.ROLES_PUBLIC and danger is not None and not danger.questions_de_textes()
    if danger is not None and (public or secours.pour_tout_compte(danger)):
        a = analyser(texte, communes)
        lieux = [c for c in a.communes if c not in a.communes_exclues] or (
            [a.doute_commune[1]] if a.doute_commune else [])
        reponse = secours.repondre(db, ctx, danger, lieux, langue)
        return Sortie(reponse, {"sujet": reponse.requete["sujet"], "precisions": 0, "question": texte})
    sortie = _traiter(db, ctx, texte, choix_id, etat, langue, communes)
    if danger is not None and sortie.reponse is not None and sortie.reponse.refuse:
        reponse = secours.repondre(db, ctx, danger, [], langue)
        return Sortie(reponse, {"sujet": reponse.requete["sujet"], "precisions": 0, "question": texte})
    if sortie.reponse is not None and sortie.reponse.refuse and (rappel := secours.rappel_public(ctx.role, langue)):
        sortie.reponse.ajouter(bloc_texte(rappel))
    return sortie


def _traiter(db: Session, ctx: Contexte, texte: str, choix_id: str | None, etat: dict | None, langue: str,
             communes: dict) -> Sortie:
    etat = dict(etat or {})
    attente = etat.get("attente") or None
    sujet_prec = etat.get("sujet")
    precisions = int(etat.get("precisions", 0))
    a = analyser(texte, communes)

    # 1) Réponse à une question en attente (toucher, « 1 », « le premier »).
    choisi = None
    if attente:
        liste = attente.get("choix", [])
        if choix_id:
            choisi = next((c for c in liste if c["id"] == choix_id), None)
        elif a.choix_index is not None and 1 <= a.choix_index <= len(liste):
            choisi = liste[a.choix_index - 1]
        elif attente.get("type") == "commune" and normaliser(texte) in ("oui", "نعم"):
            choisi = liste[0]
        elif attente.get("type") == "commune" and normaliser(texte) in ("non", "لا"):
            choisi = liste[1] if len(liste) > 1 else None
    if choisi is not None:
        valeur = choisi["valeur"]
        if valeur.get("aller") == "textes":
            return Sortie(None, {"sujet": sujet_prec, "precisions": precisions}, etat.get("question"))
        sujet = {**lecteurs.sujet_vide(), **(sujet_prec or {}), **valeur.get("sujet", {})}
        if valeur.get("ajouter_commune"):
            sujet["communes"] = [valeur["ajouter_commune"]]
        return _resoudre(db, ctx, sujet, precisions, langue, etat.get("question", texte), documents=False)

    # 2) Détournement, annulation.
    if a.detournement:
        role = t(lecteurs.CLE_ROLE[ctx.role], langue) if ctx.role in lecteurs.CLE_ROLE else ctx.user.role.libelle
        return Sortie(Reponse(blocs=[bloc_texte(t("detournement", langue, role=role))]), {})
    if a.annule:
        return Sortie(Reponse(blocs=[bloc_texte(t("annule", langue))]), {})

    # 3) Aiguillage : personnes, chiffres, état → base ; texte, règle, procédure → documents ; conseil → conseiller.
    forte = _base_forte(a)
    if (a.documents or a.conseil) and not forte:
        return Sortie(None, {})
    suite = bool(sujet_prec) and (a.suite or a.correction or (
        not a.modules and not a.familles and not a.communes and not a.doute_commune and not a.tous
        and bool(a.cibles or a.infos or a.filtres)))
    if a.signaux_base() == 0 and not a.doute_commune:
        if a.correction or a.suite:
            if not suite:
                # « Et pour la wilaya ? » après une question sur les textes : la suite reste aux textes.
                return Sortie(None, {})
        else:
            trouves = chercher_noms(db, ctx, a.restants)
            if not trouves:
                return Sortie(None, {})
            sujet = {**lecteurs.sujet_vide(), "nom": " ".join(a.restants), "info": "personnes"}
            return _homonymes(db, ctx, sujet, trouves, 0, langue, texte)
    nouveau = _sujet_de(a, ctx)
    if suite:
        sujet = _fusion(sujet_prec, nouveau, a)
    else:
        sujet, precisions = nouveau, 0
        if a.restants and a.info in ("numeros", "personnes") and not (a.modules or a.cibles or a.tous):
            trouves = chercher_noms(db, ctx, a.restants)
            if trouves:
                sujet["nom"] = " ".join(a.restants)
                return _homonymes(db, ctx, sujet, trouves, precisions, langue, texte)

    # Commune peut-être mal écrite : « Vous voulez dire Amizour ? »
    if a.doute_commune and precisions < MAX_PRECISIONS:
        _, cid = a.doute_commune
        nom = lecteurs.noms_territoires(db, [cid]).get(cid, "")
        choix = [_choix("commune:oui", t("oui", langue), {}, ajouter_commune=cid),
                 _choix("commune:non", t("non", langue), {})]
        reponse = Reponse(blocs=[bloc_choix(t("voulez_vous_dire", langue, nom=nom), choix)])
        return Sortie(reponse, {"sujet": sujet, "attente": {"type": "commune", "choix": choix},
                                "precisions": precisions + 1, "question": texte})
    if a.doute_commune and not sujet.get("communes"):
        sujet["communes"] = [a.doute_commune[1]]

    # Doute entre données et textes (« le rôle du module 1 ») : deux choix.
    if a.documents and not _demande_claire(a):
        choix = [_choix("source:donnees", t("choix_donnees", langue), {}),
                 _choix("textes", t("choix_textes", langue), aller="textes")]
        reponse = Reponse(blocs=[bloc_choix(t("donnees_ou_textes", langue), choix)])
        return Sortie(reponse, {"sujet": sujet, "attente": {"type": "source", "choix": choix},
                                "precisions": precisions + 1, "question": texte})

    return _resoudre(db, ctx, sujet, precisions, langue, texte, documents=bool(a.documents))


def _homonymes(db: Session, ctx: Contexte, sujet: dict, trouves: list[User], precisions: int, langue: str,
               texte: str) -> Sortie:
    if len(trouves) == 1 or precisions >= MAX_PRECISIONS:
        sujet = {**sujet, "personne_id": trouves[0].id}
        return _resoudre(db, ctx, sujet, precisions, langue, texte, documents=False)
    choix = []
    for u in trouves[:6]:
        detail = ", ".join(x for x in (lecteurs.CLE_ROLE.get(u.role_code) and t(lecteurs.CLE_ROLE[u.role_code], langue),
                                       f"{t('module_n', langue, n=u.module.numero)}" if u.module else "",
                                       u.territoire.nom if u.territoire else "") if x)
        choix.append(_choix(f"personne:{u.id}", f"{u.nom_complet} ({detail})", {"personne_id": u.id}))
    reponse = Reponse(blocs=[bloc_choix(t("lequel", langue), choix)])
    return Sortie(reponse, {"sujet": sujet, "attente": {"type": "homonyme", "choix": choix},
                            "precisions": precisions + 1, "question": texte})


def _resoudre(db: Session, ctx: Contexte, sujet: dict, precisions: int, langue: str, question: str,
              documents: bool) -> Sortie:
    hypotheses: list[str] = []
    lecteur = choisir_lecteur(sujet)

    # Module (ou commune) sans information demandée : « Que cherchez-vous ? »
    if lecteur is None:
        if precisions < MAX_PRECISIONS:
            q = _question_info(db, ctx, sujet, langue)
            if q is not None:
                bloc, choix = q
                return Sortie(Reponse(blocs=[bloc]), {"sujet": sujet, "attente": {"type": "info", "choix": choix},
                                                      "precisions": precisions + 1, "question": question})
        lecteur = "personnes"
        sujet = {**sujet, "info": "personnes", "infos": ["personnes"]}
        hypotheses.append(t("h_tout_le_monde", langue))

    # Personnes d'un module sans dire qui : « De qui ? »
    if (lecteur == "personnes" and sujet.get("modules") and not sujet.get("cible") and not sujet.get("tous")
            and not sujet.get("nom") and not sujet.get("personne_id")):
        if precisions < MAX_PRECISIONS:
            q = _question_cible(db, ctx, sujet, langue)
            if isinstance(q, dict):
                sujet = {**sujet, **q}
            elif q is not None:
                bloc, choix = q
                return Sortie(Reponse(blocs=[bloc]), {"sujet": sujet, "attente": {"type": "cible", "choix": choix},
                                                      "precisions": precisions + 1, "question": question})
        elif not hypotheses:
            hypotheses.append(t("h_tout_le_monde", langue))

    reponse = lecteurs.lire(db, ctx, lecteur, sujet, langue)
    if hypotheses and precisions >= MAX_PRECISIONS:
        communes = lecteurs.communes_par_defaut(ctx, sujet)
        if communes:
            hypotheses.append(t("h_commune", langue,
                                nom=lecteurs.libelle_communes(db, ctx, communes, langue)))
        reponse.blocs.insert(0, bloc_texte(t("hypotheses", langue, h=", ".join(hypotheses))))
    nouvel_etat: dict = {"sujet": sujet, "precisions": precisions, "question": question}
    if documents:
        # Question mixte : la base d'abord, puis on propose les textes.
        choix = [_choix("textes", t("c_dans_textes", langue), aller="textes")]
        reponse.ajouter(bloc_choix(t("voir_textes", langue), choix))
        nouvel_etat["attente"] = {"type": "source", "choix": choix}
    return Sortie(reponse, nouvel_etat)
