"""Renforts (OC-11) : la Protection civile demande l'aide d'autres modules, avec des missions précises.

- Le PCO de la Protection civile (module 1), sur sa propre intervention, demande des renforts, et seulement aux
  modules de la case « Intervention » du type de catastrophe. Plusieurs modules en une fois, chacun ses missions.
- L1 (11/12, décret 19-59, art. 32 et 39 : le PCO formule ses besoins au PCF) : la demande du PCO va d'abord à SON
  PCF (directeur de la Protection civile de la commune, sinon de la wilaya) ; le PCF la valide (elle est transmise au
  module demandé : son PCO et son PCF sont prévenus) ou la refuse avec un motif prédéfini. Le PCF peut aussi demander
  lui-même (validation implicite). Sans PCF joignable, la demande est transmise directement ; un PCF resté muet
  après ses relances (renforts/relance.py) ne bloque pas non plus la demande : elle part d'office (la chaîne ne
  s'arrête jamais). La fermeture des routes (renfort demandé au module 2) suit le même circuit.
- Le PCO demandé accepte (et envoie ses agents : son module est engagé sur le plan qui le tenait en attente) ou refuse
  avec un motif ; la Protection civile le sait aussitôt.
- Les agents envoyés font avancer chaque mission (à faire, en cours, faite), même sans réseau.
- À la clôture, la Protection civile dit si chaque mission a été utile. Tout est gardé (suggestions montrées, choisies,
  modifiées, faites, utiles) pour l'apprentissage automatique prévu plus tard : rien n'est appris aujourd'hui.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.models import User
from app.modules.hors_ligne.service import Envoi, HorsLigneService, details_envoi, heure_reelle
from app.modules.interventions.models import (
    ETATS_MISSION, MOTIFS_REJET_RENFORT, AffectationAgent, DemandeAppui, Intervention, MissionRenfort,
)
from app.modules.interventions.service import InterventionService
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.renforts.referentiel import par_code, suggestions
from app.modules.renforts.relance import RelanceRenfortService
from app.modules.signalements.models import Signalement
from app.modules.signalements.routage import MODULE_SECOURS, alerter_module, pco_du_module


def _now() -> datetime:
    return datetime.now(UTC)


PRECISION_MAX = 500


def motif_rejet(code: str, precision: str = "") -> str:
    """Texte du refus du PCF : libellé du motif prédéfini, puis la précision (obligatoire pour « autre »)."""
    libelle = MOTIFS_REJET_RENFORT.get(code or "")
    if libelle is None:
        raise BusinessRuleError("Motif inconnu : choisissez-le dans la liste.")
    detail = (precision or "").strip()
    if len(detail) > PRECISION_MAX:
        raise BusinessRuleError(f"La précision ne doit pas dépasser {PRECISION_MAX} caractères.")
    if code == "autre":
        return f"{libelle} : {exiger_motif(detail)}"
    return f"{libelle} : {detail}" if detail else libelle


def _resume(appui: DemandeAppui) -> str:
    textes = [m.texte.strip().rstrip(".") for m in appui.missions]
    if not textes:
        return "renfort"
    return textes[0] + (f" (+ {len(textes) - 1} autre(s))" if len(textes) > 1 else "")


class RenfortService:
    def __init__(self, db: Session):
        self.db = db
        self.modules = ModuleRepository(db)
        self.interventions = InterventionService(db)

    # ------------------------------------------------------------------ la Protection civile demande

    def pcf_validateurs(self, intervention: Intervention) -> list[User]:
        """PCF du module qui demande (la Protection civile) : directeur de la commune de l'incident, sinon de la wilaya."""
        return RelanceRenfortService(self.db).pcf_du_module(intervention.module_id, intervention.signalement.commune_ref)

    def _exiger_protection_civile(self, intervention: Intervention, user: User) -> str:
        """Renvoie « pco » (le PCO de l'intervention) ou « pcf » (son PCF, qui valide implicitement)."""
        if user.module is None or user.module.numero != MODULE_SECOURS or intervention.module.numero != MODULE_SECOURS:
            raise PermissionDeniedError("Seule la Protection civile demande des renforts.")
        if user.role_code == RoleCode.DIRECTEUR_MODULE:
            if user.id in {u.id for u in self.pcf_validateurs(intervention)}:
                return "pcf"
            raise PermissionDeniedError("Seul le PCF de la Protection civile de ce territoire peut demander ce renfort.")
        self.interventions._exiger_pco(user, intervention)
        return "pco"

    def modules_possibles(self, signalement: Signalement) -> list[Module]:
        """Modules de la case « Intervention » du type, sauf la Protection civile elle-même."""
        if not signalement.type_code:
            return []
        return [m for m in self.modules.modules_for(signalement.type_code, "urgence") if m.numero != MODULE_SECOURS]

    def options(self, intervention_id: int, user: User) -> tuple[Intervention, list[dict]]:
        """Pour l'écran de demande : les modules possibles, leurs suggestions, et s'ils sont déjà demandés."""
        intervention = self.interventions.get_for(intervention_id, user)
        self._exiger_protection_civile(intervention, user)
        signalement = intervention.signalement
        dernieres = {a.module_sollicite_id: a for a in intervention.appuis}
        return intervention, [
            {
                "module": module,
                "joignable": bool(pco_du_module(self.db, module, signalement.commune_ref)),
                "derniere": dernieres.get(module.id),
                "suggestions": suggestions(module.numero, signalement.type_code),
            }
            for module in self.modules_possibles(signalement)
        ]

    def demander(self, intervention_id: int, user: User, data) -> Intervention:
        intervention = self.interventions.get_for(intervention_id, user)
        role = self._exiger_protection_civile(intervention, user)
        if not intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        signalement = intervention.signalement
        possibles = {m.id: m for m in self.modules_possibles(signalement)}
        if len({r.module_id for r in data.renforts}) != len(data.renforts):
            raise BusinessRuleError("Chaque module ne peut être demandé qu'une fois par envoi.")
        if data.perimetre_rayon_m is not None and signalement.latitude is None:
            raise BusinessRuleError("Le signalement n'a pas de position : indiquez l'endroit dans le message.")
        # Le PCO passe par son PCF ; le PCF qui demande lui-même valide implicitement ; sans PCF joignable, la demande
        # part directement (la chaîne ne s'arrête jamais).
        validateurs = [] if role == "pcf" else self.pcf_validateurs(intervention)
        a_valider: list[DemandeAppui] = []
        with atomic(self.db):
            for renfort in data.renforts:
                module = possibles.get(renfort.module_id)
                if module is None:
                    autre = self.modules.get(renfort.module_id)
                    if autre is None:
                        raise NotFoundError("Module introuvable.")
                    raise BusinessRuleError(
                        f"Le module {autre.numero} ({autre.nom}) n'intervient pas pour ce type de catastrophe : "
                        "il ne peut pas être demandé en renfort."
                    )
                appui = self._demander_module(intervention, user, module, renfort, data, validateurs, role)
                if appui.etat == "a_valider":
                    a_valider.append(appui)
            if a_valider:
                self._soumettre_au_pcf(intervention, user, a_valider, validateurs)
        self.db.refresh(intervention)
        return intervention

    def _demander_module(
        self, intervention: Intervention, user: User, module: Module, renfort, data, validateurs: list[User], role: str,
    ) -> DemandeAppui:
        signalement = intervention.signalement
        if any(a.module_sollicite_id == module.id and a.etat == "a_valider" for a in intervention.appuis):
            raise ConflictError(f"Votre demande précédente au module {module.numero} attend encore la validation du PCF.")
        if any(a.module_sollicite_id == module.id and a.etat == "envoyee" for a in intervention.appuis):
            raise ConflictError(f"Le module {module.numero} n'a pas encore répondu à votre demande précédente.")
        if not pco_du_module(self.db, module, signalement.commune_ref):
            raise ConflictError(f"Aucun responsable (PCO) du module {module.numero} dans la wilaya : contactez-le autrement.")
        maintenant = _now()
        direct = role == "pcf" or not validateurs
        appui = DemandeAppui(
            intervention_id=intervention.id,
            module_sollicite_id=module.id,
            demandeur_id=user.id,
            urgence=data.urgence,
            message=(renfort.message or "").strip() or None,
            perimetre_rayon_m=data.perimetre_rayon_m,
            rdv_lat=data.rdv_lat,
            rdv_lng=data.rdv_lng,
            rdv_texte=(data.rdv_texte or "").strip() or None,
            suggestions_proposees=[s.code for s in suggestions(module.numero, signalement.type_code)],
            etat="envoyee" if direct else "a_valider",
            cree_le=maintenant,
        )
        if direct:
            appui.validation = "implicite" if role == "pcf" else "sans_pcf"
            if role == "pcf":
                appui.valide_par_id, appui.valide_le = user.id, maintenant
        self.interventions.repo.add_appui(appui)
        for mission in renfort.missions:
            self._ajouter_mission(appui, module, mission)
        self.db.flush()
        self.db.refresh(appui)
        dest = self._transmettre(appui) if direct else []
        journaliser(
            self.db, user, "RENFORT_DEMANDE", "intervention", intervention.id,
            module=module.numero, renfort=appui.id, urgence=data.urgence, missions=len(appui.missions),
            etat=appui.etat, validation=appui.validation,
            destinataires=[u.id for u in dest] if direct else [u.id for u in validateurs],
        )
        return appui

    def _soumettre_au_pcf(
        self, intervention: Intervention, user: User, appuis: list[DemandeAppui], validateurs: list[User],
    ) -> None:
        """Une seule notification au PCF pour l'envoi : modules demandés et urgence."""
        signalement = intervention.signalement
        immediat = any(a.urgence == "immediat" for a in appuis)
        modules = ", ".join(f"{a.module_sollicite.numero} ({a.module_sollicite.nom})" for a in appuis)
        notifier(
            self.db, validateurs, Evenement.RENFORT_A_VALIDER,
            f"{'Renfort IMMÉDIAT' if immediat else 'Renfort'} à valider — le PCO {user.nom_complet} demande le module "
            f"{modules} pour {intervention.reference} ({signalement.reference}, {signalement.commune}). Validez pour le "
            "transmettre, ou refusez avec un motif.",
            "intervention", intervention.id,
        )

    def _transmettre(self, appui: DemandeAppui, quand: datetime | None = None) -> list[User]:
        """La demande part au module demandé : son PCO reçoit l'alerte (comme avant L1), son PCF est informé.
        `quand` : heure de la transmission (la tâche des relances passe la sienne)."""
        intervention = appui.intervention
        signalement = intervention.signalement
        module = appui.module_sollicite
        appui.etat = "envoyee"
        appui.transmise_le = quand or _now()
        immediat = appui.urgence == "immediat"
        resume = _resume(appui)
        valide = {
            "pcf": " (validé par son PCF)",
            "sans_reponse": " (transmis d'office : son PCF n'a pas répondu)",
        }.get(appui.validation or "", "")
        dest = alerter_module(
            self.db, signalement, module, "appui",
            f"{'Renfort IMMÉDIAT demandé' if immediat else 'Renfort demandé'} par la Protection civile{valide} — "
            f"{signalement.reference} ({signalement.commune}) : {resume}.",
            Evenement.RENFORT_IMMEDIAT if immediat else Evenement.DEMANDE_APPUI,
        )
        deja = {u.id for u in dest}
        pcf = [u for u in RelanceRenfortService(self.db).pcf_du_module(module.id, signalement.commune_ref)
               if u.id not in deja]
        # Le PCF du module demandé ne lit pas l'intervention de la Protection civile : le message se suffit.
        notifier(
            self.db, pcf, Evenement.RENFORT_TRANSMIS,
            f"Renfort demandé à votre module par la Protection civile{valide} — {signalement.reference} "
            f"({signalement.commune}) : {resume}. Le PCO de votre module répond ; s'il l'accepte, votre module est "
            "engagé sur le terrain.",
        )
        return dest

    def _ajouter_mission(self, appui: DemandeAppui, module: Module, mission) -> None:
        texte = mission.texte.strip()
        if len(texte) < 3:
            raise BusinessRuleError("Une mission est vide.")
        proposee = par_code(mission.code) if mission.code else None
        if mission.code and (proposee is None or not proposee.code.startswith(f"M{module.numero}-")):
            raise BusinessRuleError("Suggestion inconnue pour ce module.")
        self.db.add(MissionRenfort(
            appui_id=appui.id,
            code=proposee.code if proposee else None,
            origine=proposee.origine if proposee else "libre",
            texte=texte,
            modifiee=bool(proposee and proposee.texte != texte),
        ))

    # ------------------------------------------------------------------ le PCF de la Protection civile valide

    def a_valider(self, user: User) -> list[DemandeAppui]:
        """Demandes de renfort qui attendent la validation de ce PCF (module demandeur, même territoire)."""
        if user.role_code != RoleCode.DIRECTEUR_MODULE or user.module_id is None:
            return []
        rows = self.db.scalars(
            select(DemandeAppui)
            .join(Intervention, DemandeAppui.intervention_id == Intervention.id)
            .where(DemandeAppui.etat == "a_valider", Intervention.module_id == user.module_id)
            .order_by(DemandeAppui.id.desc())
        )
        return [a for a in rows if user.id in {u.id for u in self.pcf_validateurs(a.intervention)}]

    def _a_valider(self, renfort_id: int, user: User) -> DemandeAppui:
        appui = self.db.get(DemandeAppui, renfort_id)
        if appui is None:
            raise NotFoundError("Demande de renfort introuvable.")
        if user.role_code != RoleCode.DIRECTEUR_MODULE or user.id not in {
            u.id for u in self.pcf_validateurs(appui.intervention)
        }:
            raise PermissionDeniedError(
                "Seul le PCF du module qui demande le renfort, sur le territoire de l'incident, le valide ou le refuse."
            )
        if appui.etat != "a_valider":
            raise ConflictError("Cette demande de renfort a déjà été validée, refusée ou annulée.")
        if not appui.intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        return appui

    def valider(self, renfort_id: int, user: User) -> DemandeAppui:
        appui = self._a_valider(renfort_id, user)
        module = appui.module_sollicite
        signalement = appui.intervention.signalement
        if not pco_du_module(self.db, module, signalement.commune_ref):
            raise ConflictError(f"Aucun responsable (PCO) du module {module.numero} dans la wilaya : contactez-le autrement.")
        with atomic(self.db):
            appui.validation = "pcf"
            appui.valide_par_id = user.id
            appui.valide_le = _now()
            self.db.flush()
            dest = self._transmettre(appui)
            demandeurs = {u.id: u for u in (appui.demandeur, appui.intervention.responsable) if u is not None}
            notifier(
                self.db, [u for u in demandeurs.values() if u.id != user.id], Evenement.RENFORT_TRANSMIS,
                f"Renfort validé par le PCF {user.nom_complet} et transmis au module {module.numero} ({module.nom}) — "
                f"{appui.intervention.reference}.",
                "intervention", appui.intervention_id,
            )
            journaliser(
                self.db, user, "RENFORT_VALIDE", "intervention", appui.intervention_id,
                module=module.numero, renfort=appui.id, destinataires=[u.id for u in dest],
            )
        self.db.refresh(appui)
        return appui

    def rejeter(self, renfort_id: int, user: User, motif_code: str, precision: str = "") -> DemandeAppui:
        texte = motif_rejet(motif_code, precision)
        appui = self._a_valider(renfort_id, user)
        module = appui.module_sollicite
        with atomic(self.db):
            appui.etat = "rejetee"
            appui.rejet_code = motif_code
            appui.motif_rejet = texte
            appui.valide_par_id = user.id
            appui.valide_le = _now()
            demandeurs = {u.id: u for u in (appui.demandeur, appui.intervention.responsable) if u is not None}
            notifier(
                self.db, [u for u in demandeurs.values() if u.id != user.id], Evenement.RENFORT_REJETE,
                f"Renfort refusé par le PCF {user.nom_complet} — module {module.numero} ({module.nom}), "
                f"{appui.intervention.reference} : {texte}",
                "intervention", appui.intervention_id,
            )
            journaliser(
                self.db, user, "RENFORT_REJETE", "intervention", appui.intervention_id,
                module=module.numero, renfort=appui.id, motif_code=motif_code,
            )
        self.db.refresh(appui)
        return appui

    # ------------------------------------------------------------------ le module demandé répond

    def recus(self, user: User) -> list[DemandeAppui]:
        """Demandes adressées au module du PCO et qui le concernent (sa commune, ou reçues en repli)."""
        if user.role_code != RoleCode.RESPONSABLE_MODULE or user.module_id is None:
            return []
        # L1 : une demande encore à valider, ou refusée par le PCF de la Protection civile, n'a jamais été transmise.
        rows = self.db.scalars(
            select(DemandeAppui)
            .where(DemandeAppui.module_sollicite_id == user.module_id, DemandeAppui.etat.not_in(("a_valider", "rejetee")))
            .order_by(DemandeAppui.id.desc())
        )
        return [a for a in rows if InterventionService.est_pco(user, a.intervention.signalement, user.module_id)]

    def _a_repondre(self, renfort_id: int, user: User) -> DemandeAppui:
        appui = self.db.get(DemandeAppui, renfort_id)
        if appui is None or appui not in self.recus(user):
            raise NotFoundError("Demande de renfort introuvable.")
        if appui.etat != "envoyee":
            raise ConflictError("Cette demande de renfort a déjà reçu une réponse ou a été annulée.")
        return appui

    def accepter(self, renfort_id: int, user: User, agent_ids: list[int]) -> DemandeAppui:
        """Le PCO accepte et envoie ses agents : son intervention est lancée, ou complétée si elle est déjà en cours."""
        appui = self._a_repondre(renfort_id, user)
        signalement = appui.intervention.signalement
        en_cours = self.interventions.repo.active_for(signalement.id, user.module_id)
        if not agent_ids and not (en_cours and en_cours[0].affectations):
            raise BusinessRuleError("Choisissez au moins un agent à envoyer, ou refusez avec un motif.")
        with atomic(self.db):
            # L1 : accepter un renfort validé engage le module sur le plan qui le tenait en attente.
            from app.modules.plans.engagement import EngagementService

            EngagementService(self.db).engager_par_renfort(
                user.module_id, signalement.commune_ref, user, appui.id, type_code=signalement.type_code
            )
            if en_cours:
                intervention = en_cours[0]
                if agent_ids:
                    self.interventions.affecter(intervention.id, user, agent_ids)
                self.interventions.accepter_renforts(intervention, user)
            else:
                self.interventions.lancer(signalement.id, user, agent_ids)
        self.db.refresh(appui)
        return appui

    def refuser(self, renfort_id: int, user: User, motif: str) -> DemandeAppui:
        texte = exiger_motif(motif)
        appui = self._a_repondre(renfort_id, user)
        with atomic(self.db):
            appui.etat = "refusee"
            appui.motif_refus = texte
            appui.repondu_le = _now()
            appui.repondu_par_id = user.id
            notifier(
                self.db, [appui.intervention.responsable], Evenement.RENFORT_REPONSE,
                f"Renfort impossible — module {appui.module_sollicite.numero} ({appui.module_sollicite.nom}), "
                f"{appui.intervention.reference} : {texte}",
                "intervention", appui.intervention_id,
            )
            # OC-13 C3 (D39) : le refus est aussi porté à la connaissance du PCF du module demandé et de celui de la
            # Protection civile (information seulement : le circuit de l'OC-11 ne change pas).
            pcf = RelanceRenfortService(self.db).signaler_refus(appui, texte)
            journaliser(self.db, user, "RENFORT_REFUSE", "intervention", appui.intervention_id, renfort=appui.id, motif=texte,
                        pcf=sorted(set(pcf)))
        self.db.refresh(appui)
        return appui

    # ------------------------------------------------------------------ les agents font avancer les missions

    def maj_mission(self, mission_id: int, agent: User, etat: str, envoi: Envoi | None = None) -> AffectationAgent:
        mission, affectation = self._mission_de(mission_id, agent)
        return HorsLigneService(self.db).executer(
            agent, envoi, "mission", mission_id,
            lambda: self._maj_mission(mission, affectation, agent, etat, envoi),
            lambda: affectation,
            intervention_id=affectation.intervention_id,
        )

    def _mission_de(self, mission_id: int, agent: User) -> tuple[MissionRenfort, AffectationAgent]:
        mission = self.db.get(MissionRenfort, mission_id)
        intervention_id = mission.appui.intervention_renfort_id if mission else None
        affectation = self.db.scalar(
            select(AffectationAgent).where(
                AffectationAgent.intervention_id == intervention_id, AffectationAgent.agent_id == agent.id
            )
        ) if intervention_id else None
        if mission is None or affectation is None:
            raise NotFoundError("Mission introuvable.")
        return mission, affectation

    def _maj_mission(
        self, mission: MissionRenfort, affectation: AffectationAgent, agent: User, etat: str, envoi: Envoi | None
    ) -> AffectationAgent:
        InterventionService._exiger_intervention_active(affectation.intervention)
        if affectation.etat == "termine":
            raise ConflictError("Refusé : votre tâche est terminée.")
        if ETATS_MISSION.index(etat) < ETATS_MISSION.index(mission.etat):
            raise ConflictError("Refusé : une mission ne revient pas en arrière.")
        if etat == mission.etat:
            return affectation
        fait_le = heure_reelle(envoi, depuis=mission.appui.cree_le)
        with atomic(self.db):
            mission.etat = etat
            mission.etat_le = fait_le
            mission.agent_id = agent.id
            demande = mission.appui.intervention
            if etat == "faite" and demande.active:
                notifier(
                    self.db, [demande.responsable], Evenement.MISSION_FAITE,
                    f"Mission faite — module {mission.appui.module_sollicite.numero}, {demande.reference} : {mission.texte}",
                    "intervention", demande.id,
                )
            journaliser(
                self.db, agent, "MISSION_MAJ", "mission", mission.id, etat=etat, renfort=mission.appui_id,
                **details_envoi(envoi, fait_le),
            )
        return affectation
