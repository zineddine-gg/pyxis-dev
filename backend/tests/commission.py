"""Raccourci des tests qui soumettent un plan ORSEC : la soumission exige un PV clos de la commission (OC-12 C1, D27).
Les tests qui ne portent pas sur la commission en tiennent une d'un coup (convocation, présence des 13 modules notée
d'office, puis clôture par le SG, sans remarque) ; ceux qui portent dessus passent par les routes (test_commission_pv)."""

from app.core import database
from app.core.access.permissions import RoleCode
from app.modules.auth.models import User
from app.modules.redaction.commission import CommissionService
from app.modules.redaction.models import PlanOrsec
from tests.plan_orsec_l5 import rendre_pret

TEXTE_PV = "La commission a examiné le projet de plan ORSEC ; aucune réserve n'a été formulée."


def tenir_commission(plan_id: int) -> int:
    """Convoque la commission à l'instant présent (jour de l'horloge du cycle, fixé ou non par le test) et clôt son
    PV aussitôt : la clôture compare des instants, la réunion a donc déjà commencé. Renvoie l'identifiant de la
    réunion. Le plan est aussi rendu prêt pour la soumission (suite 13, tâche 100)."""
    rendre_pret(plan_id)
    with database.new_session() as session:
        plan = session.get(PlanOrsec, plan_id)
        sg = session.query(User).filter(
            User.role_code == RoleCode.SECRETAIRE_GENERAL, User.territoire_id == plan.territoire_id, User.actif.is_(True)
        ).first()
        service = CommissionService(session)
        reunion = service.convoquer(sg, plan_id, service.maintenant(), "Siège de l'APC", ["examen_projet"])
        # Le PV n'est clos que si les 13 modules ont pointé leur présence (choix du 09/12) : raccourci de test.
        instant = service.maintenant()
        for convocation in reunion.convocations:
            convocation.present_le = instant
            convocation.lue_le = convocation.lue_le or instant
        session.commit()
        service.cloturer(sg, plan_id, reunion.id, TEXTE_PV)
        return reunion.id
