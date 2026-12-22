"""Désignations en cascade (OC-10 : D10 EQ02-346, D11 EQ02-347, D12 EQ02-348).

- Le wali (wilaya) ou le président de l'APC (commune) désigne le directeur (PCF) de chacun des 13 modules (décret 19-59, art. 43) ;
  le SG rappelle que c'est le moment du plan et préside la commission. Le directeur reçoit ses droits à ce moment.
- Le directeur désigne ses deux suppléants (PCO) et ses agents (moyens humains) ; les moyens matériels se recensent
  dans l'écran « Moyens » existant.
- Les personnes sont toujours des comptes existants (créés par l'administrateur, sans rôle) : aucune saisie libre.
- Une désignation vaut pour un semestre (en cours : effet immédiat ; prochain : à l'échéance, par la bascule).
- Une seule fonction recopie sur le compte le rôle de sa désignation en cours : `appliquer_droits`.

Chaque refus dit la raison exacte. Les écritures commencent par verrouiller la ligne du cycle (deux demandes
simultanées ne peuvent pas désigner deux directeurs ou trois suppléants).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import ROLES, ROLES_MODULE, RoleCode
from app.core.database import atomic
from app.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    exiger_motif,
)
from app.modules.auth.models import User
from app.modules.designations import horloge
from app.modules.designations import periodes as calc
from app.modules.designations.models import (
    ETATS_ACTIFS,
    ETATS_OCCUPANTS,
    MOTIFS_BASCULE,
    PRECISION_BASCULE_MAX,
    BasculeSuppleant,
    Designation,
    Periode,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.autorites import libelle_pcf, titre_autorite
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import wilaya_administree

DIRECTEUR = RoleCode.DIRECTEUR_MODULE.value
SUPPLEANT = RoleCode.RESPONSABLE_MODULE.value
AGENT = RoleCode.AGENT_MODULE.value
ROLES_DESIGNES = (DIRECTEUR, SUPPLEANT, AGENT)
SUPPLEANTS_MAX = 2
# Autorité qui désigne les directeurs : le président de l'APC pour sa commune, le wali pour sa wilaya.
DESIGNENT_DIRECTEURS = (RoleCode.PRESIDENT_APC, RoleCode.WALI)
# Limite technique, celle de la fiche du plan.
MEMBRES_MAX = 500
PERIODES = ("en_cours", "prochaine")
PROFIL_ATTENDU = {DIRECTEUR: "responsable", SUPPLEANT: "responsable", AGENT: "agent"}
_VOYELLES = "aeiouyéèêëàâäîïôöûüh"


def _now() -> datetime:
    return datetime.now(UTC)


def de(nom: str) -> str:
    """« de Béjaïa », « d'El Kseur », « d'Amizour »."""
    return f"d'{nom}" if nom[:1].lower() in _VOYELLES else f"de {nom}"


def nom_unite(t: Territoire) -> str:
    """« El Kseur » (commune) ou « wilaya de Béjaïa »."""
    return f"wilaya {de(t.nom)}" if t.type == "wilaya" else t.nom


def de_unite(t: Territoire) -> str:
    """« d'El Kseur » ou « de la wilaya de Béjaïa »."""
    return f"de la wilaya {de(t.nom)}" if t.type == "wilaya" else de(t.nom)


def libelle_designation(role: str, module: Module, unite: Territoire) -> str:
    """Rôle de l'époque, recopié dans la désignation : « Directeur de la Santé et de la Population — PCF du
    module 3 », « Suppléant (PCO) du module 3 — El Kseur », « Agent du module 3 — Amizour »."""
    if role == DIRECTEUR:
        return libelle_pcf(module.numero, unite.type) or f"Directeur (PCF) du module {module.numero} — {nom_unite(unite)}"
    if role == SUPPLEANT:
        return f"Suppléant (PCO) du module {module.numero} — {nom_unite(unite)}"
    return f"Agent du module {module.numero} — {nom_unite(unite)}"


def fonction_courte(d: Designation) -> str:
    """« directeur du module 1 — El Kseur », « suppléant(e) du module 1 — El Kseur », « agent du module 1 — … »."""
    quoi = {DIRECTEUR: "directeur", SUPPLEANT: "suppléant(e)", AGENT: "agent"}.get(d.role_code, d.role_code)
    return f"{quoi} du module {d.module.numero} — {nom_unite(d.territoire)}"


def role_libelle(code: str) -> str:
    try:
        return ROLES[RoleCode(code)][0]
    except ValueError:
        return code


class DesignationService:
    def __init__(self, db: Session):
        self.db = db
        self.territoires = TerritoireRepository(db)

    # ------------------------------------------------------------------ semestres

    def en_cours(self) -> Periode:
        return horloge.periode_en_cours(self.db)

    def prochaine(self) -> Periode:
        return horloge.periode_prochaine(self.db)

    def futur(self, periode: Periode) -> bool:
        return periode.debut > self.en_cours().debut

    def periode_visee(self, code: str) -> Periode:
        """Semestre en cours (toujours ouvert) ou prochain (seulement à partir du début de la préparation)."""
        if code == "en_cours":
            return self.en_cours()
        if code == "prochaine":
            prochaine = self.prochaine()
            if horloge.aujourdhui(self.db) < prochaine.fenetre_debut:
                raise BusinessRuleError(
                    f"La préparation {de(prochaine.libelle)} ouvre le {calc.jj_mm_aaaa(prochaine.fenetre_debut)}."
                )
            return prochaine
        raise BusinessRuleError("Semestre : « en_cours » (semestre en cours) ou « prochaine » (prochain semestre).")

    # ------------------------------------------------------------------ lecture

    def get(self, designation_id: int) -> Designation:
        d = self.db.get(Designation, designation_id)
        if d is None:
            raise NotFoundError("Désignation introuvable.")
        return d

    def occupation(self, compte_id: int, periode_id: int) -> Designation | None:
        """Désignation qui occupe ce semestre pour ce compte (au plus une, index unique)."""
        return self.db.scalar(select(Designation).where(
            Designation.compte_id == compte_id, Designation.periode_id == periode_id,
            Designation.etat.in_(ETATS_OCCUPANTS)).limit(1))

    def active_de(self, compte_id: int) -> Designation | None:
        """Désignation qui donne ses droits au compte (la plus récente s'il y en avait deux)."""
        return self.db.scalar(
            select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.compte_id == compte_id, Designation.etat.in_(ETATS_ACTIFS))
            .order_by(Periode.debut.desc(), Designation.id.desc()).limit(1)
        )

    def prevue_de(self, compte_id: int) -> Designation | None:
        """Prochaine désignation prévue du compte (pas encore de droits)."""
        return self.db.scalar(
            select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.compte_id == compte_id, Designation.etat == "prevue")
            .order_by(Periode.debut, Designation.id).limit(1)
        )

    def occupe_un_semestre(self, compte_id: int) -> Designation | None:
        """Désignation active, sinon prévue : le compte est « désigné »."""
        return self.active_de(compte_id) or self.prevue_de(compte_id)

    def designations_de(self, compte_id: int) -> list[Designation]:
        return list(self.db.scalars(
            select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.compte_id == compte_id)
            .order_by(Periode.debut.desc(), Designation.id.desc())
        ))

    def directeur_prevu(self, user: User) -> Designation | None:
        """Désignation prévue de directeur (prochain semestre) : droits de préparation avant l'échéance."""
        return self.db.scalar(
            select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.compte_id == user.id, Designation.role_code == DIRECTEUR, Designation.etat == "prevue",
                   Periode.debut >= self.en_cours().debut)
            .order_by(Periode.debut).limit(1)
        )

    def directeur_de(self, user: User, periode: Periode) -> Designation | None:
        """Unité que ce compte dirige pour ce semestre, toujours lue dans sa désignation de directeur du semestre
        visé (jamais dans le module du compte) : un directeur non reconduit ne compose pas l'équipe suivante.
        Seule une désignation de CE semestre compte (prévue, en vigueur ou reconduite) : la désignation d'un semestre
        passé, maintenue par une bascule reportée, garde les droits de PCF mais ne compose pas l'équipe du semestre
        en cours (c'est celle du successeur désigné)."""
        return self.db.scalars(
            select(Designation).where(
                Designation.compte_id == user.id, Designation.role_code == DIRECTEUR,
                Designation.periode_id == periode.id, Designation.etat.in_(ETATS_OCCUPANTS))
            .order_by(Designation.id.desc()).limit(1)
        ).first()

    def directeur_maintenu(self, user: User) -> Designation | None:
        """Désignation de directeur d'un semestre passé encore active (bascule reportée par un plan déclenché) :
        l'écran « Mon équipe » la montre en lecture seule, l'équipe ne change pas avant la levée."""
        return self.db.scalars(
            select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.compte_id == user.id, Designation.role_code == DIRECTEUR,
                   Designation.etat.in_(ETATS_ACTIFS), Periode.debut < self.en_cours().debut)
            .order_by(Periode.debut.desc(), Designation.id.desc()).limit(1)
        ).first()

    def date_effet(self, periode: Periode):
        """Date d'effet d'une désignation (début ou fin) : aujourd'hui, jamais avant le début du semestre (après
        « Revenir à la date réelle » en mode démonstration, le semestre basculé ne recule pas)."""
        return max(horloge.aujourdhui(self.db), periode.debut)

    def occupants(self, module_id: int, territoire_id: int, periode: Periode, role: str | None = None) -> list[Designation]:
        """Désignations du semestre qui occupent l'unité (calcul des places : 1 directeur, 2 suppléants)."""
        stmt = select(Designation).where(
            Designation.module_id == module_id, Designation.territoire_id == territoire_id,
            Designation.periode_id == periode.id, Designation.etat.in_(ETATS_OCCUPANTS))
        if role is not None:
            stmt = stmt.where(Designation.role_code == role)
        return list(self.db.scalars(stmt.order_by(Designation.id)))

    def maintenues(self, module_id: int, territoire_id: int, periode: Periode) -> list[Designation]:
        """Équipe d'un semestre passé encore active dans l'unité (bascule reportée par un plan déclenché)."""
        return list(self.db.scalars(
            select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.module_id == module_id, Designation.territoire_id == territoire_id,
                   Designation.etat.in_(ETATS_ACTIFS), Periode.debut < periode.debut)
            .order_by(Designation.id)
        ))

    def _rang_fiche(self, module_id: int, territoire_id: int, periode_id: int) -> dict[int, int]:
        """Ordre des suppléants dans la fiche du module (fiche 03 du plan ORSEC : suppléant 1, puis 2) : {compte : rang}.
        Plan lu : celui du semestre approuvé ou dans son circuit d'approbation, sinon la version la plus récente."""
        from app.modules.redaction.models import FichePlan, PlanOrsec

        plans = list(self.db.scalars(select(PlanOrsec).where(
            PlanOrsec.territoire_id == territoire_id, PlanOrsec.periode_id == periode_id)))
        if not plans:
            return {}
        retenus = ("en_vigueur", "approuve", "vise_attente", "soumis")
        plan = max(plans, key=lambda p: (p.etat in retenus, p.version))
        fiche = self.db.scalars(select(FichePlan).where(
            FichePlan.plan_id == plan.id, FichePlan.module_id == module_id).limit(1)).first()
        rang: dict[int, int] = {}
        for p in (fiche.suppleants or []) if fiche is not None else []:
            cid = p.get("compte_id") if isinstance(p, dict) else None
            if isinstance(cid, int) and cid not in rang:
                rang[cid] = len(rang)
        return rang

    def ordonner_suppleants(self, module_id: int, territoire_id: int, periode_id: int,
                            suppleants: list[Designation]) -> list[Designation]:
        """Suppléants dans l'ordre de la fiche 03 du plan (n° 1 d'abord) ; à défaut, dans l'ordre de leur désignation."""
        if len(suppleants) < 2:
            return list(suppleants)
        rang = self._rang_fiche(module_id, territoire_id, periode_id)
        ordre = {s.id: i for i, s in enumerate(suppleants)}
        return sorted(suppleants, key=lambda s: (rang.get(s.compte_id, len(rang)), ordre[s.id]))

    def suppleants_en_fonction(self, d: Designation) -> list[Designation]:
        """Suppléants en fonction (désignation active, compte actif) de l'unité de ce directeur, pour son semestre,
        dans l'ordre : le premier est le suppléant n° 1."""
        gens = [s for s in self.occupants(d.module_id, d.territoire_id, d.periode, SUPPLEANT)
                if s.etat in ETATS_ACTIFS and s.compte.actif]
        return self.ordonner_suppleants(d.module_id, d.territoire_id, d.periode_id, gens)

    def equipe(self, module_id: int, territoire_id: int, periode: Periode) -> list[Designation]:
        """Ce que montre l'écran : les désignations du semestre et, pour le semestre en cours, l'équipe maintenue."""
        gens = self.occupants(module_id, territoire_id, periode)
        if periode.id == self.en_cours().id:
            gens = self.maintenues(module_id, territoire_id, periode) + gens
        return gens

    # ------------------------------------------------------------------ plan déclenché

    def plan_bloquant(self, territoire_id: int):
        """Plan ORSEC déclenché (exercice compris) qui couvre ce territoire : le plan du territoire, ou celui de la
        wilaya pour une commune. Pendant ce plan, l'équipe du module ne change pas."""
        from app.modules.plans.models import Plan

        territoire = self.territoires.get(territoire_id)
        if territoire is None:
            return None
        couvrants = {territoire.id} | {a.id for a in self.territoires.ancestors(territoire)}
        return self.db.scalars(
            select(Plan).where(Plan.etat == "declenche", Plan.territoire_id.in_(couvrants)).order_by(Plan.id).limit(1)
        ).first()

    def plan_fige(self, territoire_id: int, periode: Periode) -> str | None:
        """Demande du chef de projet (09/12) : quand le plan ORSEC du semestre est approuvé (en vigueur, approuvé pour le
        semestre suivant) ou dans son circuit d'approbation (soumis, en attente du visa du wali), l'équipe des modules
        de ce territoire ne change plus pour ce semestre : ni ajout, ni retrait, ni remplacement. Renvoie la raison."""
        from app.modules.redaction.models import ETATS_PLAN, PlanOrsec

        etats = ("soumis", "vise_attente", "approuve", "en_vigueur")
        plan = self.db.scalars(select(PlanOrsec).where(
            PlanOrsec.territoire_id == territoire_id, PlanOrsec.periode_id == periode.id, PlanOrsec.etat.in_(etats),
        ).order_by(PlanOrsec.version.desc()).limit(1)).first()
        if plan is None and periode.id == self.en_cours().id:
            # Plan d'avant les semestres (sans période) en vigueur : il couvre le semestre en cours.
            plan = self.db.scalars(select(PlanOrsec).where(
                PlanOrsec.territoire_id == territoire_id, PlanOrsec.periode_id.is_(None), PlanOrsec.etat == "en_vigueur",
            ).limit(1)).first()
        if plan is None:
            return None
        return (f"Plan ORSEC {plan.reference} ({ETATS_PLAN.get(plan.etat, plan.etat).lower()}) : l'équipe des modules "
                f"ne change plus pour {periode.libelle} (ni ajout, ni retrait, ni remplacement).")

    def territoires_bloques(self) -> set[int]:
        from app.modules.plans.models import Plan

        ids: set[int] = set()
        for plan in self.db.scalars(select(Plan).where(Plan.etat == "declenche")):
            ids |= self.territoires.descendant_ids(plan.territoire)
        return ids

    # ------------------------------------------------------------------ droits

    def appliquer_droits(self, compte: User, disponible: bool | None = None) -> bool:
        """Recopie sur le compte le rôle de sa désignation active (sinon : sans rôle). Ne touche jamais un compte
        d'un autre rôle (citoyen, SG, autorité, administrateur). Renvoie vrai si le rôle ou le module change."""
        if compte.role_code not in ROLES_MODULE and compte.role_code != RoleCode.SANS_ROLE:
            return False
        active = self.active_de(compte.id)
        avant = (compte.role_code, compte.module_id)
        apres = (active.role_code, active.module_id) if active else (RoleCode.SANS_ROLE.value, None)
        if apres[0] != avant[0]:
            # En devenant agent : indisponible, sauf demande contraire (comptes créés pour un PCF : disponibles).
            compte.disponible = bool(disponible) if apres[0] == AGENT else False
        elif disponible is not None and apres[0] == AGENT:
            compte.disponible = disponible
        compte.role_code, compte.module_id = apres
        self.db.flush()
        self.db.refresh(compte, attribute_names=["role", "module"])
        return avant != apres

    # ------------------------------------------------------------------ contrôles

    def _perimetre(self, unite: Territoire) -> set[int]:
        """Wilaya de l'unité et ses communes : un compte hors de ce périmètre est « introuvable »."""
        wilaya = self.territoires.wilaya_of(unite) or unite
        return self.territoires.descendant_ids(wilaya)

    def contexte(self, acteur: User, role: str, periode_code: str, module_id: int | None = None,
                 territoire_id: int | None = None) -> tuple[Periode, Module, Territoire, Designation | None]:
        """Qui désigne qui, et dans quelle unité. Le SG désigne le directeur de chacun des 13 modules de son
        territoire ; le directeur désigné du semestre visé désigne ses suppléants et ses agents dans son unité."""
        if role not in ROLES_DESIGNES:
            raise BusinessRuleError("Rôle : directeur_module (directeur), responsable_module (suppléant) ou agent_module.")
        if role == DIRECTEUR:
            territoire = acteur.territoire
            if acteur.role_code not in DESIGNENT_DIRECTEURS or territoire is None or territoire.type not in ("commune", "wilaya"):
                raise PermissionDeniedError(
                    "Seul le président de l'APC (commune) ou le wali (wilaya) désigne le directeur d'un module."
                )
            if territoire_id is not None and territoire_id != territoire.id:
                raise PermissionDeniedError(
                    f"Seule l'autorité du territoire désigne ses directeurs : vous ne désignez que pour "
                    f"{nom_unite(territoire)}."
                )
            periode = self.periode_visee(periode_code)
            if module_id is None:
                raise BusinessRuleError("Choisissez le module.")
            module = self.db.get(Module, module_id)
            if module is None:
                raise NotFoundError("Module introuvable.")
            return periode, module, territoire, None
        if acteur.role_code in (*DESIGNENT_DIRECTEURS, RoleCode.SECRETAIRE_GENERAL):
            raise PermissionDeniedError(
                "Seul le directeur du module désigne ses suppléants et ses agents : le président de l'APC ou le wali désigne le directeur."
            )
        periode = self.periode_visee(periode_code)
        directeur = self.directeur_de(acteur, periode)
        if directeur is None:
            raise PermissionDeniedError(
                f"Seul le directeur désigné du module pour {periode.libelle} désigne ses suppléants et ses agents."
            )
        ici = f"module {directeur.module.numero} — {nom_unite(directeur.territoire)}"
        if module_id is not None and module_id != directeur.module_id or territoire_id is not None and territoire_id != directeur.territoire_id:
            raise PermissionDeniedError(f"Vous ne désignez que dans votre module ({ici}).")
        return periode, directeur.module, directeur.territoire, directeur

    def refus(self, compte: User, role: str, periode: Periode, module: Module, unite: Territoire) -> str | None:
        """Raison exacte pour laquelle ce compte ne peut pas être désigné (None : candidat). Même règle pour la liste
        des candidats et pour la désignation."""
        qui = compte.nom_complet
        if not compte.actif:
            return f"{qui} : compte désactivé, il ne peut pas être désigné(e)."
        occupe = self.occupation(compte.id, periode.id)
        if occupe is not None:
            return f"{qui} est déjà désigné(e) {fonction_courte(occupe)} pour {periode.libelle}."
        if compte.role_code in ROLES_MODULE:
            if not self.futur(periode):
                return (f"{qui} a déjà un rôle ({role_libelle(compte.role_code)}) pour le semestre en cours : il ne peut "
                        f"être désigné(e) que pour le prochain semestre.")
        elif compte.role_code != RoleCode.SANS_ROLE:
            return f"{qui} a déjà un rôle ({role_libelle(compte.role_code)}) : il ne peut pas être désigné(e)."
        attendu = PROFIL_ATTENDU[role]
        if compte.profil != attendu:
            if not compte.profil:
                return f"{qui} n'a pas de profil : l'administrateur doit d'abord le choisir (responsable ou agent)."
            quoi = {DIRECTEUR: "un directeur", SUPPLEANT: "un suppléant (PCO)", AGENT: "un agent"}[role]
            return f"{qui} a le profil {compte.profil} : {quoi} est choisi parmi les comptes au profil {attendu}."
        t = compte.territoire
        if role in (DIRECTEUR, SUPPLEANT):
            if compte.territoire_id != unite.id:
                return f"{qui} n'est pas rattaché(e) à {nom_unite(unite)}."
        elif t is None or t.type != "commune" or t.id not in self.territoires.descendant_ids(unite):
            ou = f"une commune de la {nom_unite(unite)}" if unite.type == "wilaya" else unite.nom
            return f"{qui} n'est pas rattaché(e) à {ou} : un agent est rattaché à une commune."
        # Une personne déjà rattachée à un module (rôle actuel) n'est proposée que dans ce module.
        if compte.module_id is not None and compte.module_id != module.id:
            autre = compte.module.numero if compte.module is not None else "?"
            return f"{qui} est rattaché(e) au module {autre} : il ne peut être désigné(e) que dans ce module."
        if compte.organisme is not None and compte.organisme.module_id not in (None, module.id):
            return f"{qui} appartient à « {compte.organisme.nom} », qui ne fait pas partie du module {module.numero}."
        return None

    def _visible(self, compte: User, unite: Territoire) -> bool:
        """Compte dont le refus peut être expliqué (nom et raison) : un compte de l'organisation de la wilaya. Un
        citoyen n'est jamais nommé dans un refus : on ne doit pas pouvoir lister la population par les identifiants
        (t1-droits-1). Hors de la wilaya : introuvable, comme avant."""
        return compte.role_code != RoleCode.CITOYEN and compte.territoire_id in self._perimetre(unite)

    def candidats(self, acteur: User, role: str, periode_code: str, module_id: int | None = None,
                  q: str | None = None, territoire_id: int | None = None) -> list[User]:
        """Comptes que l'acteur peut désigner à ce rôle : exactement ceux que la désignation accepterait."""
        periode, module, unite, _ = self.contexte(acteur, role, periode_code, module_id, territoire_id)
        if role == AGENT:
            territoires = {i for i in self.territoires.descendant_ids(unite)}
        else:
            territoires = {unite.id}
        roles = {RoleCode.SANS_ROLE.value} | (set(ROLES_MODULE) if self.futur(periode) else set())
        stmt = select(User).where(User.actif.is_(True), User.territoire_id.in_(territoires), User.role_code.in_(roles))
        if q and q.strip():
            like = f"%{q.strip().lower()}%"
            stmt = stmt.where(or_(func.lower(User.nom_complet).like(like), func.lower(User.email).like(like)))
        comptes = self.db.scalars(stmt.order_by(User.nom_complet)).unique().all()
        return [u for u in comptes if self.refus(u, role, periode, module, unite) is None]

    # ------------------------------------------------------------------ désigner

    def _terminer(self, d: Designation, motif: str, retrait: bool = False) -> None:
        """Fin d'une désignation : « terminée » (remplacement) ou « retirée » (retrait, ou avant l'entrée en vigueur)."""
        if d.etat in ETATS_ACTIFS:
            d.etat = "retiree" if retrait else "terminee"
            d.fin_le = self.date_effet(d.periode)
        else:
            d.etat = "retiree"
        d.motif_fin = motif[:1000]

    def _tache_en_cours(self, compte: User) -> bool:
        from app.modules.interventions.repository import InterventionRepository

        return bool(InterventionRepository(self.db).active_counts({compte.id}).get(compte.id))

    def _fiches_du_directeur(self, d: Designation, nouveau: User | None, ancien_id: int | None) -> None:
        """Fiches des plans ORSEC du semestre en rédaction : le nouveau directeur les remplit (fiches à remplir ou à
        corriger) ; sans remplaçant, elles n'ont plus de rédacteur jusqu'à la désignation suivante."""
        from app.modules.redaction.models import FichePlan, PlanOrsec

        fiches = self.db.scalars(
            select(FichePlan).join(PlanOrsec, FichePlan.plan_id == PlanOrsec.id).where(
                PlanOrsec.territoire_id == d.territoire_id, PlanOrsec.periode_id == d.periode_id,
                PlanOrsec.etat == "en_redaction", FichePlan.module_id == d.module_id,
                FichePlan.etat.in_(("a_remplir", "a_corriger")))
        ).all()
        for fiche in fiches:
            if nouveau is not None:
                if fiche.redacteur_id == nouveau.id:
                    continue
                fiche.redacteur_id = nouveau.id
                notifier(self.db, [nouveau], Evenement.FICHE_DEMANDEE,
                         f"Vous êtes désigné(e) directeur du module {d.module.numero} : remplissez la fiche de votre "
                         f"module dans le plan ORSEC de {d.periode.libelle} ({d.territoire.nom}).", "fiche", fiche.id)
            elif ancien_id is None or fiche.redacteur_id == ancien_id:
                fiche.redacteur_id = None
        self.db.flush()

    def designer(self, par: User, compte_id: int, role: str, periode_code: str = "en_cours",
                 module_id: int | None = None, territoire_id: int | None = None, disponible: bool | None = None,
                 via_admin: User | None = None, demande_id: int | None = None) -> Designation:
        """Désigne un compte existant. Tous les contrôles précèdent toute écriture."""
        with atomic(self.db):
            horloge.verrouiller_cycle(self.db)
            periode, module, unite, _ = self.contexte(par, role, periode_code, module_id, territoire_id)
            compte = self.db.get(User, compte_id)
            if compte is None or not self._visible(compte, unite):
                raise NotFoundError("Compte introuvable.")
            raison = self.refus(compte, role, periode, module, unite)
            if raison:
                raise BusinessRuleError(raison)
            fige = self.plan_fige(unite.id, periode)
            if fige:
                raise ConflictError(fige)
            futur = self.futur(periode)
            maintenue = not futur and bool(self.maintenues(module.id, unite.id, periode))
            occupants = self.occupants(module.id, unite.id, periode, role)
            remplaces: list[Designation] = []
            if role == DIRECTEUR:
                remplaces = occupants
            elif role == SUPPLEANT and len(occupants) >= SUPPLEANTS_MAX:
                raise BusinessRuleError("Deux suppléants au plus : retirez d'abord un suppléant.")
            elif role == AGENT and len(occupants) >= MEMBRES_MAX:
                raise BusinessRuleError(f"{MEMBRES_MAX} agents au plus par module.")
            # Demande du chef de projet (09/12) : la désignation d'un directeur par le P/APC ou le wali vaut pour tout le
            # semestre ; elle ne se remplace pas. Seule une reprise par la plateforme (sans auteur) cède la place à la
            # première désignation de l'autorité.
            definitives = [o for o in remplaces if o.designe_par_id is not None]
            if role == DIRECTEUR and definitives:
                raise ConflictError(
                    f"Le module {module.numero} a déjà un directeur désigné pour {periode.libelle} "
                    f"({definitives[0].compte.nom_complet}) : la désignation vaut pour tout le semestre, elle ne se "
                    f"remplace pas."
                )
            plan = self.plan_bloquant(unite.id)
            if plan is not None and any(d.etat in ETATS_ACTIFS for d in remplaces):
                raise ConflictError(
                    f"Plan ORSEC déclenché sur {plan.territoire.nom} : l'équipe du module ne change pas avant la levée."
                )
            # Plus aucun contrôle après ce point : écritures.
            etat = "prevue" if futur or maintenue else "en_vigueur"
            touches: list[User] = []
            for ancien in remplaces:
                actif_avant = ancien.etat in ETATS_ACTIFS
                self._terminer(ancien, f"Remplacé par {compte.nom_complet}")
                journaliser(self.db, par, "DESIGNATION_REMPLACEE", "designation", ancien.id, compte=ancien.compte_id,
                            remplace_par=compte.id, periode=periode.libelle)
                notifier(self.db, [ancien.compte], Evenement.DESIGNATION,
                         f"Votre désignation ({ancien.libelle}, {periode.libelle}) prend fin : {compte.nom_complet} vous "
                         f"remplace.", "designation", ancien.id)
                if role == DIRECTEUR:
                    self._prevenir_sg(par, ancien, f"Remplacement : {compte.nom_complet} remplace "
                                      f"{ancien.compte.nom_complet} ({ancien.libelle}, {periode.libelle}).")
                if actif_avant:
                    touches.append(ancien.compte)
            d = Designation(
                periode_id=periode.id, compte_id=compte.id, role_code=role, module_id=module.id, territoire_id=unite.id,
                etat=etat, designe_par_id=par.id, designe_le=_now(),
                debut_le=self.date_effet(periode) if etat == "en_vigueur" else None,
                nom_complet=compte.nom_complet[:120], libelle=libelle_designation(role, module, unite)[:200],
            )
            self.db.add(d)
            self.db.flush()
            self.db.refresh(d)
            for ancien in touches:
                self.appliquer_droits(ancien)
            if etat == "en_vigueur":
                self.appliquer_droits(compte, disponible)
            if role == DIRECTEUR:
                self._fiches_du_directeur(d, compte, None)
            self._notifier_designation(par, d, maintenue)
            journaliser(
                self.db, par, "DESIGNATION_FAITE", "designation", d.id, compte=compte.id, role=role,
                module=module.numero, territoire=unite.nom, periode=periode.libelle, etat=etat,
                via_admin=via_admin.id if via_admin else None, demande=demande_id,
            )
        self.db.refresh(d)
        return d

    def _notifier_designation(self, par: User, d: Designation, maintenue: bool) -> None:
        if d.role_code == DIRECTEUR:
            autorite = "Le wali" if d.territoire.type == "wilaya" else "Le président de l'APC"
            qui = f"{autorite} {de_unite(d.territoire)}"
        else:
            qui = f"{par.nom_complet}, directeur du module {d.module.numero},"
        texte = f"{qui} vous désigne {d.libelle} pour {d.periode.libelle}."
        if d.etat == "en_vigueur":
            texte += " Vos accès sont ouverts."
        elif maintenue:
            texte = texte[:-1] + ", à partir de la levée du plan ORSEC en cours (l'équipe ne change pas avant)."
        else:
            texte = texte[:-1] + f", à partir du {calc.jj_mm_aaaa(d.periode.debut)}."
            if d.role_code == DIRECTEUR:
                texte += " Préparez dès maintenant vos deux suppléants et vos agents."
        notifier(self.db, [d.compte], Evenement.DESIGNATION, texte, "designation", d.id)
        if d.role_code == DIRECTEUR:
            debut = "à partir de la levée du plan en cours" if maintenue else (
                "en vigueur" if d.etat == "en_vigueur" else f"à partir du {calc.jj_mm_aaaa(d.periode.debut)}")
            self._prevenir_sg(par, d, f"Désignation : {d.compte.nom_complet} est désigné(e) {d.libelle} pour "
                              f"{d.periode.libelle} ({debut}), par {par.nom_complet}.")

    def _prevenir_sg(self, par: User, d: Designation, texte: str) -> None:
        """Le SG du territoire est informé de chaque désignation, remplacement ou retrait d'un directeur (retour du
        test du 06/12). Information seulement : il ne désigne pas (décret 19-59, art. 43 : P/APC ou wali)."""
        from app.modules.auth.repository import UserRepository

        sgs = [u for u in UserRepository(self.db).active({RoleCode.SECRETAIRE_GENERAL}, None, {d.territoire_id})
               if u.id != par.id]
        if sgs:
            notifier(self.db, sgs, Evenement.DESIGNATION, texte, "designation", d.id)

    # ------------------------------------------------------------------ retirer

    def peut_gerer(self, user: User, d: Designation) -> bool:
        """P/APC ou wali du territoire pour un directeur ; directeur de l'unité (même semestre) pour son équipe."""
        if d.role_code == DIRECTEUR:
            return user.role_code in DESIGNENT_DIRECTEURS and user.territoire_id == d.territoire_id
        if user.role_code in (*DESIGNENT_DIRECTEURS, RoleCode.SECRETAIRE_GENERAL):
            return False
        directeur = self.directeur_de(user, d.periode)
        return directeur is not None and (directeur.module_id, directeur.territoire_id) == (d.module_id, d.territoire_id)

    def retirer(self, par: User, designation_id: int, motif: str | None) -> Designation:
        texte = exiger_motif(motif)
        with atomic(self.db):
            horloge.verrouiller_cycle(self.db)
            d = self.get(designation_id)
            if not self.peut_gerer(par, d):
                # Hors de son territoire : « introuvable », sans dire quels modules sont pourvus ailleurs (t1-droits-4).
                if d.territoire_id != par.territoire_id:
                    raise NotFoundError("Désignation introuvable.")
                if d.role_code == DIRECTEUR:
                    raise PermissionDeniedError(
                        f"Seule l'autorité {de_unite(d.territoire)} (président de l'APC ou wali) retire le directeur d'un module."
                    )
                raise PermissionDeniedError(
                    f"Seul le directeur du module {d.module.numero} {de_unite(d.territoire)} retire ses suppléants et ses agents."
                )
            if d.etat not in ETATS_OCCUPANTS:
                raise ConflictError("Cette désignation est déjà terminée ou retirée.")
            # Demande du chef de projet (09/12) : personne ne retire une personne désignée (directeur par le P/APC ou le
            # wali, suppléant ou agent par le directeur) ; la désignation vaut pour tout le semestre. La possibilité de
            # modifier une équipe sera décidée plus tard.
            raise ConflictError(
                "Une désignation vaut pour tout le semestre : elle ne se retire pas."
                if d.role_code != DIRECTEUR else
                "La désignation d'un directeur de module vaut pour tout le semestre : elle ne se retire pas."
            )
            active = d.etat in ETATS_ACTIFS
            if active:
                plan = self.plan_bloquant(d.territoire_id)
                if plan is not None:
                    raise ConflictError(
                        f"Plan ORSEC déclenché sur {plan.territoire.nom} : l'équipe du module ne change pas avant la levée."
                    )
                if d.role_code == AGENT and self._tache_en_cours(d.compte):
                    raise ConflictError(
                        f"{d.compte.nom_complet} a une tâche en cours : le PCO doit d'abord la terminer ou la confier à "
                        f"un autre agent."
                    )
            self._terminer(d, texte, retrait=True)
            self.db.flush()
            if active:
                self.appliquer_droits(d.compte)
            if d.role_code == DIRECTEUR:
                self._fiches_du_directeur(d, None, d.compte_id)
            notifier(self.db, [d.compte], Evenement.DESIGNATION,
                     f"Votre désignation ({d.libelle}, {d.periode.libelle}) est retirée : {texte}", "designation", d.id)
            if d.role_code == DIRECTEUR:
                self._prevenir_sg(par, d, f"Retrait : {d.compte.nom_complet} n'est plus {d.libelle} "
                                  f"({d.periode.libelle}). Motif : {texte}")
            journaliser(self.db, par, "DESIGNATION_RETIREE", "designation", d.id, compte=d.compte_id, motif=texte,
                        periode=d.periode.libelle)
        self.db.refresh(d)
        return d

    # ------------------------------------------------------------------ directeur indisponible : le suppléant n° 1

    def basculer_suppleant(self, par: User, designation_id: int, motif: str | None,
                           precision: str | None = None) -> BasculeSuppleant:
        """Décision du chef de projet (11/12) : l'équipe reste figée pendant le semestre, avec une seule exception. Si
        le directeur d'un module meurt ou ne peut plus exercer, son suppléant n° 1 prend le commandement. C'est le wali
        ou le P/APC du territoire qui le constate (décret 19-59, art. 43 : il désigne les directeurs), avec un motif
        prédéfini. Permis même quand le plan du semestre est approuvé (équipe figée) ou déclenché : le module ne doit
        pas rester sans chef. Aucune autre personne : sans suppléant en fonction, refus."""
        code = (motif or "").strip()
        if code not in MOTIFS_BASCULE:
            raise BusinessRuleError(
                "Motif : " + ", ".join(m.lower() for m in MOTIFS_BASCULE.values()) + " (choisissez dans la liste)."
            )
        texte = " ".join((precision or "").split()) or None
        if texte is not None and len(texte) > PRECISION_BASCULE_MAX:
            raise BusinessRuleError(f"Précision : {PRECISION_BASCULE_MAX} caractères au plus.")
        libelle_motif = MOTIFS_BASCULE[code]
        with atomic(self.db):
            horloge.verrouiller_cycle(self.db)
            d = self.get(designation_id)
            if d.territoire_id != par.territoire_id:
                # Hors de son territoire : « introuvable », comme pour le retrait (t1-droits-4).
                raise NotFoundError("Désignation introuvable.")
            if par.role_code not in DESIGNENT_DIRECTEURS:
                raise PermissionDeniedError(
                    f"Seule l'autorité {de_unite(d.territoire)} (président de l'APC ou wali) constate qu'un directeur ne "
                    f"peut plus exercer et passe le commandement à son suppléant n° 1."
                )
            if d.role_code != DIRECTEUR:
                raise BusinessRuleError("Seul le directeur d'un module passe le commandement à son suppléant n° 1.")
            if d.etat not in ETATS_ACTIFS:
                raise ConflictError(
                    "Cette désignation de directeur est déjà terminée ou retirée." if d.etat not in ETATS_OCCUPANTS else
                    f"Ce directeur n'est pas encore en fonction (désigné pour {d.periode.libelle}) : rien à remplacer."
                )
            suppleants = self.suppleants_en_fonction(d)
            if not suppleants:
                raise BusinessRuleError(
                    f"Le module {d.module.numero} n'a aucun suppléant en fonction : personne ne peut prendre le "
                    f"commandement. Pendant le semestre, aucune autre personne n'est désignée."
                )
            n1 = suppleants[0]
            nouveau, ancien = n1.compte, d.compte
            # Plus aucun contrôle après ce point : écritures.
            autres = [o for o in self.occupants(d.module_id, d.territoire_id, d.periode, DIRECTEUR)
                      if o.id != d.id and o.etat in ETATS_ACTIFS]
            for o in [d, *autres]:
                self._terminer(o, f"{libelle_motif} : le suppléant n° 1, {nouveau.nom_complet}, prend le commandement"
                               + (f" ({texte})" if texte else "") + ".")
            self._terminer(n1, f"Prend le commandement du module {d.module.numero} ({libelle_motif.lower()} du "
                               f"directeur {ancien.nom_complet}).")
            self.db.flush()
            nouvelle = Designation(
                periode_id=d.periode_id, compte_id=nouveau.id, role_code=DIRECTEUR, module_id=d.module_id,
                territoire_id=d.territoire_id, etat="en_vigueur", designe_par_id=par.id, designe_le=_now(),
                debut_le=self.date_effet(d.periode), nom_complet=nouveau.nom_complet[:120],
                libelle=libelle_designation(DIRECTEUR, d.module, d.territoire)[:200],
            )
            self.db.add(nouvelle)
            self.db.flush()
            self.db.refresh(nouvelle)
            for o in autres:
                if o.compte_id != nouveau.id:
                    self.appliquer_droits(o.compte)
            self.appliquer_droits(ancien)
            self.appliquer_droits(nouveau)
            # Plan déclenché : qui n'est plus PCO (ni directeur de la Protection civile) sort de la tente du PCO.
            from app.modules.postes_commandement.service import PosteCommandementService

            for compte in (ancien, nouveau):
                PosteCommandementService(self.db).sortir_si_plus_pco(compte)
            self._fiches_du_directeur(nouvelle, nouveau, ancien.id)
            # Les 4 motifs disent que l'ancien directeur ne peut plus exercer : ses désignations prévues pour les
            # semestres suivants sont retirées aussi. Sinon, au changement de semestre, la bascule les ferait entrer en
            # vigueur et il redeviendrait directeur (décès, mutation...). Ses fiches du plan suivant n'ont plus de
            # rédacteur jusqu'à la nouvelle désignation.
            futures = list(self.db.scalars(
                select(Designation).join(Periode, Designation.periode_id == Periode.id)
                .where(Designation.compte_id == ancien.id, Designation.etat == "prevue",
                       Periode.debut > d.periode.debut)
                .order_by(Periode.debut, Designation.id)
            ))
            for f in futures:
                self._terminer(f, f"{libelle_motif} constaté(e) le {calc.jj_mm_aaaa(horloge.aujourdhui(self.db))} : "
                               f"ne peut plus exercer.", retrait=True)
            self.db.flush()
            for f in futures:
                if f.role_code == DIRECTEUR:
                    self._fiches_du_directeur(f, None, ancien.id)
            bascule = BasculeSuppleant(
                periode_id=d.periode_id, territoire_id=d.territoire_id, module_id=d.module_id, ancienne_id=d.id,
                suppleance_id=n1.id, nouvelle_id=nouvelle.id, ancien_nom=ancien.nom_complet[:120],
                nouveau_nom=nouveau.nom_complet[:120], motif=code, precision=texte, par_id=par.id, faite_le=_now(),
            )
            self.db.add(bascule)
            self.db.flush()
            # Notifications : le nouveau directeur, l'ancien (sauf décès), le SG, le reste de l'équipe du module.
            autorite = "Le wali" if d.territoire.type == "wilaya" else "Le président de l'APC"
            module = f"module {d.module.numero} {de_unite(d.territoire)}"
            raison = libelle_motif.lower() + (f", {texte}" if texte else "")
            notifier(self.db, [nouveau], Evenement.DESIGNATION,
                     f"{autorite} {de_unite(d.territoire)} constate que {ancien.nom_complet} ne peut plus diriger le "
                     f"{module} ({raison}). Suppléant n° 1, vous prenez le commandement : vous êtes désormais "
                     f"{nouvelle.libelle} pour {d.periode.libelle}. Vos accès de directeur sont ouverts.",
                     "designation", nouvelle.id)
            if code != "deces":
                notifier(self.db, [ancien], Evenement.DESIGNATION,
                         f"Votre désignation ({d.libelle}, {d.periode.libelle}) prend fin ({raison}) : votre suppléant "
                         f"n° 1, {nouveau.nom_complet}, prend le commandement du module.", "designation", d.id)
            self._prevenir_sg(par, nouvelle, f"Changement de directeur du {module} : {nouveau.nom_complet}, suppléant "
                              f"n° 1, remplace {ancien.nom_complet} ({raison}), par décision de {par.nom_complet}.")
            equipe = [o.compte for o in self.occupants(d.module_id, d.territoire_id, d.periode)
                      if o.etat in ETATS_ACTIFS and o.role_code in (SUPPLEANT, AGENT)
                      and o.compte_id not in (nouveau.id, ancien.id)]
            if equipe:
                notifier(self.db, equipe, Evenement.DESIGNATION,
                         f"Le {module} change de directeur : {nouveau.nom_complet} (suppléant n° 1) remplace "
                         f"{ancien.nom_complet} ({libelle_motif.lower()}).", "designation", nouvelle.id)
            for f in futures:
                quoi = f"{f.libelle}, {f.periode.libelle}"
                if code != "deces":
                    notifier(self.db, [ancien], Evenement.DESIGNATION,
                             f"Votre désignation prévue ({quoi}) est retirée : {raison}.", "designation", f.id)
                if f.role_code == DIRECTEUR:
                    # Le SG prépare le semestre ; le P/APC ou le wali désignera un nouveau directeur (art. 43).
                    self._prevenir_sg(par, f, f"Poste à redésigner : {ancien.nom_complet} était désigné(e) {quoi} ; "
                                      f"cette désignation prévue est retirée ({raison}).")
                else:
                    # Le directeur prévu de l'unité désigne ses suppléants et ses agents : il complète son équipe.
                    chefs = [o.compte for o in self.occupants(f.module_id, f.territoire_id, f.periode, DIRECTEUR)]
                    notifier(self.db, chefs, Evenement.DESIGNATION,
                             f"{ancien.nom_complet} ne fera pas partie de votre équipe ({quoi}) : {raison}. Désignez "
                             f"quelqu'un d'autre si besoin.", "designation", f.id)
            if code == "deces":
                # Le compte reste actif tant que l'administrateur ne l'a pas désactivé : il est prévenu.
                notifier(self.db, admins_de(self.db, d.territoire), Evenement.DESIGNATION,
                         f"Décès de {ancien.nom_complet} ({d.libelle}) constaté par {par.nom_complet} : désactivez son "
                         f"compte ({ancien.email}).", "designation", d.id)
            journaliser(
                self.db, par, "DIRECTEUR_SUPPLEE", "designation", nouvelle.id, ancien=ancien.id,
                ancien_nom=ancien.nom_complet, nouveau=nouveau.id, nouveau_nom=nouveau.nom_complet, motif=code,
                motif_libelle=libelle_motif, precision=texte, module=d.module.numero, territoire=d.territoire.nom,
                periode=d.periode.libelle, ancienne_designation=d.id, suppleance=n1.id, bascule=bascule.id,
                prevues_retirees=[f.id for f in futures],
            )
        self.db.refresh(bascule)
        return bascule

    def bascules_de(self, territoire_id: int, periode_id: int) -> list[BasculeSuppleant]:
        """Changements de directeur du semestre (fiche 10 du plan ORSEC), du plus ancien au plus récent."""
        return list(self.db.scalars(select(BasculeSuppleant).where(
            BasculeSuppleant.territoire_id == territoire_id, BasculeSuppleant.periode_id == periode_id,
        ).order_by(BasculeSuppleant.faite_le, BasculeSuppleant.id)))

    # ------------------------------------------------------------------ reprendre l'équipe (un clic)

    def reprendre_equipe(self, par: User, periode_code: str = "prochaine") -> tuple[list[Designation], list[dict]]:
        """Prochain semestre : le SG reprend les directeurs actuels (modules sans directeur prévu) ; le directeur prévu
        reprend les suppléants et les agents actuels de son unité. Chaque personne non reprise est citée avec la raison."""
        if periode_code != "prochaine":
            raise BusinessRuleError("On reprend l'équipe actuelle pour le prochain semestre seulement.")
        prochaine = self.periode_visee("prochaine")
        en_cours = self.en_cours()
        creees: list[Designation] = []
        non_reprises: list[dict] = []

        def essayer(compte: User, role: str, module_id: int | None = None) -> None:
            try:
                creees.append(self.designer(par, compte.id, role, "prochaine", module_id))
            except DomainError as exc:
                non_reprises.append({"compte_id": compte.id, "nom": compte.nom_complet, "raison": exc.message})

        with atomic(self.db):
            if par.role_code in DESIGNENT_DIRECTEURS:
                territoire = par.territoire
                if territoire is None or territoire.type not in ("commune", "wilaya"):
                    raise PermissionDeniedError("Seul le président de l'APC ou le wali reprend les directeurs.")
                for module in self.db.scalars(select(Module).order_by(Module.numero)):
                    if self.occupants(module.id, territoire.id, prochaine, DIRECTEUR):
                        continue
                    for actuel in self.equipe(module.id, territoire.id, en_cours):
                        if actuel.role_code == DIRECTEUR and actuel.etat in ETATS_ACTIFS:
                            essayer(actuel.compte, DIRECTEUR, module.id)
            else:
                directeur = self.directeur_de(par, prochaine)
                if directeur is None:
                    raise PermissionDeniedError(
                        f"Seul le directeur désigné du module pour {prochaine.libelle} reprend son équipe."
                    )
                for role in (SUPPLEANT, AGENT):
                    for actuel in self.equipe(directeur.module_id, directeur.territoire_id, en_cours):
                        if actuel.role_code == role and actuel.etat in ETATS_ACTIFS:
                            essayer(actuel.compte, role)
        return creees, non_reprises

    # ------------------------------------------------------------------ écrans

    def unites(self, sg: User, periode_code: str) -> tuple[Periode, list[dict]]:
        """Les 13 modules du territoire du SG pour ce semestre : directeur, suppléants, nombre d'agents."""
        if sg.role_code not in DESIGNENT_DIRECTEURS or sg.territoire is None or sg.territoire.type not in ("commune", "wilaya"):
            raise PermissionDeniedError("Seul le président de l'APC (commune) ou le wali (wilaya) désigne les directeurs.")
        periode = self.periode_visee(periode_code)
        territoire = sg.territoire
        bloque = self.plan_bloquant(territoire.id) is not None
        fige = self.plan_fige(territoire.id, periode)
        lignes = []
        for module in self.db.scalars(select(Module).order_by(Module.numero)):
            gens = self.equipe(module.id, territoire.id, periode)
            directeurs = [d for d in gens if d.role_code == DIRECTEUR]
            directeur = directeurs[-1] if directeurs else None
            suppleants = self.ordonner_suppleants(module.id, territoire.id, periode.id,
                                                  [d for d in gens if d.role_code == SUPPLEANT])
            # Directeur en fonction : le suppléant qui prendrait le commandement s'il ne pouvait plus exercer.
            n1 = None
            if directeur is not None and directeur.etat in ETATS_ACTIFS:
                en_fonction = self.suppleants_en_fonction(directeur)
                n1 = en_fonction[0] if en_fonction else None
            lignes.append({
                "module": module,
                "titre_directeur": titre_autorite(module.numero, territoire.type),
                "directeur": directeur,
                "suppleants": suppleants,
                "suppleant_n1": n1,
                "agents": sum(1 for d in gens if d.role_code == AGENT),
                "bloque": bloque,
                "plan_fige": fige,
                "compte_inactif": directeur is not None and not directeur.compte.actif,
                "reconduite": directeur is not None and directeur.etat == "reconduite",
            })
        return periode, lignes

    def periodes_possibles(self, user: User) -> list[str]:
        possibles = []
        if self.directeur_de(user, self.en_cours()) is not None:
            possibles.append("en_cours")
        if self.directeur_de(user, self.prochaine()) is not None:
            possibles.append("prochaine")
        return possibles

    def mon_equipe(self, user: User, periode_code: str | None = None) -> dict:
        possibles = self.periodes_possibles(user)
        if periode_code is None:
            periode_code = possibles[0] if possibles else "en_cours"
        periode = self.en_cours() if periode_code == "en_cours" else self.prochaine()
        directeur = self.directeur_de(user, periode)
        maintenu = None
        if directeur is None and periode_code == "en_cours":
            maintenu = self.directeur_maintenu(user)
        if directeur is None and maintenu is None:
            raise PermissionDeniedError(
                f"Vous n'êtes pas désigné(e) directeur d'un module pour {periode.libelle} : pas d'équipe à composer."
            )
        if maintenu is not None:
            # Bascule reportée : l'équipe maintenue (lecture seule, elle ne change pas avant la levée).
            gens = [d for d in self.maintenues(maintenu.module_id, maintenu.territoire_id, periode)
                    if d.periode_id == maintenu.periode_id]
            return {
                "periode": maintenu.periode,
                "periode_code": periode_code,
                "directeur": maintenu,
                "suppleants": [d for d in gens if d.role_code == SUPPLEANT],
                "agents": [d for d in gens if d.role_code == AGENT],
                "periodes_possibles": possibles,
                "bloque": True,
                "plan_fige": None,
                "fenetre_ouverte": horloge.fenetre_ouverte(self.db),
            }
        gens = self.equipe(directeur.module_id, directeur.territoire_id, periode)
        return {
            "periode": periode,
            "periode_code": periode_code,
            "directeur": directeur,
            "suppleants": self.ordonner_suppleants(directeur.module_id, directeur.territoire_id, periode.id,
                                                   [d for d in gens if d.role_code == SUPPLEANT]),
            "agents": [d for d in gens if d.role_code == AGENT],
            "periodes_possibles": possibles,
            "bloque": self.plan_bloquant(directeur.territoire_id) is not None,
            "plan_fige": self.plan_fige(directeur.territoire_id, periode),
            "fenetre_ouverte": horloge.fenetre_ouverte(self.db),
        }


def admins_de(db: Session, territoire: Territoire) -> list[User]:
    """Administrateurs dont la wilaya contient ce territoire."""
    from app.modules.auth.repository import UserRepository

    return [u for u in UserRepository(db).active({RoleCode.ADMIN}) if territoire.id in wilaya_administree(db, u)]
