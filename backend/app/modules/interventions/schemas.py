from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.signalements.referentiels import CATEGORIES, GRAVITES

EtatAffectation = Literal["affecte", "en_route", "sur_place", "termine"]
NiveauAlerte = Literal["hors_controle", "tres_grave"]


class InterventionIn(BaseModel):
    signalement_id: int
    agents: list[int] = Field(default_factory=list)


class AgentsIn(BaseModel):
    agents: list[int] = Field(min_length=1)


class AvisMissionIn(BaseModel):
    mission_id: int
    utile: bool


class ClotureIn(BaseModel):
    """Retour d'expérience facultatif de la Protection civile sur les missions de ses renforts (OC-11)."""

    avis: list[AvisMissionIn] = Field(default_factory=list)
    commentaire: str | None = Field(default=None, max_length=2000)


class MotifIn(BaseModel):
    motif: str = Field(default="", max_length=1000)


class EnvoiAgent(BaseModel):
    """Joint par le téléphone à chaque action (hors ligne, BF22) : identifiant unique et heure réelle."""

    action_id: str | None = Field(default=None, min_length=36, max_length=36)
    # Heure de l'action et heure de l'envoi selon le téléphone (action faite hors ligne seulement).
    fait_le: datetime | None = None
    envoye_le: datetime | None = None

    def envoi(self):
        from app.modules.hors_ligne.service import Envoi

        return Envoi(action_id=self.action_id, fait_le=self.fait_le, envoye_le=self.envoye_le)


class AffectationUpdate(EnvoiAgent):
    etat: EtatAffectation | None = None
    compte_rendu: str | None = Field(default=None, max_length=2000)


class AlerteTerrainIn(EnvoiAgent):
    niveau: NiveauAlerte
    message: str = Field(default="", max_length=1000)


class SignalementResume(BaseModel):
    id: int
    reference: str
    categorie_libelle: str
    type_code: str | None
    description: str
    commune_id: int | None
    commune: str
    adresse: str | None
    latitude: float | None
    longitude: float | None
    nombre_personnes: int
    gravite: int | None
    gravite_libelle: str | None
    statut: str
    # Lot 1 (18/12) : signalement d'exercice (bandeau « EXERCICE », IA d'aide cachée) et son exercice du programme.
    exercice: bool = False
    exercice_id: int | None = None

    @classmethod
    def of(cls, s) -> "SignalementResume":
        return cls(
            id=s.id,
            reference=s.reference,
            categorie_libelle=CATEGORIES.get(s.categorie, s.categorie),
            type_code=s.type_code,
            description=s.description,
            commune_id=s.commune_id,
            commune=s.commune,
            adresse=s.adresse,
            latitude=s.latitude,
            longitude=s.longitude,
            nombre_personnes=s.nombre_personnes,
            gravite=s.gravite,
            gravite_libelle=GRAVITES.get(s.gravite) if s.gravite else None,
            statut=s.statut,
            exercice=bool(s.exercice),
            exercice_id=s.exercice_id,
        )


class ModuleRef(BaseModel):
    id: int
    numero: int
    nom: str

    @classmethod
    def of(cls, m) -> "ModuleRef":
        return cls(id=m.id, numero=m.numero, nom=m.nom)


class AgentRef(BaseModel):
    id: int
    nom_complet: str
    telephone: str | None


class AlerteTerrainOut(BaseModel):
    niveau: NiveauAlerte
    message: str
    le: datetime

    @classmethod
    def of(cls, a) -> "AlerteTerrainOut | None":
        if not a.alerte_niveau:
            return None
        return cls(niveau=a.alerte_niveau, message=a.alerte_message or "", le=a.alerte_le)


class AffectationOut(BaseModel):
    id: int
    agent: AgentRef
    etat: str
    compte_rendu: str | None
    alerte: AlerteTerrainOut | None
    affecte_le: datetime
    etat_le: datetime | None = None
    maj_le: datetime

    @classmethod
    def of(cls, a) -> "AffectationOut":
        return cls(
            id=a.id,
            agent=AgentRef(id=a.agent.id, nom_complet=a.agent.nom_complet, telephone=a.agent.telephone),
            etat=a.etat,
            compte_rendu=a.compte_rendu,
            alerte=AlerteTerrainOut.of(a),
            affecte_le=a.affecte_le,
            etat_le=a.etat_le,
            maj_le=a.maj_le,
        )


class MissionOut(BaseModel):
    id: int
    texte: str
    origine: str
    reference: str | None
    modifiee: bool
    etat: str
    etat_le: datetime | None
    agent: str | None
    utile: bool | None

    @classmethod
    def of(cls, m) -> "MissionOut":
        from app.modules.renforts.referentiel import par_code

        proposee = par_code(m.code) if m.code else None
        return cls(
            id=m.id, texte=m.texte, origine=m.origine, reference=proposee.reference if proposee else None,
            modifiee=m.modifiee, etat=m.etat, etat_le=m.etat_le,
            agent=m.agent.nom_complet if m.agent else None, utile=m.utile,
        )


class LigneMoyenOut(BaseModel):
    """L4 : moyen de l'inventaire demandé et envoyé (désignation recopiée)."""

    moyen_id: int | None
    libelle: str
    type: str
    quantite_demandee: int | None
    quantite_envoyee: int | None

    @classmethod
    def of(cls, ligne) -> "LigneMoyenOut":
        return cls(moyen_id=ligne.moyen_id, libelle=ligne.libelle, type=ligne.type,
                   quantite_demandee=ligne.quantite_demandee, quantite_envoyee=ligne.quantite_envoyee)


class RenfortOut(BaseModel):
    """Une demande de renfort : missions, urgence, périmètre, rendez-vous et réponse du module."""

    id: int
    intervention_id: int
    module: ModuleRef
    etat: str
    cree_le: datetime
    urgence: str
    message: str | None
    perimetre_rayon_m: int | None
    rdv_lat: float | None
    rdv_lng: float | None
    rdv_texte: str | None
    motif_refus: str | None
    repondu_le: datetime | None
    repondu_par: AgentRef | None
    demandeur: AgentRef
    missions: list[MissionOut]
    # OC-13 C3 (D39) : relances parvenues au PCO demandé, dernière relance, renfort signalé sans réponse aux PCF.
    relances: int = 0
    derniere_relance_le: datetime | None = None
    remontee_le: datetime | None = None
    # L1 : validation par le PCF du module demandeur (pcf | implicite | sans_pcf), refus motivé (code et texte),
    # transmission au module demandé, relances du PCF tant qu'il n'a pas validé.
    validation: str | None = None
    valide_par: AgentRef | None = None
    valide_le: datetime | None = None
    rejet_code: str | None = None
    motif_rejet: str | None = None
    transmise_le: datetime | None = None
    relances_pcf: int = 0
    # L4 : « pcf » = décidé par le PCF du module demandé (vide : son PCO répond, circuit de l'OC-11) ; refus motivé du
    # PCF (code) ; moyens envoyés avec les agents.
    circuit: str | None = None
    refus_code: str | None = None
    moyens_envoyes: list[LigneMoyenOut] = Field(default_factory=list)

    @classmethod
    def champs(cls, a) -> dict:
        personne = lambda u: AgentRef(id=u.id, nom_complet=u.nom_complet, telephone=u.telephone) if u else None  # noqa: E731
        return dict(
            id=a.id, intervention_id=a.intervention_id, module=ModuleRef.of(a.module_sollicite), etat=a.etat,
            cree_le=a.cree_le, urgence=a.urgence or "des_que_possible", message=a.message,
            perimetre_rayon_m=a.perimetre_rayon_m, rdv_lat=a.rdv_lat, rdv_lng=a.rdv_lng, rdv_texte=a.rdv_texte,
            motif_refus=a.motif_refus, repondu_le=a.repondu_le, repondu_par=personne(a.repondu_par),
            demandeur=personne(a.demandeur), missions=[MissionOut.of(m) for m in a.missions],
            relances=a.relances or 0, derniere_relance_le=a.derniere_relance_le, remontee_le=a.remontee_le,
            validation=a.validation, valide_par=personne(a.valide_par), valide_le=a.valide_le,
            rejet_code=a.rejet_code, motif_rejet=a.motif_rejet, transmise_le=a.transmise_le,
            relances_pcf=a.relances_pcf or 0, circuit=a.circuit, refus_code=a.refus_code,
            moyens_envoyes=[LigneMoyenOut.of(m) for m in getattr(a, "moyens_envoyes", None) or []],
        )

    @classmethod
    def of(cls, a) -> "RenfortOut":
        return cls(**cls.champs(a))


class RenfortRecuOut(RenfortOut):
    """Vue du module demandé : en plus, le signalement et l'intervention qu'il a lancée pour répondre."""

    signalement: SignalementResume
    demande_reference: str
    intervention_renfort_id: int | None

    @classmethod
    def of(cls, a) -> "RenfortRecuOut":
        return cls(
            **cls.champs(a), signalement=SignalementResume.of(a.intervention.signalement),
            demande_reference=a.intervention.reference, intervention_renfort_id=a.intervention_renfort_id,
        )


class DemandeInterneOut(BaseModel):
    """L4 : demande d'agents et de moyens du PCO à son PCF."""

    id: int
    reference: str
    intervention_id: int
    module: ModuleRef
    etat: str
    cree_le: datetime
    urgence: str
    nb_agents: int
    motif_code: str
    motif: str
    demandeur: AgentRef
    lignes: list[LigneMoyenOut]
    traite_par: AgentRef | None
    traite_le: datetime | None
    agents_envoyes: list[AgentRef]
    refus_code: str | None
    motif_refus: str | None
    relances: int

    @classmethod
    def of(cls, d) -> "DemandeInterneOut":
        personne = lambda u: AgentRef(id=u.id, nom_complet=u.nom_complet, telephone=u.telephone) if u else None  # noqa: E731
        par_id = {a.agent_id: a.agent for a in d.intervention.affectations}
        envoyes = [par_id[i] for i in d.agents_envoyes or [] if i in par_id]
        return cls(
            id=d.id, reference=d.reference, intervention_id=d.intervention_id, module=ModuleRef.of(d.module), etat=d.etat,
            cree_le=d.cree_le, urgence=d.urgence, nb_agents=d.nb_agents, motif_code=d.motif_code, motif=d.motif,
            demandeur=personne(d.demandeur), lignes=[LigneMoyenOut.of(ligne) for ligne in d.lignes],
            traite_par=personne(d.traite_par), traite_le=d.traite_le, agents_envoyes=[personne(u) for u in envoyes],
            refus_code=d.refus_code, motif_refus=d.motif_refus, relances=d.relances or 0,
        )


class DemandeInterneRecueOut(DemandeInterneOut):
    """Vue du PCF : en plus, le signalement et l'intervention."""

    signalement: SignalementResume
    intervention_reference: str
    responsable: AgentRef

    @classmethod
    def of(cls, d) -> "DemandeInterneRecueOut":
        base = DemandeInterneOut.of(d).model_dump()
        r = d.intervention.responsable
        return cls(
            **base, signalement=SignalementResume.of(d.intervention.signalement),
            intervention_reference=d.intervention.reference,
            responsable=AgentRef(id=r.id, nom_complet=r.nom_complet, telephone=r.telephone),
        )


class DemandeResume(BaseModel):
    """Dernière demande de déclenchement liée à l'intervention (envoyée par le PCF au président de l'APC)."""

    id: int
    reference: str
    etat: str
    territoire: str
    auteur: str | None


class TerritoireNom(BaseModel):
    nom: str


class PlanCouvrantOut(BaseModel):
    """Plan ORSEC déjà déclenché pour ce type de catastrophe sur la commune de l'intervention."""

    id: int
    libelle: str
    niveau: str
    territoire: TerritoireNom


class InterventionOut(BaseModel):
    id: int
    reference: str
    etat: str
    debut: datetime
    fin: datetime | None
    motif_hors_controle: str | None
    pcf_saisi_le: datetime | None
    demande: DemandeResume | None
    # Rempli par le détail seulement : le plan communal, ou celui de la wilaya s'il est déjà déclenché.
    plan_couvrant: PlanCouvrantOut | None = None
    escalade_le: datetime | None = None
    module: ModuleRef
    responsable: AgentRef
    signalement: SignalementResume
    affectations: list[AffectationOut]
    # Renforts demandés par cette intervention (Protection civile), et demandes auxquelles elle répond.
    appuis: list[RenfortOut]
    renforts_recus: list[RenfortOut]
    retour_commentaire: str | None
    # L4 : demandes d'agents et de moyens du PCO à son PCF.
    demandes_internes: list[DemandeInterneOut] = Field(default_factory=list)

    @classmethod
    def of(cls, i) -> "InterventionOut":
        d = i.demandes[-1] if i.demandes else None
        return cls(
            id=i.id,
            reference=i.reference,
            etat=i.etat,
            debut=i.debut,
            fin=i.fin,
            motif_hors_controle=i.motif_hors_controle,
            pcf_saisi_le=i.pcf_saisi_le,
            escalade_le=i.escalade_le,
            demande=DemandeResume(
                id=d.id, reference=d.reference, etat=d.etat, territoire=d.territoire.nom,
                auteur=d.auteur.nom_complet if d.auteur else None,
            ) if d else None,
            module=ModuleRef.of(i.module),
            responsable=AgentRef(id=i.responsable.id, nom_complet=i.responsable.nom_complet, telephone=i.responsable.telephone),
            signalement=SignalementResume.of(i.signalement),
            affectations=[AffectationOut.of(a) for a in i.affectations],
            appuis=[RenfortOut.of(a) for a in i.appuis],
            renforts_recus=[RenfortOut.of(a) for a in i.renforts_recus],
            retour_commentaire=i.retour_commentaire,
            demandes_internes=[DemandeInterneOut.of(d) for d in getattr(i, "demandes_internes", None) or []],
        )


class TacheOut(BaseModel):
    """Une tâche de l'agent : son affectation, avec l'intervention et le lieu."""

    id: int
    etat: str
    compte_rendu: str | None
    alerte: AlerteTerrainOut | None
    affecte_le: datetime
    etat_le: datetime | None = None
    intervention_id: int
    intervention_reference: str
    intervention_etat: str
    module: ModuleRef
    responsable: AgentRef
    signalement: SignalementResume
    # Missions demandées par la Protection civile, à cocher (OC-11).
    renforts: list[RenfortOut]

    @classmethod
    def of(cls, a) -> "TacheOut":
        i = a.intervention
        return cls(
            id=a.id,
            etat=a.etat,
            compte_rendu=a.compte_rendu,
            alerte=AlerteTerrainOut.of(a),
            affecte_le=a.affecte_le,
            etat_le=a.etat_le,
            intervention_id=i.id,
            intervention_reference=i.reference,
            intervention_etat=i.etat,
            module=ModuleRef.of(i.module),
            responsable=AgentRef(id=i.responsable.id, nom_complet=i.responsable.nom_complet, telephone=i.responsable.telephone),
            signalement=SignalementResume.of(i.signalement),
            renforts=[RenfortOut.of(r) for r in i.renforts_recus],
        )


class AgentModuleOut(BaseModel):
    id: int
    nom_complet: str
    telephone: str | None
    commune: str | None
    disponible: bool
    taches_en_cours: int
    # Relecture des lots 0-1 : missions RÉELLES seulement (une tâche d'exercice ne rend pas l'agent occupé pour le réel).
    taches_reelles: int = 0
