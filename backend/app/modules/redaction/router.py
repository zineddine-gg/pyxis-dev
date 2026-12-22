"""Routes de la rédaction du plan ORSEC : plans, fiches des modules, import CSV, contrôles, approbation, export."""

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, object_session

from app.core.access.dependencies import require_permission, require_permission_ou_preparation
from app.core.access.permissions import Perm, RoleCode
from app.core.database import get_db
from app.core.piece_jointe import piece_jointe
from app.modules.auth.models import User
from app.modules.designations.historique import libelle_de
from app.modules.designations.schemas import PeriodeOut
from app.modules.organismes.autorites import autorite
from app.modules.organismes.schemas import ModuleParTypeOut
from app.modules.redaction import csv_import
from app.modules.redaction.commission import (
    LIEU_MAX,
    LIEU_MIN,
    MOTIF_MAX,
    PRECISION_ODJ_MAX,
    REMARQUE_MAX,
    TEXTE_PV_MAX,
    CommissionService,
    texte_blocage,
)
from app.modules.redaction.export import plan_json, plan_pdf
from app.modules.redaction.demandes_comptes import DemandesComptesService, mot_de_passe_de_ligne
from app.modules.redaction.revision import echeance_legale, prochain_rappel
from app.modules.redaction.models import (
    ETATS_DEMANDE_COMPTES,
    ETATS_FICHE,
    ETATS_FIGES,
    ETATS_PLAN,
    ETATS_REUNION,
    POINTS_ORDRE_DU_JOUR,
    DemandeComptes,
    FichePlan,
    ImportCsv,
    PlanOrsec,
    RemarqueCommission,
    ReunionCommission,
)
from app.modules.redaction.referentiel import CATEGORIES
from app.modules.cachets.service import CachetService
from app.modules.redaction.service import ACTES_SCAN, RedactionService

router = APIRouter(prefix="/api/plans-orsec", tags=["Rédaction du plan ORSEC"])
fiches_router = APIRouter(prefix="/api/fiches", tags=["Rédaction du plan ORSEC"])
demandes_comptes_router = APIRouter(prefix="/api/demandes-comptes", tags=["Rédaction du plan ORSEC"])

_lecture = require_permission(Perm.PLAN_COORDONNER, Perm.FICHE_REDIGER, Perm.PLAN_APPROUVER, Perm.FICHE_LIRE)
_sg = require_permission(Perm.PLAN_COORDONNER)
# Saisie d'une fiche : seulement le PCF désigné du module (le secrétaire général revoit, il ne saisit pas).
# OC-10 : aussi le directeur désigné pour le prochain semestre (droits de préparation), pour la fiche de ce semestre.
_pcf = require_permission_ou_preparation(Perm.FICHE_REDIGER)
_lecture_fiche = require_permission_ou_preparation(Perm.PLAN_COORDONNER, Perm.FICHE_REDIGER, Perm.PLAN_APPROUVER, Perm.FICHE_LIRE)
_autorite = require_permission(Perm.PLAN_APPROUVER)


# ---------------------------------------------------------------------- schémas


class Personne(BaseModel):
    """Personne de la fiche : un compte du module (compte_id). Identité, e-mail, organisme et numéros viennent
    du compte ; la fonction dans le module et la catégorie sont indiquées par le PCF."""

    compte_id: int | None = None
    nom: str = Field(default="", max_length=200)
    prenom: str = Field(default="", max_length=200)
    fonction: str = Field(default="", max_length=200)
    # Moyens humains (canevas) : cadre | maitrise | execution.
    categorie: str = Field(default="", max_length=12)
    organisme: str = Field(default="", max_length=200)
    commune: str = Field(default="", max_length=120)
    telephone: str = Field(default="", max_length=30)
    telephone2: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=200)
    # Consultation du plan (fiche 09, colonne « bureau ») : numéro fixe du compte, relu à la lecture, jamais saisi.
    telephone_fixe: str = Field(default="", max_length=30)


class CompteModule(Personne):
    """Compte du module proposé au PCF (le responsable est un PCF ou un PCO)."""

    role: str
    role_libelle: str
    peut_etre_responsable: bool


class MoyenFiche(BaseModel):
    designation: str = Field(default="", max_length=200)
    # Type du moyen : vehicule | engin | materiel | equipe | medical (comme l'inventaire du module).
    nature: str = Field(default="", max_length=20)
    quantite: int = 0
    # État (annexe 2) : disponible (opérationnel) | indisponible (en panne / hors service).
    etat: str = Field(default="disponible", max_length=16)
    localisation: str = Field(default="", max_length=120)
    moyen_id: int | None = None


class FicheResume(BaseModel):
    id: int
    module_id: int
    module_numero: int
    module_nom: str
    module_nom_arabe: str
    etat: str
    etat_libelle: str
    redacteur: str | None
    redacteur_id: int | None
    nb_agents: int
    nb_suppleants: int
    relances: int
    remise_le: datetime | None
    validee_le: datetime | None
    commentaire: str | None
    # Fiche 03 : titre du responsable du module (le PCF) au niveau du plan, et texte complet du document.
    autorite: str = ""
    autorite_detail: str = ""
    # OC-10 : rôle du rédacteur au semestre du plan (« Directeur de … — PCF du module 3 »), vide à défaut.
    redacteur_libelle_epoque: str = ""

    @classmethod
    def of(cls, f: FichePlan) -> "FicheResume":
        qui = autorite(f.module.numero, f.plan.niveau)
        session = object_session(f)
        epoque = libelle_de(session, f.redacteur_id, f.plan.periode_id) if session is not None else ""
        return cls(
            redacteur_libelle_epoque=epoque,
            id=f.id, module_id=f.module_id, module_numero=f.module.numero, module_nom=f.module.nom,
            module_nom_arabe=f.module.nom_arabe, etat=f.etat, etat_libelle=ETATS_FICHE.get(f.etat, f.etat),
            redacteur=f.redacteur.nom_complet if f.redacteur else None, redacteur_id=f.redacteur_id,
            nb_agents=len(f.membres or []), nb_suppleants=len(f.suppleants or []), relances=f.relances,
            remise_le=f.remise_le, validee_le=f.validee_le, commentaire=f.commentaire,
            autorite=qui["titre"], autorite_detail=qui["detail"],
        )


def _pas_avant_maintenant(d: datetime | None) -> datetime | None:
    if d is None:
        return None
    maintenant = datetime.now(UTC)
    return max(d if d.tzinfo else d.replace(tzinfo=UTC), maintenant)


class RapportRattacheOut(BaseModel):
    id: int
    reference: str
    plan_reference: str
    type: str
    exercice: bool
    cree_le: datetime


class BlocageOut(BaseModel):
    """Raison du blocage de la soumission par la commission (OC-12 C1, D27), traduite par l'écran :
    reunion_ouverte, aucun_pv, renvoi (date), fiche_validee (date, module), semestre (semestre du plan : libellé
    français, année et numéro)."""
    code: str
    date: datetime | None = None
    module: int | None = None
    semestre: str | None = None
    annee: int | None = None
    semestre_numero: int | None = None


class CachetActeOut(BaseModel):
    """Suite 7, tâche 51 : copie figée du cachet et de la signature au moment de l'acte (fiche 10)."""

    acte: str  # approbation | visa
    nom: str
    role_code: str
    territoire: str
    le: datetime
    cachet: bool
    signature: bool


class ModuleModifieOut(BaseModel):
    module: int
    # responsable | suppleants | membres | missions | missions_releve | moyens
    champs: list[str]


class MiseAJourOut(BaseModel):
    """Complément de la tâche 51 : une ligne du tableau « التحيين » (version approuvée définitivement)."""

    version: int
    le: datetime
    arrete_numero: str | None = None
    premiere: bool
    modules: list[ModuleModifieOut] = []


class PlanOrsecOut(BaseModel):
    id: int
    reference: str
    libelle: str
    territoire_id: int
    territoire: str
    niveau: str
    version: int
    etat: str
    etat_libelle: str
    echeance: date | None
    ouvert_par: str
    ouvert_le: datetime
    soumis_le: datetime | None
    decide_par: str | None
    decide_le: datetime | None
    # Visa du wali sur le plan communal (décret 19-59, art. 10).
    vise_par: str | None = None
    vise_le: datetime | None = None
    peut_viser: bool = False
    # Un plan approuvé (et visé, s'il est communal) ou archivé n'est plus modifiable.
    verrouille: bool = False
    arrete_numero: str | None
    # L5 : délibération de l'APC / APW (numéro, date) et scans signés du plan et du visa (fiche 10).
    deliberation_numero: str | None = None
    deliberation_date: date | None = None
    scan_plan: bool = False
    scan_plan_le: datetime | None = None
    scan_visa: bool = False
    scan_visa_le: datetime | None = None
    peut_deposer_scan_plan: bool = False
    motif_renvoi: str | None
    en_vigueur_le: datetime | None
    # Révision (art. 46) et rapports de levée et d'exercice rattachés (art. 48).
    revision_avant: datetime | None = None
    prochain_rappel: datetime | None = None
    rapports: list[RapportRattacheOut] = []
    # OC-10 : semestre ORSEC du plan (S1, S2) ; vide pour un plan antérieur à la règle.
    periode: PeriodeOut | None = None
    plan_futur: bool = False
    fiches: list[FicheResume]
    peut_coordonner: bool
    peut_approuver: bool
    # OC-12 C1 (D27) : ce qui bloque la soumission du côté de la commission (pas de PV clos, désaccord non tranché,
    # réunion encore ouverte) ; vide si rien ne bloque ou si le plan n'est plus en rédaction.
    commission_blocage: str | None = None
    # Même raison, en code et paramètres, pour l'afficher en français ou en arabe.
    commission_blocage_raison: BlocageOut | None = None
    # Consultation du plan (couverture et fiche 01) : numéro et nom de la wilaya, position du territoire.
    wilaya_numero: str | None = None
    wilaya_nom: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    # Suite 7, tâche 51 : cachet et signature figés à l'approbation et au visa (images lues par /api/cachets/plans).
    cachets: list[CachetActeOut] = []
    # Complément de la tâche 51 : actes signés joints (acte → date du dépôt), visa du secrétariat, tableau التحيين.
    scans_actes: dict[str, datetime] = {}
    peut_deposer_scan_acte: bool = False
    peut_viser_secretariat: bool = False
    mises_a_jour: list[MiseAJourOut] = []

    @classmethod
    def of(cls, p: PlanOrsec, user: User, service: RedactionService) -> "PlanOrsecOut":
        fiches = [f for f in p.fiches if service.peut_lire_fiche(user, f)]
        raison = CommissionService(service.db).raison_blocage(p) if p.etat == "en_redaction" else None
        wilaya = p.territoire
        while wilaya is not None and wilaya.type != "wilaya":
            wilaya = wilaya.parent
        return cls(
            wilaya_numero=wilaya.code if wilaya is not None else None,
            wilaya_nom=wilaya.nom if wilaya is not None else None,
            latitude=p.territoire.latitude, longitude=p.territoire.longitude,
            commission_blocage=texte_blocage(raison) if raison else None,
            commission_blocage_raison=BlocageOut(**raison) if raison else None,
            id=p.id, reference=p.reference, libelle=p.libelle, territoire_id=p.territoire_id, territoire=p.territoire.nom,
            niveau=p.niveau, version=p.version, etat=p.etat, etat_libelle=ETATS_PLAN.get(p.etat, p.etat), echeance=p.echeance,
            ouvert_par=p.ouvert_par.nom_complet, ouvert_le=p.ouvert_le, soumis_le=p.soumis_le,
            decide_par=p.decide_par.nom_complet if p.decide_par else None, decide_le=p.decide_le,
            vise_par=p.vise_par.nom_complet if p.vise_par else None, vise_le=p.vise_le,
            peut_viser=service.peut_viser(user, p), verrouille=p.etat in ETATS_FIGES,
            arrete_numero=p.arrete_numero, motif_renvoi=p.motif_renvoi, en_vigueur_le=p.en_vigueur_le,
            deliberation_numero=p.deliberation_numero, deliberation_date=p.deliberation_date,
            scan_plan=bool(p.scan_plan), scan_plan_le=p.scan_plan_le, scan_visa=bool(p.scan_visa), scan_visa_le=p.scan_visa_le,
            peut_deposer_scan_plan=service.peut_deposer_scan_plan(user, p),
            revision_avant=echeance_legale(p),
            # Pas de rappel pendant une révision ouverte ; un rappel dû part au prochain passage des tâches.
            prochain_rappel=None if service.revision_ouverte(p) else _pas_avant_maintenant(prochain_rappel(p)),
            rapports=[
                RapportRattacheOut(id=r.id, reference=r.reference, plan_reference=r.plan.reference, type=r.plan.type_code,
                                   exercice=r.plan.exercice, cree_le=r.cree_le)
                for r in service.rapports_rattaches(p)
            ],
            fiches=[FicheResume.of(f) for f in fiches],
            periode=PeriodeOut.of(p.periode) if p.periode is not None else None,
            plan_futur=service.futur(p),
            peut_coordonner=service.est_sg(user, p) and p.etat == "en_redaction",
            peut_approuver=p.etat == "soumis" and user.has_permission(Perm.PLAN_APPROUVER)
            and user.territoire_id == p.territoire_id,
            cachets=[
                CachetActeOut(acte=c.acte, nom=c.nom, role_code=c.role_code, territoire=c.territoire, le=c.le,
                              cachet=bool(c.cachet), signature=bool(c.signature))
                for c in CachetService(service.db).du_plan(p.id)
            ],
            scans_actes={quoi: datetime.fromisoformat(v["le"]) for quoi, v in (p.scans_actes or {}).items()
                         if quoi in ACTES_SCAN and v.get("fichier")},
            peut_deposer_scan_acte=service.peut_deposer_scan_acte(user, p),
            peut_viser_secretariat=service.peut_viser_secretariat(user, p),
            mises_a_jour=[MiseAJourOut(**m) for m in service.mises_a_jour(p)],
        )


class FicheOut(FicheResume):
    plan_id: int
    plan: str
    plan_etat: str
    responsable: Personne
    suppleants: list[Personne]
    membres: list[Personne]
    missions: list[str]
    # L5 : missions de la phase de relèvement (« missions » : celles de la phase d'urgence).
    missions_releve: list[str] = []
    moyens: list[MoyenFiche]
    moyens_humains: dict[str, int]
    peut_modifier: bool
    peut_remettre: bool
    peut_revoir: bool
    peut_valider: bool

    @classmethod
    def of(cls, f: FichePlan, user: User, service: RedactionService) -> "FicheOut":  # type: ignore[override]
        plan = f.plan
        gens = [p for p in [f.responsable or {}, *(f.suppleants or []), *(f.membres or [])] if p]
        # Numéro fixe (bureau) relu sur les comptes : lecture seule, rien n'est écrit dans la fiche.
        ids = {p["compte_id"] for p in gens if isinstance(p.get("compte_id"), int)}
        fixes = {u.id: u.telephone_fixe or "" for u in service.db.query(User).filter(User.id.in_(ids))} if ids else {}

        def personne(p: dict) -> Personne:
            return Personne(**{**p, "telephone_fixe": fixes.get(p.get("compte_id"), "")})

        return cls(
            **FicheResume.of(f).model_dump(), plan_id=plan.id, plan=plan.libelle, plan_etat=plan.etat,
            responsable=personne(f.responsable or {}), suppleants=[personne(p) for p in f.suppleants or []],
            membres=[personne(p) for p in f.membres or []], missions=list(f.missions or []),
            missions_releve=list(f.missions_releve or []),
            moyens=[MoyenFiche(**m) for m in f.moyens or []],
            moyens_humains={c: sum(1 for p in gens if p.get("categorie") == c) for c in CATEGORIES},
            peut_modifier=plan.etat == "en_redaction" and f.etat in service.etats_modifiables(user, f),
            peut_remettre=service.est_redacteur(user, f) and plan.etat == "en_redaction" and f.etat in ("a_remplir", "a_corriger"),
            peut_revoir=service.est_sg(user, plan) and plan.etat == "en_redaction" and f.etat in ("remise", "validee"),
            peut_valider=service.est_sg(user, plan) and plan.etat == "en_redaction" and f.etat == "remise",
        )


class OuvrirIn(BaseModel):
    echeance: date | None = None
    # OC-10 : semestre en cours (par défaut, comme avant) ou prochain semestre (pendant la préparation).
    periode: Literal["en_cours", "prochaine"] = "en_cours"


class RelanceIn(BaseModel):
    message: str = Field(max_length=1000)
    module_ids: list[int] | None = None


class FicheIn(BaseModel):
    responsable: Personne | None = None
    suppleants: list[Personne] | None = None
    membres: list[Personne] | None = None
    missions: list[str] | None = None
    missions_releve: list[str] | None = None
    moyens: list[MoyenFiche] | None = None


class RevueIn(BaseModel):
    valider: bool
    commentaire: str | None = Field(default=None, max_length=1000)


class AffecterIn(BaseModel):
    redacteur_id: int


class VisaIn(BaseModel):
    viser: Literal[True] = True


class DecisionIn(BaseModel):
    approuver: bool
    arrete_numero: str | None = Field(default=None, max_length=40)
    motif: str | None = Field(default=None, max_length=1000)
    # L5 : délibération de l'APC (plan communal) ou de l'APW (plan de wilaya), obligatoire pour approuver.
    deliberation_numero: str | None = Field(default=None, max_length=40)
    deliberation_date: date | None = None


class PersonneACreer(BaseModel):
    """Agent sans compte : ce que le PCF demande à l'administrateur de créer."""

    nom: str = Field(default="", max_length=120)
    prenom: str = Field(default="", max_length=120)
    fonction: str = Field(default="", max_length=200)
    categorie: str = Field(default="", max_length=12)
    telephone: str = Field(default="", max_length=30)
    telephone2: str = Field(default="", max_length=30)
    commune_id: int | None = None
    commune: str = ""
    email: str = ""
    statut: str = ""
    compte_id: int | None = None
    annee: int | None = None
    ligne: int | None = None
    # Donné pour les comptes créés (règle : nomprenom + année de création + « - » + code secret, tâche 97).
    mot_de_passe_initial: str | None = None

    @classmethod
    def of(cls, l: dict) -> "PersonneACreer":
        passe = mot_de_passe_de_ligne(l) if l.get("statut") == "cree" and l.get("annee") else None
        return cls(**{k: v for k, v in l.items() if k in cls.model_fields}, mot_de_passe_initial=passe)


class ImportOut(BaseModel):
    id: int
    fiche_id: int
    nom_fichier: str
    lignes: list[Personne]
    erreurs: list[dict]
    a_creer: list[PersonneACreer]
    applique: bool

    @classmethod
    def of(cls, i: ImportCsv) -> "ImportOut":
        return cls(id=i.id, fiche_id=i.fiche_id, nom_fichier=i.nom_fichier, lignes=[Personne(**p) for p in i.lignes],
                   erreurs=i.erreurs, a_creer=[PersonneACreer.of(p) for p in i.a_creer or []], applique=i.applique)


class DemandeComptesOut(BaseModel):
    id: int
    fiche_id: int | None
    demandeur: str
    module_numero: int
    module_nom: str
    territoire: str
    etat: str
    etat_libelle: str
    motif_refus: str | None
    cree_le: datetime
    traitee_le: datetime | None
    traitee_par: str | None
    lignes: list[PersonneACreer]
    peut_traiter: bool

    @classmethod
    def of(cls, d: DemandeComptes, user: User, service: DemandesComptesService) -> "DemandeComptesOut":
        return cls(
            id=d.id, fiche_id=d.fiche_id, demandeur=d.demandeur.nom_complet, module_numero=d.module.numero, module_nom=d.module.nom,
            territoire=d.territoire.nom, etat=d.etat, etat_libelle=ETATS_DEMANDE_COMPTES.get(d.etat, d.etat), motif_refus=d.motif_refus,
            cree_le=d.cree_le, traitee_le=d.traitee_le, traitee_par=d.traitee_par.nom_complet if d.traitee_par else None,
            lignes=[PersonneACreer.of(l) for l in d.lignes], peut_traiter=d.etat == "en_attente" and service.peut_traiter(user, d),
        )


class ComptesACreerIn(BaseModel):
    personnes: list[PersonneACreer] = Field(max_length=500)
    envoyer: bool = False


class ComptesACreerOut(BaseModel):
    lignes: list[PersonneACreer]
    erreurs: list[dict]
    demande: DemandeComptesOut | None


class TraiterDemandeIn(BaseModel):
    creer: bool
    motif: str | None = Field(default=None, max_length=1000)


class AppliquerIn(BaseModel):
    remplacer: bool = True


# ---------------------------------------------------------------------- plans


@router.get("", response_model=list[PlanOrsecOut])
def list_plans(db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[PlanOrsecOut]:
    service = RedactionService(db)
    return [PlanOrsecOut.of(p, user, service) for p in service.list(user)]


@router.post("", response_model=PlanOrsecOut, status_code=status.HTTP_201_CREATED)
def open_plan(data: OuvrirIn, db: Session = Depends(get_db), user: User = Depends(_sg)) -> PlanOrsecOut:
    service = RedactionService(db)
    return PlanOrsecOut.of(service.ouvrir(user, data.echeance, data.periode), user, service)


@router.get("/modele.csv", response_class=PlainTextResponse)
def csv_template(_: User = Depends(_lecture_fiche)) -> PlainTextResponse:
    # OC-10 : aussi pour le directeur désigné du prochain semestre encore sans rôle (il importe déjà ses agents).
    return PlainTextResponse(
        csv_import.modele_csv(), media_type="text/csv; charset=utf-8",
        headers=piece_jointe("modele_agents_module.csv"),
    )


@router.get("/{plan_id}", response_model=PlanOrsecOut)
def get_plan(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> PlanOrsecOut:
    service = RedactionService(db)
    return PlanOrsecOut.of(service.get_for(plan_id, user), user, service)


@router.post("/{plan_id}/relancer", response_model=list[FicheResume])
def remind(plan_id: int, data: RelanceIn, db: Session = Depends(get_db), user: User = Depends(_sg)) -> list[FicheResume]:
    return [FicheResume.of(f) for f in RedactionService(db).relancer(user, plan_id, data.message, data.module_ids)]


@router.get("/{plan_id}/controles")
def checks(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[dict]:
    return RedactionService(db).controler(plan_id, user)


@router.post("/{plan_id}/soumettre", response_model=PlanOrsecOut)
def submit(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_sg)) -> PlanOrsecOut:
    service = RedactionService(db)
    return PlanOrsecOut.of(service.soumettre(user, plan_id), user, service)


@router.post("/{plan_id}/decision", response_model=PlanOrsecOut)
def decide(plan_id: int, data: DecisionIn, db: Session = Depends(get_db), user: User = Depends(_autorite)) -> PlanOrsecOut:
    service = RedactionService(db)
    return PlanOrsecOut.of(service.decider(user, plan_id, data.approuver, data.arrete_numero, data.motif,
                                           data.deliberation_numero, data.deliberation_date), user, service)


# ---------------------------------------------------------------------- L5 : historique des catastrophes (fiche 01)


class BilanHistorique(BaseModel):
    deces: int | None = Field(default=None, ge=0)
    blesses: int | None = Field(default=None, ge=0)
    disparus: int | None = Field(default=None, ge=0)
    sinistres: int | None = Field(default=None, ge=0)
    heberges: int | None = Field(default=None, ge=0)


class LigneHistoriqueOut(BaseModel):
    source: Literal["rapport", "saisie"]
    id: int
    reference: str | None
    date: date
    territoire: str
    type_code: str
    type_libelle: str
    gravite: str
    bilan: BilanHistorique | None
    precision: str | None
    saisi_par: str | None
    peut_retirer: bool


class HistoriqueOut(BaseModel):
    lignes: list[LigneHistoriqueOut]
    peut_saisir: bool


class EvenementHistoriqueIn(BaseModel):
    date_evenement: date
    type_code: str = Field(max_length=4)
    gravite: Literal["normale", "critique"] = "normale"
    bilan: BilanHistorique | None = None
    precision: str | None = Field(default=None, max_length=1000)


class RetraitIn(BaseModel):
    """Correction L5-2 : motif prédéfini (MOTIFS_RETRAIT) et précision dictée, obligatoire pour « autre »."""
    motif: Literal["doublon", "erreur_saisie", "hors_territoire", "non_confirme", "autre"]
    precision: str | None = Field(default=None, max_length=1000)


def _historique(db: Session, plan: PlanOrsec, user: User) -> HistoriqueOut:
    from app.modules.redaction.historique_catastrophes import HistoriqueService

    service = HistoriqueService(db)
    peut = service.peut_saisir(user, plan.territoire)
    lignes = []
    for ligne in service.lignes(plan):
        retirable = ligne["source"] == "saisie" and user.role_code == RoleCode.SECRETAIRE_GENERAL \
            and user.territoire_id == ligne.get("territoire_id")
        lignes.append(LigneHistoriqueOut(**{k: v for k, v in ligne.items() if k != "territoire_id"} | {"peut_retirer": retirable}))
    return HistoriqueOut(lignes=lignes, peut_saisir=peut)


@router.get("/{plan_id}/historique", response_model=HistoriqueOut)
def disaster_history(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> HistoriqueOut:
    """Historique des catastrophes du territoire (fiche 01) : plans levés de l'application et événements saisis."""
    return _historique(db, RedactionService(db).get_for(plan_id, user), user)


@router.post("/{plan_id}/historique", response_model=HistoriqueOut, status_code=status.HTTP_201_CREATED)
def add_history_event(plan_id: int, data: EvenementHistoriqueIn, db: Session = Depends(get_db),
                      user: User = Depends(_lecture)) -> HistoriqueOut:
    """Le secrétaire général du territoire saisit un événement d'avant l'application."""
    from app.modules.redaction.historique_catastrophes import HistoriqueService

    plan = RedactionService(db).get_for(plan_id, user)
    corps = data.model_dump()
    corps["bilan"] = {k: v for k, v in (data.bilan.model_dump() if data.bilan else {}).items() if v is not None}
    HistoriqueService(db).ajouter(user, plan, corps)
    return _historique(db, plan, user)


@router.post("/{plan_id}/historique/{evenement_id}/retirer", response_model=HistoriqueOut)
def remove_history_event(plan_id: int, evenement_id: int, data: RetraitIn, db: Session = Depends(get_db),
                         user: User = Depends(_lecture)) -> HistoriqueOut:
    from app.modules.redaction.historique_catastrophes import HistoriqueService

    plan = RedactionService(db).get_for(plan_id, user)
    HistoriqueService(db).retirer(user, plan, evenement_id, data.motif, data.precision)
    return _historique(db, plan, user)


# ---------------------------------------------------------------------- L5 : scans signés (fiche 10)


@router.post("/{plan_id}/scan-plan", response_model=PlanOrsecOut)
def upload_plan_scan(plan_id: int, fichier: UploadFile = File(...), db: Session = Depends(get_db),
                     user: User = Depends(_autorite)) -> PlanOrsecOut:
    """L'autorité du territoire dépose le scan du plan imprimé, signé et cacheté (PDF, JPEG ou PNG), avant d'approuver."""
    service = RedactionService(db)
    return PlanOrsecOut.of(service.deposer_scan_plan(user, plan_id, fichier.file, fichier.content_type), user, service)


@router.post("/{plan_id}/scan-visa", response_model=PlanOrsecOut)
def upload_visa_scan(plan_id: int, fichier: UploadFile = File(...), db: Session = Depends(get_db),
                     user: User = Depends(_autorite)) -> PlanOrsecOut:
    """Le wali dépose le scan du plan communal visé, signé et cacheté, avant de viser."""
    service = RedactionService(db)
    return PlanOrsecOut.of(service.deposer_scan_visa(user, plan_id, fichier.file, fichier.content_type), user, service)


@router.get("/{plan_id}/scan-{quoi}")
def get_scan(plan_id: int, quoi: Literal["plan", "visa"], db: Session = Depends(get_db),
             user: User = Depends(_lecture)) -> FileResponse:
    """Scan déposé (plan ou visa) : mêmes droits que la lecture du plan entier."""
    chemin, media, nom = RedactionService(db).fichier_scan(user, plan_id, quoi)
    return FileResponse(chemin, media_type=media, filename=nom)


@router.post("/{plan_id}/scans-actes/{quoi}", response_model=PlanOrsecOut)
def upload_scan_acte(plan_id: int, quoi: str, fichier: UploadFile = File(...), db: Session = Depends(get_db),
                     user: User = Depends(_autorite)) -> PlanOrsecOut:
    """Complément de la tâche 51 : l'autorité joint le scan d'un acte signé (délibération, arrêté de désignation des
    responsables des modules, arrêté d'approbation), PDF, JPEG ou PNG."""
    service = RedactionService(db)
    return PlanOrsecOut.of(service.deposer_scan_acte(user, plan_id, quoi, fichier.file, fichier.content_type), user,
                           service)


@router.get("/{plan_id}/scans-actes/{quoi}")
def get_scan_acte(plan_id: int, quoi: str, db: Session = Depends(get_db),
                  user: User = Depends(_lecture)) -> FileResponse:
    """Acte signé joint : mêmes droits que la lecture du plan entier."""
    chemin, media, nom = RedactionService(db).fichier_scan_acte(user, plan_id, quoi)
    return FileResponse(chemin, media_type=media, filename=nom)


@router.post("/{plan_id}/visa-secretariat", response_model=PlanOrsecOut)
def visa_secretariat(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> PlanOrsecOut:
    """Complément de la tâche 51 : le chef de l'unité de la Protection civile (directeur du module 1 de la commune)
    signe et cachète le secrétariat du plan, en dernier, après le visa du wali. Droits contrôlés dans le service."""
    service = RedactionService(db)
    return PlanOrsecOut.of(service.viser_secretariat(user, plan_id), user, service)


@router.post("/{plan_id}/visa", response_model=PlanOrsecOut)
def visa(plan_id: int, data: VisaIn | None = None, db: Session = Depends(get_db),
         user: User = Depends(_autorite)) -> PlanOrsecOut:
    """Visa du wali sur le plan communal approuvé par le P/APC (décret 19-59, art. 10). Corps facultatif : le wali
    vise, il ne refuse pas (un corps `{"viser": false}` est rejeté en 422 au lieu d'être pris pour un visa)."""
    service = RedactionService(db)
    return PlanOrsecOut.of(service.viser(user, plan_id), user, service)


class DesignationDocOut(BaseModel):
    module_numero: int
    nom_complet: str
    libelle: str
    designe_par: str | None
    designe_le: datetime
    etat: str


class BasculeDocOut(BaseModel):
    """Directeur qui ne peut plus exercer, remplacé par son suppléant n° 1 (fiche 10 du plan)."""

    module_numero: int
    ancien_nom: str
    nouveau_nom: str
    motif: str
    motif_libelle: str
    precision: str | None
    par: str
    faite_le: datetime


class CommissionDocOut(BaseModel):
    reunion_id: int
    date_reunion: datetime
    lieu: str
    pv_clos_le: datetime | None
    pv_clos_par: str | None
    presents: int
    convoques: int


class MoyenSignaleOut(BaseModel):
    """L4 (tâche C) : moyen de l'inventaire à signaler à la fiche 09 (décret 19-59, art. 46 al. 3). Raison :
    « indisponible », « jamais_controle » ou « controle_depasse » (contrôle plus ancien que le délai réglé par
    l'administrateur) ; choix de l'application."""

    moyen_id: int
    module_numero: int
    designation: str
    type: str
    quantite: int
    commune: str
    etat: str
    raison: str
    controle_le: date | None
    controle_echeance: date | None


class ReserveDocOut(BaseModel):
    """Suite 3, tâche 20 : réserve de la wilaya (moyen de type « reserve », loi 24-04, art. 77 à 79) listée à la fiche
    10 « الاحتياطات الإستراتيجية للولاية » du canevas de wilaya. L'application n'enregistre pas l'aspect de la réserve
    (hébergement, secours en nature, prise en charge médicale) : seules la désignation, la quantité, la commune et
    l'état saisis sont renvoyés."""

    moyen_id: int
    module_numero: int | None
    designation: str
    quantite: int
    commune: str
    etat: str


class DocumentPlanOut(BaseModel):
    """D48 (OC-13, C10) : le plan entier dans l'ordre du canevas, en un appel, pour l'écran de consultation."""

    plan: PlanOrsecOut
    fiches: list[FicheOut]
    designations: list[DesignationDocOut]
    # Changements de directeur du semestre (suppléant n° 1 qui prend le commandement), du plus ancien au plus récent.
    bascules: list[BasculeDocOut] = []
    commission: CommissionDocOut | None
    secretaires_generaux: list[str]
    # L4 (tâche C) : fiche 09, moyens indisponibles ou non contrôlés à temps des modules dont la fiche est lisible.
    moyens_a_signaler: list[MoyenSignaleOut] = []
    controle_moyens_mois: int = 6
    # Date du calcul (heure d'Algérie) : la liste suit l'inventaire du jour. None : liste non calculée, parce que le plan
    # n'est ni en rédaction ni en vigueur (approuvé pour plus tard, archivé) : son contenu ne doit pas changer.
    moyens_calcules_le: date | None = None
    # Suite 3, tâche 20 : plan de wilaya, réserves de la wilaya (fiche 10 du canevas de wilaya). Vide pour une commune,
    # et pour un plan figé (approuvé pour plus tard, archivé), comme la liste des moyens à signaler.
    reserves: list[ReserveDocOut] = []
    # Fiche 02 (22/12, décret 19-59, art. 10) : table des modules par type et par phase, copiée à l'approbation. Un plan
    # approuvé avant cette règle reçoit au démarrage la table d'avant (seed.py) ; à défaut, la table actuelle est donnée.
    modules_par_type: list[ModuleParTypeOut] = []
    # Suite 4, tâche 26 : date de la copie figée à l'approbation définitive (plan approuvé, en vigueur ou archivé) ;
    # None : document calculé à la demande (plan en rédaction, ou figé avant cette tâche).
    fige_le: datetime | None = None


# Suite 4, tâche 26 : parties du document qui sont figées avec le plan (tout sauf l'en-tête « plan », qui garde l'état
# et les droits du lecteur).
PARTIES_FIGEES = ("fiches", "designations", "bascules", "commission", "secretaires_generaux", "moyens_a_signaler",
                  "controle_moyens_mois", "moyens_calcules_le", "reserves", "modules_par_type")


@router.get("/{plan_id}/document", response_model=DocumentPlanOut)
def document(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> DocumentPlanOut:
    """Plan complet en lecture seule : fiches 01 à 11 de l'écran de consultation. Mêmes droits que l'export du plan
    (plan entier) ; seules les fiches que le compte peut lire sont renvoyées. Suite 4, tâche 26 : un plan approuvé et
    visé est lu dans sa copie figée (fiches, table de la fiche 02, moyens à signaler et réserves tels qu'à
    l'approbation)."""
    service = RedactionService(db)
    plan = service.get_entier_for(plan_id, user)
    entete = PlanOrsecOut.of(plan, user, service)
    if plan.document_fige:
        return _document_depuis_copie(db, plan, user, service, entete)
    fiches = sorted((f for f in plan.fiches if service.peut_lire_fiche(user, f)), key=lambda f: f.module.numero)
    return DocumentPlanOut(plan=entete, **_contenu_document(db, plan, fiches, user, service))


def _contenu_document(db: Session, plan, fiches: list, user: User, service: RedactionService,
                      figer: bool = False) -> dict:
    """Parties du document D48 autres que l'en-tête. `figer` : calcul de la copie à l'approbation définitive (les
    moyens à signaler et les réserves sont alors calculés quel que soit l'état du plan)."""
    from sqlalchemy import select

    from app.core.access.permissions import RoleCode
    from app.modules.designations.models import ETATS_OCCUPANTS, Designation

    designations: list[DesignationDocOut] = []
    if plan.periode_id is not None:
        lignes = db.scalars(select(Designation).where(
            Designation.territoire_id == plan.territoire_id, Designation.periode_id == plan.periode_id,
            Designation.role_code == RoleCode.DIRECTEUR_MODULE, Designation.etat.in_(ETATS_OCCUPANTS),
        ).order_by(Designation.module_id, Designation.id.desc()))
        vus: set[int] = set()
        for d in lignes:
            if d.module_id in vus:
                continue
            vus.add(d.module_id)
            designations.append(DesignationDocOut(
                module_numero=d.module.numero, nom_complet=d.nom_complet, libelle=d.libelle,
                designe_par=d.designe_par.nom_complet if d.designe_par else None, designe_le=d.designe_le, etat=d.etat))
        designations.sort(key=lambda d: d.module_numero)
    bascules: list[BasculeDocOut] = []
    if plan.periode_id is not None:
        from app.modules.designations.service import DesignationService

        bascules = [BasculeDocOut(
            module_numero=b.module.numero, ancien_nom=b.ancien_nom, nouveau_nom=b.nouveau_nom, motif=b.motif,
            motif_libelle=b.motif_libelle, precision=b.precision, par=b.par.nom_complet, faite_le=b.faite_le,
        ) for b in DesignationService(db).bascules_de(plan.territoire_id, plan.periode_id)]
    commission = None
    pvs = CommissionService(db).pv_valables(plan) or [
        r for r in CommissionService(db).reunions_du_plan(plan) if r.etat == "pv_clos"]
    if pvs:
        r = max(pvs, key=lambda x: (x.pv_clos_le or x.date_reunion, x.id))
        commission = CommissionDocOut(
            reunion_id=r.id, date_reunion=r.date_reunion, lieu=r.lieu, pv_clos_le=r.pv_clos_le,
            pv_clos_par=r.pv_clos_par.nom_complet if r.pv_clos_par else None,
            presents=sum(1 for c in r.convocations if c.present_le is not None), convoques=len(r.convocations))
    sgs = [u.nom_complet for u in service.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={plan.territoire_id})]
    mois, signales, calcule_le = _moyens_a_signaler(db, plan, {f.module_id for f in fiches}, figer=figer)
    return dict(
        fiches=[FicheOut.of(f, user, service) for f in fiches], designations=designations, bascules=bascules,
        commission=commission, secretaires_generaux=sgs, moyens_a_signaler=signales, controle_moyens_mois=mois,
        moyens_calcules_le=calcule_le, reserves=_reserves(db, plan, figer=figer), modules_par_type=_table_modules(db))


def _table_modules(db: Session) -> list[ModuleParTypeOut]:
    """Fiche 02 : la table « type → modules » actuelle, urgence et relèvement."""
    from app.modules.organismes.repository import ModuleRepository

    return [ModuleParTypeOut.of(m) for m in ModuleRepository(db).table_modules()]


def figer_document(db: Session, plan, acteur: User) -> None:
    """Suite 4, tâche 26 : copie du document figée à l'approbation définitive (appelée à l'entrée en vigueur, ou à
    l'approbation pour le prochain semestre). Toutes les fiches sont copiées ; la lecture filtre selon le compte."""
    service = RedactionService(db)
    fiches = sorted(plan.fiches, key=lambda f: f.module.numero)
    contenu = _contenu_document(db, plan, fiches, acteur, service, figer=True)
    from pydantic_core import to_jsonable_python

    plan.document_fige = to_jsonable_python({k: contenu[k] for k in PARTIES_FIGEES})
    plan.document_fige_le = datetime.now(UTC)


def _document_depuis_copie(db: Session, plan, user: User, service: RedactionService,
                           entete: PlanOrsecOut) -> DocumentPlanOut:
    """Document d'un plan figé lu dans sa copie : mêmes fiches lisibles que pour un plan calculé à la demande ; les
    moyens à signaler suivent les fiches lisibles, comme dans le calcul ; l'état affiché est celui du plan."""
    copie = plan.document_fige
    lisibles = {f.id for f in plan.fiches if service.peut_lire_fiche(user, f)}
    fiches = [FicheOut.model_validate({**f, "plan_etat": plan.etat}) for f in copie.get("fiches", [])
              if f.get("id") in lisibles]
    modules = {f.module_numero for f in fiches}
    contenu = {k: copie[k] for k in PARTIES_FIGEES if k in copie and k != "fiches"}
    contenu["moyens_a_signaler"] = [m for m in contenu.get("moyens_a_signaler", []) if m.get("module_numero") in modules]
    contenu.setdefault("modules_par_type", _table_modules(db))
    return DocumentPlanOut(plan=entete, fiches=fiches, fige_le=plan.document_fige_le, **contenu)


def _reserves(db: Session, plan, figer: bool = False) -> list[ReserveDocOut]:
    """Fiche 10 du canevas de wilaya : réserves saisies sur la wilaya et ses communes. Choix de l'application : comme
    les moyens à signaler, la liste suit l'inventaire du jour, donc elle n'est donnée que pour un plan en rédaction ou
    en vigueur."""
    from app.modules.moyens.controle import RESERVE
    from app.modules.moyens.repository import MoyenRepository
    from app.modules.territoires.repository import TerritoireRepository

    if plan.niveau != "wilaya" or (plan.etat not in ETATS_MOYENS_SIGNALES and not figer):
        return []
    lignes = [ReserveDocOut(
        moyen_id=m.id, module_numero=m.organisme.module_ref.numero if m.organisme.module_ref else None,
        designation=m.designation, quantite=m.quantite or 1,
        commune=m.territoire.nom if m.territoire else m.commune, etat=m.etat,
    ) for m in MoyenRepository(db).list(TerritoireRepository(db).descendant_ids(plan.territoire)) if m.type == RESERVE]
    return sorted(lignes, key=lambda r: (r.designation, r.moyen_id))


# Choix de l'application (L4) : la liste des moyens à signaler (inventaire du jour) n'est calculée que pour un plan en
# rédaction ou en vigueur. Un plan approuvé pour le semestre suivant ou archivé est figé : un tableau qui changerait
# chaque jour ne doit pas y apparaître.
ETATS_MOYENS_SIGNALES = ("en_redaction", "soumis", "vise_attente", "en_vigueur")


def _moyens_a_signaler(db: Session, plan, module_ids: set[int],
                       figer: bool = False) -> tuple[int, list[MoyenSignaleOut], date | None]:
    """Inventaire actuel des modules du plan sur son territoire (et ses communes pour un plan de wilaya) : les moyens
    indisponibles, jamais contrôlés ou contrôlés depuis plus longtemps que le délai. Les réserves de la wilaya (loi
    24-04, art. 77 à 79) ne sont pas des moyens d'un module : elles n'y figurent pas (choix de l'application)."""
    from app.modules.moyens.controle import RESERVE, aujourd_hui_algerie, delai_mois, echeance, raison_signalement
    from app.modules.moyens.repository import MoyenRepository
    from app.modules.territoires.repository import TerritoireRepository

    mois = delai_mois(db)
    if plan.etat not in ETATS_MOYENS_SIGNALES and not figer:
        return mois, [], None
    aujourd_hui = aujourd_hui_algerie()
    if not module_ids:
        return mois, [], aujourd_hui
    lignes = []
    for m in MoyenRepository(db).list(TerritoireRepository(db).descendant_ids(plan.territoire)):
        module = m.organisme.module_ref
        if module is None or m.organisme.module_id not in module_ids or m.type == RESERVE:
            continue
        raison = raison_signalement(m, mois, aujourd_hui)
        if raison is None:
            continue
        lignes.append(MoyenSignaleOut(
            moyen_id=m.id, module_numero=module.numero, designation=m.designation, type=m.type, quantite=m.quantite or 1,
            commune=m.territoire.nom if m.territoire else m.commune, etat=m.etat, raison=raison,
            controle_le=m.controle_le, controle_echeance=echeance(m.controle_le, mois)))
    lignes.sort(key=lambda x: (x.module_numero, x.raison != "indisponible", x.designation))
    return mois, lignes, aujourd_hui


@router.get("/{plan_id}/export.json")
def export_json(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> dict:
    return plan_json(RedactionService(db).get_entier_for(plan_id, user))


@router.get("/{plan_id}/export.pdf")
def export_pdf(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> Response:
    plan = RedactionService(db).get_entier_for(plan_id, user)
    return Response(plan_pdf(plan), media_type="application/pdf",
                    headers=piece_jointe(f"{plan.reference}.pdf"))


# ---------------------------------------------------------------------- OC-12 C1 (D27) : commission
# Décret 19-59, art. 8 : commission présidée par le secrétaire général, secrétariat assuré par la Protection civile.
# Convocation, accusé de lecture, pointage, remarques des modules présents et PV exigé avant la soumission : choix de
# l'application (voir commission.py). Aucune position « d'accord / pas d'accord » : aucun texte ne la prévoit.


class ConvoquerIn(BaseModel):
    # Heure sans fuseau : heure d'Algérie.
    date_reunion: datetime
    lieu: str = Field(min_length=LIEU_MIN, max_length=LIEU_MAX)
    # Codes de POINTS_ORDRE_DU_JOUR (au moins un) ; précision dictée, obligatoire pour « autre ».
    points: list[str] = Field(min_length=1, max_length=len(POINTS_ORDRE_DU_JOUR))
    precision: str | None = Field(default=None, max_length=PRECISION_ODJ_MAX)


class RemarqueIn(BaseModel):
    texte: str = Field(max_length=REMARQUE_MAX)
    # Fiche du plan visée par la remarque (liste des fiches du plan) ; vide pour une remarque générale.
    fiche_id: int | None = None


class TextePvIn(BaseModel):
    texte: str | None = Field(default=None, max_length=TEXTE_PV_MAX)


class CloturerIn(BaseModel):
    # Texte du PV ; vide : le brouillon enregistré.
    texte_pv: str | None = Field(default=None, max_length=TEXTE_PV_MAX)


class ReconvoquerIn(BaseModel):
    # Heure sans fuseau : heure d'Algérie. Lieu facultatif : le même que la réunion annulée.
    date_reunion: datetime
    lieu: str | None = Field(default=None, max_length=LIEU_MAX)


class AnnulerReunionIn(BaseModel):
    motif: str | None = Field(default=None, max_length=MOTIF_MAX)


class ModuleCommissionOut(BaseModel):
    module_id: int
    module_numero: int
    module_nom: str
    module_nom_arabe: str


class ConvocationOut(ModuleCommissionOut):
    # Directeur prévenu (ou celui qui a lu ou pointé) ; vide si le module n'a pas de directeur désigné.
    directeur: str | None
    convoque: bool
    lue_le: datetime | None
    present_le: datetime | None


class RemarqueOut(ModuleCommissionOut):
    id: int
    auteur: str
    texte: str
    fiche_id: int | None
    fiche_module_numero: int | None
    creee_le: datetime
    peut_retirer: bool


class FicheCommissionOut(ModuleCommissionOut):
    id: int


class PointOrdreDuJourOut(BaseModel):
    code: str
    libelle: str


def _module(o: FichePlan | RemarqueCommission) -> dict:
    """Module d'une fiche ou d'une remarque."""
    return {"module_id": o.module_id, "module_numero": o.module.numero, "module_nom": o.module.nom,
            "module_nom_arabe": o.module.nom_arabe}


def _pv_visible(service: CommissionService, r: ReunionCommission, redige: bool) -> dict | None:
    """PV d'une réunion : figé et lisible par tous après la clôture ; tant qu'elle est ouverte, PV provisoire dont le
    texte (brouillon du secrétariat) n'est rendu qu'au secrétariat (module 1) et au secrétaire général qui le relit."""
    if r.etat == "annulee":
        return None
    pv = service.contenu_pv(r)
    if r.etat != "pv_clos" and not redige:
        pv = {**pv, "texte": None}
    return pv


class ReunionOut(BaseModel):
    id: int
    plan_id: int
    numero: int
    etat: str
    etat_libelle: str
    convoquee_par: str
    convoquee_le: datetime
    date_reunion: datetime
    # Le pointage ouvre 30 minutes avant la réunion.
    pointage_des: datetime
    lieu: str
    ordre_du_jour: str
    points_odj: list[str]
    precision_odj: str | None
    convocations: list[ConvocationOut]
    presents: int
    # Numéros des modules qui n'ont pas pointé : le PV ne se clôt que si tous sont présents.
    absents: list[int]
    remarques: list[RemarqueOut]
    # Brouillon du texte du PV : pour le secrétariat (module 1) et le secrétaire général, tant que la réunion est convoquée.
    texte_pv: str | None
    # Secrétariat de la commission (art. 8) : « Protection civile (module 1) — nom du directeur ».
    secretariat: str
    est_secretaire: bool
    # Le secrétariat pointe les modules dont le directeur est dans la salle sans l'application.
    peut_pointer_pour: bool
    motif_annulation: str | None
    pv_clos_le: datetime | None
    pv_clos_par: str | None
    # Contenu du PV : figé à la clôture ; provisoire (calculé à la volée) tant que la réunion est convoquée.
    pv: dict | None
    # Module dont l'utilisateur est le directeur désigné sur le territoire.
    mon_module_id: int | None
    ma_convocation_lue: bool
    je_suis_present: bool
    peut_accuser_lecture: bool
    peut_pointer: bool
    pointage_ouvert: bool
    peut_remarquer: bool
    peut_rediger_pv: bool
    peut_cloturer: bool
    peut_annuler: bool
    peut_reconvoquer: bool

    @classmethod
    def of(cls, r: ReunionCommission, user: User, service: CommissionService) -> "ReunionOut":
        plan = r.plan
        ouverte = r.etat == "convoquee" and plan.etat == "en_redaction"
        sg = service.redaction.est_sg(user, plan)
        secretaire = service.est_secretaire(user, plan)
        fiche = service.module_dirige(user, plan)
        convocations = []
        for f, c in service.lignes(r):
            convocations.append(ConvocationOut(
                **_module(f), directeur=c.directeur.nom_complet if c and c.directeur else None,
                convoque=c is not None and c.directeur_id is not None,
                lue_le=c.lue_le if c else None, present_le=c.present_le if c else None,
            ))
        mienne = next((c for c in convocations if fiche is not None and c.module_id == fiche.module_id), None)
        present = mienne is not None and mienne.present_le is not None
        pointage = service.pointage_ouvert(r)
        remarques = [
            RemarqueOut(
                **_module(m), id=m.id, auteur=m.auteur.nom_complet, texte=m.texte, fiche_id=m.fiche_id,
                fiche_module_numero=m.fiche.module.numero if m.fiche else None, creee_le=m.creee_le,
                peut_retirer=ouverte and fiche is not None and m.module_id == fiche.module_id,
            )
            for m in sorted(r.remarques, key=lambda m: (m.module.numero, m.id))
        ]
        return cls(
            id=r.id, plan_id=r.plan_id, numero=service.numero(r), etat=r.etat, etat_libelle=ETATS_REUNION.get(r.etat, r.etat),
            convoquee_par=r.convoquee_par.nom_complet, convoquee_le=r.convoquee_le, date_reunion=r.date_reunion,
            pointage_des=service.pointage_ouvert_le(r), lieu=r.lieu, ordre_du_jour=r.ordre_du_jour,
            points_odj=list(r.points_odj or []), precision_odj=r.precision_odj,
            convocations=convocations, presents=sum(1 for c in convocations if c.present_le is not None),
            absents=[c.module_numero for c in convocations if c.present_le is None],
            remarques=remarques,
            texte_pv=r.texte_pv if (sg or secretaire) and r.etat == "convoquee" else None,
            secretariat=service.secretariat(plan), est_secretaire=secretaire,
            peut_pointer_pour=ouverte and secretaire and pointage,
            motif_annulation=r.motif_annulation, pv_clos_le=r.pv_clos_le,
            pv_clos_par=r.pv_clos_par.nom_complet if r.pv_clos_par else None,
            pv=_pv_visible(service, r, sg or secretaire),
            mon_module_id=fiche.module_id if fiche else None,
            ma_convocation_lue=mienne is not None and mienne.lue_le is not None,
            je_suis_present=present,
            peut_accuser_lecture=ouverte and fiche is not None and (mienne is None or mienne.lue_le is None),
            peut_pointer=ouverte and fiche is not None and not present and pointage,
            pointage_ouvert=pointage,
            peut_remarquer=ouverte and present,
            peut_rediger_pv=ouverte and secretaire,
            peut_cloturer=ouverte and sg and service.date_atteinte(r) and all(c.present_le for c in convocations),
            peut_annuler=ouverte and sg,
            peut_reconvoquer=ouverte and sg and any(c.present_le is None for c in convocations),
        )


class CommissionOut(BaseModel):
    plan_id: int
    plan_etat: str
    reunions: list[ReunionOut]
    pv_clos: bool
    # Ce qui bloque la soumission du côté de la commission ; vide si rien ne bloque.
    blocage: str | None
    # Même raison, en code et paramètres, pour l'afficher en français ou en arabe.
    blocage_raison: BlocageOut | None
    peut_convoquer: bool
    # Choix prédéfinis : points de l'ordre du jour, fiches du plan (pour lier une remarque à une fiche).
    points_odj: list[PointOrdreDuJourOut]
    fiches: list[FicheCommissionOut]


@router.get("/{plan_id}/commission", response_model=CommissionOut)
def commission(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture_fiche)) -> CommissionOut:
    """Réunions de la commission sur cette version du plan : SG, directeurs des modules du territoire, autorité."""
    service = CommissionService(db)
    plan, reunions = service.lister(user, plan_id)
    ouverte = any(r.etat == "convoquee" for r in reunions)
    raison = service.raison_blocage(plan) if plan.etat == "en_redaction" else None
    return CommissionOut(
        plan_id=plan.id, plan_etat=plan.etat, reunions=[ReunionOut.of(r, user, service) for r in reunions],
        pv_clos=any(r.etat == "pv_clos" for r in reunions),
        blocage=texte_blocage(raison) if raison else None,
        blocage_raison=BlocageOut(**raison) if raison else None,
        peut_convoquer=service.redaction.est_sg(user, plan) and plan.etat == "en_redaction" and not ouverte,
        points_odj=[PointOrdreDuJourOut(code=c, libelle=lib) for c, lib in POINTS_ORDRE_DU_JOUR.items()],
        fiches=[FicheCommissionOut(id=f.id, **_module(f)) for f in sorted(plan.fiches, key=lambda f: f.module.numero)],
    )


@router.post("/{plan_id}/commission/reunions", response_model=ReunionOut, status_code=status.HTTP_201_CREATED)
def convene(plan_id: int, data: ConvoquerIn, db: Session = Depends(get_db), user: User = Depends(_sg)) -> ReunionOut:
    service = CommissionService(db)
    reunion = service.convoquer(user, plan_id, data.date_reunion, data.lieu, data.points, data.precision)
    return ReunionOut.of(reunion, user, service)


@router.get("/{plan_id}/commission/reunions/{reunion_id}", response_model=ReunionOut)
def get_meeting(plan_id: int, reunion_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture_fiche)) -> ReunionOut:
    service = CommissionService(db)
    return ReunionOut.of(service.reunion(user, plan_id, reunion_id), user, service)


@router.post("/{plan_id}/commission/reunions/{reunion_id}/lecture", response_model=ReunionOut)
def acknowledge(plan_id: int, reunion_id: int, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> ReunionOut:
    """Accusé de lecture de la convocation par le directeur désigné du module (« J'ai pris connaissance »)."""
    service = CommissionService(db)
    return ReunionOut.of(service.accuser_lecture(user, plan_id, reunion_id), user, service)


@router.post("/{plan_id}/commission/reunions/{reunion_id}/presence", response_model=ReunionOut)
def check_in(plan_id: int, reunion_id: int, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> ReunionOut:
    """« Je suis présent » : de 30 minutes avant l'heure de la réunion jusqu'à la clôture du PV."""
    service = CommissionService(db)
    return ReunionOut.of(service.pointer(user, plan_id, reunion_id), user, service)


@router.post("/{plan_id}/commission/reunions/{reunion_id}/presence/{fiche_id}", response_model=ReunionOut)
def check_in_for(plan_id: int, reunion_id: int, fiche_id: int, db: Session = Depends(get_db),
                 user: User = Depends(_pcf)) -> ReunionOut:
    """Le secrétariat (directeur du module 1, art. 8) pointe la présence d'un autre module présent dans la salle."""
    service = CommissionService(db)
    return ReunionOut.of(service.pointer_pour(user, plan_id, reunion_id, fiche_id), user, service)


@router.post("/{plan_id}/commission/reunions/{reunion_id}/remarques", response_model=ReunionOut,
             status_code=status.HTTP_201_CREATED)
def add_remark(plan_id: int, reunion_id: int, data: RemarqueIn, db: Session = Depends(get_db),
               user: User = Depends(_pcf)) -> ReunionOut:
    """Remarque du module du directeur, présent à la réunion (éventuellement sur une fiche du plan)."""
    service = CommissionService(db)
    return ReunionOut.of(service.remarquer(user, plan_id, reunion_id, data.texte, data.fiche_id), user, service)


@router.delete("/{plan_id}/commission/reunions/{reunion_id}/remarques/{remarque_id}", response_model=ReunionOut)
def remove_remark(plan_id: int, reunion_id: int, remarque_id: int, db: Session = Depends(get_db),
                  user: User = Depends(_pcf)) -> ReunionOut:
    service = CommissionService(db)
    return ReunionOut.of(service.retirer_remarque(user, plan_id, reunion_id, remarque_id), user, service)


@router.put("/{plan_id}/commission/reunions/{reunion_id}/texte-pv", response_model=ReunionOut)
def draft_minutes(plan_id: int, reunion_id: int, data: TextePvIn, db: Session = Depends(get_db),
                  user: User = Depends(_pcf)) -> ReunionOut:
    """Brouillon du texte du PV rédigé par le secrétariat de la commission (directeur du module 1, art. 8)."""
    service = CommissionService(db)
    return ReunionOut.of(service.rediger_pv(user, plan_id, reunion_id, data.texte), user, service)


@router.post("/{plan_id}/commission/reunions/{reunion_id}/cloturer", response_model=ReunionOut)
def close_minutes(plan_id: int, reunion_id: int, data: CloturerIn | None = None, db: Session = Depends(get_db),
                  user: User = Depends(_sg)) -> ReunionOut:
    service = CommissionService(db)
    texte = data.texte_pv if data is not None else None
    return ReunionOut.of(service.cloturer(user, plan_id, reunion_id, texte), user, service)


@router.post("/{plan_id}/commission/reunions/{reunion_id}/reconvoquer", response_model=ReunionOut,
             status_code=status.HTTP_201_CREATED)
def reconvene(plan_id: int, reunion_id: int, data: ReconvoquerIn, db: Session = Depends(get_db),
              user: User = Depends(_sg)) -> ReunionOut:
    """Modules absents : la réunion est annulée et la commission convoquée à nouveau (même ordre du jour)."""
    service = CommissionService(db)
    return ReunionOut.of(service.reconvoquer(user, plan_id, reunion_id, data.date_reunion, data.lieu), user, service)


@router.post("/{plan_id}/commission/reunions/{reunion_id}/annuler", response_model=ReunionOut)
def cancel_meeting(plan_id: int, reunion_id: int, data: AnnulerReunionIn, db: Session = Depends(get_db),
                   user: User = Depends(_sg)) -> ReunionOut:
    service = CommissionService(db)
    return ReunionOut.of(service.annuler(user, plan_id, reunion_id, data.motif), user, service)


# ---------------------------------------------------------------------- fiches


@fiches_router.get("/mon-module", response_model=list[FicheOut])
def my_module(db: Session = Depends(get_db), user: User = Depends(require_permission_ou_preparation(Perm.FICHE_LIRE))) -> list[FicheOut]:
    service = RedactionService(db)
    return [FicheOut.of(f, user, service) for f in service.fiches_du_module(user)]


@fiches_router.get("/{fiche_id}", response_model=FicheOut)
def get_fiche(fiche_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture_fiche)) -> FicheOut:
    service = RedactionService(db)
    return FicheOut.of(service.fiche(fiche_id, user), user, service)


@fiches_router.get("/{fiche_id}/comptes", response_model=list[CompteModule])
def module_accounts(fiche_id: int, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> list[CompteModule]:
    """Comptes du module sur le territoire : le PCF désigné y choisit les personnes de la fiche."""
    return [CompteModule(**p) for p in RedactionService(db).comptes_du_module(user, fiche_id)]


@fiches_router.get("/{fiche_id}/moyens", response_model=list[MoyenFiche])
def module_means(fiche_id: int, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> list[MoyenFiche]:
    """Inventaire du module sur le territoire : le PCF désigné le reprend dans la fiche."""
    return [MoyenFiche(**m) for m in RedactionService(db).moyens_du_module(user, fiche_id)]


@fiches_router.patch("/{fiche_id}", response_model=FicheOut)
def update_fiche(fiche_id: int, data: FicheIn, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> FicheOut:
    service = RedactionService(db)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    return FicheOut.of(service.modifier_fiche(user, fiche_id, changes), user, service)


@fiches_router.post("/{fiche_id}/remettre", response_model=FicheOut)
def hand_in(fiche_id: int, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> FicheOut:
    service = RedactionService(db)
    return FicheOut.of(service.remettre(user, fiche_id), user, service)


@fiches_router.post("/{fiche_id}/revue", response_model=FicheOut)
def review(fiche_id: int, data: RevueIn, db: Session = Depends(get_db), user: User = Depends(_sg)) -> FicheOut:
    service = RedactionService(db)
    return FicheOut.of(service.revoir(user, fiche_id, data.valider, data.commentaire), user, service)


class CandidatOut(BaseModel):
    id: int
    nom_complet: str
    telephone: str | None
    telephone2: str | None


@fiches_router.get("/{fiche_id}/pcf", response_model=list[CandidatOut])
def pcf_candidates(fiche_id: int, db: Session = Depends(get_db), user: User = Depends(_sg)) -> list[CandidatOut]:
    return [CandidatOut(id=u.id, nom_complet=u.nom_complet, telephone=u.telephone, telephone2=u.telephone2)
            for u in RedactionService(db).pcf_candidats(user, fiche_id)]


@fiches_router.post("/{fiche_id}/affecter", response_model=FicheOut)
def assign(fiche_id: int, data: AffecterIn, db: Session = Depends(get_db), user: User = Depends(_sg)) -> FicheOut:
    service = RedactionService(db)
    return FicheOut.of(service.affecter(user, fiche_id, data.redacteur_id), user, service)


@fiches_router.post("/{fiche_id}/import", response_model=ImportOut)
async def import_preview(
    fiche_id: int, fichier: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(_pcf)
) -> ImportOut:
    contenu = await fichier.read(csv_import.TAILLE_MAX + 1)
    return ImportOut.of(RedactionService(db).import_apercu(user, fiche_id, contenu, fichier.filename or ""))


@fiches_router.post("/imports/{import_id}/appliquer", response_model=FicheOut)
def import_apply(import_id: int, data: AppliquerIn, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> FicheOut:
    service = RedactionService(db)
    return FicheOut.of(service.import_appliquer(user, import_id, data.remplacer), user, service)


# ---------------------------------------------------------------------- agents sans compte


@fiches_router.post("/{fiche_id}/comptes-a-creer", response_model=ComptesACreerOut)
def accounts_to_create(fiche_id: int, data: ComptesACreerIn, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> ComptesACreerOut:
    """Agents sans compte : « envoyer » faux = vérifier (e-mails proposés, erreurs) ; vrai = demander à l'administrateur."""
    lignes, erreurs, demande = RedactionService(db).comptes_a_creer(
        user, fiche_id, [p.model_dump(exclude={"mot_de_passe_initial"}) for p in data.personnes], data.envoyer)
    service = DemandesComptesService(db)
    return ComptesACreerOut(lignes=[PersonneACreer.of(l) for l in lignes], erreurs=erreurs,
                            demande=DemandeComptesOut.of(demande, user, service) if demande else None)


_demandes = require_permission_ou_preparation(Perm.FICHE_REDIGER, Perm.COMPTE_GERER)
_admin = require_permission(Perm.COMPTE_GERER)


class CommuneOut(BaseModel):
    id: int
    nom: str


@demandes_comptes_router.get("", response_model=list[DemandeComptesOut])
def list_account_requests(db: Session = Depends(get_db), user: User = Depends(_demandes)) -> list[DemandeComptesOut]:
    """PCF : ses demandes ; administrateur : celles de sa wilaya (en attente d'abord)."""
    service = DemandesComptesService(db)
    return [DemandeComptesOut.of(d, user, service) for d in service.list(user)]


@demandes_comptes_router.get("/communes", response_model=list[CommuneOut])
def request_communes(db: Session = Depends(get_db), user: User = Depends(_pcf)) -> list[CommuneOut]:
    """Communes où le PCF peut demander un compte d'agent (la sienne, ou celles de sa wilaya)."""
    return [CommuneOut(id=c.id, nom=c.nom) for c in sorted(DemandesComptesService(db)._communes_possibles(user).values(), key=lambda c: c.nom)]


@demandes_comptes_router.get("/{demande_id}", response_model=DemandeComptesOut)
def get_account_request(demande_id: int, db: Session = Depends(get_db), user: User = Depends(_demandes)) -> DemandeComptesOut:
    service = DemandesComptesService(db)
    return DemandeComptesOut.of(service.get(demande_id, user), user, service)


@demandes_comptes_router.get("/{demande_id}/csv", response_class=PlainTextResponse)
def account_request_csv(demande_id: int, db: Session = Depends(get_db), user: User = Depends(_demandes)) -> PlainTextResponse:
    service = DemandesComptesService(db)
    demande = service.get(demande_id, user)
    return PlainTextResponse(service.csv(demande), media_type="text/csv; charset=utf-8",
                             headers=piece_jointe(f"comptes_a_creer_{demande.id}.csv"))


@demandes_comptes_router.post("/{demande_id}/traiter", response_model=DemandeComptesOut)
def handle_account_request(demande_id: int, data: TraiterDemandeIn, db: Session = Depends(get_db), user: User = Depends(_admin)) -> DemandeComptesOut:
    service = DemandesComptesService(db)
    return DemandeComptesOut.of(service.traiter(user, demande_id, data.creer, data.motif), user, service)
