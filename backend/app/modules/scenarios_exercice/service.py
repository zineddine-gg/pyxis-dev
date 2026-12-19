"""Service métier des scénarios d'exercice IA (IA1) : génération, validation humaine, traçabilité."""

import logging
from datetime import UTC, datetime

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.config import get_settings
from app.core.exceptions import ConflictError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.scenarios_exercice.models import ScenarioExercice, SimulationExercice
from app.modules.scenarios_exercice.schemas import GenererScenarioExerciceIn
from app.modules.territoires.scope import territoires_couverts

log = logging.getLogger("cadm.scenarios_exercice")

# Rôles du menu « Scénarios d'exercice IA » : ni le citoyen, ni l'agent, ni la cellule de veille.
ROLES_EXERCICE = {
    RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE, RoleCode.PRESIDENT_APC, RoleCode.WALI,
    RoleCode.SECRETAIRE_GENERAL, RoleCode.ADMIN,
}


def verifier_role_exercice(user: User) -> None:
    if user.role_code not in ROLES_EXERCICE:
        raise PermissionDeniedError("Les simulations d'exercice ORSEC sont réservées aux acteurs professionnels.")


def peut_gerer_scenario(user: User, scenario: ScenarioExercice, couverts: set[int]) -> bool:
    """Scénario de son territoire (ou d'une commune de sa wilaya) : celui du compte qui l'a créé, le nom de territoire
    saisi n'étant qu'un texte."""
    return scenario.cree_par_id == user.id or scenario.cree_par.territoire_id in couverts


class ScenarioExerciceService:
    def __init__(self, db: Session):
        self.db = db
        self.base_url = get_settings().ai_service_url.rstrip("/")

    def generer(self, user: User, demande: GenererScenarioExerciceIn) -> ScenarioExercice:
        """Appelle ai-service pour générer un scénario d'exercice. Enregistré en brouillon (validation humaine obligatoire)."""
        verifier_role_exercice(user)
        url = f"{self.base_url}/scenarios/exercice"
        payload = {
            "type_risque": demande.type_risque,
            "territoire": demande.territoire,
            "niveau": demande.niveau,
            "duree_heures": demande.duree_heures,
            "modules_cibles": demande.modules_cibles,
            "langue": demande.langue,
        }
        try:
            with httpx.Client(timeout=300.0) as client:
                resp = client.post(url, json=payload)
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Le service IA est indisponible pour générer le scénario d'exercice.",
                )
            data = resp.json()
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            log.warning("ai-service injoignable sur %s : %s", url, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Le service d'assistance IA est actuellement indisponible.",
            ) from exc

        titre = str(data.get("titre") or f"[EXERCICE] {demande.type_risque} — {demande.territoire}").strip()
        if "EXERCICE" not in titre.upper():
            titre = f"[EXERCICE] {titre}"
        data["est_exercice"] = True
        data.setdefault("mention_exercice", "EXERCICE — SIMULATION UNIQUEMENT (AUCUNE ALERTE RÉELLE)")

        row = ScenarioExercice(
            titre=titre[:220],
            type_risque=demande.type_risque,
            territoire=demande.territoire,
            niveau=demande.niveau,
            duree_heures=demande.duree_heures,
            langue=demande.langue,
            est_exercice=True,
            statut="brouillon",
            contenu=data,
            sources=list(data.get("sources") or []),
            cree_par_id=user.id,
        )
        self.db.add(row)
        self.db.flush()
        journaliser(
            self.db,
            user,
            "SCENARIO_EXERCICE_GENERE",
            "scenario_exercice",
            row.id,
            type_risque=row.type_risque,
            territoire=row.territoire,
            est_exercice=True,
        )
        self.db.commit()
        self.db.refresh(row)
        return row

    def lister(
        self,
        user: User,
        type_risque: str | None = None,
        statut: str | None = None,
        limit: int = 50,
    ) -> list[ScenarioExercice]:
        verifier_role_exercice(user)
        stmt = (
            select(ScenarioExercice)
            .where(
                ScenarioExercice.cree_par_id.in_(
                    select(User.id).where(
                        (User.id == user.id) | User.territoire_id.in_(territoires_couverts(self.db, user))
                    )
                )
            )
            # Suite 9, tâche 68 : le scénario d'un exercice programmé n'est lu que par son pilote (routes des
            # exercices) ; il n'apparaît jamais ici, où les joueurs (PCO, PCF) pourraient le lire.
            .where(ScenarioExercice.exercice_id.is_(None))
            .order_by(ScenarioExercice.id.desc())
            .limit(limit)
        )
        if type_risque:
            stmt = stmt.where(ScenarioExercice.type_risque == type_risque)
        if statut:
            stmt = stmt.where(ScenarioExercice.statut == statut)
        return list(self.db.scalars(stmt))

    def detail(self, user: User, scenario_id: int) -> ScenarioExercice:
        verifier_role_exercice(user)
        row = self.db.get(ScenarioExercice, scenario_id)
        if row is None or row.exercice_id is not None or not peut_gerer_scenario(
                user, row, territoires_couverts(self.db, user)):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scénario d'exercice introuvable.")
        return row

    def valider(
        self,
        user: User,
        scenario_id: int,
        approuver: bool,
        commentaire: str | None = None,
    ) -> ScenarioExercice:
        """Validation humaine obligatoire : un scénario passe de brouillon à valide ou rejete."""
        row = self.detail(user, scenario_id)
        row.statut = "valide" if approuver else "rejete"
        row.valide_par_id = user.id
        row.valide_le = datetime.now(UTC)
        row.commentaire_validation = (commentaire or "").strip() or None
        journaliser(
            self.db,
            user,
            "SCENARIO_EXERCICE_VALIDE" if approuver else "SCENARIO_EXERCICE_REJETE",
            "scenario_exercice",
            row.id,
            type_risque=row.type_risque,
            territoire=row.territoire,
        )
        self.db.commit()
        self.db.refresh(row)
        return row

    def supprimer(self, user: User, scenario_id: int) -> dict:
        row = self.detail(user, scenario_id)
        # Une simulation jouée garde son scénario (titre, risque, sources du bilan) : pas de suppression.
        if self.db.scalar(select(SimulationExercice.id).where(SimulationExercice.scenario_id == row.id).limit(1)):
            raise ConflictError("Ce scénario a déjà été joué en simulation : il est gardé avec son bilan.")
        journaliser(
            self.db,
            user,
            "SCENARIO_EXERCICE_SUPPRIME",
            "scenario_exercice",
            row.id,
            type_risque=row.type_risque,
            territoire=row.territoire,
        )
        self.db.delete(row)
        self.db.commit()
        return {"deleted": True, "id": scenario_id}
