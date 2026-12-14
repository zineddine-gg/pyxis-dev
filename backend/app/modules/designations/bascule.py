"""Bascule automatique des désignations à l'échéance du semestre (OC-10 : D13 EQ02-349, D14 EQ02-350).

Une seule fonction, `CycleService.appliquer()`, idempotente : au démarrage de l'API, toutes les minutes (tâche de fond)
et par le bouton du mode démonstration. Elle :
0. reprend les comptes de module qui n'ont pas encore de désignation (jamais de perte de droits) ;
1. au tout premier passage (mise en service), note le semestre en cours et s'arrête : personne n'est « en retard »
   pour un semestre commencé avant la règle, rien n'est reconduit ;
2. retire les désignations prévues d'un semestre déjà passé ;
3. pour chaque unité (module, territoire) : les désignations prévues du nouveau semestre entrent en vigueur, les
   anciennes se terminent ; un groupe (directeur, suppléants, agents) sans aucune désignation prévue est reconduit
   (personne ne perd ses droits par oubli) ; une unité couverte par un plan déclenché garde son équipe jusqu'à la
   levée (bascule reportée, signalée, même pour un territoire sans équipe : son plan non remis est constaté après la
   levée) ; un agent dont le compte est dans une commune couverte par un plan déclenché garde son rôle jusqu'à la
   levée ; une bascule faite après l'échéance date les fins et les débuts du jour où elle se fait ;
4. met en vigueur le plan ORSEC approuvé pour le nouveau semestre, rattache au nouveau semestre un plan encore en
   rédaction (rien n'est perdu), signale chaque plan non remis à l'échéance (sans inventer de sanction) ;
5. rappelle au secrétaire général, un mois et demi avant l'échéance, de préparer le semestre suivant.
Chaque avis (rappel, retard, reconduction, bascule reportée) n'est créé qu'une fois (clé unique en base).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import ROLES_MODULE, RoleCode
from app.core.database import atomic
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.designations import horloge
from app.modules.designations import periodes as calc
from app.modules.designations.models import ETATS_ACTIFS, ETATS_OCCUPANTS, AvisPeriode, Designation, Periode
from app.modules.designations.service import (
    AGENT,
    DIRECTEUR,
    SUPPLEANT,
    SUPPLEANTS_MAX,
    DesignationService,
    admins_de,
    de,
    de_unite,
    libelle_designation,
    nom_unite,
)
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire

log = logging.getLogger("cadm.cycle")
GROUPES = (DIRECTEUR, SUPPLEANT, AGENT)
_ETATS_PLAN_REMIS = ("approuve", "en_vigueur")


def _now() -> datetime:
    return datetime.now(UTC)


def _jj(d) -> str:
    return calc.jj_mm_aaaa(d)


class CycleService:
    def __init__(self, db: Session):
        self.db = db
        self.designations = DesignationService(db)
        self.users = UserRepository(db)

    # ------------------------------------------------------------------ outils

    def _avis(self, type_: str, periode: Periode, territoire: Territoire, message: str,
              modules: list[int] | None = None) -> AvisPeriode | None:
        """Crée l'avis s'il n'existe pas encore (un seul par type, semestre et territoire) ; None s'il existait."""
        cle = f"{type_}:{periode.id}:{territoire.id}"
        cree = horloge._inserer_sans_doublon(self.db, AvisPeriode, {
            "periode_id": periode.id, "territoire_id": territoire.id, "modules": modules or [], "type": type_,
            "cle": cle, "message": message, "cree_le": _now(),
        }, ["cle"])
        if not cree:
            return None
        return self.db.scalar(select(AvisPeriode).where(AvisPeriode.cle == cle))

    def _sgs(self, territoire_id: int) -> list[User]:
        return self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={territoire_id})

    def _autorites(self, territoire: Territoire) -> list[User]:
        from app.modules.plans.destinataires import autorites_de

        return autorites_de(self.db, territoire)

    def _destinataires(self, territoire: Territoire) -> list[User]:
        """SG du territoire, autorité (P/APC ou wali) et administrateurs de la wilaya."""
        return self._sgs(territoire.id) + self._autorites(territoire) + admins_de(self.db, territoire)

    # ------------------------------------------------------------------ reprise des comptes existants (§7.2)

    def reprendre(self, demarrage: bool = False) -> list[Designation]:
        """Chaque compte de module (actif ou non) sans désignation active reçoit une désignation en vigueur du semestre
        en cours, sur son module et son territoire ; ses droits ne changent pas. Idempotent."""
        roles = sorted(ROLES_MODULE)
        sans = list(self.db.scalars(
            select(User).where(User.role_code.in_(roles), ~User.id.in_(
                select(Designation.compte_id).where(Designation.etat.in_(ETATS_ACTIFS))))
            .order_by(User.id)
        ))
        if not sans:
            return []
        with atomic(self.db):
            horloge.verrouiller_cycle(self.db)
            periode = horloge.periode_en_cours(self.db)
            occupes = set(self.db.scalars(select(Designation.compte_id).where(
                Designation.periode_id == periode.id, Designation.etat.in_(ETATS_OCCUPANTS))))
            modules = {m.id: m for m in self.db.scalars(select(Module))}
            creees = []
            for compte in sans:
                if compte.id in occupes or compte.module_id not in modules or compte.territoire is None:
                    if compte.id not in occupes:
                        log.warning("Reprise impossible pour le compte n° %s : module ou territoire manquant.",
                                    compte.id)
                    continue
                # Commune retirée (communes de test désactivées) : pas de reprise, sinon ses désignations seraient
                # reconduites et signalées à chaque semestre (t1-donnees-migration-3).
                if not compte.territoire.actif:
                    continue
                # Le profil n'est pas déduit : un ancien compte garde le contrôle des numéros d'avant l'OC-10 (un seul
                # mobile accepté) ; l'administrateur choisit le profil quand il le faut (t1-donnees-migration-4).
                module = modules[compte.module_id]
                d = Designation(
                    periode_id=periode.id, compte_id=compte.id, role_code=compte.role_code, module_id=module.id,
                    territoire_id=compte.territoire_id, etat="en_vigueur", designe_par_id=None, designe_le=_now(),
                    debut_le=periode.debut, nom_complet=compte.nom_complet[:120],
                    libelle=libelle_designation(compte.role_code, module, compte.territoire)[:200],
                )
                self.db.add(d)
                creees.append(d)
            self.db.flush()
            # Signalement (la reprise ne refuse rien) : plus d'un directeur ou plus de deux suppléants dans une unité.
            comptage: dict[tuple, int] = {}
            for d in self.db.scalars(select(Designation).where(
                    Designation.periode_id == periode.id, Designation.etat.in_(ETATS_OCCUPANTS),
                    Designation.role_code.in_((DIRECTEUR, SUPPLEANT)))):
                cle = (d.module_id, d.territoire_id, d.role_code)
                comptage[cle] = comptage.get(cle, 0) + 1
            for d in creees:
                limite = 1 if d.role_code == DIRECTEUR else SUPPLEANTS_MAX if d.role_code == SUPPLEANT else None
                a_verifier = limite is not None and comptage.get((d.module_id, d.territoire_id, d.role_code), 0) > limite
                journaliser(self.db, None, "DESIGNATION_REPRISE", "designation", d.id, compte=d.compte_id,
                            role=d.role_code, periode=periode.libelle, a_verifier=a_verifier or None)
        if creees and not demarrage:
            log.warning("Reprise hors démarrage : %d compte(s) de module sans désignation (chemin à vérifier).", len(creees))
        return creees

    # ------------------------------------------------------------------ bascule (§3)

    def appliquer(self, demarrage: bool = False) -> dict:
        """Applique le semestre en cours ; renvoie le rapport de bascule (aussi montré par le bouton démo)."""
        self.reprendre(demarrage)
        rapport: dict = {
            "aujourdhui": None, "periode": None, "premier_passage": False, "change": False,
            "entrees_en_vigueur": [], "terminees": 0, "reconduites": 0, "reconductions": [], "bascules_reportees": [],
            "retirees": 0, "plans_en_vigueur": [], "plans_reportes": [], "plans_archives": [], "retards": [],
            "rappels": [], "agents_avec_tache": [], "non_reconduits": [], "agents_maintenus": [],
        }
        with atomic(self.db):
            cycle = horloge.verrouiller_cycle(self.db)
            P = horloge.periode_en_cours(self.db)
            aujourdhui = horloge.aujourdhui(self.db)
            rapport["aujourdhui"] = aujourdhui.isoformat()
            rapport["periode"] = P.libelle
            if cycle.periode_initiale_id is None:
                cycle.periode_initiale_id = cycle.periode_appliquee_id = P.id
                rapport["premier_passage"] = True
                self.db.flush()
                rapport["rappels"] = self._rappels()
                journaliser(self.db, None, "CYCLE_MIS_EN_SERVICE", "periode", P.id, periode=P.libelle)
                return rapport
            initiale = self.db.get(Periode, cycle.periode_initiale_id)
            reportees_ouvertes = self.db.scalar(select(AvisPeriode.id).where(
                AvisPeriode.type == "bascule_reportee", AvisPeriode.regle_le.is_(None)).limit(1)) is not None
            prevues_p = self.db.scalar(select(Designation.id).where(
                Designation.periode_id == P.id, Designation.etat == "prevue").limit(1)) is not None
            anciennes_actives = self.db.scalar(
                select(Designation.id).join(Periode, Designation.periode_id == Periode.id)
                .where(Designation.etat.in_(ETATS_ACTIFS), Periode.debut < P.debut).limit(1)) is not None
            nouveau = cycle.periode_appliquee_id != P.id
            bascule = nouveau or prevues_p or reportees_ouvertes or anciennes_actives
            bloques = self.designations.territoires_bloques()
            debloques: set[int] = set()
            if bascule:
                debloques = self._basculer(P, aujourdhui, bloques, rapport, nouveau)
            self._plans(P, bloques, rapport)
            if bascule:
                self._redacteurs(P, bloques)
            # Retards : constatés au passage qui bascule (territoires avec un SG à ce moment), et pour un territoire
            # dont la bascule était reportée, au passage qui suit la levée. Jamais pour le semestre de mise en service.
            if (initiale is None or P.debut > initiale.debut) and (nouveau or debloques):
                self._retards(P, bloques, rapport, None if nouveau else debloques)
            rapport["rappels"] = self._rappels()
            cycle.periode_appliquee_id = P.id
            changements = (rapport["entrees_en_vigueur"] or rapport["terminees"] or rapport["reconduites"]
                           or rapport["retirees"] or rapport["plans_en_vigueur"] or rapport["plans_reportes"]
                           or rapport["plans_archives"] or debloques)
            if nouveau or changements:
                rapport["change"] = True
                cycle.derniere_bascule_le = _now()
                journaliser(
                    self.db, None, "BASCULE_SEMESTRE", "periode", P.id, periode=P.libelle, date=aujourdhui.isoformat(),
                    entrees=len(rapport["entrees_en_vigueur"]), terminees=rapport["terminees"],
                    reconduites=rapport["reconduites"], reportees=rapport["bascules_reportees"] or None,
                    retards=rapport["retards"] or None,
                )
        return rapport

    def _basculer(self, P: Periode, aujourdhui, bloques: set[int], rapport: dict, nouveau: bool = False) -> set[int]:
        db = self.db
        # Date d'effet : la bascule faite après l'échéance (levée d'un plan, serveur arrêté) date les fins et les
        # débuts du jour où elle se fait ; l'ancienne équipe a gardé ses droits jusque-là.
        effet = max(aujourdhui, P.debut)
        # 2. Désignations prévues d'un semestre déjà passé (serveur arrêté plus d'un semestre, ou bascule reportée sur
        # deux échéances) : retirées, et la personne et le secrétaire général en sont prévenus (t1-bascule-temps-2).
        for d in list(db.scalars(select(Designation).join(Periode, Designation.periode_id == Periode.id).where(
                Designation.etat == "prevue", Periode.debut < P.debut))):
            d.etat = "retiree"
            d.motif_fin = "Période passée sans entrée en vigueur"
            rapport["retirees"] += 1
            notifier(db, [d.compte] + self._sgs(d.territoire_id), Evenement.DESIGNATION,
                     f"{d.nom_complet} : la désignation prévue « {d.libelle} » pour {d.periode.libelle} n'est jamais "
                     f"entrée en vigueur (semestre passé, bascule reportée) ; elle est retirée. À désigner de nouveau "
                     f"pour {P.libelle} si besoin.", "designation", d.id)
            journaliser(db, None, "DESIGNATION_RETIREE", "designation", d.id, compte=d.compte_id,
                        motif="Période passée sans entrée en vigueur")
        db.flush()

        anciennes_toutes = list(db.scalars(
            select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.etat.in_(ETATS_ACTIFS), Periode.debut < P.debut).order_by(Designation.id)))
        prevues_toutes = list(db.scalars(select(Designation).where(
            Designation.periode_id == P.id, Designation.etat == "prevue").order_by(Designation.id)))
        # 3. Unités concernées, triées par territoire puis par numéro de module.
        unites: dict[tuple[int, int], dict] = {}
        for d in anciennes_toutes + prevues_toutes:
            u = unites.setdefault((d.module_id, d.territoire_id), {"anciennes": [], "nouvelles": [], "module": d.module,
                                                                   "territoire": d.territoire})
            u["nouvelles" if d.periode_id == P.id else "anciennes"].append(d)
        ordre = sorted(unites.items(), key=lambda kv: (kv[1]["territoire"].nom, kv[1]["module"].numero))

        # Groupes (unité, rôle) choisis pour le nouveau semestre : désignations prévues, ou déjà entrées en vigueur
        # à un passage précédent (agent gardé pendant le plan de sa commune, voir plus bas).
        choisis_p = {(d.module_id, d.territoire_id, d.role_code) for d in db.scalars(select(Designation).where(
            Designation.periode_id == P.id, Designation.etat.in_(("prevue", "en_vigueur"))))}

        def garde(d: Designation) -> bool:
            """Agent d'une unité non bloquée (équipe de la wilaya) dont le compte est dans une commune couverte par un
            plan déclenché : appelable par ce plan, il garde son rôle jusqu'à la levée, que son groupe ait été choisi
            ou non pour le nouveau semestre (sinon, désigné d'avance dans sa commune bloquée, il perdait tout rôle en
            pleine crise : t1-bascule-temps-1)."""
            return d.role_code == AGENT and d.compte.territoire_id in bloques

        # Comptes qui gardent une désignation active (unité bloquée, ou agent gardé) : leur nouvelle désignation attend.
        retenus = {d.compte_id for d in anciennes_toutes if d.territoire_id in bloques or garde(d)}
        occupes_p = {d.compte_id for d in db.scalars(select(Designation).where(
            Designation.periode_id == P.id, Designation.etat.in_(ETATS_OCCUPANTS)))}
        touches: dict[int, User] = {}
        avant: dict[int, tuple] = {}
        reconduits_par_territoire: dict[int, dict] = {}
        non_reconduits: dict[int, list[str]] = {}
        # Territoire bloqué → vrai s'il a une équipe maintenue (message de l'avis).
        reportes: dict[int, tuple[Territoire, bool]] = {}
        debloques: set[int] = set()
        for (module_id, territoire_id), u in ordre:
            territoire = u["territoire"]
            if territoire_id in bloques:
                # Toute unité concernée (équipe maintenue ou désignations prévues qui attendent) est signalée.
                equipe = bool(u["anciennes"]) or reportes.get(territoire_id, (territoire, False))[1]
                reportes[territoire_id] = (territoire, equipe)
                continue
            if not territoire.actif:
                # Commune retirée : ses désignations se terminent sans reconduction ni avis (t1-donnees-migration-3).
                for d in u["anciennes"] + u["nouvelles"]:
                    touches.setdefault(d.compte_id, d.compte)
                    avant.setdefault(d.compte_id, (d.compte.role_code, d.compte.module_id))
                    if d.etat in ETATS_ACTIFS:
                        d.etat = "terminee"
                        d.fin_le = effet - timedelta(days=1)
                        rapport["terminees"] += 1
                    else:
                        d.etat = "retiree"
                    d.motif_fin = "Commune retirée"
                db.flush()
                continue
            gardees = [d for d in u["anciennes"] if garde(d)]
            anciennes, nouvelles = [d for d in u["anciennes"] if not garde(d)], u["nouvelles"]
            for d in gardees:
                rapport["agents_maintenus"].append(
                    f"{d.nom_complet} ({d.libelle}) : plan ORSEC déclenché sur {d.compte.territoire.nom}, rôle gardé "
                    f"jusqu'à la levée.")
            for d in anciennes + nouvelles:
                touches.setdefault(d.compte_id, d.compte)
                avant.setdefault(d.compte_id, (d.compte.role_code, d.compte.module_id))
            reconduction_unite = False
            # Reconduction par groupe : un groupe sans désignation choisie garde toute son équipe (C1). Pas de plafond
            # ici : la reprise a pu garder plus de deux suppléants (signalés « à vérifier ») ; personne ne perd ses
            # droits sans décision. Le plafond de deux s'applique aux nouvelles désignations.
            for groupe in GROUPES:
                if (module_id, territoire_id, groupe) in choisis_p:
                    continue
                for ancienne in [d for d in anciennes if d.role_code == groupe]:
                    if ancienne.compte_id in occupes_p:
                        non_reconduits.setdefault(territoire_id, []).append(ancienne.nom_complet)
                        rapport["non_reconduits"].append(
                            f"{ancienne.nom_complet} ({ancienne.libelle}) : déjà désigné(e) ailleurs pour {P.libelle}.")
                        # L'unité perd ce membre sans remplaçant : elle est signalée comme une reconduction
                        # (t1-bascule-temps-4 : sinon un module pouvait se vider sans que personne le sache).
                        reconduction_unite = True
                        continue
                    copie = Designation(
                        periode_id=P.id, compte_id=ancienne.compte_id, role_code=ancienne.role_code,
                        module_id=ancienne.module_id, territoire_id=ancienne.territoire_id, etat="reconduite",
                        designe_par_id=None, designe_le=_now(), debut_le=effet, origine_id=ancienne.id,
                        # Nom du compte au moment de la reconduction (historique « nom de l'époque », t1-donnees-migration-2).
                        nom_complet=ancienne.compte.nom_complet[:120], libelle=ancienne.libelle,
                    )
                    # L'ancienne se termine avant que la copie occupe le semestre (index unique par semestre : pas
                    # de conflit, les semestres diffèrent).
                    db.add(copie)
                    occupes_p.add(ancienne.compte_id)
                    rapport["reconduites"] += 1
                    reconduction_unite = True
            # Les anciennes se terminent (reconduites ou non : la ligne du nouveau semestre prend le relais).
            for ancienne in anciennes:
                ancienne.etat = "terminee"
                ancienne.fin_le = effet - timedelta(days=1)
                ancienne.motif_fin = "Fin du semestre"
                rapport["terminees"] += 1
            for nouvelle in nouvelles:
                if nouvelle.compte_id in retenus:
                    continue
                nouvelle.etat = "en_vigueur"
                nouvelle.debut_le = effet
                rapport["entrees_en_vigueur"].append(f"{nouvelle.nom_complet} — {nouvelle.libelle}")
            if reconduction_unite and not any(d.role_code == DIRECTEUR for d in nouvelles):
                info = reconduits_par_territoire.setdefault(territoire_id, {"territoire": territoire, "modules": []})
                info["modules"].append(u["module"].numero)
            db.flush()
        # 4. Avis de bascule reportée (un par territoire et semestre) ; levée constatée : avis réglé. À l'échéance, un
        # territoire bloqué qui a un secrétaire général est aussi signalé, même sans équipe : son plan non remis sera
        # constaté au passage qui suit la levée (c'est l'avis réglé qui le déclenche).
        if nouveau:
            for sg in self.users.active({RoleCode.SECRETAIRE_GENERAL}):
                t = sg.territoire
                if t is not None and t.type in ("commune", "wilaya") and t.id in bloques:
                    reportes.setdefault(t.id, (t, False))
        for territoire, equipe in sorted(reportes.values(), key=lambda v: v[0].nom):
            if equipe:
                message = (f"{P.libelle} — {nom_unite(territoire)} : un plan ORSEC est déclenché, l'équipe de "
                           f"{self._precedente(P)} reste en place jusqu'à la levée ; la bascule se fera ensuite.")
            else:
                message = (f"{P.libelle} — {nom_unite(territoire)} : un plan ORSEC est déclenché ; la bascule (désignations "
                           f"prévues, constat du plan non remis) se fera après la levée.")
            avis = self._avis("bascule_reportee", P, territoire, message)
            if avis is not None:
                notifier(db, self._destinataires(territoire), Evenement.BASCULE_REPORTEE, avis.message, "periode", P.id)
            rapport["bascules_reportees"].append(territoire.nom)
        for avis in db.scalars(select(AvisPeriode).where(
                AvisPeriode.type == "bascule_reportee", AvisPeriode.regle_le.is_(None))):
            if avis.territoire_id not in reportes and avis.territoire_id not in bloques:
                avis.regle_le = _now()
                debloques.add(avis.territoire_id)
        # Avis de reconduction : un par territoire et semestre.
        for info in reconduits_par_territoire.values():
            territoire, modules = info["territoire"], sorted(info["modules"])
            sgs = self._sgs(territoire.id)
            liste = ", ".join(str(n) for n in modules)
            message = (f"{P.libelle} — {nom_unite(territoire)} : aucun directeur désigné pour le(s) module(s) {liste} ; "
                       f"l'équipe de {self._precedente(P)} est reconduite faute de désignation (sauf les personnes déjà "
                       f"désignées ailleurs). ")
            if non_reconduits.get(territoire.id):
                message += (f"Non reconduit(e)s car déjà désigné(e)s ailleurs : "
                            f"{', '.join(non_reconduits[territoire.id])}. ")
            message += ("Le président de l'APC ou le wali doit désigner les directeurs." if sgs
                        else "Aucun secrétaire général : créez son compte. Le président de l'APC ou le wali désigne les directeurs.")
            avis = self._avis("reconduction", P, territoire, message, modules)
            if avis is not None:
                destinataires = (sgs + self._autorites(territoire) + admins_de(db, territoire)) if sgs else admins_de(db, territoire)
                notifier(db, destinataires, Evenement.RECONDUCTION, message, "periode", P.id)
            rapport["reconductions"].append({"territoire": territoire.nom, "modules": modules})
        db.flush()
        # 6. Droits : une seule fonction ; notification seulement si le rôle change.
        for compte_id, compte in touches.items():
            self.designations.appliquer_droits(compte)
            if (compte.role_code, compte.module_id) == avant[compte_id]:
                continue
            active = self.designations.active_de(compte.id)
            if active is not None:
                texte = f"{P.libelle} : vous êtes désormais {active.libelle}. Vos accès suivent votre nouvelle désignation."
            else:
                texte = (f"Votre désignation de {self._precedente(P)} est terminée : votre compte n'a plus de rôle jusqu'à "
                         f"votre prochaine désignation.")
                if avant[compte_id][0] == AGENT:
                    self._agent_en_tache(compte, rapport)
            notifier(db, [compte], Evenement.BASCULE_SEMESTRE, texte, "periode", P.id)
        return debloques

    def _agent_en_tache(self, compte: User, rapport: dict) -> None:
        """La bascule n'est pas bloquée par une tâche : l'agent est cité et le PCO de l'intervention est prévenu."""
        from app.modules.interventions.models import ACTIVES, AffectationAgent, Intervention

        affectations = self.db.scalars(
            select(AffectationAgent).join(Intervention).where(
                AffectationAgent.agent_id == compte.id, AffectationAgent.etat != "termine", Intervention.etat.in_(ACTIVES))
        ).all()
        if not affectations:
            return
        rapport["agents_avec_tache"].append(compte.nom_complet)
        for a in affectations:
            notifier(self.db, [a.intervention.responsable], Evenement.BASCULE_SEMESTRE,
                     f"{compte.nom_complet} n'est plus agent du module depuis la bascule du semestre : confiez sa tâche "
                     f"à un autre agent.", "intervention", a.intervention_id)

    @staticmethod
    def _precedente(P: Periode) -> str:
        return calc.court(*calc.precedent(P.annee, P.semestre))

    # ------------------------------------------------------------------ plans ORSEC rédigés (§3.4)

    def _plans(self, P: Periode, bloques: set[int], rapport: dict) -> None:
        from app.modules.plans.destinataires import autorites_de
        from app.modules.redaction.models import PlanOrsec
        from app.modules.redaction.service import RedactionService

        db = self.db
        redaction = RedactionService(db)
        # Plans approuvés d'avance, pour ce semestre ou pour un semestre sauté (bascule reportée sur deux échéances,
        # t1-bascule-temps-2) : par territoire, le plus récent entre en vigueur ; les plus anciens sont archivés.
        approuves = list(db.scalars(
            select(PlanOrsec).join(Periode, PlanOrsec.periode_id == Periode.id)
            .where(PlanOrsec.etat == "approuve", Periode.debut <= P.debut)
            .order_by(PlanOrsec.territoire_id, Periode.debut.desc(), PlanOrsec.version.desc())))
        vus: set[int] = set()
        for plan in approuves:
            if plan.territoire_id in bloques:
                continue
            if plan.territoire_id in vus:
                plan.etat = "archive"
                plan.archive_le = _now()
                journaliser(db, None, "PLAN_ORSEC_ARCHIVE", "plan_orsec", plan.id,
                            motif=f"un plan plus récent entre en vigueur pour {P.libelle}")
                continue
            vus.add(plan.territoire_id)
            ancien = redaction._en_vigueur(plan.territoire_id)
            if ancien is not None:
                ancien.etat = "archive"
                ancien.archive_le = _now()
            plan.etat = "en_vigueur"
            plan.en_vigueur_le = _now()
            inscrits = redaction._inscrire_moyens(plan)
            db.flush()
            sgs = self._sgs(plan.territoire_id)
            redacteurs = [f.redacteur for f in plan.fiches if f.redacteur is not None]
            notifier(db, sgs + redacteurs + autorites_de(db, plan.territoire), Evenement.PLAN_APPROUVE,
                     f"{plan.libelle} (arrêté n° {plan.arrete_numero}) entre en vigueur pour {P.libelle}.",
                     "plan_orsec", plan.id)
            journaliser(db, None, "PLAN_ORSEC_EN_VIGUEUR", "plan_orsec", plan.id, periode=P.libelle,
                        archive=ancien.id if ancien else None, moyens_inscrits=inscrits)
            rapport["plans_en_vigueur"].append(plan.territoire.nom)
        # Plans en rédaction ou soumis d'un semestre terminé : archivés si le nouveau semestre a son plan, sinon
        # rattachés au nouveau semestre (le travail continue, rien n'est perdu ; le retard est signalé).
        ouverts = db.scalars(
            select(PlanOrsec).join(Periode, PlanOrsec.periode_id == Periode.id)
            .where(PlanOrsec.etat.in_(("en_redaction", "soumis", "vise_attente")), Periode.debut < P.debut)).all()
        for plan in ouverts:
            if plan.territoire_id in bloques:
                continue
            nouveau = db.scalar(select(PlanOrsec).where(
                PlanOrsec.territoire_id == plan.territoire_id, PlanOrsec.periode_id == P.id,
                PlanOrsec.etat.in_(("approuve", "en_vigueur"))).limit(1))
            if nouveau is not None:
                plan.etat = "archive"
                plan.archive_le = _now()
                journaliser(db, None, "PLAN_ORSEC_ARCHIVE", "plan_orsec", plan.id,
                            motif=f"remplacé par le plan approuvé {de(P.libelle)}")
                rapport["plans_archives"].append(plan.territoire.nom)
            else:
                ancienne = plan.periode_id
                plan.periode_id = P.id
                journaliser(db, None, "PLAN_ORSEC_REPORTE", "plan_orsec", plan.id, periode=P.libelle,
                            ancienne_periode=ancienne, etat=plan.etat)
                rapport["plans_reportes"].append(plan.territoire.nom)
        db.flush()

    def _redacteurs(self, P: Periode, bloques: set[int]) -> None:
        """Fiches à remplir ou à corriger des plans du semestre encore en rédaction (dont ceux rattachés au nouveau
        semestre) : elles vont au directeur en fonction pour ce semestre ; sans directeur, pas de rédacteur."""
        from app.modules.redaction.models import FichePlan, PlanOrsec

        db = self.db
        fiches = db.scalars(
            select(FichePlan).join(PlanOrsec, FichePlan.plan_id == PlanOrsec.id).where(
                PlanOrsec.periode_id == P.id, PlanOrsec.etat == "en_redaction",
                FichePlan.etat.in_(("a_remplir", "a_corriger")))
        ).all()
        for fiche in fiches:
            plan = fiche.plan
            if plan.territoire_id in bloques:
                continue
            directeur = db.scalar(select(Designation).where(
                Designation.role_code == DIRECTEUR, Designation.module_id == fiche.module_id,
                Designation.territoire_id == plan.territoire_id, Designation.periode_id == P.id,
                Designation.etat.in_(ETATS_ACTIFS)).order_by(Designation.id.desc()).limit(1))
            nouveau = directeur.compte if directeur is not None and directeur.compte.actif else None
            if (nouveau.id if nouveau else None) == fiche.redacteur_id:
                continue
            fiche.redacteur_id = nouveau.id if nouveau else None
            if nouveau is not None:
                notifier(db, [nouveau], Evenement.FICHE_DEMANDEE,
                         f"{P.libelle} : vous remplissez désormais la fiche du module {fiche.module.numero} du plan ORSEC "
                         f"en rédaction ({plan.territoire.nom}).", "fiche", fiche.id)
        db.flush()

    # ------------------------------------------------------------------ plan non remis (§5.2)

    def message_retard(self, P: Periode, territoire: Territoire) -> str:
        from app.modules.redaction.models import ETATS_PLAN, PlanOrsec

        plan = self.db.scalar(select(PlanOrsec).where(
            PlanOrsec.territoire_id == territoire.id, PlanOrsec.periode_id == P.id,
            PlanOrsec.etat.in_(("en_redaction", "soumis", "vise_attente"))).order_by(PlanOrsec.version.desc()).limit(1))
        from app.modules.redaction.service import RedactionService

        # Le plan réellement en vigueur (pas forcément celui du semestre précédent), ou aucun (t1-bascule-temps-5).
        en_vigueur = RedactionService(self.db)._en_vigueur(territoire.id)
        if en_vigueur is not None and en_vigueur.periode is not None:
            attente = f"Le plan de S{en_vigueur.periode.semestre} {en_vigueur.periode.annee} reste en vigueur en attendant."
        elif en_vigueur is not None:
            # Plan d'avant l'OC-10, sans semestre : il était en vigueur au semestre précédent.
            attente = f"Le plan de {self._precedente(P)} reste en vigueur en attendant."
        else:
            attente = "Aucun plan ORSEC n'est encore en vigueur pour ce territoire."
        quoi = f"Plan {P.libelle} {de_unite(territoire)}"
        if plan is not None and plan.etat == "soumis" and plan.soumis_le is not None:
            autorite = "le wali" if territoire.type == "wilaya" else "le président de l'APC"
            return (f"{quoi} remis le {_jj(horloge.date_de(plan.soumis_le))}, en attente d'approbation par {autorite}. "
                    f"{attente}")
        if plan is not None and plan.etat == "vise_attente":
            return f"{quoi} approuvé par le président de l'APC, en attente du visa du wali. {attente}"
        etat = ETATS_PLAN.get(plan.etat, plan.etat).lower() if plan is not None else "pas encore ouvert"
        return (f"{quoi} non remis par le secrétaire général à l'échéance du {_jj(P.debut)} (état : {etat}). Le plan doit "
                f"être remis ; la pénalité sera décidée plus tard. {attente}")

    def _retards(self, P: Periode, bloques: set[int], rapport: dict, seulement: set[int] | None = None) -> None:
        from app.modules.redaction.models import PlanOrsec

        db = self.db
        territoires: dict[int, Territoire] = {}
        for sg in self.users.active({RoleCode.SECRETAIRE_GENERAL}):
            if sg.territoire is None or sg.territoire.type not in ("commune", "wilaya"):
                continue
            if seulement is not None and sg.territoire_id not in seulement:
                continue
            territoires.setdefault(sg.territoire_id, sg.territoire)
        for territoire in sorted(territoires.values(), key=lambda t: t.nom):
            if territoire.id in bloques:
                continue
            remis = db.scalar(select(PlanOrsec.id).where(
                PlanOrsec.territoire_id == territoire.id, PlanOrsec.periode_id == P.id,
                PlanOrsec.etat.in_(_ETATS_PLAN_REMIS)).limit(1))
            if remis is not None:
                continue
            message = self.message_retard(P, territoire)
            avis = self._avis("plan_en_retard", P, territoire, message)
            if avis is None:
                continue
            notifier(db, self._destinataires(territoire), Evenement.PLAN_EN_RETARD, message, "periode", P.id)
            rapport["retards"].append(territoire.nom)
        db.flush()

    def regulariser(self, plan, acteur: User | None = None) -> AvisPeriode | None:
        """Plan approuvé après l'échéance : le retard signalé est réglé (mêmes destinataires prévenus)."""
        if plan.periode_id is None:
            return None
        avis = self.db.scalar(select(AvisPeriode).where(
            AvisPeriode.type == "plan_en_retard", AvisPeriode.territoire_id == plan.territoire_id,
            AvisPeriode.periode_id == plan.periode_id, AvisPeriode.regle_le.is_(None)))
        if avis is None:
            return None
        avis.regle_le = _now()
        message = (f"Plan {avis.periode.libelle} {de(plan.territoire.nom)} approuvé le "
                   f"{_jj(horloge.aujourdhui(self.db))} (arrêté n° {plan.arrete_numero}) : le retard signalé est régularisé.")
        notifier(self.db, self._destinataires(plan.territoire), Evenement.PLAN_RETARD_REGULARISE, message,
                 "plan_orsec", plan.id)
        journaliser(self.db, acteur, "PLAN_RETARD_REGULARISE", "plan_orsec", plan.id, periode=avis.periode.libelle)
        return avis

    # ------------------------------------------------------------------ rappel de préparation (§5.1)

    def _rappels(self) -> list[str]:
        db = self.db
        if not horloge.fenetre_ouverte(db):
            return []
        prochaine = horloge.periode_prochaine(db)
        envoyes = []
        par_territoire: dict[int, list[User]] = {}
        for sg in self.users.active({RoleCode.SECRETAIRE_GENERAL}):
            if sg.territoire is not None and sg.territoire.type in ("commune", "wilaya"):
                par_territoire.setdefault(sg.territoire_id, []).append(sg)
        for territoire_id, sgs in sorted(par_territoire.items()):
            territoire = sgs[0].territoire
            message = (f"Préparez {prochaine.libelle} : c'est le moment du plan ORSEC, à rédiger avant le "
                       f"{_jj(prochaine.debut)} (bascule automatique ce jour-là). Le président de l'APC ou le wali désigne les directeurs.")
            avis = self._avis("rappel_preparation", prochaine, territoire, message)
            if avis is None:
                continue
            notifier(db, sgs, Evenement.RAPPEL_PREPARATION, message, "periode", prochaine.id)
            notifier(db, self._autorites(territoire), Evenement.RAPPEL_PREPARATION,
                     f"{prochaine.libelle} se prépare : désignez les directeurs des 13 modules avant le {_jj(prochaine.debut)}.",
                     "periode", prochaine.id)
            envoyes.append(territoire.nom)
        db.flush()
        return envoyes
