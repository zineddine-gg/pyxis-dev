from pydantic import BaseModel, Field

from app.modules.organismes.autorites import autorite


class OrganismeIn(BaseModel):
    nom: str = Field(min_length=2, max_length=120)
    sigle: str = Field(min_length=1, max_length=20)
    module_id: int
    territoire_id: int | None = None


class OrganismeUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=2, max_length=120)
    sigle: str | None = Field(default=None, min_length=1, max_length=20)
    module_id: int | None = None
    territoire_id: int | None = None
    actif: bool | None = None


class OrganismeOut(BaseModel):
    id: int
    nom: str
    sigle: str
    module: str
    module_id: int | None
    module_numero: int | None
    territoire_id: int | None
    territoire_nom: str | None
    actif: bool

    @classmethod
    def of(cls, o) -> "OrganismeOut":
        return cls(
            id=o.id,
            nom=o.nom,
            sigle=o.sigle,
            module=o.module_ref.nom if o.module_ref else o.module,
            module_id=o.module_id,
            module_numero=o.module_ref.numero if o.module_ref else None,
            territoire_id=o.territoire_id,
            territoire_nom=o.territoire.nom if o.territoire else None,
            actif=o.actif,
        )


class ModuleOut(BaseModel):
    id: int
    numero: int
    nom: str
    nom_arabe: str
    organismes: list[str]
    # Autorité qui dirige le module (le PCF), selon le niveau du territoire : texte du document du cours.
    autorite_wilaya: str = ""
    autorite_commune: str = ""

    @classmethod
    def of(cls, m) -> "ModuleOut":
        return cls(
            id=m.id,
            numero=m.numero,
            nom=m.nom,
            nom_arabe=m.nom_arabe,
            organismes=[o.nom for o in sorted(m.organismes, key=lambda o: o.nom) if o.actif],
            autorite_wilaya=autorite(m.numero, "wilaya")["detail"],
            autorite_commune=autorite(m.numero, "commune")["detail"],
        )


class ModuleUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=2, max_length=160)
    nom_arabe: str | None = Field(default=None, max_length=160)


class EvenementOut(BaseModel):
    code: str
    libelle: str


class TypeOut(BaseModel):
    code: str
    libelle: str
    consignes: str
    evenements: list[EvenementOut]


class TypeUpdate(BaseModel):
    libelle: str | None = Field(default=None, min_length=2, max_length=120)
    consignes: str | None = Field(default=None, max_length=4000)


class ModuleParTypeOut(BaseModel):
    """Une ligne de la table « type de catastrophe → module », pour la fiche 02 du plan (consultation)."""

    type_code: str
    etape: str
    module_numero: int

    @classmethod
    def of(cls, row) -> "ModuleParTypeOut":
        return cls(type_code=row.type_code, etape=row.etape, module_numero=row.module.numero)


class ReferentielOut(BaseModel):
    """Ce dont les formulaires ont besoin : modules, catégories et types d'événements proposés."""

    modules: list[ModuleOut]
    types: list[TypeOut]
    # Fiche 02 : quels modules sont engagés, pour chaque catégorie et chaque phase.
    modules_par_type: list[ModuleParTypeOut] = Field(default_factory=list)
    # D9 : indicatifs acceptés pour le numéro fixe des comptes créés sans rôle (réglage TELEPHONE_FIXE_INDICATIFS),
    # pour que le formulaire de l'administrateur fasse le même contrôle que le serveur.
    indicatifs_fixe: list[str] = Field(default_factory=list)
