"""Rapport de levée (EQ02-140, EQ02-141) et rapport général.

À la levée, l'autorité du plan adresse un rapport détaillé à l'autorité de niveau supérieur (décret n° 19-59,
art. 48) : commune → wali, wilaya → ministre de l'Intérieur, national → Premier ministre (sans compte sur la
plateforme : le ministre, auteur du rapport, le consulte et le transmet).
Suite 13, tâche 103 : le représentant en cours du destinataire reçoit aussi le rapport (`autorites_crise`) ; quand
personne ne peut le recevoir, l'autorité du plan est prévenue que le rapport est « à transmettre par vos canaux » et
note la date de cette transmission (même principe que la mise en alerte, plans/alerte_autorite.py).
Le plan a deux phases : urgence (code « urgence ») puis relèvement (reconstruction). Le PCF de chaque module
engagé dans une phase rédige le compte rendu de son module pour cette phase (actions, ressources humaines et
matérielles engagées, bilan, difficultés). Au passage en relèvement, on demande à la fois le compte rendu
d'urgence (la phase se termine) des modules qui y étaient engagés et le compte rendu de relèvement (rédigé
au fil de la phase) des modules mobilisés pour le relèvement ; un module mobilisé plus tard pendant la
relèvement reçoit le sien à sa mobilisation. Un module qui n'est pas engagé dans une phase (le module 1 en
reconstruction, par exemple) n'a pas de compte rendu pour elle.

Contrôle de la levée (`controle_levee`) : le plan ne se lève qu'une fois tous ces comptes rendus remis, ceux des deux
phases. Un module sans compte de PCF sur le territoire du plan bloque aussi la levée : personne ne pourrait rédiger
son compte rendu, il faut d'abord créer le compte (administration). Le rapport général (rapport de levée et comptes
rendus des deux phases) est donc complet dès la levée ; le secrétaire général du territoire le suit.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.moyens.models import Moyen
from app.modules.organismes.models import Organisme

_TZ_ALGERIE = timezone(timedelta(hours=1))


def _heure_locale(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(_TZ_ALGERIE).strftime("%d/%m/%Y à %Hh%M")

from app.core.access.permissions import NIVEAU_AUTORITE, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, exiger_motif
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.auth.models import User
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.destinataires import au_nom_de, autorites_crise, conduit_crise, delegation_de
from app.modules.plans.historique import a_confirme, lignes_par_module
from app.modules.plans.main_courante import ACTIONS_SUIVI, TITRES, MainCouranteService
from app.modules.plans.models import ORIGINES, DemandeDeclenchement, ModuleMobilise, Plan, PointSituation
from app.modules.plans.points_situation import CHIFFRES
from app.modules.rapports.models import DESTINATAIRE_DU_NIVEAU, CompteRenduModule, RapportLevee
from app.modules.rapports.repository import RapportRepository
from app.modules.redaction.models import PlanOrsec
from app.modules.territoires.repository import TerritoireRepository

# Phases du plan (deux depuis le sprint 5) ; « evaluation » reste lisible dans les rapports levés avant.
PHASES_LIBELLE = {"urgence": "Urgence", "evaluation": "Évaluation et contrôle", "rehabilitation": "Relèvement"}
ORDRE_PHASES = {"urgence": 0, "evaluation": 1, "rehabilitation": 2}
RAISON_LIBELLE = {"limitrophe": "Territoire limitrophe", "niveau_superieur": "Niveau supérieur", "menace": "Menace"}
# OC-13 C4 (D40) : la chronologie du rapport reprend la main courante du plan (même source, mêmes titres), plus la
# demande d'origine et les réponses des agents. Une action sans titre n'y figure pas (jamais de code brut).
ACTION_LIBELLE = TITRES
# OC-13 C1 (D37) : un point par module mobilisé et par intervalle, plus les rappels et les retards, cela fait des
# centaines de lignes sur un plan de deux jours. La chronologie du rapport ne les reprend pas une à une : la section
# « points_situation » en donne le nombre et le dernier point de chaque module.
# OC-13 C5 (D41) : les points envoyés au wali ou au ministre aussi (un par phase et toutes les 6 h) ; la section en
# donne le nombre.
ACTIONS_POINT_SITUATION = ("POINT_SITUATION", "POINT_SITUATION_RAPPEL", "POINT_SITUATION_RETARD", "POINT_SUPERIEUR")
# OC-13 C7 (D43) : un rappel par compte rendu et par délai (plusieurs dizaines sur un long relèvement) ; la chronologie
# du rapport garde les récapitulatifs adressés à l'autorité, la main courante garde tout.
ACTIONS_RAPPEL_COMPTE_RENDU = ("COMPTE_RENDU_RAPPEL",)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _iso(value: datetime | None) -> str | None:
    value = _aware(value)
    return value.isoformat() if value else None


def _minutes(debut: datetime | None, fin: datetime | None) -> int | None:
    debut, fin = _aware(debut), _aware(fin)
    if debut is None or fin is None:
        return None
    return max(0, round((fin - debut).total_seconds() / 60))


class RapportService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = RapportRepository(db)
        self.territoires = TerritoireRepository(db)
        # Suite 4, tâche 30 : modules qui ont un PCF, par territoire, gardés le temps du service (une requête).
        self._modules_pcf: dict[int, set[int]] = {}

    # ------------------------------------------------------------------ création à la levée

    def creer(self, plan: Plan) -> RapportLevee:
        """Appelé dans la transaction de levée ; un seul rapport par plan. La levée n'a lieu qu'une fois les comptes
        rendus des deux phases remis (`controle_levee`) : le rapport général est complet dès sa création."""
        existant = self.repo.of_plan(plan.id)
        if existant is not None:
            return existant
        role = DESTINATAIRE_DU_NIVEAU[plan.niveau]
        destinataire_territoire = plan.territoire.parent if plan.niveau == "commune" else None
        rapport = self.repo.add(
            RapportLevee(
                plan_id=plan.id,
                auteur_id=plan.leve_par_id or plan.declenche_par_id,
                destinataire_role=role,
                destinataire_territoire_id=destinataire_territoire.id if destinataire_territoire else None,
                contenu=self._contenu(plan),
                plan_orsec_id=self.db.scalar(
                    select(PlanOrsec.id).where(PlanOrsec.territoire_id == plan.territoire_id, PlanOrsec.etat == "en_vigueur")
                ),
            )
        )
        self.db.refresh(rapport)
        rapport.contenu = {**rapport.contenu, "reference": rapport.reference, "destinataire": rapport.destinataire_libelle}

        if plan.niveau == "commune" and destinataire_territoire is not None:
            destinataires = autorites_crise(self.db, destinataire_territoire)
        elif plan.niveau == "wilaya":
            national = self.territoires.national()
            destinataires = autorites_crise(self.db, national) if national else []
        else:
            destinataires = []
        notes = notifier(
            self.db, destinataires, Evenement.RAPPORT_LEVEE,
            f"Rapport de levée reçu : {plan.libelle} ({rapport.reference}).",
            "rapport", rapport.id, exercice=plan.exercice,
        )
        rapport.destinataires_prevenus = len(notes)
        if not notes:
            notifier(
                self.db, autorites_crise(self.db, plan.territoire), Evenement.RAPPORT_LEVEE,
                f"Rapport de levée {rapport.reference} à transmettre par vos canaux : aucun compte de "
                f"« {rapport.destinataire_libelle} » dans l'application. Téléchargez-le, transmettez-le, puis notez la "
                "date (décret 19-59, art. 48).",
                "rapport", rapport.id, exercice=plan.exercice,
            )
        self.db.flush()
        self._annoncer_si_complet(plan, rapport)
        return rapport

    def noter_transmission(self, rapport_id: int, user: User, jour: date) -> RapportLevee:
        """Suite 13, tâche 103 : l'autorité du plan (ou son représentant en cours) note quand elle a transmis le rapport
        par ses canaux. Une date mal saisie se corrige en la notant de nouveau (le journal garde les deux)."""
        rapport = self.get_for(rapport_id, user)
        plan = rapport.plan
        if not conduit_crise(user, plan.territoire, self.db):
            raise PermissionDeniedError("Seule l'autorité du plan note la transmission de son rapport.")
        if not rapport.sans_destinataire:
            raise ConflictError("Ce rapport est arrivé à son destinataire dans l'application : rien à transmettre.")
        aujourdhui = datetime.now(_TZ_ALGERIE).date()
        if jour > aujourdhui:
            raise BusinessRuleError("La date de transmission ne peut pas être dans le futur.")
        if jour < _aware(rapport.cree_le).astimezone(_TZ_ALGERIE).date():
            raise BusinessRuleError("La date de transmission ne peut pas être avant le rapport.")
        with atomic(self.db):
            rapport.transmis_le = jour
            rapport.transmis_par_id = user.id
            journaliser(
                self.db, user, "RAPPORT_TRANSMIS", "rapport", rapport.id, plan=plan.id, date=jour.isoformat(),
                destinataire=rapport.destinataire_role, exercice=plan.exercice,
                **au_nom_de(user, plan.territoire, self.db),
            )
        self.db.refresh(rapport)
        return rapport

    def _annoncer_si_complet(self, plan: Plan, rapport: RapportLevee) -> None:
        """Rapport général complet : tous les comptes rendus des deux phases sont remis (toujours le cas à la levée
        depuis le contrôle de la levée ; un plan levé avant ce contrôle peut encore en attendre)."""
        tous = self.repo.comptes_rendus_du_plan(plan.id)
        if tous and all(c.etat == "remis" for c in tous):
            notifier(
                self.db, self._suiveurs(plan, rapport), Evenement.RAPPORT_GENERAL_COMPLET,
                f"Rapport général complet : {plan.libelle} ({rapport.reference}), {len(tous)} compte(s) rendu(s) "
                "des modules pour les deux phases.",
                "rapport", rapport.id, exercice=plan.exercice,
            )

    # ------------------------------------------------------------------ comptes rendus des PCF (rapport général)

    def _pcfs(self, plan: Plan) -> dict[int, User]:
        """PCF (directeur de module) chargé du compte rendu de chaque module : celui du territoire du plan (commune ou
        wilaya ; les plans nationaux ne sont pas traités sur la plateforme pour l'instant)."""
        comptes = UserRepository(self.db).active({RoleCode.DIRECTEUR_MODULE}, territoire_ids={plan.territoire_id})
        pcfs: dict[int, User] = {}
        for u in comptes:
            pcfs.setdefault(u.module_id, u)
        return pcfs

    def _modules_avec_pcf(self, plan: Plan) -> set[int]:
        """Modules qui ont un PCF actif sur le territoire du plan (mêmes comptes que `_pcfs`). Suite 4, tâche 30 : lit
        seulement les numéros de module, sans charger les comptes, une fois par territoire pour la durée du service."""
        if plan.territoire_id not in self._modules_pcf:
            self._modules_pcf[plan.territoire_id] = set(self.db.scalars(
                select(User.module_id).distinct().where(
                    User.actif.is_(True), User.role_code == RoleCode.DIRECTEUR_MODULE,
                    User.territoire_id == plan.territoire_id, User.module_id.is_not(None),
                )
            ))
        return self._modules_pcf[plan.territoire_id]

    def demander_comptes_rendus(self, plan: Plan, phase: str, modules: list, renfort: bool = False) -> list[CompteRenduModule]:
        """Un compte rendu par module engagé dans la phase, demandé au PCF du module (une seule fois par plan, phase et
        module). Phase d'urgence : demandé à sa fin (passage en relèvement). Phase de relèvement : demandé
        dès son début, ou à la mobilisation du module pendant la phase (`renfort`), et rédigé au fil de la phase. Dans
        les deux cas, il doit être remis avant la levée. Les modules non engagés dans la phase n'en ont pas."""
        pcfs = self._pcfs(plan)
        deja = {c.module_id for c in self.repo.comptes_rendus_du_plan(plan.id) if c.phase == phase}
        contenu = "actions menées, ressources humaines et moyens matériels engagés, bilan, difficultés"
        if phase == "rehabilitation":
            quand = (f"{plan.libelle} : votre module est mobilisé pour la phase de relèvement" if renfort
                     else f"{plan.libelle} : passage en phase de relèvement")
            consigne = ("rédigez au fil de la phase le compte rendu du module {numero} pour le relèvement "
                        f"({contenu}). Remettez-le avant la fin de la phase : le plan ne peut pas être levé sans lui.")
        else:
            quand = f"{plan.libelle} : fin de la phase d'urgence"
            consigne = ("rédigez le compte rendu du module {numero} pour la phase d'urgence "
                        f"({contenu}). Remettez-le avant la levée du plan, qui en dépend.")
        crees = []
        for module in sorted({m.id: m for m in modules}.values(), key=lambda m: m.numero):
            if module.id in deja:
                continue
            pcf = pcfs.get(module.id)
            cr = CompteRenduModule(plan_id=plan.id, phase=phase, module_id=module.id, redacteur_id=pcf.id if pcf else None)
            self.db.add(cr)
            self.db.flush()
            crees.append(cr)
            if pcf is not None:
                notifier(
                    self.db, [pcf], Evenement.COMPTE_RENDU_DEMANDE,
                    f"{quand} : {consigne.format(numero=module.numero)}",
                    "compte_rendu", cr.id, exercice=plan.exercice,
                )
        if crees:
            journaliser(self.db, None, "COMPTES_RENDUS_DEMANDES", "plan", plan.id, phase=phase,
                        modules=[c.module.numero for c in crees])
        return crees

    # ------------------------------------------------------------------ contrôle de la levée

    def attendus(self, plan: Plan) -> list[dict]:
        """Comptes rendus attendus du plan, phase par phase, avec leur état :
        - a_venir : phase d'urgence en cours, le compte rendu sera demandé au passage en relèvement ;
        - a_rediger : demandé au PCF, pas encore remis ;
        - non_demande : module mobilisé en relèvement sans compte rendu demandé (rattrapé à la levée) ;
        - remis.
        Attendus : en urgence, un par module mobilisé ; en relèvement, ceux d'urgence demandés au
        passage, plus un de relèvement par module mobilisé (ou déjà demandé) ; plan levé : ceux qui existent."""
        existants = {(c.phase, c.module_id): c for c in self.repo.comptes_rendus_du_plan(plan.id)}
        actifs = {
            mm.module_id: mm.module
            for mm in self.db.scalars(
                select(ModuleMobilise).where(ModuleMobilise.plan_id == plan.id, ModuleMobilise.libere_le.is_(None))
            )
        }
        cles: dict[tuple[str, int], object] = {(phase, mid): c.module for (phase, mid), c in existants.items()}
        if plan.actif:
            phase = "urgence" if plan.phase == "urgence" else "rehabilitation"
            for mid, module in actifs.items():
                cles.setdefault((phase, mid), module)
        pcfs = self._modules_avec_pcf(plan) if plan.actif else set()
        lignes = []
        for (phase, mid), module in sorted(cles.items(), key=lambda kv: (ORDRE_PHASES.get(kv[0][0], 9), kv[1].numero)):
            cr = existants.get((phase, mid))
            if cr is not None:
                etat = cr.etat
            else:
                etat = "a_venir" if phase == "urgence" else "non_demande"
            lignes.append({
                "phase": phase,
                "phase_libelle": PHASES_LIBELLE.get(phase, phase),
                "module_numero": module.numero,
                "module_nom": module.nom,
                "module_nom_arabe": module.nom_arabe or "",
                "etat": etat,
                "compte_rendu_id": cr.id if cr else None,
                "redacteur": cr.redacteur.nom_complet if cr and cr.redacteur else None,
                "remis_le": cr.remis_le if cr else None,
                # Un compte rendu non remis sans PCF sur le territoire : personne ne peut le rédiger.
                "pcf": mid in pcfs or not plan.actif or etat == "remis",
            })
        return lignes

    def controle_levee(self, plan: Plan, attendus: list[dict] | None = None) -> tuple[bool, str | None]:
        """Le plan peut-il être levé ? Seulement depuis le relèvement, et une fois remis le compte rendu
        d'urgence de chaque module engagé dans la phase d'urgence et le compte rendu de relèvement de chaque
        module mobilisé pour le relèvement. Renvoie (possible, raison du refus)."""
        possible, raison, _ = self.controle_levee_bilingue(plan, attendus)
        return possible, raison

    def controle_levee_bilingue(
        self, plan: Plan, attendus: list[dict] | None = None
    ) -> tuple[bool, str | None, str | None]:
        """Comme `controle_levee`, avec la raison du refus aussi en arabe (suite 2, tâche 15). Les noms des modules
        sont pris dans leur version arabe quand elle existe ; le nom du territoire n'est pas traduit."""
        if not plan.actif:
            return False, "Ce plan est déjà levé.", "تم رفع هذا المخطط من قبل."
        if plan.phase != "rehabilitation":
            return False, (
                "Passez d'abord le plan en phase de relèvement : la levée n'intervient qu'à la fin de cette phase, "
                "une fois remis les comptes rendus des modules pour les deux phases (urgence et relèvement)."
            ), (
                "انقل المخطط أولًا إلى مرحلة التعافي: لا يتم الرفع إلا في نهاية هذه المرحلة، "
                "بعد تسليم تقارير المقاييس للمرحلتين (الاستعجال والتعافي)."
            )
        lignes = self.attendus(plan) if attendus is None else attendus
        manquants = [a for a in lignes if a.get("etat") != "remis"]
        if not manquants:
            return True, None, None
        etats = {"a_rediger": "non remis", "non_demande": "pas encore demandé", "a_venir": "pas encore demandé"}
        etats_ar = {"a_rediger": "لم يُسلَّم", "non_demande": "لم يُطلب بعد", "a_venir": "لم يُطلب بعد"}

        def nom_ar(a: dict) -> str:
            return a.get("module_nom_arabe") or a["module_nom"]

        parties, parties_ar = [], []
        for phase in ("urgence", "rehabilitation"):
            liste = [a for a in manquants if a["phase"] == phase]
            if liste:
                modules = ", ".join(
                    f"module {a['module_numero']} ({a['module_nom']}) : {etats.get(a['etat'], a['etat'])}" for a in liste
                )
                modules_ar = "، ".join(
                    f"المقياس {a['module_numero']} ({nom_ar(a)}): {etats_ar.get(a['etat'], a['etat'])}" for a in liste
                )
                nom = "d'urgence" if phase == "urgence" else "de relèvement"
                nom_phase_ar = "مرحلة الاستعجال" if phase == "urgence" else "مرحلة التعافي"
                parties.append(f"phase {nom} — {modules}")
                parties_ar.append(f"{nom_phase_ar} — {modules_ar}")
        raison = (
            f"Levée impossible : {len(manquants)} compte(s) rendu(s) des modules manquant(s) ou non remis. "
            + " ; ".join(parties) + "."
        )
        raison_ar = (
            f"الرفع غير ممكن: {len(manquants)} من تقارير المقاييس ناقصة أو لم تُسلَّم. "
            + "؛ ".join(parties_ar) + "."
        )
        sans_pcf = sorted({(a["module_numero"], a["module_nom"], nom_ar(a)) for a in manquants if not a["pcf"]})
        if sans_pcf:
            # Règle sûre : personne d'autre que le PCF ne rédige ; sans compte, la levée reste bloquée jusqu'à sa création.
            raison += (
                f" Aucun compte de PCF (directeur de module) sur {plan.territoire.nom} pour "
                + ", ".join(f"le module {n} ({nom})" for n, nom, _ in sans_pcf)
                + " : créez-le dans l'administration des comptes pour qu'il rédige et remette son compte rendu."
            )
            raison_ar += (
                f" لا يوجد حساب PCF (مدير المقياس) في {plan.territoire.nom} لـ"
                + "، ".join(f"المقياس {n} ({ar})" for n, _, ar in sans_pcf)
                + ": أنشئه في إدارة الحسابات ليحرّر تقريره ويسلّمه."
            )
        return False, raison, raison_ar

    def suivi_levee(self, plan: Plan) -> dict:
        """État des comptes rendus et de la levée, pour la console du plan."""
        lignes = self.attendus(plan)
        possible, raison, raison_ar = self.controle_levee_bilingue(plan, lignes)
        return {
            "comptes_rendus": lignes,
            "levee_possible": possible,
            "levee_raison": raison if plan.actif else None,
            "levee_raison_ar": raison_ar if plan.actif else None,
        }

    def _suiveurs(self, plan: Plan, rapport: RapportLevee | None) -> list[User]:
        """Autorité et secrétaire général du territoire du plan ; après la levée, aussi l'auteur et le destinataire du
        rapport : ils suivent les comptes rendus et le rapport général."""
        users = UserRepository(self.db)
        # L2 : le représentant en cours de l'autorité suit aussi les comptes rendus (conduite de la crise).
        suiveurs = list(autorites_crise(self.db, plan.territoire))
        suiveurs += users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={plan.territoire_id})
        if rapport is None:
            return suiveurs
        suiveurs.append(rapport.auteur)
        if rapport.destinataire_territoire is not None:
            suiveurs += autorites_crise(self.db, rapport.destinataire_territoire)
        elif rapport.destinataire_role == "ministre":
            national = self.territoires.national()
            suiveurs += autorites_crise(self.db, national) if national else []
        return suiveurs

    def comptes_rendus_de(self, user: User) -> list[CompteRenduModule]:
        if user.role_code != RoleCode.DIRECTEUR_MODULE or user.module_id is None:
            return []
        return [cr for cr in self.repo.comptes_rendus_du_module(user.module_id) if self._redige(cr, user)]

    @staticmethod
    def _redige(cr: CompteRenduModule, user: User) -> bool:
        """Le PCF du module sur le territoire du plan."""
        return cr.plan.territoire_id == user.territoire_id

    def compte_rendu(self, cr_id: int, user: User) -> CompteRenduModule:
        cr = self.db.get(CompteRenduModule, cr_id)
        if cr is None or cr not in self.comptes_rendus_de(user):
            raise NotFoundError("Compte rendu introuvable.")
        return cr

    def rediger(self, user: User, cr_id: int, changes: dict, remettre: bool = False) -> CompteRenduModule:
        cr = self.compte_rendu(cr_id, user)
        if cr.etat == "remis":
            raise ConflictError("Ce compte rendu est déjà remis.")
        champs = ("actions", "ressources_humaines", "moyens_materiels", "bilan", "difficultes")
        with atomic(self.db):
            for champ in champs:
                if champ in changes and changes[champ] is not None:
                    setattr(cr, champ, str(changes[champ]).strip()[:4000])
            cr.redacteur_id = user.id
            if remettre:
                exiger_motif(cr.actions)
                cr.etat = "remis"
                cr.remis_le = datetime.now(UTC)
                plan = cr.plan
                rapport = self.repo.of_plan(plan.id)
                self.db.flush()
                phase = PHASES_LIBELLE.get(cr.phase, cr.phase).lower()
                # Avant la levée (cas normal : on ne lève qu'une fois tout remis), le compte rendu va au plan ; après
                # (plan levé avant le contrôle de la levée), au rapport général.
                objet = ("rapport", rapport.id) if rapport is not None else ("plan", plan.id)
                notifier(
                    self.db, self._suiveurs(plan, rapport), Evenement.COMPTE_RENDU_REMIS,
                    f"{user.nom_complet} remet le compte rendu du module {cr.module.numero}, phase {phase} "
                    f"({rapport.reference if rapport else plan.reference}).",
                    *objet, exercice=plan.exercice,
                )
                if rapport is not None:
                    self._annoncer_si_complet(plan, rapport)
                elif self.controle_levee(plan)[0]:
                    # Dernier compte rendu attendu : l'autorité du plan peut désormais le lever.
                    notifier(
                        self.db, autorites_crise(self.db, plan.territoire), Evenement.COMPTE_RENDU_REMIS,
                        f"{plan.libelle} : tous les comptes rendus des modules (urgence et relèvement) sont "
                        "remis, le plan peut être levé.",
                        "plan", plan.id, exercice=plan.exercice,
                    )
            journaliser(self.db, user, "COMPTE_RENDU_REMIS" if remettre else "COMPTE_RENDU_MODIFIE", "compte_rendu", cr.id,
                        plan=cr.plan_id, phase=cr.phase, module=cr.module.numero)
        self.db.refresh(cr)
        return cr

    def _contenu(self, plan: Plan) -> dict:
        participations = self.repo.participations(plan.id)
        chronologie = MainCouranteService(self.db).entrees(
            plan, sauf=ACTIONS_POINT_SITUATION + ACTIONS_RAPPEL_COMPTE_RENDU + ACTIONS_SUIVI, rapport=True
        )
        fin = plan.leve_le

        # Phases : la première commence au déclenchement, chaque changement journalisé ouvre la suivante.
        phases = []
        courante, debut = "urgence", plan.declenche_le
        for entry in chronologie:
            if entry.action == "PLAN_PHASE":
                vers = entry.details.get("vers")
                if vers and vers != courante:
                    phases.append((courante, debut, entry.date))
                    courante, debut = vers, entry.date
        phases.append((courante, debut, fin))

        appels_par_module: dict[int, list] = {}
        for p in participations:
            appels_par_module.setdefault(p.module_id, []).append(p)
        agents_par_module = {module_id: self._agents(appels) for module_id, appels in appels_par_module.items()}

        # OC-13 C6 (D42) : un module libéré puis mobilisé de nouveau a une ligne par période. Le rapport les regroupe :
        # première mobilisation, dernière libération, durée = somme des périodes ; module supplémentaire si l'autorité
        # l'a ajouté au moins une fois, avec le motif du dernier ajout.
        modules = []
        for module_id, lignes in lignes_par_module(plan.modules).items():
            agents = agents_par_module.get(module_id, [])
            durees = [_minutes(mm.mobilise_le, mm.libere_le or fin) for mm in lignes]
            en_cours = any(mm.libere_le is None for mm in lignes)
            ajouts = [mm for mm in lignes if mm.supplementaire]
            # L1 : engagé sur le terrain au moins une fois (anciennes lignes : engagées), sinon resté en attente.
            engagements = [_aware(mm.engage_le) for mm in lignes if mm.engage_le is not None]
            jamais_engage = all((mm.etat or "engage") == "attente" and mm.engage_le is None for mm in lignes)
            modules.append({
                "numero": lignes[0].module.numero,
                "nom": lignes[0].module.nom,
                "mobilise_le": _iso(min(_aware(mm.mobilise_le) for mm in lignes)),
                "libere_le": None if en_cours else _iso(max(_aware(mm.libere_le) for mm in lignes)),
                "duree_minutes": None if None in durees else sum(durees),
                "supplementaire": bool(ajouts),
                "motif": ajouts[-1].motif if ajouts else None,
                "etat": "attente" if jamais_engage else "engage",
                "engage_le": _iso(min(engagements)) if engagements else None,
                "appeles": len(agents),
                "confirmes": sum(1 for a in agents if a["etat"] == "present"),
                "indisponibles": sum(1 for a in agents if a["etat"] == "indisponible"),
                "agents": agents,
            })
        tous_agents = [a for agents in agents_par_module.values() for a in agents]

        interventions = self.repo.interventions(
            self.territoires.descendant_ids(plan.territoire), plan.declenche_le, fin, plan=plan
        )
        appuis = [
            {"module": a.module_sollicite.nom, "etat": a.etat, "intervention": i.id}
            for i in interventions for a in i.appuis
        ]

        return {
            "exercice": plan.exercice,
            # L6 (art. 47 et 48) : plan lancé depuis le programme annuel des exercices ; le rapport de levée est le
            # rapport détaillé « à l'issue de la simulation », relié à l'exercice programmé.
            "exercice_programme": self._exercice_programme(plan),
            "plan": {
                "reference": plan.reference,
                "libelle": plan.libelle,
                "niveau": plan.niveau,
                "territoire": plan.territoire.nom,
                "type_code": plan.type_code,
                "type_nom": plan.type_ref.libelle if plan.type_ref else plan.type_code,
                # L5 : gravité du plan à la levée (historique des catastrophes, fiche 01 du plan ORSEC).
                "gravite": plan.gravite,
                "motif": plan.motif,
                "origine": self._origine(plan),
                "declenche_par": plan.declenche_par.nom_complet,
                "declenche_le": _iso(plan.declenche_le),
                "leve_par": self._nom(plan.leve_par_id),
                "leve_le": _iso(fin),
                "motif_levee": plan.motif_levee,
                "duree_minutes": _minutes(plan.declenche_le, fin),
            },
            "phases": [
                {"phase": p, "libelle": PHASES_LIBELLE.get(p, p), "debut": _iso(d), "fin": _iso(f), "duree_minutes": _minutes(d, f)}
                for p, d, f in phases
            ],
            "modules": modules,
            # Agents distincts par module (un agent appelé deux fois pour le même module compte une fois).
            "effectifs": {
                "appeles": len(tous_agents),
                "confirmes": sum(1 for a in tous_agents if a["etat"] == "present"),
                "indisponibles": sum(1 for a in tous_agents if a["etat"] == "indisponible"),
            },
            "interventions": {
                "total": len(interventions),
                "hors_controle": sum(1 for i in interventions if i.motif_hors_controle),
                "appuis": appuis,
            },
            "plan_englobant": plan.plan_englobant.libelle if plan.plan_englobant else None,
            "plans_englobes": [
                {"reference": p.reference, "libelle": p.libelle, "etat": "actif" if p.actif else "levé"} for p in plan.plans_englobes
            ],
            "alertes": [
                {
                    "territoire": a.territoire.nom,
                    "raison": RAISON_LIBELLE.get(a.raison, a.raison),
                    "debut": _iso(a.debut),
                    "levee": _iso(a.levee),
                }
                for a in self.repo.alertes(plan.id)
            ],
            "points_situation": self._points_situation(plan),
            # L3 : « évacuation non faite » signalée par la Protection civile, et son traitement par l'autorité.
            "anomalies_evacuation": self._anomalies_evacuation(plan),
            # L4 (tâche C) : registre des réquisitions de l'autorité (décret 19-59, art. 42 ; loi 24-04, art. 70), mis
            # à jour par une restitution faite après la levée.
            "requisitions": self._requisitions(plan),
            # Suite, tâche 8 : registre des décisions des PCF (motif, précision dictée, modules concernés).
            "decisions_pcf": self._decisions_pcf(plan),
            # L5 : suivi des mesures de relèvement par module (absent si le plan n'est pas passé en relèvement).
            "releve": self._releve(plan),
            # Suite, tâche 13 : suivi en direct, résumé par module seulement (jamais les positions elles-mêmes).
            "suivi_gps": self._suivi_gps(plan),
            # Format lu par le PDF : date, action (titre), acteur (nom) ; « detail » donne la phrase de la main courante.
            "chronologie": [
                {
                    "date": _iso(e.date),
                    "action": e.titre,
                    "acteur": e.acteur.nom_complet if e.acteur else "Plateforme",
                    "detail": e.libelle,
                }
                for e in chronologie
            ],
        }

    def _anomalies_evacuation(self, plan: Plan) -> list[dict]:
        """L3 : anomalies des évacuations du plan (motifs prédéfinis ; jamais les précisions dictées)."""
        from app.modules.evacuations.models import (
            MOTIFS_ANOMALIE, MOTIFS_TRAITEMENT_ANOMALIE, NATURES_ANOMALIE, AnomalieEvacuation,
        )
        from app.modules.journal.fonctions import fonction

        anomalies = self.db.scalars(
            select(AnomalieEvacuation).where(AnomalieEvacuation.plan_id == plan.id).order_by(AnomalieEvacuation.id)
        )
        return [
            {
                "reference": a.reference,
                "evacuation": a.evacuation.reference,
                "nature": NATURES_ANOMALIE.get(a.nature, a.nature),
                "motif": MOTIFS_ANOMALIE.get(a.motif_code, a.motif_code),
                "territoire": a.territoire.nom if a.territoire is not None else "",
                "signalee_par": fonction(a.signalee_par),
                "signalee_le": _iso(a.signalee_le),
                "traitee_le": _iso(a.traitee_le),
                "traitement": MOTIFS_TRAITEMENT_ANOMALIE.get(a.traitement_motif_code or "", "") if a.traitee_le else "",
                # Codes pour l'écran (libellés en français et en arabe) ; le PDF lit les libellés ci-dessus.
                "nature_code": a.nature,
                "motif_code": a.motif_code,
                "traitement_code": (a.traitement_motif_code or "") if a.traitee_le else "",
            }
            for a in anomalies
        ]
    def _requisitions(self, plan: Plan) -> list[dict]:
        from app.modules.requisitions.service import RequisitionService

        return RequisitionService(self.db).section_rapport(plan)
    def _decisions_pcf(self, plan: Plan) -> list[dict]:
        from app.modules.demandes_pcf.decisions import DecisionPcfService

        return DecisionPcfService(self.db).section_rapport(plan)

    def _suivi_gps(self, plan: Plan) -> list[dict]:
        from app.modules.suivi_gps.service import SuiviService

        return SuiviService(self.db).resume_rapport(plan)

    def _releve(self, plan: Plan) -> list[dict] | None:
        from app.modules.releve.service import ReleveService

        return ReleveService(self.db).pour_rapport(plan)

    def _points_situation(self, plan: Plan) -> dict:
        """Points de situation reçus pendant le plan (OC-13 C1) : leur nombre, les rappels et les retards signalés, et
        le dernier point de chaque module (et de chaque territoire, pour un plan de wilaya), comme le bilan du plan."""
        points = self.repo.points_situation(plan.id)
        derniers: dict[tuple[int, int], PointSituation] = {}
        for point in points:
            derniers.setdefault((point.module_id, point.territoire_id), point)
        comptes = self.repo.actions_du_plan(
            plan.id, ("POINT_SITUATION_RAPPEL", "POINT_SITUATION_RETARD", "POINT_SUPERIEUR")
        )
        return {
            "total": len(points),
            "rappels": comptes["POINT_SITUATION_RAPPEL"],
            "retards": comptes["POINT_SITUATION_RETARD"],
            # OC-13 C5 (D41) : points envoyés au niveau supérieur (wali ou ministre).
            "superieurs": comptes["POINT_SUPERIEUR"],
            "derniers": [
                {
                    "module_numero": p.module.numero,
                    "module_nom": p.module.nom,
                    "territoire": p.territoire.nom,
                    "cree_le": _iso(p.cree_le),
                    **{chiffre: getattr(p, chiffre) for chiffre in CHIFFRES},
                    # Moyens et besoins choisis dans les listes (D37) ; précisions dictées ; textes libres d'un point
                    # ancien (moyens_engages, besoins).
                    "moyens": [{"libelle": m.libelle, "type": m.type, "quantite": m.quantite} for m in p.moyens_lignes],
                    "moyens_engages": p.moyens_engages or "",
                    "besoins_modules": [
                        {"module_numero": b.module.numero, "module_nom": b.module.nom,
                         "missions": [m["texte"] for m in b.missions or []], "precision": b.precision or ""}
                        for b in p.besoins_lignes
                    ],
                    "besoins": p.besoins or "",
                }
                for p in sorted(derniers.values(), key=lambda p: (p.module.numero, p.territoire.nom))
            ],
        }

    @staticmethod
    def _agents(appels: list) -> list[dict]:
        """Agents d'un module, chacun une seule fois même s'il a été appelé plusieurs fois (module libéré puis mobilisé
        de nouveau, OC-13 C6) : présent s'il a confirmé au moins un appel du module sur ce plan ; sinon indisponible
        s'il l'a dit à un appel ; sinon sans réponse."""
        par_agent: dict[int, list] = {}
        for p in appels:
            par_agent.setdefault(p.agent_id, []).append(p)
        agents = []
        for reponses in par_agent.values():
            if any(a_confirme(p) for p in reponses):
                etat = "present"
            elif any(p.etat == "indisponible" for p in reponses):
                etat = "indisponible"
            else:
                etat = "sans_reponse"
            agents.append({"nom": reponses[0].agent.nom_complet, "etat": etat})
        return sorted(agents, key=lambda a: a["nom"])

    def _nom(self, user_id: int | None) -> str | None:
        # Dans la transaction de levée, la relation leve_par n'est pas encore rechargée : on lit le compte.
        user = self.db.get(User, user_id) if user_id else None
        return user.nom_complet if user else None

    def _exercice_programme(self, plan: Plan) -> dict | None:
        if not plan.exercice:
            return None
        from app.modules.exercices.models import AVIS_PC, ExerciceProgramme

        ex = self.db.scalar(select(ExerciceProgramme).where(ExerciceProgramme.plan_id == plan.id))
        if ex is None:
            return None
        return {
            "id": ex.id,
            "date_prevue": ex.date_prevue.isoformat(),
            "avis_pc": AVIS_PC.get(ex.avis_pc) if ex.avis_pc else None,
            "avis_precision": ex.avis_precision or None,
            "arrete_le": _iso(ex.arrete_le),
        }

    def _origine(self, plan: Plan) -> str | None:
        if not plan.demande_origine_id:
            return None
        demande = self.db.get(DemandeDeclenchement, plan.demande_origine_id)
        return ORIGINES.get(demande.origine, demande.origine) if demande else None

    # ------------------------------------------------------------------ consultation

    def _autorite_de(self, user: User) -> set[int]:
        if user.role_code in NIVEAU_AUTORITE and user.territoire_id is not None:
            return {user.territoire_id}
        return set()

    def _role_represente(self, user: User) -> str | None:
        """Rôle de l'autorité que le compte représente en ce moment (délégation en cours), sinon None."""
        delegation = delegation_de(self.db, user)
        return delegation.autorite.role_code if delegation is not None else None

    def list(self, user: User) -> list[RapportLevee]:
        if user.role_code == RoleCode.SECRETAIRE_GENERAL:
            # Le secrétaire général suit le rapport général des plans de son territoire.
            role = self._role_represente(user) or user.role_code
            return self.repo.visibles(user.id, role, user.territoire_id, {user.territoire_id} if user.territoire_id else set())
        # Suite 13, tâche 103 : pendant sa délégation, le représentant lit les rapports de l'autorité qu'il représente.
        role = self._role_represente(user)
        if role is not None:
            return self.repo.visibles(user.id, role, user.territoire_id, {user.territoire_id})
        return self.repo.visibles(user.id, user.role_code, user.territoire_id, self._autorite_de(user))

    def get_for(self, rapport_id: int, user: User) -> RapportLevee:
        rapport = self.repo.get(rapport_id)
        if rapport is None or rapport not in self.list(user):
            # Hors périmètre : 404, pour ne rien révéler.
            raise NotFoundError("Rapport introuvable.")
        return rapport

    # ------------------------------------------------------------------ aide IA (D34 / OC-12 / RG05)

    def _collecter_faits_cr(self, cr: CompteRenduModule) -> dict:
        plan = cr.plan
        fin = plan.leve_le or datetime.now(UTC)
        territoire_ids = self.territoires.descendant_ids(plan.territoire)

        toutes_participations = self.repo.participations(plan.id)
        participations = [p for p in toutes_participations if p.module_id == cr.module_id]
        interventions = self.repo.interventions(territoire_ids, plan.declenche_le, fin, plan=plan)
        interventions_module = [
            i for i in interventions if getattr(i, "module_id", None) == cr.module_id
        ]
        moyens = list(
            self.db.scalars(
                select(Moyen)
                .join(Organisme, Moyen.organisme_id == Organisme.id)
                .where(
                    Organisme.module_id == cr.module_id,
                    Moyen.territoire_id.in_(territoire_ids),
                )
            )
        )
        journal = self.repo.journal_du_plan(plan, [p.id for p in toutes_participations])[-25:]

        affectations_agents = []
        interventions_details = []
        for i in interventions_module[:25]:
            affs = []
            for a in getattr(i, "affectations", []) or []:
                nom_agent = a.agent.nom_complet if getattr(a, "agent", None) else f"Agent #{a.agent_id}"
                etat_aff = a.etat
                detail_aff = f"{nom_agent} (état: {etat_aff})"
                if getattr(a, "alerte_message", None):
                    detail_aff += f" — alerte: {a.alerte_message}"
                affs.append(detail_aff)
                affectations_agents.append(detail_aff)
            sig = getattr(i, "signalement", None)
            interventions_details.append({
                "numero": i.id,
                "debut_heure_locale": _heure_locale(getattr(i, "debut", None)),
                "etat": i.etat,
                "signalement": {
                    "type": getattr(sig, "type_code", None) if sig else None,
                    "description": (getattr(sig, "description", "") or "")[:240] if sig else None,
                    "gravite": getattr(sig, "gravite", None) if sig else None,
                } if sig else None,
                "agents_affectes": affs,
                "situation_hors_controle": "oui" if i.motif_hors_controle else "non",
                "motif_hors_controle": i.motif_hors_controle or None,
                "retour_terrain": getattr(i, "retour_commentaire", None) or None,
            })

        moyens_engages = [f"{m.designation} (x{m.quantite})" for m in moyens if m.etat == "engage"]
        moyens_indisponibles = [f"{m.designation} (x{m.quantite})" for m in moyens if m.etat == "indisponible"]
        moyens_disponibles = [f"{m.designation} (x{m.quantite})" for m in moyens if m.etat == "disponible"]

        return {
            "plan": {
                "reference": plan.reference,
                "libelle": plan.libelle,
                "motif": plan.motif or "Non précisé",
                "declenche_le_heure_locale": _heure_locale(plan.declenche_le),
                "type_operation": "Exercice de simulation" if plan.exercice else "Crise réelle",
            },
            "effectifs_module": {
                "appeles_au_plan": len(participations),
                "confirmes_au_plan": sum(1 for p in participations if p.confirme_le is not None),
                "indisponibles": sum(1 for p in participations if p.etat == "indisponible"),
                "agents_affectes_sur_interventions": affectations_agents,
                "agents_appeles": [
                    f"{p.agent.nom_complet} ({'indisponible' if p.etat == 'indisponible' else ('présent' if p.confirme_le else 'sans réponse')})"
                    for p in participations[:25]
                ],
            },
            "moyens_module": {
                "engages": moyens_engages,
                "indisponibles": moyens_indisponibles,
                "disponibles": moyens_disponibles[:20],
            },
            "interventions_module": interventions_details,
            "chronologie_plan": [
                f"{_heure_locale(e.date)} — {ACTION_LIBELLE.get(e.action, e.action)}"
                for e in journal
            ],
        }

    def brouillon_ia(self, user: User, cr_id: int, langue: str = "fr") -> dict:
        """Génère un premier brouillon structuré via ai-service sans rien enregistrer (RG05)."""
        cr = self.compte_rendu(cr_id, user)
        if cr.etat == "remis":
            raise ConflictError("Ce compte rendu est déjà remis.")
        # Relecture des lots 0-1 (décision du chef de projet du 18/12 : pendant un exercice, l'IA qui aide est muette) :
        # le joueur rédige lui-même son compte rendu tant que le plan d'exercice est actif. Seul ajout dans ce code de
        # l'équipe IA ; l'appel à ai-service n'est pas modifié.
        from app.modules.exercices.ia_muette import refuser_pendant_exercice

        refuser_pendant_exercice(bool(cr.plan.exercice and cr.plan.actif))

        url = f"{get_settings().ai_service_url.rstrip('/')}/rapports/brouillon-compte-rendu"
        payload = {
            "plan_reference": cr.plan.reference,
            "plan_libelle": cr.plan.libelle,
            "territoire": cr.plan.territoire.nom if cr.plan.territoire else "",
            "niveau": cr.plan.niveau,
            "phase": cr.phase,
            "phase_libelle": PHASES_LIBELLE.get(cr.phase, cr.phase),
            "module_numero": cr.module.numero,
            "module_nom": cr.module.nom,
            "faits": self._collecter_faits_cr(cr),
            "langue": "ar" if langue == "ar" else "fr",
        }
        try:
            with httpx.Client(timeout=300.0) as client:
                resp = client.post(url, json=payload)
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Le service IA est indisponible pour générer le brouillon.",
                )
            return resp.json()
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Le service d'assistance IA est actuellement indisponible.",
            ) from exc

    def synthese_ia(self, user: User, rapport_id: int, langue: str = "fr") -> dict:
        """Génère une synthèse exécutive d'un rapport de levée via ai-service (lecture seule)."""
        rapport = self.get_for(rapport_id, user)
        url = f"{get_settings().ai_service_url.rstrip('/')}/rapports/synthese-rapport"
        payload = {
            "reference": rapport.reference,
            "plan_libelle": rapport.plan.libelle,
            "niveau": rapport.plan.niveau,
            "territoire": rapport.plan.territoire.nom if rapport.plan.territoire else "",
            "destinataire": rapport.destinataire_libelle,
            "contenu": rapport.contenu or {},
            "comptes_rendus": [
                {
                    "phase": c.phase,
                    "phase_libelle": PHASES_LIBELLE.get(c.phase, c.phase),
                    "module_numero": c.module.numero,
                    "module_nom": c.module.nom,
                    "actions": c.actions,
                    "bilan": c.bilan,
                    "difficultes": c.difficultes,
                }
                for c in rapport.comptes_rendus
            ],
            "langue": "ar" if langue == "ar" else "fr",
        }
        try:
            with httpx.Client(timeout=300.0) as client:
                resp = client.post(url, json=payload)
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Le service IA est indisponible pour générer la synthèse.",
                )
            return resp.json()
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Le service d'assistance IA est actuellement indisponible.",
            ) from exc
