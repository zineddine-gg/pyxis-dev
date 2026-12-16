"""Demandes reçues du serveur de l'application, et réponses imposées au modèle (relues en mode strict).

Chaque réponse du modèle est donnée à Ollama comme schéma (paramètre « format ») puis relue ici : champ en trop, valeur
hors liste ou texte trop long → réponse refusée (502), jamais devinée.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Cas = Literal["evacuation", "premiere_heure", "oublis", "et_si", "point_situation", "plan_orsec", "apres_levee"]
Langue = Literal["fr", "ar"]
Urgence = Literal["immediate", "dans_l_heure", "a_planifier"]
Confiance = Literal["forte", "moyenne", "faible"]

RAISON_MAX = 300
VERIFIER_MAX = 200
CONSEILS_MAX = 8
OPTIONS_MAX = 3


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# ------------------------------------------------------------------------------------------ demandes (serveur → IA)
class ActionAutorisee(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(max_length=40)
    libelle: str = Field(max_length=120)
    qui: list[str] = Field(max_length=6)
    module: Literal["obligatoire", "interdit", "libre"] = "libre"


class DemandeConseil(BaseModel):
    """Ce que le serveur de l'application remet : rien d'autre ne part au modèle."""

    model_config = ConfigDict(extra="forbid")

    cas: Cas
    langue: Langue = "fr"
    exercice: bool = False
    dossier: str = Field(max_length=20_000)
    faits: list[str] = Field(max_length=400)
    modules: list[int] = Field(default_factory=list, max_length=13)
    actions: list[ActionAutorisee] = Field(max_length=40)
    articles: list[str] = Field(default_factory=list, max_length=600)
    nombres: list[int] = Field(default_factory=list, max_length=2000)
    hypothese: str | None = Field(default=None, max_length=300)
    relecture: bool | None = None  # pour l'évaluation (tâche 45) ; sinon le réglage CONSEIL_RELECTURE


class DemandeAnomalies(BaseModel):
    model_config = ConfigDict(extra="forbid")

    langue: Langue = "fr"
    exercice: bool = False
    dossier: str = Field(max_length=20_000)
    faits: list[str] = Field(max_length=400)
    anomalies: list[dict] = Field(max_length=100)


class DemandeApresExercice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    langue: Langue = "fr"
    dossier: str = Field(max_length=20_000)
    faits: list[str] = Field(max_length=400)
    articles: list[str] = Field(default_factory=list, max_length=600)
    nombres: list[int] = Field(default_factory=list, max_length=2000)


# ------------------------------------------------------------------------------------------ réponses du modèle
class Conseil(_Strict):
    action: str = Field(max_length=40)
    module: int | None = Field(default=None, ge=1, le=13)
    qui: str = Field(max_length=20)
    urgence: Urgence
    raison: str = Field(min_length=1, max_length=RAISON_MAX)
    faits: list[str] = Field(min_length=1, max_length=6)
    texte_officiel: str | None = Field(default=None, max_length=40)
    a_verifier: str = Field(default="", max_length=VERIFIER_MAX)
    confiance: Confiance


class ReponseModeleConseils(_Strict):
    """Étapes 1 et 2 dans un seul appel : d'abord lire (les faits qui comptent), puis proposer."""

    lecture: list[str] = Field(max_length=12)
    conseils: list[Conseil] = Field(max_length=CONSEILS_MAX)
    manque: list[str] = Field(default_factory=list, max_length=5)


class OptionEtSi(_Strict):
    titre: str = Field(min_length=1, max_length=80)
    hypothese: str = Field(min_length=1, max_length=200)
    conseils: list[Conseil] = Field(max_length=4)


class ReponseModeleEtSi(_Strict):
    lecture: list[str] = Field(max_length=12)
    options: list[OptionEtSi] = Field(max_length=OPTIONS_MAX)
    manque: list[str] = Field(default_factory=list, max_length=5)


class Verdict(_Strict):
    numero: int = Field(ge=1, le=CONSEILS_MAX * OPTIONS_MAX)
    garder: bool
    motif: Literal["ok", "fait_ne_dit_pas_ca", "hors_role", "doublon", "deja_fait", "chiffre_invente", "trop_vague"]


class ReponseModeleRelecture(_Strict):
    """Étape 3 : le modèle relit ses conseils contre le dossier et dit lesquels garder."""

    verdicts: list[Verdict] = Field(max_length=CONSEILS_MAX * OPTIONS_MAX)


class Classement(_Strict):
    cle: str = Field(max_length=80)
    rang: int = Field(ge=1, le=99)
    groupe: str = Field(default="", max_length=40)
    explication: str = Field(max_length=400)
    a_verifier: str = Field(default="", max_length=400)
    faits: list[str] = Field(max_length=6)


class Supposee(_Strict):
    texte: str = Field(min_length=1, max_length=400)
    faits: list[str] = Field(max_length=6)
    a_verifier: str = Field(default="", max_length=400)


class ReponseModeleAnomalies(_Strict):
    classement: list[Classement] = Field(max_length=100)
    supposees: list[Supposee] = Field(max_length=5)


class Constat(_Strict):
    type: Literal["point_fort", "a_ameliorer"]
    texte: str = Field(min_length=1, max_length=RAISON_MAX)
    faits: list[str] = Field(min_length=1, max_length=6)
    texte_officiel: str | None = Field(default=None, max_length=40)


class ReponseModeleApresExercice(_Strict):
    constats: list[Constat] = Field(max_length=CONSEILS_MAX)
    manque: list[str] = Field(default_factory=list, max_length=5)


def schema_pour_ollama(modele: type[BaseModel]) -> dict:
    return modele.model_json_schema()


# ------------------------------------------------------------------------------------------ réponses de la route
class Etape(BaseModel):
    nom: str
    duree_ms: int


class ReponseConseils(BaseModel):
    conseils: list[dict] = Field(default_factory=list)
    options: list[dict] = Field(default_factory=list)
    manque: list[str] = Field(default_factory=list)
    retires: dict[str, int] = Field(default_factory=dict)
    etapes: list[Etape] = Field(default_factory=list)
    modele: str
    duree_ms: int
