"""Objets Python pour les réponses API KPI."""

from typing import List

from pydantic import BaseModel, Field


class KpiGraviteInfo(BaseModel):
    """Informations sur un niveau de gravité."""

    gravite: int | None = Field(description="Niveau de gravité (1=Faible, 2=Modérée, 3=Grave, 4=Critique, null=Non qualifié)")
    libelle: str = Field(description="Libellé : Faible / Modérée / Grave / Critique / Non qualifié")
    total: int = Field(description="Nombre de signalements")
    pourcentage: float = Field(description="Pourcentage sur le total")


class KpiSerieSignalements(BaseModel):
    """Série temporelle des signalements."""

    periode: str = Field(description="Période formatée (ex. '2026-12-01')")
    total: int = Field(description="Nombre de signalements")


class KpiSerieDecisions(BaseModel):
    """Série temporelle des décisions."""

    periode: str = Field(description="Période formatée")
    confirmes: int = Field(description="Signalements confirmés")
    rejetees: int = Field(description="Signalements rejetés")


class KpiSerieGravite(BaseModel):
    """Série temporelle par niveau de gravité."""

    periode: str = Field(description="Période formatée")
    g1: int = Field(default=0, description="Signalements de gravité 1 (faible)")
    g2: int = Field(default=0, description="Signalements de gravité 2 (modérée)")
    g3: int = Field(default=0, description="Signalements de gravité 3 (grave)")
    g4: int = Field(default=0, description="Signalements de gravité 4 (critique)")
    non_qualifie: int = Field(default=0, description="Signalements sans gravité renseignée")


class KpiSerieTempsReponse(BaseModel):
    """Série temporelle du temps de réponse."""

    periode: str = Field(description="Période formatée")
    moyenne_minutes: float = Field(description="Moyenne en minutes")
    nombre: int = Field(description="Nombre de signaux pris en charge")


class KpiSerieMobilisation(BaseModel):
    """Série temporelle de la mobilisation."""

    periode: str = Field(description="Période formatée")
    modules_mobilises: int = Field(description="Nombre de modules")


class KpiRepartitionGravite(BaseModel):
    """Répartition globale des gravités."""

    gravite: int | None = Field(description="Niveau de gravité")
    libelle: str = Field(description="Libellé de la gravité")
    total: int = Field(description="Nombre total")
    pourcentage: float = Field(description="Pourcentage")


class KpiModuleInfo(BaseModel):
    """Informations sur un module mobilisé."""

    module_id: int = Field(description="Identifiant du module")
    module_nom: str = Field(description="Nom du module")
    signalements: int = Field(description="Nombre de signalements")
    interventions: int = Field(description="Nombre d'interventions")


class KpiResume(BaseModel):
    """Résumé global de la période."""

    signalements_total: int = Field(description="Total des signalements")
    signalements_crees: int = Field(description="Signalements créés")
    signalements_confirmes: int = Field(description="Signalements confirmés")
    signalements_rejetes: int = Field(description="Signalements rejetés")
    signalements_non_verifies: int = Field(description="Signalements non vérifiés")
    interventions_actives: int = Field(description="Interventions actives")
    modules_mobilises: int = Field(description="Modules mobilisés")
    temps_reponse_moyen_minutes: float = Field(description="Moyenne en minutes")
    taux_prise_charge: float = Field(description="Taux de prise en charge (%)")


class KpiMoyenType(BaseModel):
    """Disponibilité des moyens pour un type (véhicule, engin, matériel…)."""

    type: str = Field(description="Code du type de moyen")
    libelle: str = Field(description="Libellé du type de moyen")
    total: int = Field(description="Nombre total d'unités")
    disponibles: int = Field(description="Unités disponibles")
    engages: int = Field(description="Unités engagées")
    indisponibles: int = Field(description="Unités indisponibles")
    taux_disponibilite: float = Field(description="Taux de disponibilité (%)")


class KpiMoyenModule(BaseModel):
    """Disponibilité des moyens portés par un module."""

    module_id: int = Field(description="Identifiant du module (0 = sans module)")
    module_numero: int = Field(description="Numéro du module (0 = sans module)")
    module_nom: str = Field(description="Nom du module")
    total: int = Field(description="Nombre total d'unités")
    disponibles: int = Field(description="Unités disponibles")
    engages: int = Field(description="Unités engagées")
    indisponibles: int = Field(description="Unités indisponibles")
    taux_disponibilite: float = Field(description="Taux de disponibilité (%)")


class KpiMoyens(BaseModel):
    """Instantané de la disponibilité des moyens de secours."""

    total: int = Field(description="Nombre total d'unités")
    disponibles: int = Field(description="Unités disponibles")
    engages: int = Field(description="Unités engagées")
    indisponibles: int = Field(description="Unités indisponibles")
    taux_disponibilite: float = Field(description="Taux global de disponibilité (%)")
    par_type: List[KpiMoyenType] = Field(description="Détail par type de moyen")
    par_module: List[KpiMoyenModule] = Field(description="Détail par module")


class KpiCrise(BaseModel):
    """Suite, tâche 10 : plans déclenchés dans le périmètre du compte, au moment de la lecture. L'écran se rafraîchit
    de lui-même tant qu'il y en a un (réel ou exercice, comptés à part, jamais mélangés)."""

    plans_actifs: int = Field(default=0, description="Plans réels déclenchés dans le périmètre du compte")
    exercices_actifs: int = Field(default=0, description="Exercices déclenchés dans le périmètre du compte")
    rafraichissement_secondes: int = Field(description="Intervalle de rafraîchissement de l'écran pendant une crise")


class KpiTableauDeBordOut(BaseModel):
    """Réponse complète du tableau de bord KPI."""

    periode: dict = Field(description="Période demandée")
    filtres: dict = Field(description="Filtres appliqués (commune, type, événement, type de moyen)")
    resume: KpiResume = Field(description="Résumé global")
    series: dict = Field(description=" Séries temporelles")
    repartition_gravite: List[KpiRepartitionGravite] = Field(description="Répartition par gravité")
    modules: List[KpiModuleInfo] = Field(description="Modules mobilisés")
    moyens: KpiMoyens = Field(description="Disponibilité des moyens de secours")
    crise: KpiCrise = Field(description="Plans en cours : l'écran se rafraîchit pendant une crise")
    lu_le: str = Field(description="Heure de calcul des indicateurs (UTC, ISO 8601)")