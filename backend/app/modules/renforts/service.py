"""Renforts (OC-11) : la Protection civile demande l'aide d'autres modules, avec des missions précises.

- Le PCO de la Protection civile (module 1), sur sa propre intervention, demande des renforts, et seulement aux
  modules de la case « Intervention » du type de catastrophe. Plusieurs modules en une fois, chacun ses missions.
- L1 (11/12, décret 19-59, art. 32 et 39 : le PCO formule ses besoins au PCF) : la demande du PCO va d'abord à SON
  PCF (directeur de la Protection civile de la commune, sinon de la wilaya) ; le PCF la valide (elle est transmise au
  module demandé : son PCO et son PCF sont prévenus) ou la refuse avec un motif prédéfini. Le PCF peut aussi demander
  lui-même (validation implicite). Sans PCF joignable, la demande est transmise directement ; un PCF resté muet
  après ses relances (renforts/relance.py) ne bloque pas non plus la demande : elle part d'office (la chaîne ne
  s'arrête jamais). La fermeture des routes (renfort demandé au module 2) suit le même circuit.
- L4 (11/12, décision de l'utilisateur : ce sont les PCF qui parlent aux PCF et qui déploient les agents) : la demande
  transmise va au PCF du module demandé (circuit « pcf »), PLUS à son PCO. Le PCF accepte en ENVOYANT ses agents (choisis
  par leur nom parmi ceux de son module, sur son territoire) et, s'il le veut, des moyens de son inventaire avec les
  quantités ; son module est alors engagé sur le plan qui le tenait en attente, le PCO du module (qui dirige les agents
  sur place) est prévenu et rejoint la tente du PCO de la Protection civile s'il y en a une (postes_commandement). Ou il
  refuse avec un motif prédéfini : le PCO et le PCF de la Protection civile sont prévenus. Les relances visent ce PCF
  (renforts/relance.py). Sans PCF joignable pour le module demandé, la demande va à son PCO comme dans l'OC-11 (repli,
  choix de l'application : la chaîne ne s'arrête jamais) ; les demandes d'avant L4 restent lisibles telles quelles.
- Circuit de l'OC-11 (repli) : le PCO demandé accepte (et envoie ses agents : son module est engagé sur le plan qui le
  tenait en attente) ou refuse avec un motif ; la Protection civile le sait aussitôt.
- Les agents envoyés font avancer chaque mission (à faire, en cours, faite), même sans réseau.
- À la clôture, la Protection civile dit si chaque mission a été utile. Tout est gardé (suggestions montrées, choisies,
  modifiées, faites, utiles) pour l'apprentissage automatique prévu plus tard : rien n'est appris aujourd'hui.
"""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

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


MESSAGE_DEJA_TRAITEE = (
    "Cette demande de renfort vient d'être traitée par ailleurs (validée, refusée, transmise d'office ou annulée) : "
    "rechargez la page."
)


def prendre(db: Session, appui: DemandeAppui, etat_lu: str, /, **valeurs) -> None:
    """Suite 2 (relecture L1/L4) : prise de la demande par une mise à jour conditionnelle, comme la tâche des relances
    (`RelanceRenfortService._marquer`). La demande doit être encore dans l'état lu (`etat_lu`) et sans décision ; sinon 409. Sans
    elle, un PCF qui valide pendant que la tâche transmet d'office, ou deux PCF qui répondent en même temps,
    transmettaient ou engageaient le renfort deux fois."""
    condition = DemandeAppui.valide_par_id.is_(None) if etat_lu == "a_valider" else DemandeAppui.repondu_par_id.is_(None)
    resultat = db.execute(
        update(DemandeAppui)
        .where(DemandeAppui.id == appui.id, DemandeAppui.etat == etat_lu, condition)
        .values(**valeurs)
        .execution_options(synchronize_session=False)
    )
    if resultat.rowcount != 1:
        db.expire(appui)
        raise ConflictError(MESSAGE_DEJA_TRAITEE)
    for cle, valeur in valeurs.items():
        set_committed_value(appui, cle, valeur)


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
        """La demande part au module demandé. L4 : à son PCF, qui décide (circuit « pcf ») ; sans PCF joignable, à son
        PCO comme dans l'OC-11 (son PCF est alors informé s'il en a un, ce qui n'arrive pas ici).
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
        pcf_demande = RelanceRenfortService(self.db).pcf_du_module(module.id, signalement.commune_ref)
        if pcf_demande:
            appui.circuit = "pcf"
            # Le PCF du module demandé ne lit pas l'intervention de la Protection civile : le message se suffit, l'écran
            # « Demandes à traiter » montre la demande en entier.
            notifier(
                self.db, pcf_demande, Evenement.RENFORT_A_DECIDER,
                f"{'Renfort IMMÉDIAT' if immediat else 'Renfort'} demandé à votre module par la Protection civile{valide} — "
                f"{signalement.reference} ({signalement.commune}) : {resume}. Acceptez en envoyant vos agents (et vos "
                "moyens), ou refusez avec un motif.",
            )
            return pcf_demande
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
            prendre(self.db, appui, "a_valider", validation="pcf", valide_par_id=user.id, valide_le=_now())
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
            prendre(self.db, appui, "a_valider", etat="rejetee", rejet_code=motif_code, motif_rejet=texte,
                    valide_par_id=user.id, valide_le=_now())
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
        """Demandes adressées au module du PCO et qui le concernent (sa commune, ou reçues en repli). L4 : une demande
        décidée par le PCF du module (circuit « pcf ») n'apparaît au PCO qu'une fois acceptée (il dirige les agents)."""
        if user.role_code != RoleCode.RESPONSABLE_MODULE or user.module_id is None:
            return []
        # L1 : une demande encore à valider, ou refusée par le PCF de la Protection civile, n'a jamais été transmise.
        rows = self.db.scalars(
            select(DemandeAppui)
            .where(DemandeAppui.module_sollicite_id == user.module_id, DemandeAppui.etat.not_in(("a_valider", "rejetee")))
            .order_by(DemandeAppui.id.desc())
        )
        return [
            a for a in rows
            if (a.circuit != "pcf" or a.etat == "acceptee")
            and InterventionService.est_pco(user, a.intervention.signalement, user.module_id)
        ]

    def _a_repondre(self, renfort_id: int, user: User) -> DemandeAppui:
        appui = self.db.get(DemandeAppui, renfort_id)
        # Le 409 « décidé par le PCF » n'est donné qu'au PCO concerné (territoire de l'incident) : pour les autres, la
        # demande n'existe pas (404), sans rien dire de son circuit.
        if (
            appui is not None and appui.circuit == "pcf" and user.module_id == appui.module_sollicite_id
            and user.role_code == RoleCode.RESPONSABLE_MODULE
            and appui.etat not in ("a_valider", "rejetee")
            and InterventionService.est_pco(user, appui.intervention.signalement, user.module_id)
        ):
            raise ConflictError("Ce renfort est décidé par le PCF de votre module : c'est lui qui envoie les agents.")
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
            prendre(self.db, appui, "envoyee", repondu_par_id=user.id)
            # L1 : accepter un renfort validé engage le module sur le plan qui le tenait en attente.
            from app.modules.plans.engagement import EngagementService

            EngagementService(self.db).engager_par_renfort(
                user.module_id, signalement.commune_ref, user, appui.id, type_code=signalement.type_code,
                exercice=bool(signalement.exercice),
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
            prendre(self.db, appui, "envoyee", etat="refusee", motif_refus=texte, repondu_le=_now(),
                    repondu_par_id=user.id)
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

    # ------------------------------------------------------------------ L4 : le PCF du module demandé décide

    def a_decider(self, user: User) -> list[DemandeAppui]:
        """Renforts transmis au module de ce PCF (circuit « pcf ») qui attendent sa décision."""
        if user.role_code != RoleCode.DIRECTEUR_MODULE or user.module_id is None:
            return []
        rows = self.db.scalars(
            select(DemandeAppui)
            .where(DemandeAppui.module_sollicite_id == user.module_id, DemandeAppui.circuit == "pcf",
                   DemandeAppui.etat == "envoyee")
            .order_by(DemandeAppui.id.desc())
        )
        return [a for a in rows if self._est_pcf_demande(user, a)]

    def _est_pcf_demande(self, user: User, appui: DemandeAppui) -> bool:
        return user.role_code == RoleCode.DIRECTEUR_MODULE and user.id in {
            u.id for u in RelanceRenfortService(self.db).pcf_du_module(
                appui.module_sollicite_id, appui.intervention.signalement.commune_ref)
        }

    def _a_decider(self, renfort_id: int, user: User) -> DemandeAppui:
        appui = self.db.get(DemandeAppui, renfort_id)
        if appui is None or appui.etat in ("a_valider", "rejetee") or appui.module_sollicite_id != user.module_id:
            raise NotFoundError("Demande de renfort introuvable.")
        if not self._est_pcf_demande(user, appui):
            from app.modules.territoires.scope import territoires_couverts

            # Hors de son territoire, la demande n'existe pas pour lui ; sur son territoire, il n'est pas le PCF compétent.
            if appui.intervention.signalement.commune_id not in territoires_couverts(self.db, user):
                raise NotFoundError("Demande de renfort introuvable.")
            raise PermissionDeniedError(
                "Seul le PCF du module demandé, sur le territoire de l'incident, accepte ou refuse ce renfort."
            )
        if appui.circuit != "pcf":
            raise ConflictError("Ce renfort a été adressé au PCO de votre module : c'est lui qui y répond.")
        if appui.etat != "envoyee":
            raise ConflictError("Cette demande de renfort a déjà reçu une réponse ou a été annulée.")
        if not appui.intervention.active:
            raise ConflictError("Cette intervention est terminée.")
        return appui

    def envoyer_par_pcf(self, renfort_id: int, pcf: User, agent_ids: list[int], moyens: list[dict]) -> DemandeAppui:
        """Le PCF du module demandé accepte et envoie ses agents (par leur nom) et ses moyens (quantités) : son module
        est engagé, l'intervention de son module est lancée (ou complétée) sous la direction de son PCO, qui est
        prévenu et rejoint la tente du PCO de la Protection civile si le plan en a une."""
        from app.modules.demandes_pcf.service import RessourcesPcf, resume_moyens
        from app.modules.interventions.models import Intervention
        from app.modules.plans.engagement import EngagementService
        from app.modules.signalements.models import Routage
        from app.modules.signalements.referentiels import Statut

        appui = self._a_decider(renfort_id, pcf)
        signalement = appui.intervention.signalement
        module = appui.module_sollicite
        pco = [u for u in pco_du_module(self.db, module, signalement.commune_ref) if u.actif]
        if not pco:
            raise ConflictError(f"Aucun PCO du module {module.numero} pour diriger vos agents sur place.")
        en_cours = self.interventions.repo.active_for(signalement.id, module.id)
        intervention = en_cours[0] if en_cours else None
        ressources = RessourcesPcf(self.db)
        agents = ressources.choisir_agents(
            pcf, agent_ids, {a.agent_id for a in intervention.affectations} if intervention else set(),
            exercice=bool(signalement.exercice),
        )
        recenses = {m.id: m for m in ressources.moyens(module.id, ressources.territoires(pcf))}
        lignes = ressources.lignes(recenses, moyens, envoi=True)
        if not agents and not (intervention and intervention.affectations):
            raise BusinessRuleError("Choisissez au moins un agent à envoyer, ou refusez avec un motif.")
        engagement = EngagementService(self.db)
        with atomic(self.db):
            prendre(self.db, appui, "envoyee", repondu_par_id=pcf.id)
            engagement.engager_par_renfort(module.id, signalement.commune_ref, pcf, appui.id,
                                           type_code=signalement.type_code, exercice=bool(signalement.exercice))
            if intervention is None:
                # Le PCO du module dirige les agents sur place : il est le responsable de l'intervention.
                responsable = next((u for u in pco if u.territoire_id == signalement.commune_id), pco[0])
                intervention = self.interventions.repo.add(Intervention(
                    signalement_id=signalement.id, module_id=module.id, responsable_id=responsable.id,
                ))
                self.db.refresh(intervention)
                if signalement.statut == Statut.CONFIRME:
                    signalement.statut = Statut.EN_INTERVENTION
                lancee = True
            else:
                lancee = False
            responsable = intervention.responsable
            # Le PCO lit le signalement et l'intervention (repli sur un PCO d'une autre commune : routage d'appui).
            if not any(r.destinataire_id == responsable.id and r.module_id == module.id for r in signalement.routages):
                self.db.add(Routage(signalement_id=signalement.id, module_id=module.id,
                                    destinataire_id=responsable.id, motif="appui"))
            self.interventions._affecter(intervention, agents)
            for ligne in lignes:
                ligne.appui_id = appui.id
                self.db.add(ligne)
            self.db.flush()
            if lancee:
                journaliser(
                    self.db, pcf, "INTERVENTION_LANCEE", "intervention", intervention.id,
                    signalement=signalement.id, agents=[a.id for a in agents], par="pcf", renfort=appui.id,
                )
                notifier(
                    self.db, [signalement.auteur], Evenement.SIGNALEMENT_SUIVI,
                    f"Une équipe intervient pour votre signalement {signalement.reference}.", "signalement",
                    signalement.id,
                )
            self.db.refresh(appui)
            moyens_txt = resume_moyens(appui.moyens_envoyes, envoyes=True)
            self.interventions.accepter_renforts(
                intervention, pcf, appuis=[appui],
                details={"par": "pcf", "moyens": len(lignes)},
            )
            # Le PCF de la Protection civile apprend aussi que son renfort part (sauf s'il vient de l'apprendre par
            # « finalement accepté », après un renfort signalé sans réponse).
            pcf_pc = [u for u in self.pcf_validateurs(appui.intervention)
                      if u.id != pcf.id and appui.remontee_le is None]
            notifier(
                self.db, pcf_pc, Evenement.RENFORT_REPONSE,
                f"Renfort accepté par le PCF {pcf.nom_complet} — module {module.numero} ({module.nom}) envoie "
                f"{len(agents)} agent(s)" + (f" et des moyens ({moyens_txt})" if moyens_txt else "")
                + f" pour {appui.intervention.reference}.",
                "intervention", appui.intervention_id,
            )
            # Tente du PCO : le PCO du module la rejoint (fonction de la tâche B), si le plan qui mobilise son module
            # en a une ; sinon, rien (il est prévenu de toute façon).
            tente = self._rejoindre_tente(responsable, module.id, signalement, appui.intervention.responsable)
            noms = ", ".join(a.nom_complet for a in agents)
            notifier(
                self.db, [responsable], Evenement.RENFORT_A_DIRIGER,
                f"Votre PCF {pcf.nom_complet} envoie {len(agents)} agent(s)" + (f" ({noms})" if noms else "")
                + (f" et des moyens ({moyens_txt})" if moyens_txt else "")
                + f" en renfort de la Protection civile — {signalement.reference} ({signalement.commune}) : "
                f"{_resume(appui)}. Vous les dirigez sur place"
                + (" ; vous avez rejoint la tente du PCO." if tente else "."),
                "intervention", intervention.id,
            )
        self.db.refresh(appui)
        return appui

    def _rejoindre_tente(self, pco: User, module_id: int, signalement, pco_pc: User | None) -> bool:
        """Le PCO du module rejoint la tente du PCO de la Protection civile (celle du territoire du PCO qui a demandé,
        sinon de la commune de l'incident, sinon la seule tente du plan). Rien si aucun plan ne mobilise le module ou si
        aucune tente n'est installée : la réponse du PCF ne doit pas échouer pour autant."""
        from app.core.exceptions import DomainError
        from app.modules.plans.engagement import EngagementService, mobilisation_active
        from app.modules.postes_commandement.service import PosteCommandementService

        plans = EngagementService(self.db).plans_couvrants(signalement.commune_ref, exercice=bool(signalement.exercice))
        plans = sorted(plans, key=lambda p: p.type_code != signalement.type_code)
        plan = next((p for p in plans if mobilisation_active(p, module_id) is not None), None)
        if plan is None:
            return False
        postes = PosteCommandementService(self.db)
        tentes = postes.tentes_ouvertes(plan)
        voulus = ([pco_pc.territoire_id] if pco_pc else []) + [signalement.commune_id]
        tente = next((t for v in voulus for t in tentes if t.territoire_id == v), None)
        if tente is None:
            if len(tentes) != 1:
                return False
            tente = tentes[0]
        try:
            postes.rejoindre_tente(pco, tente)
        except DomainError:
            return False
        return True

    def refuser_par_pcf(self, renfort_id: int, pcf: User, motif_code: str, precision: str = "") -> DemandeAppui:
        from app.modules.demandes_pcf.models import MOTIFS_REFUS_PCF
        from app.modules.plans.engagement import texte_motif

        texte = texte_motif(MOTIFS_REFUS_PCF, motif_code, precision)
        appui = self._a_decider(renfort_id, pcf)
        module = appui.module_sollicite
        with atomic(self.db):
            prendre(self.db, appui, "envoyee", etat="refusee", refus_code=motif_code, motif_refus=texte,
                    repondu_le=_now(), repondu_par_id=pcf.id)
            demandeurs = {u.id: u for u in (appui.demandeur, appui.intervention.responsable) if u is not None}
            notifier(
                self.db, list(demandeurs.values()), Evenement.RENFORT_REPONSE,
                f"Renfort refusé par le PCF {pcf.nom_complet} — module {module.numero} ({module.nom}), "
                f"{appui.intervention.reference} : {texte}",
                "intervention", appui.intervention_id,
            )
            # Le PCF de la Protection civile reçoit le motif (comme le refus d'un PCO, D39).
            pcf_prevenus = RelanceRenfortService(self.db).signaler_refus(appui, texte, sauf={pcf.id})
            journaliser(self.db, pcf, "RENFORT_REFUSE", "intervention", appui.intervention_id, renfort=appui.id,
                        motif=texte, motif_code=motif_code, par="pcf", pcf=sorted(set(pcf_prevenus)))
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
