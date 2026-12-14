"""L3 (11/12, Jira EQ02-452) : mise en alerte d'un territoire par son autorité, sans déclencher le plan.

Bases :
- décret 19-59, art. 27 (wilaya) et 34 (commune) : le wali et le président de l'APC mettent leur territoire en alerte
  face à une menace ; art. 27 al. 2 : le wali en informe le ministre de l'Intérieur ;
- loi 24-04, art. 2 (définition de l'alerte) et 21 (dispositif national d'alerte « permettant l'information des
  citoyens quant à la probabilité et/ou à l'imminence » d'un aléa) ; y joindre les consignes du type est un choix de
  l'application.

Ce que fait l'application (le reste relève de ses CHOIX, à faire valider) :
- le wali (wilaya) ou le président de l'APC (commune), ou leur représentant en cours (L2), met son territoire en alerte
  pour un type de catastrophe (C1 à C10), avec un motif prédéfini (cas des art. 27 et 34) et une précision dictée. Le plan n'est
  PAS déclenché ;
- les PCO et PCF des modules prévus pour ce type en phase d'urgence (table `ModuleParType`) sont prévenus, sur le
  territoire du plan qui serait déclenché (la commune et sa wilaya, ou la wilaya et ses communes), pour se préparer ;
- alerte d'une wilaya : le compte du ministre est prévenu s'il existe ; sinon, aucun compte n'est inventé : l'alerte est
  marquée « à transmettre », le wali en est prévenu et télécharge le document (PDF) pour le transmettre par ses canaux
  (même logique que les points au niveau supérieur, `points_superieurs.py`) ;
- les citoyens du territoire (les communes de la wilaya pour une alerte de wilaya) sont prévenus dans l'application, à
  la mise en alerte et à sa levée, avec les consignes du type saisies par l'administrateur (rien n'est inventé ; pas de
  SMS) ;
- l'autorité lève l'alerte à la main (motif prédéfini) ; déclencher ensuite le plan du même type reste possible et
  clôt l'alerte (`clore_par_plan`, appelé par `PlanService.declencher`) ;
- une seule alerte en cours par territoire, par type et par nature (réelle ou exercice) ; pas d'alerte réelle pour un
  type dont le plan réel est déjà actif sur le territoire (409) ; un exercice ne bloque jamais une alerte réelle, mais
  pas d'alerte d'exercice par-dessus un plan ou une alerte du même type (relecture du 12/12, choix de l'application) ;
- alerte d'exercice : rien au public (ni notification aux citoyens, ni bandeau, ni page publique) ;
- chaque action est journalisée (objet « alerte ») avec le marqueur d'exercice ; l'autorité représentée apprend ce que
  son représentant a fait en son nom.

La mise en alerte automatique des voisins et du niveau supérieur au déclenchement d'un plan reste en place
(`PlanService._cascade`, voir le commentaire qui l'accompagne).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.destinataires import (
    au_nom_de, autorites_crise, citoyens_de, conduit_crise, informer_autorite_representee, represente, roles_modules,
)
from app.modules.plans.models import (
    ALERTE_CLOSE_PAR_PLAN, MOTIFS_ALERTE, MOTIFS_ALERTE_PAR_NIVEAU, MOTIFS_LEVEE_ALERTE, MOTIFS_LEVEE_ALERTE_TOUS, AlerteAutorite, Plan,
)
from app.modules.plans.repository import PlanRepository
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import territoires_concernes

PRECISION_MAX = 1000
NIVEAUX_ALERTE = ("commune", "wilaya")
_ROLES_MODULE = {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}


def _now() -> datetime:
    return datetime.now(UTC)


def _precision(code: str, precision: str | None, libelles: dict[str, str], quoi: str) -> str:
    """Motif prédéfini connu ; précision dictée facultative, obligatoire (3 caractères) pour « autre »."""
    if code not in libelles:
        raise BusinessRuleError(f"{quoi} inconnu : choisissez-le dans la liste.")
    texte = (precision or "").strip()
    if len(texte) > PRECISION_MAX:
        raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
    if code == "autre" and len(texte) < 3:
        raise BusinessRuleError(f"{quoi} « Autre » : précisez-le.")
    return texte


def texte_motif(code: str | None, precision: str | None, libelles: dict[str, str]) -> str:
    libelle = libelles.get(code or "", code or "")
    precision = " ".join((precision or "").split())
    if code == "autre" and precision:
        return precision[:160]
    return f"{libelle} ({precision[:160]})" if precision else libelle


class AlerteAutoriteService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)

    # ------------------------------------------------------------------ territoire et droits

    def territoire_de(self, user: User) -> Territoire:
        """Territoire que le compte peut mettre en alerte : le sien, s'il en est l'autorité (commune, wilaya) ou le
        représentant en cours. Sinon 403."""
        territoire = user.territoire
        if territoire is None or territoire.type not in NIVEAUX_ALERTE or represente(user, territoire, self.db) is None:
            raise PermissionDeniedError(
                "Seuls le wali, le président de l'APC ou leur représentant mettent leur territoire en alerte."
            )
        return territoire

    def _territoires_module(self, territoire: Territoire) -> set[int]:
        """Comptes de module concernés : la commune et sa wilaya, ou la wilaya et ses communes (comme pour un plan)."""
        if territoire.type == "commune":
            return {territoire.id} | ({territoire.parent_id} if territoire.parent_id else set())
        return self.territoires.descendant_ids(territoire)

    def _national(self, territoire: Territoire) -> Territoire | None:
        return territoire.parent or self.territoires.national()

    # ------------------------------------------------------------------ lecture

    def get(self, alerte_id: int) -> AlerteAutorite:
        alerte = self.db.get(AlerteAutorite, alerte_id)
        if alerte is None:
            raise NotFoundError("Alerte introuvable.")
        return alerte

    def get_for(self, alerte_id: int, user: User) -> AlerteAutorite:
        alerte = self.get(alerte_id)
        if user.role_code != RoleCode.MINISTRE and alerte.territoire_id not in territoires_concernes(self.db, user):
            raise NotFoundError("Alerte introuvable.")
        return alerte

    def actives(self, territoire_ids: set[int] | None = None, exercice: bool | None = None) -> list[AlerteAutorite]:
        stmt = select(AlerteAutorite).where(AlerteAutorite.levee_le.is_(None))
        if territoire_ids is not None:
            stmt = stmt.where(AlerteAutorite.territoire_id.in_(territoire_ids))
        if exercice is not None:
            stmt = stmt.where(AlerteAutorite.exercice.is_(exercice))
        return list(self.db.scalars(stmt.order_by(AlerteAutorite.debut.desc(), AlerteAutorite.id.desc())))

    def lister(self, user: User) -> list[AlerteAutorite]:
        """Alertes en cours sur le territoire du compte (et ceux qu'il contient) ; le ministre les voit toutes."""
        scope = None if user.role_code == RoleCode.MINISTRE else territoires_concernes(self.db, user)
        return self.actives(scope)

    def de_commune(self, commune: Territoire) -> list[AlerteAutorite]:
        """Alertes réelles en cours qui couvrent une commune (la commune, puis sa wilaya), pour le citoyen."""
        ids = {commune.id} | {t.id for t in self.territoires.ancestors(commune) if t.type in NIVEAUX_ALERTE}
        return self.actives(ids, exercice=False)

    def peut_lever(self, user: User, alerte: AlerteAutorite) -> bool:
        return alerte.active and conduit_crise(user, alerte.territoire, self.db)

    def options(self, user: User) -> dict:
        """Formulaire : territoire, types (C1 à C10) avec l'indication de ceux déjà en plan ou en alerte, motifs."""
        territoire = self.territoire_de(user)
        plans = self.repo.actives({territoire.id})
        alertes = self.actives({territoire.id})
        # `plan_actif` / `en_alerte` : ce qui bloque une alerte réelle (plan ou alerte RÉELS) ; `bloque_exercice` : ce
        # qui bloque une alerte d'exercice (tout plan ou toute alerte du type). Voir `mettre`.
        en_plan = {p.type_code for p in plans if not p.exercice}
        en_alerte = {a.type_code for a in alertes if not a.exercice}
        occupes = {p.type_code for p in plans} | {a.type_code for a in alertes}
        return {
            "territoire": territoire,
            "types": [
                {"code": t.code, "libelle": t.libelle, "consignes": bool((t.consignes or "").strip()),
                 "plan_actif": t.code in en_plan, "en_alerte": t.code in en_alerte,
                 "bloque_exercice": t.code in occupes}
                for t in self.modules.list_types()
            ],
            # Motifs des art. 27 (wilaya) ou 34 (commune) selon le territoire.
            "motifs": MOTIFS_ALERTE_PAR_NIVEAU[territoire.type],
            "motifs_levee": MOTIFS_LEVEE_ALERTE,
        }

    # ------------------------------------------------------------------ mise en alerte

    def mettre(
        self, user: User, type_code: str, motif_code: str, precision: str | None = "", exercice: bool = False,
    ) -> AlerteAutorite:
        territoire = self.territoire_de(user)
        type_ = self.modules.get_type(type_code or "")
        if type_ is None:
            raise NotFoundError("Type de catastrophe inconnu.")
        texte = _precision(motif_code, precision, MOTIFS_ALERTE_PAR_NIVEAU[territoire.type], "Motif")
        # Relecture L3 du 12/12 (choix de l'application, à faire valider) : un exercice ne bloque jamais une alerte
        # réelle. Alerte réelle : refusée seulement si le plan RÉEL du type est déclenché ou si une alerte RÉELLE du
        # type est en cours. Alerte d'exercice : refusée si un plan du type est déclenché (réel ou exercice) ou si une
        # alerte du type est en cours (réelle ou exercice) : pas d'exercice par-dessus une vraie crise du même type.
        plan = self.repo.actif_du_type(territoire.id, type_.code)
        if plan is not None and (exercice or not plan.exercice):
            raise ConflictError(
                f"Le plan « {type_.libelle.lower()} » est déjà déclenché sur {territoire.nom} ({plan.reference}) : "
                "la mise en alerte n'a plus lieu d'être."
            )
        deja = next(
            (a for a in self.actives({territoire.id}) if a.type_code == type_.code and (exercice or not a.exercice)),
            None,
        )
        if deja is not None:
            raise ConflictError(
                f"{territoire.nom} est déjà en alerte pour « {type_.libelle.lower()} » ({deja.reference})."
            )
        with atomic(self.db):
            alerte = AlerteAutorite(
                territoire_id=territoire.id, niveau=territoire.type, type_code=type_.code, motif_code=motif_code,
                precision=texte, exercice=exercice, debut=_now(), mise_par_id=user.id,
            )
            self.db.add(alerte)
            self.db.flush()
            self.db.refresh(alerte)
            quoi = f"{territoire.nom} est mis en alerte ({type_.libelle.lower()}) par son autorité"
            motif = texte_motif(motif_code, texte, MOTIFS_ALERTE)
            # PCO et PCF des modules prévus pour ce type en phase d'urgence : ils se préparent.
            module_ids = {m.id for m in self.modules.modules_for(type_.code, "urgence")}
            modules = notifier(
                self.db, roles_modules(self.db, module_ids, self._territoires_module(territoire), _ROLES_MODULE),
                Evenement.ALERTE_AUTORITE,
                f"{quoi} : le plan n'est pas déclenché, votre module est prévu pour ce type de catastrophe. "
                f"Préparez-vous. Motif : {motif}.",
                "alerte", alerte.id, exercice=exercice,
            )
            if territoire.type == "wilaya":
                self._informer_ministre(alerte, motif)
            autorites_liees = self._informer_autorites_liees(alerte, motif, levee=False)
            self._informer_citoyens(alerte, levee=False)
            journaliser(
                self.db, user, "ALERTE_AUTORITE", "alerte", alerte.id, territoire=territoire.nom,
                niveau=territoire.type, type=type_.code, motif=motif_code, exercice=exercice,
                modules_prevenus=len(modules), ministre_prevenus=alerte.ministre_prevenus,
                autorites_liees_prevenues=autorites_liees, **au_nom_de(user, territoire, self.db),
            )
            informer_autorite_representee(
                self.db, user, territoire, f"{quoi}. Motif : {motif}", "alerte", alerte.id, exercice=exercice,
            )
        self.db.refresh(alerte)
        return alerte

    def _informer_ministre(self, alerte: AlerteAutorite, motif: str) -> None:
        """Décret 19-59, art. 27 al. 2 : le ministre de l'Intérieur est informé de la mise en alerte d'une wilaya. Sans
        compte actif du ministre, aucun compte n'est inventé : le wali transmet le document par ses canaux."""
        national = self._national(alerte.territoire)
        destinataires = autorites_crise(self.db, national) if national is not None else []
        notes = notifier(
            self.db, destinataires, Evenement.MISE_EN_ALERTE,
            f"La wilaya de {alerte.territoire.nom} est mise en alerte par le wali "
            f"({alerte.type_ref.libelle.lower()}), sans déclenchement du plan. Motif : {motif}.",
            "alerte", alerte.id, exercice=alerte.exercice,
        )
        alerte.ministre_prevenus = len(notes)
        if not notes:
            notifier(
                self.db, autorites_crise(self.db, alerte.territoire), Evenement.ALERTE_A_TRANSMETTRE,
                f"Mise en alerte {alerte.reference} enregistrée : aucun compte du ministre de l'Intérieur dans "
                "l'application. Téléchargez le document et transmettez-le par vos canaux (décret 19-59, art. 27).",
                "alerte", alerte.id, exercice=alerte.exercice,
            )
        self.db.flush()

    def _informer_autorites_liees(self, alerte: AlerteAutorite, motif: str, levee: bool) -> int:
        """Choix de l'application (corrections du 11/12, à valider) : l'art. 34 du décret 19-59 ne prévoit pas d'informer
        le wali de la mise en alerte d'une commune, ni l'art. 27 d'informer les P/APC de celle d'une wilaya. L'application
        le fait pour que chacun se prépare : alerte d'une commune, le wali (ou son représentant) est informé ; alerte
        d'une wilaya, les P/APC des communes de la wilaya (ou leurs représentants) sont prévenus. Même chose à la levée.
        Renvoie le nombre de comptes prévenus."""
        territoire = alerte.territoire
        if territoire.type == "commune":
            cibles = [territoire.parent] if territoire.parent is not None else []
        else:
            cibles = [t for t in self.territoires.children(territoire.id) if t.type == "commune"]
        destinataires = {u.id: u for t in cibles for u in autorites_crise(self.db, t)}
        libelle = alerte.type_ref.libelle.lower()
        if levee:
            message = f"Alerte levée pour {territoire.nom} ({libelle}). Motif : {motif}."
        elif territoire.type == "commune":
            message = (f"La commune de {territoire.nom} est mise en alerte ({libelle}) par son autorité, sans "
                       f"déclenchement du plan. Motif : {motif}.")
        else:
            message = (f"La wilaya de {territoire.nom} est mise en alerte ({libelle}) par le wali, sans déclenchement "
                       f"du plan : votre commune est concernée, préparez-vous. Motif : {motif}.")
        notes = notifier(
            self.db, list(destinataires.values()), Evenement.ALERTE_LEVEE if levee else Evenement.MISE_EN_ALERTE,
            message, "alerte", alerte.id, exercice=alerte.exercice,
        )
        return len(notes)

    def _informer_citoyens(self, alerte: AlerteAutorite, levee: bool) -> None:
        """Loi 24-04, art. 2 et 21 (information des citoyens par le dispositif d'alerte) : citoyens du territoire
        (communes de la wilaya pour une alerte de wilaya), dans
        l'application, avec les consignes du type saisies par l'administrateur (rien d'inventé). Pas de SMS.
        Alerte d'EXERCICE : rien au public (ni notification, ni bandeau, ni page publique), à la mise en alerte comme à
        la levée (relecture L3 du 12/12 ; choix de l'application, à faire valider)."""
        if alerte.exercice:
            return
        type_ = alerte.type_ref
        consignes = (type_.consignes or "").strip()
        if levee:
            message = (f"Fin de l'alerte ({type_.libelle.lower()}) pour {alerte.territoire.nom}. "
                       "Restez prudents et suivez les consignes des autorités.")
            evenement = Evenement.ALERTE_AUTORITE_LEVEE
        else:
            message = (f"{alerte.territoire.nom} est en alerte ({type_.libelle.lower()})."
                       + (f" Consignes : {consignes}" if consignes else ""))
            # Pas CONSIGNES (titre « plan déclenché » chez le citoyen) : l'événement propre à l'alerte de l'autorité.
            evenement = Evenement.ALERTE_AUTORITE
        notifier(
            self.db, citoyens_de(self.db, self.territoires.descendant_ids(alerte.territoire)), evenement, message,
            "alerte", alerte.id, exercice=alerte.exercice,
        )

    # ------------------------------------------------------------------ levée

    def lever(self, alerte_id: int, user: User, motif_code: str, precision: str | None = "") -> AlerteAutorite:
        alerte = self.get_for(alerte_id, user)
        if not conduit_crise(user, alerte.territoire, self.db):
            raise PermissionDeniedError("Seule l'autorité du territoire (ou son représentant) lève cette alerte.")
        if not alerte.active:
            raise ConflictError("Cette alerte est déjà levée.")
        texte = _precision(motif_code, precision, MOTIFS_LEVEE_ALERTE, "Motif de levée")
        territoire = alerte.territoire
        with atomic(self.db):
            alerte.levee_le, alerte.levee_par_id = _now(), user.id
            alerte.levee_motif_code, alerte.levee_precision = motif_code, texte
            self.db.flush()
            motif = texte_motif(motif_code, texte, MOTIFS_LEVEE_ALERTE)
            quoi = f"Alerte levée pour {territoire.nom} ({alerte.type_ref.libelle.lower()})"
            module_ids = {m.id for m in self.modules.modules_for(alerte.type_code, "urgence")}
            notifier(
                self.db, roles_modules(self.db, module_ids, self._territoires_module(territoire), _ROLES_MODULE),
                Evenement.ALERTE_AUTORITE_LEVEE, f"{quoi}. Motif : {motif}.", "alerte", alerte.id,
                exercice=alerte.exercice,
            )
            if territoire.type == "wilaya":
                national = self._national(territoire)
                notifier(
                    self.db, autorites_crise(self.db, national) if national is not None else [], Evenement.ALERTE_LEVEE,
                    f"{quoi} par le wali. Motif : {motif}.", "alerte", alerte.id, exercice=alerte.exercice,
                )
            self._informer_autorites_liees(alerte, motif, levee=True)
            self._informer_citoyens(alerte, levee=True)
            journaliser(
                self.db, user, "ALERTE_AUTORITE_LEVEE", "alerte", alerte.id, territoire=territoire.nom,
                type=alerte.type_code, motif=motif_code, exercice=alerte.exercice,
                **au_nom_de(user, territoire, self.db),
            )
            informer_autorite_representee(
                self.db, user, territoire, f"{quoi}. Motif : {motif}", "alerte", alerte.id, exercice=alerte.exercice,
            )
        self.db.refresh(alerte)
        return alerte

    def clore_par_plan(self, plan: Plan, autorite: User) -> list[AlerteAutorite]:
        """Appelé dans la transaction du déclenchement : l'alerte du même type sur le même territoire est close (le plan
        prend le relais : modules et citoyens sont déjà prévenus par le déclenchement). Une alerte d'exercice n'est
        close que par un plan d'exercice, une alerte réelle par un plan réel (choix de l'application).
        Plan de wilaya : les alertes du même type et de même nature mises par les P/APC de ses communes sont closes
        aussi (relecture L3 du 12/12, choix de l'application : le plan de wilaya couvre ces communes)."""
        closes = []
        territoires = (
            self.territoires.descendant_ids(plan.territoire) if plan.territoire.type == "wilaya" else {plan.territoire_id}
        )
        for alerte in self.actives(territoires):
            if alerte.type_code != plan.type_code or alerte.exercice != plan.exercice:
                continue
            alerte.levee_le, alerte.levee_par_id = _now(), autorite.id
            alerte.levee_motif_code, alerte.plan_id = ALERTE_CLOSE_PAR_PLAN, plan.id
            closes.append(alerte)
            journaliser(
                self.db, autorite, "ALERTE_AUTORITE_LEVEE", "alerte", alerte.id, territoire=alerte.territoire.nom,
                type=alerte.type_code, motif=ALERTE_CLOSE_PAR_PLAN, plan=plan.id, exercice=alerte.exercice,
                **au_nom_de(autorite, plan.territoire, self.db),
            )
            if alerte.territoire_id != plan.territoire_id:
                # L'autorité de la commune apprend que son alerte est close par le plan de wilaya.
                notifier(
                    self.db, autorites_crise(self.db, alerte.territoire), Evenement.ALERTE_LEVEE,
                    f"Votre alerte {alerte.reference} ({alerte.type_ref.libelle.lower()}) est close : le "
                    f"{plan.libelle[:1].lower() + plan.libelle[1:]} est déclenché et couvre {alerte.territoire.nom}.",
                    "alerte", alerte.id, exercice=alerte.exercice,
                )
        self.db.flush()
        return closes


def alerte_pdf(alerte: AlerteAutorite, compression: bool = True) -> bytes:
    """Document de la mise en alerte d'une wilaya, à transmettre au ministre par le wali quand aucun compte du ministre
    n'existe (ou à archiver). Polices de base (texte ramené en latin-1, comme le rapport de levée)."""
    from app.modules.rapports.pdf import _Pdf, _date, _ligne, _section, latin1

    exercice = "[EXERCICE] " if alerte.exercice else ""
    pdf = _Pdf(format="A4")
    pdf.set_compression(compression)
    pdf.titre = f"{alerte.reference} {exercice}".strip()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.multi_cell(0, 8, latin1(f"{exercice}Mise en alerte - {alerte.territoire.nom}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    destinataire = "Ministre de l'Intérieur (décret n° 19-59, art. 27)" if alerte.niveau == "wilaya" else "-"
    pdf.cell(0, 6, latin1(f"Destinataire : {destinataire}"), new_x="LMARGIN", new_y="NEXT")
    if alerte.a_transmettre:
        pdf.set_font("Helvetica", "B", 10)
        pdf.multi_cell(0, 6, latin1("Aucun compte du ministre dans l'application : document à transmettre par le wali."),
                       new_x="LMARGIN", new_y="NEXT")
    _section(pdf, "1. Alerte")
    _ligne(pdf, "Référence", alerte.reference)
    _ligne(pdf, "Territoire", alerte.territoire.nom)
    _ligne(pdf, "Type de catastrophe", f"{alerte.type_code} - {alerte.type_ref.libelle}")
    _ligne(pdf, "Motif", MOTIFS_ALERTE.get(alerte.motif_code, alerte.motif_code))
    if alerte.precision:
        _ligne(pdf, "Précision", alerte.precision)
    _ligne(pdf, "Mise en alerte le", _date(alerte.debut.isoformat() if alerte.debut else None))
    _ligne(pdf, "Par", alerte.mise_par.role.libelle if alerte.mise_par and alerte.mise_par.role else "-")
    _ligne(pdf, "Plan", "non déclenché" if alerte.plan_id is None else f"PLAN-{alerte.plan_id:04d} déclenché ensuite")
    if alerte.levee_le is not None:
        _ligne(pdf, "Levée le", _date(alerte.levee_le.isoformat()))
        _ligne(pdf, "Motif de la levée", MOTIFS_LEVEE_ALERTE_TOUS.get(alerte.levee_motif_code or "", ""))
    return bytes(pdf.output())


__all__ = ["AlerteAutoriteService", "alerte_pdf", "texte_motif"]
