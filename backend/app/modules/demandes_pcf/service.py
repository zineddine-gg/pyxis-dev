"""L4 (EQ02-453, tâche A) : ressources du PCF (agents par leur nom, inventaire) et demandes internes du PCO à son PCF.

Voir models.py pour la décision de l'utilisateur. Droits (contrôlés ici, 403 / 404 / 409) :
- demander : le PCO de l'intervention (`InterventionService._exiger_pco`), intervention en cours, module engagé sur le
  terrain (L1) ; une seule demande en attente par intervention ; il faut un PCF joignable ;
- envoyer ou refuser : le PCF du module de l'intervention, de la commune de l'incident (sinon de la wilaya), comme
  pour la validation des renforts (`RelanceRenfortService.pcf_du_module`) ; les agents sont choisis par leur nom parmi
  ceux de son module sur son territoire, disponibles et sans autre mission (un agent = une mission à la fois) ;
- lire : le PCO et le PCF de l'intervention (route de l'intervention), et ce PCF dans sa liste « à traiter ».
Chaque étape est journalisée sur l'intervention (main courante du plan, rapport).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.demandes_pcf.models import (
    A_TRAITER,
    ANNULEE,
    MOTIFS_DEMANDE_INTERNE,
    MOTIFS_REFUS_PCF,
    NB_AGENTS_MAX,
    REFUSEE,
    SERVIE,
    DemandeInterne,
    LigneMoyenPcf,
)
from app.modules.interventions.models import Intervention
from app.modules.journal.service import journaliser
from app.modules.moyens.models import Moyen
from app.modules.moyens.repository import MoyenRepository
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.engagement import texte_motif
from app.modules.risques.occupation import MESSAGE_OCCUPE, agents_occupes, occupations
from app.modules.territoires.models import Territoire
from app.modules.territoires.scope import territoires_couverts

MOYENS_MAX = 50


def _now() -> datetime:
    return datetime.now(UTC)


def pcf_du_module(db: Session, module_id: int, commune: Territoire | None) -> list[User]:
    """PCF (directeur) du module dans la commune, sinon dans sa wilaya (comptes joignables)."""
    from app.modules.renforts.relance import RelanceRenfortService

    return RelanceRenfortService(db).pcf_du_module(module_id, commune)


def resume_moyens(lignes: list[LigneMoyenPcf], envoyes: bool) -> str:
    parts = []
    for ligne in lignes:
        quantite = ligne.quantite_envoyee if envoyes else ligne.quantite_demandee
        if quantite:
            parts.append(f"{quantite} × {ligne.libelle}")
    return ", ".join(parts)


def _prendre(db: Session, demande: DemandeInterne, **valeurs) -> None:
    """Suite 2 (relecture L4) : réponse du PCF prise par une mise à jour conditionnelle (la demande doit être encore
    « à traiter ») ; sinon 409. Sans elle, deux PCF qui répondaient en même temps (ou une réponse pendant la clôture de
    l'intervention) envoyaient les agents deux fois ou servaient une demande déjà refusée."""
    resultat = db.execute(
        update(DemandeInterne).where(DemandeInterne.id == demande.id, DemandeInterne.etat == A_TRAITER)
        .values(**valeurs).execution_options(synchronize_session=False)
    )
    if resultat.rowcount != 1:
        db.expire(demande)
        raise ConflictError("Cette demande vient de recevoir une réponse ou d'être annulée : rechargez la page.")
    for cle, valeur in valeurs.items():
        set_committed_value(demande, cle, valeur)


class RessourcesPcf:
    """Agents et inventaire du module d'un PCF, sur son territoire (sa commune, ou les communes de sa wilaya)."""

    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    def territoires(self, pcf: User) -> set[int]:
        return territoires_couverts(self.db, pcf)

    def agents(self, pcf: User) -> list[tuple[User, bool, bool]]:
        """(agent, occupé, occupé pour le réel) : agents actifs du module sur le territoire du PCF ; occupé = déjà en
        mission ; occupé pour le réel = déjà sur une mission réelle (une tâche d'exercice ne compte pas)."""
        if pcf.module_id is None:
            return []
        agents = self.users.active({RoleCode.AGENT_MODULE}, {pcf.module_id}, self.territoires(pcf))
        toutes, reelles = occupations(self.db, {a.id for a in agents})
        return [(a, a.id in toutes, a.id in reelles) for a in agents]

    def moyens(self, module_id: int, territoire_ids: set[int]) -> list[Moyen]:
        return MoyenRepository(self.db).list(territoire_ids, module_id)

    def choisir_agents(
        self, pcf: User, agent_ids: list[int], deja: set[int] | None = None, exercice: bool = True,
    ) -> list[User]:
        """Agents choisis par leur nom : du module et du territoire du PCF, disponibles, sans autre mission ouverte
        (zone ou intervention : un agent n'a qu'une mission à la fois). `deja` : agents déjà sur l'intervention."""
        deja = deja or set()
        ids = [i for i in dict.fromkeys(agent_ids) if i not in deja]
        territoires = self.territoires(pcf)
        occupes = agents_occupes(self.db, set(ids), pour_exercice=exercice)
        out = []
        for agent_id in ids:
            agent = self.users.get(agent_id)
            if (
                agent is None or not agent.actif or agent.role_code != RoleCode.AGENT_MODULE
                or agent.module_id != pcf.module_id or agent.territoire_id not in territoires
            ):
                raise BusinessRuleError("Chaque agent doit appartenir à votre module et à votre territoire.")
            if not agent.disponible:
                raise BusinessRuleError(f"{agent.nom_complet} n'est pas disponible.")
            if agent.id in occupes:
                raise ConflictError(MESSAGE_OCCUPE.format(nom=agent.nom_complet))
            out.append(agent)
        return out

    @staticmethod
    def lignes(recenses: dict[int, Moyen], demandes: list[dict], envoi: bool) -> list[LigneMoyenPcf]:
        """Moyens choisis dans l'inventaire : chacun une fois, quantité de 1 à la quantité recensée, jamais un moyen
        indisponible (mêmes règles que les moyens d'un point de situation)."""
        if len(demandes) > MOYENS_MAX:
            raise BusinessRuleError(f"{MOYENS_MAX} moyens au plus.")
        vus: set[int] = set()
        out = []
        for ligne in demandes:
            moyen = recenses.get(int(ligne["moyen_id"]))
            if moyen is None:
                raise BusinessRuleError("Un moyen choisi n'est pas recensé dans l'inventaire du module sur ce territoire.")
            if moyen.id in vus:
                raise BusinessRuleError(f"Le moyen « {moyen.designation} » est choisi deux fois.")
            vus.add(moyen.id)
            quantite = int(ligne["quantite"])
            if quantite < 1:
                raise BusinessRuleError("La quantité d'un moyen doit être d'au moins 1.")
            if quantite > (moyen.quantite or 1):
                raise BusinessRuleError(
                    f"« {moyen.designation} » : {quantite} demandé(s), mais {moyen.quantite or 1} recensé(s) seulement."
                )
            if moyen.etat == "indisponible":
                raise BusinessRuleError(f"« {moyen.designation} » est indisponible.")
            out.append(LigneMoyenPcf(
                moyen_id=moyen.id, libelle=moyen.designation[:120], type=moyen.type,
                **({"quantite_envoyee": quantite} if envoi else {"quantite_demandee": quantite}),
            ))
        return out


class DemandeInterneService:
    def __init__(self, db: Session):
        self.db = db
        self.ressources = RessourcesPcf(db)

    # ------------------------------------------------------------------ qui

    def pcf_de(self, intervention: Intervention) -> list[User]:
        return pcf_du_module(self.db, intervention.module_id, intervention.signalement.commune_ref)

    def est_pcf(self, user: User, intervention: Intervention) -> bool:
        return user.role_code == RoleCode.DIRECTEUR_MODULE and user.id in {u.id for u in self.pcf_de(intervention)}

    def _territoires_pcf(self, intervention: Intervention) -> set[int]:
        out: set[int] = set()
        for pcf in self.pcf_de(intervention):
            out |= self.ressources.territoires(pcf)
        return out

    def _intervention_du_pco(self, intervention_id: int, pco: User) -> Intervention:
        from app.modules.interventions.service import InterventionService

        service = InterventionService(self.db)
        intervention = service.get_for(intervention_id, pco)
        if pco.role_code != RoleCode.RESPONSABLE_MODULE:
            raise PermissionDeniedError("Seul le PCO de l'intervention demande des agents et des moyens à son PCF.")
        service._exiger_pco(pco, intervention)
        return intervention

    # ------------------------------------------------------------------ le PCO demande

    def options(self, intervention_id: int, pco: User) -> dict:
        """Formulaire : moyens recensés du module sur le territoire du PCF, motifs, PCF joignable."""
        intervention = self._intervention_du_pco(intervention_id, pco)
        territoires = self._territoires_pcf(intervention)
        return {
            "pcf": self.pcf_de(intervention),
            "moyens": self.ressources.moyens(intervention.module_id, territoires) if territoires else [],
            "en_attente": next((d for d in intervention.demandes_internes if d.etat == A_TRAITER), None),
        }

    def demander(self, intervention_id: int, pco: User, data: dict) -> DemandeInterne:
        from app.modules.interventions.service import InterventionService

        intervention = self._intervention_du_pco(intervention_id, pco)
        if not intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        InterventionService(self.db)._exiger_engage(pco, intervention.signalement)
        motif = texte_motif(MOTIFS_DEMANDE_INTERNE, data.get("motif_code"), data.get("precision") or "")
        nb = int(data.get("nb_agents") or 0)
        if nb < 0 or nb > NB_AGENTS_MAX:
            raise BusinessRuleError(f"Nombre d'agents : de 0 à {NB_AGENTS_MAX}.")
        if any(d.etat == A_TRAITER for d in intervention.demandes_internes):
            raise ConflictError("Votre demande précédente attend encore la réponse de votre PCF.")
        pcf = self.pcf_de(intervention)
        if not pcf:
            raise ConflictError("Aucun PCF de votre module n'est joignable : envoyez vous-même vos agents disponibles.")
        recenses = {m.id: m for m in self.ressources.moyens(intervention.module_id, self._territoires_pcf(intervention))}
        lignes = self.ressources.lignes(recenses, data.get("moyens") or [], envoi=False)
        if nb == 0 and not lignes:
            raise BusinessRuleError("Indiquez un nombre d'agents ou au moins un moyen.")
        urgence = data.get("urgence") or "des_que_possible"
        with atomic(self.db):
            demande = DemandeInterne(
                intervention_id=intervention.id, module_id=intervention.module_id, demandeur_id=pco.id, nb_agents=nb,
                urgence=urgence, motif_code=data["motif_code"], motif=motif, cree_le=_now(),
            )
            self.db.add(demande)
            self.db.flush()
            for ligne in lignes:
                ligne.demande_id = demande.id
                self.db.add(ligne)
            self.db.flush()
            self.db.refresh(demande)
            signalement = intervention.signalement
            moyens = resume_moyens(demande.lignes, envoyes=False)
            notifier(
                self.db, pcf, Evenement.DEMANDE_INTERNE,
                f"{'Demande IMMÉDIATE' if urgence == 'immediat' else 'Demande'} du PCO {pco.nom_complet} — "
                f"{intervention.reference} ({signalement.reference}, {signalement.commune}) : "
                + (f"{nb} agent(s)" if nb else "aucun agent")
                + (f", moyens : {moyens}" if moyens else "") + f". Motif : {motif}. Choisissez les agents et envoyez, "
                "ou refusez avec un motif.",
                "intervention", intervention.id,
            )
            journaliser(
                self.db, pco, "DEMANDE_INTERNE_CREEE", "intervention", intervention.id,
                demande=demande.id, module=intervention.module.numero, agents=nb, moyens=len(demande.lignes),
                motif_code=demande.motif_code, urgence=urgence, pcf=[u.id for u in pcf],
            )
        self.db.refresh(demande)
        return demande

    # ------------------------------------------------------------------ le PCF répond

    def a_traiter(self, pcf: User) -> list[DemandeInterne]:
        if pcf.role_code != RoleCode.DIRECTEUR_MODULE or pcf.module_id is None:
            return []
        rows = self.db.scalars(
            select(DemandeInterne)
            .where(DemandeInterne.etat == A_TRAITER, DemandeInterne.module_id == pcf.module_id)
            .order_by(DemandeInterne.id.desc())
        )
        return [d for d in rows if self.est_pcf(pcf, d.intervention)]

    def _a_traiter(self, demande_id: int, pcf: User) -> DemandeInterne:
        demande = self.db.get(DemandeInterne, demande_id)
        if demande is None:
            raise NotFoundError("Demande introuvable.")
        if not self.est_pcf(pcf, demande.intervention):
            if (
                pcf.role_code == RoleCode.DIRECTEUR_MODULE and pcf.module_id == demande.module_id
                and demande.intervention.signalement.commune_id in self.ressources.territoires(pcf)
            ):
                raise PermissionDeniedError("Seul le PCF du module, sur le territoire de l'incident, répond à cette demande.")
            raise NotFoundError("Demande introuvable.")
        if demande.etat != A_TRAITER:
            raise ConflictError("Cette demande a déjà reçu une réponse ou a été annulée.")
        if not demande.intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        return demande

    def envoyer(self, demande_id: int, pcf: User, agent_ids: list[int], moyens: list[dict]) -> DemandeInterne:
        from app.modules.interventions.service import InterventionService

        demande = self._a_traiter(demande_id, pcf)
        intervention = demande.intervention
        interventions = InterventionService(self.db)
        interventions._exiger_engage(intervention.responsable, intervention.signalement)
        agents = self.ressources.choisir_agents(pcf, agent_ids, {a.agent_id for a in intervention.affectations},
                                                exercice=bool(intervention.signalement.exercice))
        recenses = {m.id: m for m in self.ressources.moyens(pcf.module_id, self.ressources.territoires(pcf))}
        lignes = self.ressources.lignes(recenses, moyens, envoi=True)
        if not agents and not lignes:
            raise BusinessRuleError("Choisissez au moins un agent ou un moyen à envoyer, ou refusez avec un motif.")
        with atomic(self.db):
            _prendre(self.db, demande, etat=SERVIE, traite_par_id=pcf.id, traite_le=_now())
            interventions._affecter(intervention, agents)
            # Les lignes demandées gardent leur quantité ; un moyen envoyé reçoit la quantité envoyée (nouvelle ligne
            # si le PCF ajoute un moyen non demandé).
            par_moyen = {ligne.moyen_id: ligne for ligne in demande.lignes}
            for ligne in lignes:
                existante = par_moyen.get(ligne.moyen_id)
                if existante is not None:
                    existante.quantite_envoyee = ligne.quantite_envoyee
                else:
                    ligne.demande_id = demande.id
                    self.db.add(ligne)
            demande.agents_envoyes = [a.id for a in agents]
            self.db.flush()
            self.db.refresh(demande)
            envoyes = resume_moyens(demande.lignes, envoyes=True)
            noms = ", ".join(a.nom_complet for a in agents)
            notifier(
                self.db, self._demandeurs(demande, pcf), Evenement.DEMANDE_INTERNE_REPONSE,
                f"Votre PCF {pcf.nom_complet} envoie {len(agents)} agent(s)" + (f" ({noms})" if noms else "")
                + (f" et des moyens : {envoyes}" if envoyes else "") + f" — {intervention.reference}.",
                "intervention", intervention.id,
            )
            journaliser(
                self.db, pcf, "DEMANDE_INTERNE_SERVIE", "intervention", intervention.id,
                demande=demande.id, module=intervention.module.numero, agents=[a.id for a in agents],
                moyens=len([ligne for ligne in demande.lignes if ligne.quantite_envoyee]),
                agents_demandes=demande.nb_agents,
            )
        self.db.refresh(intervention)
        self.db.refresh(demande)
        return demande

    def refuser(self, demande_id: int, pcf: User, motif_code: str, precision: str = "") -> DemandeInterne:
        texte = texte_motif(MOTIFS_REFUS_PCF, motif_code, precision)
        demande = self._a_traiter(demande_id, pcf)
        intervention = demande.intervention
        with atomic(self.db):
            _prendre(self.db, demande, etat=REFUSEE, refus_code=motif_code, motif_refus=texte, traite_par_id=pcf.id,
                     traite_le=_now())
            notifier(
                self.db, self._demandeurs(demande, pcf), Evenement.DEMANDE_INTERNE_REPONSE,
                f"Votre PCF {pcf.nom_complet} refuse votre demande d'agents et de moyens — {intervention.reference} : "
                f"{texte}",
                "intervention", intervention.id,
            )
            journaliser(
                self.db, pcf, "DEMANDE_INTERNE_REFUSEE", "intervention", intervention.id,
                demande=demande.id, module=intervention.module.numero, motif_code=motif_code,
            )
        self.db.refresh(demande)
        return demande

    @staticmethod
    def _demandeurs(demande: DemandeInterne, sauf: User) -> list[User]:
        users = {u.id: u for u in (demande.demandeur, demande.intervention.responsable) if u is not None}
        return [u for u in users.values() if u.id != sauf.id]

    # ------------------------------------------------------------------ clôture de l'intervention

    def annuler_pour(self, intervention: Intervention) -> None:
        """Intervention close : les demandes encore à traiter tombent, le PCF n'a plus à y répondre."""
        for demande in intervention.demandes_internes:
            if demande.etat != A_TRAITER:
                continue
            demande.etat = ANNULEE
            demande.traite_le = _now()
            notifier(
                self.db, self.pcf_de(intervention), Evenement.DEMANDE_INTERNE_REPONSE,
                f"Demande d'agents et de moyens annulée — {intervention.reference} : l'intervention est close.",
                "intervention", intervention.id,
            )
            # Action automatique (pas d'auteur) : journal, main courante et chronologie du rapport la reprennent.
            journaliser(
                self.db, None, "DEMANDE_INTERNE_ANNULEE", "intervention", intervention.id,
                demande=demande.id, module=intervention.module.numero, motif_code="intervention_close",
            )


__all__ = ["DemandeInterneService", "RessourcesPcf", "pcf_du_module", "resume_moyens"]
