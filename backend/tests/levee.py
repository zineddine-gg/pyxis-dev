"""Raccourci des tests qui lèvent un plan : la levée exige les comptes rendus des deux phases remis
(RapportService.controle_levee). Les tests qui ne portent pas sur les comptes rendus les remettent d'un coup en base ;
ceux qui portent dessus passent par les PCF (test_deux_phases, test_sprint3)."""

from datetime import UTC, datetime

from sqlalchemy import update

from app.core import database
from app.modules.rapports.models import CompteRenduModule


def remettre_comptes_rendus(plan_id: int) -> int:
    """Marque remis tous les comptes rendus demandés pour le plan ; renvoie leur nombre."""
    with database.new_session() as session:
        n = session.execute(
            update(CompteRenduModule)
            .where(CompteRenduModule.plan_id == plan_id, CompteRenduModule.etat != "remis")
            .values(etat="remis", actions="Actions menées par le module.", remis_le=datetime.now(UTC))
        ).rowcount
        session.commit()
    return n
