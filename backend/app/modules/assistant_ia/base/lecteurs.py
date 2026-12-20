"""Suite 6, tâche 38 : fonctions de lecture écrites à la main, une par famille de questions.

Règles :
- l'utilisateur connecté est toujours passé en paramètre (via `Contexte`) ; aucune requête, aucun nom de table, aucun
  filtre ne vient d'un modèle ni du navigateur : le « sujet » ne contient que des numéros de module, des identifiants
  de commune lus dans la base, et des codes tirés d'une liste fermée ;
- mêmes droits qu'à l'écran : on réutilise les services des écrans (`InterventionService.list_for`,
  `MoyenService.list_for`, `PlanService.actifs`, `EvacuationService.lister`…) et leurs permissions ;
- rien d'inventé : donnée absente → « Pas enregistré dans l'application » et qui peut la saisir ; donnée interdite →
  « Pas accessible avec ce compte », sans dire si elle existe ;
- exercice et réel jamais mélangés : chaque ligne d'exercice porte la mention « EXERCICE ».
- lecture seule : aucune fonction ne modifie la base.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.exceptions import PermissionDeniedError
from app.modules.assistant_ia.base import pages as pages_app
from app.modules.assistant_ia.base.droits import (
    COMPLET,
    NOM,
    ROLES_CHAINE,
    Contexte,
    portee,
    voit_des_personnes,
)
from app.modules.assistant_ia.base.reponse import (
    Reponse,
    action_appeler,
    action_ouvrir,
    bloc_fiche,
    bloc_lien,
    bloc_tableau,
    bloc_texte,
    date_locale,
    maintenant,
    pas_accessible,
    pas_enregistre,
)
from app.modules.assistant_ia.base.textes import etat, t
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire

ROLE_DE_CIBLE = {
    "pcf": RoleCode.DIRECTEUR_MODULE.value,
    "pco": RoleCode.RESPONSABLE_MODULE.value,
    "agent": RoleCode.AGENT_MODULE.value,
    "papc": RoleCode.PRESIDENT_APC.value,
    "wali": RoleCode.WALI.value,
    "sg": RoleCode.SECRETAIRE_GENERAL.value,
}
CLE_ROLE = {
    RoleCode.DIRECTEUR_MODULE.value: "role_pcf", RoleCode.RESPONSABLE_MODULE.value: "role_pco",
    RoleCode.AGENT_MODULE.value: "role_agent", RoleCode.PRESIDENT_APC.value: "role_papc",
    RoleCode.WALI.value: "role_wali", RoleCode.SECRETAIRE_GENERAL.value: "role_sg",
    RoleCode.MINISTRE.value: "role_ministre", RoleCode.ADMIN.value: "role_admin",
}
ORDRE_ROLE = {RoleCode.DIRECTEUR_MODULE.value: 0, RoleCode.RESPONSABLE_MODULE.value: 1, RoleCode.AGENT_MODULE.value: 2,
              RoleCode.PRESIDENT_APC.value: 3, RoleCode.SECRETAIRE_GENERAL.value: 4, RoleCode.WALI.value: 5}
# Suite 12, tâche 93 : comptes du public (même liste que base/secours.py).
ROLES_PUBLIC = {RoleCode.CITOYEN.value, RoleCode.SANS_ROLE.value}
ROLES_AUTORITE = {RoleCode.PRESIDENT_APC.value, RoleCode.SECRETAIRE_GENERAL.value, RoleCode.WALI.value}

# Numéros d'urgence déjà affichés par l'application (frontend, page citoyenne « Numéros utiles », ContactsPage.tsx).
# Un test vérifie que chacun y figure : rien n'est ajouté ici qui n'y soit pas.
NUMEROS_URGENCE = ("14", "1021", "17", "1548", "1055", "1070", "3303", "1111", "1026")


def sujet_vide() -> dict:
    return {"modules": [], "tous": False, "communes": [], "cible": None, "info": None, "famille": None,
            "filtres": [], "nom": None, "personne_id": None}


# ---------------------------------------------------------------------------------------------- utilitaires
def modules_par_numero(db: Session) -> dict[int, Module]:
    return {m.numero: m for m in db.scalars(select(Module))}


def nom_module(module: Module | None, langue: str) -> str:
    if module is None:
        return ""
    if langue == "ar" and module.nom_arabe:
        return module.nom_arabe
    return module.nom


def noms_territoires(db: Session, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    return dict(db.execute(select(Territoire.id, Territoire.nom).where(Territoire.id.in_(ids))).all())


def communes_par_defaut(ctx: Contexte, sujet: dict) -> list[int]:
    """Commune nommée dans la question, sinon celle du compte quand c'est une commune (hypothèse dite dans le titre)."""
    if sujet.get("communes"):
        return list(sujet["communes"])
    territoire = ctx.user.territoire
    if territoire is not None and territoire.type == "commune":
        return [territoire.id]
    return []


def libelle_communes(db: Session, ctx: Contexte, ids: list[int], langue: str) -> str:
    if not ids:
        return ctx.user.territoire.nom if ctx.user.territoire is not None else t("commune_inconnue", langue)
    noms = noms_territoires(db, ids)
    return ", ".join(noms.get(i, "") for i in ids)


def _lien(ctx: Contexte, *familles: str) -> str | None:
    page = pages_app.page_pour(ctx.user, *familles)
    return pages_app.lien(page) if page else None


def _ligne_exercice(exercice: bool, langue: str) -> str:
    return t("exercice", langue) if exercice else ""


def _requete(lecteur: str, sujet: dict) -> dict:
    return {"lecteur": lecteur, "sujet": sujet}


def _tableau(ctx: Contexte, lecteur: str, sujet: dict, langue: str, titre: str, colonnes: list[str],
             lignes: list[list[str]], familles: tuple[str, ...], vide: str | None = None,
             exercice: bool = False) -> Reponse:
    """Liste (total + 10 premières + « Voir tout ») ou « pas enregistré » quand la liste autorisée est vide."""
    reponse = Reponse(requete=_requete(lecteur, sujet), total=len(lignes), exercice=exercice)
    if not lignes:
        if vide:
            return Reponse(blocs=pas_enregistre(langue, vide).blocs, total=0, requete=_requete(lecteur, sujet))
        return reponse.ajouter(bloc_texte(f"{titre}\n{t('aucun', langue)}"))
    return reponse.ajouter(bloc_tableau(titre, colonnes, lignes, langue, _lien(ctx, *familles)))


def _appel(service_call: Callable[[], list]) -> list | None:
    """Appelle un service d'écran ; None si l'écran refuse ce compte (même droit qu'à l'écran)."""
    try:
        return service_call()
    except PermissionDeniedError:
        return None


# ---------------------------------------------------------------------------------------------- personnes
def _telephones(u: User) -> list[str]:
    return [n for n in (u.telephone, u.telephone2) if n]


def _texte_telephone(u: User, niveau: str, langue: str) -> str:
    if niveau != COMPLET:
        return t("numero_non_accessible", langue)
    numeros = _telephones(u)
    return " / ".join(numeros) if numeros else t("sans_numero", langue)


def _fonction(u: User, langue: str) -> str:
    return t(CLE_ROLE.get(u.role_code, "role_agent"), langue)


def _categorie_visible(ctx: Contexte, role: str, module_id: int | None, territoire_id: int | None) -> bool:
    """Le compte pourrait-il voir quelqu'un de cette catégorie ? (décide « pas enregistré » ou « pas accessible »)."""
    fictif = User(id=-1, role_code=role, module_id=module_id, territoire_id=territoire_id)
    return portee(ctx, fictif) is not None


def lire_personnes(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    if not voit_des_personnes(ctx):
        return pas_accessible(langue)
    modules = modules_par_numero(db)
    module_ids = [modules[n].id for n in sujet.get("modules", []) if n in modules]
    cible = sujet.get("cible")
    if cible:
        roles = [ROLE_DE_CIBLE[cible]]
    elif module_ids or sujet.get("tous"):
        roles = sorted(ROLES_CHAINE)
    else:
        roles = sorted(ROLES_CHAINE | ROLES_AUTORITE)
    communes = communes_par_defaut(ctx, sujet)
    if cible == "wali" or ((sujet.get("nom") or sujet.get("personne_id")) and not sujet.get("communes")):
        communes = []
    q = select(User).where(User.actif.is_(True), User.anonymise_le.is_(None), User.role_code.in_(roles))
    if module_ids and set(roles) <= ROLES_CHAINE:
        q = q.where(User.module_id.in_(module_ids))
    if communes and cible not in ("wali",):
        q = q.where(User.territoire_id.in_(communes))
    if "disponible" in sujet.get("filtres", []) and roles == [RoleCode.AGENT_MODULE.value]:
        q = q.where(User.disponible.is_(True))
    if sujet.get("personne_id"):
        q = q.where(User.id == sujet["personne_id"])
    elif sujet.get("nom"):
        q = q.where(User.nom_complet.ilike(f"%{sujet['nom']}%"))
    rows = list(db.scalars(q).unique())
    visibles = [(u, n) for u in rows if (n := portee(ctx, u))]
    visibles.sort(key=lambda p: (p[0].module.numero if p[0].module else 99, ORDRE_ROLE.get(p[0].role_code, 9),
                                 p[0].nom_complet))
    requete = _requete("personnes", sujet)
    commune_txt = libelle_communes(db, ctx, communes, langue)
    info = sujet.get("info")

    # « Les directeurs des 13 modules » : une ligne par module, y compris ceux qui n'ont personne d'enregistré.
    par_module = sujet.get("tous") and cible in ("pcf", "pco") and not sujet.get("nom")
    if par_module:
        return _personnes_par_module(db, ctx, sujet, langue, visibles, modules, communes, commune_txt, roles[0])

    if not visibles:
        if rows:
            return pas_accessible(langue)
        territoire = communes[0] if communes else ctx.user.territoire_id
        module_id = module_ids[0] if module_ids else ctx.user.module_id
        if any(_categorie_visible(ctx, r, module_id, territoire) for r in roles):
            reponse = pas_enregistre(langue, "personne_vide_qui")
            reponse.requete = requete
            return reponse
        return pas_accessible(langue)

    if len(visibles) == 1 and not sujet.get("tous"):
        u, niveau = visibles[0]
        return _fiche_personne(ctx, u, niveau, langue, requete)

    titre = t("titre_liste_personnes", langue, quoi=_quoi(cible, sujet, langue), commune=commune_txt)
    avec_numero = info == "numeros"
    avec_module = len({u.module_id for u, _ in visibles}) > 1
    colonnes = ([t("col_module", langue)] if avec_module else []) + [t("col_nom", langue), t("col_fonction", langue),
                                                                    t("col_commune", langue)]
    if avec_numero:
        colonnes.append(t("col_telephone", langue))
    lignes = []
    for u, niveau in visibles:
        ligne = ([t("module_n", langue, n=u.module.numero) if u.module else ""] if avec_module else []) + [
            u.nom_complet, _fonction(u, langue), u.territoire.nom if u.territoire else ""]
        if avec_numero:
            ligne.append(_texte_telephone(u, niveau, langue))
        lignes.append(ligne)
    reponse = Reponse(requete=requete, total=len(lignes))
    return reponse.ajouter(bloc_tableau(titre, colonnes, lignes, langue, _lien(ctx, "personnes")))


def _quoi(cible: str | None, sujet: dict, langue: str) -> str:
    if cible == "pcf":
        return t("q_directeurs", langue)
    if cible == "pco":
        return t("q_responsables", langue)
    if cible == "agent":
        return t("q_agents_dispo" if "disponible" in sujet.get("filtres", []) else "q_agents", langue)
    if cible in ("papc", "wali", "sg"):
        return t("q_autorites", langue)
    return t("q_equipe", langue)


def _fiche_personne(ctx: Contexte, u: User, niveau: str, langue: str, requete: dict) -> Reponse:
    module = u.module
    commune = u.territoire.nom if u.territoire else ""
    if module is not None:
        titre = t("titre_personne", langue, role=_fonction(u, langue), n=module.numero, module=nom_module(module, langue),
                  commune=commune)
    else:
        titre = t("titre_autorite", langue, role=_fonction(u, langue), commune=commune)
    lignes = [(t("col_nom", langue), u.nom_complet), (t("col_telephone", langue), _texte_telephone(u, niveau, langue))]
    if u.role_code == RoleCode.AGENT_MODULE.value and niveau == COMPLET:
        lignes.append((t("personne_disponible", langue), t("disponible" if u.disponible else "indisponible", langue)))
    actions = []
    if niveau == COMPLET:
        actions = [action_appeler(langue, n) for n in _telephones(u)[:1]]
    lien = _lien(ctx, "personnes")
    if lien:
        actions.append(action_ouvrir(langue, lien, "ouvrir_fiche"))
    reponse = Reponse(requete=requete, total=1)
    reponse.ajouter(bloc_fiche(titre, lignes, actions))
    if niveau == COMPLET and not _telephones(u):
        reponse.ajouter(bloc_texte(t("qui_saisit", langue, qui=t("telephone_vide_qui", langue))))
    return reponse


def _personnes_par_module(db: Session, ctx: Contexte, sujet: dict, langue: str, visibles: list[tuple[User, str]],
                          modules: dict[int, Module], communes: list[int], commune_txt: str, role: str) -> Reponse:
    numeros = sujet.get("modules") or sorted(modules)
    territoire = communes[0] if communes else ctx.user.territoire_id
    avec_numero = sujet.get("info") == "numeros"
    colonnes = [t("col_module", langue), t("col_nom", langue)]
    if avec_numero:
        colonnes.append(t("col_telephone", langue))
    lignes: list[list[str]] = []
    vu = False
    for numero in numeros:
        module = modules.get(numero)
        if module is None:
            continue
        gens = [(u, n) for u, n in visibles if u.module_id == module.id]
        if gens:
            vu = True
            for u, niveau in gens:
                ligne = [f"{numero}. {nom_module(module, langue)}", u.nom_complet]
                if avec_numero:
                    ligne.append(_texte_telephone(u, niveau, langue))
                lignes.append(ligne)
        elif _categorie_visible(ctx, role, module.id, territoire):
            ligne = [f"{numero}. {nom_module(module, langue)}", t("pas_enregistre", langue)]
            if avec_numero:
                ligne.append("")
            lignes.append(ligne)
    if not lignes:
        return pas_accessible(langue)
    titre = t("titre_liste_personnes", langue, quoi=_quoi(sujet.get("cible"), sujet, langue), commune=commune_txt)
    reponse = Reponse(requete=_requete("personnes", sujet), total=len(lignes))
    reponse.ajouter(bloc_tableau(titre, colonnes, lignes, langue, _lien(ctx, "personnes")))
    if not vu:
        reponse.ajouter(bloc_texte(t("qui_saisit", langue, qui=t("personne_vide_qui", langue))))
    return reponse


def compter_personnes(db: Session, ctx: Contexte, sujet: dict) -> int:
    """Nombre de personnes visibles pour un sujet (pour les choix « Les agents disponibles : 4 »)."""
    reponse = lire_personnes(db, ctx, sujet, "fr")
    if reponse.refuse:
        return 0
    for bloc in reponse.blocs:
        if bloc["type"] == "fiche":
            return 1
        if bloc["type"] == "tableau":
            return bloc["total"]
    return 0


# ---------------------------------------------------------------------------------------------- tâches et interventions
def _filtre_module(sujet: dict, db: Session) -> set[int]:
    modules = modules_par_numero(db)
    return {modules[n].id for n in sujet.get("modules", []) if n in modules}


def lire_taches(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.interventions.service import InterventionService

    user = ctx.user
    if user.role_code == RoleCode.AGENT_MODULE.value and ctx.a("agent:taches"):
        affectations = InterventionService(db).taches(user)
        lignes = [[a.intervention.reference, etat(a.etat, langue), date_locale(a.affecte_le)]
                  for a in affectations if a.etat not in ("termine", "terminee")]
        colonnes = [t("col_reference", langue), t("col_etat", langue), t("col_debut", langue)]
        return _tableau(ctx, "taches", sujet, langue, t("t_taches", langue), colonnes, lignes, ("taches",))
    if user.role_code in (RoleCode.RESPONSABLE_MODULE.value, RoleCode.DIRECTEUR_MODULE.value):
        return lire_interventions(db, ctx, {**sujet, "filtres": sorted({*sujet.get("filtres", []), "en_cours"})},
                                  langue, titre=t("t_taches_module", langue), lecteur="taches")
    return pas_accessible(langue)


def lire_interventions(db: Session, ctx: Contexte, sujet: dict, langue: str, titre: str | None = None,
                       lecteur: str = "interventions") -> Reponse:
    from app.modules.interventions.service import InterventionService

    if not ctx.operationnel or not ctx.a("intervention:lire"):
        return pas_accessible(langue)
    rows = _appel(lambda: InterventionService(db).list_for(ctx.user, actives=True))
    if rows is None:
        return pas_accessible(langue)
    modules = _filtre_module(sujet, db)
    communes = set(sujet.get("communes") or [])
    lignes = []
    for i in rows:
        if modules and i.module_id not in modules:
            continue
        if communes and i.signalement is not None and i.signalement.commune_id not in communes:
            continue
        lignes.append([i.reference, f"{i.module.numero}", i.signalement.commune if i.signalement else "",
                       etat(i.etat, langue), date_locale(i.debut)])
    colonnes = [t("col_reference", langue), t("col_module", langue), t("col_commune", langue), t("col_etat", langue),
                t("col_debut", langue)]
    return _tableau(ctx, lecteur, sujet, langue, titre or t("t_interventions", langue), colonnes, lignes,
                    ("interventions", "taches"))


# ---------------------------------------------------------------------------------------------- plans et bilan
def _plans_actifs(db: Session, ctx: Contexte) -> list | None:
    from app.modules.plans.service import PlanService

    if not ctx.operationnel or not ctx.a("plan:lire"):
        return None
    plans = _appel(lambda: PlanService(db).actifs(ctx.user))
    if plans is None:
        return None
    # Situation la plus grave d'abord ; les exercices après le réel, jamais mélangés.
    return sorted(plans, key=lambda p: (p.exercice, p.gravite != "critique", p.declenche_le))


def lire_plans(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    plans = _plans_actifs(db, ctx)
    if plans is None:
        return pas_accessible(langue)
    reponse = Reponse(requete=_requete("plan", sujet), total=len(plans))
    if not plans:
        return reponse.ajouter(bloc_texte(t("t_plans_aucun", langue)))
    colonnes = [t("col_reference", langue), t("col_type", langue), t("col_commune", langue), t("col_phase", langue),
                t("col_gravite", langue), t("col_debut", langue), ""]
    lignes = [[p.reference, p.type_ref.libelle if p.type_ref else p.type_code, p.territoire.nom, etat(p.phase, langue),
               t(p.gravite if p.gravite in ("critique", "normale") else "normale", langue),
               date_locale(p.declenche_le), _ligne_exercice(p.exercice, langue)] for p in plans]
    reponse.exercice = any(p.exercice for p in plans)
    return reponse.ajouter(bloc_tableau(t("t_plans", langue), colonnes, lignes, langue, _lien(ctx, "plan")))


def lire_bilan(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.plans.models import PointSituation

    plans = _plans_actifs(db, ctx)
    if plans is None:
        return pas_accessible(langue)
    if not plans:
        return Reponse(blocs=[bloc_texte(t("t_plans_aucun", langue))], total=0, requete=_requete("bilan", sujet))
    ids = [p.id for p in plans]
    points = db.scalars(select(PointSituation).where(PointSituation.plan_id.in_(ids))
                        .order_by(PointSituation.cree_le.desc())).unique().all()
    derniers: dict[tuple[int, int], PointSituation] = {}
    for point in points:
        derniers.setdefault((point.plan_id, point.module_id), point)
    lignes = []
    for p in plans:
        du_plan = [pt for (plan_id, _), pt in derniers.items() if plan_id == p.id]
        if not du_plan:
            continue
        somme = {c: sum(getattr(pt, c) for pt in du_plan) for c in ("deces", "blesses", "disparus", "sinistres",
                                                                   "heberges")}
        lignes.append([p.reference, p.territoire.nom, str(somme["deces"]), str(somme["blesses"]),
                       str(somme["disparus"]), str(somme["sinistres"]), str(somme["heberges"]),
                       _ligne_exercice(p.exercice, langue)])
    colonnes = [t("col_plan", langue), t("col_commune", langue), t("col_deces", langue), t("col_blesses", langue),
                t("col_disparus", langue), t("col_sinistres", langue), t("col_heberges", langue), ""]
    return _tableau(ctx, "bilan", sujet, langue, t("t_bilan", langue), colonnes, lignes, ("bilan", "plan"),
                    vide="qui_bilan", exercice=any(p.exercice for p in plans))


def lire_decisions(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.plans.service import PlanService

    if not ctx.operationnel or not ctx.a("plan:lire"):
        return pas_accessible(langue)
    plans = _appel(lambda: PlanService(db).list(ctx.user, limit=50))
    if plans is None:
        return pas_accessible(langue)
    lignes = [[p.reference, p.territoire.nom, date_locale(p.declenche_le), date_locale(p.leve_le),
               _ligne_exercice(p.exercice, langue)] for p in plans]
    colonnes = [t("col_plan", langue), t("col_commune", langue), t("col_declenche", langue), t("col_leve", langue), ""]
    return _tableau(ctx, "decisions", sujet, langue, t("t_decisions", langue), colonnes, lignes,
                    ("decisions", "plan"), vide="qui_plan", exercice=any(p.exercice for p in plans))


# ---------------------------------------------------------------------------------------------- signalements, renforts
def lire_signalements(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.signalements.repository import SignalementRepository
    from app.modules.signalements.service import SignalementService

    colonnes = [t("col_reference", langue), t("col_categorie", langue), t("col_commune", langue), t("col_etat", langue),
                t("col_date", langue)]
    if ctx.a("module:alertes_lire") and ctx.operationnel:
        rows = _appel(lambda: SignalementService(db).alertes_module(ctx.user))
        if rows is None:
            return pas_accessible(langue)
        titre = t("t_signalements", langue)
    elif ctx.a("signalement:lire_propres"):
        rows = SignalementRepository(db).list(auteur_id=ctx.user.id)
        titre = t("t_mes_signalements", langue)
    else:
        return pas_accessible(langue)
    communes = set(sujet.get("communes") or [])
    lignes = [[f"#{s.id}", s.categorie, s.commune, etat(s.statut, langue), date_locale(getattr(s, "cree_le", None))]
              for s in rows if not communes or s.commune_id in communes]
    return _tableau(ctx, "signalements", sujet, langue, titre, colonnes, lignes, ("signalements",))


def lire_renforts(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.renforts.service import RenfortService

    role = ctx.user.role_code
    service = RenfortService(db)
    if role == RoleCode.DIRECTEUR_MODULE.value:
        rows = (_appel(lambda: service.a_valider(ctx.user)) or []) + (_appel(lambda: service.a_decider(ctx.user)) or [])
    elif role == RoleCode.RESPONSABLE_MODULE.value:
        rows = _appel(lambda: service.recus(ctx.user)) or []
    else:
        return pas_accessible(langue)
    vus: set[int] = set()
    lignes = []
    for d in rows:
        if d.id in vus:
            continue
        vus.add(d.id)
        module = d.module_sollicite
        lignes.append([f"#{d.id}", f"{module.numero}. {nom_module(module, langue)}" if module else "",
                       etat(d.etat, langue), date_locale(d.cree_le)])
    colonnes = [t("col_reference", langue), t("col_module", langue), t("col_etat", langue), t("col_date", langue)]
    return _tableau(ctx, "renforts", sujet, langue, t("t_renforts", langue), colonnes, lignes, ("renforts",))


# ---------------------------------------------------------------------------------------------- moyens
def lire_moyens(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.moyens.service import MoyenService

    if not ctx.operationnel or not (ctx.a("moyen:gerer") or ctx.a("moyen:lire_tous")):
        return pas_accessible(langue)
    filtre_etat = "disponible" if "disponible" in sujet.get("filtres", []) else None
    rows = _appel(lambda: MoyenService(db).list_for(ctx.user, etat=filtre_etat))
    if rows is None:
        return pas_accessible(langue)
    modules = _filtre_module(sujet, db)
    communes = set(sujet.get("communes") or [])
    rows = [m for m in rows
            if (not modules or (m.organisme is not None and m.organisme.module_id in modules))
            and (not communes or m.territoire_id in communes)]
    if sujet.get("info") == "nombre":
        reponse = Reponse(requete=_requete("moyens", sujet), total=len(rows))
        if not rows:
            return Reponse(blocs=pas_enregistre(langue, "qui_moyens").blocs, total=0, requete=reponse.requete)
        quantite = sum(m.quantite or 0 for m in rows)
        return reponse.ajouter(bloc_texte(f"{t('t_moyens', langue)} : {t('moyens_quantite', langue, n=len(rows), q=quantite)}"))
    lignes = [[m.designation, m.type, str(m.quantite), etat(m.etat, langue), m.commune or
               (m.territoire.nom if m.territoire else "")] for m in rows]
    colonnes = [t("col_designation", langue), t("col_type", langue), t("col_quantite", langue), t("col_etat", langue),
                t("col_commune", langue)]
    return _tableau(ctx, "moyens", sujet, langue, t("t_moyens", langue), colonnes, lignes, ("moyens",),
                    vide="qui_moyens")


# ---------------------------------------------------------------------------------------------- zones, évacuations
def lire_zones(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.risques.service import ZoneRisqueService

    if not ctx.operationnel or not ctx.a("zone_risque:lire"):
        return pas_accessible(langue)
    rows = _appel(lambda: ZoneRisqueService(db).list(ctx.user))
    if rows is None:
        return pas_accessible(langue)
    lignes = [[z.libelle, z.territoire.nom if getattr(z, "territoire", None) else "", etat(z.niveau, langue)]
              for z in rows]
    colonnes = [t("col_zone", langue), t("col_commune", langue), t("col_niveau", langue)]
    return _tableau(ctx, "zones", sujet, langue, t("t_zones", langue), colonnes, lignes, ("zones",), vide="qui_zones")


def lire_evacuations(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    """La protection civile propose, l'autorité décide : l'état de chaque évacuation est donné tel quel."""
    from app.modules.evacuations.service import EvacuationService

    if not ctx.operationnel:
        return pas_accessible(langue)
    rows = _appel(lambda: EvacuationService(db).lister(ctx.user, en_cours=True))
    if rows is None:
        return pas_accessible(langue)
    rows = sorted(rows, key=lambda e: e.exercice)
    lignes = [[e.zone_libelle, e.territoire.nom if getattr(e, "territoire", None) else "", etat(e.etat, langue),
               _ligne_exercice(e.exercice, langue)] for e in rows]
    colonnes = [t("col_zone", langue), t("col_commune", langue), t("col_etat", langue), ""]
    return _tableau(ctx, "evacuations", sujet, langue, t("t_evacuations", langue), colonnes, lignes,
                    ("evacuations",), exercice=any(e.exercice for e in rows))


# ---------------------------------------------------------------------------------------------- hébergement, postes
def lire_hebergement(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    """Hébergement : des nombres seulement (sites, places, personnes hébergées), jamais de nom."""
    from app.modules.hebergement.models import OccupationSite
    from app.modules.hebergement.service import HebergementService

    if ctx.role in ROLES_PUBLIC:
        # Suite 12, tâche 93 : le public reçoit les abris du plan de la Protection civile, pas un refus.
        from app.modules.assistant_ia.base.secours import lire_abris

        return lire_abris(db, ctx, sujet, langue)
    if not ctx.operationnel or not ctx.a("hebergement:lire"):
        return pas_accessible(langue)
    sites = _appel(lambda: HebergementService(db).lister(ctx.user))
    if sites is None:
        return pas_accessible(langue)
    if not sites:
        reponse = pas_enregistre(langue, "qui_hebergement")
        reponse.requete = _requete("hebergement", sujet)
        return reponse
    ids = [s.id for s in sites]
    ouvertes = db.scalars(select(OccupationSite).where(OccupationSite.site_id.in_(ids),
                                                       OccupationSite.ferme_le.is_(None))).all()
    texte = t("t_hebergement_resume", langue, sites=len(sites), capacite=sum(s.capacite or 0 for s in sites),
              ouverts=len({o.site_id for o in ouvertes}), occupes=sum(o.occupation or 0 for o in ouvertes))
    reponse = Reponse(requete=_requete("hebergement", sujet), total=len(sites))
    reponse.ajouter(bloc_texte(f"{t('t_hebergement', langue)}\n{texte}"))
    lien = _lien(ctx, "hebergement")
    if lien:
        reponse.ajouter(bloc_lien(t("ouvrir_page", langue), lien))
    return reponse


def lire_postes(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.postes_commandement.service import PosteCommandementService

    if not ctx.operationnel:
        return pas_accessible(langue)
    rows = _appel(lambda: PosteCommandementService(db).postes_visibles(ctx.user))
    if rows is None:
        return pas_accessible(langue)
    lignes = [[poste.nature.upper(), poste.territoire.nom if poste.territoire else "", plan.reference,
               date_locale(poste.installe_le), _ligne_exercice(plan.exercice, langue)]
              for plan, poste in rows if poste.ferme_le is None]
    colonnes = [t("col_nature", langue), t("col_commune", langue), t("col_plan", langue), t("col_debut", langue), ""]
    return _tableau(ctx, "postes", sujet, langue, t("t_postes", langue), colonnes, lignes, ("postes",),
                    exercice=any(plan.exercice for plan, _ in rows))


# ---------------------------------------------------------------------------------------------- semestre, exercices, veille
def lire_plan_semestre(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.redaction.service import RedactionService

    if not ctx.operationnel:
        return pas_accessible(langue)
    rows = _appel(lambda: RedactionService(db).list(ctx.user))
    if rows is None:
        return pas_accessible(langue)
    if "en_retard" in sujet.get("filtres", []):
        aujourdhui = maintenant().date()
        rows = [p for p in rows if p.echeance and p.echeance < aujourdhui
                and p.etat in ("en_redaction", "soumis", "vise_attente")]
    lignes = [[p.territoire.nom if p.territoire else "", p.niveau, str(p.version), etat(p.etat, langue),
               date_locale(p.echeance)] for p in rows]
    colonnes = [t("col_commune", langue), t("col_niveau", langue), t("col_version", langue), t("col_etat", langue),
                t("col_echeance", langue)]
    return _tableau(ctx, "plan_semestre", sujet, langue, t("t_plan_semestre", langue), colonnes, lignes,
                    ("plan_semestre",))


def lire_exercices(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.exercices.service import ExerciceService

    if not ctx.operationnel or not ctx.a("exercice:lire"):
        return pas_accessible(langue)
    rows = _appel(lambda: ExerciceService(db).lister(ctx.user))
    if rows is None:
        return pas_accessible(langue)
    rows = [e for e in rows if e.statut in ("prevu", "lance")]
    lignes = [[date_locale(e.date_prevue), e.type_ref.libelle if e.type_ref else e.type_code,
               e.territoire.nom if getattr(e, "territoire", None) else "", etat(e.statut, langue),
               t("exercice", langue)] for e in rows]
    colonnes = [t("col_date", langue), t("col_type", langue), t("col_commune", langue), t("col_etat", langue), ""]
    return _tableau(ctx, "exercices", sujet, langue, t("t_exercices", langue), colonnes, lignes, ("exercices",),
                    vide="qui_exercice", exercice=bool(rows))


def lire_veille(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.veille.service import VeilleService

    if not ctx.a("veille:lire"):
        return pas_accessible(langue)
    rows = _appel(lambda: VeilleService(db).lister(ctx.user, en_cours=True))
    if rows is None:
        return pas_accessible(langue)
    lignes = [[b.type_ref.libelle if b.type_ref else b.type_code, b.niveau, date_locale(b.debut)] for b in rows]
    colonnes = [t("col_type", langue), t("col_niveau", langue), t("col_debut", langue)]
    return _tableau(ctx, "veille", sujet, langue, t("t_veille", langue), colonnes, lignes, ("veille",))


# ---------------------------------------------------------------------------------------------- chiffres
CLES_KPI = ("signalements_total", "signalements_confirmes", "signalements_rejetes", "signalements_non_verifies",
            "interventions_actives", "modules_mobilises", "temps_reponse_moyen_minutes", "taux_prise_charge")


def lire_chiffres(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    """Seulement les indicateurs que le tableau de bord calcule déjà, sur les 30 derniers jours."""
    from app.modules.kpi import repository as kpi

    if not ctx.operationnel or not ctx.a("kpi:lire"):
        return pas_accessible(langue)
    fin = maintenant()
    resume = _appel(lambda: kpi.resume(db, ctx.user, fin - timedelta(days=30), fin))
    if resume is None:
        return pas_accessible(langue)
    lignes = []
    for cle in CLES_KPI:
        valeur = resume.get(cle)
        if valeur is None:
            continue
        lignes.append((t(f"k_{cle}", langue), str(round(valeur, 1)) if isinstance(valeur, float) else str(valeur)))
    actions = []
    lien = _lien(ctx, "chiffres")
    if lien:
        actions.append(action_ouvrir(langue, lien))
    return Reponse(requete=_requete("chiffres", sujet), total=len(lignes),
                   blocs=[bloc_fiche(t("t_chiffres", langue), lignes, actions)])


# ---------------------------------------------------------------------------------------------- application, moi, urgence
def lire_ou(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    """« Où est-ce dans l'application » : un lien seulement si le compte peut ouvrir la page."""
    autres = [f for f in sujet.get("familles_ou", []) if f != "ou"]
    pages = pages_app.pages_du_compte(ctx.user)
    if autres:
        pages = tuple(p for p in pages if any(f in p.familles for f in autres))
    if not pages:
        return Reponse(blocs=[bloc_texte(t("ou_pas_de_page", langue))], total=0, requete=_requete("ou", sujet))
    if len(pages) == 1:
        page = pages[0]
        return Reponse(blocs=[bloc_lien(page.ar if langue == "ar" else page.fr, pages_app.lien(page))], total=1,
                       requete=_requete("ou", sujet))
    lignes = [[p.ar if langue == "ar" else p.fr, pages_app.lien(p)] for p in pages]
    return Reponse(requete=_requete("ou", sujet), total=len(lignes),
                   blocs=[bloc_tableau(t("t_ou", langue), [t("col_page", langue), ""], lignes, langue)])


def lire_moi(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    u = ctx.user
    lignes = [(t("col_nom", langue), u.nom_complet), (t("col_fonction", langue), t(CLE_ROLE[u.role_code], langue)
                                                       if u.role_code in CLE_ROLE else u.role.libelle)]
    if u.module is not None:
        lignes.append((t("col_module", langue), f"{u.module.numero}. {nom_module(u.module, langue)}"))
    if u.territoire is not None:
        lignes.append((t("col_commune", langue), u.territoire.nom))
    lignes.append((t("col_telephone", langue), " / ".join(_telephones(u)) or t("sans_numero", langue)))
    if u.role_code == RoleCode.AGENT_MODULE.value:
        lignes.append((t("personne_disponible", langue), t("disponible" if u.disponible else "indisponible", langue)))
    actions = []
    lien = _lien(ctx, "moi")
    if lien:
        actions.append(action_ouvrir(langue, lien))
    return Reponse(requete=_requete("moi", sujet), total=1, blocs=[bloc_fiche(t("t_moi", langue), lignes, actions)])


def lire_urgence(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    lignes = [[t(f"u_{n}", langue), n] for n in NUMEROS_URGENCE]
    reponse = Reponse(requete=_requete("urgence", sujet), total=len(lignes))
    reponse.ajouter(bloc_tableau(t("t_urgence", langue), [t("col_service", langue), t("col_numero", langue)], lignes,
                                 langue))
    lien = _lien(ctx, "urgence")
    if lien:
        reponse.ajouter(bloc_lien(t("urgence_lien", langue), lien))
    return reponse


LECTEURS: dict[str, Callable[[Session, Contexte, dict, str], Reponse]] = {
    "personnes": lire_personnes,
    "taches": lire_taches,
    "interventions": lire_interventions,
    "plan": lire_plans,
    "bilan": lire_bilan,
    "decisions": lire_decisions,
    "signalements": lire_signalements,
    "renforts": lire_renforts,
    "moyens": lire_moyens,
    "zones": lire_zones,
    "evacuations": lire_evacuations,
    "hebergement": lire_hebergement,
    "postes": lire_postes,
    "plan_semestre": lire_plan_semestre,
    "exercices": lire_exercices,
    "veille": lire_veille,
    "chiffres": lire_chiffres,
    "ou": lire_ou,
    "moi": lire_moi,
    "urgence": lire_urgence,
}


def _lire_secours(db: Session, ctx: Contexte, sujet: dict, langue: str) -> Reponse:
    from app.modules.assistant_ia.base.secours import lire_secours

    return lire_secours(db, ctx, sujet, langue)


LECTEURS["secours"] = _lire_secours


def lire(db: Session, ctx: Contexte, lecteur: str, sujet: dict, langue: str) -> Reponse:
    """Seul point d'entrée : le nom du lecteur vient d'une liste fermée, jamais du modèle ni du navigateur."""
    fonction = LECTEURS.get(lecteur)
    if fonction is None:
        return pas_accessible(langue)
    return fonction(db, ctx, sujet, langue)


__all__ = ["LECTEURS", "NUMEROS_URGENCE", "NOM", "lire", "sujet_vide", "compter_personnes"]
