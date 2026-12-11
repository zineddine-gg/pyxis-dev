"""Objets échangés avec l'API : semestres, désignations, candidats, avis, horloge de démonstration (OC-10)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.auth.models import User
from app.modules.designations.models import (
    ETATS_DESIGNATION,
    PRECISION_BASCULE_MAX,
    TYPES_AVIS,
    AvisPeriode,
    BasculeSuppleant,
    Designation,
    Periode,
)
from app.modules.designations.service import role_libelle
from app.modules.organismes.autorites import titre_autorite

PeriodeCode = Literal["en_cours", "prochaine"]
RoleDesigne = Literal["directeur_module", "responsable_module", "agent_module"]


class PeriodeOut(BaseModel):
    id: int
    annee: int
    semestre: int
    # « S1 » / « S2 » ; libellé « ORSEC S1 2027 » (le front écrit « ORSEC س1 2027 » en arabe).
    code: str
    libelle: str
    debut: date
    fin: date
    echeance: date
    fenetre_debut: date

    @classmethod
    def of(cls, p: Periode) -> "PeriodeOut":
        return cls(id=p.id, annee=p.annee, semestre=p.semestre, code=p.code, libelle=p.libelle, debut=p.debut, fin=p.fin,
                   echeance=p.echeance, fenetre_debut=p.fenetre_debut)


class DesignationOut(BaseModel):
    id: int
    periode: PeriodeOut
    compte_id: int
    # Instantanés : nom et rôle de l'époque.
    nom_complet: str
    libelle: str
    role_code: str
    role_libelle: str
    module_id: int
    module_numero: int
    territoire_id: int
    territoire_nom: str
    territoire_niveau: str
    etat: str
    etat_libelle: str
    # Nom de qui a désigné ; vide : la plateforme (reprise, reconduction).
    designe_par: str | None
    designe_le: datetime
    debut_le: date | None
    fin_le: date | None
    motif_fin: str | None
    reconduite: bool
    origine_id: int | None
    # Compte désactivé depuis : « compte désactivé — à remplacer ».
    compte_actif: bool

    @classmethod
    def of(cls, d: Designation) -> "DesignationOut":
        return cls(
            id=d.id, periode=PeriodeOut.of(d.periode), compte_id=d.compte_id, nom_complet=d.nom_complet, libelle=d.libelle,
            role_code=d.role_code, role_libelle=role_libelle(d.role_code), module_id=d.module_id,
            module_numero=d.module.numero, territoire_id=d.territoire_id, territoire_nom=d.territoire.nom,
            territoire_niveau=d.territoire.type, etat=d.etat, etat_libelle=ETATS_DESIGNATION.get(d.etat, d.etat),
            designe_par=d.designe_par.nom_complet if d.designe_par else None, designe_le=d.designe_le,
            debut_le=d.debut_le, fin_le=d.fin_le, motif_fin=d.motif_fin, reconduite=d.etat == "reconduite",
            origine_id=d.origine_id, compte_actif=bool(d.compte.actif),
        )


class CandidatOut(BaseModel):
    """Compte proposé, avec ses numéros : celui qui désigne doit pouvoir joindre la personne."""

    id: int
    nom_complet: str
    email: str
    profil: str | None
    territoire_nom: str | None
    role_actuel_libelle: str
    numeros_complets: bool
    numeros: list[str] = []

    @classmethod
    def of(cls, u: User) -> "CandidatOut":
        complets = bool(u.telephone and u.telephone2) and (u.profil != "responsable" or bool(u.telephone_fixe))
        return cls(id=u.id, nom_complet=u.nom_complet, email=u.email, profil=u.profil,
                   territoire_nom=u.territoire.nom if u.territoire else None, role_actuel_libelle=u.role.libelle,
                   numeros_complets=complets, numeros=[n for n in (u.telephone_fixe, u.telephone, u.telephone2) if n])


class DesignerIn(BaseModel):
    periode: PeriodeCode = "en_cours"
    role_code: RoleDesigne
    compte_id: int
    # Le SG choisit le module ; le directeur désigne dans son unité (un autre module est refusé).
    module_id: int | None = None
    # Facultatif : vérifié (un SG ne désigne que pour son territoire, un directeur que dans son unité).
    territoire_id: int | None = None


class RetirerIn(BaseModel):
    motif: str | None = Field(default=None, max_length=1000)


class BasculeIn(BaseModel):
    # Code d'un motif prédéfini (MOTIFS_BASCULE) ; un code inconnu est refusé par le service (422, liste donnée).
    motif: str = Field(max_length=40)
    # Précision facultative (dictée ou clavier).
    precision: str | None = Field(default=None, max_length=PRECISION_BASCULE_MAX)


class BasculeOut(BaseModel):
    id: int
    module_numero: int
    territoire_nom: str
    periode_libelle: str
    ancien_nom: str
    nouveau_nom: str
    motif: str
    motif_libelle: str
    precision: str | None
    par: str
    faite_le: datetime
    nouvelle: DesignationOut

    @classmethod
    def of(cls, b: BasculeSuppleant, nouvelle: Designation) -> "BasculeOut":
        return cls(id=b.id, module_numero=b.module.numero, territoire_nom=b.territoire.nom,
                   periode_libelle=b.periode.libelle, ancien_nom=b.ancien_nom, nouveau_nom=b.nouveau_nom, motif=b.motif,
                   motif_libelle=b.motif_libelle, precision=b.precision, par=b.par.nom_complet, faite_le=b.faite_le,
                   nouvelle=DesignationOut.of(nouvelle))


class ReprendreIn(BaseModel):
    periode: Literal["prochaine"] = "prochaine"


class NonReprise(BaseModel):
    compte_id: int
    nom: str
    raison: str


class ReprendreOut(BaseModel):
    creees: list[DesignationOut]
    non_reprises: list[NonReprise]


class UniteOut(BaseModel):
    module_id: int
    numero: int
    nom: str
    nom_arabe: str
    titre_directeur: str
    directeur: DesignationOut | None
    suppleants: list[DesignationOut]
    # Directeur en fonction : le suppléant n° 1 qui prendrait le commandement (vide : aucun suppléant en fonction).
    suppleant_n1: DesignationOut | None = None
    agents: int
    bloque: bool
    # Plan ORSEC du semestre approuvé ou en cours d'approbation : l'équipe ne change plus (raison, sinon vide).
    plan_fige: str | None = None
    compte_inactif: bool
    reconduite: bool

    @classmethod
    def of(cls, ligne: dict) -> "UniteOut":
        m = ligne["module"]
        return cls(
            module_id=m.id, numero=m.numero, nom=m.nom, nom_arabe=m.nom_arabe, titre_directeur=ligne["titre_directeur"],
            directeur=DesignationOut.of(ligne["directeur"]) if ligne["directeur"] else None,
            suppleants=[DesignationOut.of(d) for d in ligne["suppleants"]],
            suppleant_n1=DesignationOut.of(ligne["suppleant_n1"]) if ligne.get("suppleant_n1") else None,
            agents=ligne["agents"], bloque=ligne["bloque"],
            plan_fige=ligne.get("plan_fige"), compte_inactif=ligne["compte_inactif"], reconduite=ligne["reconduite"],
        )


class UniteEquipeOut(BaseModel):
    module_id: int
    numero: int
    nom: str
    titre_directeur: str
    territoire_id: int
    territoire_nom: str
    niveau: str


class MonEquipeOut(BaseModel):
    unite: UniteEquipeOut
    periode: PeriodeOut
    periode_code: str
    directeur: DesignationOut
    suppleants: list[DesignationOut]
    agents: list[DesignationOut]
    periodes_possibles: list[str]
    bloque: bool
    plan_fige: str | None = None
    fenetre_ouverte: bool

    @classmethod
    def of(cls, e: dict) -> "MonEquipeOut":
        d: Designation = e["directeur"]
        return cls(
            unite=UniteEquipeOut(module_id=d.module_id, numero=d.module.numero, nom=d.module.nom,
                                 titre_directeur=titre_autorite(d.module.numero, d.territoire.type),
                                 territoire_id=d.territoire_id, territoire_nom=d.territoire.nom, niveau=d.territoire.type),
            periode=PeriodeOut.of(e["periode"]), periode_code=e["periode_code"], directeur=DesignationOut.of(d),
            suppleants=[DesignationOut.of(x) for x in e["suppleants"]], agents=[DesignationOut.of(x) for x in e["agents"]],
            periodes_possibles=e["periodes_possibles"], bloque=e["bloque"], plan_fige=e.get("plan_fige"),
            fenetre_ouverte=e["fenetre_ouverte"],
        )


class PreparationOut(BaseModel):
    ouverte: bool
    periode: PeriodeOut
    echeance: date
    # Plan ORSEC du prochain semestre du territoire du SG : null (pas encore ouvert) ou son état.
    plan_etat: str | None = None


class EtatOut(BaseModel):
    aujourdhui: date
    mode_demo: bool
    horloge_avancee: bool
    en_cours: PeriodeOut
    prochaine: PeriodeOut
    fenetre_ouverte: bool
    preparation: PreparationOut | None = None


class AvisOut(BaseModel):
    id: int
    periode: PeriodeOut
    territoire_id: int
    territoire_nom: str
    type: str
    type_libelle: str
    modules: list[int]
    message: str
    cree_le: datetime
    regle_le: datetime | None
    regle: bool

    @classmethod
    def of(cls, a: AvisPeriode) -> "AvisOut":
        return cls(id=a.id, periode=PeriodeOut.of(a.periode), territoire_id=a.territoire_id, territoire_nom=a.territoire.nom,
                   type=a.type, type_libelle=TYPES_AVIS.get(a.type, a.type), modules=list(a.modules or []), message=a.message,
                   cree_le=a.cree_le, regle_le=a.regle_le, regle=a.regle_le is not None)


class PlanOrsecPeriodeOut(BaseModel):
    id: int
    version: int
    etat: str
    etat_libelle: str
    arrete_numero: str | None


class PlanDeclencheOut(BaseModel):
    id: int
    reference: str
    libelle: str
    exercice: bool
    declenche_le: datetime
    leve_le: datetime | None
    rapport_id: int | None


class PeriodeHistoriqueOut(BaseModel):
    periode: PeriodeOut
    territoire_id: int | None
    territoire_nom: str | None
    plan_orsec: PlanOrsecPeriodeOut | None
    plans_declenches: list[PlanDeclencheOut]


class VersIn(BaseModel):
    annee: int = Field(ge=2000, le=2100)
    semestre: int = Field(ge=1, le=2)


class AvancerIn(BaseModel):
    # Doit être exactement le prochain semestre : un double clic ou deux onglets ne font pas sauter deux semestres.
    vers: VersIn


class HorlogeOut(BaseModel):
    active: bool
    date_reelle: date
    date_simulee: date | None
    aujourdhui: date
    en_cours: PeriodeOut
    prochaine: PeriodeOut
    fenetre_ouverte: bool
    horloge_avancee: bool
    # Bouton facultatif « Aller au 15/05/2027 (préparation) » : la date, si elle est dans le futur.
    preparation_date: date | None


class HorlogeActionOut(BaseModel):
    horloge: HorlogeOut
    message: str
    rapport: dict | None = None
