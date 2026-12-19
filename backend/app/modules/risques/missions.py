"""Missions de surveillance d'une zone (OC-12 C3, D29) : le PCO envoie ses agents sur une zone surveillée ou interdite.

Choix de l'application (aucun texte ne décrit ce circuit) :

- envoie des agents : le PCO (responsable de module) de la Protection civile (module 1) ou du module 2 « Sécurité et
  ordre public » dont le territoire porte la zone (`SurveillanceZoneService.peut_envoyer_agents`), sur une zone en
  service surveillée ou interdite ;
- agents : comptes réels, rôle agent, actifs, de son module et de son territoire (même règle que les interventions),
  disponibles, et sans aucune mission ouverte (zone ou intervention : une mission à la fois, `occupation.py`) ;
  1 à 20 par envoi ;
- mission prédéfinie (`MISSIONS_ZONE`) permise pour l'état de la zone (« Interdire l'accès » seulement sur une zone
  interdite), consigne dictée facultative (1 000 caractères au plus) ; une ligne par agent ;
- l'agent la voit dans « Mes tâches » avec la carte de la zone, la passe en cours puis faite (sans retour en arrière)
  et envoie des comptes rendus : constat prédéfini (`CONSTATS_MISSION_ZONE`) et précision dictée ; « faite » exige un
  constat ;
- notifications : chaque agent envoyé ; le PCO qui a envoyé la mission à chaque compte rendu ou mission faite ; l'agent
  quand sa mission est annulée (la zone est revenue à l'état normal, voir `surveillance.py`) ;
- lecture : l'agent ses missions ; le PCO et le PCF de la Protection civile et du module 2 dont le territoire concerne
  la zone, les missions de leur module dont l'agent est dans leur territoire (ou qu'ils ont envoyées) ;
- tout est journalisé. Pas d'exercice : les zones n'en portent pas. Pas d'envoi différé hors ligne (en ligne seulement).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.risques.models import (
    AGENTS_PAR_ENVOI_MAX,
    COMPTE_RENDU_MISSION_MAX,
    CONSIGNE_MISSION_MAX,
    CONSTATS_MISSION_ZONE,
    ETATS_MISSION_OUVERTS,
    ETATS_MISSION_ZONE,
    ETATS_SURVEILLANCE,
    MISSIONS_ZONE,
    MissionZone,
    ZoneRisque,
)
from app.modules.risques.occupation import MESSAGE_OCCUPE, agents_occupes
from app.modules.risques.surveillance import SurveillanceZoneService

LIMITE_MISSIONS = 200


def libelle_mission(code: str) -> str:
    return MISSIONS_ZONE[code][0] if code in MISSIONS_ZONE else code


class MissionZoneService:
    def __init__(self, db: Session):
        self.db = db
        self.surveillance = SurveillanceZoneService(db)
        self.users = UserRepository(db)

    # ------------------------------------------------------------------ PCO : agents et envoi

    def _zone_pour_envoi(self, zone_id: int, user: User) -> ZoneRisque:
        zone = self.surveillance.zones.get_for(zone_id, user)
        if not self.surveillance.peut_envoyer_agents(user, zone):
            raise PermissionDeniedError(
                "Seul le PCO de la Protection civile ou du module 2 du territoire de la zone y envoie des agents, "
                "et seulement sur une zone surveillée ou interdite."
            )
        return zone

    def _occupes(self, agent_ids: set[int]) -> set[int]:
        """Agents qui ont déjà une mission ouverte, sur n'importe quelle zone ou intervention (une à la fois)."""
        # Lot 1 : une zone est toujours réelle ; une tâche d'exercice ne rend pas l'agent indisponible pour elle.
        return agents_occupes(self.db, agent_ids, pour_exercice=False)

    def agents(self, zone_id: int, user: User) -> list[tuple[User, bool]]:
        """Agents du module et du territoire du PCO, avec « déjà en mission sur cette zone »."""
        zone = self._zone_pour_envoi(zone_id, user)
        agents = self.users.active({RoleCode.AGENT_MODULE}, {user.module_id}, {user.territoire_id})
        occupes = self._occupes({a.id for a in agents})
        return [(a, a.id in occupes) for a in agents]

    def envoyer(self, zone_id: int, user: User, code: str, agent_ids: list[int], consigne: str | None) -> list[MissionZone]:
        zone = self._zone_pour_envoi(zone_id, user)
        # L1 : un module mobilisé « en attente » sur un plan réel du territoire n'envoie pas d'agents sur le terrain.
        from app.modules.plans.engagement import EngagementService

        EngagementService(self.db).exiger_engage(user.module_id, zone.territoire, zone.type_code)
        entree = MISSIONS_ZONE.get(code)
        if entree is None:
            raise BusinessRuleError("Mission inconnue : choisissez-la dans la liste.")
        libelle, etats = entree
        if zone.etat_surveillance not in etats:
            raise BusinessRuleError(
                f"La mission « {libelle} » ne convient pas à une zone « {ETATS_SURVEILLANCE[zone.etat_surveillance]} »."
            )
        texte = (consigne or "").strip() or None
        if texte is not None and len(texte) > CONSIGNE_MISSION_MAX:
            raise BusinessRuleError(f"La consigne ne doit pas dépasser {CONSIGNE_MISSION_MAX} caractères.")
        ids = list(dict.fromkeys(agent_ids))
        if not ids:
            raise BusinessRuleError("Choisissez au moins un agent.")
        if len(ids) > AGENTS_PAR_ENVOI_MAX:
            raise BusinessRuleError(f"{AGENTS_PAR_ENVOI_MAX} agents au plus par envoi.")
        occupes = self._occupes(set(ids))
        agents: list[User] = []
        for agent_id in ids:
            agent = self.users.get(agent_id)
            if (
                agent is None
                or not agent.actif
                or agent.role_code != RoleCode.AGENT_MODULE
                or agent.module_id != user.module_id
                or agent.territoire_id != user.territoire_id
            ):
                raise BusinessRuleError("Chaque agent doit appartenir à votre module et à votre territoire.")
            if not agent.disponible:
                raise BusinessRuleError(f"{agent.nom_complet} n'est pas disponible.")
            if agent.id in occupes:
                raise ConflictError(MESSAGE_OCCUPE.format(nom=agent.nom_complet))
            agents.append(agent)
        maintenant = datetime.now(UTC)
        territoire = zone.territoire
        with atomic(self.db):
            # Verrou de la zone d'abord (UPDATE conditionnel sur l'état lu : sous PostgreSQL, la ligne reste verrouillée
            # jusqu'à la fin de la transaction ; SQLite n'admet qu'une écriture à la fois). Deux envois simultanés
            # passent l'un après l'autre et le second relit les agents occupés ; une zone qui vient de changer d'état
            # (revenue à l'état normal, retirée) ne reçoit pas de mission.
            zones = ZoneRisque.__table__
            verrou = self.db.execute(
                update(zones).where(
                    zones.c.id == zone.id, zones.c.actif.is_(True), zones.c.etat_surveillance == zone.etat_surveillance,
                ).values(etat_surveillance=zones.c.etat_surveillance, modifie_le=zones.c.modifie_le)
            )
            if verrou.rowcount != 1:
                raise ConflictError("La zone vient de changer d'état ou d'être retirée : rechargez avant d'envoyer.")
            occupes = self._occupes({a.id for a in agents})
            for agent in agents:
                if agent.id in occupes:
                    raise ConflictError(MESSAGE_OCCUPE.format(nom=agent.nom_complet))
            missions = []
            for agent in agents:
                mission = MissionZone(
                    zone_id=zone.id, module_id=user.module_id, emetteur_id=user.id, agent_id=agent.id, code=code,
                    consigne=texte, etat="a_faire", cree_le=maintenant,
                )
                self.db.add(mission)
                missions.append(mission)
            self.db.flush()
            for mission, agent in zip(missions, agents):
                notifier(
                    self.db, [agent], Evenement.MISSION_ZONE,
                    f"Mission : {libelle.lower()} — zone « {zone.libelle} » ({territoire.nom}, "
                    f"{ETATS_SURVEILLANCE[zone.etat_surveillance].lower()}). Envoyé par {user.nom_complet}.",
                    "mission_zone", mission.id,
                )
            journaliser(
                self.db, user, "MISSION_ZONE_ENVOYEE", "zone_risque", zone.id,
                libelle=zone.libelle, mission=code, agents=[a.id for a in agents], missions=[m.id for m in missions],
                consigne=bool(texte),
            )
        for mission in missions:
            self.db.refresh(mission)
        return missions

    # ------------------------------------------------------------------ lecture

    def de_la_zone(self, zone_id: int, user: User) -> list[MissionZone]:
        """Missions de la zone que le compte suit : celles de son module dont l'agent est dans son territoire, ou
        qu'il a envoyées."""
        zone = self.surveillance.zone_lisible(zone_id, user)
        if not self.surveillance.peut_suivre_missions(user, zone):
            raise PermissionDeniedError(
                "Les missions d'une zone se suivent par la Protection civile et le module 2 du territoire de la zone."
            )
        couverts = self.surveillance._couverts_par(user)
        rows = self.db.scalars(
            select(MissionZone).where(MissionZone.zone_id == zone.id, MissionZone.module_id == user.module_id)
            .order_by(MissionZone.id.desc())
        )
        return [m for m in rows if m.emetteur_id == user.id or m.agent.territoire_id in couverts][:LIMITE_MISSIONS]

    def miennes(self, agent: User, limit: int | None = None, offset: int = 0) -> list[MissionZone]:
        """Missions de l'agent : ouvertes d'abord, puis les plus récentes."""
        rows = list(self.db.scalars(
            select(MissionZone).where(MissionZone.agent_id == agent.id).order_by(MissionZone.id.desc())
        ))
        rows.sort(key=lambda m: m.etat not in ETATS_MISSION_OUVERTS)
        return rows if limit is None else rows[offset:offset + limit]

    # ------------------------------------------------------------------ agent : avancement et compte rendu

    def maj(
        self, mission_id: int, agent: User, etat: str | None, constat: str | None, precision: str | None
    ) -> MissionZone:
        mission = self.db.get(MissionZone, mission_id)
        if mission is None or mission.agent_id != agent.id:
            raise NotFoundError("Mission introuvable.")
        if not mission.ouverte:
            raise ConflictError("Refusé : cette mission est terminée ou annulée.")
        if etat is not None:
            if etat not in ETATS_MISSION_ZONE:
                raise BusinessRuleError("État inconnu : a_faire, en_cours ou faite.")
            if ETATS_MISSION_ZONE.index(etat) <= ETATS_MISSION_ZONE.index(mission.etat):
                raise ConflictError("Refusé : une mission ne revient pas en arrière.")
        if constat is not None and constat not in CONSTATS_MISSION_ZONE:
            raise BusinessRuleError("Constat inconnu : choisissez-le dans la liste.")
        texte = (precision or "").strip() or None
        if texte is not None and len(texte) > COMPTE_RENDU_MISSION_MAX:
            raise BusinessRuleError(f"Le compte rendu ne doit pas dépasser {COMPTE_RENDU_MISSION_MAX} caractères.")
        if texte is not None and constat is None:
            raise BusinessRuleError("Choisissez d'abord le constat du compte rendu.")
        if etat is None and constat is None:
            raise BusinessRuleError("Rien à enregistrer : choisissez l'étape ou le constat.")
        if etat == "faite" and constat is None and mission.constat is None:
            raise BusinessRuleError("Envoyez un compte rendu (constat) pour terminer la mission.")
        maintenant = datetime.now(UTC)
        zone = mission.zone
        with atomic(self.db):
            # Verrou de la mission d'abord : UPDATE conditionnel sur l'état lu. Si la mission a été annulée (zone
            # revenue à l'état normal) ou a avancé entre la lecture et l'écriture, rien n'est écrit (409) : une mission
            # annulée ne se rouvre pas.
            table = MissionZone.__table__
            verrou = self.db.execute(
                update(table).where(table.c.id == mission.id, table.c.etat == mission.etat).values(etat=table.c.etat)
            )
            if verrou.rowcount != 1:
                raise ConflictError("Refusé : cette mission vient d'être modifiée ou annulée. Rechargez.")
            if etat is not None:
                mission.etat = etat
                mission.etat_le = maintenant
            if constat is not None:
                mission.constat = constat
                mission.compte_rendu = texte
                mission.compte_rendu_le = maintenant
            if constat is not None or etat == "faite":
                resume = CONSTATS_MISSION_ZONE[mission.constat] if mission.constat else ""
                debut = "Mission faite" if etat == "faite" else "Compte rendu"
                notifier(
                    self.db, [mission.emetteur], Evenement.MISSION_ZONE_COMPTE_RENDU,
                    f"{debut} — {libelle_mission(mission.code).lower()}, zone « {zone.libelle} », par "
                    f"{agent.nom_complet} : {resume}" + (f". {texte[:160]}" if texte else "."),
                    "zone_risque", zone.id,
                )
            journaliser(
                self.db, agent, "MISSION_ZONE_MAJ", "mission_zone", mission.id,
                zone=zone.id, etat=mission.etat, constat=constat, compte_rendu=bool(texte),
            )
        self.db.refresh(mission)
        return mission
