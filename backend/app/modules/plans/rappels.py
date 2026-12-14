"""OC-13 C7 (D43) : rappels automatiques des comptes rendus de module non remis et des appels restés sans réponse.

Base : décret 19-59, art. 37 (le directeur du PCF de la commune rend compte « régulièrement » au wali) et art. 48
(rapport détaillé après chaque levée). Demander un compte rendu à chaque module et le reprendre dans le rapport est un
choix de l'application. Aucun texte ne fixe de délai ni ne prévoit
de rappel : tout ce qui suit est un CHOIX DE L'APPLICATION (OC-13, C7), réglable par l'administrateur.

Comptes rendus (demandés au PCF de chaque module engagé dans une phase, voir `RapportService.demander_comptes_rendus`) :
- passé le délai (6 h par défaut) depuis la demande sans remise, le PCF du module sur le territoire du plan reçoit un
  rappel, puis un autre à chaque nouveau délai tant que le compte rendu n'est pas remis ;
- passé le double du délai, l'autorité du plan (P/APC ou wali) reçoit un récapitulatif des comptes rendus en retard
  (modules, phase, ancienneté, rappels, PCF manquant), au plus un par délai ;
- rien ne part pour un plan levé (la levée exige de toute façon tous les comptes rendus) ;
- seuls les comptes rendus de la phase d'urgence (demandés à sa fin) suivent ce délai. Celui du relèvement est demandé
  dès le début de la phase et se rédige au fil de celle-ci : il n'est dû qu'à la levée, donc jamais « en retard » ni
  rappelé pendant le relèvement (la levée refuse toujours un plan dont un compte rendu manque).

Appels des agents (participations, RG-O11) :
- passé le délai (15 min par défaut) depuis l'appel sans réponse, l'agent reçoit un rappel et le PCO de son module
  (sa commune, sinon sa wilaya) reçoit la liste de ses agents sans réponse, une seule fois par appel ;
- le PCO peut ensuite relancer lui-même ses agents depuis l'écran « Agents sans réponse », avec un message prédéfini
  et une précision dictée ; deux relances du même agent sont espacées d'au moins RELANCE_PCO_MINUTES minutes ;
- tout s'arrête dès que l'agent répond, que son module est libéré ou que le plan est levé (participation libérée).

Jamais d'envoi en boucle : chaque rappel est horodaté (et compté) par une mise à jour conditionnelle, si bien que deux
planificateurs lancés en même temps ou une réponse arrivée pendant la tâche ne produisent pas de doublon. Les
notifications d'un exercice portent le préfixe d'exercice (exercice=plan.exercice).

Droits (contrôlés ici) :
- comptes rendus en retard : l'autorité du territoire du plan ou d'un niveau supérieur et le PCF d'un module mobilisé
  (mêmes lecteurs que le bilan des points de situation, D37) ;
- agents sans réponse : le PCO de leur module (seulement ses agents) et le PCF du module (tous les agents du module sur
  le plan, en lecture) ; seul le PCO relance, tant que le plan est déclenché.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.destinataires import autorites_crise
from app.modules.plans.models import Participation, Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.plans.repository import PlanRepository
from app.modules.rapports.models import CompteRenduModule
from app.modules.rapports.service import ORDRE_PHASES, RapportService

# Délais par défaut (minutes) : choix de l'application, réglables par l'administrateur (Parametres).
DELAI_COMPTE_RENDU = 360
DELAI_APPEL = 15
# Écart minimal entre deux relances manuelles du même agent par son PCO (choix de l'application, contre l'envoi
# répété par erreur).
RELANCE_PCO_MINUTES = 2
PRECISION_RELANCE_MIN, PRECISION_RELANCE_MAX = 5, 300
RELANCE_AGENTS_MAX = 200

# Messages prédéfinis de la relance d'un agent par son PCO (choix de l'application) ; « autre » exige une précision.
MESSAGES_RELANCE: dict[str, str] = {
    "repondre": "Répondez à l'appel dans l'application : confirmez votre participation ou indiquez que vous êtes "
                "indisponible.",
    "rejoindre": "Rejoignez le poste de commandement opérationnel (PCO) de votre module dès que possible.",
    "appeler_pco": "Appelez votre PCO dès réception de ce message.",
    "joignable": "Restez joignable sur votre téléphone : votre PCO va vous appeler.",
    "autre": "Message de votre PCO.",
}

_PHASE_NOM = {"urgence": "phase d'urgence", "rehabilitation": "phase de relèvement"}
# Phases dont le compte rendu est dû dès sa demande (et peut donc être en retard) : l'urgence seulement. Le compte rendu
# du relèvement se rédige au fil de la phase et n'est dû qu'à la levée (choix de l'application).
PHASES_AVEC_DELAI = ("urgence",)


def suit_le_delai(cr: CompteRenduModule) -> bool:
    return cr.phase in PHASES_AVEC_DELAI


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    """SQLite renvoie des dates sans fuseau : on les considère en UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _minutes(debut: datetime, now: datetime) -> int:
    return max(0, int((now - _aware(debut)).total_seconds() // 60))


def duree(minutes: int) -> str:
    """« 45 min », « 6 h », « 13 h 05 »."""
    heures, reste = divmod(max(0, minutes), 60)
    if heures == 0:
        return f"{reste} min"
    return f"{heures} h" if reste == 0 else f"{heures} h {reste:02d}"


class RappelService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlanRepository(db)
        self.users = UserRepository(db)
        self.points = PointSituationService(db)
        self.rapports = RapportService(db)

    # ------------------------------------------------------------------ délais

    def delais(self) -> tuple[int, int]:
        """(délai d'un compte rendu, délai d'un appel sans réponse), en minutes."""
        params = self.repo.parametres()
        return (params.rappel_compte_rendu_minutes or DELAI_COMPTE_RENDU,
                params.appel_sans_reponse_minutes or DELAI_APPEL)

    # ------------------------------------------------------------------ destinataires

    def pco_de_agent(self, participation: Participation) -> list[User]:
        """PCO du module de l'agent dans sa commune (ou son territoire), sinon dans la wilaya au-dessus."""
        territoire = participation.agent.territoire
        if territoire is None:
            return []
        for territoire_id in [territoire.id] + ([territoire.parent_id] if territoire.parent_id else []):
            pco = self.users.active({RoleCode.RESPONSABLE_MODULE}, {participation.module_id}, {territoire_id})
            if pco:
                return pco
        return []

    def _comptes_rendus_ouverts(self, plan: Plan) -> list[CompteRenduModule]:
        rows = self.db.scalars(select(CompteRenduModule).where(
            CompteRenduModule.plan_id == plan.id, CompteRenduModule.etat == "a_rediger"))
        return sorted(rows, key=lambda c: (ORDRE_PHASES.get(c.phase, 9), c.module.numero))

    # ------------------------------------------------------------------ lecture : comptes rendus en retard

    def comptes_rendus(self, plan_id: int, user: User, now: datetime | None = None) -> dict:
        """Comptes rendus demandés et pas encore remis, avec leur ancienneté et leurs rappels. Autorité et PCF."""
        now = now or _now()
        plan = self.points._plan_lisible(plan_id, user)
        if self.points._lecteur(user, plan) is not None:
            raise PermissionDeniedError("Les comptes rendus en retard sont réservés à l'autorité et aux PCF des modules "
                                        "mobilisés.")
        with atomic(self.db):
            delai = self.delais()[0]
        pcfs = self.rapports._pcfs(plan) if plan.actif else {}
        lignes = []
        for cr in self._comptes_rendus_ouverts(plan):
            minutes = _minutes(cr.demande_le, now)
            pcf = pcfs.get(cr.module_id)
            suivi = plan.actif and suit_le_delai(cr)
            lignes.append({
                "compte_rendu": cr,
                "minutes": minutes,
                "en_retard": suivi and minutes >= delai,
                "signale_autorite": suivi and minutes >= 2 * delai,
                # Relèvement : rédigé au fil de la phase, dû à la levée seulement.
                "au_fil_de_la_phase": not suit_le_delai(cr),
                "pcf": pcf.nom_complet if pcf else None,
            })
        return {"plan": plan, "delai_minutes": delai, "comptes_rendus": lignes,
                "dernier_recapitulatif_le": plan.cr_recap_le}

    # ------------------------------------------------------------------ lecture : agents sans réponse

    def _plan_du_module(self, plan_id: int, user: User) -> Plan:
        """Plan lisible par le PCO ou le PCF d'un module mobilisé (ou qui l'a été), du territoire du plan."""
        plan = self.repo.get(plan_id)
        if plan is None:
            raise NotFoundError("Plan introuvable.")
        if user.role_code not in (RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE) or user.module_id is None:
            raise PermissionDeniedError("Les agents sans réponse sont réservés au PCO et au PCF de leur module.")
        if user.territoire_id not in self.points._territoires_module(plan):
            raise NotFoundError("Plan introuvable.")
        if not self.points._mobilise(plan, user.module_id, actif_seulement=False):
            raise PermissionDeniedError("Votre module n'est pas mobilisé sur ce plan.")
        return plan

    def _sans_reponse(self, plan: Plan, user: User) -> list[Participation]:
        """Appels de son module encore sans réponse : tous pour le PCF, ceux de ses agents pour le PCO."""
        rows = self.db.scalars(select(Participation).where(
            Participation.plan_id == plan.id, Participation.module_id == user.module_id,
            Participation.etat == "appele"))
        appels = list(rows)
        if user.role_code == RoleCode.RESPONSABLE_MODULE:
            appels = [p for p in appels if any(u.id == user.id for u in self.pco_de_agent(p))]
        return sorted(appels, key=lambda p: (_aware(p.appele_le), p.agent.nom_complet))

    def agents(self, plan_id: int, user: User, now: datetime | None = None) -> dict:
        now = now or _now()
        plan = self._plan_du_module(plan_id, user)
        with atomic(self.db):
            delai = self.delais()[1]
        lignes = []
        for p in self._sans_reponse(plan, user):
            minutes = _minutes(p.appele_le, now)
            lignes.append({"participation": p, "minutes": minutes, "en_retard": minutes >= delai})
        return {
            "plan": plan,
            "delai_minutes": delai,
            "relance_minutes": RELANCE_PCO_MINUTES,
            "peut_relancer": plan.actif and user.role_code == RoleCode.RESPONSABLE_MODULE,
            "agents": lignes,
        }

    # ------------------------------------------------------------------ relance par le PCO

    def relancer(
        self, plan_id: int, pco: User, participation_ids: list[int], message_code: str, precision: str = "",
        now: datetime | None = None,
    ) -> dict:
        """Le PCO relance ses agents sans réponse (message prédéfini, précision dictée). Renvoie les comptes."""
        now = now or _now()
        plan = self._plan_du_module(plan_id, pco)
        if pco.role_code != RoleCode.RESPONSABLE_MODULE:
            raise PermissionDeniedError("Seul le PCO du module relance ses agents.")
        if not plan.actif:
            raise ConflictError(f"Le plan {plan.reference} est levé : plus de relance.")
        if message_code not in MESSAGES_RELANCE:
            raise BusinessRuleError("Choisissez un message dans la liste.")
        precision = (precision or "").strip()
        if len(precision) > PRECISION_RELANCE_MAX:
            raise BusinessRuleError(f"La précision ne dépasse pas {PRECISION_RELANCE_MAX} caractères.")
        if message_code == "autre" and len(precision) < PRECISION_RELANCE_MIN:
            raise BusinessRuleError("Précisez le message (dictez-le ou écrivez-le).")
        ids = list(dict.fromkeys(participation_ids))
        if not ids or len(ids) > RELANCE_AGENTS_MAX:
            raise BusinessRuleError("Choisissez au moins un agent à relancer.")
        with atomic(self.db):
            # Les appels de ses agents sur ce plan, quel que soit leur état (une réponse a pu arriver entre-temps).
            siens = {
                p.id: p
                for p in self.db.scalars(select(Participation).where(
                    Participation.plan_id == plan.id, Participation.module_id == pco.module_id,
                    Participation.id.in_(ids)))
                if any(u.id == pco.id for u in self.pco_de_agent(p))
            }
            inconnus = [i for i in ids if i not in siens]
            if inconnus:
                raise NotFoundError("Agent introuvable parmi vos agents appelés sur ce plan.")
            ecart = timedelta(minutes=RELANCE_PCO_MINUTES)
            deja = trop_tot = 0
            relances: list[Participation] = []
            for pid in ids:
                p = siens[pid]
                if p.etat != "appele":
                    deja += 1
                    continue
                if p.relance_pco_le is not None and now - _aware(p.relance_pco_le) < ecart:
                    trop_tot += 1
                    continue
                if self._marquer(p, func.coalesce(Participation.relances_pco, 0) == (p.relances_pco or 0),
                                 relance_pco_le=now, relances_pco=(p.relances_pco or 0) + 1):
                    relances.append(p)
                else:
                    deja += 1
            if not relances:
                raise ConflictError(
                    "Aucun agent relancé : ils ont déjà répondu ou viennent d'être relancés "
                    f"(une relance toutes les {RELANCE_PCO_MINUTES} min au plus)."
                )
            texte = MESSAGES_RELANCE[message_code] if message_code != "autre" else ""
            corps = " ".join(x for x in (texte, precision) if x)
            for p in relances:
                notifier(
                    self.db, [p.agent], Evenement.RELANCE_APPEL,
                    f"Relance de votre PCO — {plan.libelle} : {corps}",
                    "participation", p.id, exercice=plan.exercice,
                )
            journaliser(self.db, pco, "APPELS_RELANCES", "plan", plan.id, module=pco.module.numero,
                        agents=len(relances), message=message_code, precision=bool(precision))
        return {"relances": len(relances), "deja_repondu": deja, "trop_recents": trop_tot}

    # ------------------------------------------------------------------ tâche périodique

    def rappeler(self, now: datetime | None = None) -> list[tuple[str, int, int]]:
        """Renvoie (genre, plan, détail) pour chaque envoi parvenu à au moins un destinataire :
        (« rappel_compte_rendu », plan, compte rendu), (« recapitulatif », plan, nombre de modules),
        (« rappel_agent », plan, participation), (« agents_sans_reponse », plan, numéro du module)."""
        now = now or _now()
        envoyes: list[tuple[str, int, int]] = []
        with atomic(self.db):
            delai_cr, delai_appel = self.delais()
            for plan in self.repo.actives():
                envoyes += self._comptes_rendus_en_retard(plan, timedelta(minutes=delai_cr), now)
                envoyes += self._appels_sans_reponse(plan, timedelta(minutes=delai_appel), now)
            self.db.flush()
        return envoyes

    def _marquer(self, objet, condition, **valeurs) -> bool:
        """Mise à jour conditionnelle (participation ou compte rendu) : vrai seulement si l'état attendu est toujours
        en base (pas de réponse ni de remise entre-temps, pas déjà rappelé par un autre passage)."""
        modele = type(objet)
        etat = Participation.etat == "appele" if modele is Participation else CompteRenduModule.etat == "a_rediger"
        resultat = self.db.execute(
            update(modele).where(modele.id == objet.id, etat, condition).values(**valeurs)
            .execution_options(synchronize_session=False)
        )
        if resultat.rowcount != 1:
            self.db.expire(objet)
            return False
        for cle, valeur in valeurs.items():
            set_committed_value(objet, cle, valeur)
        return True

    def _comptes_rendus_en_retard(self, plan: Plan, delai: timedelta, now: datetime) -> list[tuple[str, int, int]]:
        envoyes: list[tuple[str, int, int]] = []
        ouverts = [cr for cr in self._comptes_rendus_ouverts(plan) if suit_le_delai(cr)]
        if not ouverts:
            return envoyes
        pcfs = self.rapports._pcfs(plan)
        minutes_delai = int(delai.total_seconds() // 60)
        for cr in ouverts:
            ecoule = now - _aware(cr.demande_le)
            if ecoule < delai:
                continue
            if cr.rappel_le is not None and now - _aware(cr.rappel_le) < delai:
                continue
            pcf = pcfs.get(cr.module_id)
            if pcf is None:
                continue  # aucun PCF : l'autorité le saura par le récapitulatif ; rien n'est compté
            numero = (cr.rappels or 0) + 1
            if not self._marquer(cr, func.coalesce(CompteRenduModule.rappels, 0) == numero - 1,
                                 rappel_le=now, rappels=numero):
                continue
            minutes = int(ecoule.total_seconds() // 60)
            notifier(
                self.db, [pcf], Evenement.RAPPEL_COMPTE_RENDU,
                f"Rappel n° {numero} — {plan.libelle} : le compte rendu du module {cr.module.numero} pour la "
                f"{_PHASE_NOM.get(cr.phase, cr.phase)} n'est pas remis (demandé il y a {duree(minutes)}). "
                "Rédigez-le et remettez-le : le plan ne peut pas être levé sans lui.",
                "compte_rendu", cr.id, exercice=plan.exercice,
            )
            journaliser(self.db, None, "COMPTE_RENDU_RAPPEL", "compte_rendu", cr.id, plan=plan.id, phase=cr.phase,
                        module=cr.module.numero, rappel=numero, minutes=minutes)
            envoyes.append(("rappel_compte_rendu", plan.id, cr.id))

        # Récapitulatif à l'autorité : les comptes rendus non remis depuis deux délais (le PCF a été rappelé, ou n'a
        # pas pu l'être faute de compte), au plus un récapitulatif par délai.
        retards = [cr for cr in ouverts if now - _aware(cr.demande_le) >= 2 * delai]
        dernier = _aware(plan.cr_recap_le) if plan.cr_recap_le else None
        if not retards or (dernier is not None and now - dernier < delai):
            return envoyes
        parties = []
        for cr in retards:
            partie = (f"module {cr.module.numero} ({cr.module.nom}), {_PHASE_NOM.get(cr.phase, cr.phase)}, demandé il "
                      f"y a {duree(_minutes(cr.demande_le, now))}")
            if cr.module_id not in pcfs:
                partie += ", aucun PCF sur le territoire : créez son compte"
            elif cr.rappels:
                partie += f", {cr.rappels} rappel(s) au PCF"
            parties.append(partie)
        if notifier(
            self.db, autorites_crise(self.db, plan.territoire), Evenement.COMPTES_RENDUS_EN_RETARD,
            f"{plan.libelle} : {len(retards)} compte(s) rendu(s) des modules en retard (délai de "
            f"{duree(minutes_delai)}) — " + " ; ".join(parties) + ". Le plan ne peut pas être levé sans eux.",
            "plan", plan.id, exercice=plan.exercice,
        ):
            plan.cr_recap_le = now
            journaliser(self.db, None, "COMPTES_RENDUS_EN_RETARD", "plan", plan.id,
                        modules=sorted({cr.module.numero for cr in retards}),
                        comptes_rendus=[{"module": cr.module.numero, "phase": cr.phase} for cr in retards])
            envoyes.append(("recapitulatif", plan.id, len(retards)))
        return envoyes

    def _appels_sans_reponse(self, plan: Plan, delai: timedelta, now: datetime) -> list[tuple[str, int, int]]:
        envoyes: list[tuple[str, int, int]] = []
        appels = [
            p for p in self.db.scalars(select(Participation).where(
                Participation.plan_id == plan.id, Participation.etat == "appele").order_by(Participation.id))
            if now - _aware(p.appele_le) >= delai
        ]
        minutes_delai = int(delai.total_seconds() // 60)
        # Rappel à l'agent, une fois par appel.
        for p in appels:
            if p.rappel_agent_le is not None:
                continue
            if not self._marquer(p, Participation.rappel_agent_le.is_(None), rappel_agent_le=now):
                continue
            if notifier(
                self.db, [p.agent], Evenement.RAPPEL_APPEL,
                f"Rappel — {plan.libelle} : vous n'avez pas répondu à l'appel depuis "
                f"{duree(_minutes(p.appele_le, now))}. Confirmez votre participation ou indiquez que vous êtes "
                "indisponible.",
                "participation", p.id, exercice=plan.exercice,
            ):
                envoyes.append(("rappel_agent", plan.id, p.id))
        # Signalement au PCO de leur module : une liste par PCO, chaque appel une seule fois. Sans PCO joignable, rien
        # n'est noté et on réessaie au passage suivant.
        groupes: dict[tuple[int, tuple[int, ...]], tuple[list[User], list[Participation]]] = {}
        for p in appels:
            if p.pco_prevenu_le is not None or p.etat != "appele":
                continue
            pco = self.pco_de_agent(p)
            if not pco:
                continue
            cle = (p.module_id, tuple(sorted(u.id for u in pco)))
            groupes.setdefault(cle, (pco, []))[1].append(p)
        for (_, _), (pco, liste) in groupes.items():
            notes = [p for p in liste if self._marquer(p, Participation.pco_prevenu_le.is_(None), pco_prevenu_le=now)]
            if not notes:
                continue
            module = notes[0].module
            noms = ", ".join(sorted(p.agent.nom_complet for p in notes))
            notifier(
                self.db, pco, Evenement.APPELS_SANS_REPONSE,
                f"{plan.libelle} : {len(notes)} agent(s) du module {module.numero} sans réponse à l'appel depuis plus "
                f"de {duree(minutes_delai)} — {noms}. Relancez-les depuis « Agents sans réponse ».",
                "plan", plan.id, exercice=plan.exercice,
            )
            territoires = sorted({p.agent.territoire.nom for p in notes if p.agent.territoire is not None})
            journaliser(self.db, None, "APPELS_SANS_REPONSE", "plan", plan.id, module=module.numero,
                        agents=len(notes), minutes=minutes_delai, territoires=territoires)
            envoyes.append(("agents_sans_reponse", plan.id, module.numero))
        return envoyes


__all__ = ["DELAI_APPEL", "DELAI_COMPTE_RENDU", "MESSAGES_RELANCE", "RELANCE_PCO_MINUTES", "RappelService", "duree"]
