"""Proposition de moyens au PCO (suite 7, tâche 50) : l'IA conseille, le PCO décide.

Sur un signalement confirmé (ou une intervention en cours), le PCO d'un module demande une proposition :
1. Agents de son module : combien (le modèle, ou la règle de gravité), et LESQUELS : c'est le serveur qui met les noms,
   parmi les agents libres (un agent = une mission, mêmes règles que l'envoi à la main : son module, sa commune,
   disponible, sans autre mission), les plus proches d'abord si leur position date de moins de 30 minutes (décision de
   l'utilisateur du 14/12, comme pour le PCF).
2. Tâches : les missions types du module (canevas ORSEC), avec une priorité.
3. Renforts d'autres modules : quel module, combien d'agents, quels moyens. Ils passent par le circuit existant (L1,
   L4) : la demande du PCO va à son PCF, puis au PCF du module demandé, qui choisit ses agents. Dans le code, seule la
   Protection civile (module 1) demande des renforts (`RenfortService._exiger_protection_civile`) : pour un autre
   module, une ligne de renfort est retirée et comptée (voir le rapport de la tâche 50).

Le modèle ne reçoit que des FAITS (`faits`) : jamais un nom, un numéro, une adresse, un identifiant ni la description
du citoyen. Sa réponse est relue ligne par ligne : module inexistant ou non prévu pour ce type, nombre supérieur aux
agents libres, tâche hors des missions du module, moyen inexistant… → ligne retirée et comptée. Rien de valable :
« pas assez d'éléments », avec ce qui manque. Modèle éteint, trop lent, injoignable ou réponse illisible : mêmes
propositions par des règles simples, marquées « sans IA ».

Rien n'est envoyé sans le clic « Valider » du PCO, qui coche ou décoche chaque ligne, change un nombre ou un nom (listes
prédéfinies). La validation appelle les MÊMES services que les routes à la main : `InterventionService.lancer` ou
`affecter` (envoi d'agents) et `RenfortService.demander` (demande de renfort, circuit L1/L4) ; tous leurs contrôles
s'appliquent (403, 404, 409). Tout est fait ou rien. Exercice : marqueur du signalement (`marqueur_exercice_objet`),
gardé sur la proposition et affiché « EXERCICE » ; les positions d'un exercice ne servent jamais pour le réel et
inversement. Chaque étape est journalisée.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.analyse_photo.models import AnalysePhoto, EtatAnalyse
from app.modules.auth.models import User
from app.modules.interventions.service import STATUTS_INTERVENABLES, InterventionService
from app.modules.journal.service import journaliser
from app.modules.moyens.models import Moyen
from app.modules.organismes.models import Module, Organisme
from app.modules.plans.models import Plan
from app.modules.exercices.ia_muette import refuser_pendant_exercice
from app.modules.plans.perimetre import marqueur_exercice_objet
from app.modules.proposition_ia import modele
from app.modules.proposition_ia import referentiel as ref
from app.modules.proposition_ia.models import (
    INSUFFISANTE, MODE_IA, MODE_REGLES, PROPOSEE, VALIDEE, PropositionMoyens,
)
from app.modules.renforts.referentiel import suggestions
from app.modules.renforts.service import RenfortService
from app.modules.risques.occupation import missions_ouvertes
from app.modules.risques.service import distance_km
from app.modules.signalements.models import Signalement
from app.modules.signalements.routage import MODULE_SECOURS
from app.modules.suivi_gps.models import AGENT, PositionSuivi

# Décision de l'utilisateur du 14/12 (suivi_gps) : au-delà, une position ne sert plus au calcul de la distance.
POSITION_RECENTE = timedelta(minutes=30)
# Éléments de l'analyse de photo envoyés au modèle : listes fermées seulement (jamais la description libre).
CHAMPS_PHOTO = ("elements", "degats_visibles", "passage", "personnes_visibles", "personnes_en_danger")


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=UTC) if dt is not None and dt.tzinfo is None else dt


def _liste(valeur: object) -> list:
    return valeur if isinstance(valeur, list) else []


def _entier(valeur: object) -> int | None:
    # bool est un int en Python : refusé (« true » n'est pas un nombre d'agents).
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) else None


class PropositionService:
    def __init__(self, db: Session):
        self.db = db
        self.interventions = InterventionService(db)
        self.renforts = RenfortService(db)

    # ------------------------------------------------------------------ qui demande

    def _signalement_du_pco(self, signalement_id: int, user: User) -> Signalement:
        """Seul le PCO du module, pour un signalement qu'il voit, confirmé ou en intervention (403, 404, 409)."""
        signalement = self.interventions.signalements.get_for(signalement_id, user)
        if (
            user.role_code != RoleCode.RESPONSABLE_MODULE
            or user.module_id is None
            or not self.interventions.est_pco(user, signalement, user.module_id)
        ):
            raise PermissionDeniedError("Seul le PCO du module peut demander une proposition de moyens.")
        if signalement.statut not in STATUTS_INTERVENABLES:
            raise ConflictError("La proposition se demande sur un signalement confirmé ou une intervention en cours.")
        return signalement

    def _intervention_active(self, signalement: Signalement, user: User):
        actives = self.interventions.repo.active_for(signalement.id, user.module_id)
        return actives[0] if actives else None

    # ------------------------------------------------------------------ ce que le serveur sait

    def agents_libres(self, user: User, signalement: Signalement, exercice: bool) -> list[dict]:
        """Agents qu'il pourrait envoyer à la main : son module, sa commune, disponibles, sans autre mission. Les plus
        proches d'abord (position de moins de 30 minutes, sur un plan déclenché du même genre : exercice ou réel)."""
        candidats = [
            a for a, toutes, reelles in self.interventions.agents_du_module(user)
            if (toutes if exercice else reelles) == 0 and a.disponible and a.territoire_id == user.territoire_id
        ]
        positions: dict[int, PositionSuivi] = {}
        if candidats and signalement.latitude is not None and signalement.longitude is not None:
            ids = (
                select(func.max(PositionSuivi.id))
                .join(Plan, Plan.id == PositionSuivi.plan_id)
                .where(
                    PositionSuivi.compte_id.in_([a.id for a in candidats]), PositionSuivi.fonction == AGENT,
                    PositionSuivi.exercice.is_(exercice), Plan.exercice.is_(exercice), Plan.etat == "declenche",
                )
                .group_by(PositionSuivi.compte_id)
            )
            positions = {p.compte_id: p for p in self.db.scalars(select(PositionSuivi).where(PositionSuivi.id.in_(ids)))}
        limite = _now() - POSITION_RECENTE
        lignes = []
        for agent in candidats:
            pos = positions.get(agent.id)
            recente = pos is not None and _aware(pos.releve_le) >= limite
            distance = (
                round(distance_km(signalement.latitude, signalement.longitude, pos.latitude, pos.longitude), 2)
                if recente else None
            )
            lignes.append({"agent_id": agent.id, "nom": agent.nom_complet, "distance_km": distance})
        lignes.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 0, x["nom"]))
        return lignes

    def _modules_renfort(self, user: User, signalement: Signalement) -> list[Module]:
        if user.module is None or user.module.numero != MODULE_SECOURS:
            return []
        return self.renforts.modules_possibles(signalement)

    def _moyens_par_module(self, signalement: Signalement, modules: list[Module]) -> dict[int, dict[str, int]]:
        """Moyens disponibles par module (nombres par type), sur la commune, la wilaya ou sans territoire."""
        if not modules:
            return {}
        commune = signalement.commune_ref
        territoires = [t for t in ([commune.id, commune.parent_id] if commune else []) if t is not None]
        stmt = (
            select(Organisme.module_id, Moyen.type, func.sum(Moyen.quantite))
            .join(Organisme, Organisme.id == Moyen.organisme_id)
            .where(Organisme.module_id.in_([m.id for m in modules]), Moyen.etat == "disponible")
            .group_by(Organisme.module_id, Moyen.type)
        )
        if territoires:
            stmt = stmt.where((Moyen.territoire_id.in_(territoires)) | (Moyen.territoire_id.is_(None)))
        resultat: dict[int, dict[str, int]] = {m.id: {} for m in modules}
        for module_id, type_, total in self.db.execute(stmt):
            if type_ in ref.TYPES_MOYEN:
                resultat[module_id][type_] = int(total or 0)
        return resultat

    def _photo(self, signalement: Signalement) -> dict | None:
        analyse = self.db.scalar(
            select(AnalysePhoto).where(
                AnalysePhoto.signalement_id == signalement.id, AnalysePhoto.etat == EtatAnalyse.TERMINEE
            )
        )
        if analyse is None or not isinstance(analyse.resultat, dict):
            return None
        return {c: analyse.resultat.get(c) for c in CHAMPS_PHOTO}

    def faits(
        self, user: User, signalement: Signalement, libres: list[dict], modules: list[Module],
        moyens: dict[int, dict[str, int]], exercice: bool,
    ) -> dict:
        """Tout ce que le modèle reçoit : des faits, jamais un nom ni un numéro (ni compte, ni téléphone, ni adresse)."""
        return {
            "type": signalement.type_code,
            "evenement": signalement.categorie,
            "gravite": signalement.gravite,
            "personnes_concernees": signalement.nombre_personnes,
            "photo": self._photo(signalement),
            "mon_module": user.module.numero if user.module else None,
            "agents_libres": len(libres),
            "taches_possibles": [{"code": t["code"], "texte": t["fr"]} for t in ref.taches_du_module(user.module.numero)
                                 if ref.tache_utile(t, signalement.type_code)],
            "renfort_possible": bool(modules),
            "modules_possibles": [m.numero for m in modules],
            "moyens_disponibles": [
                {"module": m.numero, "types": dict(sorted(moyens.get(m.id, {}).items()))} for m in modules
            ],
            "exercice": exercice,
        }

    # ------------------------------------------------------------------ relecture des lignes

    def _relire(
        self, brut: dict, user: User, signalement: Signalement, libres: list[dict], modules: list[Module],
        moyens: dict[int, dict[str, int]],
    ) -> tuple[dict, list[dict]]:
        """Contrôle de chaque ligne proposée (par le modèle ou les règles). Renvoie (lignes valables, lignes retirées)."""
        retirees: list[dict] = []

        def retirer(partie: str, motif: str) -> None:
            retirees.append({"partie": partie, "motif": motif})

        # 1. Agents de mon module : un nombre ; les noms viennent du serveur.
        agents: list[dict] = []
        nombre = brut.get("agents")
        if isinstance(nombre, dict):
            nombre = nombre.get("nombre")
        if nombre is not None:
            n = _entier(nombre)
            if n is None or n < 1 or n > ref.AGENTS_PAR_LIGNE_MAX:
                retirer("agents", "nombre_invalide")
            elif n > len(libres):
                retirer("agents", "nombre_superieur_agents_libres")
            else:
                agents = libres[:n]

        # 2. Tâches : codes du module, priorité 1 à 3.
        connues = {t["code"]: t for t in ref.taches_du_module(user.module.numero)}
        taches: list[dict] = []
        if brut.get("taches") is not None and not isinstance(brut.get("taches"), list):
            retirer("taches", "ligne_illisible")
        for ligne in _liste(brut.get("taches")):
            if not isinstance(ligne, dict):
                retirer("taches", "ligne_illisible")
                continue
            code, priorite = ligne.get("code"), _entier(ligne.get("priorite"))
            if code not in connues:
                retirer("taches", "tache_inexistante")
            elif priorite not in ref.PRIORITES:
                retirer("taches", "priorite_invalide")
            elif any(t["code"] == code for t in taches):
                retirer("taches", "doublon")
            else:
                taches.append({"code": code, "priorite": priorite})
        taches.sort(key=lambda t: (t["priorite"], t["code"]))

        # 3. Renforts : module existant, prévu pour ce type, demandé par la Protection civile ; moyens de l'inventaire.
        possibles = {m.numero: m for m in modules}
        renforts: list[dict] = []
        if brut.get("renforts") is not None and not isinstance(brut.get("renforts"), list):
            retirer("renforts", "ligne_illisible")
        for ligne in _liste(brut.get("renforts"))[: ref.RENFORTS_MAX]:
            if not isinstance(ligne, dict):
                retirer("renforts", "ligne_illisible")
                continue
            numero, nb = _entier(ligne.get("module")), _entier(ligne.get("agents"))
            module = self.interventions.modules.by_numero(numero) if numero is not None else None
            if module is None:
                retirer("renforts", "module_inexistant")
                continue
            if user.module is None or user.module.numero != MODULE_SECOURS:
                retirer("renforts", "renfort_reserve_protection_civile")
                continue
            if numero not in possibles:
                retirer("renforts", "module_non_prevu")
                continue
            if any(r["module_numero"] == numero for r in renforts):
                retirer("renforts", "doublon")
                continue
            if nb is None or nb < 1 or nb > ref.AGENTS_PAR_LIGNE_MAX:
                retirer("renforts", "nombre_invalide")
                continue
            choisis: list[dict] = []
            disponibles = moyens.get(module.id, {})
            for m in _liste(ligne.get("moyens")):
                type_ = m.get("type") if isinstance(m, dict) else None
                quantite = _entier(m.get("quantite")) if isinstance(m, dict) else None
                if type_ not in ref.TYPES_MOYEN or not disponibles.get(type_):
                    retirer("moyens", "moyen_inexistant")
                elif quantite is None or quantite < 1 or quantite > min(ref.QUANTITE_MOYEN_MAX, disponibles[type_]):
                    retirer("moyens", "nombre_invalide")
                elif any(c["type"] == type_ for c in choisis):
                    retirer("moyens", "doublon")
                else:
                    choisis.append({"type": type_, "quantite": quantite})
            missions = [
                {"code": s.code, "texte": s.texte}
                for s in suggestions(module.numero, signalement.type_code)[: ref.MISSIONS_PAR_RENFORT]
            ]
            renforts.append({
                "module_id": module.id, "module_numero": module.numero, "module_nom": module.nom,
                "module_nom_ar": module.nom_arabe, "agents": nb, "moyens": choisis, "missions": missions,
            })
        return {"agents": agents, "taches": taches, "renforts": renforts}, retirees

    # ------------------------------------------------------------------ règles simples (sans IA)

    @staticmethod
    def regles(signalement: Signalement, user: User, libres: list[dict], modules: list[Module]) -> dict:
        """Même forme qu'une réponse du modèle. Choix de l'application : agents selon la gravité (jamais plus que les
        agents libres), toutes les missions types du module (la première tout de suite), renforts de la table de l'OC-11
        dès la gravité 3, sans moyens (le PCF du module demandé choisit les siens)."""
        gravite = signalement.gravite or 0
        brut: dict = {}
        if gravite and libres:
            brut["agents"] = min(ref.AGENTS_PAR_GRAVITE.get(gravite, 1), len(libres))
        taches = [t for t in ref.taches_du_module(user.module.numero) if ref.tache_utile(t, signalement.type_code)]
        brut["taches"] = [{"code": t["code"], "priorite": 1 if rang == 0 else 2} for rang, t in enumerate(taches)]
        if gravite >= ref.GRAVITE_RENFORTS:
            brut["renforts"] = [
                {"module": m.numero, "agents": ref.AGENTS_RENFORT_PAR_GRAVITE.get(gravite, 2), "moyens": []}
                for m in modules
            ]
        return brut

    # ------------------------------------------------------------------ proposer

    def _manques(self, signalement: Signalement, libres: list[dict], lignes: dict) -> list[str]:
        manques = []
        if not signalement.type_code:
            manques.append("type")
        if not signalement.gravite:
            manques.append("gravite")
        if not libres:
            manques.append("agents_libres")
        if signalement.latitude is None:
            manques.append("position")
        if self._photo(signalement) is None:
            manques.append("photo")
        if not lignes["taches"]:
            manques.append("taches")
        return manques

    def proposer(self, signalement_id: int, user: User) -> PropositionMoyens:
        signalement = self._signalement_du_pco(signalement_id, user)
        if self._intervention_active(signalement, user) is None:
            # Mêmes règles que le lancement à la main : un module en alerte part quand la Protection civile le demande.
            self.interventions._exiger_depart(signalement, user)
        exercice = marqueur_exercice_objet(self.db, "signalement", signalement.id)
        # Lot 1 (18/12) : pendant un exercice, l'IA d'aide est muette : pas de proposition de moyens (409).
        refuser_pendant_exercice(exercice)
        libres = self.agents_libres(user, signalement, exercice)
        modules = self._modules_renfort(user, signalement)
        moyens = self._moyens_par_module(signalement, modules)
        faits = self.faits(user, signalement, libres, modules, moyens, exercice)
        mode, repli, duree = MODE_IA, None, None
        try:
            brut, duree = modele.appeler(faits)
        except modele.EchecModele as echec:
            mode, repli = MODE_REGLES, echec.code
            brut = self.regles(signalement, user, libres, modules)
        lignes, retirees = self._relire(brut, user, signalement, libres, modules, moyens)
        valable = bool(lignes["agents"] or lignes["taches"] or lignes["renforts"])
        proposition = PropositionMoyens(
            signalement_id=signalement.id, module_id=user.module_id, pco_id=user.id,
            statut=PROPOSEE if valable else INSUFFISANTE, mode=mode, repli=repli, exercice=exercice,
            lignes=lignes, retirees=retirees, manques=self._manques(signalement, libres, lignes) if not valable else [],
            duree_ms=duree, cree_le=_now(),
        )
        with atomic(self.db):
            self.db.add(proposition)
            self.db.flush()
            journaliser(
                self.db, user, "PROPOSITION_MOYENS_DEMANDEE", "signalement", signalement.id,
                proposition=proposition.id, mode=mode, repli=repli, exercice=exercice, statut=proposition.statut,
                agents=len(lignes["agents"]), taches=len(lignes["taches"]), renforts=len(lignes["renforts"]),
                retirees=len(retirees),
            )
        self.db.refresh(proposition)
        return proposition

    def derniere(self, signalement_id: int, user: User) -> PropositionMoyens | None:
        signalement = self._signalement_du_pco(signalement_id, user)
        return self.db.scalar(
            select(PropositionMoyens)
            .where(PropositionMoyens.signalement_id == signalement.id, PropositionMoyens.module_id == user.module_id)
            .order_by(PropositionMoyens.id.desc())
            .limit(1)
        )

    def _proposition_du_pco(self, proposition_id: int, user: User) -> tuple[PropositionMoyens, Signalement]:
        proposition = self.db.get(PropositionMoyens, proposition_id)
        if proposition is None:
            raise NotFoundError("Proposition introuvable.")
        try:
            signalement = self._signalement_du_pco(proposition.signalement_id, user)
        except NotFoundError as exc:
            raise NotFoundError("Proposition introuvable.") from exc
        if proposition.module_id != user.module_id:
            raise NotFoundError("Proposition introuvable.")
        return proposition, signalement

    # ------------------------------------------------------------------ valider (le clic du PCO)

    def valider(self, proposition_id: int, user: User, choix) -> PropositionMoyens:
        """Envoie ce que le PCO a coché, par les mêmes services que les routes à la main. Tout ou rien."""
        proposition, signalement = self._proposition_du_pco(proposition_id, user)
        if proposition.statut == VALIDEE:
            raise ConflictError("Cette proposition a déjà été validée.")
        if proposition.statut == INSUFFISANTE:
            raise ConflictError("Cette proposition ne contient rien à envoyer : demandez-en une nouvelle.")
        if proposition.exercice != marqueur_exercice_objet(self.db, "signalement", signalement.id):
            raise ConflictError("La situation a changé (exercice ou réel) : demandez une nouvelle proposition.")
        refuser_pendant_exercice(proposition.exercice)
        agents = list(dict.fromkeys(choix.agents))
        taches = self._taches_choisies(user, choix.taches)
        renforts = list(choix.renforts)
        if not agents and not taches and not renforts:
            raise BusinessRuleError("Cochez au moins une ligne avant de valider.")
        if renforts and (user.module is None or user.module.numero != MODULE_SECOURS):
            raise PermissionDeniedError("Seule la Protection civile demande des renforts.")
        if len({r.module_id for r in renforts}) != len(renforts):
            raise BusinessRuleError("Chaque module ne peut être demandé qu'une fois par envoi.")
        moyens = self._moyens_par_module(signalement, [m for m in (self.interventions.modules.get(r.module_id) for r in renforts) if m])
        resultat: dict = {"agents": agents, "taches": taches, "renforts": []}
        with atomic(self.db):
            intervention = self._intervention_active(signalement, user)
            if agents or renforts or taches:
                if intervention is None:
                    intervention = self.interventions.lancer(signalement.id, user, agents)
                    resultat["intervention_lancee"] = True
                elif agents:
                    intervention = self.interventions.affecter(intervention.id, user, agents)
            resultat["intervention_id"] = intervention.id
            if renforts:
                demande = self._demande_renfort(signalement, renforts, moyens)
                avant = {a.id for a in intervention.appuis}
                intervention = self.renforts.demander(intervention.id, user, demande)
                resultat["renforts"] = [
                    {"renfort_id": a.id, "module_numero": a.module_sollicite.numero, "etat": a.etat}
                    for a in intervention.appuis if a.id not in avant
                ]
            proposition = self.db.get(PropositionMoyens, proposition_id)
            proposition.statut, proposition.valide_le, proposition.resultat = VALIDEE, _now(), resultat
            journaliser(
                self.db, user, "PROPOSITION_MOYENS_VALIDEE", "intervention", intervention.id,
                proposition=proposition.id, signalement=signalement.id, mode=proposition.mode,
                exercice=proposition.exercice, agents=agents, taches=[t["code"] for t in taches],
                renforts=[r["module_numero"] for r in resultat["renforts"]],
                modifiee=self._modifiee(proposition.lignes, agents, taches, renforts),
            )
        self.db.refresh(proposition)
        return proposition

    @staticmethod
    def _taches_choisies(user: User, taches) -> list[dict]:
        connues = {t["code"] for t in ref.taches_du_module(user.module.numero)}
        choisies: list[dict] = []
        for t in taches:
            if t.code not in connues:
                raise BusinessRuleError("Tâche absente des missions de votre module.")
            if t.priorite not in ref.PRIORITES:
                raise BusinessRuleError("Priorité invalide.")
            if any(c["code"] == t.code for c in choisies):
                raise BusinessRuleError("Chaque tâche ne se choisit qu'une fois.")
            choisies.append({"code": t.code, "priorite": t.priorite})
        return choisies

    def _demande_renfort(self, signalement: Signalement, renforts, moyens: dict[int, dict[str, int]]):
        """Même demande que l'écran « Demander des renforts » : missions proposées pour ce module et ce type, message
        avec le nombre d'agents et les moyens souhaités (le PCF du module demandé choisit ses agents et ses moyens)."""
        from app.modules.renforts.router import MissionIn, RenfortModuleIn, RenfortsIn

        lignes = []
        for r in renforts:
            module = self.interventions.modules.get(r.module_id)
            if module is None:
                raise NotFoundError("Module introuvable.")
            disponibles = moyens.get(module.id, {})
            for m in r.moyens:
                if not disponibles.get(m.type) or m.quantite > disponibles[m.type]:
                    raise BusinessRuleError(f"Moyen « {ref.TYPES_MOYEN[m.type][0]} » non disponible au module {module.numero}.")
            souhaits = ", ".join(f"{m.quantite} × {ref.TYPES_MOYEN[m.type][0].lower()}" for m in r.moyens)
            message = f"Agents souhaités : {r.agents}." + (f" Moyens souhaités : {souhaits}." if souhaits else "")
            missions = [
                MissionIn(code=s.code, texte=s.texte)
                for s in suggestions(module.numero, signalement.type_code)[: ref.MISSIONS_PAR_RENFORT]
            ] or [MissionIn(texte="Renfort demandé sur l'intervention.")]
            lignes.append(RenfortModuleIn(module_id=module.id, missions=missions, message=message))
        urgence = "immediat" if (signalement.gravite or 0) >= ref.GRAVITE_RENFORTS else "des_que_possible"
        return RenfortsIn(renforts=lignes, urgence=urgence)

    @staticmethod
    def _modifiee(lignes: dict, agents: list[int], taches: list[dict], renforts) -> bool:
        proposes = (
            [a["agent_id"] for a in lignes.get("agents", [])],
            lignes.get("taches", []),
            sorted((r["module_id"], r["agents"], tuple(sorted((m["type"], m["quantite"]) for m in r["moyens"])))
                   for r in lignes.get("renforts", [])),
        )
        valides = (
            agents,
            taches,
            sorted((r.module_id, r.agents, tuple(sorted((m.type, m.quantite) for m in r.moyens))) for r in renforts),
        )
        return proposes != valides

    # ------------------------------------------------------------------ avis

    def donner_avis(self, proposition_id: int, user: User, avis: str, motif: str, precision: str = "") -> PropositionMoyens:
        proposition, signalement = self._proposition_du_pco(proposition_id, user)
        if avis not in ref.AVIS:
            raise BusinessRuleError("Avis invalide.")
        if motif not in ref.MOTIFS_AVIS[avis]:
            raise BusinessRuleError("Motif invalide pour cet avis.")
        precision = (precision or "").strip()
        if motif == "autre" and len(precision) < 3:
            raise BusinessRuleError("Précisez le motif « autre ».")
        if len(precision) > ref.PRECISION_MAX:
            raise BusinessRuleError("Précision trop longue.")
        with atomic(self.db):
            proposition.avis, proposition.avis_motif = avis, motif
            proposition.avis_precision, proposition.avis_le = precision or None, _now()
            journaliser(
                self.db, user, "PROPOSITION_MOYENS_AVIS", "signalement", signalement.id,
                proposition=proposition.id, avis=avis, motif=motif, mode=proposition.mode, exercice=proposition.exercice,
            )
        self.db.refresh(proposition)
        return proposition
