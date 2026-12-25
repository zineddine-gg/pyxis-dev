"""Objets échangés avec l'API pour les signalements."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.signalements.groupes import motif_pour_l_auteur
from app.modules.signalements.referentiels import (
    CATEGORIES,
    DEGATS_AGRICOLES,
    EVENEMENTS,
    GRAVITES,
    MOTIFS_CORRECTION_TYPE,
    PRECISION_CORRECTION_MAX,
    SourcePosition,
)


# Suite 10, tâche 74 : longueur minimale de la description quand il n'y a pas de photo.
DESCRIPTION_MIN = 10


class SignalementIn(BaseModel):
    """Formulaire du citoyen : type, description, position (GPS ou commune), photo, personnes concernées.

    Le citoyen ne choisit pas d'organisme : la plateforme route le signalement vers les modules.
    """

    categorie: str
    # Suite 10, tâche 74 (décision 6 du 19/12) : la description devient facultative quand une photo est jointe ; sans
    # photo, 10 caractères au moins (une position seule ne suffit pas). La catégorie et la commune restent exigées.
    description: str = Field(default="", max_length=2000)
    avec_photo: bool = Field(default=False, exclude=True)
    commune_id: int | None = None
    adresse: str | None = Field(default=None, max_length=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    source_position: SourcePosition | None = None
    nombre_personnes: int = Field(default=0, ge=0, le=100000)
    degats: list[str] = Field(default_factory=list)

    @field_validator("categorie")
    @classmethod
    def _categorie(cls, value: str) -> str:
        if value not in EVENEMENTS:
            raise ValueError("Type de catastrophe inconnu.")
        return value

    @field_validator("degats")
    @classmethod
    def _degats(cls, values: list[str]) -> list[str]:
        unknown = [v for v in values if v not in DEGATS_AGRICOLES]
        if unknown:
            raise ValueError(f"Type de dégâts inconnu : {', '.join(unknown)}.")
        return sorted(set(values))

    @model_validator(mode="after")
    def _description(self) -> "SignalementIn":
        self.description = self.description.strip()
        if not self.avec_photo and len(self.description) < DESCRIPTION_MIN:
            raise ValueError("Décrivez ce qui se passe (10 caractères au moins), ou joignez une photo.")
        return self

    @model_validator(mode="after")
    def _position(self) -> "SignalementIn":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude et longitude doivent être renseignées ensemble.")
        if self.latitude is None:
            self.source_position = None
            if self.commune_id is None:
                raise ValueError("Indiquez la commune ou partagez votre position.")
        elif self.source_position is None:
            self.source_position = SourcePosition.MANUELLE
        return self


class ConfirmationIn(BaseModel):
    """`categorie` : type corrigé par la Protection civile (il décide des modules alertés, OC-11)."""

    gravite: int = Field(ge=1, le=4)
    motif: str | None = Field(default=None, max_length=1000)
    categorie: str | None = Field(default=None, max_length=32)


class RejetIn(BaseModel):
    """`nature` : erreur de bonne foi ou fausse alerte volontaire (exigée pour un signalement réel). Pour une carte de
    plusieurs signalements, `signalements_volontaires` dit lesquels sont volontaires. `version` : celle de la carte que
    le PCO a sous les yeux (`groupe.version`) ; sans elle, il n'a vu qu'un signalement seul."""

    motif: str = Field(default="", max_length=1000)
    nature: Literal["bonne_foi", "volontaire"] | None = None
    signalements_volontaires: list[int] | None = Field(default=None, max_length=5000)
    version: str | None = Field(default=None, max_length=64)


class RattachementIn(BaseModel):
    principal_id: int


class PersonneOut(BaseModel):
    id: int
    nom_complet: str
    role_code: str


def person(u) -> PersonneOut | None:
    return PersonneOut(id=u.id, nom_complet=u.nom_complet, role_code=u.role_code) if u else None


class SignalementOut(BaseModel):
    id: int
    reference: str
    categorie: str
    categorie_libelle: str
    type_code: str | None
    type_libelle: str | None
    description: str
    commune_id: int | None
    wilaya: str
    commune: str
    adresse: str | None
    latitude: float | None
    longitude: float | None
    source_position: str | None
    nombre_personnes: int
    degats: list[str]
    a_photo: bool
    statut: str
    gravite: int | None
    gravite_libelle: str | None
    module_nom: str | None
    motif_decision: str | None
    decide_le: datetime | None
    decide_par: PersonneOut | None
    auteur: PersonneOut
    cree_le: datetime
    # Suite 7, tâche 49 : le type a été corrigé par la Protection civile (le citoyen voit le nouveau type).
    type_corrige: bool = False
    # Lot 1 (18/12) : signalement d'exercice (bandeau « EXERCICE », IA d'aide cachée), exercice du programme, origine.
    exercice: bool = False
    exercice_id: int | None = None
    source: str = "citoyen"
    # Suite 11, tâche 86 : heure réelle d'un signalement fait hors ligne (vide : envoyé tout de suite).
    signale_le: datetime | None = None
    # Rejet : erreur de bonne foi ou fausse alerte volontaire (le citoyen et le PCO le lisent).
    nature_rejet: str | None = None

    @classmethod
    def fields_of(cls, s) -> dict:
        return dict(
            id=s.id,
            reference=s.reference,
            categorie=s.categorie,
            categorie_libelle=CATEGORIES.get(s.categorie, s.categorie),
            type_code=s.type_code,
            type_libelle=s.type_ref.libelle if s.type_ref else None,
            description=s.description,
            commune_id=s.commune_id,
            wilaya=s.wilaya,
            commune=s.commune,
            adresse=s.adresse,
            latitude=s.latitude,
            longitude=s.longitude,
            source_position=s.source_position,
            nombre_personnes=s.nombre_personnes,
            degats=list(s.degats or []),
            a_photo=bool(s.photo_fichier),
            statut=s.statut,
            gravite=s.gravite,
            gravite_libelle=GRAVITES.get(s.gravite) if s.gravite else None,
            module_nom=s.module.nom if s.module else None,
            motif_decision=s.motif_decision,
            decide_le=s.decide_le,
            decide_par=person(s.decide_par),
            exercice=bool(s.exercice),
            exercice_id=s.exercice_id,
            source=s.source or "citoyen",
            auteur=person(s.auteur),
            cree_le=s.cree_le,
            signale_le=getattr(s, "signale_le", None),
            type_corrige=bool(getattr(s, "corrections_type", None))
            or bool(getattr(s, "principal_id", None) and s.categorie_declaree != s.categorie),
            nature_rejet=getattr(s, "nature_rejet", None),
        )

    @classmethod
    def of(cls, s) -> "SignalementOut":
        """Vue de l'auteur : jamais le motif écrit pour l'auteur d'un autre signalement de la carte."""
        return cls(**{**cls.fields_of(s), "motif_decision": motif_pour_l_auteur(s)})


class CorrectionTypeIn(BaseModel):
    """Suite 7, tâche 49 : nouveau type (liste prédéfinie), motif prédéfini, précision facultative (dictée)."""

    categorie: str = Field(max_length=32)
    motif: str = Field(max_length=24)
    precision: str = Field(default="", max_length=PRECISION_CORRECTION_MAX)


class CorrectionTypeOut(BaseModel):
    ancienne_categorie: str
    ancien_libelle: str
    nouvelle_categorie: str
    nouveau_libelle: str
    motif: str
    motif_libelle: str
    motif_libelle_ar: str
    precision: str
    auteur: PersonneOut | None
    le: datetime

    @classmethod
    def of(cls, c) -> "CorrectionTypeOut":
        fr, ar = MOTIFS_CORRECTION_TYPE.get(c.motif, (c.motif, c.motif))
        return cls(
            ancienne_categorie=c.ancienne_categorie,
            ancien_libelle=CATEGORIES.get(c.ancienne_categorie, c.ancienne_categorie),
            nouvelle_categorie=c.nouvelle_categorie,
            nouveau_libelle=CATEGORIES.get(c.nouvelle_categorie, c.nouvelle_categorie),
            motif=c.motif,
            motif_libelle=fr,
            motif_libelle_ar=ar,
            precision=c.precision,
            auteur=person(c.auteur),
            le=c.le,
        )


class InterventionResume(BaseModel):
    id: int
    reference: str
    module_id: int
    module_numero: int
    module_nom: str
    responsable: str
    etat: str


class PropositionGroupeOut(BaseModel):
    """Autre carte qui semble être la même catastrophe : le PCO de la Protection civile décide."""

    id: int
    reference: str
    categorie_libelle: str
    raison: str
    distance_m: int | None
    total: int


class GroupeOut(BaseModel):
    """Signalements réunis sur une carte : combien, par combien de personnes, et les cartes proches à vérifier."""

    total: int = 1
    auteurs: int = 1
    personnes_max: int = 0
    photos: int = 0
    dernier_le: datetime | None = None
    version: str = ""
    propositions: list[PropositionGroupeOut] = []

    @classmethod
    def of(cls, g) -> "GroupeOut":
        return cls(
            total=g.total, auteurs=g.auteurs, personnes_max=g.personnes_max, photos=g.photos, dernier_le=g.dernier_le,
            version=g.version,
            propositions=[
                PropositionGroupeOut(
                    id=p.principal.id, reference=p.principal.reference,
                    categorie_libelle=CATEGORIES.get(p.principal.categorie, p.principal.categorie),
                    raison=p.raison, distance_m=p.distance_m, total=p.total,
                )
                for p in g.propositions
            ],
        )


class MembreGroupeOut(BaseModel):
    id: int
    reference: str
    principal: bool
    auteur: PersonneOut
    cree_le: datetime
    signale_le: datetime | None
    categorie: str
    categorie_libelle: str
    description: str
    adresse: str | None
    latitude: float | None
    longitude: float | None
    nombre_personnes: int
    a_photo: bool
    nature_rejet: str | None

    @classmethod
    def of(cls, s) -> "MembreGroupeOut":
        declaree = s.categorie_declaree or s.categorie
        return cls(
            id=s.id, reference=s.reference, principal=s.principal_id is None, auteur=person(s.auteur),
            cree_le=s.cree_le, signale_le=s.signale_le, categorie=declaree,
            categorie_libelle=CATEGORIES.get(declaree, declaree), description=s.description, adresse=s.adresse,
            latitude=s.latitude, longitude=s.longitude, nombre_personnes=s.nombre_personnes,
            a_photo=bool(s.photo_fichier), nature_rejet=s.nature_rejet,
        )


class DetailGroupeOut(BaseModel):
    principal_id: int
    principal_reference: str
    total: int
    signalements: list[MembreGroupeOut]


class AlerteModuleOut(SignalementOut):
    """Vue du module : les modules alertés et les interventions déjà lancées sur le signalement."""

    modules_alertes: list[int]
    interventions: list[InterventionResume]
    # Suite 7, tâche 49 : historique du type (corrections par la Protection civile), du plus ancien au plus récent.
    corrections_type: list[CorrectionTypeOut] = []
    # Regroupement : carte qui porte ce signalement (vide : c'est lui), nombres de la carte.
    principal_id: int | None = None
    principal_reference: str | None = None
    groupe: GroupeOut = Field(default_factory=GroupeOut)

    @classmethod
    def of(cls, s, groupe=None) -> "AlerteModuleOut":
        interventions = getattr(s, "interventions", None) or []
        return cls(
            **cls.fields_of(s),
            principal_id=getattr(s, "principal_id", None),
            principal_reference=f"SIG-{s.principal_id:05d}" if getattr(s, "principal_id", None) else None,
            groupe=GroupeOut.of(groupe) if groupe is not None else GroupeOut(personnes_max=s.nombre_personnes),
            modules_alertes=sorted({r.module.numero for r in s.routages}),
            corrections_type=[CorrectionTypeOut.of(c) for c in getattr(s, "corrections_type", None) or []],
            interventions=[
                InterventionResume(
                    id=i.id,
                    reference=i.reference,
                    module_id=i.module_id,
                    module_numero=i.module.numero,
                    module_nom=i.module.nom,
                    responsable=i.responsable.nom_complet,
                    etat=i.etat,
                )
                for i in interventions
            ],
        )


class SuggestionIn(BaseModel):
    description: str = Field(min_length=5, max_length=2000)
    degats: list[str] = Field(default_factory=list)
    nombre_personnes: int = Field(default=0, ge=0)


class SuggestionOut(BaseModel):
    categorie: str
    gravite: int = Field(ge=1, le=4)
    confiance: float = Field(ge=0.0, le=1.0)
    explication: str


class ActionsIaIn(BaseModel):
    """Qualification affichée au PCO ; à défaut, celle enregistrée sur le signalement."""

    categorie: str | None = Field(default=None, max_length=32)
    gravite: int | None = Field(default=None, ge=1, le=4)


class MesureIaOut(BaseModel):
    mesure: str
    pertinence: str
    source: str | None = None


class ActionsIaOut(BaseModel):
    """Propositions consultatives : aucune valeur métier n'est modifiée."""

    mesures: list[MesureIaOut] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    abstention: bool = False

