"""Regroupement des signalements d'une même catastrophe (25/12, décision du chef de projet).

Sans lui, un feu vu par 200 personnes donnait 200 cartes et 200 notifications au PCO de la Protection civile. Un
signalement du même type, proche dans l'espace et dans le temps d'une catastrophe encore ouverte de la commune, rejoint
maintenant sa carte :

- la carte est portée par le signalement PRINCIPAL (le premier reçu) : confirmation, rejet, interventions, renforts et
  plans restent liés à lui, rien d'autre ne change dans le circuit ;
- les autres (`principal_id` rempli) suivent son état (statut, gravité, type, décision) ; leur auteur reçoit les mêmes
  nouvelles, avec sa propre référence ;
- le regroupement est automatique, le PCO de la Protection civile le corrige : il sort un signalement ou en ajoute un.
  En cas de doute (pas de position, type voisin, un peu plus loin), l'application propose et il décide ;
- jamais de mélange entre deux communes, ni avec un exercice (un signalement d'exercice n'est jamais regroupé).

Aucun texte ne fixe ces distances et ces durées : ce sont des choix de l'application, les distances se règlent par
l'administrateur.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import case, event, func, inspect, or_, select, update
from sqlalchemy.orm import Session

from app.modules.notifications.service import Evenement, notifier
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import Statut
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import _distance_km


@dataclass(frozen=True)
class Regle:
    """`rayon_m` vide : toute la commune (séisme, tempête…). `heures` : durée depuis le signalement le plus proche."""

    rayon_m: int | None
    heures: int


REGLES: dict[str, Regle] = {
    "seisme": Regle(None, 24),
    "glissement_terrain": Regle(1000, 24),
    "inondation": Regle(1500, 24),
    "submersion_marine": Regle(2000, 24),
    "tempete": Regle(None, 24),
    "froid_neige": Regle(None, 24),
    "canicule": Regle(None, 24),
    "tempete_sable": Regle(None, 24),
    "incendie_foret": Regle(2000, 24),
    "accident_industriel": Regle(1000, 12),
    "fuite_gaz": Regle(500, 6),
    "radiologique": Regle(None, 24),
    "epidemie": Regle(None, 72),
    "epizootie": Regle(None, 72),
    "pollution": Regle(2000, 24),
    "accident_route": Regle(300, 3),
    "rassemblement": Regle(500, 6),
}
RAYONS_DEFAUT: dict[str, int] = {code: r.rayon_m for code, r in REGLES.items() if r.rayon_m is not None}
RAYON_MIN_M, RAYON_MAX_M = 50, 20_000

# Deux signalements SANS position ne se regroupent seuls que pour une catastrophe étendue (feu de forêt, inondation…).
# Un accident de la route ou une fuite de gaz sans position peut en être un autre, ailleurs dans la commune : proposé.
RAYON_SANS_POSITION_M = 1000

# Types souvent donnés pour une même catastrophe : proposés au PCO, jamais regroupés seuls.
FAMILLES: tuple[frozenset[str], ...] = (
    frozenset({"inondation", "submersion_marine", "tempete", "glissement_terrain"}),
    frozenset({"seisme", "glissement_terrain"}),
    frozenset({"accident_industriel", "fuite_gaz", "pollution", "radiologique"}),
    frozenset({"tempete", "froid_neige", "accident_route"}),
    frozenset({"epidemie", "epizootie"}),
)
RAYON_TYPE_VOISIN_M, HEURES_TYPE_VOISIN = 1000, 6
RAYON_TRES_PROCHE_M, HEURES_TRES_PROCHE = 150, 3
PROPOSITIONS_MAX = 3

# Catastrophe encore ouverte : un nouveau signalement peut la rejoindre.
STATUTS_OUVERTS = (Statut.NON_VERIFIE, Statut.CONFIRME, Statut.EN_INTERVENTION, Statut.HORS_CONTROLE)
# Ce que les autres signalements de la carte reprennent du principal (la nature du rejet reste propre à chacun).
CHAMPS_SUIVIS = (
    "statut", "gravite", "module_id", "motif_decision", "decide_par_id", "decide_le", "categorie", "type_code",
)


def _aware(valeur: datetime) -> datetime:
    return valeur if valeur.tzinfo else valeur.replace(tzinfo=UTC)


def heure_reelle(s: Signalement) -> datetime:
    """Heure du signalement : celle du téléphone s'il a été fait hors ligne, sinon celle de la réception."""
    return _aware(s.signale_le or s.cree_le or datetime.now(UTC))


def distance_m(a: Signalement, b: Signalement) -> float | None:
    if None in (a.latitude, a.longitude, b.latitude, b.longitude):
        return None
    return _distance_km(a.latitude, a.longitude, b.latitude, b.longitude) * 1000


def rayons(params) -> dict[str, int]:
    """Distances en vigueur : valeurs par défaut, remplacées par celles de l'administrateur."""
    regles = dict(RAYONS_DEFAUT)
    for code, valeur in (getattr(params, "regroupement_rayons", None) or {}).items():
        if code in regles and isinstance(valeur, int):
            regles[code] = max(RAYON_MIN_M, min(valeur, RAYON_MAX_M))
    return regles


def _parametres(db: Session):
    from app.modules.plans.repository import PlanRepository

    return PlanRepository(db).parametres()


def verrouiller_commune(db: Session, commune_id: int) -> None:
    """PostgreSQL : deux signalements simultanés de la même catastrophe ne font pas deux cartes. Le verrou dure le temps
    d'un enregistrement et ne gêne que les autres regroupements de la commune. Sans effet sur SQLite."""
    db.execute(select(Territoire.id).where(Territoire.id == commune_id).with_for_update(key_share=True))


def relire_verrouille(db: Session, signalement: Signalement) -> Signalement:
    """État à jour du signalement, gardé jusqu'à la fin de l'enregistrement : si la Protection civile décide au même
    moment, le nouveau venu suit sa décision au lieu de rester « à vérifier » sans que personne le voie."""
    db.execute(select(Signalement.id).where(Signalement.id == signalement.id).with_for_update(key_share=True))
    db.refresh(signalement)
    return signalement


def types_du_groupe(principal: Signalement) -> set[str]:
    """Type de la carte et type d'abord déclaré par le citoyen (la Protection civile a pu le corriger)."""
    return {c for c in (principal.categorie, principal.categorie_declaree) if c}


# ---------------------------------------------------------------------- recherche automatique


def _recents(db: Session, commune_id: int, debut: datetime, fin: datetime) -> list[Signalement]:
    heure = func.coalesce(Signalement.signale_le, Signalement.cree_le)
    return list(db.scalars(
        select(Signalement).where(
            Signalement.commune_id == commune_id, Signalement.exercice.is_not(True),
            Signalement.statut.in_(STATUTS_OUVERTS), heure >= debut, heure <= fin,
        )
    ))


def _retardataire(principal: Signalement, lat: float | None, lng: float | None, heure: datetime,
                  dernier: datetime) -> bool:
    """Type corrigé par la Protection civile (« feu de forêt » devenu « accident industriel ») : seul un signalement
    tout proche, au même moment, rejoint encore la carte avec le type d'origine. Un peu plus loin ou plus tard, c'est
    peut-être une vraie catastrophe de ce type : elle a sa carte, et l'application demande au PCO."""
    if None in (lat, lng, principal.latitude, principal.longitude):
        return False
    ecart = _distance_km(lat, lng, principal.latitude, principal.longitude) * 1000
    return ecart <= RAYON_TRES_PROCHE_M and abs(heure - dernier) <= timedelta(hours=HEURES_TRES_PROCHE)


def chercher_principal(db: Session, commune_id: int, categorie: str, lat: float | None, lng: float | None,
                       heure: datetime) -> Signalement | None:
    """Carte que doit rejoindre un nouveau signalement réel, ou rien. La plus proche gagne, sinon la plus récente."""
    regle = REGLES.get(categorie)
    params = _parametres(db)
    if regle is None or params.regroupement_actif is False:
        return None
    verrouiller_commune(db, commune_id)
    rayon = rayons(params).get(categorie)
    delai = timedelta(hours=regle.heures)
    dernier: dict[int, datetime] = {}
    for s in _recents(db, commune_id, heure - delai, heure + delai):
        cle = s.principal_id or s.id
        dernier[cle] = max(dernier.get(cle, heure_reelle(s)), heure_reelle(s))
    if not dernier:
        return None
    candidats = []
    for principal in db.scalars(select(Signalement).where(Signalement.id.in_(dernier))):
        if principal.principal_id is not None or principal.statut not in STATUTS_OUVERTS:
            continue
        if categorie not in types_du_groupe(principal):
            continue
        ecart = 0.0
        if rayon is not None:
            sans = (lat is None, principal.latitude is None)
            if all(sans):
                if rayon < RAYON_SANS_POSITION_M:
                    continue
            elif any(sans):
                continue
            else:
                ecart = _distance_km(lat, lng, principal.latitude, principal.longitude) * 1000
                if ecart > rayon:
                    continue
        if categorie != principal.categorie and not _retardataire(principal, lat, lng, heure, dernier[principal.id]):
            continue
        candidats.append((ecart, -dernier[principal.id].timestamp(), principal.id, principal))
    for *_, principal in sorted(candidats, key=lambda c: c[:3]):
        if relire_verrouille(db, principal).principal_id is None and principal.statut in STATUTS_OUVERTS:
            return principal
    return None


# ---------------------------------------------------------------------- suivi du principal


def suivre(membre: Signalement, principal: Signalement) -> None:
    """Le signalement rejoint la carte : il prend l'état et le type du principal (le type déclaré reste gardé)."""
    if membre.categorie_declaree is None:
        membre.categorie_declaree = membre.categorie
    membre.principal_id = principal.id
    for champ in CHAMPS_SUIVIS:
        setattr(membre, champ, getattr(principal, champ))


@event.listens_for(Signalement, "after_update")
def _suivre_le_principal(mapper, connection, cible: Signalement) -> None:
    """Chaque changement d'état du principal (où qu'il soit fait : confirmation, intervention, hors de contrôle,
    maîtrise…) est recopié sur les autres signalements de sa carte. L'anonymisation du principal (loi 25-11) ne
    l'est pas : chaque signalement a sa propre durée de conservation (les changements d'état suivants, si)."""
    etat = inspect(cible)
    if cible.principal_id is not None or etat.attrs.anonymise_le.history.has_changes():
        return
    valeurs = {c: getattr(cible, c) for c in CHAMPS_SUIVIS if etat.attrs[c].history.has_changes()}
    if valeurs:
        table = Signalement.__table__
        connection.execute(update(table).where(table.c.principal_id == cible.id).values(**valeurs))


def motif_pour_l_auteur(s: Signalement) -> str | None:
    """Motif de la décision que lit l'auteur. À la confirmation, il est écrit pour l'auteur du premier signalement (il
    peut citer sa situation) : les autres ne le lisent pas. Au rejet, il est donné à tous."""
    return s.motif_decision if s.principal_id is None or s.statut == Statut.REJETE else None


def membres(db: Session, principal: Signalement) -> list[Signalement]:
    """Les autres signalements de la carte, du plus ancien au plus récent, relus en base (l'état du principal y est
    recopié par `_suivre_le_principal` à l'enregistrement)."""
    db.flush()
    return list(db.scalars(
        select(Signalement).where(Signalement.principal_id == principal.id).order_by(Signalement.id)
        .execution_options(populate_existing=True)
    ))


def prevenir_auteurs(db: Session, principal: Signalement, texte: Callable[[Signalement], str],
                     sauf: set[int] | None = None) -> None:
    """Une nouvelle par personne, avec la référence de SON signalement (le premier, si elle en a envoyé plusieurs).
    `sauf` : auteurs déjà prévenus autrement."""
    vus: set[int] = set(sauf or ())
    for s in [principal, *membres(db, principal)]:
        if s.auteur_id in vus:
            continue
        vus.add(s.auteur_id)
        notifier(db, [s.auteur], Evenement.SIGNALEMENT_SUIVI, texte(s), "signalement", s.id)


# ---------------------------------------------------------------------- résumé et propositions pour l'écran


@dataclass
class Proposition:
    principal: Signalement
    raison: str  # meme_type | sans_position | type_voisin | tres_proche | deja_sorti
    distance_m: int | None
    total: int


@dataclass
class ResumeGroupe:
    total: int = 1
    auteurs: int = 1
    personnes_max: int = 0
    photos: int = 0
    dernier_le: datetime | None = None
    # Change dès qu'un signalement rejoint ou quitte la carte : le PCO ne rejette que ce qu'il a eu sous les yeux.
    version: str = ""
    propositions: list[Proposition] = field(default_factory=list)


def resumes(db: Session, principaux: Iterable[Signalement]) -> dict[int, ResumeGroupe]:
    """Nombres de chaque carte, en une seule requête."""
    ids = [s.id for s in principaux]
    if not ids:
        return {}
    cle = func.coalesce(Signalement.principal_id, Signalement.id)
    lignes = db.execute(
        select(
            cle, func.count(Signalement.id), func.count(func.distinct(Signalement.auteur_id)),
            func.max(Signalement.nombre_personnes),
            func.sum(case((Signalement.photo_fichier.is_not(None), 1), else_=0)),
            func.max(func.coalesce(Signalement.signale_le, Signalement.cree_le)),
            func.max(Signalement.id), func.sum(Signalement.id),
        ).where(or_(Signalement.id.in_(ids), Signalement.principal_id.in_(ids))).group_by(cle)
    )
    return {
        i: ResumeGroupe(total=n, auteurs=a, personnes_max=int(p or 0), photos=int(ph or 0),
                        dernier_le=_aware(d) if isinstance(d, datetime) else None, version=f"{n}.{grand}.{somme}")
        for i, n, a, p, ph, d, grand, somme in lignes
    }


def _raison(s: Signalement, cible: Signalement, regles: dict[str, int]) -> tuple[str, int | None] | None:
    """Pourquoi ces deux cartes pourraient être la même catastrophe (l'application propose, le PCO décide)."""
    ecart = abs(heure_reelle(s) - heure_reelle(cible))
    distance = distance_m(s, cible)
    arrondi = round(distance) if distance is not None else None
    if s.id == cible.detache_de_id or s.detache_de_id == cible.id:
        # Le PCO les a séparées : rien à lui redemander, mais un clic fait par erreur se défait (sans badge à l'écran).
        return "deja_sorti", arrondi
    communs = types_du_groupe(s) & types_du_groupe(cible)
    for code in communs:
        regle = REGLES.get(code)
        if regle is None or ecart > timedelta(hours=2 * regle.heures):
            continue
        rayon = regles.get(code)
        if rayon is None or distance is None:
            return ("meme_type" if rayon is None else "sans_position"), arrondi
        if distance <= 2 * rayon:
            return "meme_type", arrondi
    if communs or distance is None:
        return None
    if distance <= RAYON_TRES_PROCHE_M and ecart <= timedelta(hours=HEURES_TRES_PROCHE):
        return "tres_proche", arrondi
    voisins = any(s.categorie in f and cible.categorie in f for f in FAMILLES)
    if voisins and distance <= RAYON_TYPE_VOISIN_M and ecart <= timedelta(hours=HEURES_TYPE_VOISIN):
        return "type_voisin", arrondi
    return None


def ajouter_propositions(db: Session, cartes: Iterable[Signalement], visibles: set[int],
                         groupes: dict[int, ResumeGroupe]) -> None:
    """Pour chaque carte à vérifier, les autres cartes ouvertes de la commune qui pourraient être la même catastrophe.
    Entre deux cartes à vérifier, seule la plus récente porte la proposition."""
    a_verifier = [s for s in cartes if s.statut == Statut.NON_VERIFIE and not s.exercice and s.principal_id is None]
    if not a_verifier:
        return
    ouvertes = list(db.scalars(select(Signalement).where(
        Signalement.commune_id.in_({s.commune_id for s in a_verifier}), Signalement.principal_id.is_(None),
        Signalement.exercice.is_not(True), Signalement.statut.in_(STATUTS_OUVERTS),
    )))
    ouvertes = [o for o in ouvertes if o.id in visibles]
    regles = rayons(_parametres(db))
    trouvees: list[tuple[Signalement, Proposition]] = []
    for s in a_verifier:
        propres = []
        for cible in ouvertes:
            if cible.commune_id != s.commune_id or cible.id == s.id:
                continue
            if cible.statut == Statut.NON_VERIFIE and cible.id > s.id:
                continue
            raison = _raison(s, cible, regles)
            if raison is not None:
                propres.append(Proposition(cible, raison[0], raison[1], 1))
        propres.sort(key=lambda p: (p.raison == "deja_sorti", p.distance_m is None, p.distance_m or 0, -p.principal.id))
        trouvees += [(s, p) for p in propres[:PROPOSITIONS_MAX]]
    manquants = {p.principal.id: p.principal for _, p in trouvees if p.principal.id not in groupes}
    totaux = {**groupes, **resumes(db, manquants.values())}
    for s, p in trouvees:
        p.total = totaux[p.principal.id].total
        groupes[s.id].propositions.append(p)
